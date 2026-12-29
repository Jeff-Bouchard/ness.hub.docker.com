"""26 pretend nodes, with the real code of each: only the network, the clock and the chain are made up.
Lies, bad internet, wrong clocks, copied answers, two votes from one key, a power cut. python3 uptime/tests/test_uptime.py"""
import copy, hashlib, http.client, json, os, random, socket, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True
import node, rules

T0 = 1_800_000_000 // rules.CYCLE * rules.CYCLE
C0 = T0 // rules.CYCLE
sk = lambda name: hashlib.sha256(name.encode()).digest()
sky = lambda name: "02" + hashlib.sha256(("sky" + name).encode()).hexdigest()
F, FK = sk("founder"), rules.public(sk("founder"))


def first(names, new=2, start=C0):
    f = {"start": start, "new": new, "licences": {n: {"key": rules.public(sk(n)), "sky": sky(n)} for n in names}}
    return {"first": f, "sig": rules.sign(F, FK, "first", f), "changes": []}


def change(data, by=None, yes=(), **c):
    """The list with one more change behind it, signed by the founder, by the licence itself (by) and by those who said yes."""
    data = copy.deepcopy(data); c = dict(c, n=len(data["changes"]) + 1)
    data["changes"].append({"change": c, "allowed": {"by": rules.sign(sk(by), FK, "own", c) if by else "", "yes": {n: rules.sign(sk(n), FK, "yes", c) for n in yes}},
                            "sig": rules.sign(F, FK, "change", c)})
    return data


def number(i):
    return "0x%03X" % i


WORLDS = []


def tearDown(self):
    while WORLDS:
        w = WORLDS.pop()
        for n in w.nodes.values():
            n.store.db.close()
        w.tmp.cleanup()


class World:
    """send() is the network, t the true time. on(name, t): is this machine on. A block every 600 s, hash made up."""

    def __init__(self, n=26, data=None, seed=1):
        self.t, self.r, self.names = T0, random.Random(seed), [number(i) for i in range(n)]
        self.data, self.off, self.loss, self.wrong, self.cut, self.nodes, self.heard = data or first(self.names), {}, {}, {}, {}, {}, []
        self.tmp = tempfile.TemporaryDirectory(prefix="uptime"); self.dir = self.tmp.name; WORLDS.append(self)
        for x in self.names:
            self.join(x)

    def join(self, x):
        self.nodes[x] = node.Node(sk(x), rules.Book(FK, self.data), node.Store(os.path.join(self.dir, x)), lambda s, p, b, me=x: self.send(me, s, p, b),
                                  self.block, clock=lambda me=x: self.t + self.wrong.get(me, 0), pool=1)
        self.names = list(self.nodes)

    def block(self, h):
        tip = 700_000 + int(self.t - T0) // 600
        h = tip if h is None else h
        return (h, hashlib.sha256(b"block%d" % h).hexdigest()) if h <= tip else None

    def on(self, x):
        return not self.off.get(x, lambda t: False)(self.t)

    def net(self, x):
        return self.on(x) and not self.cut.get(x, lambda t: False)(self.t) and self.r.random() >= self.loss.get(x, 0)

    def send(self, me, to, path, body):
        x = next((n for n in self.names if sky(n) == to), None)
        if not x or not self.net(me) or not self.net(x):
            return None
        status, got = self.nodes[x].hear(sky(me), path, json.loads(json.dumps(body)))
        if path == "/ask":
            self.heard.append((me, x, body, got))
        return json.loads(json.dumps(got)) if status == 200 else None

    def rounds(self, n, each=lambda i: None):
        for i in range(n):
            each(i); self.t += 60
            for x in self.names:
                if self.on(x):
                    self.nodes[x].calls.clear(); self.nodes[x].round()
            for x in self.names:
                if self.on(x):
                    self.nodes[x].close(); self.nodes[x].gossip()
            self.t += rules.ROUND - 60

    def counts(self, cycle):
        return {x: rules.count(self.nodes[x].book, cycle, self.nodes[x].store.votes(cycle)) for x in self.names if self.on(x)}

    def one(self, test, cycle):
        """What everybody who is on has counted: it has to be the same everywhere."""
        c = self.counts(cycle); a = next(iter(c.values()))
        for x in c:
            test.assertEqual(c[x], a, "%s counts something else" % x)
        return a


class Cycles(unittest.TestCase):
    tearDown = tearDown

    def test_everything_at_once(self):
        """Three cycles. Each bad thing hits one licence, and only the licence it should hit loses a cycle."""
        w = World()
        w.off["0x005"] = lambda t: True                                             # was never on
        w.off["0x006"] = lambda t: T0 <= t < T0 + 3 * 600                           # off for 30 minutes: still 15 of 18
        w.off["0x007"] = lambda t: T0 <= t < T0 + 4 * 600                           # off for 40 minutes: 14 of 18
        for x in ("0x008", "0x009", "0x00A"): w.loss[x] = .10                       # one of ten messages is lost, each way
        w.wrong.update({"0x00B": 7200, "0x00C": -7200, "0x00D": 5 * 86400, "0x00E": -45, "0x015": -T0 + 1000})
        w.cut["0x00F"] = lambda t: T0 + 3 * 600 <= t < T0 + 5 * 600                 # 20 minutes without internet
        liars = ("0x010", "0x011", "0x012", "0x013", "0x014")                       # for 0x005, against 0x001
        for x in liars:
            def lie(n=w.nodes[x], real=w.nodes[x].store.close):
                def close(cycle, vote):
                    if vote:
                        vote = rules.vote(n.secret, FK, vote["from"], cycle, dict(vote["says"], **{"0x005": True, "0x001": False}))
                    real(cycle, vote)
                n.store.close = close
            lie()
        w.rounds(3 * rules.ROUNDS + 5)
        a, b, c = (w.one(self, C0 + i) for i in range(3))
        want = {x: x not in ("0x005", "0x007") for x in w.names}
        self.assertEqual(a, want)
        self.assertEqual(b, dict(want, **{"0x007": True})); self.assertEqual(c, b)
        votes = {v["from"]: v for v in w.nodes["0x000"].store.votes(C0)}
        self.assertNotIn("0x005", votes); self.assertNotIn("0x007", votes)          # off too long to say anything about others
        self.assertTrue(votes["0x00F"]["says"]["0x002"])                            # its own bad internet is not held against others
        for x in ("0x00B", "0x00C", "0x00D", "0x015"):
            self.assertLess(abs(w.nodes[x].now() - w.t), 2, x + " did not set its clock right")
            self.assertIn(x, votes)
        self.assertEqual(w.nodes["0x00E"].off, w.nodes["0x00E"].now() - w.nodes["0x00E"].clock())

    def test_control_the_check_can_fail(self):
        """The same world without a majority of honest nodes: then the lie does win. So the test above does measure something."""
        w = World(8); w.off["0x005"] = lambda t: True
        for x in ("0x001", "0x002", "0x003", "0x004"):
            n = w.nodes[x]; real = n.store.close
            n.store.close = lambda c, v, n=n, real=real: real(c, v and rules.vote(n.secret, FK, v["from"], c, dict(v["says"], **{"0x005": True})))
        w.rounds(rules.ROUNDS + 5)
        self.assertTrue(w.one(self, C0)["0x005"])

    def test_copied_answers(self):
        """0x003 is off. Somebody else sits on its Skywire and sends answers that were real once, or somebody else's."""
        w = World(6); w.rounds(2)
        old = [h for h in w.heard if h[1] == "0x003"]
        self.assertGreater(len(old), 5)
        real, tricks = w.send, {}
        def send(me, to, path, body):
            if to != sky("0x003"):
                return real(me, to, path, body)
            if path != "/ask":
                return None
            now = int(w.t); friend = w.nodes["0x004"]; b = w.block(None)
            tries = [old[0][3], old[-1][3], next(h[3] for h in reversed(old) if h[0] == me),                          # earlier ones
                     dict(old[-1][3], block=b[1], now=now),                                                             # with today's block written in
                     friend.hear(sky(me), "/ask", body)[1],                                                             # the friend's own answer to this very question
                     rules.answer(friend.secret, FK, me, body["height"], body["nonce"], b[1], now),
                     {"block": b[1], "now": now, "sig": rules.sign(sk("0x003"), FK, "vote", [me, body["height"], body["nonce"], b[1], now])},
                     {"block": b[1], "now": now, "sig": ""}, {"block": b[1]}, [], None, "yes", {"block": b[1], "now": True, "sig": "00" * 64}]
            i = tricks[me] = (tricks.get(me, -1) + 1) % len(tries)
            return tries[i]
        w.send = send; w.off["0x003"] = lambda t: True
        for x in w.names:
            w.nodes[x].send = lambda s, p, b, me=x: send(me, s, p, b)
        w.t = T0 + rules.CYCLE; w.rounds(rules.ROUNDS + 5)
        self.assertGreater(min(v for v in tricks.values()), -1)
        self.assertEqual(w.one(self, C0 + 1), {x: x != "0x003" for x in w.names})

    def test_block_that_it_does_not_have(self):
        """A machine whose Emercoin stands still cannot answer: the question asks for a block it has not seen."""
        w = World(6); stuck = w.nodes["0x002"]; stop = w.block(None)[0]
        stuck.block = lambda h: None if h is None or h > stop else w.block(h)
        w.rounds(rules.ROUNDS + 5)
        self.assertEqual(w.one(self, C0), {x: x != "0x002" for x in w.names})

    def test_two_votes_from_one_key(self):
        w = World(7); w.rounds(rules.ROUNDS + 4)
        n = w.nodes["0x002"]; mine = next(v for v in w.nodes["0x000"].store.votes(C0) if v["from"] == "0x002")
        other = rules.vote(n.secret, FK, "0x002", C0, dict(mine["says"], **{"0x001": False}))
        third = rules.vote(n.secret, FK, "0x002", C0, dict(mine["says"], **{"0x003": False}))
        w.nodes["0x005"].store.add([other, third]); w.rounds(3)
        for x in w.names:
            self.assertEqual(sum(v["from"] == "0x002" for v in w.nodes[x].store.votes(C0)), 2)
        self.assertEqual(set(w.one(self, C0).values()), {True})
        said = [v for v in w.nodes["0x004"].store.votes(C0)]
        five = [v for v in said if v["from"] in ("0x000", "0x003")] + [v for v in said if v["from"] == "0x002"]
        self.assertFalse(rules.count(w.nodes["0x004"].book, C0, five)["0x005"], "a double vote was counted")

    def test_power_cut(self):
        """The machine comes back with what was on its disk: it does not vote twice, and its rounds are still there."""
        w = World(6); w.rounds(rules.ROUNDS - 3)
        def again(x):
            w.nodes[x].store.db.close(); w.join(x)
        again("0x001"); w.rounds(4)
        votes = w.nodes["0x001"].store.votes(C0)
        self.assertIn("0x001", [v["from"] for v in votes])
        again("0x001"); n = w.nodes["0x001"]
        n.store.round(C0 * rules.ROUNDS, []); n.store.close(C0, rules.vote(n.secret, FK, "0x001", C0, {"0x002": False}))
        self.assertEqual(n.store.votes(C0), votes)

    def test_week_and_forgetting(self):
        w = World(5)
        w.off["0x003"] = lambda t: t < T0 + 5 * rules.CYCLE
        book = w.nodes["0x000"].book
        for c in range(C0, C0 + rules.WEEK):                                        # the week's votes, made directly: the rounds are tested above
            v = [rules.vote(sk(x), FK, x, c, {y: y != "0x003" or c >= C0 + 5 for y in w.names if y != x}) for x in w.names if x != "0x003" or c >= C0 + 5]
            for i, x in enumerate(n for n in w.names if n != "0x003"):
                w.nodes[x].store.add(v[i:] + v[:i])
        w.off.clear(); w.t = T0 + rules.WEEK * rules.CYCLE; w.rounds(3)
        weeks = [w.nodes[x].week(0) for x in w.names]
        self.assertEqual(weeks[0]["cycles"], {x: 51 if x == "0x003" else 56 for x in w.names})
        for x in weeks:
            self.assertEqual(x, weeks[0])
        self.assertEqual(w.nodes["0x003"].mine(), {"no": "0x003", "week": 1, "yes": 0, "of": 0, "last": 51})
        w.t = T0 + 2 * rules.WEEK * rules.CYCLE + 60; w.rounds(1)
        self.assertEqual([w.nodes[x].store.have() for x in w.names], [{}] * 5)      # two weeks later nothing is left
        self.assertIsNone(book.at(C0 - 1).get("0x000"))


class Doors(unittest.TestCase):
    tearDown = tearDown

    def test_strangers(self):
        w = World(5); n = w.nodes["0x000"]; q = {"height": 700_000, "nonce": "0" * 64}
        self.assertEqual(n.hear(sky("0x001"), "/ask", q)[0], 200)
        for who in (sky("stranger"), "", None, sky("0x001").upper()):
            for p in ("/ask", "/have", "/votes", "/list"):
                self.assertEqual(n.hear(who, p, q), (403, {}))
        for bad in ({}, {"height": -1, "nonce": "0" * 64}, {"height": True, "nonce": "0" * 64}, {"height": 1.5, "nonce": "0" * 64}, {"height": 1, "nonce": "x"}, {"height": 1, "nonce": 7}):
            self.assertEqual(n.hear(sky("0x001"), "/ask", bad)[0], 400)
        self.assertEqual(n.hear(sky("0x001"), "/ask", dict(q, height=800_000))[0], 503)
        self.assertEqual(n.hear(sky("0x001"), "/key", {})[0], 404)
        self.assertEqual(max(n.hear(sky("0x002"), "/ask", q)[0] for _ in range(node.A_MINUTE + 1)), 429)

    def test_what_a_neighbour_hands_over_is_checked(self):
        w = World(5); w.rounds(rules.ROUNDS + 1); n = w.nodes["0x000"]; before = n.store.votes(C0)
        good = rules.vote(sk("0x001"), FK, "0x001", C0, {"0x002": True})
        for bad in (dict(good, says={"0x002": False}), dict(good, **{"from": "0x002"}), dict(good, cycle=C0 - 1), dict(good, extra=1), dict(good, sig=good["sig"][:-2] + "00"),
                    rules.vote(sk("stranger"), FK, "0x001", C0, {"0x002": True}), rules.vote(sk("stranger"), FK, "0x0FF", C0, {"0x002": True}),
                    dict(rules.vote(sk("0x001"), FK, "0x001", C0, {}), says={"0x001": True}), rules.vote(sk("0x001"), "0" * 64, "0x001", C0, {"0x002": True}), 5, None, [], "yes"):
            self.assertFalse(rules.valid(bad, n.book), bad)
        self.assertTrue(rules.valid(good, n.book))
        future = rules.vote(sk("0x001"), FK, "0x001", C0 + 50, {"0x002": True})
        for lie in (None, [], {"changes": "x", "votes": {}}, {"changes": 0, "votes": {str(C0): "x", str(C0 + 50): "y", "z": 1}}, {"changes": 9, "votes": {str(C0): "x"}}):
            n.send = lambda s, p, b: lie if p == "/have" else {"votes": [future, dict(good, sig="00" * 64), 7, {}]} if p == "/votes" else {"first": 1}
            n.gossip()
        self.assertEqual(n.store.votes(C0), before); self.assertEqual(n.store.votes(C0 + 50), [])


class Lists(unittest.TestCase):
    tearDown = tearDown

    A = [number(i) for i in range(6)]

    def bad(self, data, why):
        with self.assertRaisesRegex(rules.Wrong, why):
            rules.Book(FK, data)

    def new(self, i, at=C0 + 9, **k):
        x = number(i); return dict({"kind": "new", "at": at, "no": x, "key": rules.public(sk(x)), "sky": sky(x)}, **k)

    def test_new_licences_only_by_vote(self):
        d = first(self.A)
        self.bad(change(d, **self.new(9)), 'not more than half')                                          # the founder alone
        self.bad(change(d, yes=self.A[:3], **self.new(9)), 'not more than half')                          # half is not more than half
        self.bad(change(d, yes=self.A[:3] + ["0x0AA", "0x0AB"], **self.new(9)), 'not more than half')     # votes of nobody
        ok = change(d, yes=self.A[:4], **self.new(9)); b = rules.Book(FK, ok)
        self.assertNotIn("0x009", b.at(C0 + 8)); self.assertIn("0x009", b.at(C0 + 9))
        moved = copy.deepcopy(ok); moved["changes"][0]["change"]["key"] = rules.public(sk("thief"))
        self.bad(moved, 'not signed by the founder')
        moved["changes"][0]["sig"] = rules.sign(F, FK, "change", moved["changes"][0]["change"]); self.bad(moved, 'not more than half')     # the votes were for another key
        twice = change(ok, yes=self.A[:4], **self.new(10)); twice["changes"][1]["allowed"] = ok["changes"][0]["allowed"]; self.bad(twice, 'not more than half')
        no = copy.deepcopy(ok); no["changes"][0]["sig"] = "00" * 64; self.bad(no, 'not signed by the founder')    # the vote without the founder
        self.bad(change(d, yes=self.A, **self.new(3)), 'is taken')                              # a number that is taken
        self.bad(change(d, yes=self.A, **self.new(9, key=rules.public(sk("0x001")))), 'for two licences'); self.bad(change(d, yes=self.A, **self.new(9, sky=sky("0x001"))), 'for two licences')
        self.bad(change(d, yes=self.A, **self.new(9, no="0x9")), 'not a change'); self.bad(change(d, yes=self.A, **self.new(9, extra=1)), 'not the expected')

    def test_only_so_many_a_year(self):
        d = first(self.A, new=2); everyone = self.A + [number(20), number(21)]
        d = change(d, yes=everyone, **self.new(20, C0 + 10)); d = change(d, yes=everyone, **self.new(21, C0 + 11))
        self.bad(change(d, yes=everyone, **self.new(22, C0 + 12)), 'more than 2 new'); self.bad(change(d, yes=everyone, **self.new(22, C0 + 9 + rules.YEAR)), 'more than 2 new')
        rules.Book(FK, change(d, yes=everyone, **self.new(22, C0 + 10 + rules.YEAR)))
        self.bad(change(d, yes=everyone, **self.new(22, C0 + 5)), 'out of order')                   # written back in time

    def test_keys_and_leaving(self):
        d = first(self.A); k = {"kind": "key", "at": C0 + 3, "no": "0x002", "key": rules.public(sk("lost and new")), "sky": sky("0x002")}
        self.bad(change(d, **k), 'neither its old key'); self.bad(change(d, by="0x003", **k), 'neither its old key'); self.bad(change(d, yes=self.A[:3], **k), 'neither its old key')
        for ok in (change(d, by="0x002", **k), change(d, yes=self.A[2:], **k)):
            self.assertEqual(rules.Book(FK, ok).at(C0 + 3)["0x002"]["key"], k["key"])
        g = {"kind": "gone", "at": C0 + 3, "no": "0x002"}
        self.bad(change(d, yes=self.A, **g), 'only the licence itself'); self.bad(change(d, by="0x003", **g), 'only the licence itself')   # nobody can take a licence away
        self.assertNotIn("0x002", rules.Book(FK, change(d, by="0x002", **g)).at(C0 + 3))
        self.bad(change(d, yes=self.A, kind="all", at=C0 + 3, no="0x002"), 'not a known change')

    def test_what_was_written_stays(self):
        d = first(self.A); one, two = change(d, yes=self.A, **self.new(9)), change(d, yes=self.A, **self.new(10))
        B = lambda x: rules.Book(FK, x)
        self.assertTrue(B(one).follows(B(d))); self.assertFalse(B(two).follows(B(one))); self.assertFalse(B(d).follows(B(one))); self.assertFalse(B(d).follows(B(d)))
        self.assertFalse(B(change(two, yes=self.A, **self.new(11))).follows(B(one)))
        w = World(6, data=d); n = w.nodes["0x000"]
        self.assertTrue(n.newer(one)); self.assertFalse(n.newer(change(two, yes=self.A, **self.new(11))))
        for junk in (None, 5, [], {}, {"first": {}, "sig": "", "changes": []}, dict(one, first=dict(one["first"], start=0)), dict(one, changes=[1, 2])):
            self.assertFalse(n.newer(junk))
        self.assertEqual(n.book.data, one)
        w.rounds(6)                                                                 # and it reaches everybody by itself
        for x in w.names:
            self.assertEqual(w.nodes[x].book.data, one)

    def test_somebody_who_leaves_takes_nobody_along(self):
        w = World(6); w.rounds(rules.ROUNDS + 4); before = w.one(self, C0)
        d = change(w.data, by="0x005", kind="gone", at=C0, no="0x005"); w.nodes["0x000"].newer(d)
        after = w.counts(C0)["0x000"]
        self.assertEqual(after, {x: y for x, y in before.items() if x != "0x005"})

    def test_first_list(self):
        rules.Book(FK, first(self.A))
        self.bad(dict(first(self.A), sig="00" * 64), 'not signed by the founder'); self.bad(first([]), 'not a first list'); self.bad(first(["7"]), 'not a first list'); self.bad(first(self.A, new=-1), 'not a first list'); self.bad(first(self.A, new=True), 'not a first list'); self.bad(5, 'not the expected')
        d = first(self.A)["first"]; d["licences"]["0x001"] = d["licences"]["0x002"]; self.bad({"first": d, "sig": rules.sign(F, FK, "first", d), "changes": []}, 'for two licences')


class Programs(unittest.TestCase):
    """The programs as people run them: the owner's tool, a holder's computer, the door as it stands open."""
    HERE = Path(__file__).resolve().parents[1]

    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="uptime"); self.addCleanup(t.cleanup); self.d = Path(t.name)

    def do(self, who, tool, *a, ok=True):
        p = subprocess.run([sys.executable, "-I", "-B", str(self.HERE / tool), *a], cwd=self.d, capture_output=True, text=True, env={"NESS_UPTIME_HOME": str(self.d / who), "NESS_OWNER_HOME": str(self.d / who)})
        self.assertEqual(p.returncode == 0, ok, p.stderr); self.assertNotIn("Traceback", p.stderr)
        return (p.stdout if ok else p.stderr).strip()

    def give(self, lines, day="2030-01-01", new="2", ok=True, owner="owner"):
        (self.d / "lines").write_text("\n".join(lines) + "\n"); out = self.do(owner, "owner.py", "first", "lines", day, new, ok=ok)
        if ok: (self.d / "given.json").write_text(out)
        return out

    def test_from_the_first_key_to_the_first_list(self):
        keys = {x: self.do(x, "node.py", "key") for x in "abc"}
        self.assertEqual(self.do("a", "node.py", "key"), keys["a"]); self.assertEqual(oct((self.d / "a/key").stat().st_mode & 0o777), "0o600")
        lines = ["%s %s %s" % (number(i), keys[x], sky(x)) for i, x in enumerate("ab")]
        for bad, why in ((lines + lines[:1], "not one licence"), (["0x000 " + keys["a"]], "not one licence"), (["7 %s %s" % (keys["a"], sky("a"))], "not a first list"), ([], "not a first list"), ([lines[0], "0x001 %s %s" % (keys["a"], sky("b"))], "one key or one Skywire")):
            self.assertIn(why, self.give(bad, ok=False, owner="other"))
        self.assertIn("does not match format", self.give(lines, day="soon", ok=False, owner="other"))
        given = json.loads(self.give(lines)); self.assertEqual(given["list"]["first"]["start"] * rules.CYCLE, 1893456000)
        self.assertIn("signed already", self.give(lines, ok=False))                 # and never a second first list
        self.assertEqual(self.do("a", "node.py", "take", "given.json", sky("a")), "0x000"); self.assertEqual(self.do("a", "node.py", "take", "given.json", sky("a")), "0x000")
        self.assertIn("key is not on it", self.do("c", "node.py", "take", "given.json", sky("c"), ok=False)); self.assertIn("another Skywire key", self.do("b", "node.py", "take", "given.json", sky("a"), ok=False))
        self.assertFalse((self.d / "c/list.json").exists()); self.assertFalse((self.d / "b/list.json").exists())
        self.give(lines, owner="thief"); self.assertIn("somebody else's list", self.do("a", "node.py", "take", "given.json", sky("a"), ok=False))
        self.assertEqual(json.loads((self.d / "a/list.json").read_text()), given["list"])
        for junk in ("", "[]", "{}", json.dumps(dict(given, founder="00" * 32)), json.dumps(dict(given, more=1)), "[" * 100000):
            (self.d / "junk").write_text(junk); self.do("b", "node.py", "take", "junk", sky("b"), ok=False)
        self.assertEqual(json.loads(self.do("a", "node.py", "mine")), {"no": "0x000", "week": None})
        self.assertEqual(json.loads(self.do("a", "node.py", "week", "0"))["cycles"], {"0x000": 0, "0x001": 0})

    def test_the_door(self):
        w = World(4); n = w.nodes["0x000"]; port = socket.create_server(("127.0.0.1", 0)); node.PORT = port.getsockname()[1]; port.close()
        d = node.door(n); threading.Thread(target=d.serve_forever, daemon=True).start(); self.addCleanup(lambda: (d.shutdown(), d.server_close()))
        self.assertEqual(d.server_address[0], "127.0.0.1")

        def ask(path, body=b"{}", method="POST", **h):
            c = http.client.HTTPConnection("127.0.0.1", node.PORT, timeout=5); c.putrequest(method, path, skip_host="Host" in h)
            for k, v in h.items():
                for x in v if isinstance(v, list) else [v]: c.putheader(k.replace("_", "-"), x)
            if "Content_Length" not in h and method == "POST": c.putheader("Content-Length", str(len(body)))
            c.endheaders(body if method == "POST" else None); r = c.getresponse(); got = r.read(); c.close()
            return r.status, json.loads(got) if got[:1] == b"{" else got
        me, q = sky("0x001"), json.dumps({"height": 700_000, "nonce": "0" * 64}).encode()
        self.assertTrue(rules.answered(ask("/ask", q, X_Skywire_Remote_PK=me)[1], rules.public(sk("0x000")), FK, "0x001", 700_000, "0" * 64, w.block(700_000)[1]))
        self.assertEqual(ask("/ask", q)[0], 403); self.assertEqual(ask("/ask", q, X_Skywire_Remote_PK=[me, me])[0], 403); self.assertEqual(ask("/ask", q, X_Skywire_Remote_PK=sky("x"))[0], 403)
        self.assertEqual(ask("/ask", b"x" * 5000, X_Skywire_Remote_PK=me)[0], 403); self.assertEqual(ask("/ask", b"{", X_Skywire_Remote_PK=me)[0], 400); self.assertEqual(ask("/ask", q, X_Skywire_Remote_PK=me, Content_Length="-1")[0], 403)
        hung = [socket.create_connection(("127.0.0.1", node.PORT)) for _ in range(60)]; time.sleep(.5)       # 60 who say nothing
        self.assertLess(threading.active_count(), 45); [h.close() for h in hung]; time.sleep(.5)
        self.assertEqual(ask("/mine", method="GET")[0], 200)                         # this computer's own screen
        self.assertEqual(ask("/mine", method="GET", X_Skywire_Remote_PK=me)[0], 404); self.assertEqual(ask("/mine", method="GET", Host="evil.example")[0], 404); self.assertEqual(ask("/list", method="GET")[0], 404)

    def test_what_comes_back_through_skywire(self):
        """A stand-in for Skywire's door: whatever comes back, the node goes on, and it never asks for anything but <key>.dmsg."""
        good = b'HTTP/1.0 200 OK\r\n\r\n{"a": 1}'; heard = []
        srv = socket.create_server(("127.0.0.1", 0)); self.addCleanup(srv.close); node.DOOR, node.PORT = srv.getsockname()[1], 47000   # whatever it is here

        def serve(reply, hello=b"\x05\x00", go=b"\x05\x00\x00\x01\0\0\0\0\0\0"):
            c, _ = srv.accept(); c.recv(3); c.sendall(hello)
            with c:
                heard.append(c.recv(300)); c.sendall(go); c.recv(9000); c.sendall(reply)

        def ask(*a, **k):
            t = threading.Thread(target=lambda: self.quiet(serve, *a, **k), daemon=True); t.start(); r = node.through_skywire(sky("x"), "/ask", {"q": 1}, 3); t.join(5); return r
        self.assertEqual(ask(good), {"a": 1}); self.assertEqual(heard[0], b"\x05\x01\x00\x03\x47" + sky("x").encode() + b".dmsg" + (46608).to_bytes(2, "big"))         # the same port at everybody's
        self.assertEqual(ask(good, go=b"\x05\x00\x00\x03\x02ab\0\0"), {"a": 1})
        for bad in (b"", b"HTTP/1.0 200 OK\r\n\r\n<!doctype html>Connecting", b"HTTP/1.0 403 No\r\n\r\n{}", b"junk", b"\r\n\r\n{}", b"HTTP/1.0 200 OK\r\n\r\n" + b"[" * 200000):
            self.assertIsNone(ask(bad), bad[:40])
        self.assertIsNone(ask(good, hello=b"\x05\xff")); self.assertIsNone(ask(good, go=b"\x05\x04\x00\x01\0\0\0\0\0\0")); self.assertIsNone(ask(good, go=b"\x05"))
        n = len(heard)
        for to in ("example.com", "127.0.0.1", "", sky("x") + ".evil.example", sky("x")[:-1]):
            self.assertIsNone(node.through_skywire(to, "/ask", {}, 2))
        self.assertEqual(len(heard), n)

    @staticmethod
    def quiet(f, *a, **k):
        try: f(*a, **k)
        except OSError: pass


if __name__ == "__main__":
    unittest.main(verbosity=1)
