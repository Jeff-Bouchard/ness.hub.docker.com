"""The second look at a week's list. It knows the limits and nothing else, and its whole answer is one word: yes or no.

    check.py <list.json> <limits folder>

It stands alone: it shares no code and no file with what made the list, reads no votes, has no key, no network and no wallet.
In the folder: limits.json, made once by the owner and changed by nobody else,
    {"cycle": 7, "cycles": 56, "licence": 392, "all": 3920, "to": {"<licence>": "<address>"}}
and after each yes a file week-<n>, written once: no week gets a second yes. Anything that is not proven right is a no.
On a no the reason goes to standard error, for the person."""
import hashlib, json, os, re, sys

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def address(a):
    """A NESS address, by its own check digits: 20 bytes, version 0, 4 bytes of SHA-256."""
    if not isinstance(a, str) or not 25 <= len(a) <= 35 or any(c not in B58 for c in a):
        return False
    n = 0
    for c in a:
        n = n * 58 + B58.index(c)
    if n >> 200:
        return False
    raw = n.to_bytes(25, "big")
    return raw[20] == 0 and hashlib.sha256(raw[:21]).digest()[:4] == raw[21:]


def number(x, most):
    return type(x) is int and 0 < x <= most


def why_not(data, limits):
    """The reason for a no, or "" for a yes."""
    if not (isinstance(limits, dict) and set(limits) == {"cycle", "cycles", "licence", "all", "to"} and isinstance(limits["to"], dict)
            and all(number(limits[k], 10 ** 9) for k in ("cycle", "cycles", "licence", "all")) and all(address(a) for a in limits["to"].values())):
        return "the limits themselves are not in order"
    if not (isinstance(data, dict) and set(data) == {"week", "votes", "pay"} and type(data["week"]) is int and 0 <= data["week"] < 10 ** 6
            and isinstance(data["votes"], str) and re.fullmatch(r"[0-9a-f]{64}", data["votes"]) and isinstance(data["pay"], list)):
        return "not a week's list"
    if not data["pay"]:
        return "nobody is on it"
    seen, total = set(), 0
    for p in data["pay"]:
        if not (isinstance(p, dict) and set(p) == {"no", "cycles", "coins", "to"} and isinstance(p["no"], str)):
            return "not a line of a week's list"
        if p["no"] not in limits["to"]:
            return "%.20r is not a known licence" % p["no"]
        if p["no"] in seen:
            return "%s is on it twice" % p["no"]
        seen.add(p["no"])
        if p["to"] != limits["to"][p["no"]]:
            return "%s: another address than the one it always had" % p["no"]
        if not number(p["cycles"], limits["cycles"]):
            return "%s: more cycles than a week has, or not a number" % p["no"]
        if type(p["coins"]) is not int or p["coins"] != p["cycles"] * limits["cycle"]:
            return "%s: the coins do not fit the cycles" % p["no"]
        if p["coins"] > limits["licence"]:
            return "%s: more than one licence may have" % p["no"]
        total += p["coins"]
    return "more than all of them together may have" if total > limits["all"] else ""


def plain(path):
    """JSON without the same name twice: two readers must never see two different lists in one file."""
    def once(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise ValueError("a name stands in it twice")
        return d
    if os.path.getsize(path) > 1 << 20:
        raise ValueError("too long")
    with open(path, "rb") as f:
        raw = f.read()
    return raw, json.loads(raw, object_pairs_hook=once)


def main(a):
    if len(a) != 2:
        sys.exit(__doc__)
    try:
        raw, data = plain(a[0]); why = why_not(data, plain(os.path.join(a[1], "limits.json"))[1])
        if not why:
            try:
                fd = os.open(os.path.join(a[1], "week-%d" % data["week"]), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
            except FileExistsError:
                why = "week %d already had its yes" % data["week"]
            else:
                with os.fdopen(fd, "w") as f:
                    f.write(hashlib.sha256(raw).hexdigest() + "\n"); f.flush(); os.fsync(f.fileno())
    except (OSError, ValueError, RecursionError) as e:
        why = "cannot be read: %s" % e
    if why:
        print("[check] " + why, file=sys.stderr)
    print("no" if why else "yes")
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
