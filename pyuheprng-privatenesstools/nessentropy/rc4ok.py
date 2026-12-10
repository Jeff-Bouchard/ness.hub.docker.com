"""
RC4OK — Python port of the reference implementation.

Upstream:  https://github.com/emercoin/rc4ok  (rc4ok.c / rc4ok.h)
Design:    O. Khovayko, D. Schelkunov, "RC4OK. An improvement of the RC4
           stream cipher", IACR ePrint 2023/1486 /
           https://link.springer.com/article/10.1007/s11416-025-00548-2

This is a byte-for-byte port, not a reinterpretation. It is validated on
import-time demand against the reference vector that ships in upstream's
demo_rc4ok.c (`algotest`). If the KAT does not pass, nothing in this module
may be claimed to be RC4OK — see self_test().

Scope note, from upstream's own README: RC4OK is a PRNG and an entropy sink.
It is NOT a stream cipher for encryption and is not used as one here. In this
suite it is an entropy absorber and expander whose output is folded into an
unconditional SHA3-512 accumulator; it is never the sole path to a key.
"""

__all__ = ["Rc4Ok", "KAT_KEY", "KAT_VECTOR", "self_test", "Rc4OkKatError"]

KAT_KEY = b"rc4ok-is-the-best"

# G_algotest_refvec, demo_rc4ok.c, github.com/emercoin/rc4ok
KAT_VECTOR = bytes((
    0x10, 0x4a, 0x1e, 0x8e, 0x59, 0xb3, 0x03, 0x67,
    0x99, 0x33, 0x96, 0xb4, 0x60, 0x60, 0x16, 0x5a,
    0x7f, 0xd9, 0xe2, 0x71, 0xe8, 0x6e, 0x07, 0xf5,
    0xa5, 0x18, 0xee, 0x40, 0x81, 0x96, 0x58, 0x4c,
    0x35, 0x67, 0x50, 0xbd, 0x3f, 0x17, 0x87, 0x40,
    0x6d, 0x0f, 0x06, 0xcd, 0x8a, 0x0e, 0x82, 0x76,
    0x80, 0xba, 0xf8, 0x23, 0x2d, 0xf4, 0x6a, 0xcc,
    0xfa, 0xce, 0x40, 0x1a, 0x95, 0x50, 0xe6, 0x92,
))

_DUMMY_SIZE = 256 // 8


class Rc4OkKatError(RuntimeError):
    """Raised when the RC4OK known-answer test does not reproduce upstream."""


class Rc4Ok:
    """RC4OK context. Mirrors `struct rc4ok`: S[256], uint8 i, uint32 j32."""

    __slots__ = ("S", "i", "j32", "keyed", "bytes_out", "entropy_injections")

    def __init__(self, key: bytes = None):
        self.S = bytearray(256)
        self.i = 0
        self.j32 = 0
        self.keyed = False
        self.bytes_out = 0
        self.entropy_injections = 0
        if key is not None:
            self.ksa(key)

    # -- rc4ok_ksa ---------------------------------------------------------
    def ksa(self, p: bytes) -> None:
        """Key Scheduling Algorithm. Initialises the context from key `p`."""
        p = bytes(p)
        if not p:
            raise ValueError("RC4OK KSA requires a non-empty key")

        S = self.S
        i = 0
        j = 0
        # do { j += 233; S[i] = j; } while(++i);
        while True:
            j = (j + 233) & 0xFF
            S[i] = j
            i = (i + 1) & 0xFF
            if i == 0:
                break

        # Process both the entire S-block and the entire key.
        n = len(p)
        k_len = n if n > 256 else 256
        for k in range(k_len):
            j = (j + S[i] + p[k % n]) & 0xFF
            S[i], S[j] = S[j], S[i]
            i = (i + 1) & 0xFF

        self.i = S[j ^ 0x55]   # randomise PRNG i
        self.j32 = 0           # clear PRNG j
        self.keyed = True

        # 256 discarded bytes, in DUMMY_SIZE chunks, to remix the S-block and
        # keep the start of the sequence off the caller's stack.
        discarded = 0
        while discarded != 256:
            self._prng_raw(_DUMMY_SIZE)
            discarded += _DUMMY_SIZE
        self.bytes_out = 0     # discarded bytes are not delivered output

    # -- rc4ok_prng --------------------------------------------------------
    def prng(self, n: int) -> bytes:
        """Generate `n` pseudo-random bytes."""
        if not self.keyed:
            raise RuntimeError("RC4OK context used before ksa()")
        out = self._prng_raw(n)
        self.bytes_out += n
        return out

    def _prng_raw(self, n: int) -> bytes:
        S = self.S
        i = self.i
        j32 = self.j32
        out = bytearray(n)
        for k in range(n):
            i = (i + 11) & 0xFF
            x = S[i]
            j32 = ((j32 << 1) & 0xFFFFFFFF) | (j32 >> 31)   # ROL32(j32, 1)
            j32 = (j32 + x) & 0xFFFFFFFF
            j = j32 & 0xFF
            y = S[j]
            S[j] = x
            S[i] = y
            out[k] = S[(x + y) & 0xFF]
        self.i = i
        self.j32 = j32
        return bytes(out)

    # -- rc4ok_addentropy --------------------------------------------------
    def add_entropy(self, x: int) -> None:
        """Mix a 16-bit physical entropy value into the high half-word of j32.

        Upstream is explicit that the effect on output is deliberately
        delayed — entropy is absorbed and diffused before it can steer the
        stream. Do not read "the next byte changed" as the success test for
        this call; count injections and watch j32 instead.
        """
        x &= 0xFFFF
        hi = (self.j32 >> 16) & 0xFFFF
        hi = ((hi << 1) & 0xFFFF) | (hi >> 15)   # ROL16(hi, 1)
        hi = (hi + x) & 0xFFFF
        self.j32 = (self.j32 & 0xFFFF) | (hi << 16)
        self.entropy_injections += 1

    def add_entropy_bytes(self, data: bytes) -> int:
        """Feed a byte string in as a series of 16-bit injections.

        Returns the number of injections performed. An odd trailing byte is
        injected on its own rather than dropped.
        """
        data = bytes(data)
        count = 0
        for k in range(0, len(data) - 1, 2):
            self.add_entropy((data[k] << 8) | data[k + 1])
            count += 1
        if len(data) & 1:
            self.add_entropy(data[-1])
            count += 1
        return count


def self_test(raise_on_fail: bool = False) -> dict:
    """Run upstream's `algotest` vector. Returns an EmerEyes-shaped result."""
    try:
        g = Rc4Ok(KAT_KEY)
        got = g.prng(len(KAT_VECTOR))
    except Exception as exc:                       # pragma: no cover
        result = {"checked": True, "ok": False,
                  "detail": "RC4OK KAT raised {}: {}".format(type(exc).__name__, exc)}
        if raise_on_fail:
            raise Rc4OkKatError(result["detail"])
        return result

    ok = got == KAT_VECTOR
    result = {
        "checked": True,
        "ok": ok,
        "detail": ("{}/{} bytes reproduce emercoin/rc4ok demo_rc4ok algotest vector"
                   .format(len(KAT_VECTOR) if ok else sum(a == b for a, b in zip(got, KAT_VECTOR)),
                           len(KAT_VECTOR))),
        "expected": KAT_VECTOR.hex(),
        "got": got.hex(),
    }
    if raise_on_fail and not ok:
        raise Rc4OkKatError("RC4OK KAT failed: got {} expected {}"
                            .format(got.hex(), KAT_VECTOR.hex()))
    return result


if __name__ == "__main__":
    import json
    print(json.dumps(self_test(), indent=2))
