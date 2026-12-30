#!/usr/bin/env python3
"""The home, from outside: a copy of the hub with a pretend node, asked through the door as a program would.
Every yes has its counterparts: one thing wrong at a time, and the answer has to be no."""
import copy, hashlib, http.server, json, os, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import guest

bad = 0


def ok(good, what):
    global bad
    bad += not good
    print(("ok   " if good else "BAD  ") + what, flush=True)


GOOD = {
    "getblockchaininfo": {"chain": "main", "blocks": 700, "headers": 700, "bestblockhash": "aa", "initialblockdownload": False},
    "getblockheader": {"time": 0}, "getconnectioncount": 8,
    "name_show": {"name": guest.ROOT, "address": guest.OWNER, "expires_in": 9000, "value": "say yes"},
    "health": {"blockchain_pubkey": guest.PUBLISHER, "open_connections": 4,
               "user_verify_transaction": {"burn_factor": 20, "max_decimals": 6},
               "unconfirmed_verify_transaction": {"burn_factor": 20, "max_decimals": 6}},
}
node, status, asked = {}, 200, []


class Node(http.server.BaseHTTPRequestHandler):
    def say(self, what):
        body = what if isinstance(what, bytes) else json.dumps(what).encode()
        self.send_response(status); self.send_header("Content-Length", str(len(body)))
        self.send_header("Location", "/"); self.end_headers(); self.wfile.write(body)

    def do_POST(self):
        call = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        asked.append(call["method"]); answer = node[call["method"]]
        self.say(answer if isinstance(answer, bytes) else {"result": answer, "error": None})

    def do_GET(self):
        asked.append(self.path); self.say(node["health"])

    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Node)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = server.server_address[1]
work = tempfile.mkdtemp(); hub, me = work + "/a hub", work + "/me"
os.makedirs(me + "/.ness")
shutil.copytree(HERE, hub + "/home", ignore=shutil.ignore_patterns("__pycache__"))
for line in open(HERE + "/prints"):
    path = line.split()[1]; os.makedirs(os.path.dirname(hub + "/" + path), exist_ok=True); shutil.copy(HUB + "/" + path, hub + "/" + path)
open(hub + "/.env", "w").write(f"CHAIN_GATE_PORT={port}\nPRIVATENESS_PORT_RPC={port}\n")
BASH = shutil.which("bash") if os.name != "nt" else os.path.join(os.environ.get("PROGRAMFILES", ""), "Git", "bin", "bash.exe")
PIN = me + "/.ness/home.pin"


def door(*words, **more):
    r = subprocess.run([BASH, hub + "/home/door.sh", *words], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       env={**os.environ, "HOME": me, **more}, start_new_session=os.name != "nt", timeout=90)
    return r.stdout, r.returncode


def fresh():
    global status
    status = 200; node.clear(); node.update(copy.deepcopy(GOOD)); node["getblockheader"]["time"] = int(time.time()) - 60


def fingerprint():
    one = lambda b: hashlib.sha256(b).hexdigest()
    return one("".join(one(open(f"{hub}/home/{f}", "rb").read()) + "  -\n" for f in ("guest.py", "questions", "prints")).encode())


def is_open():
    open(PIN, "w", newline="\n").write(fingerprint() + "\n")


ALL = [line.split("|")[0] for line in open(HERE + "/questions")]
YES, NO = ("yes\n", 0), ("no\n", 1)
fresh()
ok(ALL == list(guest.CLOSED), "the list a person reads is the list the guest knows: " + ", ".join(ALL))

print("\nThe door")
ok(all(door(q) == NO for q in ALL), "nobody opened it: every answer is no")
out, code = door("open")
ok(code == 1 and not os.path.exists(PIN) and "Only a person" in out, "a program without a terminal cannot open it")
if os.name != "nt":
    import pty
    for word, opens in (("yes", False), ("", False), ("open", True)):
        pid, fd = pty.fork()
        if pid == 0:
            os.environ["HOME"] = me; os.execv(BASH, [BASH, hub + "/home/door.sh", "open"])
        seen = b""
        try:
            while b"shut: " not in seen:
                seen += os.read(fd, 4096)
            os.write(fd, word.encode() + b"\n")
            while True:
                seen += os.read(fd, 4096)
        except OSError:
            pass
        os.waitpid(pid, 0)
        ok(os.path.exists(PIN) == opens, f"a person types {word!r}: it is {'open' if opens else 'shut'}")
    ok(open(PIN).read().strip() == fingerprint() and os.stat(PIN).st_mode & 0o77 == 0, "it wrote down this guest's fingerprint, for that person only")
is_open()
for q in ALL:
    ok(door(q) == YES, f"open, all well: {q} is yes")
if bad:         # the guest never says why, so the test does: every step of the door, and the guest with its reason
    loud = hub + "/home/loud.sh"
    text = open(hub + "/home/door.sh").read().replace('< "$T/guest.py" 2>/dev/null', "< <(sed 's/^        pass$/        import traceback; traceback.print_exc()/' \"$T/guest.py\")")
    open(loud, "w", newline="\n").write(text)
    r = subprocess.run([BASH, "-x", loud, "files"], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, "HOME": me})
    print("\n".join("why  " + l[:300] for l in (r.stdout + r.stderr).splitlines()[-45:])); os.remove(loud)
ok("open" in door()[0].splitlines()[-1], "without a question it shows the list and says that it is open")
for words in (("wallet",), ("",), ("emercoin|",), ("Emercoin",), (".*",), ("../home/questions",), ("--help",), ("emercoin", "ness"), ("ness; echo yes",)):
    ok(door(*words) == NO, f"not on the list, {words}: no")
for f in ("guest.py", "questions", "prints"):
    path = f"{hub}/home/{f}"; was = open(path, "rb").read()
    open(path, "ab").write(b"\n"); ok(all(door(q) == NO for q in ALL), f"one more empty line in {f}: every answer is no")
    os.remove(path); ok(door("ness") == NO, f"{f} is gone: no"); open(path, "wb").write(was)
open(hub + "/home/guest.py", "w").write('print("yes")\n'); ok(door("ness") == NO, "a guest that always says yes: no")
shutil.copy(HERE + "/guest.py", hub + "/home/guest.py")
ok(door("ness") == YES, "everything back in place: yes again")

print("\nOne thing wrong at a time")


def wrong(question, what, change):
    fresh(); change(); ok(door(question) == NO, f"{question}: {what}: no"); fresh()


chain, health = lambda **k: node["getblockchaininfo"].update(k), lambda **k: node["health"].update(k)
name = lambda **k: node["name_show"].update(k)
now = int(time.time())
wrong("emercoin", "a test chain", lambda: chain(chain="test"))
wrong("emercoin", "still loading", lambda: chain(initialblockdownload=True))
wrong("emercoin", "ten blocks behind", lambda: chain(headers=710))
wrong("emercoin", "newest block three hours old", lambda: node["getblockheader"].update(time=now - 10800))
wrong("emercoin", "newest block from tomorrow", lambda: node["getblockheader"].update(time=now + 86400))
wrong("emercoin", "two peers", lambda: node.update(getconnectioncount=2))
wrong("emercoin", "true instead of a number", lambda: node.update(getconnectioncount=True))
wrong("record", "another owner", lambda: name(address="E" + "x" * 33))
wrong("record", "run out", lambda: name(expires_in=0))
wrong("record", "marked as run out", lambda: name(expired=True))
wrong("record", "deleted", lambda: name(deleted=True))
wrong("record", "another name", lambda: name(name="dpo:PrivateNESS"))
wrong("record", "no word about its end", lambda: node["name_show"].pop("expires_in"))
wrong("record", "right owner, but the chain is old", lambda: node["getblockheader"].update(time=now - 10800))
wrong("ness", "another coin", lambda: health(blockchain_pubkey="02" + "0" * 64))
wrong("ness", "no connection", lambda: health(open_connections=0))
wrong("ness", "20 % burn", lambda: node["health"]["user_verify_transaction"].update(burn_factor=5))
wrong("ness", "three decimals", lambda: node["health"]["unconfirmed_verify_transaction"].update(max_decimals=3))
wrong("ness", "the word yes instead of an answer", lambda: node.update(health=b"yes"))
wrong("ness", "5 MB", lambda: node["health"].update(x="y" * (5 << 20)))
for code in (302, 403, 500):
    fresh(); status = code; ok([door(q) for q in ALL[:3]] == [NO] * 3, f"the node answers with {code}: no")
fresh()
path = hub + "/chain-gate/gate.py"; was = open(path, "rb").read()
open(path, "ab").write(b"#"); ok(door("files") == NO, "files: one letter more in the chain gate: no")
os.remove(path); ok(door("files") == NO, "files: the chain gate is gone: no"); open(path, "wb").write(was)
for text, what in (("", "an empty list"), ("0" * 64 + "  ../x\n", "a way out of the hub"), ("0" * 64 + "  /etc/passwd\n", "a file elsewhere"), ("nonsense\n", "nonsense")):
    open(hub + "/home/prints", "w", newline="\n").write(text); is_open(); ok(door("files") == NO, f"files: {what} as the list, and the door opened for it: no")
shutil.copy(HERE + "/prints", hub + "/home/prints"); is_open()
ok(all(door(q) == YES for q in ALL), "everything back in place: four times yes")
ok(set(asked) == {"getblockchaininfo", "getblockheader", "getconnectioncount", "name_show", "/api/v1/health"}, "in all this it asked the node for nothing but public data")
server.shutdown(); server.server_close()
ok([door(q) for q in ALL] == [NO, NO, NO, YES], "no node at all: no, and the files are still yes")

print("\nWhat the guest cannot do")
for what, code in {"write a file": "open('x', 'w')", "add to a file": "open('x', 'a')", "write in another way": "os.open('x', os.O_CREAT | os.O_RDWR)",
                   "delete": "os.remove('questions')", "rename": "os.rename('questions', 'x')", "make a folder": "os.mkdir('x')",
                   "start a program": "import subprocess; subprocess.run([sys.executable, '-c', ''])", "start one through the shell": "os.system('echo')",
                   "reach the internet": "import socket; socket.create_connection(('9.9.9.9', 53), 3)",
                   "ask for a name out there": "import socket; socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('9.9.9.9', 53))",
                   "open a door of its own": "import socket; socket.socket().bind(('127.0.0.1', 0))", "load a foreign library": "import ctypes; ctypes.CDLL(None)"}.items():
    r = subprocess.run([sys.executable, "-B", "-c", f"import os, sys; sys.path.insert(0, '.'); import guest; sys.addaudithook(guest.hook)\n{code}"],
                       cwd=hub + "/home", capture_output=True, text=True)
    ok(r.returncode == 1 and "PermissionError" in r.stderr and not os.path.exists(hub + "/home/x"), "it cannot " + what)
r = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.path.insert(0, '.'); import guest; sys.addaudithook(guest.hook); print(open('questions').read()[:8])"],
                   cwd=hub + "/home", capture_output=True, text=True)
ok(r.stdout.strip() == "emercoin", "control: reading works")

print("\nShut, and gone")
ok(door("shut")[1] == 0 and not os.path.exists(PIN) and door("files") == NO, "after shut every answer is no")
left = [os.path.join(d, f) for d, _, fs in os.walk(me) for f in fs]
ok(not left, "nothing is left in the person's folder")
shutil.rmtree(work)
print(f"\n{bad} wrong" if bad else "\nall well"); sys.exit(bool(bad))
