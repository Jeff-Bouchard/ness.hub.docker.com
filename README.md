## Privateness Network — the NESS hub

One command deploys the Privateness stack on a PC, a server or a Raspberry Pi: Emercoin, the
entropy floor, the NESS Suite, the NESS node, Skywire, Yggdrasil and LBRTYnet, natively or in containers.

[Français](README-FR.md)

### Raspberry Pi: flash, boot, scan

Download `ness-pi-<date>.img.xz` from the [Releases](https://github.com/Jeff-Bouchard/ness.hub.docker.com/releases),
flash it with Raspberry Pi Imager (set your user and Wi-Fi there), boot. The screen shows the console's QR
code; the green light stays on when NESS is up. Then **Pair my phone** in the console: your phone reaches
this node from anywhere over Skywire, nothing to install. See [doc/PI-IMAGE.md](doc/PI-IMAGE.md).

### Install: one line

[![How to install NESS, step by step](hand/film/install-en.gif)](https://github.com/Jeff-Bouchard/ness.hub.docker.com/raw/master/hand/film/install-en.mp4)

**With a voice that reads it to you:** download the film and open it, [in English](https://github.com/Jeff-Bouchard/ness.hub.docker.com/raw/master/hand/film/install-en.mp4) or [en français](https://github.com/Jeff-Bouchard/ness.hub.docker.com/raw/master/hand/film/install-fr.mp4).

```bash
u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/get.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub did not answer. Check the internet connection, then paste the line again."') 2>/dev/null | bash
```

That is all. It asks for your password once, shows what it wants to set up and asks **one** question (Enter = yes, `?` = the technical list).
Then a page opens with a piano: eight keys, one for each layer. A key turns yellow once its layer is proven, and
the last one brings the button **Open NESS**. If something is not as it should be, it stops there, says so, and gives
the one line that repairs. English or French, after your computer's language. Press **Read aloud** and the page speaks.

The page only shows how far it is. It takes no orders, never asks for a password, loads nothing from outside and is
there for this computer alone.
The first time takes hours, because your own Emercoin node reads the whole chain before anything is built on it.

### Without a screen: Raspberry Pi, server

The same line, over SSH. Everything is said in the terminal, in plain words. When NESS no longer needs you, it tells you
that you may close the window, and goes on by itself, also after a power cut. From then on one word opens your NESS:

```bash
ness
```

<img src="hand/film/ness-en.png" width="440" alt="The screen ness, an example: NESS is running, earning is on, 81 percent of today, and five letters to press: p phone, c computer, e earning, r repair, q close">

It shows whether NESS runs and what the computer earns, and opens NESS on your phone or your own computer, encrypted.

**Earning.** On a computer that is yours, the line asks one more question: may it earn Skycoin by carrying Skywire's
network? Enter means no. Before you say yes, know this:

- Skywire pays per day, for at least 18 hours on. The amount changes daily and is not promised by anyone
  ([Skywire's rules](https://github.com/skycoin/skywire/blob/develop/rewards/mainnet_rules.md)).
- Skywire's reward service then reads the parts of this computer and its internet address every hour, and this computer
  makes links to strangers' machines. **If someone must not find you, say no.** Without a yes, none of this happens.
- It needs a public key, the *Account xPub* of a Skycoin wallet. That key cannot spend, and NESS takes no other.
- Rented and virtual machines are not paid. NESS says so and does not ask.
- While it earns, Skywire's own package is brought up to date once a week, for old versions are not paid.

`ness`, then `e`, changes it at any time.

**Debian:** 12 and 13, on a PC or 64-bit ARM. If you gave Debian a root password when you installed it, the line first asks for that
one, once: your user may then install programs with its own password.

**Windows:** install [Git for Windows](https://git-scm.com/download/win) and paste the line into Git Bash. Without Docker,
Emercoin, the entropy suite and the NESS Suite run; the radio, the mesh, DNS, the SSH gateway and your own NESS node need Docker, and the
page says so. If Python is missing, it offers to install it.

It clones the hub (master) into `~/ness.hub.docker.com` and runs `./deploy-ness.sh --hand`: Docker or Podman if one
runs, otherwise directly on the computer; a computer of your own without a screen always directly, for only so
can it earn. In a hurry, without waiting for the proofs: the same line with `| bash -s -- --all`.

Unzipped the hub by hand (on Windows, or with a tool that drops Unix permissions)? Start it once with
`bash deploy-ness.sh`: it makes every script executable again, then does the rest.

Already have the hub? `./deploy-ness.sh` does the same, and it is also the repair: run it whenever
something is off. Every day: `./menu`. Your own Emercoin node is reused if it runs. See [doc/NATIVE.md](doc/NATIVE.md).

### The Data Poisoner in your browser: one line

```bash
u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/poisoner.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub did not answer. Check the internet connection, then paste the line again."') 2>/dev/null | bash
```

On the computer where you use Brave or Chromium: Debian and relatives, or Windows in Git Bash. It fetches one exact version of the
[Data Poisoner](https://github.com/Jeff-Bouchard/privateness-data-poisoner) (PrivateNESS), checks every file, and opens a page that shows
four clicks. A browser never lets a program add an extension by itself, so these four stay yours. The page then looks for itself: it loads a
fresh page and compares what that one gets to see with the real computer. It does so now, and once more after you closed the browser.
Only then does it say that it is on. If it is off, it says **off**.

- It does not hide your internet address. For that, use the tunnels of NESS.
- On Linux it tells pages "Windows", while the browser itself says "Linux" with every request. A site that compares the two notices.
- In rare cases a site can still find the real time zone and processor. Don't count on it alone.
- Some sites lose push messages and offline use, because their service workers are refused.
- A site stops working? Click the PrivateNESS icon and pause it.
- Keep the folder `NESS-Data-Poisoner` in your home: the browser runs it from there. The same line again brings it up to date.
- An older copy in the browser? Remove it first. The copy from this line is the one that is checked, also after the browser was closed
  and opened again.

Firefox cannot carry it, and it was not tried on a Mac.

### Umbrel: your own store, no approval from anyone

On umbrelOS 2.1.1 or newer: **App Store**, the three dots at the top, **Community App Stores**, paste this address and add it:

```
https://github.com/Jeff-Bouchard/ness.hub.docker.com
```

Open the store **Privateness** and install **NESS**. Nothing to type and nothing is built on your machine: it downloads finished
images, each named by its fingerprint. It opens encrypted only. Your browser may warn you once, because your own Umbrel made the
certificate; without encryption the app shows one page that leads to the encrypted one, and nothing else. Older umbrelOS has no
encryption at home and does not get the app. See [privateness-hub/](privateness-hub/README.md).

<a href="https://asciinema.org/a/QqGDvbbTYotxKn6ZKcSndUP7V" target="_blank"><img src="https://asciinema.org/a/QqGDvbbTYotxKn6ZKcSndUP7V.svg" /></a>

## Security behaviour (experimental)

This stack includes an experimental configuration where some cryptographic operations **block** if the system believes entropy may be insufficient. The intent is to favour perceived cryptographic safety over availability on hosts that opt into this profile.

On correctly configured Linux hosts, the `pyuheprng` service feeds `/dev/random` directly with a mix of:

*   **RC4OK from Emercoin Core** (blockchain-derived randomness)
*   **Original hardware bits** (direct hardware entropy)
*   **pyuheprng / UHEPRNG** (Python integration of Steve Gibson's ultra-high-entropy UHEPRNG engine)

For this profile, GRUB is configured to avoid trusting `/dev/urandom` for cryptographic material and to rely on `/dev/random` instead. This is a conservative choice specific to this project and **not** a general statement about `/dev/urandom` on Linux.

See [CRYPTOGRAPHIC-SECURITY.md](doc/CRYPTOGRAPHIC-SECURITY.md) and the external references in [doc/SOURCES.md](doc/SOURCES.md) for details and background.

## Binary equivalence (design goal)

This project treats **binary equivalence** as an important design goal for decentralised deployments: every node should be able to verify that it is running the same code as its peers.

Without reproducible builds and a way to compare hashes, it becomes harder to:

*   Verify node integrity
*   Detect compromised or modified nodes
*   Build confidence in the behaviour of the network

See [REPRODUCIBLE-BUILDS.md](doc/REPRODUCIBLE-BUILDS.md) for the reference build profiles and verification ideas.

## Security model (Bedrock)

At the lowest layer, this stack is designed so that breaking its public authentication requires either **new physics** or a catastrophic failure of Emercoin consensus:

- **Cryptographic floor** – We assume the existence of **one-way functions**, which in the classical PPT model is equivalent to the existence of **EUF-CMA signatures** (Rompel, STOC 1990). All public authentication (wallets, PAX, EmerSSH-style auth, Identity Switch, PoX manifests) reduces to signature verification. There is no weaker primitive that still gives public verification.
- **Directory assumption** – We assume Emercoin's hybrid **PoS + BTC AuxPoW** consensus provides an append-only key–value directory (EmerNVS) with a costed attack model. Identity, node descriptors, binary manifests, migration hashes, incentive markers and DNS policy all live as **WORM JSON values** inside NVS.

Everything else (overlay routing, containers, UX, PoX implementation details) is layered **above** these two assumptions. In particular:

- **Bedrock WORM schemas** (e.g. `bedrock.account`, `bedrock.node`, `bedrock.pkg*`, `bedrock.pox_attestation`, `bedrock.benji_reward`) give structure to NVS values and are enforced by MCP servers before any write occurs.
- **3FA incentives** – Before hostile nodes are rewarded, three independent "truth sources" must agree:
  1. **Emercoin Bedrock** – Identity, node WORMs and package manifests must match what is on chain.
  2. **Skycoin inventory** – Skycoin chain state defines which addresses are eligible as Skyminers (entitled to higher reward tiers).
  3. **Execution & overlay** – PoX attestations (`pox:*`) and network metrics must show that the node is actually running the expected binaries and carrying traffic.

If any factor fails, the node can still run whatever it wants, but higher-level automation (e.g. Benji rewards) will not trust it or pay it. This keeps the **mathematical bedrock (OWF/signatures + Emercoin directory)** as the only place where long-term assumptions live; everything else is replaceable infrastructure on top.

## Documentation

*   [**NATIVE.md**](doc/NATIVE.md) - the native stack (no containers): what runs, where, how to repair it
*   [**PI-IMAGE.md**](doc/PI-IMAGE.md) - the Raspberry Pi image: flash, boot, scan, pair your phone
*   [**NESS-CATCH-UP.md**](doc/NESS-CATCH-UP.md) - the NESS node on Skycoin develop: map, tests on the real chain, strategy (the hub is done)
*   [**NESS-LINK.md**](doc/NESS-LINK.md) - hubs behind home routers joined over our own relays; the cut test and its result
*   [**SMARTHOLDEM-XBTS.md**](doc/SMARTHOLDEM-XBTS.md) - adding SmartHoldem and XBTS without depending on them: the independence test, what was tried, order of work (steps 1 and 2 are built)
*   [**DEPLOY.md**](doc/DEPLOY.md) - the containers: building, images, Docker Hub
*   [**SERVICES.md**](doc/SERVICES.md) - every service, its dependencies and ports
*   [**CRYPTOGRAPHIC-SECURITY.md**](doc/CRYPTOGRAPHIC-SECURITY.md) - entropy architecture (UHE-PRNG, RC4OK), kernel flags
*   [**REPRODUCIBLE-BUILDS.md**](doc/REPRODUCIBLE-BUILDS.md) - binary equivalence, deterministic builds, verification
*   [**INCENTIVE-SECURITY.md**](doc/INCENTIVE-SECURITY.md) - trustless payment to hostile nodes, game theory
*   [**NETWORK-ARCHITECTURE.md**](doc/NETWORK-ARCHITECTURE.md) - protocol hopping, MPLS-style routing
*   [**CONCEPT.md**](doc/CONCEPT.md) - perception/reality architecture notes
*   [**SOURCES.md**](doc/SOURCES.md) - external references
*   Components: [ness-suite](ness-suite/README.md), [pyuheprng-privatenesstools](pyuheprng-privatenesstools/README.md),
    [lbrtynet](lbrtynet/README.md), [i2p-yggdrasil](i2p-yggdrasil/README.md), [doom](doom/README.md),
    [skywire/testnet](skywire/testnet/README.md), [observationary](observationary/README.md),
    [onboarding](onboarding/README.md), [ageless](ageless/README.md), [agent capabilities](capabilities/README.md), [home](home/README.md), [Skywire wallet change](upstream/skywire/README.md)

## Perception → Reality Concept

1.  **EmerDNS + EmerNVS** (`dpo:PrivateNESS.Network`, `ness:dns-reverse-proxy-config`) are the only sources of truth for identities, bootstrap info, DNS policy, and service URLs. Anything not reachable from those records is treated as untrusted by default.
2.  **DNS enforcement** happens through `dns-reverse-proxy` on `127.0.0.1:53/udp`, which uses EmerDNS (127.0.0.1:5335) for owned TLDs and optionally forwards other TLDs only through trusted upstreams.
3.  **Clearnet existence toggle** reverses or restores access to non-Emer TLDs; OFF means unknown names are NXDOMAIN/blackholed and the node only perceives EmerDNS, ON adds controlled clearnet forwarders.
4.  **Transport graph**: WG-in → Skywire → Yggdrasil → (optional i2pd Ygg-only) → WG/XRAY-out → clearnet. All visor-to-visor traffic stays on Ygg; optional i2p runs strictly inside Ygg-only mode.
5.  **Identity-to-config pipeline**: an external orchestrator reads Emercoin entries, derives `wg.conf`, `xray config.json`, Skywire/Ygg config, DNS policy, and writes them into each container, which never contacts untrusted infrastructure directly.
## The trunk: NESS Suite

[`ness-suite/`](ness-suite/README.md) is the main application: TempMail, Burn, Pay,
Storage, Wormhole, EmerSSH and Voice on one NCH (NESS Coin-Hours) payment rail, plus
the **Console** at `http://127.0.0.1:${SUITE_HTTP_PORT:-46601}/console` that shows every
subsystem of this hub under its OSI layer, observed rather than assumed:

| Console card | How it is observed |
|---|---|
| LBRTYnet (L2) | `LBRTY PEERS` over UDP 42424 must come back as `LBRTY PEERLIST` |
| Emercoin NVS (L0) | its RPC port (`EMERCOIN_PORT_RPC`, 46662) answering as emercoind |
| UHE-PRNG + RC4OK (L0) | the entropy feeder's status file: fresh, Emercoin answering, seed-bound, fed |
| DOOM (L7) | the relay's 404 for an unknown lobby |
| Skywire, Yggdrasil, I2P, EmerDNS | ports and processes, as upstream |

What is not there says **not found**. The suite depends on Emercoin Core being healthy.
Ports: `127.0.0.1:${SUITE_HTTP_PORT:-46601}` (web, put your HTTPS edge in front) and
`127.0.0.1:${SUITE_SMTP_PORT:-46602}` (TempMail intake; publish on 25 once your MX points
here). Set `SUITE_MAIL_DOMAIN` to a domain of your own (without one, mail is off) and, for paid plans, `NCH_ACCOUNT_XPUB`. Menu item 16 opens
the console.

## Images

The containers `./deploy-ness.sh` builds (one `docker-compose.yml`, one build context each).
All share the network held by **lbrtynet**.

| Service | Build context | What it is |
|---|---|---|
| lbrtynet | `lbrtynet/` | LBRTYnet radio mesh (Rat's sources); holds the shared network and every published port |
| emercoin-core | `emercoin-core/` | Emercoin node: EmerNVS, EmerDNS, RC4OK |
| pyuheprng-privatenesstools | `pyuheprng-privatenesstools/` | entropy floor: UHE-PRNG (Gibson) + RC4OK into `/dev/random`, only while Emercoin answers; PrivatenessTools CLI inside |
| ness-suite | `ness-suite/` | the NESS Suite and its console (the trunk, above) |
| privateness | `privateness/` | the NESS node: unmodified Skycoin at a pinned commit + `ness.toml`, API on loopback: read + inject |
| ness-link, ness-link-record, ness-relay | `ness-link/` | joins this hub's NESS node to other hubs, also behind home routers, over our own relays (profiles `link`, `relay`, `full`) |
| skywire | `skywire/` | Skycoin Skywire visor |
| ssh-gateway | `.` (`ssh-gateway/Dockerfile`) | EmerSSH gateway: emcssh (Emercoin, pinned) + OpenSSH, public keys from NVS |
| dns-reverse-proxy | `dns-reverse-proxy/` | DNS for EmerDNS names, policy from NVS |
| yggdrasil | `yggdrasil/` | Yggdrasil (profile `overlay` or `full`) |
| i2p-yggdrasil | `i2p-yggdrasil/` | I2P routed over Yggdrasil only (profile `overlay` or `full`) |
| doom | `doom/` | Chocolate Doom server + WebAssembly client, Freedoom (profile `doom` or `full`); see [doom/README.md](doom/README.md) |

Inside a container, the wrappers at the root run the tools: `./emercoin-cli`, `./privateness-cli`,
`./skywire-cli`, `./yggdrasil-cli`, `./i2p-yggdrasil-shell`.

### Host-side tools (not containers)

- [observationary/](observationary/README.md) — NESS Observationary 1.1 (loopback
  dashboard) and `ness.sh` 2.9, the node wizard (keys, NVS, EmerDNS, `ness.sh doom
  host|join` against the doom container above). Menu items 14 and 15.
- [skywire/testnet/](skywire/testnet/README.md) — private Skywire network: one seed
  visor running the whole deployment, nodes joining it; pinned to skywire `b6e3b2a`.
- [lbrtynet/lbrtynet-setup.sh](lbrtynet/README.md) — LBRTYnet without containers.
- `privateness/ness-node-setup.sh` — the NESS node without containers (below).
- [onboarding/](onboarding/README.md) and [ageless/](ageless/README.md) — menu items 18 and 17.

## Layer by layer

`./assemble.sh` starts the hub from the floor up and proves each layer before it starts the next: identity (Emercoin,
signatures, entropy), radio, tunnel, mesh, names, login, trust, services. It stops at the first layer that is not
proven, and at any container that holds more rights than its short list. `./assemble.sh --check` starts nothing.

`./files.sh` has PrivatenessTools' file commands (`ls`, `upload`, `download`, `mkdir`, `move`, `remove`, `backup`, …).
Files are sealed on this machine, names included, before a service node gets them.

## Ports

Every port the hub opens is numbered in **one place**, [`lib/ports.sh`](lib/ports.sh), in the
466xx block. No stock ports: a stock port is the first one a scanner tries and the first one
another program already holds (5000 is Flask and macOS AirPlay). A stock value in `.env` is
rewritten to its 466xx number on the next `./deploy-ness.sh` or `./menu` run (backup:
`.env.before-466xx`). Before starting containers, `./deploy-ness.sh` checks that every port is
free and names whoever holds one; `./resolve_port_conflicts.sh` prints the same report.

| Variable | Port | Bound to | What |
|---|---|---|---|
| `SUITE_HTTP_PORT` | 46601 | 127.0.0.1 | NESS Suite web + `/console` (put your HTTPS edge in front) |
| `SUITE_SMTP_PORT` | 46602 | 127.0.0.1 | TempMail SMTP intake |
| `EMERCOIN_PORT_P2P` | 46661 | public | Emercoin P2P (emercoind runs with `-port=` this) |
| `EMERCOIN_PORT_RPC` | 46662 | inside the hub only | Emercoin JSON-RPC (`-rpcport=` this); only the chain gate has its login |
| `CHAIN_GATE_PORT` | 46663 | inside the hub only | chain gate: public chain data for everything above Emercoin, never the wallet |
| `EMERDNS_PORT` | 46635 | inside the hub only | Emercoin's own DNS, behind the resolver |
| `PRIVATENESS_PORT_RPC` | 46660 | 127.0.0.1 | NESS node API: READ, STATUS, TXN (chain + inject; no wallet, no seed) |
| `PRIVATENESS_PORT_P2P` | 46606 | outgoing | NESS node P2P (`-port=` this; peer exchange off) |
| `NESS_RELAY_PORT` | 46670 (TCP + UDP) | public, only with `NESS_RELAY=on` | relay where hubs behind home routers meet |
| `NESS_LINK_PORT` | 46671/udp | public | NESS link to other hubs (works without an open port, over a relay) |
| `SUITE_MESH_PORT` | 46603 | 127.0.0.1, Skynet | the console over Skywire (owner/guest by Skywire key) |
| `NESS_WALLET_MESH_PORT` | 46604 | 127.0.0.1, Skynet | the NESS node for Skywire tab wallets (read + inject, `NESS_WALLET_MESH`) |
| `NESS_UPTIME_PORT` | 46608 | 127.0.0.1, Skywire, only with a licence | the up-time count ([uptime/](uptime/README.md)); answers the other licences |
| `SKYWIRE_DOOR_PORT` | 46609 | 127.0.0.1, only with a licence | Skywire's door to `.dmsg` addresses, and to nothing else |
| `SSH_GATEWAY_PORT` | 46622 | public | EmerSSH gateway (pubkey only) |
| `DNS_PORT` | 46653 | 127.0.0.1 | DNS resolver for Emercoin's names (UDP + TCP) |
| `SKYWIRE_PORT` | 46680 | 127.0.0.1 | Skywire visor UI |
| `YGGDRASIL_PORT` | 46691 | 127.0.0.1 | Yggdrasil (TLS); joins the peers in `YGGDRASIL_PEERS` |
| `I2P_CONSOLE_PORT` | 46657 | 127.0.0.1 | I2P console, open it as `http://localhost:46657` |
| `I2P_HTTP_PROXY` | 46644 | 127.0.0.1 | I2P HTTP proxy |
| `DOOM_PORT` | 46666/udp | 127.0.0.1 | Chocolate Doom server |
| `DOOM_WEB_PORT` | 46687 | 127.0.0.1 | DOOM lobby + WebSocket relay |

Two fixed exceptions, protocol constants rather than choices: **42424/udp** (LBRTYnet peer
discovery: peers find each other on it) and **25/tcp** (SMTP MX: mail servers only knock on 25;
the suite binds it only when you publish it). Inside the containers' shared network the upstream
daemons keep their own internal ports; only the hub's numbers are visible on the host.

All containers share one network, held by **lbrtynet** (Tier 0, started first), which publishes
every port above. SoftEther is no longer part of the stack.

**A machine without a screen** (a Raspberry Pi, a server over SSH): the console stays on 127.0.0.1 there too. It speaks
plain HTTP, and on a home network everyone could read along. Type `ness` on the machine: it opens the console on your
phone (over Skywire) or on your own computer (through the SSH you already use), encrypted both times. A `SUITE_BIND=lan`
from an earlier version is turned back into loopback. `SUITE_BIND=<private address>` remains for an address inside a
tunnel of your own or behind your HTTPS edge; never 0.0.0.0.

## Deployment Options

```plaintext
./deploy-ness.sh            # do it all: update, fix this machine, deploy, test, console address (+ QR)
./menu                      # everything else: tiers, overlays, DOOM, health, logs ([19] = do it all)
./push.sh                   # (maintainers) send this folder to GitHub master, verified
```

**Every run is a repair**, so run it again whenever something is off. It makes every script executable,
strips Windows line endings, and frees each port: a leftover of an older deploy or of the native stack is
stopped, a systemd service is stopped (`systemctl stop`), another project's container is stopped
(`docker stop`). With containers, the hub's own services that were put directly on the machine no longer start with it.
On Linux, `ness-containers.service` brings the containers back after a restart in the right order. Docker Desktop (Windows, Mac) has no
such helper: if something is off after a restart there, run it again.
Anything else keeps its port and the hub moves to the next free 466xx port (written to
`.env`), never killing what it does not know. Containers of older deploys or stuck ones (exited,
unhealthy, restarting) are removed and recreated, volumes kept; whatever is still unhealthy after five
minutes is recreated once more. Two runs at once: the second waits.

**It also checks the machine**: it lists every problem it can fix and asks once:
**Enter fixes all**, `n` none, or type the numbers (`1 3`); `--yes` fixes all without asking. It installs
missing system packages (python3-venv, python3-pip, build tools and headers for ARM wheels, libnanomsg-dev),
rebuilds a Python venv that has no pip, moves your `emercoin.conf` off stock ports (backup kept), installs
and starts, unless containers do their work, **Yggdrasil** (apt), **Skywire** (Skycoin's apt repository, set to the hub's 466xx ports in
`/etc/skywire.conf`), **LBRTYnet** (built from Rat's sources) and the **NESS node** (built from
github.com/skycoin/skycoin at a pinned commit, `ness-node.service`, see below), installs Docker with `--docker`, sets
`random.trust_cpu=off random.trust_bootloader=off` (after next reboot, backup kept) and raises swap on a
32-bit Pi. A failed fix does not stop the others; sudo asks your password once. Run it as yourself: the
native stack lives in your home (`~/.ness`); run with sudo, it lives under `/root/.ness`.

**The NESS node, and NESS in Skywire's wallet.** The native stack runs a Privateness node
(`privateness/ness-node-setup.sh`: user `ness-node`, chain in `/var/lib/ness-node/chain`, P2P 46606,
API on 127.0.0.1:46660 with the READ, STATUS and TXN sets only: no wallet, no seed). It is unmodified Skycoin
(`privateness/SKYCOIN_COMMIT`) made NESS by one file, `privateness/ness.toml`; a chain of the older 0.27.1 node
is copied to `data.db.before-develop` before its first start. The suite offers
it to Skywire's tab wallet, whose keys stay in the browser (`ness-suite/nessnode.py`): the doctor
publishes `<this visor's key>:46604` on the mesh, and only the endpoints a wallet uses pass (balances,
outputs, transactions, inject). Who may use it: `NESS_WALLET_MESH=paired` (default: the Skywire keys you
paired or invited), `open` (any Skywire key: a public NESS node) or `off`, in `.env`. The console's
*From anywhere* card shows the address to enter in the wallet. Skywire's wallet lists Privateness once
Skycoin merges the change prepared for it (`upstream/skywire/`); until then the node serves the hub only.

In a git clone it first brings itself to GitHub's **master** (fast-forward, only when you have no edits
or commits of your own there; otherwise it says what to type). The hub lives on master only.

`./deploy-ness.sh` builds every image on this machine (Docker Hub's `nessnetwork/*` images are
old or missing) and starts **lbrtynet** (holds the network), **emercoin-core**,
**pyuheprng-privatenesstools** (UHE-PRNG + RC4OK) and **ness-suite**. `./e2e-test.sh` then checks
the running stack against the real services. `./cut-test.sh` checks the opposite: what still works between two hubs
when every outside host is gone ([NESS-LINK.md](doc/NESS-LINK.md)). One compose file: `docker-compose.yml`; its ports
come from `lib/ports.sh`, so run it through these scripts (plain `docker compose` stops and says so).

### Service Startup Order

1.  **lbrtynet** (Tier 0, holds the shared network and every published port)
2.  **emercoin-core** (waits for lbrtynet; healthcheck required)
3.  **pyuheprng-privatenesstools**, **ness-suite**, **skywire** (wait for emercoin-core)
4.  **ssh-gateway**, **dns-reverse-proxy**, **privateness**, then **ness-link** (when the record or `.env` names a relay or a hub)
5.  **yggdrasil**, **i2p-yggdrasil** (profile `overlay`/`full`), **doom** (profile `doom`/`full`)

## Network Architecture

See [NETWORK-ARCHITECTURE.md](doc/NETWORK-ARCHITECTURE.md) for a detailed description. At a high level, traffic can flow as:

`Skywire (MPLS-style mesh) → Yggdrasil (IPv6) → I2P (garlic) → Blockchain DNS`

Some design aspects:

*   **Reduced IP visibility in core**: Skywire uses label-based forwarding in the mesh core instead of ordinary IP routing.
*   **Multiple encryption layers**: Each protocol adds its own encryption.
*   **Dynamic path selection**: Routes can change per packet.

The goal is to **increase the effort required** for large-scale traffic analysis and simple blocking, not to claim mathematically proven untraceability.

## Images on Docker Hub

GitHub Actions (`.github/workflows/build-push-multiarch.yml`) builds the eleven images above for
**linux/amd64** and **linux/arm64** (**linux/arm/v7** on request: Actions › *Build images* › Run workflow), and pushes them to Docker Hub (`nessnetwork/*`)
when the repository has the `DOCKER_HUB_USERNAME` and `DOCKER_HUB_TOKEN` secrets; without them it only
builds. `./deploy-ness.sh` never needs Docker Hub: it builds on the machine.

## External References

For the external specifications and documentation that underpin this stack (Linux RNG behavior, UHEPRNG, Emercoin RC4OK/EmerDNS/EmerNVS, Yggdrasil, I2P, IPFS, reproducible builds), see
[doc/SOURCES.md](doc/SOURCES.md).