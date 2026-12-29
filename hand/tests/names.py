#!/usr/bin/env python3
"""After a power cut Emercoin must still know every name as the others do, and must not begin the chain again.
Two Emercoins on a private test chain, nothing real: box B follows A, loses its power, comes back.
  python3 hand/tests/names.py [image]        the image of emercoin-core/, built here if none is given; needs Docker"""
import json, os, random, subprocess, sys, time
HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)


class Box:
    def __init__(s, name, port, every):
        s.name, s.p2p, s.rpc = name, port, port + 1
        s.must(run("docker", "run", "-d", "--name", name, "--network", "host", "--tmpfs", "/tmp", "-e", "EMERCOIN_WRITE_EVERY=%s" % every, IMAGE, "-regtest", "-listen=1",
                   "-bind=127.0.0.1", "-port=%d" % s.p2p, "-rpcport=%d" % s.rpc, "-dnsseed=0", "-discover=0", "-printtoconsole=0"))
        s.ready()

    def must(s, r):
        if r.returncode: sys.exit("%s: %s" % (s.name, (r.stderr or r.stdout).strip()[-300:]))
        return r.stdout

    def ask(s, *a):
        return run("docker", "exec", s.name, "emercoin-cli", "-datadir=/data", "-regtest", "-rpcport=%d" % s.rpc, *map(str, a))

    def __call__(s, *a):
        out = s.must(s.ask(*a)).strip()
        try: return json.loads(out)
        except ValueError: return out

    def ready(s):
        for _ in range(120):
            if s.ask("getwalletinfo").returncode == 0: return
            time.sleep(.5)
        sys.exit(s.name + " does not answer: " + run("docker", "logs", "--tail", "5", s.name).stderr)

    def sh(s, line): return s.must(run("docker", "exec", s.name, "sh", "-c", line)).strip()
    def cut(s): s.must(run("docker", "kill", s.name))
    def back(s): s.must(run("docker", "start", s.name)); s.ready()

    def record(s, n):
        r = s.ask("name_show", n)
        if r.returncode: return r.stderr.strip().splitlines()[-1]
        v = json.loads(r.stdout); return {k: v.get(k) for k in ("name", "value", "address", "txid", "expires_at", "deleted")}


def follow(a, b):
    b.ask("addnode", "127.0.0.1:%d" % a.p2p, "onetry")
    for i in range(240):
        if a("getbestblockhash") == b("getbestblockhash"): return
        if i % 20 == 19: b.ask("addnode", "127.0.0.1:%d" % a.p2p, "onetry")
        time.sleep(.5)
    sys.exit("%s does not follow" % b.name)


def case(kind):
    """early: nothing was on the disk yet | late: something was, the last names were not | write: Emercoin was told to write"""
    # below 32768: above, any outgoing connection may sit on the port while box B is off (hand/tests/ports.sh)
    base = 27000 + 40 * ["early", "late", "write"].index(kind) + 4 * random.randrange(8)
    a, b = Box("names-%s-a" % kind, base, 3600), Box("names-%s-b" % kind, base + 2, 1 if kind == "write" else 3600)
    to, bad = a("getnewaddress"), []
    a("generatetoaddress", 40, to)
    b("generatetoaddress", 12, b("getnewaddress"))          # blocks of B alone: they take room on its disk, and are dropped
    follow(a, b)
    names = ["dns:n%d.emc" % i for i in range(5)]
    for n in names: a("name_new", n, "first", 30)
    a("generatetoaddress", 3, to)
    for n in names[:3]: a("name_update", n, "second", 30)
    a("generatetoaddress", 3, to); follow(a, b)
    if kind == "late":
        b("gettxoutsetinfo"); b("setnetworkactive", "false"); b("generatetoaddress", 1, b("getnewaddress"))
        a("name_update", names[3], "a new key", 30); a("name_new", "dns:late.emc", "first", 30); names.append("dns:late.emc")
        a("generatetoaddress", 3, to); b("setnetworkactive", "true"); follow(a, b)
    if kind == "write":                                     # until its state on the disk is newer than its last block
        b.sh("touch /tmp/last")
        for _ in range(180):
            if b.sh("find /data/regtest/chainstate -type f -newer /tmp/last"): break
            time.sleep(.5)
    if any(a.record(n) != b.record(n) for n in names): sys.exit("not the same before the cut")
    high = b("getblockcount"); b.cut()
    a("name_update", names[0], "a new key", 30); a("name_delete", names[1]); a("generatetoaddress", 2, to)      # meanwhile
    b.back(); woke = b("getblockcount"); follow(a, b)
    a("name_update", names[2], "third", 30); a("generatetoaddress", 2, to); follow(a, b)                          # and afterwards
    for n in names:
        if a.record(n) != b.record(n): bad.append("%s is %s, not %s" % (n, str(b.record(n))[:90], str(a.record(n))[:90]))
    if kind == "write" and woke < high: bad.append("the chain is read again from block %d, it was at %d" % (woke, high))
    # a clean stop leaves nothing to repair: the list of names stays
    print("\n".join(["  FAIL %s: %s" % (kind, x) for x in bad]) or "  ok   %s: %d names as the others know them, back at block %d of %d" % (kind, len(names), woke, high))
    return bool(bad)


if __name__ == "__main__":
    IMAGE = sys.argv[1] if len(sys.argv) > 1 else "emercoin-core-names"
    if len(sys.argv) > 2:
        try: sys.exit(case(sys.argv[2]))
        finally: run("docker", "rm", "-f", "-v", *("names-%s-%s" % (sys.argv[2], x) for x in "ab"))
    if len(sys.argv) < 2 and subprocess.run(["docker", "build", "-q", "-t", IMAGE, HUB + "/emercoin-core"], stdout=subprocess.DEVNULL).returncode: sys.exit("the image does not build")
    jobs = [subprocess.Popen([sys.executable, __file__, IMAGE, k]) for k in ("early", "late", "write")]
    sys.exit(max(j.wait() for j in jobs))
