"""The Privateness (NESS) node API for Skywire wallets: read the chain, inject a signed transaction.

Skywire's tab wallet (skywire.dev, or any visor's dashboard) keeps the keys in the browser and signs
there; it only needs a node to read balances and outputs and to broadcast the transaction it signed.
This listener is that node for it, over the mesh:

    wallet in the tab --dmsg/skynet--> <this visor's key>:NESS_WALLET_MESH_PORT
        --> 127.0.0.1:NESS_WALLET_MESH_PORT (here, the visor injects the caller's key)
        --> 127.0.0.1:PRIVATENESS_PORT_RPC (the NESS node, API sets READ,STATUS,TXN)

Only the paths a wallet uses pass (an allowlist), never a wallet, seed, network-control or storage
endpoint; the node itself has none of those sets enabled either. Who may use it:

    NESS_WALLET_MESH=paired (default)  Skywire keys paired with this node (owner or guest, mesh.py)
    NESS_WALLET_MESH=open              any Skywire key: a public NESS node for every tab wallet
    NESS_WALLET_MESH=off               not served

The listener is loopback only and answers only requests that carry the key Skywire injects
(mesh.MeshListener), so nothing on this machine or the LAN reaches it without the mesh.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

import mesh

# path after /api/v1/ or /api/v2/ -> methods a wallet may use
ALLOW = {
    "v1": {
        "health": "GET", "version": "GET", "csrf": "GET",
        "blockchain/metadata": "GET", "blockchain/progress": "GET",
        "block": "GET", "blocks": "GET POST", "last_blocks": "GET",
        "network/connections": "GET",
        "pendingTxs": "GET", "transaction": "GET", "transactions": "GET POST", "transactions/num": "GET",
        "rawtx": "GET", "outputs": "GET POST", "balance": "GET POST", "uxout": "GET",
        "address_uxouts": "GET", "coinSupply": "GET", "richlist": "GET", "addresscount": "GET",
        "injectTransaction": "POST",
    },
    "v2": {
        "transaction": "POST", "transaction/verify": "POST", "address/verify": "POST",
        "transactions": "GET POST",
    },
}
PATH_RE = re.compile(r"^/api/(v[12])/([A-Za-z_/]+)$")
MAX_BODY = 64 * 1024          # the node's own limit for a transaction is 32 KiB
RATE = 240                     # requests per key per minute
TIMEOUT = 20

_hits: dict[str, list[float]] = {}
_lock = threading.Lock()


def mode() -> str:
    m = (os.environ.get("NESS_WALLET_MESH") or "paired").strip().lower()
    return m if m in ("paired", "open", "off") else "paired"


def port() -> int:
    try:
        return int(os.environ.get("NESS_WALLET_MESH_PORT") or 0)
    except ValueError:
        return 0


def node_url() -> str:
    rpc = (os.environ.get("PRIVATENESS_PORT_RPC") or "").strip()
    return f"http://127.0.0.1:{rpc}" if rpc.isdigit() else ""


def allowed(method: str, path: str) -> bool:
    m = PATH_RE.match(path)
    return bool(m) and method in ALLOW.get(m.group(1), {}).get(m.group(2), "").split()


def _rate_ok(pk: str) -> bool:
    now = time.monotonic()
    with _lock:
        hits = [t for t in _hits.get(pk, []) if now - t < 60]
        if len(hits) >= RATE:
            _hits[pk] = hits
            return False
        hits.append(now)
        _hits[pk] = hits
        if len(_hits) > 4096:   # forget keys idle for a minute
            for k in [k for k, v in _hits.items() if not v or now - v[-1] >= 60]:
                _hits.pop(k, None)
    return True


def _node(method: str, url: str, body: bytes | None, ctype: str, csrf: str = "") -> tuple[int, str, bytes]:
    headers = {"Host": url.split("/")[2]}
    if ctype:
        headers["Content-Type"] = ctype
    if csrf:
        headers["X-CSRF-Token"] = csrf
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.headers.get("Content-Type", "application/json"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", "text/plain"), e.read()


def _csrf(base: str) -> str:
    status, _, body = _node("GET", base + "/api/v1/csrf", None, "")
    if status != 200:
        return ""
    try:
        return json.loads(body).get("csrf_token", "")
    except ValueError:
        return ""


def _reply(start_response, status: int, ctype: str, body: bytes):
    reason = {200: "OK", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
              413: "Payload Too Large", 429: "Too Many Requests", 502: "Bad Gateway",
              503: "Service Unavailable"}.get(status, "Status")
    start_response(f"{status} {reason}", [("Content-Type", ctype), ("Content-Length", str(len(body))),
                                          ("Cache-Control", "no-store")])
    return [body]


def app(environ, start_response):
    """WSGI app behind mesh.MeshListener: environ carries ness.mesh_pk, the caller's Skywire key."""
    pk = environ.get("ness.mesh_pk", "")
    text = "text/plain; charset=utf-8"
    if mode() == "off":
        return _reply(start_response, 404, text, b"no NESS node here\n")
    if mode() == "paired" and mesh.role_of(pk) is None:
        return _reply(start_response, 403, text,
                      b"this NESS node serves its paired Skywire keys only: ask its owner for an invite\n")
    base = node_url()
    if not base:
        return _reply(start_response, 503, text, b"no NESS node configured (PRIVATENESS_PORT_RPC)\n")
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = environ.get("PATH_INFO", "")
    if not allowed(method, path):
        return _reply(start_response, 404 if not PATH_RE.match(path) else 405, text,
                      b"not a wallet endpoint of this node\n")
    if not _rate_ok(pk):
        return _reply(start_response, 429, text, b"too many requests: slow down\n")
    body = None
    if method == "POST":
        try:
            size = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            size = 0
        if size > MAX_BODY:
            return _reply(start_response, 413, text, b"request too large\n")
        body = environ["wsgi.input"].read(size) if size else b""
    qs = environ.get("QUERY_STRING", "")
    url = base + path + ("?" + qs if qs else "")
    try:
        # the node checks CSRF on POST; the token is the node's, fetched here (nothing of the caller's is sent)
        csrf = _csrf(base) if method == "POST" else ""
        status, ctype, out = _node(method, url, body, environ.get("CONTENT_TYPE", "") if body is not None else "", csrf)
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return _reply(start_response, 502, text, f"NESS node unreachable: {exc}\n".encode())
    return _reply(start_response, status, ctype, out)


def start_listener() -> bool:
    """127.0.0.1:NESS_WALLET_MESH_PORT for Skynet (--inject-pk). Loopback only, always."""
    p = port()
    if not p or mode() == "off" or not node_url():
        return False
    try:
        from werkzeug.serving import make_server
        srv = make_server("127.0.0.1", p, mesh.MeshListener(app), threaded=True)
    except (ImportError, OSError) as exc:
        print(f"[NESS-WALLET] cannot listen on 127.0.0.1:{p}: {exc}")
        return False
    threading.Thread(target=srv.serve_forever, daemon=True, name="ness-wallet-mesh").start()
    print(f"  NESS wallet node : 127.0.0.1:{p} -> {node_url()} (Skynet, {mode()})")
    return True
