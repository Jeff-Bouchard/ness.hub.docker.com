"""Optional HTTPS listener: the same app over TLS, for other devices on the LAN.

Browsers allow the camera and microphone only in a secure context (HTTPS, or
http://localhost). A tablet or phone reaching this machine at http://<LAN-IP> gets
neither, so NESS Voice video calls need this listener.

    HTTPS_PORT=46643            enable it (off when unset or 0)
    HTTPS_HOST=::               address to bind (default: every IPv4 and IPv6 address, so the
                                LAN and overlay networks reach it: Yggdrasil, Skywire VPN,
                                WireGuard/Tailscale/ZeroTier, ...)
    HTTPS_CERT / HTTPS_KEY      your own certificate and key (PEM); otherwise a
                                self-signed one is made once in ./tls/ for this
                                machine's names and LAN addresses

With the self-signed certificate each device shows a warning the first time:
choose Advanced, then Proceed. The page is then a secure context.
"""
from __future__ import annotations

import datetime
import ipaddress
import json
import os
import shutil
import socket
import ssl
import subprocess
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
TLS_DIR = BASE_DIR / "tls"


def https_port() -> int:
    try:
        return int(os.environ.get("HTTPS_PORT", "0") or 0)
    except ValueError:
        return 0


def _usable(addr: str) -> bool:
    try:
        ip = ipaddress.ip_address(addr.split("%")[0])
    except ValueError:
        return False
    return not (ip.is_link_local or ip.is_multicast or ip.is_unspecified)


def lan_addresses() -> list[str]:
    """Every address another machine may use to reach this one: loopback, LAN, and overlay
    interfaces (Yggdrasil 200::/7, VPN tunnels, CGNAT 100.64/10 ...)."""
    found = {"127.0.0.1"}
    ip_cmd = shutil.which("ip")
    if ip_cmd:
        try:
            out = subprocess.run([ip_cmd, "-j", "addr"], capture_output=True, text=True, timeout=5).stdout
            for iface in json.loads(out or "[]"):
                for a in iface.get("addr_info", []):
                    if a.get("local") and _usable(a["local"]):
                        found.add(a["local"])
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    for family, probe in ((socket.AF_INET, "10.255.255.255"), (socket.AF_INET6, "200::1")):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as s:
                s.connect((probe, 1))          # no packet is sent
                if _usable(s.getsockname()[0]):
                    found.add(s.getsockname()[0])
        except OSError:
            pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            if _usable(info[4][0]):
                found.add(info[4][0])
    except OSError:
        pass
    return sorted(found, key=lambda a: (":" in a, a))


def url_host(addr: str) -> str:
    return f"[{addr}]" if ":" in addr else addr


def _self_signed(cert: Path, key: Path) -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    host = socket.gethostname() or "ness-suite"
    pk = ec.generate_private_key(ec.SECP256R1())
    names = [x509.DNSName("localhost"), x509.DNSName(host)]
    names += [x509.IPAddress(ipaddress.ip_address(a)) for a in lan_addresses()]
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"NESS Suite on {host}")])
    now = datetime.datetime.now(datetime.timezone.utc)
    crt = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
           .public_key(pk.public_key()).serial_number(x509.random_serial_number())
           .not_valid_before(now - datetime.timedelta(days=1))
           .not_valid_after(now + datetime.timedelta(days=825))
           .add_extension(x509.SubjectAlternativeName(names), critical=False)
           .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
           .sign(pk, hashes.SHA256()))
    TLS_DIR.mkdir(mode=0o700, exist_ok=True)
    key.write_bytes(pk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()))
    try:
        os.chmod(key, 0o600)
    except OSError:
        pass
    cert.write_bytes(crt.public_bytes(serialization.Encoding.PEM))


def cert_paths() -> tuple[Path, Path]:
    cert, key = os.environ.get("HTTPS_CERT"), os.environ.get("HTTPS_KEY")
    if cert and key:
        return Path(cert), Path(key)
    cert_p, key_p = TLS_DIR / "suite-cert.pem", TLS_DIR / "suite-key.pem"
    if not (cert_p.is_file() and key_p.is_file()) or _missing_addresses(cert_p):
        _self_signed(cert_p, key_p)     # new, or this machine gained an address (a new overlay)
    return cert_p, key_p


def _missing_addresses(cert: Path) -> bool:
    try:
        from cryptography import x509
        crt = x509.load_pem_x509_certificate(cert.read_bytes())
        sans = crt.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        have = {str(a) for a in sans.get_values_for_type(x509.IPAddress)}
    except Exception:
        return True
    return any(str(ipaddress.ip_address(a)) not in have for a in lan_addresses())


def start(app, host: str | None = None) -> int:
    """Serve `app` over HTTPS in a daemon thread. Returns the port, or 0 when off.

    Binds HTTPS_HOST (default 0.0.0.0: the point is reaching it from the LAN), separate from
    HTTP_HOST, which the launcher keeps on 127.0.0.1."""
    host = host or os.environ.get("HTTPS_HOST", "::")
    port = https_port()
    if not port:
        return 0
    from werkzeug.serving import make_server

    cert, key = cert_paths()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert), str(key))
    try:
        # "::" is dual-stack on Linux, macOS and Windows: IPv4 and IPv6 on one socket
        server = make_server(host, port, app, threaded=True, ssl_context=ctx)
    except OSError:
        if host != "::":
            raise
        server = make_server("0.0.0.0", port, app, threaded=True, ssl_context=ctx)   # no IPv6 here
    threading.Thread(target=server.serve_forever, name="ness-https", daemon=True).start()
    return port
