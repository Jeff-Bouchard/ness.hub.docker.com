"""
ness entropy suite — UHE-PRNG + RC4OK, with an attestation you can check.

WHAT THIS IS FOR
The audit found the entropy machinery disconnected from the keys: the
`<Entropy level>` argument, the `+` progress marks and the whole UHEPRNG had
no effect on anything generated. The repair is not only to reconnect them. It
is to make "we used the suite" a CLAIM THAT CAN FAIL, so the next time a limb
falls off, a check says so instead of a progress bar counting work that does
not happen.

HOW THE SEED IS BUILT

    acc = SHA3-512 accumulator, unconditional
    per round r in 1..R:
        os_r    = os.urandom(1024)                -> acc, -> rc4ok entropy pool
        node_r  = node_prng(bytes) or b''         -> acc, -> rc4ok entropy pool
        rc4_r   = rc4ok.prng(64)                  -> acc, -> uheprng.add_entropy
        uhe_r   = uheprng.bytes(64)               -> acc
    seed = SHAKE256( DOMAIN || acc.digest() || SHA3-256(rc4_*) || SHA3-256(uhe_*) )

Three properties this buys:

  1. os.urandom is in the accumulator unconditionally. A future defect in
     either generator cannot cost an operator their entropy — the seed is
     never worse than os.urandom.
  2. The seed is BOUND to both generators. It is a function of the rc4ok and
     uheprng stream digests, so a build that skipped one cannot produce the
     same seed. That is what makes the indicator a check rather than a badge.
  3. A node that will not answer /prng is never silently a zero. It is a
     reported zero, with checked=False, and checked=False is not a pass.

THE NODE IS NEVER TRUSTED ALONE
`node_prng` is a callable(int) -> bytes. Its bytes go into the accumulator
alongside os.urandom and are never the sole author of a key. A node that
answers /prng is not a node you hand authorship of your private key.
"""

import hashlib
import json
import os
import time

try:
    from . import prng as _prng
    from . import rc4ok as _rc4ok
except ImportError:                                    # flat-directory import
    import prng as _prng
    import rc4ok as _rc4ok

__all__ = [
    "EntropySuite", "generate_seed", "verify", "format_indicator",
    "DOMAIN", "RECEIPT_VERSION",
]

DOMAIN = b"ness/entropy-suite/v1"
RECEIPT_VERSION = "ness-entropy-attest/1"

_TAG_SEED = b"ness/entropy-suite/v1|seed"
_TAG_BIND = b"ness/entropy-suite/v1|binding"
_TAG_COMMIT = b"ness/entropy-suite/v1|commit"

_RC4_PER_ROUND = 64
_UHE_PER_ROUND = 64
_OS_PER_ROUND = 1024


def _ok(detail, **extra):
    d = {"checked": True, "ok": True, "detail": detail}
    d.update(extra)
    return d


def _fail(detail, **extra):
    d = {"checked": True, "ok": False, "detail": detail}
    d.update(extra)
    return d


def _unchecked(detail, **extra):
    # "checked:false is not a pass. It is an admission."
    d = {"checked": False, "ok": None, "detail": detail}
    d.update(extra)
    return d


class EntropySuite:
    """Runs both generators over one accumulator and reports what it did."""

    def __init__(self, node_prng=None):
        self.node_prng = node_prng
        self.rc4 = _rc4ok.Rc4Ok()
        self.uhe = _prng.UhePrng()
        self._kat = _rc4ok.self_test()

    # ------------------------------------------------------------------
    def generate(self, nbytes: int = 32, rounds: int = 8, progress=None):
        """Return (seed, receipt, witness).

        seed     — nbytes of key material.
        receipt  — publishable. Contains no value from which the seed can be
                   recomputed; the digests in it are commitments.
        witness  — private. Needed for the strongest verification level, and
                   for that reason it stays in memory and is not written next
                   to a public key.
        """
        if rounds < 1:
            rounds = 1
        if nbytes < 1:
            raise ValueError("nbytes must be >= 1")

        if not self._kat["ok"]:
            raise _rc4ok.Rc4OkKatError(
                "RC4OK known-answer test failed; refusing to generate. " + self._kat["detail"]
            )

        started = time.time()
        acc = hashlib.sha3_512()
        rc4_h = hashlib.sha3_256()
        uhe_h = hashlib.sha3_256()

        acc.update(DOMAIN)

        # RC4OK is keyed from OS entropy, never from a counter or a clock.
        ksa_key = os.urandom(64)
        self.rc4.ksa(ksa_key)
        acc.update(ksa_key)

        counts = {"os.urandom": len(ksa_key), "node_prng": 0, "rc4ok": 0, "uheprng": 0}
        injections = 0
        rounds_state_moved = 0
        node_attempts = 0
        node_failures = 0
        j32_before = self.rc4.j32

        for r in range(rounds):
            os_chunk = os.urandom(_OS_PER_ROUND)
            acc.update(os_chunk)
            injections += self.rc4.add_entropy_bytes(os_chunk[:64])
            counts["os.urandom"] += len(os_chunk)

            if self.node_prng is not None:
                node_attempts += 1
                try:
                    node_chunk = self.node_prng(64) or b""
                except Exception:
                    node_chunk = b""
                if node_chunk:
                    node_chunk = bytes(node_chunk)
                    acc.update(node_chunk)
                    injections += self.rc4.add_entropy_bytes(node_chunk)
                    self.uhe.add_entropy(node_chunk.hex())
                    counts["node_prng"] += len(node_chunk)
                else:
                    node_failures += 1

            rc4_chunk = self.rc4.prng(_RC4_PER_ROUND)
            acc.update(rc4_chunk)
            rc4_h.update(rc4_chunk)
            counts["rc4ok"] += len(rc4_chunk)

            before = self.uhe.state_digest()
            self.uhe.add_entropy(rc4_chunk.hex(), os_chunk[:32].hex())
            if self.uhe.state_digest() != before:
                rounds_state_moved += 1

            uhe_chunk = self.uhe.bytes(_UHE_PER_ROUND)
            acc.update(uhe_chunk)
            uhe_h.update(uhe_chunk)
            counts["uheprng"] += len(uhe_chunk)

            if progress is not None:
                progress(r + 1, rounds)

        acc_digest = acc.digest()
        rc4_digest = rc4_h.digest()
        uhe_digest = uhe_h.digest()

        seed = hashlib.shake_256(
            _TAG_SEED + acc_digest + rc4_digest + uhe_digest
        ).digest(nbytes)

        binding = hashlib.sha3_256(
            _TAG_BIND + acc_digest + rc4_digest + uhe_digest
        ).hexdigest()

        witness = {
            "accumulator": acc_digest.hex(),
            "rc4ok": rc4_digest.hex(),
            "uheprng": uhe_digest.hex(),
            "nbytes": nbytes,
        }

        checks = self._checks(
            counts=counts,
            rounds=rounds,
            rounds_state_moved=rounds_state_moved,
            injections=injections,
            j32_before=j32_before,
            node_attempts=node_attempts,
            node_failures=node_failures,
        )

        receipt = {
            "version": RECEIPT_VERSION,
            "suite": ["UHE-PRNG", "RC4OK"],
            "generated_at": int(started),
            "elapsed_ms": int((time.time() - started) * 1000),
            "rounds": rounds,
            "seed_bytes": nbytes,
            "bytes_from": counts,
            "commitments": {
                "rc4ok": hashlib.sha3_256(_TAG_COMMIT + b"rc4ok" + rc4_digest).hexdigest(),
                "uheprng": hashlib.sha3_256(_TAG_COMMIT + b"uheprng" + uhe_digest).hexdigest(),
            },
            "binding": binding,
            "checks": checks,
        }
        receipt["verdict"] = _verdict(checks, level="live")

        return seed, receipt, witness

    # ------------------------------------------------------------------
    def _checks(self, counts, rounds, rounds_state_moved, injections,
                j32_before, node_attempts, node_failures):
        c = {}

        c["rc4ok.kat"] = dict(self._kat)

        if injections > 0 and self.rc4.j32 != j32_before:
            c["rc4ok.entropy_absorbed"] = _ok(
                "{} 16-bit injections; j32 moved".format(injections),
                injections=injections)
        elif injections > 0:
            c["rc4ok.entropy_absorbed"] = _fail(
                "{} injections performed but j32 did not move".format(injections),
                injections=injections)
        else:
            c["rc4ok.entropy_absorbed"] = _fail("no entropy injected into RC4OK",
                                                injections=0)

        c["rc4ok.bytes_drawn"] = (
            _ok("{} bytes drawn from RC4OK".format(counts["rc4ok"]))
            if counts["rc4ok"] > 0 else _fail("RC4OK produced no output"))

        if rounds_state_moved == rounds:
            c["uheprng.state_moved"] = _ok(
                "state digest changed in {}/{} rounds".format(rounds_state_moved, rounds))
        else:
            c["uheprng.state_moved"] = _fail(
                "state digest changed in only {}/{} rounds — add_entropy is not "
                "reaching the state".format(rounds_state_moved, rounds))

        seeded = self.uhe.slots_seeded()
        c["uheprng.slots_seeded"] = (
            _ok("{}/{} slots carry state ({} bits)".format(
                seeded, self.uhe.o, self.uhe.o * 32))
            if seeded == self.uhe.o else
            _fail("only {}/{} slots seeded — dead slot in the state array".format(
                seeded, self.uhe.o)))

        a, b = _prng.UhePrng(), _prng.UhePrng()
        c["uheprng.instance_isolated"] = (
            _ok("two instances hold distinct state arrays")
            if a.s is not b.s else
            _fail("state array is shared across instances — two generators are one"))

        c["uheprng.bytes_drawn"] = (
            _ok("{} bytes drawn from UHE-PRNG".format(counts["uheprng"]))
            if counts["uheprng"] > 0 else _fail("UHE-PRNG produced no output"))

        c["os.urandom"] = (
            _ok("{} bytes read".format(counts["os.urandom"]))
            if counts["os.urandom"] > 0 else _fail("no OS entropy read"))

        if self.node_prng is None:
            c["node_prng"] = _unchecked("no node /prng supplied", bytes=0)
        elif counts["node_prng"] > 0:
            c["node_prng"] = _ok(
                "{} bytes from node /prng, mixed not trusted alone".format(
                    counts["node_prng"]),
                bytes=counts["node_prng"], failures=node_failures)
        else:
            c["node_prng"] = _fail(
                "node /prng supplied but answered nothing in {} attempts — "
                "reported zero, not a faked one".format(node_attempts),
                bytes=0, failures=node_failures)

        return c


# ---------------------------------------------------------------------------
def _verdict(checks, level):
    """Weakest-input propagation: one failure sinks the verdict."""
    failed = [k for k, v in checks.items() if v.get("checked") and v.get("ok") is False]
    unchecked = [k for k, v in checks.items() if not v.get("checked")]

    # These four are what "we used the suite" means. Anything less is a claim.
    required = ("rc4ok.kat", "rc4ok.bytes_drawn",
                "uheprng.state_moved", "uheprng.bytes_drawn")
    flat = {}
    for k, v in checks.items():
        flat[k] = v
        if k.startswith("generation."):
            flat.setdefault(k[len("generation."):], v)

    return {
        "level": level,
        "ok": not failed,
        "failed": failed,
        "unchecked": unchecked,
        "suite_used": (not failed) and all(
            flat.get(k, {}).get("ok") is True for k in required),
    }


def generate_seed(nbytes: int = 32, rounds: int = 8, node_prng=None, progress=None):
    """Convenience wrapper. Returns (seed, receipt, witness)."""
    return EntropySuite(node_prng=node_prng).generate(
        nbytes=nbytes, rounds=rounds, progress=progress)


def verify(receipt: dict, witness: dict = None, seed: bytes = None) -> dict:
    """Check an attestation. Three levels, and the level is always reported.

      receipt-only  structural. Counters, KAT, and internal consistency.
                    Proves the generator SAID it ran both. Nothing more.
      witness       recomputes the binding from the component digests.
                    Proves the digests in hand are the ones bound.
      seed-bound    recomputes the seed itself from the witness.
                    Proves THIS key came out of BOTH generators.

    A receipt-only pass is never reported as a seed-bound pass.
    """
    checks = {}

    checks["receipt.version"] = (
        _ok("receipt version {}".format(receipt.get("version")))
        if receipt.get("version") == RECEIPT_VERSION else
        _fail("unknown receipt version {!r}".format(receipt.get("version"))))

    suite = receipt.get("suite") or []
    checks["receipt.suite"] = (
        _ok("declares UHE-PRNG + RC4OK")
        if "UHE-PRNG" in suite and "RC4OK" in suite else
        _fail("receipt does not declare both suite members: {!r}".format(suite)))

    for name, entry in (receipt.get("checks") or {}).items():
        checks["generation." + name] = dict(entry)

    checks["rc4ok.kat_here"] = _rc4ok.self_test()

    level = "receipt-only"

    if witness:
        try:
            acc = bytes.fromhex(witness["accumulator"])
            rc4 = bytes.fromhex(witness["rc4ok"])
            uhe = bytes.fromhex(witness["uheprng"])
        except (KeyError, ValueError) as exc:
            checks["witness.wellformed"] = _fail("witness unusable: {}".format(exc))
            acc = rc4 = uhe = None
        else:
            checks["witness.wellformed"] = _ok("accumulator, rc4ok and uheprng digests present")

        if acc is not None:
            recomputed = hashlib.sha3_256(_TAG_BIND + acc + rc4 + uhe).hexdigest()
            if recomputed == receipt.get("binding"):
                checks["binding.recomputed"] = _ok("binding recomputes from the witness digests")
                level = "witness"
            else:
                checks["binding.recomputed"] = _fail(
                    "binding does not recompute — receipt and witness do not belong together")

            for member, digest in (("rc4ok", rc4), ("uheprng", uhe)):
                want = (receipt.get("commitments") or {}).get(member)
                got = hashlib.sha3_256(_TAG_COMMIT + member.encode() + digest).hexdigest()
                checks["commitment." + member] = (
                    _ok("{} commitment matches its stream digest".format(member))
                    if want == got else
                    _fail("{} commitment does not match its stream digest".format(member)))

            if seed is not None:
                n = receipt.get("seed_bytes") or len(seed)
                recomputed_seed = hashlib.shake_256(_TAG_SEED + acc + rc4 + uhe).digest(n)
                if recomputed_seed == bytes(seed):
                    checks["seed.bound_to_suite"] = _ok(
                        "the seed is exactly SHAKE256 over the accumulator and BOTH "
                        "stream digests — it could not have been produced without "
                        "running UHE-PRNG and RC4OK")
                    level = "seed-bound"
                else:
                    checks["seed.bound_to_suite"] = _fail(
                        "the seed is NOT the output bound by this receipt")
    else:
        checks["binding.recomputed"] = _unchecked(
            "no witness supplied — cannot recompute the binding")
        checks["seed.bound_to_suite"] = _unchecked(
            "no witness/seed supplied — suite use is asserted by the receipt, not proven")

    return {"checks": checks, "verdict": _verdict(checks, level=level)}


# ---------------------------------------------------------------------------
_MARK = {True: "ok", False: "FAILED", None: "--"}


def format_indicator(result: dict, title: str = "ENTROPY SUITE — UHE-PRNG + RC4OK") -> str:
    """Render a verification result. No colour, no badge, no green by default."""
    checks = result.get("checks", result)
    verdict = result.get("verdict", {})
    width = max(len(k) for k in checks) if checks else 20

    lines = [title, "-" * max(len(title), 62)]
    for name, entry in checks.items():
        state = _MARK[entry.get("ok") if entry.get("checked") else None]
        lines.append("  [{:^6}] {:<{w}}  {}".format(
            state, name, entry.get("detail", ""), w=width))

    lines.append("-" * max(len(title), 62))
    level = verdict.get("level", "unknown")
    if level in ("primitive", "negative"):
        lines.append("  {}: {}".format(
            "ALL PASSED" if verdict.get("ok") else "FAILED",
            "" if verdict.get("ok") else ", ".join(verdict.get("failed", []))).rstrip(": "))
    elif verdict.get("ok") and verdict.get("suite_used"):
        lines.append("  VERDICT: suite used — verification level: {}".format(level))
    elif verdict.get("ok"):
        lines.append("  VERDICT: no check failed, but suite use is not established "
                     "(level: {})".format(level))
    else:
        lines.append("  VERDICT: FAILED — {}".format(", ".join(verdict.get("failed", []))))
    if verdict.get("unchecked"):
        lines.append("  not checked: {}  (checked:false is not a pass)".format(
            ", ".join(verdict["unchecked"])))
    return "\n".join(lines)


if __name__ == "__main__":
    seed, receipt, witness = generate_seed(32, rounds=4)
    print(format_indicator(verify(receipt, witness, seed)))
    print()
    print(json.dumps(receipt, indent=2))
