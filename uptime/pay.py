"""What a week comes to: from the count (node.py week <n>) and the owner's own table to a list that a person may pay by hand.

    pay.py <count.json> <table.json> > <list.json>

table.json: {"cycle": <coins for one cycle>, "to": {"<licence>": "<address>"}}. It stays with whoever pays and is in no
repository. A licence without an address or without a cycle is left out. This program has no key and no way to send."""
import json, sys


def make(count, table):
    return {"week": count["week"], "votes": count["votes"],
            "pay": [{"no": n, "cycles": k, "coins": k * table["cycle"], "to": table["to"][n]} for n, k in sorted(count["cycles"].items()) if k and n in table["to"]]}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    count, table = (json.load(open(f, encoding="utf-8")) for f in sys.argv[1:])
    out = make(count, table)
    for n in sorted(set(k for k, v in count["cycles"].items() if v) - set(table["to"])):
        print("[pay] %s has no address in the table and is left out" % n, file=sys.stderr)
    print(json.dumps(out, indent=1))
