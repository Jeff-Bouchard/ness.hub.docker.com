# NESS without Docker

    ./ness-native.sh up        # install (verified) + start
    ./ness-native.sh status
    ./ness-native.sh stop
    ./menu                     # with no Docker/Podman running, the menu switches to native mode
    ./deploy-ness.sh           # Docker/Podman if running, otherwise native

Bash: Linux (x86_64, aarch64) and Git Bash on Windows 64-bit. Everything under `~/.ness`
(`NESS_HOME`), nothing as root.

| Component | Native source | Check |
|---|---|---|
| Emercoin Core 0.8.6 | official `v0.8.6emc` release (Linux x86_64/aarch64 tar.gz, Windows win64 zip) | SHA-256 pinned from the release's SHA256SUMS |
| Entropy UHE-PRNG + RC4OK | NESS-Network/PyUHEPRNG `9039965`, NESS-Network/PrivatenessTools `66ded9e` + hub patch | `ness_entropy.py check` must pass, or the feeder is not installed |
| NESS Suite | `ness-suite/` (its own `.venv`) | console on 127.0.0.1:46601 (`SUITE_HTTP_PORT`, lib/ports.sh) |

**Your own node first.** If your node already answers on the RPC port your `emercoin.conf` sets (emercoin-qt or emercoind),
it is used as is and `stop` never touches it. The data dir is your usual one (`~/.emercoin`,
`%APPDATA%\Emercoin`), so an existing wallet and chain are reused. The entropy feeder logs in with
the node's cookie, or with `rpcuser`/`rpcpassword` read from that `emercoin.conf`. Only the chain gate
(`chain-gate/gate.py`, port 46663) uses that login; everything else asks the gate, which never passes on a wallet
call. Installed this way all parts run as your own user, so a program that is broken into could still read your
files. The containers keep them apart, this does not.

**Windows:** the system takes no seed from outside, so there is nothing to feed. The feeder still makes and checks a
seed every ten seconds, and the console says that it goes nowhere. LBRTYnet, Skywire, DNS, the SSH gateway and the NESS node
have no Windows version here: they run in Docker. macOS: Emercoin publishes no 0.8.6 binary — reported as not found.

## The rest of the floor, natively (their own installers)
- **Skywire** — Skycoin's packages/installer: https://github.com/skycoin/skywire (`skywire-visor`).
- **Yggdrasil** — official packages: https://yggdrasil-network.github.io/installation.html
- **LBRTYnet** — `sudo lbrtynet/lbrtynet-setup.sh install` builds weave + the peerd blade from Rat's
  sources with his makefiles (no Docker); `./lbrtynet/lbrtynet-setup.sh doctor` reports first.

`./ness-native.sh status` and the menu show each of them as found or "not found".

**Ports.** A fresh install writes `rpcport=46662` and `port=46661` into a new `emercoin.conf` and runs the
suite on 46601 (all from `lib/ports.sh`, never stock ports). An existing `emercoin.conf` is never rewritten:
if it sets no `rpcport`, your node is on the stock 6662 and `install` tells you to add `rpcport=` and `port=`.
If another program holds the suite's port, `start` names it instead of claiming the suite is running.

**Headless box.** Type `ness`: it opens the console on your phone (Skywire) or your own computer (SSH), encrypted. The
suite itself stays on 127.0.0.1. After a power cut `ness-start.service` starts everything again, layer by layer.
`ness-ports.service` keeps the ports 42424 and 46600 to 46699 out of other programs' outgoing connections.
