"""[hub] NESS over the Skywire mesh: this box's console, reached by its owner from anywhere, and
invites for friends. No accounts, no passwords: identity is the caller's Skywire public key.

How a request gets here
  Skywire's Skynet publishes 127.0.0.1:SUITE_MESH_PORT as <this visor's pk>.skynet:SUITE_MESH_PORT
  with --inject-pk: the visor authenticates the caller over the mesh and passes its key as the
  X-Skywire-Remote-PK header, removing any copy the caller sent (skywire cli skynet port add --help).
  A phone needs nothing installed: the browser visor at skywire.dev opens the site in a tab.

Who may do what (decided here, nowhere else)
  - only the loopback mesh listener trusts X-Skywire-Remote-PK; the main listener deletes it
  - every mesh request gets a peer address that can never be loopback (100::, RFC 6666 discard),
    so no loopback trust anywhere in the suite applies to the mesh, whatever Host it claims
  - owners: the full console, like this machine itself. Guests: the node card. Anyone else: the
    node card, and pairing with a one-time code (15 minutes, single use, stored only as a hash)
  - codes are made on this machine (console, or `python3 mesh.py code`) or by an owner

State: mesh_peers.json next to the suite (mode 600), or MESH_STATE_PATH.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATE_PATH = Path(os.environ.get("MESH_STATE_PATH") or str(BASE_DIR / "mesh_peers.json"))
PK_RE = re.compile(r"^0[23][0-9a-f]{64}$")
MESH_PEER = "100::"           # RFC 6666 discard prefix: never loopback, never a real peer
CODE_TTL = 15 * 60
ROLES = ("owner", "guest")
HEADER = "HTTP_X_SKYWIRE_REMOTE_PK"

_lock = threading.Lock()
# Rendered into the console page for this machine and for owners; required (with a same Origin) to
# make codes or revoke. Separate from CONSOLE_CONTROL: pairing is not service control.
TOKEN = secrets.token_urlsafe(32)


# ---------------------------------------------------------------- state

def _load() -> dict:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("peers", {})      # pk -> {"role", "label", "added"}
    data.setdefault("codes", {})      # sha256(code) -> {"role", "exp", "label"}
    return data


def _save(data: dict) -> None:
    tmp = STATE_PATH.with_suffix(".tmp")
    old = os.umask(0o077)
    try:
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, STATE_PATH)
    finally:
        os.umask(old)


def _h(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def new_code(role: str, label: str = "") -> dict:
    if role not in ROLES:
        raise ValueError("role must be owner or guest")
    code = secrets.token_urlsafe(12)
    now = int(time.time())
    with _lock:
        data = _load()
        data["codes"] = {k: v for k, v in data["codes"].items() if v.get("exp", 0) > now}
        data["codes"][_h(code)] = {"role": role, "exp": now + CODE_TTL, "label": label[:40]}
        _save(data)
    return {"code": code, "role": role, "expires": now + CODE_TTL}


def redeem(code: str, pk: str) -> str | None:
    """Single use: the code is gone whether it worked or had expired."""
    pk = (pk or "").lower()
    if not PK_RE.match(pk) or not code or len(code) > 64:
        return None
    now = int(time.time())
    with _lock:
        data = _load()
        entry = data["codes"].pop(_h(code), None)
        if not entry or entry.get("exp", 0) <= now:
            _save(data)
            return None
        current = data["peers"].get(pk, {}).get("role")
        role = "owner" if "owner" in (entry["role"], current) else "guest"
        data["peers"][pk] = {"role": role, "label": entry.get("label", ""), "added": now}
        _save(data)
    return role


def role_of(pk: str | None) -> str | None:
    if not pk:
        return None
    return _load()["peers"].get(pk.lower(), {}).get("role")


def peers() -> dict:
    return _load()["peers"]


def revoke(pk: str) -> bool:
    with _lock:
        data = _load()
        gone = data["peers"].pop((pk or "").lower(), None) is not None
        if gone:
            _save(data)
    return gone


# ---------------------------------------------------------------- this visor

def _env(key: str, default: str = "") -> str:
    return os.environ.get(key) or default


def mesh_port() -> int:
    try:
        return int(_env("SUITE_MESH_PORT", "0"))
    except ValueError:
        return 0


def visor_pk() -> str:
    """This box's Skywire key, from its own visor (RPC on the hub's CLI port)."""
    env = dict(os.environ)
    if _env("SKYWIRE_CLI_PORT"):
        env["SKYWIRE_RPC"] = f"localhost:{_env('SKYWIRE_CLI_PORT')}"
    for cmd in (["skywire", "cli", "visor", "pk"], ["skywire-cli", "visor", "pk"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=10, env=env).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        m = re.search(r"\b0[23][0-9a-f]{64}\b", out or "")
        if m:
            return m.group(0)
    return ""


def skynet_name(pk: str) -> str:
    """<key>.skynet as browsers can use it: the 33-byte key in base32 (RFC 4648, lowercase, no
    padding) is 53 characters, a valid DNS label; the 66-character hex form is not (max 63), and
    browsers and HTTP servers refuse it. Skywire's own links use this form."""
    try:
        raw = bytes.fromhex(pk)
    except ValueError:
        return ""
    return base64.b32encode(raw).decode("ascii").rstrip("=").lower() + ".skynet"


def wallet_node(pk: str) -> str:
    """The address a Skywire wallet names as its NESS node (Settings -> Nodes), or "" when not served."""
    try:
        import nessnode
    except ImportError:
        return ""
    port = nessnode.port()
    return f"{pk}:{port}" if pk and port and nessnode.mode() != "off" and nessnode.node_url() else ""


def links(pk: str, path: str = "/mesh") -> dict:
    """How to open this box's page from anywhere: the browser visor (nothing to install), or a
    native visor with Skywire's resolving proxy (skywire cli visor proxies set dmsg on)."""
    port = mesh_port()
    if not pk or not port:
        return {}
    name = skynet_name(pk)
    if not name:
        return {}
    site = f"{name}:{port}{path}"
    return {"browser": f"https://skywire.dev/?skynet={site}&kiosk=1", "skynet": f"http://{site}"}


# ---------------------------------------------------------------- WSGI: who is asking

class StripMeshHeader:
    """The main listener: a caller can never claim a mesh identity there."""

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        environ.pop(HEADER, None)      # ness.mesh* keys never come from a client: only MeshListener sets them
        return self.app(environ, start_response)


class MeshListener:
    """The loopback port Skynet forwards to: only requests that carry the visor's injected key."""

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        pk = (environ.pop(HEADER, "") or "").strip().lower()
        if not PK_RE.match(pk):
            body = b"This port is reached through Skywire only (skynet, --inject-pk).\n"
            start_response("403 Forbidden", [("Content-Type", "text/plain"), ("Content-Length", str(len(body)))])
            return [body]
        environ["ness.mesh"] = True
        environ["ness.mesh_pk"] = pk
        environ["REMOTE_ADDR"] = MESH_PEER
        for k in ("HTTP_X_FORWARDED_FOR", "HTTP_FORWARDED", "HTTP_X_REAL_IP", "HTTP_X_FORWARDED_PROTO"):
            environ.pop(k, None)
        return self.app(environ, start_response)


def request_pk(request) -> str | None:
    env = getattr(request, "environ", None) or {}
    return env.get("ness.mesh_pk") if env.get("ness.mesh") else None


def is_mesh(request) -> bool:
    return bool((getattr(request, "environ", None) or {}).get("ness.mesh"))


def is_owner(request) -> bool:
    return role_of(request_pk(request)) == "owner"


def start_listener(app, port: int) -> bool:
    """Serve the same app on 127.0.0.1:port for Skynet. Loopback only, always."""
    if not port:
        return False
    try:
        from werkzeug.serving import make_server
    except ImportError:
        print("[MESH] werkzeug missing: no mesh listener")
        return False
    try:
        srv = make_server("127.0.0.1", port, MeshListener(app), threaded=True)
    except OSError as exc:
        print(f"[MESH] cannot listen on 127.0.0.1:{port}: {exc}")
        return False
    threading.Thread(target=srv.serve_forever, daemon=True, name="ness-mesh").start()
    print(f"  Mesh             : 127.0.0.1:{port} (Skynet, owner/guest by Skywire key)")
    return True


# ---------------------------------------------------------------- pages and API

_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>NESS node</title>
<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#0b0f14">
<style>body{{margin:0;font:16px/1.5 system-ui,sans-serif;background:#0b0f14;color:#e6edf3}}
main{{max-width:30rem;margin:12vh auto;padding:0 1.25rem}}h1{{font-size:1.6rem;margin:.2rem 0}}
.pk{{font:12px ui-monospace,monospace;word-break:break-all;opacity:.7}}.ok{{color:#3fb950}}
.card{{background:#141b24;border:1px solid #233;border-radius:14px;padding:1.2rem 1.3rem;margin-top:1.2rem}}
a{{color:#79c0ff}}</style>
<main><div style="font-size:2.4rem">◈</div><h1>NESS node</h1><div class="pk">{pk}</div>
<div class="card">{body}</div></main></html>"""


def _page(pk: str, body: str, status: int = 200):
    return _PAGE.format(pk=html.escape(pk or ""), body=body), status, {
        "Cache-Control": "no-store, private, max-age=0", "Content-Type": "text/html; charset=utf-8"}


def register(app, deps, allowed) -> None:
    """Routes. allowed(request): this machine, or an owner over the mesh (console._is_local_request)."""
    from flask import jsonify, redirect, request
    import hmac

    if hasattr(app, "wsgi_app"):
        app.wsgi_app = StripMeshHeader(app.wsgi_app)

    def _no_store(resp):
        resp.headers["Cache-Control"] = "no-store, private, max-age=0"
        return resp

    def _act_ok():
        if not allowed(request):
            return False
        origin = (request.headers.get("Origin") or "").rstrip("/")
        if origin not in (f"http://{request.host}", f"https://{request.host}"):
            return False
        return hmac.compare_digest(request.headers.get("X-Mesh-Token", ""), TOKEN)

    @app.route("/mesh")
    def mesh_home():
        if not is_mesh(request):
            return redirect("/console")
        role = role_of(request_pk(request))
        if role == "owner":
            return redirect("/console")
        if role == "guest":
            body = ("<p class=ok>You are a guest of this NESS node.</p>"
                    "<p>Its owner invited your Skywire key. The suite is open to you:</p>"
                    "<p><a href='/'>Open the NESS Suite</a></p>"
                    "<p><a href='/voip'>NESS Voice: video calls</a></p>")
            node = wallet_node(visor_pk())
            if node:
                body += ("<p style='opacity:.85;font-size:.9em'>Your NESS wallet in Skywire can use this node: "
                         "in the wallet's Settings, Nodes, for Privateness, enter <code>" + html.escape(node) + "</code>. "
                         "Your keys stay in your browser; the node only reads the chain and sends what you signed "
                         "(once Skywire's wallet lists Privateness: proposed to Skycoin, not merged yet).</p>")
        else:
            body = ("<p>This NESS node has an owner.</p><p>Ask them for an invite: they show you a "
                    "QR code, you scan it, and this page opens again with you on it.</p>"
                    "<p style='opacity:.7;font-size:.9em'>Were you its owner on this phone? Your browser "
                    "gave you a new Skywire key (its storage for skywire.dev was cleared). Pair again "
                    "from the console on the node or your LAN.</p>")
        return _page(visor_pk(), body)

    @app.route("/mesh/pair/<code>")
    def mesh_pair(code):
        if not is_mesh(request):
            return _page("", "<p>Pairing works over Skywire only: open the link from the QR code.</p>", 404)
        role = redeem(code, request_pk(request))
        if role == "owner":
            return redirect("/console")
        if role == "guest":
            return redirect("/mesh")
        return _page(visor_pk(), "<p>This code expired or was already used. Ask for a new one.</p>", 410)

    @app.route("/api/console/mesh", methods=["GET"])
    def mesh_status():
        if not allowed(request):
            return _no_store(jsonify({"error": "forbidden"})), 403
        pk = visor_pk()
        return _no_store(jsonify({
            "pk": pk, "port": mesh_port(), "links": links(pk), "wallet_node": wallet_node(pk),
            "you": request_pk(request),
            "peers": [{"pk": k, **v} for k, v in sorted(peers().items(), key=lambda kv: kv[1].get("added", 0))],
        }))

    @app.route("/api/console/mesh/code", methods=["POST"])
    def mesh_code():
        if not _act_ok():
            return _no_store(jsonify({"error": "forbidden"})), 403
        body = request.get_json(silent=True) or {}
        role = body.get("role", "guest")
        if role not in ROLES:
            return jsonify({"error": "bad_role"}), 400
        c = new_code(role, str(body.get("label", ""))[:40])
        pk = visor_pk()
        return _no_store(jsonify({**c, "pk": pk, "links": links(pk, f"/mesh/pair/{c['code']}")}))

    @app.route("/api/console/mesh/revoke", methods=["POST"])
    def mesh_revoke():
        if not _act_ok():
            return _no_store(jsonify({"error": "forbidden"})), 403
        pk = str((request.get_json(silent=True) or {}).get("pk", ""))
        if pk.lower() == (request_pk(request) or ""):
            return jsonify({"error": "cannot_revoke_yourself"}), 400
        return _no_store(jsonify({"revoked": revoke(pk)}))


# ---------------------------------------------------------------- CLI (run on the box itself)

def _cli(argv: list[str]) -> int:
    """python3 mesh.py code [owner|guest] [label]   -> JSON with the code and the links
       python3 mesh.py peers | revoke <pk> | pk"""
    cmd = argv[0] if argv else ""
    if cmd == "code":
        role = argv[1] if len(argv) > 1 else "owner"
        c = new_code(role, argv[2] if len(argv) > 2 else "")
        pk = visor_pk()
        print(json.dumps({**c, "pk": pk, "links": links(pk, f"/mesh/pair/{c['code']}")}))
        return 0
    if cmd == "peers":
        print(json.dumps(peers(), indent=1)); return 0
    if cmd == "revoke" and len(argv) > 1:
        print("revoked" if revoke(argv[1]) else "not found"); return 0
    if cmd == "pk":
        print(visor_pk() or "(no visor answering)"); return 0
    print(_cli.__doc__); return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
