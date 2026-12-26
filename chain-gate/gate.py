#!/usr/bin/env python3
"""chain-gate: what the layers above get to see of Emercoin Core (layer 0).

Core knows one kind of login, and it opens everything, the wallet included. So only this gate holds
that login. Everybody else asks here, on 127.0.0.1:$CHAIN_GATE_PORT, in the same JSON-RPC:

  anyone in the hub's network   reads public chain data (READ below)
  with $CHAIN_GATE_TOKEN        also writes names that start with $CHAIN_GATE_WRITE_PREFIX (ssh:),
                                at most $CHAIN_GATE_WRITES_PER_DAY a day

No wallet, no balance, no keys, no sending, no other names. What is not listed is refused.

$CHAIN_GATE_SOCKET: the same gate as a file, for a container outside the hub's network. Reading only.
"""
import base64, hmac, json, os, re, socket, sys, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def need(name):
    return os.environ.get(name) or sys.exit("[chain-gate] %s is not set" % name)


CORE = "http://127.0.0.1:%d/" % int(need("EMERCOIN_PORT_RPC"))
COOKIE = os.environ.get("EMERCOIN_COOKIE_FILE", "")      # else user and password
LOGIN = "" if COOKIE else need("EMERCOIN_RPC_USER") + ":" + need("EMERCOIN_RPC_PASS")
SOCKET = os.environ.get("CHAIN_GATE_SOCKET", "")
PORT = int(need("CHAIN_GATE_PORT"))
TOKEN = os.environ.get("CHAIN_GATE_TOKEN", "")
PREFIX = os.environ.get("CHAIN_GATE_WRITE_PREFIX", "ssh:")
PER_DAY = int(os.environ.get("CHAIN_GATE_WRITES_PER_DAY", "200"))

TEXT, NUMBER = (str,), (int, float)
# method: the types of its parameters. More of them, or others, are refused.
READ = {
    "getblockcount": (), "getblockchaininfo": (), "getinfo": (), "getnetworkinfo": (),
    "getconnectioncount": (), "name_mempool": (),
    "getblockhash": (NUMBER,), "getblock": (TEXT, NUMBER + (bool,)), "getblockheader": (TEXT, (bool,)),
    "name_show": (TEXT, TEXT, TEXT), "name_history": (TEXT, (bool,), TEXT), "name_scan": (TEXT, NUMBER, NUMBER, TEXT),
    "name_filter": (TEXT, NUMBER, NUMBER, NUMBER, TEXT, TEXT),
}
WRITE = {"name_new": (TEXT, TEXT, NUMBER), "name_update": (TEXT, TEXT, NUMBER), "name_delete": (TEXT,)}
# These two also tell about the wallet or the machine's addresses: only these fields pass
ONLY = {
    "getinfo": ("fullversion", "version", "protocolversion", "blocks", "connections", "pow-difficulty", "pos-difficulty", "testnet", "moneysupply"),
    "getnetworkinfo": ("version", "subversion", "protocolversion", "connections"),
}
OWN = re.compile(re.escape(PREFIX) + r"[A-Za-z0-9_.@:-]{1,200}\Z")
MAX = 64 * 1024
lock, written = threading.Lock(), []


class Refused(Exception):
    pass


def allowed(method, params, writer):
    if not isinstance(method, str):
        raise Refused("no method")
    table = READ if method in READ else WRITE if method in WRITE and writer else None
    if table is None:
        raise Refused("%s is not open to this layer" % method[:40])
    if not isinstance(params, list) or len(params) > len(table[method]) or \
            any(not isinstance(p, t) or (isinstance(p, bool) and bool not in t) for p, t in zip(params, table[method])):
        raise Refused("%s: these parameters are not allowed" % method)
    if table is WRITE:
        if len(params) != len(WRITE[method]) or not OWN.match(params[0]):
            raise Refused("only names starting with %s may be written" % PREFIX)
        if method != "name_delete" and (len(params[1]) > 2048 or not 1 <= params[2] <= 3660):
            raise Refused("at most 2048 characters and 10 years")
        with lock:
            now = time.time()
            written[:] = [t for t in written if t > now - 86400]
            if len(written) >= PER_DAY:
                raise Refused("today's %d writes are used up" % PER_DAY)
            written.append(now)


def login():
    text = LOGIN
    if COOKIE:                          # Core writes a new one at every start
        with open(COOKIE) as f:
            text = f.read().strip()
    return "Basic " + base64.b64encode(text.encode()).decode()


def ask_core(method, params):
    body = json.dumps({"jsonrpc": "1.0", "id": "gate", "method": method, "params": params}).encode()
    request = urllib.request.Request(CORE, body, {"Authorization": login(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            reply = json.load(answer)
    except urllib.error.HTTPError as e:         # Core sends its errors as JSON with a 500
        reply = json.loads(e.read() or b"{}")
    result, error = reply.get("result"), reply.get("error")
    if method in ONLY and isinstance(result, dict):
        result = {k: v for k, v in result.items() if k in ONLY[method]}
    return result, error


class Gate(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30

    def answer(self, status, result=None, error=None, id=None):
        body = json.dumps({"result": result, "error": error, "id": id}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def do_POST(self):
        id = None
        try:
            if (self.headers.get("Host") or "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost") or self.headers.get("Origin"):
                raise Refused("not from a web page")
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX:
                raise Refused("empty or too long")
            call = json.loads(self.rfile.read(length))
            if not isinstance(call, dict):
                raise Refused("one call at a time")
            id = call.get("id")
            method, params = call.get("method"), call.get("params") or []
            allowed(method, params, self.writer())
            result, error = ask_core(method, params)
            self.answer(500 if error else 200, result, error, id)
        except Refused as e:
            print("[chain-gate] refused: %s" % e, flush=True)
            self.answer(403, None, {"code": -32601, "message": "chain-gate: %s" % e}, id)
        except ValueError:
            self.answer(400, None, {"code": -32700, "message": "chain-gate: not a JSON-RPC call"}, id)
        except OSError as e:
            self.answer(502, None, {"code": -1, "message": "chain-gate: Emercoin Core does not answer (%s)" % type(e).__name__}, id)

    def writer(self):
        if self.server.address_family != socket.AF_INET:         # through the file: reading only
            return False
        given = self.headers.get("Authorization") or ""
        return bool(TOKEN) and hmac.compare_digest(given.encode(), b"Basic " + base64.b64encode(b"writer:" + TOKEN.encode()))

    def log_message(self, *a):          # who asked for which name is nobody's business
        pass


class PortGate(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"       # on Windows it would let another program take the port over

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class SocketGate(ThreadingHTTPServer):
    address_family = getattr(socket, "AF_UNIX", None)       # Windows has none, and nothing there needs it

    def server_bind(self):
        if os.path.exists(self.server_address):
            os.unlink(self.server_address)
        self.socket.bind(self.server_address)
        os.chmod(self.server_address, 0o666)
        self.server_name, self.server_port = "chain-gate", 0


if __name__ == "__main__":
    if SOCKET:
        if SocketGate.address_family is None:
            sys.exit("[chain-gate] CHAIN_GATE_SOCKET: this system has no such files")
        threading.Thread(target=SocketGate(SOCKET, Gate).serve_forever, daemon=True).start()
    print("[chain-gate] 127.0.0.1:%d, reading for all, writing %s names for the token" % (PORT, PREFIX), flush=True)
    PortGate(("127.0.0.1", PORT), Gate).serve_forever()
