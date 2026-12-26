#!/usr/bin/env python3
"""serials.py on a private Emercoin chain: maker and buyer with a wallet each. Never touches mainnet.

    EMERCOIND=/path/emercoind EMERCOIN_CLI=/path/emercoin-cli python3 tests/test_serials.py
"""
import csv, json, os, shutil, socket, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import serials
D = tempfile.mkdtemp(prefix="serialstest-")
s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]; s.close()
CLI = [os.environ["EMERCOIN_CLI"], "-regtest", f"-datadir={D}", f"-rpcport={PORT}", "-rpcuser=u", "-rpcpassword=p"]
bad = total = 0


def cli(*a, w="maker"):
    r = subprocess.run(CLI + [f"-rpcwallet={w}", *a], check=True, capture_output=True, text=True).stdout.strip()
    try: return json.loads(r)
    except ValueError: return r
def mine(): cli("generatetoaddress", "1", MINER)
def note(good, what, out=""):
    global bad, total
    total += 1; bad += not good
    print(("ok   " if good else "FAIL ") + what + ("" if good else "\n" + out[-900:]), flush=True)
def run(*a, stdin="", w="maker"):
    r = subprocess.run([sys.executable, HERE + "/serials.py", *a], input=stdin, capture_output=True, text=True, cwd=D,
                       env=dict(os.environ, EMC_CLI=" ".join(CLI + [f"-rpcwallet={w}"])))
    return r.returncode, r.stdout + r.stderr
def rows(run_, f="private.csv"): return list(csv.DictReader(open(f"{D}/{run_}/{f}"), delimiter=";"))


try:
    subprocess.run([os.environ["EMERCOIND"], "-regtest", f"-datadir={D}", f"-rpcport={PORT}", "-rpcuser=u",
                    "-rpcpassword=p", "-listen=0", "-connect=0", "-daemon"], check=True, stdout=subprocess.DEVNULL)
    for _ in range(120):
        try: subprocess.run(CLI + ["getblockcount"], check=True, capture_output=True); break
        except subprocess.CalledProcessError: time.sleep(.5)
    for w in ("maker", "buyer"):
        try: subprocess.run(CLI + ["createwallet", w], check=True, capture_output=True)
        except subprocess.CalledProcessError: pass
    MINER = cli("getnewaddress"); cli("generatetoaddress", "60", MINER)

    note(serials.cost(7_172_000, 1825, 26) == 700 and serials.cost(7_172_000, 1825, 400) == 1000, "price formula: 0.0007 and 0.001 EMC for five years")
    c, o = run("make", "8", "11", "--brand", "T", "--out", "r", "--value", "Item=%serial%", "--no-qr")
    P = rows("r")
    note(c == 0 and [x["serial"] for x in P] == ["08", "09", "10", "11"], "serials get the same length", o)
    note(len({x["password"] for x in P}) == 4 and all(len(x["password"]) == 22 for x in P), "a secret of 128 bits for each")
    pub = open(f"{D}/r/public.csv").read()
    note(not any(x["password"] in pub for x in P), "no secret in the public file")
    note(all(not os.stat(f"{D}/r/{f}").st_mode & 0o077 for f in os.listdir(D + "/r")), "files are for their owner only")
    note(run("make", "1", "1", "--brand", "T", "--out", "x", "--value", "%password%")[0] != 0, "a secret in the value is refused")
    note(run("make", "1", "1", "--brand", "T", "--out", "r")[0] != 0, "never over an earlier run")
    c, o = run("publish", "r"); note(c == 0 and "Dry run" in o and not cli("name_mempool"), "publish alone writes nothing", o)
    before = cli("getbalance")
    c, o = run("publish", "r", "--really", stdin="publish\n"); note(c == 0 and "Announced" in o, "publish", o)
    c, o = run("publish", "r", "--really", stdin="publish\n"); note("All done" in o, "again before the block: nothing twice", o)
    mine()
    r = cli("name_show", P[0]["nvsname"]); note(r["address"] == P[0]["address"] and r["value"] == "Item=08", "record held by the label's own key", str(r))
    c, o = run("publish", "r", "--really", stdin="publish\n"); note("All done" in o, "and after it", o)

    code = P[0]["nvsname"] + " " + P[0]["password"]
    c, o = run("take", stdin=code[:-1] + ("1" if code[-1] != "1" else "2") + "\n", w="buyer"); note(c != 0, "a wrong secret takes nothing", o)
    c, o = run("take", stdin=code + "\n", w="buyer"); note(c == 0, "a buyer with an empty wallet takes the object", o)
    mine()
    r = cli("name_show", P[0]["nvsname"])
    note(r["address"] != P[0]["address"] and cli("getaddressinfo", r["address"], w="buyer")["ismine"], "it is at the buyer's own address", str(r))
    note(r["value"] == "Item=08", "and says the same as before")
    note(0.009 < cli("getbalance", w="buyer") <= 0.01, "its EMC came along", str(cli("getbalance", w="buyer")))
    note(not cli("scantxoutset", "start", json.dumps([f"addr({P[0]['address']})"]))["unspents"], "nothing is left behind the label")
    c, o = run("take", stdin=code + "\n"); note(c != 0 and "already" in o, "the label opens nothing any more", o)
    c, o = run("publish", "r", "--really", stdin="publish\n"); note("All done" in o, "the maker does not write a taken object again", o)

    c, o = run("make", "1", "2", "--brand", "U", "--out", "q", "--no-qr"); Q = rows("q")
    cli("name_new", Q[1]["nvsname"], "squat", "100"); mine()
    c, o = run("publish", "q", "--really", stdin="publish\n"); note(c != 0 and "somebody else" in o and not cli("name_mempool"), "a name gone meanwhile stops the whole run", o)
    c, o = run("make", "1", "1", "--brand", "V", "--out", "v", "--no-qr")
    json.dump({"coins": {"1": "?"}}, open(D + "/v/sent.json", "w"))
    c, o = run("publish", "v", "--really", stdin="publish\n"); note(c != 0 and "broke off" in o, "a run that broke off while paying never pays by itself again", o)
finally:
    subprocess.run(CLI + ["stop"], capture_output=True); time.sleep(2)
    shutil.rmtree(D, ignore_errors=True)
print(f"\n{total - bad} ok, {bad} failed")
sys.exit(bool(bad))
