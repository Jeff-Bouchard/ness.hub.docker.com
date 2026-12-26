#!/usr/bin/env python3
"""A run of numbered objects on Emercoin, each with its own key, EMC and two QR codes.

  serials.py make 1 100 --brand MyBrand --out run1     files only, nothing is written to the chain
  serials.py publish run1                              shows what it would write and cost
  serials.py publish run1 --really                     asks, then writes the records and sends the EMC
  serials.py take                                      asks for the hidden code, makes the object yours

Made like Emercoin Key Keeper's batches: the same key from serial and secret, the same files.
  private.csv  everything, for publish. Keep it to yourself, or destroy it once the objects are out
  public.csv   serial, name and address. No secret in it
  print.csv    for the printer: everything that goes on a label, secrets included
  QR1          for the open side: the name of the object
  QR2          for the hidden side: name and secret. Whoever has it can take the object and its EMC

Whoever printed the labels knows the secrets too. An object is only yours once `take` is in a block.
The chain is public for ever: no person, place or phone number in a name or value.

EMC_CLI   the wallet's emercoin-cli, options may follow (default "emercoin-cli")
"""
import argparse, base64, csv, getpass, hashlib, json, math, os, re, secrets, shlex, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ness_proof as proof

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
CENT = 10_000                 # in millionths of an EMC, like Emercoin counts
AT_ONCE = 50                  # records in one transaction
FIELDS = ["serial", "password", "brand", "address", "nvsname", "nvsvalue", "days", "coins"]
CLI = shlex.split(os.getenv("EMC_CLI", "emercoin-cli"))


class Stop(Exception):
    pass


def rpc(method, *params):
    """Arguments go in on stdin, so no secret shows in the process list."""
    lines = [p if isinstance(p, str) else json.dumps(p) for p in params]
    if any("\n" in l or "\r" in l for l in lines):
        raise Stop("a line break can't be passed to the wallet")
    try:
        r = subprocess.run(CLI + ["-stdin", method], input="".join(l + "\n" for l in lines).encode(), capture_output=True, timeout=3600)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Stop(f"{CLI[0]} does not answer ({type(e).__name__})")
    out = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode:
        raise LookupError(re.sub(r"\s+", " ", r.stderr.decode("utf-8", "replace")).strip()[:300])
    try:
        return json.loads(out)
    except ValueError:
        return out


def private_key(serial, secret):
    k = (serial + secret).encode()
    for _ in range(32000):
        k = hashlib.sha256(k).digest()
    return k


def wif(key):
    raw = (b"\x80" if rpc("getblockchaininfo")["chain"] == "main" else b"\xef") + key + b"\x01"
    raw += hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4]
    n, out = int.from_bytes(raw, "big"), ""
    while n:
        n, r = divmod(n, 58)
        out = B58[r] + out
    return out


def address(w):
    return rpc("deriveaddresses", rpc("getdescriptorinfo", f"pkh({w})")["descriptor"])[0]


def new_secret(n=22):          # 22 signs are 128 bits
    out = ""
    while len(out) < n:
        out += "".join(B58[b % 58] for b in proof.fresh_seed(64) if b < 232)
    return out[:n]


def mint():
    """What the last proof-of-work block paid: the price of every record hangs on it."""
    h = rpc("getbestblockhash")
    for _ in range(2000):
        b = rpc("getblock", h)
        if "proof-of-work" in b.get("flags", "proof-of-work"):
            return round(b["mint"] * 1e6)
        h = b["previousblockhash"]
    raise Stop("no proof-of-work block in the last 2000")


def cost(paid, days, size):
    """Emercoin Core's own formula for a new name (src/namecoin.cpp, GetNameOpFee)."""
    fee = int(math.sqrt((days * paid // 36500 + paid // 100) / CENT) * CENT) + size // 128 * CENT
    return max(-(-fee // CENT) * CENT // 100, 100)


def emc(n):
    return f"{n / 1e6:.6f}".rstrip("0").rstrip(".")


def taken(name):
    try:
        r = rpc("name_show", name)
    except LookupError as e:
        if "not found" in str(e) or "failed to read" in str(e):
            return None
        raise
    return None if r.get("deleted") or r.get("expired") else r


def fill(text, o):
    for k in ("serial", "password", "brand", "address", "nvsname", "nvsvalue"):
        text = text.replace(f"%{k}%", o[k])
    return text


def qr_maker():
    try:
        import segno
        return lambda text, path: segno.make(text, error="m", micro=False).save(path, scale=8)
    except ImportError:
        pass
    if shutil.which("qrencode"):
        return lambda text, path: subprocess.run(["qrencode", "-l", "M", "-s", "8", "-r", "/dev/stdin", "-o", path], input=text.encode(), check=True)
    return None


def table(path, fields, rows):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields, delimiter=";", extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def make(a):
    if not 0 <= a.first <= a.last or a.last - a.first >= 10_000:
        raise Stop("from 1 to 10,000 objects in one run, first number first")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", a.brand):
        raise Stop("a brand is made of letters, digits, _ . and -")
    if not 1 <= a.days <= 36500 or not 0 <= a.coins <= 100:
        raise Stop("1 to 36500 days, 0 to 100 EMC for each object")
    if "\n" in a.value or "%password%" in a.value or "%password%" in a.qr1:
        raise Stop("the secret belongs on the hidden side only, and a value has one line")
    if os.path.exists(a.out):
        raise Stop(f"{a.out} exists")
    qr = qr_maker()
    if not qr and not a.no_qr:
        raise Stop("no QR maker here: pip install segno (or install qrencode), or --no-qr for the texts alone")
    width, rows = max(len(str(a.last)), a.width), []
    for n in range(a.first, a.last + 1):
        serial = str(n).zfill(width)
        o = dict(serial=serial, password=new_secret(), brand=a.brand, days=a.days, coins=f"{a.coins:.6f}")
        o["address"] = address(wif(private_key(serial, o["password"])))
        while True:
            o["nvsname"] = f"dpo:{a.brand}:{serial}:{secrets.randbelow(100_000)}"
            if not taken(o["nvsname"]):
                break
        o["nvsvalue"] = ""
        o["nvsvalue"] = fill(a.value, o)
        o["qr1"], o["qr2"] = fill(a.qr1, o), fill(a.qr2, o)
        rows.append(o)
    os.makedirs(a.out, mode=0o700)
    table(f"{a.out}/private.csv", FIELDS, rows)
    table(f"{a.out}/public.csv", ["serial", "brand", "address", "nvsname", "nvsvalue"], rows)
    table(f"{a.out}/print.csv", FIELDS[:6] + ["qr1", "qr2"], rows)
    if not a.no_qr:
        for side in ("qr1", "qr2"):
            os.mkdir(f"{a.out}/{side.upper()}", 0o700)
            for o in rows:
                qr(o[side], f"{a.out}/{side.upper()}/p_{o['serial']}.png")
    print(f"{len(rows)} objects in {a.out}. Nothing is on the chain yet.")
    price(rows)
    print(f"Next: serials.py publish {a.out}")


def price(rows, pay=None):
    paid = mint()
    names = sum(cost(paid, int(o["days"]), len(o["nvsname"].encode()) + len(o["nvsvalue"].encode())) for o in rows)
    coins = sum(round(float(o["coins"]) * 1e6) for o in (rows if pay is None else pay))
    print(f"Records {emc(names)} EMC ({emc(names // max(len(rows), 1))} each), EMC given along {emc(coins)}, together {emc(names + coins)} and a small fee for sending.")


def save(path, state):
    with open(path + ".new", "w") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


def publish(a):
    try:
        with open(f"{a.run}/private.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f, delimiter=";"))
    except OSError:
        raise Stop(f"no private.csv in {a.run}")
    path = f"{a.run}/sent.json"
    state = json.load(open(path)) if os.path.exists(path) else {"coins": {}}
    waiting = {n["name"] for n in rpc("name_mempool")}
    todo, bad = [], 0
    for o in rows:
        r = taken(o["nvsname"])
        if r and r["address"] == o["address"] and r["value"] == o["nvsvalue"]:
            continue
        if r:
            hist = rpc("name_history", o["nvsname"])
            if hist and hist[0].get("address") == o["address"]:
                continue                                   # ours, and somebody has already taken it
            print(f"{o['nvsname']} belongs to somebody else")
            bad += 1
        elif o["nvsname"] not in waiting:
            todo.append(o)
    if bad:
        raise Stop(f"{bad} names are gone. Nothing written")
    doubt = [s for s, t in state["coins"].items() if t == "?"]
    if doubt:
        raise Stop(f"the last run broke off while sending EMC for {', '.join(doubt[:5])}. Look in the wallet (listtransactions): "
                   f"if they went out, put the transaction id in place of the ? in {path}, if not, delete those entries")
    pay = [o for o in rows if float(o["coins"]) > 0 and o["serial"] not in state["coins"]]
    print(f"{len(rows)} objects: {len(todo)} records to write, {len(pay)} to get EMC. Wallet: {rpc('getbalance')} EMC")
    if not todo and not pay:
        print("All done.")
        return
    price(todo, pay)
    if not a.really:
        print(f"Dry run, nothing written. For real: serials.py publish {a.run} --really")
        return
    if input("Public, and it can never be undone. Type publish to go on: ").strip() != "publish":
        raise Stop("not written")
    for i in range(0, len(todo), AT_ONCE):
        t = rpc("name_updatemany", [{"NEW": o["nvsname"], "value": o["nvsvalue"], "days": int(o["days"]), "toaddress": o["address"]} for o in todo[i:i + AT_ONCE]])
        print(f"records {i + 1} to {min(i + AT_ONCE, len(todo))}: {t}")
    for i in range(0, len(pay), AT_ONCE):
        part = pay[i:i + AT_ONCE]
        for o in part:
            state["coins"][o["serial"]] = "?"               # a broken-off run is never paid twice
        save(path, state)
        try:
            t = rpc("sendmany", "", {o["address"]: float(o["coins"]) for o in part})
        except LookupError:
            for o in part:                                  # the wallet refused: nothing went out
                del state["coins"][o["serial"]]
            save(path, state)
            raise
        for o in part:
            state["coins"][o["serial"]] = t
        save(path, state)
        print(f"EMC for {i + 1} to {i + len(part)}: {t}")
    print("Announced. Each object counts once it is in a block.")


def take(a):
    code = (getpass.getpass("What the hidden QR code says (it does not show): ") if sys.stdin.isatty() else sys.stdin.readline()).strip()
    m = re.fullmatch(r"(dpo:[^\s:]+:([^\s:]+):\d+)\s+([1-9A-HJ-NP-Za-km-z]{12,64})", code)
    if not m:
        raise Stop("that is not a hidden code: it is the name, a space and the secret")
    name, serial, secret = m.groups()
    r = taken(name)
    if not r:
        raise Stop(f"{name} is not on the chain")
    w = wif(private_key(serial, secret))
    old = address(w)
    if r["address"] != old:
        raise Stop(f"{name} is no longer held by its label. Somebody has taken it already")
    first = min(h["height"] for h in rpc("name_history", name))
    print("Reading the wallet's share of the chain, this can take minutes.", flush=True)
    rpc("importprivkey", w, "", False)
    rpc("rescanblockchain", max(first - 1000, 0))
    mine = rpc("getnewaddress")
    print("the object moves to you:", rpc("name_update", name, r["value"], 0, mine))
    left = [u for u in rpc("listunspent", 0, 9999999, [old]) if u.get("spendable")]
    total = sum(round(u["amount"] * 1e6) for u in left)
    if total > 1000:
        tx = rpc("createrawtransaction", [{"txid": u["txid"], "vout": u["vout"]} for u in left], {rpc("getnewaddress"): total / 1e6})
        tx = rpc("fundrawtransaction", tx, {"subtractFeeFromOutputs": [0]})["hex"]
        print(f"its {emc(total)} EMC move to you:", rpc("sendrawtransaction", rpc("signrawtransactionwithwallet", tx)["hex"]))
    print(f"{name} is yours at {mine} once this is in a block. Then the label opens nothing any more.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="do", required=True)
    m = s.add_parser("make")
    m.add_argument("first", type=int)
    m.add_argument("last", type=int)
    m.add_argument("--brand", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--days", type=int, default=1825)
    m.add_argument("--coins", type=float, default=0.01, help="EMC that go with each object")
    m.add_argument("--value", default="", help="text of the record. %%serial%% %%brand%% %%address%% are filled in")
    m.add_argument("--width", type=int, default=0, help="pad serial numbers with zeros to this length")
    m.add_argument("--qr1", default="%nvsname%")
    m.add_argument("--qr2", default="%nvsname% %password%")
    m.add_argument("--no-qr", action="store_true")
    u = s.add_parser("publish")
    u.add_argument("run")
    u.add_argument("--really", action="store_true")
    s.add_parser("take")
    a = p.parse_args()
    try:
        {"make": make, "publish": publish, "take": take}[a.do](a)
    except (Stop, LookupError, proof.Refused) as e:
        sys.exit(f"stopped: {e}")


if __name__ == "__main__":
    main()
