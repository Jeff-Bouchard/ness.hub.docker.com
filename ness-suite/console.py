"""
NESS Console — holistic OSI coverage panel for the PrivateNess stack.

GET /console               page (rack of OSI layers that lock green)
GET /api/console/status    local component detection (loopback only by default)
POST /api/console/control  start / stop daemons, enable / disable suite products
                           (loopback + loopback Host + same Origin + page token)

Detection is read-only and local: TCP connect probes, one UDP DNS probe and a
process-name scan. Nothing is started, stopped or configured. Results are only
returned to loopback clients unless CONSOLE_PUBLIC_PROBES=1, so a public suite
never reveals which privacy components its operator runs.
"""
from __future__ import annotations

import collections
import hmac
import ipaddress
import json
import os
import re
import secrets
import shlex
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

from config import BASE_DIR, MAIL_DOMAIN, SMTP_FALLBACK_PORT, SMTP_PORT
import door
import mesh
import redteam_console

_CACHE_TTL = 10.0
_cache = {"at": 0.0, "data": None}
_cache_lock = threading.Lock()

# id -> TCP endpoints and process names that indicate the component is running.
# Override endpoints with CONSOLE_PROBE_<ID>=host:port,host:port
_DEFAULT_PROBES = {
    "skywire": {"tcp": ["127.0.0.1:3435", "127.0.0.1:8000"], "proc": ["skywire", "skywire-visor"]},
    "yggdrasil": {"tcp": ["127.0.0.1:9001"], "proc": ["yggdrasil"]},
    "i2p": {"tcp": ["127.0.0.1:7657", "127.0.0.1:7070", "127.0.0.1:4444", "127.0.0.1:7656"],
            "proc": ["i2p", "i2pd", "i2psvc"]},
    "emercoin": {"tcp": [], "proc": ["emercoind", "emercoin-qt"]},
}


def _emercoin_rpc_endpoints():
    """[hub] The RPC endpoint this suite is configured for (EMERCOIN_RPC_URL; the hub uses 46662),
    then emercoind's built-in 6662 only to *detect* a node someone runs with a stock config."""
    out = []
    url = _env_raw("EMERCOIN_RPC_URL")
    if url:
        hostport = url.split("://", 1)[-1].split("/", 1)[0].rsplit("@", 1)[-1]
        if ":" in hostport:
            out.append(hostport)
    for d in ("127.0.0.1:46662", "127.0.0.1:6662"):
        if d not in out:
            out.append(d)
    return out


def _env_raw(key):
    v = os.environ.get(key)
    return v.strip() if v and v.strip() else None


_DEFAULT_PROBES["emercoin"]["tcp"] = _emercoin_rpc_endpoints()
_EMERDNS_PROCS = ["emercoind", "emercoin-qt"]
_EMERDNS_DEFAULT = "127.0.0.1:5335"


def _env(key, default=None):
    v = os.environ.get(key)
    return v.strip() if v and v.strip() else default


def _endpoints(cid, defaults):
    raw = _env(f"CONSOLE_PROBE_{cid.upper()}")
    items = raw.split(",") if raw else defaults
    out = []
    for item in items:
        host, _, port = item.strip().rpartition(":")
        try:
            p = int(port)
        except ValueError:
            continue
        if 0 < p < 65536:
            out.append((host or "127.0.0.1", p))
    return out


def _tcp_open(host, port, timeout=0.35):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _dns_answers(host, port, timeout=0.6):
    """Send one A query; any well-formed reply with our id means a resolver is there."""
    qid = 0x4E53
    qname = b"".join(bytes([len(p)]) + p for p in (b"emercoin", b"coin")) + b"\x00"
    pkt = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + qname + struct.pack(">HH", 1, 1)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            s.sendto(pkt, (host, port))
            data, _ = s.recvfrom(512)
        return len(data) >= 12 and struct.unpack(">H", data[:2])[0] == qid
    except OSError:
        return False


_WIN = sys.platform.startswith("win")
_NOWIN = 0x08000000 if _WIN else 0  # CREATE_NO_WINDOW: no console flashes for probes


def _quiet(cmd, timeout):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          creationflags=_NOWIN, errors="replace").stdout


def _proc_table():
    """pid -> lower-case process name (no .exe), or None if the table can't be read."""
    table = {}
    try:
        if _WIN:
            for line in _quiet(["tasklist", "/fo", "csv", "/nh"], 4).splitlines():
                parts = [p.strip('"') for p in line.split('","')]
                if len(parts) > 1 and parts[1].isdigit():
                    table[int(parts[1])] = parts[0].lower().removesuffix(".exe")
        else:
            for line in _quiet(["ps", "-A", "-o", "pid=,comm="], 4).splitlines():
                pid, _, name = line.strip().partition(" ")
                if pid.isdigit():
                    table[int(pid)] = os.path.basename(name.strip()).lower()
    except (OSError, subprocess.SubprocessError):
        return None
    return table


def _process_names():
    t = _proc_table()
    return None if t is None else set(t.values())


def _listeners():
    """(proto, port) -> pid of local listening sockets; {} when the owner can't be read."""
    out = {}
    try:
        if _WIN:
            for line in _quiet(["netstat", "-ano"], 5).splitlines():
                f = line.split()
                if len(f) >= 4 and f[0] in ("TCP", "UDP") and f[-1].isdigit():
                    if f[0] == "TCP" and (len(f) < 5 or f[3] != "LISTENING"):
                        continue
                    port = f[1].rsplit(":", 1)[-1]
                    if port.isdigit():
                        out.setdefault((f[0].lower(), int(port)), int(f[-1]))
        else:
            for line in _quiet(["ss", "-Hlntup"], 5).splitlines():
                f = line.split()
                m = re.search(r"pid=(\d+)", line)
                if len(f) >= 5 and m:
                    port = f[4].rsplit(":", 1)[-1]
                    if port.isdigit():
                        out.setdefault((f[0].lower(), int(port)), int(m.group(1)))
    except (OSError, subprocess.SubprocessError):
        return {}
    return out


def _owner_ok(owner, names):
    return any(owner == n or owner.startswith(n) for n in names)


# Where each daemon's binaries live when not on PATH (CONSOLE_BIN_<TOOL> overrides)
def _win_dirs():
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    lad = os.environ.get("LOCALAPPDATA", "")
    return {
        "skywire": [os.path.join(pf, "Skywire")],
        "yggdrasil": [os.path.join(pf, "Yggdrasil")],
        "i2pd": [os.path.join(pf, "i2pd"), os.path.join(lad, "i2pd")],
        "emercoin": [os.path.join(lad, "Programs", "Emercoin Wallet"), os.path.join(pf, "Emercoin")],
    }


_TOOL_HOME = {"skywire": "skywire", "yggdrasil": "yggdrasil", "yggdrasilctl": "yggdrasil",
              "i2pd": "i2pd", "emercoin-qt": "emercoin", "emercoin-cli": "emercoin", "emercoind": "emercoin"}


def _tool(name):
    """Absolute path of a local command-line tool, or None."""
    import shutil
    forced = _env(f"CONSOLE_BIN_{name.upper().replace('-', '_')}")
    if forced and os.path.isfile(forced):
        return forced
    if _WIN:  # the vendor's install folder first: stray copies in system32 lose
        for d in _win_dirs().get(_TOOL_HOME.get(name, ""), []):
            p = os.path.join(d, name + ".exe")
            if os.path.isfile(p):
                return p
    return shutil.which(name)


# daemon id -> binaries that mean "installed here"
_INSTALL_TOOLS = {
    "skywire": ["skywire", "skywire-visor"],
    "yggdrasil": ["yggdrasil"],
    "i2p": ["i2pd", "i2prouter"],
    "emercoin": ["emercoin-qt", "emercoind"],
}


def _installed(cid):
    return any(_tool(n) for n in _INSTALL_TOOLS.get(cid, []))


_HOSTED_HINTS = (
    "virtual", "vmware", "qemu", "kvm", "xen", "hyper-v", "virtualbox", "bochs", "parallels",
    "amazon", "ec2", "google compute", "droplet", "digitalocean", "hetzner", "openstack",
    "ovh", "scaleway", "linode", "akamai", "vultr", "upcloud", "oracle cloud", "alibaba",
)


def _read_text(path):
    try:
        with open(path, "rb") as f:
            return f.read(256).replace(b"\x00", b"").decode("utf-8", "ignore").strip()
    except OSError:
        return ""


def _detect_machine():
    """L1: an SBC in the user's hands (green), bare metal (green), or a VM / VPS (hosted, yellow).

    Software cannot prove physical possession; a rented dedicated server reads as bare metal.
    CONSOLE_MACHINE=sbc|metal|hosted overrides the guess.
    """
    forced = (_env("CONSOLE_MACHINE") or "").lower()
    if forced in ("sbc", "metal", "hosted"):
        return {"state": "live", "kind": forced, "via": "declared (.env)"}

    if sys.platform.startswith("win"):
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "$c=Get-CimInstance Win32_ComputerSystem; $c.Manufacturer+' '+$c.Model"],
                capture_output=True, text=True, timeout=6).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            out = ""
        ident = out
    else:
        model = _read_text("/proc/device-tree/model") or _read_text("/sys/firmware/devicetree/base/model")
        if model:
            return {"state": "live", "kind": "sbc", "via": model[:60]}
        virt = ""
        try:
            virt = subprocess.run(["systemd-detect-virt"], capture_output=True, text=True,
                                  timeout=3).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
        if virt and virt != "none":
            return {"state": "live", "kind": "hosted", "via": virt}
        ident = " ".join(filter(None, (_read_text("/sys/class/dmi/id/sys_vendor"),
                                       _read_text("/sys/class/dmi/id/product_name"))))

    low = ident.lower()
    if any(h in low for h in _HOSTED_HINTS):
        return {"state": "live", "kind": "hosted", "via": ident[:60]}
    return {"state": "live", "kind": "metal", "via": ident[:60] or "physical machine"}


def _worm_user(path):
    """Public fields of a PrivatenessTools WORM user record, or None. Never reads private keys."""
    try:
        import xml.etree.ElementTree as ET
        with open(path, "rb") as f:
            raw = f.read(65536)
        user = ET.fromstring(raw).find("user")
    except (OSError, Exception):
        return None
    if user is None:
        return None
    pub, verify, nonce = user.get("public"), user.get("verify"), user.get("nonce")
    if not (pub and verify and nonce):
        return None
    return {"type": user.get("type") or "ness", "public": pub}


def _detect_identity():
    """L0: an identity is loaded a la PrivateNess — local user key + WORM user record."""
    home = os.path.expanduser("~")
    keys_dir = _env("PRIVATENESS_KEYS_DIR") or os.path.join(home, ".privateness-keys")
    worm = _worm_user(os.path.join(keys_dir, "users.worm.xml"))
    has_key = os.path.isfile(os.path.join(keys_dir, "users.key.json"))
    if worm and has_key:
        return {"state": "live", "via": f"{worm['type']} · {worm['public'][:10]}…"}
    if worm:
        return {"state": "down", "via": "WORM record without local key"}
    return {"state": "down", "via": "no identity loaded"}


def _detect_koadio():
    """L0: a koad:io sovereign identity (koad's framework) — master fingerprint on disk."""
    base = _env("KOAD_IO_HOME") or os.path.join(os.path.expanduser("~"), ".koad-io")
    fp = _read_text(os.path.join(base, "me", "id", "master.fingerprint"))
    if fp:
        return {"state": "live", "via": f"master · {fp[-16:]}"}
    if not os.path.isdir(base):
        return {"state": "absent", "via": "not found on this machine"}
    return {"state": "down", "via": "no entity"}


def _lbrty_peers(host, port, timeout=0.6):
    """Ask a weave/peerd node who it knows, in its own protocol.

    peerd answers the datagram "LBRTY PEERS" with "LBRTY PEERLIST <ip:port> ...".
    Only that reply counts; anything else on the port is not LBRTYnet.
    Returns the number of peers listed, or None when nothing answered.
    """
    try:
        fam = socket.AF_INET6 if ":" in host else socket.AF_INET
        with socket.socket(fam, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            s.sendto(b"LBRTY PEERS", (host, port))
            data, _ = s.recvfrom(1024)
    except OSError:
        return None
    if not data.startswith(b"LBRTY PEERLIST"):
        return None
    return len(data.split()[2:])


def _detect_lbrtynet(procs):
    """L2: LBRTYnet (FRX) offline-first mesh node.

    1. The node answers "LBRTY PEERS" on UDP (weave + peerd blade, port 42424 by
       default; CONSOLE_PROBE_LBRTYNET_UDP=host:port,... to point elsewhere, e.g.
       the hub's lbrtynet container).
    2. A weave or lbrtynet-* process runs here (ps truncates names to 15 chars,
       lbrtynet-blackb…, so match the prefix).
    CONSOLE_PROBE_LBRTYNET=host:port still adds a TCP probe for nodes that have one.
    """
    for h, p in _endpoints("lbrtynet_udp", ["127.0.0.1:42424"]):
        n = _lbrty_peers(h, p)
        if n is not None:
            return {"state": "live", "via": f"udp {p} · {n} peer{'s' if n != 1 else ''} listed"}
    if procs is not None and any(n.startswith("lbrtynet") or n == "weave" for n in procs):
        return {"state": "live", "via": "process"}
    port = next(((h, p) for h, p in _endpoints("lbrtynet", []) if _tcp_open(h, p)), None)
    if port:
        return {"state": "live", "via": f"port {port[1]}"}
    home = _env("LBRTYNET_HOME") or "/home/frx/.lbrtynet"
    installed = (os.path.isfile("/etc/lbrtynet/home.conf") or os.path.isfile(os.path.join(home, ".node_ready"))
                 or os.path.isfile("/usr/local/bin/weave"))
    if installed:
        return {"state": "down", "via": "installed, not running"}
    return {"state": "absent", "via": "not found on this machine"}


def _detect_entropy():
    """L0 floor: UHE-PRNG (GRC) + RC4OK (Emercoin) feeding /dev/random.

    Reads the status file the entropy feeder writes each cycle
    (ENTROPY_STATUS_FILE; the hub shares it read-only). Live only when it is
    fresh, Emercoin Core answered, the seed verified "seed-bound" and reached
    the sink (Windows has none: there it says so). The file holds the receipt, never the seed or the witness.
    """
    path = _env("ENTROPY_STATUS_FILE") or "/run/nessentropy/status.json"
    try:
        st = os.stat(path)
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except FileNotFoundError:
        return {"state": "absent", "via": "feeder not found (no status file)"}
    except (OSError, ValueError) as exc:
        return {"state": "down", "via": f"status unreadable: {exc.__class__.__name__}"}
    try:
        interval = int(_env("ENTROPY_INTERVAL") or 10)
    except ValueError:
        interval = 10
    age = int(time.time() - st.st_mtime)
    if age > interval * 3 + 5:
        return {"state": "down", "via": f"last cycle {age}s ago"}
    emc = d.get("emercoin") or {}
    if not emc.get("ok"):
        return {"state": "down", "via": "Emercoin Core not answering — nothing fed"}
    v = d.get("verdict") or {}
    if not (v.get("ok") and v.get("suite_used") and v.get("level") == "seed-bound"):
        return {"state": "down", "via": f"verdict {v.get('level') or 'none'}"}
    if d.get("no_sink"):        # only the feeder on Windows says so
        return {"state": "live", "via": f"seed-bound · checked every {interval}s · Windows takes no seed from outside · height {emc.get('blockcount')}"}
    if not d.get("fed"):
        return {"state": "down", "via": d.get("sink_error") or "seed not fed"}
    return {"state": "live", "via": f"seed-bound · {d.get('seed_bytes')} B every {interval}s · height {emc.get('blockcount')}"}


def _detect_doom():
    """L7: DOOM (Chocolate Doom server + browser relay).

    The relay answers 404 for an unknown lobby; that answer is the probe.
    CONSOLE_PROBE_DOOM=host:port (default 127.0.0.1:8787).
    """
    import http.client
    for h, p in _endpoints("doom", ["127.0.0.1:8787"]):
        try:
            c = http.client.HTTPConnection(h, p, timeout=0.6)
            c.request("GET", "/api/lobby/zzzzzz")
            r = c.getresponse()
            r.read()
            c.close()
        except OSError:
            continue
        if r.status == 404:
            return {"state": "live", "via": f"relay {p}"}
        return {"state": "down", "via": f"port {p} answered {r.status}, not the relay"}
    return {"state": "absent", "via": "not found on this machine"}


def _ygg_address():
    ctl = _tool("yggdrasilctl")
    if not ctl:
        return None
    try:
        return json.loads(_quiet([ctl, "-json", "getself"], 4)).get("address")
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return None


def _ygg_tun_up():
    """True / False from yggdrasilctl gettun, None when it can't be asked."""
    ctl = _tool("yggdrasilctl")
    if not ctl:
        return None
    try:
        t = json.loads(_quiet([ctl, "-json", "gettun"], 4))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return bool(t.get("enabled") and t.get("name"))


def _probe_daemon(cid, table=None, listen=None):
    """A daemon is live only if its port is held by its own process (or its process runs).

    A port answered by something else (AnyDesk on 7070, say) never counts.
    """
    spec = _DEFAULT_PROBES[cid]
    table = _proc_table() if table is None else table
    listen = _listeners() if listen is None else listen
    foreign = []
    for h, p in _endpoints(cid, spec["tcp"]):
        if not _tcp_open(h, p):
            continue
        pid = listen.get(("tcp", p))
        owner = table.get(pid) if (table and pid is not None) else None
        if owner and not _owner_ok(owner, spec["proc"]):
            foreign.append(f"port {p} is {owner}")
            continue
        via = f"port {p}"
        if cid == "yggdrasil":
            addr = _ygg_address()
            via = addr or via
            if _ygg_tun_up() is False:  # admin socket answers but no network interface
                return {"state": "down", "via": "running without TUN — restart it"}
        return {"state": "live", "via": via}
    if table is not None and any(_owner_ok(n, spec["proc"]) for n in table.values()):
        return {"state": "live", "via": "process"}
    note = " · ".join(foreign)
    if not _installed(cid):
        return {"state": "absent", "via": "not found on this machine" + (f" · {note}" if note else "")}
    return {"state": "down", "via": note}


def _detect(deps):
    table = _proc_table()
    listen = _listeners()
    procs = None if table is None else set(table.values())
    result = {
        "machine": _machine_cached(),  # hardware does not change while running
        "identity": _detect_identity(),
        "koadio": _detect_koadio(),
        "lbrtynet": _detect_lbrtynet(procs),
        "entropy": _detect_entropy(),
        "doom": _detect_doom(),
        # L0 BCAT: bone-conduction token, a physical channel — no software probe can see it
        "bcat": {"state": "unknown", "via": "physical factor — arm it by hand"},
        # NESS paper: future work, not implemented
        "chaoskeys": {"state": "research", "via": "future work"},
    }
    for cid in _DEFAULT_PROBES:
        result[cid] = _probe_daemon(cid, table, listen)

    dns = _endpoints("emerdns", [_EMERDNS_DEFAULT])
    hit = next(((h, p) for h, p in dns if _dns_answers(h, p)), None)
    if hit:
        pid = listen.get(("udp", hit[1]))
        owner = table.get(pid) if (table and pid is not None) else None
        if owner and not _owner_ok(owner, _EMERDNS_PROCS):
            result["emerdns"] = {"state": "down", "via": f"udp {hit[1]} is {owner}"}
        else:
            result["emerdns"] = {"state": "live", "via": f"udp {hit[1]}"}
    else:
        result["emerdns"] = {"state": "down", "via": ""}

    # Products served by this process
    smtp_port = deps.get("smtp_port", lambda: None)()
    if not MAIL_DOMAIN:
        result["tempmail"] = {"state": "absent", "via": "off: needs a domain of your own"}
    elif smtp_port:
        result["tempmail"] = {"state": "live", "via": f"smtp {smtp_port}"}
    elif _tcp_open("127.0.0.1", SMTP_PORT) or _tcp_open("127.0.0.1", SMTP_FALLBACK_PORT):
        result["tempmail"] = {"state": "live", "via": "smtp"}
    else:
        result["tempmail"] = {"state": "down", "via": "smtp stopped"}
    for cid in ("burn", "pay", "storage", "wormhole"):
        result[cid] = {"state": "live", "via": "suite"}

    try:
        from ssh import rpc_configured
        ssh_ok = rpc_configured()
    except Exception:
        ssh_ok = False
    result["emerssh"] = {"state": "live" if ssh_ok else "down",
                         "via": "rpc emercoin" if ssh_ok else "rpc not configured"}

    # Not detectable from here: client certificates and browser extensions
    for cid in ("emerssl", "poisoner"):
        result[cid] = {"state": "unknown", "via": "not detectable"}

    # Operator switched a product off in the console: its routes answer 503
    for pid in PRODUCT_ROUTES:
        if is_disabled(pid):
            result[pid] = {"state": "disabled", "via": "disabled in console"}
    return result


def _host_is_loopback(request):
    """Accept only explicit loopback Host values; this also blocks DNS rebinding."""
    raw = str(getattr(request, "host", "") or "").strip()
    if not raw:
        return False
    if raw.startswith("["):
        end = raw.find("]")
        if end < 0:
            return False
        hostname = raw[1:end]
        suffix = raw[end + 1:]
        if suffix and (not suffix.startswith(":") or not suffix[1:].isdigit()):
            return False
    else:
        if raw.count(":") > 1:
            return False
        hostname = raw.rsplit(":", 1)[0] if ":" in raw else raw
    hostname = hostname.rstrip(".").lower()
    if hostname == "localhost":
        return True
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return False
    if address.is_loopback:
        return True
    return bool(getattr(address, "ipv4_mapped", None) and address.ipv4_mapped.is_loopback)


_GATEWAY_CACHE = {"t": 0.0, "ip": None}


def _docker_gateway():
    """[hub] Inside the hub's container, the host's browser arrives from the Docker network
    gateway, not 127.0.0.1. Only with CONSOLE_TRUST_DOCKER_GATEWAY=1 (set by
    docker-compose.yml, which publishes the suite on 127.0.0.1 or a private LAN address only)
    is that one address treated as this machine. Read from the kernel's default route, refreshed every 60 s."""
    if not _env_enabled("CONSOLE_TRUST_DOCKER_GATEWAY"):
        return None
    now = time.time()
    if now - _GATEWAY_CACHE["t"] < 60:
        return _GATEWAY_CACHE["ip"]
    ip = None
    try:
        with open("/proc/net/route", "r", encoding="ascii") as fh:
            for line in fh.readlines()[1:]:
                f = line.split()
                if len(f) > 2 and f[1] == "00000000" and f[2] != "00000000":
                    g = int(f[2], 16)
                    ip = ".".join(str((g >> (8 * i)) & 0xFF) for i in range(4))
                    break
    except (OSError, ValueError):
        ip = None
    _GATEWAY_CACHE.update(t=now, ip=ip)
    return ip


def _host_name(request):
    """The Host header's name part, lowercased, without port or trailing dot ('' if malformed)."""
    raw = str(getattr(request, "host", "") or "").strip()
    if raw.startswith("["):
        end = raw.find("]")
        return raw[1:end].lower() if end > 0 else ""
    if raw.count(":") > 1:
        return ""
    return (raw.rsplit(":", 1)[0] if ":" in raw else raw).rstrip(".").lower()


def _lan_trust():
    """[hub] Headless boxes (a Pi with no screen) serve the console on their LAN address.
    CONSOLE_TRUST_LAN=<private subnet, /16 or narrower> and CONSOLE_LAN_HOSTS=<the names a LAN
    browser uses: the machine's LAN IP, hostname, hostname.local> are set together by
    lib/ports.sh when SUITE_BIND=lan. Anything malformed or non-private disables it."""
    cidr = (_env("CONSOLE_TRUST_LAN", "") or "").strip()
    hosts = {h.strip().rstrip(".").lower() for h in (_env("CONSOLE_LAN_HOSTS", "") or "").split(",") if h.strip()}
    if not cidr or not hosts:
        return None, set()
    try:
        net = ipaddress.ip_network(cidr, strict=False)
    except ValueError:
        return None, set()
    lan_space = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")   # RFC 1918 + IPv6 ULA
    if not any(net.version == ipaddress.ip_network(r).version and net.subnet_of(ipaddress.ip_network(r))
               for r in lan_space):
        return None, set()
    if net.prefixlen < (16 if net.version == 4 else 48):
        return None, set()
    return net, hosts


def _is_local_request(request):
    """This machine (loopback peer, or the Docker gateway when trusted) with a loopback Host, or
    -- only when SUITE_BIND=lan configured it -- a peer on this machine's private LAN subnet that
    names this machine in Host. Host is always checked (blocks DNS rebinding); any forwarding
    header refuses (a proxy in between hides who is asking)."""
    if mesh.is_mesh(request):
        # [hub] over Skywire: the visor-authenticated key decides, never the Host or the peer
        return mesh.is_owner(request)
    if door.is_door(request):
        # [hub] an app store's gateway asked for the owner's password, and the visit came encrypted (door.py)
        return True
    peer = getattr(request, "remote_addr", None) or ""
    if (request.headers.get("X-Forwarded-For") or request.headers.get("Forwarded")
            or request.headers.get("X-Real-IP")):
        return False
    net, lan_hosts = _lan_trust()
    host_ok = _host_is_loopback(request) or (bool(lan_hosts) and _host_name(request) in lan_hosts)
    if peer in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
        return host_ok
    gw = _docker_gateway()
    if gw and peer == gw:
        # Docker's userland proxy makes EVERY container on this host arrive as the gateway when it
        # dials the published LAN address; only the host's own loopback publish is the host.
        return _host_is_loopback(request)
    if net is None:
        return False
    try:
        addr = ipaddress.ip_address(peer)
    except ValueError:
        return False
    if getattr(addr, "ipv4_mapped", None):
        addr = addr.ipv4_mapped
    return addr in net and bool(lan_hosts) and _host_name(request) in lan_hosts


def _env_enabled(key):
    """Strict opt-in: unknown values are false, never implicitly enabled."""
    return (_env(key, "0") or "0").strip().lower() in ("1", "true", "yes")


def _no_store(response):
    """Prevent browsers and intermediary caches from retaining local diagnostics/tokens."""
    headers = getattr(response, "headers", None)
    if headers is not None:
        headers["Cache-Control"] = "no-store, private, max-age=0"
        headers["Pragma"] = "no-cache"
    return response


# --------------------------------------------------------------------------
# Control: start / stop daemons, enable / disable suite products
# --------------------------------------------------------------------------
#
# Only for direct loopback requests AND a loopback Host header (blocks DNS
# rebinding), with a same-origin Origin (blocks cross-site forms) and the
# per-process token rendered into the page (blocks everything else).
# Commands never come from the request: they are the service manager's own
# start/stop for a fixed unit name, or an operator-set CONSOLE_CTL_<ID>_START/STOP.

_CONTROL_TOKEN = secrets.token_urlsafe(32)
_STATE_PATH = Path(_env("CONSOLE_STATE_PATH") or str(BASE_DIR / "console_state.json"))
_state_lock = threading.Lock()

# product id -> URL prefixes gated when the product is disabled
PRODUCT_ROUTES = {
    "tempmail": ("/api/mailbox", "/api/messages"),
    "burn": ("/burn", "/api/burn"),
    "pay": ("/invoice", "/api/invoice"),
    "storage": ("/storage", "/api/storage"),
    "wormhole": ("/wormhole", "/api/wormhole"),
    "emerssh": ("/ssh-access", "/api/ssh"),
}

# daemon id -> candidate service / unit names, most specific first (fallback after the local CLI)
_SERVICE_NAMES = {
    "skywire": ["skywire", "skywire-visor"],
    "yggdrasil": ["yggdrasil"],
    "i2p": ["i2pd", "i2p"],
    "emercoin": ["emercoind", "emercoin"],
    "lbrtynet": ["lbrtynet-blackbox"],
}


def _load_state():
    try:
        data = json.loads(_STATE_PATH.read_text(encoding="utf-8"))
        return {"disabled": sorted({d for d in data.get("disabled", []) if d in PRODUCT_ROUTES})}
    except (OSError, ValueError, AttributeError):
        return {"disabled": []}


_state = _load_state()


def _save_state():
    tmp = _STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(_state, indent=2), encoding="utf-8")
    os.replace(tmp, _STATE_PATH)


def is_disabled(pid):
    return pid in _state["disabled"]


def _run(cmd, timeout=25):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return False, f"{cmd[0]} not found"
    except subprocess.TimeoutExpired:
        return False, "timed out"
    except OSError as exc:
        return False, str(exc)[:200]
    out = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
    return r.returncode == 0, out[-300:]


def _split(cmd):
    return shlex.split(cmd, posix=not _WIN)


def _denied(out):
    low = out.lower()
    return "failed 5" in low or "access is denied" in low or "accès refusé" in low or "acces refuse" in low


def _last_line(out):
    lines = [l.strip() for l in out.splitlines() if l.strip() and "reward config" not in l]
    return (lines[-1] if lines else out.strip())[:200]


def _win_elevate(exe, params, cwd=None):
    """Run exe through the Windows administrator prompt (UAC), hidden. No PowerShell."""
    import ctypes
    try:
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, cwd, 0)
    except Exception as exc:  # noqa: BLE001
        return False, f"elevation failed: {exc}"[:200]
    if r <= 32:
        return False, "administrator prompt declined" if r == 5 else f"elevation failed (code {r})"
    return True, "accepted at the admin prompt"


def _detach(cmd, cwd=None):
    kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL, "cwd": cwd}
    if _WIN:
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    try:
        subprocess.Popen(cmd, **kw)
        return True, "launched " + os.path.basename(cmd[0])
    except OSError as exc:
        return False, str(exc)[:200]


_UNITS = {}


def _service_name(cid):
    """Windows service or systemd unit for this daemon, or None. Cached."""
    if cid in _UNITS:
        return _UNITS[cid]
    name = None
    for cand in _SERVICE_NAMES.get(cid, []):
        if _WIN:
            ok, _out = _run(["sc.exe", "query", cand], timeout=5)
        else:
            ok, out = _run(["systemctl", "list-unit-files", f"{cand}.service", "--no-legend"], timeout=5)
            ok = ok and cand in out
        if ok:
            name = cand
            break
    _UNITS[cid] = name
    return name


def _svc(cid, action):
    name = _service_name(cid)
    if not name:
        return None
    if _WIN:
        ok, out = _run(["sc.exe", action, name])
        if not ok and ("1056" in out or "1062" in out):  # already running / not started
            return True, "already " + ("running" if action == "start" else "stopped")
        if not ok and _denied(out):
            return _win_elevate("sc.exe", f"{action} {name}")
        return ok, (f"sc {action} {name}" if ok else _last_line(out))
    ok, out = _run(["systemctl", "--no-ask-password", action, name])
    low = out.lower()
    if not ok and ("authentication" in low or "access denied" in low or "interactive" in low):
        return False, f"needs root — add a polkit rule, or run: sudo systemctl {action} {name}"
    return ok, (f"systemctl {action} {name}" if ok else _last_line(out))


def _skywire_action(action):
    sky = _tool("skywire")
    if action == "stop":
        if sky:
            ok, out = _run([sky, "cli", "visor", "halt"], timeout=20)
            if ok:
                return True, "skywire cli visor halt"
        r = _svc("skywire", "stop")
        if r:
            return r
        if _WIN:
            ok, out = _run(["taskkill", "/IM", "skywire.exe", "/T", "/F"])
            if ok:
                return True, "taskkill skywire.exe"
            if _denied(out):
                return _win_elevate("taskkill.exe", "/IM skywire.exe /T /F")
            return False, _last_line(out)
        return False, "visor did not answer halt and no skywire service found"
    # start: Windows runs the visor elevated (TUN needs admin). The config is regenerated with
    # `skywire cli config gen -r` (keeps the keys) only when it is missing or older than the binary:
    # skywire-autoconfig.bat dies on Windows replacing %ProgramData%\Skywire\skywire.conf
    # ("rename …: Access is denied", even elevated), so it never refreshes the config.
    if _WIN and sky:
        home = os.path.dirname(sky)
        steps = [f'cd /d "{home}"', '(if not exist "local\\logs" mkdir "local\\logs")']
        stale = _sky_config_stale(sky, os.path.join(home, "skywire-config.json"))
        if stale:
            print(f"[CONSOLE] skywire config {stale} — regenerating with skywire cli config gen -r")
            steps.append(f'"{sky}" cli config gen -r -p -i -o "skywire-config.json" > nul 2>> "local\\logs\\skywire_console.log"')
        steps.append(f'"{sky}" visor -c "skywire-config.json" --systray >> "local\\logs\\skywire_console.log" 2>&1')
        return _win_elevate("cmd.exe", "/c " + " & ".join(steps), home)
    r = _svc("skywire", "start")
    return r or (False, "no skywire service — run: skywire cli config gen -r, then start the visor")


def _sky_config_stale(sky, cfg):
    """Why the visor config needs regenerating ('' when it is current)."""
    try:
        with open(cfg, encoding="utf-8") as fh:
            have = (json.load(fh).get("version") or "").strip()
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "unreadable"
    try:
        r = subprocess.run([sky, "--version"], capture_output=True, text=True, timeout=15,
                           creationflags=_NOWIN, errors="replace")
        out = (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.SubprocessError):
        out = ""
    m = re.search(r"version\s+(v\d+(?:\.\d+)+)", out)
    if not m:
        return ""  # binary version unknown: leave the config alone
    return "" if have == m.group(1) else f"{have or 'unversioned'} < binary {m.group(1)}"


def _emercoin_action(action):
    if action == "stop":
        cli = _tool("emercoin-cli")
        if cli:
            ok, out = _run([cli, "-rpcclienttimeout=15", "stop"], timeout=25)
            if ok:
                return True, "emercoin-cli stop"
        r = _svc("emercoin", "stop")
        if r:
            return r
        if _WIN:  # graceful close of the Qt wallet, no /F
            ok, out = _run(["taskkill", "/IM", "emercoin-qt.exe"])
            return ok, ("taskkill emercoin-qt (graceful)" if ok else _last_line(out))
        return False, "emercoin-cli stop failed and no emercoind service found"
    r = _svc("emercoin", "start")
    if r:
        return r
    if _WIN and _tool("emercoin-qt"):
        return _detach([_tool("emercoin-qt")])
    if _tool("emercoind"):
        return _detach([_tool("emercoind"), "-daemon"])
    return False, "emercoin not found"


def _i2p_action(action):
    r = _svc("i2p", action)
    if r:
        return r
    exe = _tool("i2pd")
    if action == "start" and exe:
        return _detach([exe], os.path.dirname(exe))
    if action == "stop" and _WIN:
        ok, out = _run(["taskkill", "/IM", "i2pd.exe", "/T"])
        return ok, ("taskkill i2pd" if ok else _last_line(out))
    return False, "i2pd not found"


def _custom(cid, action):
    cmd = _env(f"CONSOLE_CTL_{cid.upper()}_{action.upper()}")
    if not cmd:
        return None
    if action == "start":
        return _detach(_split(cmd))
    ok, out = _run(_split(cmd))
    return ok, ("custom command" if ok else _last_line(out))


def _service_action(cid, action):
    r = _custom(cid, action)
    if r:
        return r
    if cid == "skywire":
        return _skywire_action(action)
    if cid == "emercoin":
        return _emercoin_action(action)
    if cid == "i2p":
        return _i2p_action(action)
    r = _svc(cid, action)  # yggdrasil (service), lbrtynet (systemd)
    return r or (False, f"no service found — set CONSOLE_CTL_{cid.upper()}_{action.upper()}")


def _daemon_state(cid):
    if cid == "lbrtynet":
        return _detect_lbrtynet(_process_names())
    return _probe_daemon(cid)


def _settle(cid, want_live, timeout):
    """Wait until the daemon really is up / down. Returns its last probed state."""
    end = time.time() + timeout
    while True:
        st = _daemon_state(cid)
        live = st["state"] == "live"
        # a bare process is not "up": Skywire's visor exists for ~20 s before a config crash.
        # Wait for its port; at timeout a live process is still reported as running.
        settled = (live and st.get("via") != "process") if want_live else not live
        if settled or time.time() >= end:
            return st
        time.sleep(1.0)


def _win_reserved(cid):
    """Windows: name the daemon's ports that fall inside a TCP exclusion range.

    WinNAT / Hyper-V (Docker, WSL) reserves blocks out of the dynamic port range; a daemon
    then dies with 'bind: … forbidden by its access permissions' (WSAEACCES). Administered
    exclusions (*) are the operator's own reservations and stay bindable, so they are skipped.
    """
    if not _WIN:
        return ""
    try:
        out = _quiet(["netsh", "interface", "ipv4", "show", "excludedportrange", "protocol=tcp"], 5)
    except (OSError, subprocess.SubprocessError):
        return ""
    ranges = [(int(a), int(b)) for a, b, star in re.findall(r"^\s*(\d+)\s+(\d+)\s*(\*?)\s*$", out, re.M) if not star]
    hits = []
    for ep in _DEFAULT_PROBES.get(cid, {}).get("tcp", []):
        port = int(ep.rsplit(":", 1)[1])
        for a, b in ranges:
            if a <= port <= b:
                hits.append(f"port {port} is reserved by Windows (excluded range {a}–{b}, WinNAT / Hyper-V)")
    return "; ".join(hits)


def _backend_label(cid):
    if _env(f"CONSOLE_CTL_{cid.upper()}_START") or _env(f"CONSOLE_CTL_{cid.upper()}_STOP"):
        return "custom command"
    svc = _service_name(cid)
    if cid == "skywire" and _tool("skywire"):
        return "skywire cli visor halt · config gen (if stale) + visor" + (" (admin prompt)" if _WIN else "")
    if cid == "emercoin" and _tool("emercoin-cli"):
        return "emercoin-cli stop · " + ("emercoin-qt" if _WIN else "emercoind")
    if svc:
        return (f"Windows service {svc} (admin prompt)" if _WIN else f"systemd {svc}.service")
    if cid == "i2p" and _tool("i2pd"):
        return "i2pd"
    return None


def _controls(deps):
    """Which actions each component offers here (drawn as buttons)."""
    out = {}
    for cid in _SERVICE_NAMES:
        label = _backend_label(cid)
        if label:
            out[cid] = {"start": True, "stop": True, "backend": label}
        else:
            out[cid] = {"start": False, "stop": False, "backend": ""}
    smtp = bool(deps.get("smtp_available")) and bool(MAIL_DOMAIN)
    out["tempmail"] = {"start": smtp, "stop": False,
                       "backend": "SMTP start only; stop lifecycle is not implemented" if smtp
                       else "aiosmtpd not installed" if MAIL_DOMAIN else "needs MAIL_DOMAIN"}
    for pid in PRODUCT_ROUTES:
        out.setdefault(pid, {})["toggle"] = True
        out[pid]["enabled"] = not is_disabled(pid)
    return out


# --------------------------------------------------------------------------
# Server output for the console's terminal drawer
# --------------------------------------------------------------------------
# stdout / stderr are teed into a ring buffer (last 500 lines). Lines still reach
# the real streams. Served only with the same checks as the controls: the log
# can hold addresses and mailbox names.

_LOG = collections.deque(maxlen=500)
_log_lock = threading.Lock()
_log_seq = [0]
_LOG_SKIP = ("/api/console/log", "/api/console/status")  # the console's own polling would flood it


def _log_line(line):
    line = line.rstrip("\r")
    if not line.strip() or any(s in line for s in _LOG_SKIP):
        return
    with _log_lock:
        _log_seq[0] += 1
        _LOG.append((_log_seq[0], time.time(), line[:600]))


class _Tee:
    def __init__(self, stream, err):
        self._s, self._buf, self._lock, self.err = stream, "", threading.Lock(), err

    def write(self, s):
        if self._s is not None:
            try:
                self._s.write(s)
            except Exception:
                pass
        with self._lock:
            self._buf += s
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                _log_line(line)
        return len(s)

    def flush(self):
        if self._s is not None:
            try:
                self._s.flush()
            except Exception:
                pass

    def __getattr__(self, name):
        return getattr(self._s, name)


def _install_tee():
    if not isinstance(sys.stdout, _Tee):
        sys.stdout = _Tee(sys.stdout, False)
    if not isinstance(sys.stderr, _Tee):
        sys.stderr = _Tee(sys.stderr, True)


def _control_allowed(request):
    return _env_enabled("CONSOLE_CONTROL") and _is_local_request(request)


def _redteam_allowed(request):
    return redteam_console.enabled() and _is_local_request(request)


def _redteam_gate(request, write, token_from_query=False):
    """Red Team tab: loopback client + loopback Host + page token (+ same Origin to act)."""
    jsonify = _deps_ref["jsonify"]
    if not _redteam_allowed(request):
        return jsonify({"error": "forbidden"}), 403
    if write:
        origin = request.headers.get("Origin")
        if not origin or origin.rstrip("/") not in (f"http://{request.host}", f"https://{request.host}"):
            return jsonify({"error": "bad_origin"}), 403
    sent = request.args.get("t", "") if token_from_query else request.headers.get("X-Console-Token", "")
    if not hmac.compare_digest(sent, _CONTROL_TOKEN):
        return jsonify({"error": "bad_token"}), 403
    return None


_deps_ref = {}


def register(app, deps: dict):
    jsonify = deps["jsonify"]
    request = deps["request"]
    render_template = deps.get("render_template")
    rate_ok = deps["_rate_ok"]
    rate_key = deps["_rate_key"]
    started_at = time.time()
    _install_tee()
    _deps_ref.update(deps)
    redteam_console.register(app, deps, _redteam_gate, _CONTROL_TOKEN)
    mesh.register(app, deps, _is_local_request)

    @app.before_request
    def _console_product_gate():
        if not _state["disabled"]:
            return None
        path = request.path
        for pid in _state["disabled"]:
            if any(path == p or path.startswith(p + "/") for p in PRODUCT_ROUTES[pid]):
                if path.startswith("/api/"):
                    return jsonify({"error": "product_disabled", "product": pid}), 503
                return ("<!doctype html><meta charset=utf-8><title>Disabled</title>"
                        "<p style='font-family:sans-serif;padding:2rem'>This NESS product is "
                        "disabled by the operator.</p>", 503)
        return None

    @app.route("/console")
    def console_page():
        token = _CONTROL_TOKEN if (_control_allowed(request) or _redteam_allowed(request)) else ""
        mtoken = mesh.TOKEN if _is_local_request(request) else ""
        if render_template:
            html = render_template("console.html", control_token=token, mesh_token=mtoken)
        else:
            html = (BASE_DIR / "templates" / "console.html").read_text(encoding="utf-8")
            html = re.sub(r"\{\{\s*control_token\s*\}\}", token, html)
            html = re.sub(r"\{\{\s*mesh_token\s*\}\}", mtoken, html)
        return html, 200, {"Cache-Control": "no-store, private, max-age=0", "Pragma": "no-cache"}

    @app.route("/api/console/status", methods=["GET"])
    def console_status():
        if not rate_ok(rate_key("console_status"), limit=60, window=60):
            return jsonify({"error": "rate_limited"}), 429
        disabled = list(_state["disabled"])
        public = _env_enabled("CONSOLE_PUBLIC_PROBES")
        if not public and not _is_local_request(request):
            return _no_store(jsonify({"probes": False, "components": {}, "checked_at": None,
                                      "control": False, "controls": {}, "suite": {"disabled": disabled}}))
        now = time.time()
        fresh = request.args.get("fresh") == "1"
        with _cache_lock:
            if fresh or _cache["data"] is None or now - _cache["at"] > _CACHE_TTL:
                _cache["data"] = _detect(deps)
                _cache["at"] = now
            data, at = _cache["data"], _cache["at"]
        allowed = _control_allowed(request)
        return _no_store(jsonify({
            "probes": True, "components": data, "checked_at": int(at),
            "control": allowed, "controls": _controls(deps) if allowed else {},
            "suite": {"uptime": int(now - started_at), "http_port": deps.get("http_port"),
                      "disabled": disabled},
        }))

    @app.route("/api/console/log", methods=["GET"])
    def console_log():
        if not _control_allowed(request):
            return jsonify({"error": "forbidden"}), 403
        if not hmac.compare_digest(request.headers.get("X-Console-Token", ""), _CONTROL_TOKEN):
            return jsonify({"error": "bad_token"}), 403
        try:
            since = int(request.args.get("since", "0"))
        except ValueError:
            since = 0
        with _log_lock:
            lines = [{"n": n, "t": int(t), "s": s} for n, t, s in _LOG if n > since]
            last = _log_seq[0]
        return _no_store(jsonify({"lines": lines, "last": last}))

    @app.route("/api/console/control", methods=["POST"])
    def console_control():
        if not _control_allowed(request):
            return jsonify({"error": "forbidden"}), 403
        origin = request.headers.get("Origin")
        if not origin or origin.rstrip("/") not in (f"http://{request.host}", f"https://{request.host}"):
            return _no_store(jsonify({"error": "bad_origin"})), 403
        if not hmac.compare_digest(request.headers.get("X-Console-Token", ""), _CONTROL_TOKEN):
            return jsonify({"error": "bad_token"}), 403
        if not rate_ok(rate_key("console_control"), limit=20, window=60):
            return jsonify({"error": "rate_limited"}), 429
        body = request.get_json(silent=True) or {}
        cid, action = str(body.get("id", "")), str(body.get("action", ""))

        if action in ("enable", "disable"):
            if cid not in PRODUCT_ROUTES:
                return jsonify({"error": "not_toggleable"}), 400
            with _state_lock:
                dis = set(_state["disabled"])
                if action == "enable":
                    dis.discard(cid)
                else:
                    dis.add(cid)
                _state["disabled"] = sorted(dis)
                try:
                    _save_state()
                except OSError as exc:
                    return jsonify({"ok": False, "message": f"could not save state: {exc}"}), 500
            ok, msg = True, action + "d"
        elif action in ("start", "stop"):
            if cid == "tempmail":
                if not MAIL_DOMAIN:
                    ok, msg = False, "mail needs a domain of your own (MAIL_DOMAIN)"
                elif not deps.get("smtp_available"):
                    ok, msg = False, "aiosmtpd not installed (pip install aiosmtpd)"
                elif action == "start":
                    if deps["smtp_port"]():
                        ok, msg = True, "already running"
                    else:
                        threading.Thread(target=deps["smtp_start"], daemon=True).start()
                        for _ in range(20):
                            time.sleep(0.1)
                            if deps["smtp_port"]():
                                break
                        port = deps["smtp_port"]()
                        ok, msg = bool(port), (f"listening on {port}" if port else "could not bind — see server log")
                else:
                    return _no_store(jsonify({"error": "smtp_stop_unavailable",
                                              "message": "SMTP stop is unavailable until a safe lifecycle is implemented."})), 501
            elif cid in _SERVICE_NAMES:
                if not _backend_label(cid):
                    ok, msg = False, "not installed here"
                else:
                    ok, msg = _service_action(cid, action)
                    if ok:  # report what really happened, not just that a command ran
                        want = action == "start"
                        wait = 45 if want else 30
                        st = _settle(cid, want, wait)
                        if (st["state"] == "live") == want:
                            msg += " → " + (f"running · {st['via']}" if want else "stopped")
                        else:
                            ok = False
                            msg += f" → {'not running' if want else 'still running'} after {wait}s"
                            if want:
                                held = _win_reserved(cid)
                                if held:
                                    msg += " · " + held
            else:
                return jsonify({"error": "not_controllable"}), 400
        else:
            return jsonify({"error": "bad_action"}), 400

        print(f"[CONSOLE] {action} {cid}: {'ok' if ok else 'FAILED'} — {msg}", flush=True)
        with _cache_lock:
            _cache["data"] = None  # next status call re-probes
        return _no_store(jsonify({"ok": ok, "message": msg}))


_MACHINE_CACHE = {}


def _machine_cached():
    if "v" not in _MACHINE_CACHE:
        _MACHINE_CACHE["v"] = _detect_machine()
    return _MACHINE_CACHE["v"]
