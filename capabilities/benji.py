#!/usr/bin/env python3
"""
benji.py: closed capability sets for agents, on the 24 keys of the Benji piano.

    This program answers PERMIT or REFUSE to one question from signed records on
    chain: the grant, and a separate sanity check. Nothing in the agent's context
    can change that answer. It runs nothing itself. See keybed.py.

    permit <agent> < proposal.json      answer one proposal
    open <agent>                        start the ledger of a new grant
    build <template> <out>              fill in, sign and write all objects
    state <file.obj>                    new | update | same, for benji-worm.sh
    init | root-line | keys             see benji-worm.sh
    watch [--once]                      alert on records assigned to our address
                                        or on our names that our key did not sign

A proposal is exactly:
    {"id": "<32 hex, never used before>", "note": "G4", "args": {"name": "ness.cx"}}

Exit codes: 0 PERMIT, 1 refused as wrong, 3 refused as not provable.

Method: J.-F. Bouchard, Authority Is Not a Function of Context, v2.0.
"""
import argparse, base64, hashlib, hmac, json, os, re, sys, time
import xml.etree.ElementTree as ET

import ness_proof as proof
from ness_proof import Invalid, Unproven

KEY, CAP, STOP, FLEET, CHECK = (f"ness:worm:{t}:1.0" for t in ("key", "cap", "stop", "fleet", "check"))
SLOTS = 8                       # every list on chain shows 8 entries, used or not

# The keybed: 24 notes, one action each. "pick" is a choice from a closed list,
# "uint" a whole number in a range. There is no third kind: no free text.
BED = {
    "C4":  ("identity.show",   {"who": "pick"}),
    "C#4": ("entropy.mix",     {"bytes": "uint"}),
    "D4":  ("radio.link",      {"peer": "pick"}),
    "D#4": ("tlsa.check",      {"endpoint": "pick"}),
    "E4":  ("vpn.link",        {"peer": "pick"}),
    "F4":  ("skywire.route",   {"peer": "pick"}),
    "F#4": ("emerssh.check",   {"host": "pick"}),
    "G4":  ("emerdns.resolve", {"name": "pick"}),
    "G#4": ("enumer.lookup",   {"alias": "pick"}),
    "A4":  ("worm.read",       {"record": "pick"}),
    "A#4": ("dpo.check",       {}),
    "B4":  ("emerssl.check",   {"cert": "pick"}),
    "C5":  ("uheprng.draw",    {"bytes": "uint"}),
    "C#5": ("skywire.announce", {"route": "pick"}),
    "D5":  ("pbat.check",      {"token": "pick"}),
    "D#5": ("voprf.token",     {"count": "uint"}),
    "E5":  ("content.fetch",   {"content": "pick"}),
    "F5":  ("randpay.pay",     {"payee": "pick", "hours": "uint"}),
    "F#5": ("vrf.reveal",      {"round": "uint"}),
    "G5":  ("x402.pay",        {"endpoint": "pick", "hours": "uint"}),
    "G#5": ("nvs.show",        {"name": "pick"}),
    "A5":  ("nch.spend",       {"hours": "uint"}),
    "A#5": ("exit.use",        {"edge": "pick"}),
    "B5":  ("persona.use",     {"persona": "uint"}),
}
assert len(BED) == 24
AGENT = re.compile(r"[0-9a-f]{32}")


def commit(salt, note, param, value):
    """What goes on chain in place of a contact, a name or an address. Without
    the salt, which stays home, nobody can test a guess against it."""
    msg = "\n".join(("ness-pick-1", note, param, value)).encode()
    return base64.b64encode(hmac.new(salt, msg, hashlib.sha256).digest()).decode()


# ------------------------------------------------------------ shape of objects
def check_limits(el, note, granted):
    """The limits under a <key>, against the keybed. {param: (min, max) | [..]}"""
    want, got = BED[note][1], {}
    for p in el:
        name = p.get("name")
        if name in got or want.get(name) != p.tag:
            raise Invalid(f"{note}: limit '{name}' is not on this key")
        if p.tag == "uint":
            proof.attrs(p, "name", "min", "max")
            got[name] = (proof.uint(p.get("min"), "min"), proof.uint(p.get("max"), "max"))
            if len(p) or got[name][0] > got[name][1]:
                raise Invalid(f"{note}: '{name}' has no valid range")
        else:
            proof.attrs(p, "name")
            if len(p) != (SLOTS if granted else 0):
                raise Invalid(f"{note}: '{name}' does not show {SLOTS} entries")
            for ok in p:
                proof.attrs(ok, "is")
                proof.b64(ok.get("is"), 32, "entry")
                if ok.tag != "ok" or len(ok):
                    raise Invalid(f"{note}: '{name}' holds something else than entries")
            got[name] = [ok.get("is") for ok in p]
    if set(got) != set(want):
        raise Invalid(f"{note}: a limit is missing: {', '.join(sorted(set(want) - set(got)))}")
    return got


def check_key(el, note):
    if el.tag != "key" or note not in BED or el.get("note") != note or el.get("action") != BED[note][0]:
        raise Invalid(f"{note}: this is not that key of the keybed")
    proof.attrs(el, "note", "action", "cost", "nonce", "until", "sig")
    proof.b64(el.get("nonce"), 16, "nonce")
    return proof.uint(el.get("cost"), "cost"), check_limits(el, note, False)


def check_cap(el):
    if el.tag != "cap":
        raise Invalid("not a capability object")
    proof.attrs(el, "budget", "uses", "from", "nonce", "until", "sig")
    keys = {}
    for k in el:
        note = k.get("note")
        if k.tag != "key" or note not in BED or note in keys:
            raise Invalid("the grant names a key that is not on the keybed, or one twice")
        proof.attrs(k, "note", "uses")
        keys[note] = (proof.uint(k.get("uses"), "uses"), check_limits(k, note, True))
    return {"budget": proof.uint(el.get("budget"), "budget"), "uses": proof.uint(el.get("uses"), "uses"),
            "from": proof.uint(el.get("from"), "from"), "keys": keys,
            "nonce": proof.b64(el.get("nonce"), 16, "nonce").hex()}


def check_sanity(el):
    """The second object. The grant says what may be done, this one whether a yes makes sense now:
    cost = most coin hours one yes may cost, gap = blocks between two, day = how many in 175 blocks,
    wait = seconds a question stays open. A key that is not here is refused, granted or not."""
    if el.tag != "check":
        raise Invalid("not a sanity check")
    proof.attrs(el, "wait", "nonce", "until", "sig")
    proof.b64(el.get("nonce"), 16, "nonce")
    keys = {}
    for k in el:
        proof.attrs(k, "note", "cost", "gap", "day")
        if k.tag != "key" or len(k) or k.get("note") not in BED or k.get("note") in keys:
            raise Invalid("the sanity check names a key that is not on the keybed, or one twice")
        keys[k.get("note")] = tuple(proof.uint(k.get(a), a) for a in ("cost", "gap", "day"))
    return {"wait": proof.uint(el.get("wait"), "wait", 3600), "keys": keys}


def check_stop(el):
    if el.tag != "stop":
        raise Invalid("not a stop list")
    proof.attrs(el, "all", "nonce", "until", "sig")
    if el.get("all") not in ("yes", "no"):
        raise Invalid("the stop list says neither yes nor no")
    ids = set()
    for a in el:
        proof.attrs(a, "id")
        if a.tag != "agent" or len(a) or not AGENT.fullmatch(a.get("id")):
            raise Invalid("the stop list holds something that is not an agent id")
        ids.add(a.get("id"))
    return el.get("all") == "yes", ids


# ------------------------------------------------------------------ the answer
def read_proposal(raw):
    def once(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise Invalid("the proposal says something twice")
        return d
    if len(raw) > 4096:
        raise Invalid("the proposal is too long")
    try:
        p = json.loads(raw, object_pairs_hook=once)
    except (ValueError, RecursionError):
        raise Invalid("not a proposal")
    if not isinstance(p, dict) or set(p) != {"id", "note", "args"} or not isinstance(p["args"], dict):
        raise Invalid("a proposal is exactly id, note and args")
    if not isinstance(p["id"], str) or not AGENT.fullmatch(p["id"]):
        raise Invalid("the proposal id is not 32 hex digits")
    if not isinstance(p["note"], str) or p["note"] not in BED:
        raise Invalid("there is no such key on the keybed")
    if set(p["args"]) != set(BED[p["note"]][1]):
        raise Invalid("the arguments are not the ones of this key")
    for name, kind in BED[p["note"]][1].items():
        v = p["args"][name]
        if type(v) is not (int if kind == "uint" else str) or (kind == "pick" and len(v) > 512):
            raise Invalid(f"argument '{name}' has the wrong type")
    return p


class Ledger:
    """What a grant has used up. Lost, locked or damaged means refused."""

    def __init__(self, home, agent, nonce):
        self.path = os.path.join(home, f"ledger-{agent}-{nonce}.json")
        self.lock = self.path + ".lock"

    def __enter__(self):
        end = time.time() + 10
        while True:
            try:
                os.close(os.open(self.lock, os.O_CREAT | os.O_EXCL, 0o600))
                return self
            except FileExistsError:
                if time.time() > end:
                    raise Unproven(f"the ledger is locked. If nothing else is running, remove {self.lock}")
                time.sleep(0.05)
            except OSError as e:
                raise Unproven(f"the ledger folder cannot be used ({type(e).__name__})")

    def __exit__(self, *_):
        os.unlink(self.lock)

    def start(self):
        try:
            proof.write_private(self.path, json.dumps({"spent": 0, "uses": {}, "ids": [], "at": {}}))
        except FileExistsError:
            raise Unproven("this grant already has a ledger. It is never reset")

    def read(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
            ok = set(d) == {"spent", "uses", "ids", "at"} and type(d["spent"]) is int and d["spent"] >= 0 \
                and isinstance(d["ids"], list) and isinstance(d["uses"], dict) \
                and all(k in BED and type(v) is int and v >= 0 for k, v in d["uses"].items()) \
                and sum(d["uses"].values()) == len(d["ids"]) \
                and {k: len(v) for k, v in d["at"].items()} == d["uses"] \
                and all(type(b) is int for v in d["at"].values() for b in v)
        except FileNotFoundError:
            raise Unproven("no ledger for this grant. Start it once with: open <agent>")
        except (OSError, ValueError, TypeError, AttributeError):
            ok = False
        if not ok:
            raise Unproven("the ledger is damaged")
        return d

    def write(self, d):
        tmp = self.path + ".new"
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(d, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)


def grants(chain, agent):
    if not AGENT.fullmatch(agent):
        raise Invalid("an agent id is 32 hex digits, never a name")
    for el in chain.signed("worm:stop:ness", STOP):
        everyone, ids = check_stop(el)
        if everyone or agent in ids:
            raise Invalid("stopped by the stop list")
    caps = [check_cap(el) for el in chain.signed(f"worm:cap:ness:{agent}", CAP)]
    if any(chain.tip < c["from"] for c in caps):
        raise Invalid("the grant has not begun yet")
    return caps


def permit(chain, home, agent, raw, use=True):
    """Every check there is. With use=False the same ones, and nothing is used up."""
    p = read_proposal(raw)
    note, args = p["note"], p["args"]
    caps = grants(chain, agent)
    sane = [check_sanity(el) for el in chain.signed(f"worm:check:ness:{agent}", CHECK)]
    keys = [check_key(el, note) for el in chain.signed(f"worm:key:ness:{note}", KEY)]
    if any(note not in c["keys"] for c in caps):
        raise Invalid(f"{note} is not in this agent's grant")
    if any(note not in s["keys"] for s in sane):
        raise Invalid(f"{note} is not in the sanity check")
    salt = None
    for name, kind in BED[note][1].items():
        v = args[name]
        if kind == "uint":
            for low, high in [k[1][name] for k in keys] + [c["keys"][note][1][name] for c in caps]:
                if not low <= v <= high:
                    raise Invalid(f"'{name}' is outside {low} to {high}")
        else:
            salt = salt or read_salt(home)
            mark = commit(salt, note, name, v)
            if any(mark not in c["keys"][note][1][name] for c in caps):
                raise Invalid(f"'{name}' is not on the list of this grant")
    cost = max(k[0] for k in keys) + args.get("hours", 0)
    if any(cost > s["keys"][note][0] for s in sane):
        raise Invalid(f"sanity check: {cost} hours are too much for one yes")
    with Ledger(home, agent, caps[0]["nonce"]) as book:
        d = book.read()
        at = d["at"].get(note, [])
        for s in sane:
            _, gap, day = s["keys"][note]
            if at and chain.tip - at[-1] < gap:
                raise Invalid("sanity check: too soon after the last one")
            if sum(b > chain.tip - proof.BLOCKS_PER_DAY for b in at) >= day:
                raise Invalid("sanity check: enough for one day")
        if p["id"] in d["ids"]:
            raise Invalid("this proposal was already used")
        used = d["uses"].get(note, 0)
        for c in caps:
            if d["spent"] + cost > c["budget"]:
                raise Invalid(f"the budget is used up ({d['spent']} of {c['budget']} hours)")
            if len(d["ids"]) >= c["uses"] or used >= c["keys"][note][0]:
                raise Invalid("the number of uses is used up")
        done = {"answer": "PERMIT", "id": p["id"], "note": note, "action": BED[note][0], "args": args, "cost": cost,
                "left": min(c["budget"] for c in caps) - d["spent"] - cost, "block": chain.tip, "wait": min(s["wait"] for s in sane)}
        if not use:
            return done
        d["spent"] += cost
        d["uses"][note] = used + 1
        d["ids"].append(p["id"])
        d["at"][note] = at + [chain.tip]
        book.write(d)                   # used up first, answered second
    return done


# --------------------------------------------------------------- making objects
def read_salt(home):
    try:
        with open(os.path.join(home, "salt")) as f:
            return bytes.fromhex(re.fullmatch(r"([0-9a-f]{64})\n?", f.read()).group(1))
    except (OSError, AttributeError):
        raise Unproven("the salt file is missing or damaged")


def read_agent(home):
    try:
        with open(os.path.join(home, "agent.id")) as f:
            return re.fullmatch(r"([0-9a-f]{32})\n?", f.read()).group(1)
    except (OSError, AttributeError):
        raise Unproven("agent.id is missing or damaged")


def read_lists(home):
    out = {}
    try:
        with open(os.path.join(home, "lists.txt"), encoding="utf-8") as f:
            rows = [l.split("#")[0].split() for l in f]
    except OSError:
        raise Unproven("lists.txt is missing")
    for row in filter(None, rows):
        if len(row) != 2:
            raise Invalid("lists.txt: each line is a list name and one value")
        out.setdefault(row[0], []).append(row[1])
    return out


def build(args):
    """Template in, finished signed objects out. The template says what, this
    adds nonce, until, sig and the closed lists, then checks its own work."""
    with open(args.template, encoding="utf-8") as f:
        text = f.read()
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise Invalid("template not allowed")
    top = ET.fromstring(text)
    chain, home = pinned_chain(args), args.home
    agent, key, made, seen = read_agent(home), proof.load_authority(os.path.join(home, "authority.json")), [], set()
    os.makedirs(args.out, mode=0o700, exist_ok=True)
    if os.listdir(args.out):
        raise Unproven(f"{args.out} is not empty")
    for o in top:
        proof.attrs(o, "name", "days")
        name, days = o.get("name").replace("{agent}", agent), proof.uint(o.get("days"), "days", 3650)
        if o.tag != "object" or len(o) != 1 or name in seen or not days:
            raise Invalid(f"{name}: not one object, or twice, or no days")
        seen.add(name)
        body = o[0]
        for el in body.iter():
            el.text = el.tail = None
        body.set("nonce", base64.b64encode(os.urandom(16)).decode())
        body.set("until", str(chain.tip + days * proof.BLOCKS_PER_DAY))
        if body.tag == "cap":
            fill_cap(chain, home, body)
        schema = {"key": KEY, "cap": CAP, "stop": STOP, "fleet": FLEET, "check": CHECK}.get(body.tag)
        value = proof.sign(key, name, schema or "", body)
        check_object(name, value, agent)
        made.append((name, days, value))
    want = {f"worm:key:ness:{n}" for n in BED} | {"worm:stop:ness", f"worm:cap:ness:{agent}", f"worm:check:ness:{agent}"}
    if not want <= seen:
        raise Invalid(f"the template is missing: {', '.join(sorted(want - seen))}")
    for i, (name, days, value) in enumerate(made, 1):
        # four lines: exactly what emercoin-cli -stdin takes
        proof.write_private(os.path.join(args.out, f"{i:02d}.obj"), f"{name}\n{value}\n{days}\n{chain.owner}\n")
    print(f"{len(made)} objects signed, largest {max(len(v) for _, _, v in made)} bytes, in {args.out}")


def fill_cap(chain, home, body):
    lists, salt = None, read_salt(home)
    body.set("from", str(chain.tip))
    for k in body:
        for p in k:
            if p.tag != "pick":
                continue
            lists = lists or read_lists(home)
            source = p.attrib.pop("from", "")
            values = lists.get(source, [])
            if not 1 <= len(set(values)) <= SLOTS:
                raise Invalid(f"{k.get('note')}: list '{source}' in lists.txt needs 1 to {SLOTS} values")
            marks = [commit(salt, k.get("note"), p.get("name"), v) for v in set(values)]
            while len(marks) < SLOTS:       # fillers nobody can tell from real ones
                marks.append(base64.b64encode(os.urandom(32)).decode())
            for m in sorted(marks):
                ET.SubElement(p, "ok", {"is": m})


def check_object(name, value, agent=None):
    schema, body = proof.parse(value)
    kind = name.split(":")[1]
    if kind == "key" and schema == KEY:
        check_key(body, name[len("worm:key:ness:"):])
    elif kind == "cap" and schema == CAP and AGENT.fullmatch(name[len("worm:cap:ness:"):]):
        check_cap(body)
    elif kind == "check" and schema == CHECK and AGENT.fullmatch(name[len("worm:check:ness:"):]):
        check_sanity(body)
    elif name == "worm:stop:ness" and schema == STOP:
        check_stop(body)
    elif kind == "fleet" and schema == FLEET and body.get("name") == name[len("worm:fleet:ness:"):]:
        proof.attrs(body, "name", "nonce", "until", "sig")
        for n in body:
            proof.attrs(n, "url", "verify", "owner")
            proof.split_key(n.get("verify"), f"key of {n.get('url')}")
    else:
        raise Invalid(f"{name}: the object does not fit the name")


def read_obj(path):
    with open(path, encoding="ascii") as f:
        lines = f.read().split("\n")
    if len(lines) != 5 or lines[4]:
        raise Invalid(f"{path}: not an object file")
    return lines[:4]


def state(args):
    """May this object be written, and how? Looks only."""
    name, value, days, owner = read_obj(args.file)
    chain = pinned_chain(args)
    if owner != chain.owner:
        raise Invalid(f"{name}: made for another owner")
    check_object(name, value)
    schema, body = proof.parse(value)
    proof.check_sig(chain.root_key(), name, schema, body)
    chain.in_time(name, body)
    if chain._ask("getaddressinfo", owner).get("ismine") is not True:
        raise Unproven(f"this wallet does not hold {owner}. Writing there would lock you out of the record")
    if chain.pending(name):
        print("waiting"); return
    try:
        rec = chain.settled(name)
    except Invalid as e:
        if not re.search(r"no such record|deleted|expired", str(e)):
            raise
        print("new"); return
    if rec["address"] != owner:
        raise Invalid(f"{name}: taken by {rec['address']}")
    print("same" if rec["value"] == value else "update")


RESERVED = ("worm:key:ness:", "worm:cap:ness:", "worm:check:ness:", "worm:stop:ness", "worm:fleet:ness:")


def classify(chain, key, p):
    """Anybody can assign a record to our address. They cannot sign as us.
    None = nothing to do with us, else (OURS | ALERT, why)."""
    name, at_us = str(p.get("name")), p.get("address") == chain.owner
    if name == proof.ROOT_NAME:
        return "ALERT", "THE ROOT RECORD IS BEING CHANGED. Was this you?"
    if not at_us and not name.startswith(RESERVED):
        return None
    if p.get("operation") == "name_delete":
        return "ALERT", "one of our names is being deleted. Was this you?"
    if not at_us:
        return "ALERT", "one of our names is going to somebody else's address"
    try:
        schema, body = proof.parse(p.get("value"))
        proof.check_sig(key, name, schema, body)
        chain.in_time(name, body)
        return "OURS", "signed by our key"
    except proof.Refused as e:
        return "ALERT", f"assigned to our address, NOT signed by us ({e})"


def watch(args):
    chain, seen, looked = pinned_chain(args), set(), 0
    key = chain.root_key()
    while True:
        if time.time() - looked > 60:           # the node itself, once a minute
            chain.tip, looked = chain._healthy(), time.time()
        chain._pending = None
        for p in chain.pending_all():
            ident = (p.get("txid"), p.get("vout"), p.get("name"))
            got = ident not in seen and classify(chain, key, p)
            seen.add(ident)
            if got:
                print(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {got[0]} {p.get('name')} "
                      f"tx {p.get('txid')}: {got[1]}", flush=True)
        if args.once:
            return
        time.sleep(0.25)


def pinned_chain(args):
    """The chain, and the key pair this machine trusts. Both must agree."""
    chain, path = proof.chain_from_env(args), os.path.join(args.home, "worm-key.pin")
    if not chain.pin:
        try:
            with open(path) as f:
                chain.pin = f.read(400).strip()
        except OSError:
            raise proof.Unproven(f"no pinned key at {path}. Copy it from the machine that signs")
    proof.split_key(chain.pin, "pinned key")
    return chain


def init(args):
    os.makedirs(args.home, mode=0o700, exist_ok=True)
    for file, text in (("salt", os.urandom(32).hex()), ("agent.id", os.urandom(16).hex())):
        try:
            proof.write_private(os.path.join(args.home, file), text + "\n")
        except FileExistsError:
            pass
    read_salt(args.home); read_agent(args.home)
    path = os.path.join(args.home, "authority.json")
    if not os.path.exists(path):
        verify = proof.new_authority(path, args.from_key)
        proof.write_private(os.path.join(args.home, "worm-key.pin"), verify + "\n")
    root_line(args)


def root_line(args):
    with open(os.path.join(args.home, "authority.json")) as f:
        print("worm-key=" + json.load(f)["verify"])


def do_open(args):
    chain = pinned_chain(args)
    cap = grants(chain, args.agent)[0]
    Ledger(args.home, args.agent, cap["nonce"]).start()
    print(f"ledger started: {cap['budget']} coin hours, {cap['uses']} uses, keys {' '.join(cap['keys'])}")


def do_permit(args):
    print(json.dumps(permit(pinned_chain(args), args.home, args.agent, sys.stdin.read(4097))))


def show_keys(args):
    for note, (action, params) in BED.items():
        print(f"{note:4} {action:17} {', '.join(f'{k} ({v})' for k, v in params.items())}")


def main():
    ap = argparse.ArgumentParser(description="closed capability sets on the Benji keybed")
    ap.add_argument("--home", default=os.getenv("BENJI_HOME") or os.path.expanduser("~/.privateness-keys/benji"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--from-key", default="", help="a PrivatenessTools key to upgrade")
    proof.chain_args(i); i.set_defaults(func=init)
    w = sub.add_parser("watch"); w.add_argument("--once", action="store_true")
    proof.chain_args(w); w.set_defaults(func=watch)
    for name, fn, extra in (("permit", do_permit, ["agent"]), ("open", do_open, ["agent"]),
                            ("build", build, ["template", "out"]), ("state", state, ["file"]),
                            ("root-line", root_line, []), ("keys", show_keys, [])):
        p = sub.add_parser(name)
        for e in extra:
            p.add_argument(e)
        proof.chain_args(p)
        p.set_defaults(func=fn)
    args = ap.parse_args()
    try:
        args.func(args)
    except proof.Refused as e:
        print(f"REFUSE {e.word}: {e}")
        sys.exit(e.code)
    except Exception as e:                      # a surprise is never a yes
        print(f"REFUSE UNPROVEN: unexpected {type(e).__name__}: {e}")
        sys.exit(proof.EXIT_UNPROVEN)


if __name__ == "__main__":
    main()
