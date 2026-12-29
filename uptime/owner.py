"""For the one person who keeps the list of licences, on their own computer. The first list, signed.

    owner.py key                                   makes the owner's key if there is none, and prints its public half
    owner.py first <lines.txt> <YYYY-MM-DD> <new>  signs the first list: it starts on that day at 0:00 UTC, and at most <new>
                                                   licences may ever be added in one year. Prints what every holder gets as a file

lines.txt, one licence a line, the two keys as "ness licence" prints them on the holder's computer:   0x007 <key> <skywire key>
No name belongs in it. The first list can be signed once: after that it only grows, change by change, by the votes of its licences
(uptime/rules.py). This key signs lists. It cannot spend. File: $NESS_OWNER_HOME/key."""
import datetime, json, os, secrets, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rules

HOME = Path(os.environ.get("NESS_OWNER_HOME") or Path.home() / ".ness" / "uptime-owner")


def once(name, text):
    """Written once. What is there already is never replaced."""
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    with os.fdopen(os.open(HOME / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(text); f.flush(); os.fsync(f.fileno())


def key():
    if not (HOME / "key").exists():
        once("key", secrets.token_hex(32) + "\n")
    return bytes.fromhex((HOME / "key").read_text().strip())


def first(lines, day, new):
    rules.need(not (HOME / "first.json").exists(), "the first list was signed already: %s" % (HOME / "first.json"))
    start = datetime.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc).timestamp()
    who = {}
    for l in lines.split("\n"):
        if l.strip():
            p = l.split()
            rules.need(len(p) == 3 and p[0] not in who, "not one licence and two keys: %.40r" % l)
            who[p[0]] = {"key": p[1], "sky": p[2]}
    f = {"start": int(start) // rules.CYCLE, "new": new, "licences": who}
    out = {"founder": rules.public(key()), "list": {"first": f, "sig": rules.sign(key(), rules.public(key()), "first", f), "changes": []}}
    rules.Book(out["founder"], out["list"])                 # exactly as every holder's computer will look at it
    once("first.json", json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]; os.umask(0o077)
    try:
        if a == ["key"]:
            print(rules.public(key()))
        elif len(a) == 4 and a[0] == "first" and a[3].isdigit():
            print(json.dumps(first(Path(a[1]).read_text("utf-8"), a[2], int(a[3])), indent=1))
        else:
            sys.exit(__doc__)
    except (OSError, ValueError, RecursionError) as e:
        sys.exit("[owner] %s" % e)
