"""Was the node on? The rules, and nothing else: no network, no clock, no file, no wallet. Everybody who holds the same
list and the same votes gets the same result.

Every ten minutes each licence asks every other one for the hash of a new Emercoin block (a round). After three hours
(a cycle) it says yes or no about each of them, signed. That word is all that is ever handed on. A cycle counts for a
licence when more of the others say yes than no.

The list of licences begins with a first list and can only grow, change by change. Each change carries what allows it:
  new    a new licence: more than half of all licences said yes, and never more in a year than the first list says
  key    another key or another Skywire for a licence: signed with its old key, or more than half said yes (a lost key)
  gone   a licence stops: signed by itself. Nobody else can take one away
Silence is a no. The founder's signature is needed as well, but it is never enough."""
import hashlib, json, re

ROUND, CYCLE = 600, 10800
ROUNDS = CYCLE // ROUND                 # 18
NEED = 15                               # of 18: 2.5 of 3 hours, 83.35 %
WEEK = 56                               # cycles
FEWEST = 3                              # fewer votes than that decide nothing
YEAR = 365 * 8                          # cycles
MOST = 4096                             # licences a list can hold
NO = re.compile(r"0x[0-9A-F]{3}\Z")
KEY = re.compile(r"[0-9a-f]{64}\Z")
SKY = re.compile(r"0[23][0-9a-f]{64}\Z")
SIG = re.compile(r"[0-9a-f]{128}\Z")


class Wrong(ValueError):
    pass


def need(ok, why):
    if not ok:
        raise Wrong(why)


# ── signatures ──────────────────────────────────────────────────────────────
def text(founder, kind, body):
    """The exact bytes that are signed: for this programme, for this purpose, for nothing else."""
    return ("ness-uptime-1\n%s\n%s\n%s" % (founder, kind, json.dumps(body, sort_keys=True, separators=(",", ":")))).encode()


def sign(secret, founder, kind, body):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(secret).sign(text(founder, kind, body)).hex()


def public(secret):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return Ed25519PrivateKey.from_private_bytes(secret).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def signed(key, sig, founder, kind, body):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if not (isinstance(key, str) and KEY.match(key) and isinstance(sig, str) and SIG.match(sig)):
        return False
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(sig), text(founder, kind, body))
        return True
    except (InvalidSignature, ValueError):
        return False


# ── the list of licences ────────────────────────────────────────────────────
def whole(x):
    return type(x) is int and 0 <= x < 2 ** 40


def exactly(d, *names):
    need(isinstance(d, dict) and set(d) == set(names), "not the expected fields")


def person(p):
    exactly(p, "key", "sky")
    need(isinstance(p["key"], str) and KEY.match(p["key"]) and isinstance(p["sky"], str) and SKY.match(p["sky"]), "not a key")
    return p


def half(members, ballots, founder, change):
    """More than half of all licences, each with its own signature."""
    need(isinstance(ballots, dict) and len(ballots) <= MOST, "not a set of votes")
    yes = sum(1 for no, sig in ballots.items() if no in members and signed(members[no]["key"], sig, founder, "yes", change))
    return yes * 2 > len(members)


def step(members, change, allowed, founder, news, most):
    """One change of the list. members: as before it. news: when the new licences before this one came. most: of them in a year."""
    need(isinstance(change, dict), "not a change")
    kind, no, at = change.get("kind"), change.get("no"), change.get("at")
    need(isinstance(no, str) and NO.match(no) and whole(at), "not a change")
    exactly(allowed, "by", "yes"); own = allowed["by"]
    after = dict(members)
    if kind == "new":
        exactly(change, "kind", "n", "at", "no", "key", "sky")
        need(no not in members and len(members) < MOST, "%s is taken" % no)
        need(sum(1 for t in news if at - t < YEAR) < most, "more than %d new licences in a year" % most)
        need(half(members, allowed["yes"], founder, change), "%s: not more than half said yes" % no)
        after[no] = person({"key": change["key"], "sky": change["sky"]})
    elif kind == "key":
        exactly(change, "kind", "n", "at", "no", "key", "sky")
        need(no in members, "%s is not on the list" % no)
        need(signed(members[no]["key"], own, founder, "own", change) or half(members, allowed["yes"], founder, change), "%s: neither its old key nor more than half" % no)
        after[no] = person({"key": change["key"], "sky": change["sky"]})
    elif kind == "gone":
        exactly(change, "kind", "n", "at", "no")
        need(no in members and signed(members[no]["key"], own, founder, "own", change), "%s: only the licence itself can stop" % no)
        del after[no]
    else:
        raise Wrong("not a known change")
    need(len({p["key"] for p in after.values()}) == len(after) == len({p["sky"] for p in after.values()}), "one key or one Skywire for two licences")
    return after


class Book:
    """The list, checked from its first line. {"first": {"start", "licences", "new"}, "sig", "changes": [{"change", "allowed", "sig"}]}"""

    def __init__(self, founder, data):
        need(isinstance(founder, str) and KEY.match(founder), "not the founder's key")
        exactly(data, "first", "sig", "changes"); first = data["first"]
        exactly(first, "start", "licences", "new")
        need(signed(founder, data["sig"], founder, "first", first), "the first list is not signed by the founder")
        need(whole(first["start"]) and whole(first["new"]) and isinstance(first["licences"], dict) and 0 < len(first["licences"]) <= MOST and all(NO.match(n) for n in first["licences"]), "not a first list")
        for p in first["licences"].values():
            person(p)
        need(len({p["key"] for p in first["licences"].values()}) == len(first["licences"]) == len({p["sky"] for p in first["licences"].values()}), "one key or one Skywire for two licences")
        need(isinstance(data["changes"], list) and len(data["changes"]) < 10000, "not a list of changes")
        self.founder, self.data, self.start = founder, data, first["start"]
        self.steps, news, last = [(first["start"], dict(first["licences"]))], [], first["start"]
        for n, c in enumerate(data["changes"]):
            exactly(c, "change", "allowed", "sig")
            need(isinstance(c["change"], dict) and c["change"].get("n") == n + 1 and whole(c["change"].get("at")) and c["change"]["at"] >= last, "changes out of order")
            need(signed(founder, c["sig"], founder, "change", c["change"]), "change %d is not signed by the founder" % (n + 1))
            self.steps.append((c["change"]["at"], step(self.steps[-1][1], c["change"], c["allowed"], founder, news, first["new"])))
            last = c["change"]["at"]
            if c["change"]["kind"] == "new":
                news.append(last)

    def at(self, cycle):
        """Who is on the list in this cycle: what was written for a cycle holds from its start."""
        now = {}
        for since, members in self.steps:
            if since <= cycle:
                now = members
        return now

    def follows(self, old):
        """True if this is the old list with more changes behind it. Nothing that was written is ever written anew."""
        a, b = [c["change"] for c in old.data["changes"]], [c["change"] for c in self.data["changes"]]
        return self.founder == old.founder and self.data["first"] == old.data["first"] and b[:len(a)] == a and len(b) > len(a)


# ── question and answer ─────────────────────────────────────────────────────
def answer(secret, founder, asker, height, nonce, block, now):
    """What a licence says when it is asked: the hash of that block, and its clock. The nonce makes each answer new."""
    return {"block": block, "now": now, "sig": sign(secret, founder, "answer", [asker, height, nonce, block, now])}


def answered(a, key, founder, asker, height, nonce, block):
    return isinstance(a, dict) and set(a) == {"block", "now", "sig"} and whole(a["now"]) and a["block"] == block and \
        signed(key, a["sig"], founder, "answer", [asker, height, nonce, a["block"], a["now"]])


# ── the votes ───────────────────────────────────────────────────────────────
def judge(asked, got):
    """asked: rounds in which this node could ask at all. got: how many of them were answered. None: it was away too long to say."""
    return None if asked < NEED else got * ROUNDS >= NEED * asked


def vote(secret, founder, me, cycle, says):
    body = {"cycle": cycle, "from": me, "says": {n: bool(v) for n, v in says.items() if n != me}}
    return dict(body, sig=sign(secret, founder, "vote", body))


def valid(v, book):
    """A vote by someone who was on the list in that cycle. Numbers in it that were not on the list are passed over when
    counting: otherwise one licence that is taken off later would undo everybody's votes."""
    if not (isinstance(v, dict) and set(v) == {"cycle", "from", "says", "sig"} and whole(v["cycle"]) and isinstance(v["from"], str) and isinstance(v["says"], dict)):
        return False
    m = book.at(v["cycle"])
    return v["from"] in m and v["from"] not in v["says"] and len(v["says"]) <= MOST and all(NO.match(n) and type(y) is bool for n, y in v["says"].items()) and \
        signed(m[v["from"]]["key"], v["sig"], book.founder, "vote", {k: v[k] for k in ("cycle", "from", "says")})


def count(book, cycle, votes):
    """{licence: did this cycle count}. Whoever signs two different votes for one cycle has none."""
    m, by = book.at(cycle), {}
    for v in votes:
        if valid(v, book) and v["cycle"] == cycle:
            by.setdefault(v["from"], {})[json.dumps(v["says"], sort_keys=True)] = v["says"]
    one = [list(x.values())[0] for x in by.values() if len(x) == 1]
    result = {}
    for n in m:
        said = [s[n] for s in one if n in s]
        result[n] = len(said) >= FEWEST and sum(said) * 2 > len(said)
    return result


def week_of(book, cycle):
    return (cycle - book.start) // WEEK


def week(book, number, votes):
    """{licence: how many of the week's 56 cycles counted}"""
    total = {}
    for c in range(book.start + number * WEEK, book.start + (number + 1) * WEEK):
        for n, yes in count(book, c, votes.get(c, ())).items():
            total[n] = total.get(n, 0) + yes
    return total


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
