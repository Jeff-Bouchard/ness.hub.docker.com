# pyuheprng-privatenesstools — the entropy floor

[Français](README-FR.md)

UHE-PRNG (Ultra-High-Entropy Pseudo-Random Number Generator, Steve Gibson / GRC)
and RC4OK (Emercoin's RC4 variant, Khovayko/Schelkunov) run side by side over a
SHA3-512 (Secure Hash Algorithm 3, 512-bit) accumulator. The result is mixed into
the kernel pool through `/dev/random`. **Nothing is fed while Emercoin Core does not
answer RPC (Remote Procedure Call).**

## What the container does

1. `entrypoint.sh` runs `ness_entropy.py check` and refuses to start if any check
   fails: RC4OK KAT (known-answer test) 64/64 against `emercoin/rc4ok`, the two
   legacy backup-key vectors, 48/48 UHE-PRNG slots, the seed binding, and four
   negative controls that must reject.
2. `entropy-feed.py` loops every `ENTROPY_INTERVAL` seconds:
   * `getblockcount` on Emercoin Core, through the chain gate (reading only, no password);
   * `nessentropy.generate_seed()` → `verify()` must reach level `seed-bound`;
   * the seed is written to `/dev/random` (mixed, not credited — no capability needed);
   * `/tmp/nessentropy/status.json` gets the receipt and verdict. Never the seed or the witness.
3. `healthcheck.sh` is green only if the status is fresh, Emercoin answered, the verdict
   is `seed-bound`, and the seed reached the sink.

PrivatenessTools is installed as the CLI (command-line interface) it is:

```bash
docker exec -it pyuheprng-privatenesstools python3 /app/privatenesstools/ness_entropy.py check
docker exec -it pyuheprng-privatenesstools bash -c 'cd /app/privatenesstools && python3 keygen.py ...'
```

## Sources

| Repo | Pinned commit |
|---|---|
| NESS-Network/PyUHEPRNG | `9039965a29f505383a1eb3b9ce274c3a3375c718` |
| NESS-Network/PrivatenessTools | `66ded9e3069fdeb7824ecfe27ae97b68b177aa64` |

The build vendors `nessentropy/` (one copy) into both, applies
`privatenesstools-entropy.patch`, replaces PyUHEPRNG `lib/prng.py` with the
patched `NessKeys/Prng.py` shim, and runs `ness_entropy.py check`. A failing check
fails the build. Why each change exists: [ENTROPY-FIX.md](ENTROPY-FIX.md).

## Settings

| Variable | Default | |
|---|---|---|
| `EMERCOIN_HOST` / `EMERCOIN_PORT` | `127.0.0.1` / `6662` | shared network namespace held by lbrtynet |
| `EMERCOIN_PORT` | from `lib/ports.sh` | the chain gate, never Emercoin Core itself |
| `ENTROPY_INTERVAL` | `10` | seconds between cycles |
| `ENTROPY_SEED_BYTES` / `ENTROPY_ROUNDS` | `64` / `8` | |

## What changed from the previous image

The old image could not become healthy: PyUHEPRNG `server.py` writes files and
serves no HTTP, so `curl :5000/health` never answered; `privatenesstools.server`
does not exist; the reseeder POSTed to `/reseed` that nobody served; supervisord
logged to a read-only filesystem; `EMERCOIN_PASS=rpcpassword` was baked in as a
default credential. All of that is gone. Ports 5000/8888 are no longer exposed.

## Verified (2026-12-03)

Against a real Emercoin Core 0.8.5 (`emercoin-core/emercoin-0.8.5-x86_64-linux-gnu.tar.xz`
from this repo), read-only root, tmpfs `/tmp`, `no-new-privileges`: five cycles
`seed-bound`, 64 bytes fed each, Docker health `healthy`. With Emercoin Core stopped:
`nothing fed`, health exit 1.

Not verified here: arm64/armv7 builds; Emercoin Core with real peers (the test node
had none, height 0).

## File commands

`privatenesstools-files.patch` repairs PrivatenessTools' file commands; `../files.sh` runs them. Files and names are
sealed before they leave this machine (ChaCha20-Poly1305, a key per file). Nothing is sent over plain http, and readable
data at the sending step stops everything until a person has looked.

`nessnode.patch` is for whoever runs a [NessNode](https://github.com/Jeff-Bouchard/NessNode), commit `b60e43c`: apply it
with `git apply` before `composer install`.

`tests/files-test.sh` checks every file command against a real node and a private Emercoin chain, in about a minute.

What a node still sees: the name of the user, how many bytes that user keeps, and when they ask. It can also hand back
an older version of the file list, and the tools cannot tell.
