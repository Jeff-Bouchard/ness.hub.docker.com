'''
    LegacyUhePrng — FROZEN, BUG-FOR-BUG COPY. DO NOT "FIX" THIS FILE.

    This reproduces NessKeys/Prng.py as it stood at commit 1b50cff, before
    commit e12deee (2025-05-27) added a b64encode() call to generate() without
    importing it. It exists for exactly one reason:

        KeyManager.KeyFromSeed(seed) -> the symmetric key that decrypts every
        backup ever produced by this project. That derivation must reproduce
        the old arithmetic, off-by-ones included, or existing backups become
        unreadable.

    The off-by-one loops here are the defect, preserved deliberately. New
    entropy must never come from this class — use lib.prng.UhePrng and
    lib.entropy.EntropySuite.

    Two changes from the original, both proven output-identical (see
    KAT_VECTORS below and selftest check `legacy.compat`):
      * state is per-instance rather than class-level. init_state() rewrites
        s[0..46] and the count=17 expansion never advances the phase past
        slot 31, so s[47] is never read on this path.
      * generate() does not call add_entropy(). In the original, add_entropy
        was a no-op (the empty-range bug), so removing it changes nothing;
        keeping it would either crash (NameError: b64encode, master) or break
        determinism (1b50cff, if add_entropy were ever repaired).
'''

import math
import re

__all__ = ["LegacyUhePrng", "key_from_seed_legacy", "KAT_VECTORS", "self_test"]


class LegacyUhePrng:

    def __init__(self):
        self.o = 48
        self.c = 1
        self.p = 0
        self.s = [0] * 48
        self.n = 0xEFC8249D
        self.seed = ''
        for i in range(0, self.o - 1):                 # 47 of 48 — as shipped
            self.s[i] = self.mash(0.5)

    def raw_prng(self):
        if self.p >= self.o:
            self.p = 0
        t = 1768863 * self.s[self.p] + self.c * 2.3283064365386963e-10
        self.c = int(t)
        self.s[self.p] = t - self.c
        result = self.s[self.p]
        self.p += 1
        return result

    def random(self, rng: int):
        if rng == 0:
            return self.raw_prng() + (self.raw_prng() * 0x200000) * 1.1102230246251565e-16
        return math.floor(rng * (self.raw_prng() + (self.raw_prng() * 0x200000) * 1.1102230246251565e-16))

    def hash(self, *arguments):
        for i in range(0, len(arguments) - 1):         # empty for 1 argument
            for j in range(0, self.o - 1):
                self.s[j] -= self.mash(arguments[i])
                if self.s[j] < 0:
                    self.s[j] += 1

    def init_state(self):
        self.mash(0)
        for i in range(0, self.o - 1):                 # 47 of 48 — as shipped
            self.s[i] = self.mash(ord(' '))
        self.c = 1
        self.p = self.o

    def clean_string(self, instr: str):
        replace = {
            "/(^ *)|( *$)/gi": '',
            "/[\x00-\x1F]/gi": '',
            "/\n /": "\n",
        }
        instr = instr.strip()
        for pat, repl in replace.items():              # JS literals: match nothing
            instr = re.sub(pat, repl, instr, 0, re.U)
        return instr

    def hash_string(self, instr: str):
        instr = self.clean_string(instr)
        self.mash(instr)
        for i in range(0, len(instr) - 1):             # drops last character
            k = ord(instr[i])
            for j in range(0, self.o - 1):
                self.s[j] -= self.mash(k)
                if self.s[j] < 0:
                    self.s[j] += 1

    def generate(self, rng: int, count: int):
        result = []
        self.init_state()
        self.hash_string(self.seed)
        for i in range(0, count - 1):                  # yields count-1 values
            result.append(self.random(rng))
        return result

    def mash(self, data):
        if data == 0:
            self.n = 0xEFC8249D
        else:
            data = str(data)
            for i in range(0, len(data) - 1):          # drops last character
                self.n += ord(data[i])
                h = 0.02519603282416938 * self.n
                self.n = int(h)
                h -= self.n
                h *= self.n
                self.n = int(h)
                h -= self.n
                self.n += h * 0x100000000
        return int(self.n) * 2.3283064365386963e-10


def key_from_seed_legacy(seed: str) -> str:
    """Byte-identical to the pre-2025-05-27 KeyManager.KeyFromSeed.

    Returns base64 of 16 bytes. Callers restoring an old backup must use this.
    """
    from base64 import b64encode

    generator = LegacyUhePrng()
    generator.seed = seed
    numbers = generator.generate(255, 17)

    b = b''
    for num in numbers:
        b += int(num).to_bytes(1, 'big')

    return b64encode(b).decode(encoding='utf-8')


# Captured by executing the pre-fix code at commit 1b50cff under CPython 3.12.
KAT_VECTORS = {
    "quick brown fox jump over the lazy dog": "kpXY/WT3lm2nN+MZm2/Qvg==",
    "alpha beta gamma": "8zajuAShEaSkqtSzoQkNlw==",
}


def self_test() -> dict:
    """Prove the frozen copy still reproduces the shipped derivation."""
    bad = []
    for seed, expected in KAT_VECTORS.items():
        got = key_from_seed_legacy(seed)
        if got != expected:
            bad.append({"seed": seed, "expected": expected, "got": got})
    return {
        "checked": True,
        "ok": not bad,
        "detail": ("{}/{} legacy backup-key vectors reproduce the pre-fix derivation"
                   .format(len(KAT_VECTORS) - len(bad), len(KAT_VECTORS))),
        "failures": bad,
    }


if __name__ == "__main__":
    import json
    print(json.dumps(self_test(), indent=2))
