"""The second look must say no to everything that is not exactly right. Numbers, licences and addresses here are made up.
python3 uptime/tests/test_check.py"""
import copy, hashlib, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.dont_write_bytecode = True
import check, pay


def addr(name, version=0):
    raw = hashlib.sha256(name.encode()).digest()[:20] + bytes([version]); raw += hashlib.sha256(raw).digest()[:4]
    n, s = int.from_bytes(raw, "big"), ""
    while n:
        n, i = divmod(n, 58); s = check.B58[i] + s
    return s


NOS = ["0x%03X" % i for i in range(8)]
TO = {n: addr(n) for n in NOS}
LIMITS = {"cycle": 7, "cycles": 56, "licence": 392, "all": 2000, "to": TO}
COUNT = {"week": 3, "votes": "ab" * 32, "cycles": {"0x001": 56, "0x002": 41, "0x003": 0, "0x004": 1}}
GOOD = pay.make(COUNT, {"cycle": 7, "to": TO})


class Look(unittest.TestCase):
    def test_a_good_list(self):
        self.assertEqual(GOOD["pay"], [{"no": "0x001", "cycles": 56, "coins": 392, "to": TO["0x001"]}, {"no": "0x002", "cycles": 41, "coins": 287, "to": TO["0x002"]},
                                       {"no": "0x004", "cycles": 1, "coins": 7, "to": TO["0x004"]}])
        self.assertEqual(check.why_not(GOOD, LIMITS), "")
        self.assertTrue(check.address("24GJTLPMoz61sV4J4qg1n14x5qqDwXqyJJy"))         # privateness/ness.toml: genesis_address_str

    def bad(self, why, limits=LIMITS, **line):
        d = copy.deepcopy(GOOD); d["pay"][1].update(line); got = check.why_not(d, limits); self.assertIn(why, got); self.assertTrue(got)

    def test_every_line(self):
        self.bad("do not fit", coins=288); self.bad("do not fit", coins=286); self.bad("do not fit", coins=287.0); self.bad("do not fit", coins="287"); self.bad("do not fit", cycles=40)
        self.bad("more cycles", cycles=57, coins=399); self.bad("more cycles", cycles=0, coins=0); self.bad("more cycles", cycles=-1, coins=-7); self.bad("more cycles", cycles=True, coins=7); self.bad("more cycles", cycles=41.0)
        self.bad("not a known licence", no="0x0FF"); self.bad("not a known licence", no="0x002 "); self.bad("not a line", no=2); self.bad("twice", no="0x001", to=TO["0x001"])
        self.bad("another address", to=TO["0x001"]); self.bad("another address", to=addr("thief")); self.bad("another address", to=TO["0x002"] + " "); self.bad("another address", to=None)
        self.bad("not a line", extra=1)
        self.bad("one licence may have", dict(LIMITS, licence=286))

    def test_all_together(self):
        everyone = pay.make(dict(COUNT, cycles={n: 56 for n in NOS}), {"cycle": 7, "to": TO})
        self.assertIn("together", check.why_not(everyone, LIMITS)); self.assertEqual(check.why_not(everyone, dict(LIMITS, all=8 * 392)), "")
        self.assertIn("together", check.why_not(everyone, dict(LIMITS, all=8 * 392 - 1)))

    def test_not_a_list(self):
        for d in (None, [], "yes", {}, dict(GOOD, extra=1), dict(GOOD, week=-1), dict(GOOD, week=True), dict(GOOD, week="3"), dict(GOOD, votes="ab"), dict(GOOD, pay={}), dict(GOOD, pay=[]), dict(GOOD, pay=["0x001"])):
            self.assertTrue(check.why_not(d, LIMITS), d)

    def test_limits_in_disorder(self):
        for l in (None, {}, dict(LIMITS, all=0), dict(LIMITS, all="2000"), dict(LIMITS, cycle=-7), dict(LIMITS, more=1), dict(LIMITS, to=[]), dict(LIMITS, to=dict(TO, **{"0x001": TO["0x001"][:-1] + "x"})), dict(LIMITS, to=dict(TO, **{"0x001": addr("a", 1)}))):
            self.assertIn("limits themselves", check.why_not(GOOD, l))


class Program(unittest.TestCase):
    """As a person runs it: on files, from another folder, with nothing around it."""
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.d = self.t.name; os.mkdir(self.d + "/limits"); self.put("limits/limits.json", LIMITS); self.addCleanup(self.t.cleanup)

    def put(self, name, data):
        Path(self.d, name).write_text(data if isinstance(data, str) else json.dumps(data))

    def run_(self, name="list.json"):
        p = subprocess.run([sys.executable, "-I", str(HERE / "check.py"), name, "limits"], cwd=self.d, capture_output=True, text=True, env={})
        return p.stdout, p.returncode, p.stderr

    def test_one_yes_for_a_week(self):
        self.put("list.json", GOOD); self.assertEqual(self.run_(), ("yes\n", 0, ""))
        out, rc, why = self.run_(); self.assertEqual((out, rc), ("no\n", 1)); self.assertIn("already had its yes", why)
        more = copy.deepcopy(GOOD); more["pay"][2].update(cycles=2, coins=14); self.put("list.json", more); self.assertEqual(self.run_()[0], "no\n")
        self.put("list.json", dict(GOOD, week=4)); self.assertEqual(self.run_()[0], "yes\n")

    def test_a_no_uses_nothing_up(self):
        self.put("list.json", dict(GOOD, pay=GOOD["pay"] * 2)); self.assertEqual(self.run_()[0], "no\n")
        self.assertEqual(os.listdir(self.d + "/limits"), ["limits.json"])

    def test_files_that_are_not_right(self):
        s = json.dumps(GOOD)
        for text in ("", "{", "yes", s[:-1], s.replace('"coins": 287', '"coins": 9999, "coins": 287'), s.replace("287", "NaN"), "[" * 100000):
            self.put("list.json", text); out, rc, why = self.run_(); self.assertEqual((out, rc), ("no\n", 1)); self.assertTrue(why.startswith("[check] "))
        self.assertEqual(self.run_("nowhere.json")[0], "no\n")
        os.remove(self.d + "/limits/limits.json"); self.put("list.json", GOOD); self.assertEqual(self.run_()[0], "no\n")

    def test_it_stands_alone(self):
        text = (HERE / "check.py").read_text()
        self.assertEqual([l for l in text.splitlines() if l.startswith(("import", "from"))], ["import hashlib, json, os, re, sys"])
        for word in ("socket", "urllib", "subprocess", "import_module", "__import__", "eval(", "exec("):
            self.assertNotIn(word, text)

    def test_list_maker(self):
        self.put("count.json", dict(COUNT, cycles=dict(COUNT["cycles"], **{"0x0EE": 5}))); self.put("table.json", {"cycle": 7, "to": TO})
        p = subprocess.run([sys.executable, "-I", str(HERE / "pay.py"), "count.json", "table.json"], cwd=self.d, capture_output=True, text=True)
        self.assertEqual(json.loads(p.stdout), GOOD); self.assertIn("0x0EE has no address", p.stderr); self.put("list.json", p.stdout); self.assertEqual(self.run_()[0], "yes\n")


if __name__ == "__main__":
    unittest.main()
