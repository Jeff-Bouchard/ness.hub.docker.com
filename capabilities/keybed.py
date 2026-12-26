#!/usr/bin/env python3
"""
keybed.py: the wire behind the 24 keys. The model's whole authority is one word: yes or no.

    ASK       a program outside the model puts one question (key and choices) to $KEYBED_ASK
    CHECK     benji.permit(): the signed grant and the signed sanity check. Refused here: never asked
    YES / NO  the model reads the question from $KEYBED_SOCKET and answers it. That file is all it reaches
    CHECK     the same once more, now it is used up
    EXECUTE   WIRES below: one fixed function for each key, in this program

    keybed.py enroll < home.json    takes agent id, salt and pinned key, starts the ledger of the grant
    keybed.py serve                 opens both doors

The asker writes  {"id": "<32 hex, never used before>", "note": "A#4", "args": {}}
and reads one of  {"answer": "DONE", "id": ..., "note": ..., "result": ...}
                  {"answer": "NO" | "FAILED" | "REFUSE INVALID" | "REFUSE UNPROVEN"}
The model reads   {"ask": {"note": "A#4", "args": {}}}   and writes  yes  or anything else, which is no.

It cannot start anything, choose anything or see a result. The asker cannot do anything without its yes.
Silence is no. A key without a wire is refused. What fails is used up and not tried again.
The signing key must not be here: this program can check a grant, never make one.
"""
import json, os, queue, select, socket, socketserver, sys, threading, time
from types import SimpleNamespace

import benji
import ness_proof as proof
from ness_proof import Invalid, Unproven

HOME = os.environ.get("BENJI_HOME", "/home/keybed")
SOCKET = os.environ.get("KEYBED_SOCKET", "/run/keybed/keybed.sock")        # the model's door
ASK = os.environ.get("KEYBED_ASK", "/run/keybed-ask/ask.sock")             # the asker's door. Never the model's
MAX = 4096
busy = threading.BoundedSemaphore(4)
questions = queue.Queue()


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


class Question:
    def __init__(self, p, wait):
        self.line = json.dumps({"ask": {"note": p["note"], "args": p["args"]}}).encode() + b"\n"
        self.end, self.yes, self.answered = time.monotonic() + wait, False, threading.Event()


def put(p, wait):
    q = Question(p, wait)
    questions.put(q)
    q.answered.wait(max(0, q.end - time.monotonic()))
    q.end = 0                               # a yes that comes now is too late
    return q.answered.is_set() and q.yes


def press(raw):
    try:
        p = benji.read_proposal(raw)
        if p["note"] not in WIRES:
            raise Unproven(f"{p['note']} has no wire")
        agent = benji.read_agent(HOME)
        wait = benji.permit(chain(), HOME, agent, raw, use=False)["wait"]
        if not put(p, wait):
            return {"answer": "NO", "id": p["id"], "note": p["note"]}, ""
        c = chain()                         # again: a stop may have come while it was thinking
        benji.permit(c, HOME, agent, raw)
    except proof.Refused as e:
        return {"answer": f"REFUSE {e.word}"}, str(e)
    except Exception as e:                      # a surprise is never a yes
        return {"answer": "REFUSE UNPROVEN"}, type(e).__name__
    try:
        return {"answer": "DONE", "id": p["id"], "note": p["note"], "result": WIRES[p["note"]](c, p["args"])}, p["note"]
    except Exception as e:
        return {"answer": "FAILED", "id": p["id"], "note": p["note"]}, type(e).__name__


class Asker(socketserver.StreamRequestHandler):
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


class Model(socketserver.BaseRequestHandler):
    """One question, one word. Whoever speaks before being asked is hung up on."""

    def talks(self, seconds):
        return bool(select.select([self.request], [], [], max(0, seconds))[0])

    def handle(self):
        while not self.talks(0):
            try:
                q = questions.get(timeout=.2)
            except queue.Empty:
                continue
            if time.monotonic() >= q.end:
                continue
            if self.talks(0):
                questions.put(q)            # gone, or talking out of turn: the next one gets it
                return
            try:
                self.request.sendall(q.line)
                said = b""
                while len(said) <= 4 and b"\n" not in said and self.talks(q.end - time.monotonic()):
                    more = self.request.recv(5 - len(said))
                    if not more:
                        break
                    said += more
                q.yes = said == b"yes\n" and time.monotonic() < q.end
            except OSError:
                pass
            finally:
                q.answered.set()
            return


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
    c = chain()
    cap = benji.grants(c, d["agent"])[0]
    sane = benji.check_sanity(c.signed(f"worm:check:ness:{d['agent']}", benji.CHECK)[0])
    benji.Ledger(HOME, d["agent"], cap["nonce"]).start()
    print("ready:", " ".join(n for n in cap["keys"] if n in WIRES and n in sane["keys"]) or "no key, everything is refused")
    for what, dead in (("without a wire", [n for n in cap["keys"] if n not in WIRES]), ("not in the sanity check", [n for n in cap["keys"] if n not in sane["keys"]])):
        if dead:
            print(f"granted, but {what}:", " ".join(dead))


def door(path, who):
    if os.path.lexists(path):
        os.unlink(path)
    d = Door(path, who)
    os.chmod(path, 0o666)                   # the folder decides who gets it
    return d


def serve():
    proof.need_pq()
    if os.path.dirname(os.path.abspath(SOCKET)) == os.path.dirname(os.path.abspath(ASK)):
        raise Unproven("both doors in one folder: the model could ask itself")
    model, asker = door(SOCKET, Model), door(ASK, Asker)
    print("[keybed] 24 keys,", len(WIRES), "with a wire. The model says yes or no", flush=True)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    asker.serve_forever()


if __name__ == "__main__":
    try:
        no_signing_key()
        {"enroll": enroll, "serve": serve}[sys.argv[1] if len(sys.argv) == 2 else ""]()
    except KeyError:
        sys.exit(__doc__)
    except proof.Refused as e:
        print(f"REFUSE {e.word}: {e}")
        sys.exit(e.code)
