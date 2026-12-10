#!/usr/bin/env python3
"""
ness-entropy — the indicator.

    ./ness_entropy.py check                 run every check, print the result
    ./ness_entropy.py check --json          same, machine-readable
    ./ness_entropy.py seed [nbytes] [rounds]  emit a seed and its receipt
    ./ness_entropy.py node <node-url>       include a live /prng probe

Why there is a negative section: an indicator that cannot fail is a badge, and
a badge is what the old `+` marks were. `check` therefore also tampers with a
good attestation on purpose and requires the verifier to reject it. If the
NEGATIVE block reports anything other than "correctly rejected", the indicator
is broken and its positive results mean nothing.

No claim without observation. checked:false is not a pass.
"""

import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nessentropy import entropy as E          # noqa: E402
from nessentropy import rc4ok as R            # noqa: E402
from nessentropy import legacy_prng as L      # noqa: E402


def _node_prng(node_url, timeout=5):
    """Callable(n) -> bytes, backed by a node's /prng/seed endpoint.

    Unauthenticated probe: for the authed path use NessAuth as prng.py does.
    A node that will not answer returns b'' and is reported as a zero.
    """
    import hashlib
    import urllib.request

    url = node_url.rstrip('/') + '/prng/seed'

    def fetch(n):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                body = r.read()
        except Exception:
            return b''
        if not body:
            return b''
        # Whatever shape the node returns, we only ever use it as ADDITIONAL
        # material into the accumulator, so folding it through SHAKE is safe.
        return hashlib.shake_256(b'ness/node-prng/v1' + body).digest(n)

    return fetch


def run_checks(node_url=None, rounds=4):
    out = {}

    out["primitives"] = {
        "rc4ok.kat": R.self_test(),
        "legacy.compat": L.self_test(),
    }

    node = _node_prng(node_url) if node_url else None
    seed, receipt, witness = E.generate_seed(32, rounds=rounds, node_prng=node)

    out["live"] = E.verify(receipt, witness, seed)
    out["receipt"] = receipt

    # ---- negative controls: the check must have teeth --------------------
    neg = {}

    bad_witness = dict(witness)
    bad_witness["rc4ok"] = ("00" * 32)
    r = E.verify(receipt, bad_witness, seed)
    neg["tampered_rc4ok_digest"] = {
        "checked": True,
        "ok": r["checks"]["binding.recomputed"]["ok"] is False,
        "detail": "a substituted RC4OK stream digest is correctly rejected"
                  if r["checks"]["binding.recomputed"]["ok"] is False
                  else "VERIFIER ACCEPTED A TAMPERED WITNESS",
    }

    bad_witness2 = dict(witness)
    bad_witness2["uheprng"] = ("ff" * 32)
    r = E.verify(receipt, bad_witness2, seed)
    neg["tampered_uheprng_digest"] = {
        "checked": True,
        "ok": r["checks"]["binding.recomputed"]["ok"] is False,
        "detail": "a substituted UHE-PRNG stream digest is correctly rejected"
                  if r["checks"]["binding.recomputed"]["ok"] is False
                  else "VERIFIER ACCEPTED A TAMPERED WITNESS",
    }

    r = E.verify(receipt, witness, os.urandom(len(seed)))
    neg["foreign_seed"] = {
        "checked": True,
        "ok": r["checks"]["seed.bound_to_suite"]["ok"] is False,
        "detail": "a seed that did not come from this run is correctly rejected"
                  if r["checks"]["seed.bound_to_suite"]["ok"] is False
                  else "VERIFIER ACCEPTED A FOREIGN SEED",
    }

    r = E.verify(receipt)
    neg["receipt_only_not_overclaimed"] = {
        "checked": True,
        "ok": r["verdict"]["level"] == "receipt-only",
        "detail": "a receipt with no witness reports level '{}', not a proof"
                  .format(r["verdict"]["level"]),
    }

    out["negative"] = neg
    out["negative_ok"] = all(v["ok"] for v in neg.values())
    return out


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "check"

    if cmd == "seed":
        nbytes = int(argv[2]) if len(argv) > 2 else 32
        rounds = int(argv[3]) if len(argv) > 3 else 8
        seed, receipt, witness = E.generate_seed(nbytes, rounds=rounds)
        print(seed.hex())
        print(json.dumps(receipt, indent=2))
        return 0

    node_url = None
    if cmd == "node":
        if len(argv) < 3:
            print("usage: ness_entropy.py node <node-url>", file=sys.stderr)
            return 2
        node_url = argv[2]
        cmd = "check"

    if cmd != "check":
        print(__doc__)
        return 2

    as_json = "--json" in argv
    res = run_checks(node_url=node_url)

    if as_json:
        print(json.dumps(res, indent=2))
        return 0 if (res["live"]["verdict"]["suite_used"] and res["negative_ok"]) else 1

    print(E.format_indicator({"checks": res["primitives"],
                              "verdict": E._verdict(res["primitives"], "primitive")},
                             title="PRIMITIVES"))
    print()
    print(E.format_indicator(res["live"]))
    print()
    print(E.format_indicator({"checks": res["negative"],
                              "verdict": E._verdict(res["negative"], "negative")},
                             title="NEGATIVE CONTROLS — these must all reject"))
    print()

    used = res["live"]["verdict"]["suite_used"]
    if used and res["negative_ok"]:
        print("UHE-PRNG + RC4OK: used, and the seed is bound to both.")
        return 0
    if not res["negative_ok"]:
        print("INDICATOR BROKEN — a negative control passed. "
              "Ignore the positive results above until this is fixed.")
        return 1
    print("SUITE NOT ESTABLISHED — see failed checks above.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
