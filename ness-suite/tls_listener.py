"""Optional HTTPS listener: the same app over TLS, for other devices on the LAN.

Browsers allow the camera and microphone only in a secure context (HTTPS, or
http://localhost). A tablet or phone reaching this machine at http://<LAN-IP> gets
neither, so NESS Voice video calls need this listener.

    HTTPS_PORT=46643            enable it (off when unset or 0)
    HTTPS_HOST=0.0.0.0          address to bind (default: all, so the LAN reaches it)
    HTTPS_CERT / HTTPS_KEY      your own certificate and key (PEM); otherwise a
                                self-signed one is made once in ./tls/ for this
                                machine's names and LAN addresses

With the self-signed certificate each device shows a warning the first time:
choose Advanced, then Proceed. The page is then a secure context.
"""
from __future__ import annotations

import datetime
import ipaddress
import os
import socket
import ssl
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
TLS_DIR = BASE_DIR / "tls"


def https_port() -> int:
    try:
        return int(os.environ.get("HTTPS_PORT", "0") or 0)
    except ValueError:
        return 0


def lan_addresses() -> list[str]:
    found = {"127.0.0.1"}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))          # no packet is sent
            found.add(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    return sorted(found)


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
    if not (cert_p.is_file() and key_p.is_file()):
        _self_signed(cert_p, key_p)
    return cert_p, key_p


def start(app, host: str | None = None) -> int:
    """Serve `app` over HTTPS in a daemon thread. Returns the port, or 0 when off.

    Binds HTTPS_HOST (default 0.0.0.0: the point is reaching it from the LAN), separate from
    HTTP_HOST, which the launcher keeps on 127.0.0.1."""
    host = host or os.environ.get("HTTPS_HOST", "0.0.0.0")
    port = https_port()
    if not port:
        return 0
    from werkzeug.serving import make_server

    cert, key = cert_paths()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert), str(key))
    server = make_server(host, port, app, threaded=True, ssl_context=ctx)
    threading.Thread(target=server.serve_forever, name="ness-https", daemon=True).start()
    return port
