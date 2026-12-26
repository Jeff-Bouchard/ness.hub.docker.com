# Closed capability sets from the Benji piano

An agent gets a keybed of 24 keys, C4 to B5. Each key is one fixed action with typed, finite
choices. There is no text field and no program in a rule, so every check ends. **Anything not proven is refused.**

**The model's whole authority is one word, yes or no.** A model can always be talked into something. So it does not
choose the key, the target or the amount, and cannot start anything. It can only agree to one question, or not.

| Stage | Who | What it can reach |
|---|---|---|
| Ask | a program outside the model | its own socket file: one question |
| Check | `benji.py`: the signed grant **and** the signed sanity check | both records, read through the chain gate |
| Yes or no | the model | its own socket file: reads the question, writes one word |
| Check again | the same, now it is used up | a stop given meanwhile counts |
| Execute | `keybed.py`, one fixed function for each key | what that key reads, nothing more |

What would be refused is never asked. Silence, a late yes, a yes before the question and anything that is not exactly
`yes` are a no. The model never sees the result.

**The sanity check is an object of its own,** `worm:check:ness:<agent>`, signed separately. The grant says what may be done.
The sanity check says whether a yes makes sense now: `cost` (most coin hours for one yes), `gap` (blocks between two),
`day` (how many in 175 blocks), `wait` (seconds a question stays open). Both must agree.

**The template is blank.** It permits nothing and names no use. What a grant is for is the business of
whoever signs it; the check is the same for all of them.

**It stands on one-way functions:** the hash-based signature, the sealed lists, the entropy. ed25519 comes on
top, both signatures must pass, so if it falls the first one still holds. The chain adds the one thing no
function can: which record is the newest, and that a stop has been given.

## What has to be true for a PERMIT

1. The Emercoin node is in sync, with at least 3 peers and a block from the last 2 hours.
2. `dpo:PrivateNESS.Network` is held by its pinned address and names one key pair, `worm-key=...`,
   and that is the pair pinned on this machine (`worm-key.pin`)
3. The stop list, the key object, the agent's grant and its sanity check all carry **two** signatures by that pair,
   for exactly that name, not run out: ed25519 and SLH-DSA (post-quantum). One alone is refused.
4. The action is on the agent's grant and the choices are on its sealed lists.
5. The sanity check allows it now.
6. The question's number is new and the budget covers it. It is used up before the key runs.

Who *holds* a record proves nothing, because anybody can send a new name to any address. Only the
signatures count. A stop counts as soon as it is announced, a new permission only once in a block.

## Files

| File | What it is |
|---|---|
| `benji-worm.template.xml` | all 28 objects: stop list, node list, 24 keys, one grant, its sanity check |
| `benji-worm.sh` | the Git Bash script that signs and publishes them |
| `serials.py`, `root-record.py` | numbered objects, and the check of the root record |
| `lists.example.txt` | what the agent may reach. Your copy stays on your machine |
| `benji.py`, `ness_proof.py` | the checker and the proofs |
| `keybed.py`, `Dockerfile` | the wire: two doors, one word, one fixed function for each key |

## Use

Needs Python 3 with `pynacl`, **OpenSSL 3.5 or newer** and an Emercoin wallet node.

```bash
./benji-worm.sh check
```
```bash
./benji-worm.sh setup
```

`setup` makes the key pair from the hub's entropy suite (UHE-PRNG and RC4OK over the system's own
randomness) and prints the `worm-key=` line. To keep an existing PrivatenessTools key as the
ed25519 half, add its file: `setup ~/.privateness-keys/users.key.json`. Put the line into the root
record yourself. The script never writes that record. Back up `~/.privateness-keys/benji` offline.

```bash
./benji-worm.sh build
```
```bash
./benji-worm.sh publish
```
```bash
./benji-worm.sh publish --really
```

`publish` alone is a dry run. A wallet with a single coin fits about 9 objects in each block: run
it again after the next block, it goes on where it stopped.

**What it costs.** Records are priced in thousandths of an EMC. A DNS name for five years is 0.0007 EMC today, a typical
SSH key 0.001. All 28 objects here come to about 0.25 EMC, because each carries a post-quantum signature of 8 KB. The price
follows what the last proof-of-work block paid (7.17 EMC in December 2026): when that is 2 EMC, one EMC buys 2,500 DNS
names or about 1,500 SSH keys for five years. `serials.py` asks your node and works it out before anything is written.

Then connect it. `wire` hands the hub's `keybed` container the agent's id, the salt and the pinned key, never the
signing key, and starts the ledger. Run it again after each new grant.

```bash
./benji-worm.sh wire
```

Two containers, one door each:

- **The model** gets the volume `keybed-socket` and no network. It connects, reads a line, writes `yes` and a line end:
  `{"ask": {"note": "A#4", "args": {}}}`
- **The program that asks** gets the volume `keybed-ask`. It writes one line and reads one:

```
{"id": "<32 new hex digits>", "note": "A#4", "args": {}}
{"answer": "DONE", "id": "...", "note": "A#4", "result": {"name": "dpo:PrivateNESS.Network", "ours": true}}
```

Never give the model `keybed-ask`, and never let its text choose what is asked: that would hand it back what was taken away.

**With a wire:** C4, F#4, G4, G#4, A4, B4, G#5 (read a name, each in its own part of the chain), A#4 (is the root record
ours), C#4 and C5 (entropy). **Without:** radio, tunnel, mesh, exit, TLSA, fetching, blind tokens, VRF, PBAT, persona and
everything that spends. A key without a wire is refused, even when it is granted. F#4 and B4 show the record a binding
stands on, they do not yet compare it with a live server.

`./benji-worm.sh stop-all` withdraws everything. `./benji-worm.sh watch` reports every name that
appears in our namespace or is sent to our address, and whether we signed it.

## Numbered objects, with EMC and QR codes

`serials.py` makes a run the way Emercoin Key Keeper does: serial numbers, one key for each object, some EMC along, a QR
code for the open side of a label and one for the hidden side.

```bash
python3 serials.py make 1 100 --brand MyBrand --out run1
```
```bash
python3 serials.py publish run1
```

`publish` is a dry run until you add `--really`. Whoever gets a label runs `python3 serials.py take` and enters the hidden
code: object and EMC move to an address of their own, and the label opens nothing any more. Until then, whoever made or
printed the labels can take the object too.

## Is the root record up to date?

```bash
python3 root-record.py --draft new-record.txt
```

asks every address in `dpo:PrivateNESS.Network`, says what no longer answers, and writes a corrected text for you to
publish. It never writes to the chain.

## Speed

Between three local nodes: about 0.1 s per hop when both sides dial and `whitelist=noban,relay@`
each other, about 2 s per hop (9 s at worst over two) with Emercoin's default settings. Not
measured over the internet.

## Limits

- The chain is public and permanent. Never put a person, a place or an address of a person on it.
- A cut-off node can miss a stop for up to about 2 hours, until its last block is too old.
- Emercoin's own address signatures are not post-quantum. A thief of the
  address can change or delete records and so stop everything, but permit nothing, because the
  signing pair is pinned on each machine.
- 1536 bits of entropy do not make ed25519 stronger than ed25519. The second signature does that.
- One keybed serves one agent. What a key reads was written by strangers: it is data for the program that asked.
- The model can still say the wrong one of the two words. The damage is one press of one granted key, inside the sanity check.
- Tested on private chains under Linux. Not yet on Windows, nor on the live chain, nor by an
  outside reviewer. Have that review done before a person's safety depends on it.

Tests: `NESS_OPENSSL=... EMERCOIND=... EMERCOIN_CLI=... python3 tests/test_benji.py`, and
`tests/test_keybed.py` and `tests/test_serials.py` the same way
