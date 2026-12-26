#!/usr/bin/env python3
"""
keybed.py: the wire behind the 24 keys.

    PROPOSE   the model, outside: one line of JSON into a socket file. That file is all it can reach
    VERIFY    benji.permit(): signatures, sealed lists and what is used up. Nothing the model said counts
    EXECUTE   WIRES below: one fixed function for each key, in this program

    keybed.py enroll < home.json    takes agent id, salt and pinned key, starts the ledger of the grant
    keybed.py serve                 answers on $KEYBED_SOCKET

One line in, one line out:
    {"id": "<32 hex, never used before>", "note": "A#4", "args": {}}
    {"answer": "DONE", "id": ..., "note": ..., "result": ...}
    {"answer": "REFUSE INVALID" | "REFUSE UNPROVEN" | "FAILED"}

A key without a wire is refused before anything is used up. A press that fails is used up and is not
tried again. The signing key must not be here: this program can check a grant, never make one.
Results come from a public chain, where anybody writes: they are data, and give nobody a right.
"""
import json, os, socket, socketserver, sys, threading
from types import SimpleNamespace

import benji
import ness_proof as proof
from ness_proof import Invalid, Unproven

HOME = os.environ.get("BENJI_HOME", "/home/keybed")
SOCKET = os.environ.get("KEYBED_SOCKET", "/run/keybed/keybed.sock")
MAX = 4096
busy = threading.BoundedSemaphore(4)


def record(prefix):
    """Reads one name, in this key's part of the chain only."""
    def wire(chain, args):
        (name,) = args.values()
        name = name if name.startswith(prefix) else prefix + name
        r = chain.settled(name)
        return {"name": name, "value": r["value"], "address": r.get("address"), "expires_in": r["expires_in"]}
    return wire


def ours(chain, args):
    chain.root_key()                    # refuses unless address and pinned key both agree
    return {"name": proof.ROOT_NAME, "ours": True}


def entropy(chain, args):
    return {"hex": proof.fresh_seed(args["bytes"]).hex()}       # UHE-PRNG and RC4OK, or refused


WIRES = {
    "C4": record("id:"), "F#4": record("ssh:"), "G4": record("dns:"), "G#4": record("enum:"), "A4": record("worm:"),
    "B4": record("ssl:"), "G#5": record(""), "A#4": ours, "C#4": entropy, "C5": entropy,
    # No wire: radio, tunnel, mesh, exit, fetching, blind tokens, VRF, PBAT, persona and everything that spends
}
assert set(WIRES) <= set(benji.BED)


def chain():
    a = SimpleNamespace(home=HOME, emc_rpc=os.environ.get("EMC_RPC", ""), emc_user="", emc_pass="",
                        test_chain=os.environ.get("KEYBED_TEST_CHAIN") == "1", root_owner=os.environ.get("KEYBED_TEST_OWNER"))
    return benji.pinned_chain(a)


def press(raw):
    try:
        p = benji.read_proposal(raw)
        if p["note"] not in WIRES:
            raise Unproven(f"{p['note']} has no wire")
        c = chain()
        benji.permit(c, HOME, benji.read_agent(HOME), raw)
    except proof.Refused as e:
        return {"answer": f"REFUSE {e.word}"}, str(e)
    except Exception as e:                      # a surprise is never a yes
        return {"answer": "REFUSE UNPROVEN"}, type(e).__name__
    try:
        return {"answer": "DONE", "id": p["id"], "note": p["note"], "result": WIRES[p["note"]](c, p["args"])}, p["note"]
    except Exception as e:
        return {"answer": "FAILED", "id": p["id"], "note": p["note"]}, type(e).__name__


class Press(socketserver.StreamRequestHandler):
    timeout = 10

    def handle(self):
        try:
            raw = self.rfile.readline(MAX + 1)
            with busy:
                answer, why = press(raw.decode("utf-8", "replace"))
            self.wfile.write(json.dumps(answer).encode() + b"\n")
        except OSError:
            return
        # never what was asked for, only how it ended
        print("[keybed]", answer["answer"], "" if answer["answer"] != "REFUSE UNPROVEN" else why[:160], flush=True)


class Door(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    request_queue_size = 16


def no_signing_key():
    if os.path.lexists(os.path.join(HOME, "authority.json")):
        raise Unproven("the signing key lies beside the keybed. It belongs on another machine")


def enroll():
    d = json.loads(sys.stdin.read(4096))
    if set(d) != {"agent", "salt", "pin"} or not benji.AGENT.fullmatch(d["agent"]):
        raise Invalid("not what benji-worm.sh wire sends")
    proof.split_key(d["pin"], "pinned key")
    for file, text in (("agent.id", d["agent"]), ("salt", d["salt"]), ("worm-key.pin", d["pin"])):
        path = os.path.join(HOME, file)
        if not os.path.exists(path):
            proof.write_private(path, text + "\n")
        elif open(path).read().strip() != text:
            raise Invalid(f"this keybed belongs to another agent or key ({file})")
    benji.read_salt(HOME)
    cap = benji.grants(chain(), d["agent"])[0]
    benji.Ledger(HOME, d["agent"], cap["nonce"]).start()
    print("wired:", " ".join(n for n in cap["keys"] if n in WIRES) or "no key, the grant is blank")
    dead = [n for n in cap["keys"] if n not in WIRES]
    if dead:
        print("granted, but without a wire:", " ".join(dead))


def serve():
    proof.need_pq()
    if os.path.lexists(SOCKET):
        os.unlink(SOCKET)
    with Door(SOCKET, Press) as door:
        os.chmod(SOCKET, 0o666)         # whoever is given this file may propose, and nothing more
        print("[keybed] 24 keys,", len(WIRES), "with a wire", flush=True)
        door.serve_forever()


if __name__ == "__main__":
    try:
        no_signing_key()
        {"enroll": enroll, "serve": serve}[sys.argv[1] if len(sys.argv) == 2 else ""]()
    except KeyError:
        sys.exit(__doc__)
    except proof.Refused as e:
        print(f"REFUSE {e.word}: {e}")
        sys.exit(e.code)
