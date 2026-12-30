"""The guest: answers one question from a closed list with one word, yes or no.   Called by door.sh, not by itself.

  python3 -I - <question> <gate port> <node port> <hub folder> <list of fingerprints>

It has no key, no wallet and no memory, writes nothing, starts nothing and speaks to 127.0.0.1 only: the hook
below ends every other attempt, and what ends early is a no. It never says why: a reason would be a second word.
"""
import sys
sys.dont_write_bytecode = True      # else Python stores what it compiles, and that is writing
import hashlib, http.client, json, os, re, time

ROOT, OWNER = "dpo:PrivateNESS.Network", "EZPK72zGzbAdzBGuHjx2kyw9oZm8f7us3M"
PUBLISHER = "02933015bd2fa1e0a885c05fb08eb7c647bf8c3188ed5120b51d0d09ccaf525036"
HOURS2, MOST = 2 * 3600, 4 << 20
CHANGES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
HARMLESS = {"import", "compile", "exec", "marshal.loads", "marshal.load", "object.__getattr__", "sys._getframe", "code.__new__",
            "os.listdir", "os.scandir", "socket.__new__", "socket.getaddrinfo", "http.client.connect", "http.client.send"}


def hook(event, args):
    if event in HARMLESS:
        return
    if event == "open" and args[1] in (None, "r", "rb") and not (args[2] or 0) & CHANGES:
        return
    if event == "socket.connect" and args[1][0] == "127.0.0.1":
        return
    raise PermissionError(event)


def ask(port, method, path, body=None):
    c = http.client.HTTPConnection("127.0.0.1", int(port), timeout=8)
    c.request(method, path, body, {"Content-Type": "application/json"} if body else {})
    a = c.getresponse()
    text = a.read(MOST + 1)
    if a.status != 200 or len(text) > MOST:
        raise ValueError
    return json.loads(text)


def gate(port, method, *params):
    return ask(port, "POST", "/", json.dumps({"id": 1, "method": method, "params": params}))["result"]


def whole(n):
    return type(n) is int


def emercoin(a):
    c = gate(a.gate, "getblockchaininfo")
    tip = gate(a.gate, "getblockheader", c["bestblockhash"])["time"]
    peers = gate(a.gate, "getconnectioncount")
    return (c["chain"] == "main" and c["initialblockdownload"] is False and whole(c["blocks"]) and whole(c["headers"])
            and 0 <= c["headers"] - c["blocks"] <= 2 and whole(tip) and abs(time.time() - tip) < HOURS2 and whole(peers) and peers >= 3)


def record(a):
    if not emercoin(a):                 # an old chain knows only an old owner
        return False
    r = gate(a.gate, "name_show", ROOT)
    return (r["name"] == ROOT and r["address"] == OWNER and not r.get("expired") and not r.get("deleted")
            and whole(r["expires_in"]) and r["expires_in"] > 0)


def ness(a):
    h = ask(a.node, "GET", "/api/v1/health")
    rules = [h[k] for k in ("user_verify_transaction", "unconfirmed_verify_transaction")]
    return (h["blockchain_pubkey"] == PUBLISHER and whole(h["open_connections"]) and h["open_connections"] >= 1
            and all(r["burn_factor"] == 20 and r["max_decimals"] == 6 for r in rules))


def files(a):
    lines = a.prints.splitlines()
    for line in lines:
        want, path = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_-][A-Za-z0-9_./-]*)", line).groups()
        if ".." in path:
            return False
        with open(a.hub + "/" + path, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != want:
                return False
    return len(lines) >= 1


class Asked:
    def __init__(self, gate, node, hub, prints):
        self.gate, self.node, self.hub, self.prints = gate, node, hub, prints


CLOSED = {"emercoin": emercoin, "record": record, "ness": ness, "files": files}

if __name__ == "__main__":
    answer = False
    try:
        sys.addaudithook(hook)
        answer = CLOSED[sys.argv[1]](Asked(*sys.argv[2:6])) is True
    except Exception:
        pass
    print("yes" if answer else "no")
