# The entropy path — fixed, with an indicator that can fail

Repos: `ness-network/pyuheprng` @ master, `NESS-Network/PrivatenessTools` @ master.
Everything below was executed in this session, not inferred. Where a claim rests
on someone else's artifact, the artifact is named.

---

## Two findings the audit did not have

The audit's bottom line holds: **no signing key is weak**, because
`SigningKey.generate()` discarded the seed and returned a fresh libsodium key.
Confirmed again here (`same seed -> same key: False` before, `True` after).

But "no key is weak" was scoped to signing keys. Two things sit outside that
scope, and one of them is a real weakness rather than an inert one.

### A. The backup mnemonic *was* weak. Nothing rescued it.

`./keygen words N E`, `./keygen bip39 N E` and `createBackupKey` all run

    generate_word_seed -> __generate_number_seed -> UhePrng.numbers() -> random()

There is no libsodium anywhere on that path. The words came straight out of a
UHE-PRNG that was:

* seeded from `random.random()` — MT19937, not a CSPRNG;
* missing slot `s[47]`, left at `0.0` and read on every cycle through `raw_prng`;
* sharing one class-level state array with every other instance in the process;
* receiving no entropy at all, because `add_entropy` never reached `hash`.

So the 25 words carried the entropy of a Mersenne Twister state, not
25 × log₂(2048) ≈ 275 bits. Anyone who used `./keygen words` or `./keygen bip39`
output as a seed **anywhere** should treat those words as compromised and rotate.
That is the one item here with an operational consequence.

### B. `KeyFromSeed` has been dead since 2025-05-27, not merely weak.

Commit `e12deee` ("Random data bug, keygen: Check for user existance, other
bugs …", Tue May 27 18:11:55 2025 +0300) added to `Prng.generate()`:

    rand = b64encode(os.urandom(1024)).decode('utf-8')

`b64encode` is never imported in `NessKeys/Prng.py` — the module imports only
`math`, `random`, `time`, `re`, `os`. Observed:

    NameError: name 'b64encode' is not defined
      NessKeys/Prng.py line 178, in generate

`generate()` is called only by `KeyFromSeed`, which is called by
`createBackupKey` and by both `./backup restore` paths. So since 27 May 2025,
`./keygen backup` raises and `./backup restore` raises.

This bounds the blast radius of finding A in one direction — no backup created
in the last 15 months was encrypted under a weak key, because none was created
at all — and widens it in another: **anyone who made a backup before that date
has a working backup whose key derives from a weak mnemonic.**

The predecessor commit `1b50cff` used raw `os.urandom(1024)`, no `b64encode`,
and did work. Its output is captured as a KAT so the restore path stays exact.

### C. The hazard in fixing this naively

`generate()` folds fresh `os.urandom` into what its only caller uses as a
**deterministic** seed → key expansion. Today that is harmless *because
`add_entropy` is a no-op*. Repair `add_entropy` without also repairing
`generate()` and every backup — old and new — becomes unrecoverable, including
ones created seconds earlier. The two bugs were cancelling.

Handled: `generate()` is deterministic again, `generate_live()` is the mixing
variant, and `KeyFromSeed` routes to a frozen bug-for-bug copy.

---

## What shipped

    nessentropy/                 vendor this into BOTH repos — one copy, one KAT set
      rc4ok.py                   RC4OK, ported from emercoin/rc4ok
      prng.py                    UHE-PRNG, port defects corrected
      entropy.py                 the suite + the attestation + its verifier
      legacy_prng.py             FROZEN pre-fix copy — backup restore only
    ness_entropy.py              the indicator, standalone CLI
    PrivatenessTools/NessKeys/Prng.py    shim, keeps existing imports working
    privatenesstools-entropy.patch       git apply -- KeyManager.py + Prng.py

### RC4OK is a port, and it proves it

`rc4ok.py` is a line-by-line port of `rc4ok.c` from `github.com/emercoin/rc4ok`
— `ksa`, `prng`, `addentropy`, the 256 discarded bytes in `DUMMY_SIZE` chunks,
the ROL32 on `j32`, the ROL16 on its high half-word. It is validated against
the reference vector that ships in upstream's own `demo_rc4ok.c`:

    key "rc4ok-is-the-best" -> 104a1e8e59b30367993396b46060165a
                               7fd9e271e86e07f5a518ee408196584c
                               356750bd3f1787406d0f06cd8a0e8276
                               80baf8232df46accface401a9550e692

64/64 bytes reproduce. If that KAT fails, `EntropySuite.generate()` refuses to
run rather than quietly calling something else RC4OK.

One correctness note from upstream's README, worth keeping in mind when reading
the indicator: RC4OK's entropy injection is *deliberately* delayed in its effect
on the output stream, to break correlation between physical events and emitted
bytes. So "the next byte changed" is the wrong success test for
`add_entropy`. The indicator counts injections and watches `j32` instead.

### The five port defects, corrected

JavaScript `for (i = 0; i < arguments.length; i++)` became
`for i in range(0, len(arguments) - 1)` in five places — `__init__`, `hash`,
`init_state`, `hash_string`, `mash`. Every one dropped the last element; where
the count was 1, the body never ran. Plus class-level state, the dead slot, the
MT seed, and a `clean_string` that passed JavaScript regex literals
(`"/(^ *)|( *$)/gi"`) to `re.sub` as Python patterns and therefore matched
nothing.

| Check | Before | After |
|---|---|---|
| `a.s is b.s` (two instances share state) | `True` | `False` |
| 100 × `add_entropy(1KB)` moves the state | `False` | `True` |
| `s[47]` in a fresh process | `0` | seeded |
| `mash('AB') == mash('AC')` (last char dropped) | `True` | `False` |
| same seed → same key | `False` | `True` |
| `<Entropy level>` changes the output | `False` | `True` |
| `KeyFromSeed` runs at all | `NameError` | returns |
| backup mnemonic uniform over the word list | float-scaled | rejection-sampled |

---

## The indicator

`./ness_entropy.py check`

    PRIMITIVES
      [  ok  ] rc4ok.kat      64/64 bytes reproduce emercoin/rc4ok demo_rc4ok algotest vector
      [  ok  ] legacy.compat  2/2 legacy backup-key vectors reproduce the pre-fix derivation

    ENTROPY SUITE — UHE-PRNG + RC4OK
      [  ok  ] generation.rc4ok.entropy_absorbed     128 16-bit injections; j32 moved
      [  ok  ] generation.uheprng.state_moved        state digest changed in 4/4 rounds
      [  ok  ] generation.uheprng.slots_seeded       48/48 slots carry state (1536 bits)
      [  ok  ] generation.uheprng.instance_isolated  two instances hold distinct state arrays
      [  ok  ] generation.os.urandom                 4160 bytes read
      [  --  ] generation.node_prng                  no node /prng supplied
      [  ok  ] seed.bound_to_suite                   the seed is exactly SHAKE256 over the
                                                     accumulator and BOTH stream digests
      VERDICT: suite used — verification level: seed-bound
      not checked: generation.node_prng  (checked:false is not a pass)

    NEGATIVE CONTROLS — these must all reject
      [  ok  ] tampered_rc4ok_digest         a substituted RC4OK stream digest is correctly rejected
      [  ok  ] tampered_uheprng_digest       a substituted UHE-PRNG stream digest is correctly rejected
      [  ok  ] foreign_seed                  a seed that did not come from this run is correctly rejected
      [  ok  ] receipt_only_not_overclaimed  a receipt with no witness reports level 'receipt-only'

The same block prints from `./keygen user <name> <entropy>`, in place of the
bare `+` marks.

### Why it is a check and not a badge

The seed is

    seed = SHAKE256( tag || SHA3-512-accumulator || SHA3-256(rc4ok stream)
                                                 || SHA3-256(uheprng stream) )

so it is a *function of both generators' output*. A build that skipped one of
them cannot produce the same seed. `seed.bound_to_suite` recomputes the seed
from the witness and compares — that is the check with teeth. Everything above
it is corroboration.

Three verification levels, and the level is always printed, never rounded up:

| Level | Inputs | What it establishes |
|---|---|---|
| `receipt-only` | receipt | the generator *said* it ran both |
| `witness` | + component digests | the digests in hand are the ones bound |
| `seed-bound` | + the seed | **this key** came out of **both** generators |

The negative controls exist because an indicator that cannot fail is exactly
the `+` marks again. `check` tampers with a good attestation four ways and
requires rejection. If the NEGATIVE block ever reports a pass, the CLI says so
in as many words and tells you to disregard the positive results.

### Receipt vs witness — deliberately separate

The **receipt** is publishable next to a public key: counters, checks,
commitments, binding. It contains no value from which the seed can be
recomputed. The **witness** (the accumulator and stream digests) is what makes
`seed-bound` possible, and it is returned in memory and never written beside a
key. `KeyManager.last_attestation` holds `(receipt, witness)` for the most
recent seed.

### The node is mixed, never trusted alone

`KeyManager.node_prng` is a `callable(n) -> bytes`, default `None`. Supplied
bytes go into the accumulator alongside `os.urandom` and are never sole author
of a key. A node that will not answer produces `{"checked": false}` and a
reported zero — not a faked one, and not a pass. `ness_entropy.py node <url>`
runs the same checks with a live `/prng/seed` probe (unauthenticated; the
authed path goes through `NessAuth` the way `prng.py` already does).

---

## Applying it

    # both repos
    cp -r nessentropy/ <repo>/

    # PrivatenessTools
    cd PrivatenessTools && git apply ../privatenesstools-entropy.patch
    python3 ../ness_entropy.py check

    # pyuheprng: lib/prng.py is superseded by nessentropy/prng.py.
    # gen.py, seed.py, server.py, pserver.py import `lib.prng` — either
    # re-point them at nessentropy.prng or drop in the same shim.

`seed.py` is the one caller that must stay reproducible (`same seed in, same
data out`). It uses `init_state` + `hash_string` + `string`, all of which change
output under the fix — intended, but it means **data generated by the old
`seed.py` cannot be regenerated by the new one.** If anything downstream depends
on that, it needs the frozen class, same as the backup path.

---

## Open decisions for you

1. **Rotate anything seeded from `./keygen words` / `./keygen bip39`.** This is
   the only item with a real exposure, and it is not covered by "no key is weak".

2. **Pre-2025-05-27 backups.** They restore correctly under this patch. Their
   *derivation* is legacy by design; their *mnemonic* is weak by finding A. If
   any are still live, the fix is to regenerate them now that the words come
   from the suite, not to change the derivation under them.

3. **A versioned backup derivation.** `KeyFromSeed` produces a 16-byte key by
   UHE-PRNG expansion with no KDF. Strengthening it (SHAKE256 or Argon2 over
   the mnemonic) needs a version marker in the `BackupKey` file so restore can
   pick the right one. Not done here — it changes a file format, and that is
   your call, not a bug fix.

4. **`unpackKeys(key: bytes, …)` is handed a `str`** by both `./backup restore`
   paths (`KeyFromSeed` returns a base64 string). Untouched here because
   changing it changes restore behaviour, but it is the next thing to look at.

5. **Anchoring.** The receipt format is a natural fit for
   `dpo:PrivateNESS.Network` — a `nessentropy` release hash there makes the KAT
   vectors themselves verifiable against the authority root rather than against
   whatever happens to be in the working tree.
