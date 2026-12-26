'''
    ============================================================================
                                    Gibson Research Corporation
                UHEPRNG - Ultra High Entropy Pseudo-Random Number Generator
    ============================================================================
    LICENSE AND COPYRIGHT:  THIS CODE IS HEREBY RELEASED INTO THE PUBLIC DOMAIN
    Gibson Research Corporation releases and disclaims ALL RIGHTS AND TITLE IN
    THIS CODE OR ANY DERIVATIVES. Anyone may be freely use it for any purpose.
    ============================================================================
    1536 bits of internal state in 48 x 32-bit slots, MWC (Marsaglia) core,
    Baagoe "mash" avalanche hash. Reference: https://www.grc.com/otg/uheprng.js
    ----------------------------------------------------------------------------
    PORT CORRECTIONS (this file vs. the previous Python port)

    The previous port translated JavaScript's

        for (i = 0; i < arguments.length; i++)

    as

        for i in range(0, len(arguments) - 1)

    in five places. Every one of them silently dropped the last element, and
    where the count was 1 the loop body never ran at all. Corrected here in
    __init__, hash, init_state, hash_string and mash.

    Also corrected:
      * `s`, `c`, `p`, `n`, `seed` were CLASS attributes, so every UhePrng in
        a process shared one state array. They are per-instance now.
      * `__init__` filled 47 of 48 slots; s[47] stayed 0.0 and was read on
        every cycle through raw_prng. All 48 are seeded now.
      * the constructor seeded from random.random() — Mersenne Twister. MT is
        not a CSPRNG and has no place in a key path. Seeded from os.urandom
        now. Same for the per-call entropy in add_entropy.
      * clean_string passed JavaScript regex literals ("/.../gi") to re.sub as
        Python patterns, so it matched nothing. Real patterns now.
      * generate() mixed fresh os.urandom into what callers use as a
        DETERMINISTIC seed -> key expansion. It is deterministic again; the
        mixing variant is generate_live().

      * three things of GRC's own arithmetic were lost: the final (n >>> 0)
        in mash and the (x * 0x200000 | 0) in random, without which about one
        draw in 60000 left its range; and init_state hashes the character ' ',
        not its code. tests/uheprng_test.py holds output of GRC's uheprng.js:
        generate() now gives exactly that.

    These corrections change output. That is the point: previously the entropy
    arguments had no effect on it. Anything that must reproduce pre-fix output
    (existing backup seeds) uses legacy_prng.LegacyUhePrng, not this class.

    WITNESS COUNTERS
    This class records what it actually did — mutations, bytes emitted,
    entropy calls, and a digest of its own state — so that a caller can prove
    the generator ran rather than assert it. See state_digest() and witness().
    ============================================================================
'''

import hashlib
import math
import os
import re
import struct
import time

__all__ = ["UhePrng"]


class UhePrng:

    ORDER = 48   # 48 slots x 32 bits = 1536 bits of internal state

    def __init__(self, seed_material: bytes = None):
        # --- per-instance state (was class-level) -------------------------
        self.o = self.ORDER
        self.c = 1
        self.p = self.o
        self.s = [0.0] * self.o
        self.n = 0xEFC8249D
        self.seed = ''

        # --- witness counters ---------------------------------------------
        self._mutations = 0        # slot writes performed by hash/hash_string
        self._entropy_calls = 0    # add_entropy invocations that reached hash
        self._draws = 0            # raw_prng draws

        if seed_material is None:
            seed_material = os.urandom(64)

        # Fill ALL o slots (was o - 1), from OS entropy (was Mersenne Twister).
        self.mash(0)
        for i in range(0, self.o):
            self.s[i] = self.mash(
                hashlib.sha3_256(seed_material + struct.pack('<I', i)).hexdigest()
            )

    # ------------------------------------------------------------------ core
    def raw_prng(self):
        if self.p >= self.o:
            self.p = 0

        t = 1768863 * self.s[self.p] + self.c * 2.3283064365386963e-10   # 2^-32
        self.c = int(t)
        self.s[self.p] = t - self.c
        result = self.s[self.p]
        self.p += 1
        self._draws += 1

        return result

    def random(self, rng: int):
        # 2^-53
        if rng == 0:
            return self.raw_prng() + int(self.raw_prng() * 0x200000) * 1.1102230246251565e-16
        else:
            return math.floor(rng * (self.raw_prng() + int(self.raw_prng() * 0x200000) * 1.1102230246251565e-16))

    def string(self, count: int):
        s = ''
        for i in range(0, count):
            s += chr((33 + self.random(94)) % 0x110000)

        self.seed = s
        return s

    def numbers(self, len: int, count: int):
        n = []
        for i in range(0, count):
            n.append(self.random(len))

        return n

    def bytes(self, count: int) -> bytes:
        """Emit `count` bytes. Added for the entropy suite's accumulator."""
        return bytes(self.random(256) for _ in range(count))

    # ------------------------------------------------------------- evolution
    '''
        this PRIVATE "hash" function is used to evolve the generator's internal
        entropy state. It is also called by the EXPORTED add_entropy() function
        which is used to pour entropy into the PRNG.
    '''
    def hash(self, *arguments):
        for i in range(0, len(arguments)):            # was len(arguments) - 1
            for j in range(0, self.o):                # was self.o - 1
                self.s[j] -= self.mash(arguments[i])
                if self.s[j] < 0:
                    self.s[j] += 1
                self._mutations += 1

    '''
        if we want to provide a deterministic startup context for our PRNG,
        but without directly setting the internal state variables, this allows
        us to initialize the mash hash and PRNG's internal state before providing
        some hashing input
    '''
    def init_state(self):
        self.mash(0)                                  # force mash hash to init
        for i in range(0, self.o):                    # was self.o - 1
            self.s[i] = self.mash(' ')            # the character, as GRC does, not its code
        self.c = 1                                    # multiply-with-carry carry
        self.p = self.o                               # phase

    '''
        this EXPORTED "clean string" function removes leading and trailing spaces
        and non-printing control characters, including any embedded CR and LF,
        from any string it is handed.
    '''
    def clean_string(self, instr: str):
        instr = instr.strip()
        instr = re.sub(r'[\x00-\x1F]', '', instr)     # was a JS regex literal
        return instr

    '''
        this EXPORTED "hash string" function hashes the provided character string
        after first removing any leading or trailing spaces and ignoring any
        embedded carriage returns (CR) or Line Feeds (LF)
    '''
    def hash_string(self, instr: str):
        instr = self.clean_string(instr)
        self.mash(instr)                              # evolve the 'mash' state
        for i in range(0, len(instr)):                # was len(instr) - 1
            k = ord(instr[i])
            for j in range(0, self.o):                # was self.o - 1
                self.s[j] -= self.mash(k)
                if self.s[j] < 0:
                    self.s[j] += 1
                self._mutations += 1

    '''
        this handy exported function is used to add entropy to our uheprng
        at any time
    '''
    def add_entropy(self, *arguments):
        args = []
        for i in range(0, len(arguments)):            # was len(arguments) - 1
            args.append(str(arguments[i]))

        before = self._mutations
        self.hash(str(time.time()) + ' ' + ''.join(args) + ' ' + os.urandom(16).hex())
        if self._mutations > before:
            self._entropy_calls += 1

    # -------------------------------------------------------------- expansion
    def generate(self, rng: int, count: int):
        """DETERMINISTIC expansion of self.seed. Same seed -> same output.

        The previous version folded fresh os.urandom into this loop, which is
        incompatible with its only caller's contract (seed -> backup key). Use
        generate_live() when you want non-reproducible output.
        """
        result = []
        self.init_state()
        self.hash_string(self.seed)

        for i in range(0, count):                     # was count - 1
            result.append(self.random(rng))

        return result

    def generate_live(self, rng: int, count: int, chunk: int = 1024):
        """Non-deterministic expansion: fresh OS entropy folded in per draw."""
        result = []
        self.init_state()
        self.hash_string(self.seed)

        for i in range(0, count):
            self.add_entropy(os.urandom(chunk).hex())
            result.append(self.random(rng))

        return result

    # ------------------------------------------------------------------ mash
    '''
        ============================================================================
        Based upon Johannes Baagoe's hash function for JavaScript, which has a
        proven "avalanche" effect: every bit of input affects every bit of output
        50% of the time. See http://baagoe.com/en/RandomMusings/hash/avalanche.xhtml
        ============================================================================
    '''
    def mash(self, data):
        if data == 0:
            self.n = 0xEFC8249D
        else:
            data = str(data)

            for i in range(0, len(data)):             # was len(data) - 1
                self.n += ord(data[i])

                h = 0.02519603282416938 * self.n
                self.n = int(h)
                h -= self.n
                h *= self.n
                self.n = int(h)
                h -= self.n
                self.n += h * 0x100000000             # 2^32

        return (int(self.n) & 0xFFFFFFFF) * 2.3283064365386963e-10   # (n >>> 0) * 2^-32: never 1 or more

    # -------------------------------------------------------------- witness
    def state_digest(self) -> str:
        """SHA3-256 over the 48 state slots plus (c, p).

        Two calls that return the same digest mean the generator did not move.
        This is the check that would have caught the dead add_entropy() on day
        one, so it is exported rather than left as a test-only helper.
        """
        h = hashlib.sha3_256()
        for v in self.s:
            h.update(struct.pack('<d', v))
        h.update(struct.pack('<qq', int(self.c), int(self.p)))
        return h.hexdigest()

    def slots_seeded(self) -> int:
        """How many of the o slots hold a non-zero value."""
        return sum(1 for v in self.s if v != 0.0)

    def witness(self) -> dict:
        return {
            "order": self.o,
            "state_bits": self.o * 32,
            "slots_seeded": self.slots_seeded(),
            "mutations": self._mutations,
            "entropy_calls": self._entropy_calls,
            "draws": self._draws,
            "state_digest": self.state_digest(),
        }
