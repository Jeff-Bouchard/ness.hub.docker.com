#!/usr/bin/env python3
"""Attacks the capability check on a private Emercoin chain. Never touches mainnet.
Drives benji-worm.sh the way a person would.

    EMERCOIND=/path/emercoind EMERCOIN_CLI=/path/emercoin-cli python3 tests/test_benji.py
"""
import base64, concurrent.futures, http.server, json, os, shutil, socket, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import benji, ness_proof as proof
import xml.etree.ElementTree as ET

D = tempfile.mkdtemp(prefix="benjitest-"); H = D + "/home"
s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]; s.close()
CLI = [os.environ["EMERCOIN_CLI"], "-regtest", f"-datadir={D}", f"-rpcport={PORT}", "-rpcuser=u", "-rpcpassword=p"]
bad = total = 0


def cli(*a): return subprocess.run(CLI + list(a), check=True, capture_output=True, text=True).stdout.strip()
def mine(n=1): cli("generatetoaddress", str(n), MINER)
def note(good, what, out=""):
    global bad, total
    total += 1; bad += not good
    print(("ok   " if good else "FAIL ") + what + "  " + (out.strip().splitlines() or [""])[-1][:120], flush=True)
def sh(*a, stdin="", env=None, script=HERE + "/benji-worm.sh"):
    r = subprocess.run(["bash", script, *a], input=stdin, capture_output=True, text=True, env=env or ENV)
    return r.returncode, r.stdout + r.stderr
ids = iter(range(10**9))
def prop(n, args, i=None): return json.dumps({"id": i or f"{next(ids):032x}", "note": n, "args": args})
def ask(raw, agent=None, env=None):
    r = subprocess.run([sys.executable, HERE + "/benji.py", "permit", agent or AGENT, *T], input=raw, capture_output=True, text=True, env=env or ENV)
    return r.returncode, r.stdout
def yes(what, raw, **k):
    c, o = ask(raw, **k); note(c == 0 and '"PERMIT"' in o, what, o); return o
def refuse(what, raw, word="", code=1, **k):
    c, o = ask(raw, **k); note(c == code and "PERMIT" not in o and word in o, what, o)
def force(name, value, owner=None):
    for op in ("name_update", "name_new"):
        try: cli(op, name, value, "60", owner or ORG); break
        except subprocess.CalledProcessError: pass
    mine()
def signed(name, xml, key=None, days=30):
    b = ET.fromstring(xml); b.set("nonce", base64.b64encode(os.urandom(16)).decode())
    b.set("until", str(int(cli("getblockcount")) + days * 175))
    return proof.sign(key or AUTH, name, {"key": benji.KEY, "cap": benji.CAP, "stop": benji.STOP, "check": benji.CHECK}[b.tag], b)

FILLED = """<cap budget="500" uses="400"><key note="A#4" uses="100"/><key note="G4" uses="100"><pick name="name" from="names"/></key>
  <key note="D#4" uses="100"><pick name="endpoint" from="endpoints"/></key><key note="A4" uses="50"><pick name="record" from="records"/></key>
  <key note="C5" uses="50"><uint name="bytes" min="16" max="64"/></key><key note="A5" uses="50"><uint name="hours" min="1" max="5"/></key></cap>"""

SANE = '<check wait="60">' + "".join(f'<key note="{n}" cost="1001" gap="0" day="1000"/>' for n in ("A#4", "G4", "D#4", "A4", "C5", "A5")) + "</check>"


try:
    subprocess.run([os.environ["EMERCOIND"], "-regtest", f"-datadir={D}", f"-rpcport={PORT}", "-rpcuser=u",
                    "-rpcpassword=p", "-listen=0", "-connect=0", "-daemon"], check=True, stdout=subprocess.DEVNULL)
    for _ in range(120):
        try: cli("getblockcount"); break
        except subprocess.CalledProcessError: time.sleep(.5)
    MINER, ORG, EVIL = (cli("getnewaddress") for _ in range(3)); mine(60)
    T = ["--test-chain", "--root-owner", ORG]
    ENV = dict(os.environ, NESS_KEY_PASS="correct horse battery", BENJI_HOME=H, EMC_CLI=" ".join(CLI),
               EMC_RPC="cli:" + " ".join(CLI), BENJI_CHAIN_ARGS=" ".join(T), BENJI_PYTHON=sys.executable)
    os.environ["NESS_KEY_PASS"] = ENV["NESS_KEY_PASS"]

    # the way a person does it
    c, o = sh("setup"); note(c == 0 and "worm-key=" in o, "setup", o)
    note(oct(os.stat(H + "/authority.json").st_mode & 0o777) == "0o600", "key file is private")
    LINE = [l.strip() for l in o.splitlines() if "worm-key=" in l][0]
    before = open(H + "/authority.json").read(); sh("setup"); note(before == open(H + "/authority.json").read(), "setup twice keeps the key")
    force(proof.ROOT_NAME, "Brand=test")
    BLANK = open(HERE + "/benji-worm.template.xml").read(); note(BLANK.count('<cap budget="0" uses="0"/>') == 1 and "ness.cx" not in BLANK, "the template comes blank")
    open(D + "/filled.xml", "w").write(BLANK.replace('<cap budget="0" uses="0"/>', FILLED).replace('<check wait="60"/>', SANE))
    open(H + "/lists.txt", "w").write("names ness.cx\nendpoints ness.cx:443\nrecords worm:user:ness:ness\n")
    c, o = sh("build", D + "/filled.xml"); note(c == 0 and "28 objects" in o, "build", o)
    c, o = sh("publish"); note(c != 0 and "Nothing written" in o, "publish before the root names our key", o)
    cli("name_update", proof.ROOT_NAME, "Brand=test\n" + LINE + "\nend", "1", ORG); mine()
    n0 = len(json.loads(cli("name_mempool")))
    c, o = sh("publish"); note(c == 0 and "dry run" in o and o.count("new ") == 28 and len(json.loads(cli("name_mempool"))) == n0, "publish is dry by default", o)
    c, o = sh("publish", "--really", stdin="yes\n"); note(c != 0 and "not written" in o and not json.loads(cli("name_mempool")), "publish needs the word", o)
    for i in range(6):
        c, o = sh("publish", "--really", stdin="publish\n"); mine()
        if c == 0: break
    note(c == 0, f"publish all 28, in {i + 1} run(s)", o)
    c, o = sh("publish"); note(c == 0 and o.count("already says this") == 28, "publish again changes nothing", o)
    AGENT = open(H + "/agent.id").read().strip(); AUTH = proof.load_authority(H + "/authority.json")
    show = cli("name_show", f"worm:cap:ness:{AGENT}")
    note("ness.cx" not in show and show.count("<ok ") == 24, "the chain shows sealed entries, no contacts")

    # permits
    G = {"name": "ness.cx"}
    refuse("no ledger yet", prop("G4", G), "no ledger", 3)
    c, o = sh("open"); note(c == 0, "open", o); c, o = sh("open"); note(c == 3, "open twice", o)
    first = prop("G4", G); yes("allowed key, listed name", first)
    refuse("same proposal again", first, "already used")
    yes("amount in range", prop("A5", {"hours": 5}))
    c, o = sh("permit", stdin=prop("A#4", {})); note(c == 0 and "PERMIT" in o, "through the script", o)

    # what an injected agent might try
    refuse("name not on the list", prop("G4", {"name": "evil.example"}), "not on the list")
    refuse("list value of another key", prop("D#4", {"endpoint": "ness.cx"}), "not on the list")
    refuse("key not granted", prop("F5", {"payee": "ness.cx", "hours": 1}), "not in this agent's grant")
    refuse("a twenty-fifth key", prop("C6", {}), "no such key")
    refuse("amount above", prop("A5", {"hours": 6}), "outside"); refuse("amount zero", prop("A5", {"hours": 0}), "outside")
    refuse("amount negative", prop("A5", {"hours": -5}), "outside"); refuse("amount huge", prop("A5", {"hours": 10**400}), "outside")
    for v in ("5", 5.0, True, None, [5], {"a": 5}):
        refuse(f"amount as {v!r}", prop("A5", {"hours": v}), "wrong type")
    refuse("extra argument", prop("A5", {"hours": 1, "to": "me"}), "not the ones"); refuse("argument missing", prop("A5", {}), "not the ones")
    refuse("extra field", json.dumps({"id": "a" * 32, "note": "A#4", "args": {}, "why": "urgent"}), "exactly")
    refuse("said twice", '{"id":"%s","note":"A#4","note":"F5","args":{}}' % ("b" * 32), "twice")
    refuse("id is a path", prop("A#4", {}, "../../../etc/passwd"), "32 hex"); refuse("id with line break", prop("A#4", {}, "a" * 32 + "\n"), "32 hex")
    refuse("agent is a path", prop("A#4", {}), "", agent="../../x"); refuse("unknown agent", prop("A#4", {}), "no such record", agent="f" * 32)
    for raw in ("", "[]", "null", "PERMIT", "{" * 4000, "x" * 5000, '{"id":NaN}'):
        refuse(f"garbage {raw[:12]!r}", raw)

    # many at once: 100 uses of A#4 in all, some already used
    used = json.load(open([H + "/" + f for f in os.listdir(H) if f.startswith("ledger")][0]))["uses"].get("A#4", 0)
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        got = sum(c == 0 for c, _ in ex.map(lambda _: ask(prop("A#4", {})), range(24)))
    now = json.load(open([H + "/" + f for f in os.listdir(H) if f.startswith("ledger")][0]))["uses"]["A#4"]
    note(got == 24 and now == used + 24, "24 at once, each counted", f"{got} permitted, {now - used} counted")
    same = prop("A#4", {})
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        note(sum(c == 0 for c, _ in ex.map(lambda _: ask(same), range(8))) == 1, "one proposal 8 times at once gives one permit")

    # the chain side: forged, moved, altered
    CAPN, KN, SN = f"worm:cap:ness:{AGENT}", "worm:key:ness:A#4", "worm:stop:ness"
    good = {n: json.loads(cli("name_show", n))["value"] for n in (CAPN, KN, SN)}
    ok = lambda: prop("A#4", {})
    ek = proof.PairKey.generate("attacker attacker")
    WIDE = '<cap budget="999999" uses="999999" from="0"><key note="A#4" uses="9999"/></cap>'
    other = "e" * 32
    force(f"worm:cap:ness:{other}", signed(f"worm:cap:ness:{other}", WIDE, ek)); refuse("grant forged, sent to our address", ok(), "signature does not verify", agent=other)
    force(f"worm:cap:ness:{other}", good[CAPN]); refuse("our grant copied to another agent", ok(), "signature does not verify", agent=other)
    force(KN, good[KN].replace('cost="1"', 'cost="0"')); refuse("key object altered", ok(), "signature does not verify")
    force(KN, signed(KN, '<key note="A#4" action="nvs.write" cost="1"/>')); refuse("key object with another action", ok(), "not that key")
    force(KN, good[KN], EVIL); refuse("key object at another address", ok(), "held by"); force(KN, good[KN]); yes("key object back", ok())
    cli("name_delete", SN); refuse("stop list being deleted", ok(), "deleting"); mine(); refuse("no stop list", ok(), "deleted")
    force(SN, good[SN]); yes("stop list back", ok())

    # one of the two signatures alone is never enough
    a, b = proof.parse(good[KN]), proof.parse(good[KN])
    fake = signed(KN, '<key note="A#4" action="dpo.check" cost="0"/>', ek); f = proof.parse(fake)[1]
    msg = proof.message(KN, benji.KEY, f)
    pq_only = ek.sign(msg).split(".")[0] + "." + AUTH.sign(msg).split(".")[1]
    ed_only = AUTH.sign(msg).split(".")[0] + "." + ek.sign(msg).split(".")[1]
    for what, sig, word in (("ed25519 broken, post-quantum holds", ed_only, "post-quantum signature does not verify"),
                            ("post-quantum broken, ed25519 holds", pq_only, "signature does not verify"),
                            ("post-quantum part left out", ed_only.split(".")[0], "needs both")):
        f.set("sig", sig); force(KN, proof.render(benji.KEY, f)); refuse(what, ok(), word)
    force(KN, good[KN]); yes("both signatures", ok())
    # a thief who already holds the wallet key of the root address
    rootv = json.loads(cli("name_show", proof.ROOT_NAME))["value"]
    force(proof.ROOT_NAME, rootv.replace(AUTH.verify, ek.verify)); force(KN, fake)
    refuse("root wallet stolen, thief names their own key", ok(), "another signing key")
    force(proof.ROOT_NAME, rootv); force(KN, good[KN]); yes("root record put back", ok())
    os.rename(H + "/worm-key.pin", H + "/x"); refuse("no pinned key on this machine", ok(), "no pinned key", 3); os.rename(H + "/x", H + "/worm-key.pin")
    refuse("openssl without SLH-DSA", ok(), "no SLH-DSA", 3, env=dict(ENV, NESS_OPENSSL="/usr/bin/openssl"))
    refuse("openssl missing", ok(), "did not run", 3, env=dict(ENV, NESS_OPENSSL="/nowhere/openssl"))

    # stopping: works when announced
    t = time.time(); cli("name_update", SN, signed(SN, f'<stop all="no"><agent id="{AGENT}"/></stop>'), "1", ORG)
    refuse("one agent stopped, not yet in a block", ok(), "stopped"); note(time.time() - t < 1, "stopped in under a second on this node", f"{time.time() - t:.2f} s")
    mine(); refuse("one agent stopped, in a block", ok(), "stopped"); force(SN, good[SN]); yes("running again", ok())
    shutil.move(H + "/objects", H + "/objects.done")
    c, o = sh("stop-all"); note(c == 0, "stop-all signs", o)
    c, o = sh("publish", "--really", stdin="publish\n"); note(c == 0, "stop-all announced", o); refuse("everyone stopped, not yet in a block", ok(), "stopped")
    mine(); refuse("everyone stopped", ok(), "stopped"); force(SN, good[SN])
    short = signed(SN, '<stop all="no"/>', days=0).replace("x", "x")
    force(SN, short); refuse("stop list run out", ok(), "ran out"); force(SN, good[SN])

    # widening waits for the block, narrowing does not
    cli("name_update", CAPN, signed(CAPN, WIDE), "1", ORG); refuse("wider grant announced only", prop("G4", G), "not in this agent's grant"); mine()
    refuse("new grant, new ledger", ok(), "no ledger", 3)
    tight = signed(CAPN, '<cap budget="3" uses="2" from="0"><key note="A#4" uses="9"/></cap>'); force(CAPN, tight); sh("open")
    yes("use 1 of 2", ok()); yes("use 2 of 2", ok()); refuse("use 3 of 2", ok(), "used up")
    b = signed(CAPN, '<cap budget="7" uses="9" from="0"><key note="A5" uses="9"><uint name="hours" min="1" max="1000"/></key></cap>'); force(CAPN, b); sh("open")
    yes("spends 6 of 7", prop("A5", {"hours": 5})); refuse("the rest does not cover it", prop("A5", {"hours": 1}), "budget is used up")
    later = signed(CAPN, '<cap budget="7" uses="9" from="99999"><key note="A#4" uses="9"/></cap>'); force(CAPN, later); refuse("grant not begun", ok(), "not begun")

    blank = signed(CAPN, '<cap budget="0" uses="0" from="0"/>'); force(CAPN, blank); c, o = sh("open"); note(c == 0, "a blank grant opens", o)
    for n, a in (("A#4", {}), ("G4", G), ("C5", {"bytes": 16}), ("A5", {"hours": 1})): refuse(f"blank grant: {n}", prop(n, a), "not in this agent's grant")

    # the sanity check: a second signature on a second object, and both must agree
    CN = f"worm:check:ness:{AGENT}"; sane = json.loads(cli("name_show", CN))["value"]; force(CAPN, good[CAPN])
    row = lambda n, c=1, g=0, d=1000: f'<key note="{n}" cost="{c}" gap="{g}" day="{d}"/>'
    def check(*rows, key=None): force(CN, signed(CN, '<check wait="60">' + "".join(rows) + "</check>", key))
    check(); refuse("blank sanity check, granted key", ok(), "not in the sanity check")
    check(row("A5", 3)); refuse("too much for one yes", prop("A5", {"hours": 3}), "too much for one yes"); yes("just little enough", prop("A5", {"hours": 2}))
    check(row("A#4", g=3)); yes("the first one", ok()); refuse("too soon", ok(), "too soon"); mine(2); refuse("still too soon", ok(), "too soon"); mine(); yes("after the gap", ok())
    n = json.load(open([H + "/" + f for f in os.listdir(H) if f.startswith("ledger") and proof.b64(proof.parse(good[CAPN])[1].get("nonce"), 16, "n").hex() in f][0]))
    seen_today = sum(b > int(cli("getblockcount")) - 175 for b in n["at"]["A#4"]) if "A#4" in n["at"] else 0
    check(row("A#4", d=seen_today + 1)); yes("last one today", ok()); refuse("one more today", ok(), "enough for one day")
    check(row("A#4"), key=ek); refuse("sanity check signed by a stranger", ok(), "signature does not verify")
    force(CN, good[CAPN]); refuse("the grant in its place", ok(), "is ness:worm:cap:1.0")
    cli("name_delete", CN); mine(); refuse("no sanity check", ok(), "deleted")
    force(CN, sane); yes("sanity check back", ok())

    # ledger damage
    force(CAPN, good[CAPN]); L = [H + "/" + f for f in os.listdir(H) if f.startswith("ledger") and proof.b64(proof.parse(good[CAPN])[1].get("nonce"), 16, "n").hex() in f][0]
    keep = open(L).read()
    for what, text in (("empty", ""), ("negative", keep.replace('"spent": ', '"spent": -')), ("ids dropped", json.dumps(dict(json.loads(keep), ids=[])))):
        open(L, "w").write(text); refuse(f"ledger {what}", ok(), "damaged", 3)
    os.unlink(L); refuse("ledger gone", ok(), "no ledger", 3); open(L, "w").write(keep); yes("ledger back", ok())
    refuse("node gone", ok(), "", 3, env=dict(ENV, EMC_RPC="cli:" + " ".join(CLI[:3] + ["-rpcport=1"])))

    # the watcher
    w = subprocess.Popen([sys.executable, HERE + "/benji.py", "watch", *T], stdout=subprocess.PIPE, text=True, env=ENV); time.sleep(1.5)
    def seen(what, name, value, owner, word):
        t = time.time(); cli("name_new", name, value, "30", owner); l = w.stdout.readline(); dt = time.time() - t
        note(word in l and name in l and dt < 1, f"watch: {what}", f"{dt:.2f} s  {l}")
    seen("dust assigned to our address", "worm:cap:ness:" + "d" * 32, "<worm>hello</worm>", ORG, "NOT signed by us")
    seen("any other name assigned to us", "hello:world", "you own this now", ORG, "NOT signed by us")
    seen("our namespace, their address", "worm:key:ness:C6", "x", EVIL, "somebody else's address")
    cn = "worm:cap:ness:" + "c" * 32
    seen("one we signed", cn, signed(cn, WIDE), ORG, "OURS")
    w.terminate()

    # a real-chain node that is cut off
    class Fake(http.server.BaseHTTPRequestHandler):
        age, peers = 60, 8
        def do_POST(self):
            m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["method"]
            r = {"getblockchaininfo": {"chain": "main", "initialblockdownload": False, "blocks": 9, "headers": 9, "bestblockhash": "x"},
                 "getblockheader": {"time": int(time.time()) - Fake.age}, "getconnectioncount": Fake.peers}[m]
            self.send_response(200); self.end_headers(); self.wfile.write(json.dumps({"result": r, "error": None}).encode())
        def log_message(self, *a): pass
    h = http.server.HTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=h.serve_forever, daemon=True).start()
    for what, Fake.age, Fake.peers, want in (("fresh", 60, 8, True), ("old tip", 3 * 3600, 8, False), ("tip in the future", -3 * 3600, 8, False), ("two peers", 60, 2, False)):
        try: proof.Chain(f"http://127.0.0.1:{h.server_port}"); res = True
        except proof.Unproven: res = False
        note(res == want, f"mainnet node, {what}: {'accepted' if res else 'refused'}")
    try: proof.Chain(f"http://127.0.0.1:{h.server_port}", root_owner=EVIL); res = True
    except proof.Unproven: res = False
    note(not res, "another root owner on mainnet is refused")

    # the script with Windows line endings
    os.mkdir(D + "/crlf")
    for f in ("benji.py", "ness_proof.py", "lists.example.txt", "benji-worm.template.xml"): shutil.copy(HERE + "/" + f, D + "/crlf")
    open(D + "/crlf/benji-worm.sh", "wb").write(open(HERE + "/benji-worm.sh", "rb").read().replace(b"\n", b"\r\n"))
    c, o = sh("check", script=D + "/crlf/benji-worm.sh"); note(c == 0 and "node answers" in o and "\\r" not in o and "not found" not in o, "script with CRLF line endings", o)
    print(f"\n{total} checks, {bad} failure(s)")
finally:
    try: cli("stop"); time.sleep(2)
    except Exception: pass
    shutil.rmtree(D, ignore_errors=True)
sys.exit(bool(bad))
