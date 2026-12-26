#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# [ness-hub] entropy feeder for the pyuheprng-privatenesstools container.
#
# Replaces the old supervisord set (a "server" that served no HTTP, a
# privatenesstools.server module that does not exist, and a reseeder that
# POSTed to an endpoint nobody listened on).
#
# Each cycle:
#   1. Emercoin Core must answer RPC (getblockcount, cookie auth).
#      No Emercoin Core, no entropy: the cycle is skipped and reported.
#   2. nessentropy.generate_seed() runs UHE-PRNG (GRC) and RC4OK
#      (emercoin/rc4ok port, KAT-checked) over a SHA3-512 accumulator.
#   3. verify(receipt, witness, seed) must reach level "seed-bound".
#   4. The seed is written to /dev/random. A plain write mixes it into the
#      kernel pool without crediting entropy, so no capability is needed.
#   5. /tmp/nessentropy/status.json gets the receipt (never the witness or
#      the seed), the verdict and the time. healthcheck.sh reads it.

import base64
import json
import os
import signal
import sys
import time
import traceback
import urllib.request

# [hub] PRIVATENESSTOOLS_DIR lets the native runner (ness-native.sh) use its own checkout.
sys.path.insert(0, os.environ.get("PRIVATENESSTOOLS_DIR", "/app/privatenesstools"))
from nessentropy import entropy as E   # noqa: E402

INTERVAL = int(os.environ.get("ENTROPY_INTERVAL", "10"))
SEED_BYTES = int(os.environ.get("ENTROPY_SEED_BYTES", "64"))
ROUNDS = int(os.environ.get("ENTROPY_ROUNDS", "8"))
SINK = os.environ.get("ENTROPY_SINK", "/dev/random")
NO_SINK = os.name == "nt" and SINK == "none"    # Windows takes no seed from outside: made and checked, not fed
STATUS_DIR = os.environ.get("ENTROPY_STATUS_DIR", "/tmp/nessentropy")
EMC_HOST = os.environ.get("EMERCOIN_HOST", "127.0.0.1")
EMC_PORT = os.environ.get("EMERCOIN_PORT") or sys.exit("[entropy] EMERCOIN_PORT not set (lib/ports.sh sets it; no stock-port fallback)")
EMC_COOKIE = os.environ.get("EMERCOIN_COOKIE_FILE", "/data/.cookie")

halt = False


def _stop(*_):
    global halt
    halt = True


signal.signal(signal.SIGTERM, _stop)
signal.signal(signal.SIGINT, _stop)


def emercoin_blockcount():
    """Return (height, None) or (None, reason). Cookie auth, or rpcuser/rpcpassword
    from EMERCOIN_RPC_USER / EMERCOIN_RPC_PASS when both are set ([hub] native runner)."""
    user, pw = os.environ.get("EMERCOIN_RPC_USER", ""), os.environ.get("EMERCOIN_RPC_PASS", "")
    if user and pw:
        cookie = user + ":" + pw
    else:
        try:
            with open(EMC_COOKIE, "r") as fh:
                cookie = fh.read().strip()
        except OSError as exc:
            return None, "cookie unreadable: {}".format(exc.strerror or exc)
    req = urllib.request.Request(
        "http://{}:{}/".format(EMC_HOST, EMC_PORT),
        data=json.dumps({"jsonrpc": "1.0", "id": "nessentropy",
                         "method": "getblockcount", "params": []}).encode(),
        headers={"Content-Type": "text/plain",
                 "Authorization": "Basic " + base64.b64encode(cookie.encode()).decode()})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read().decode())
    except Exception as exc:                      # noqa: BLE001 - reported, not hidden
        return None, "rpc failed: {}".format(exc)
    if body.get("error"):
        return None, "rpc error: {}".format(body["error"])
    return body.get("result"), None


def write_status(doc):
    os.makedirs(STATUS_DIR, exist_ok=True)
    tmp = os.path.join(STATUS_DIR, ".status.json")
    with open(tmp, "w") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    for last in range(20):                      # Windows refuses while somebody is reading it
        try:
            return os.replace(tmp, os.path.join(STATUS_DIR, "status.json"))
        except PermissionError:
            if os.name != "nt" or last == 19:
                raise
            time.sleep(0.05)


def cycle(n):
    now = int(time.time())
    height, why = emercoin_blockcount()
    if height is None:
        write_status({"time": now, "cycle": n, "fed": False,
                      "emercoin": {"ok": False, "detail": why}})
        print("cycle {}: Emercoin Core not answering ({}); nothing fed".format(n, why),
              flush=True)
        return

    seed, receipt, witness = E.generate_seed(SEED_BYTES, rounds=ROUNDS)
    result = E.verify(receipt, witness, seed)
    verdict = result["verdict"]
    fed = False
    sink_error = None
    if verdict["ok"] and verdict["suite_used"] and verdict["level"] == "seed-bound" and not NO_SINK:
        try:
            with open(SINK, "wb", buffering=0) as fh:
                fh.write(seed)
            fed = True
        except OSError as exc:
            sink_error = "{}: {}".format(SINK, exc.strerror or exc)

    write_status({"time": now, "cycle": n, "fed": fed, "sink": SINK, "no_sink": NO_SINK,
                  "sink_error": sink_error, "seed_bytes": len(seed),
                  "emercoin": {"ok": True, "blockcount": height},
                  "verdict": verdict, "receipt": receipt})
    print("cycle {}: emercoin height {}, verdict {} ({}), fed {} bytes to {}{}".format(
        n, height, "ok" if verdict["ok"] else "FAILED", verdict["level"],
        len(seed) if fed else 0, SINK,
        "" if sink_error is None else " — " + sink_error), flush=True)


def main():
    n = 0
    while not halt:
        n += 1
        try:
            cycle(n)
        except Exception as exc:                  # noqa: BLE001 - said in the log and the status, then the next cycle
            print("cycle {} failed\n{}".format(n, traceback.format_exc()), flush=True)
            try:
                write_status({"time": int(time.time()), "cycle": n, "fed": False, "sink": SINK, "error": type(exc).__name__,
                              "emercoin": {"ok": False, "detail": "cycle failed: " + type(exc).__name__}})
            except OSError as why:
                print("no status either: {}".format(why), flush=True)
        for _ in range(INTERVAL * 10):
            if halt:
                break
            time.sleep(0.1)
    print("stopped by signal", flush=True)


if __name__ == "__main__":
    main()
