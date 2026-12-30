# Container and Configuration Changes

## 2026-12-30 — a home for the models that work here

- `home/`: a notebook for the next session, and a guest that answers four questions about this computer with yes or no. It has no key and no
  wallet, writes nothing and runs only while it is asked. Only a person at a terminal opens its door; a changed file shuts it.

## 2026-12-29 — the Data Poisoner page answers at once

- `poisoner.sh`: the page is there at once and stays reachable while other connections are open. It also notices being on when its tab is in the
  background, and "Done" is said only when the browser was really closed and opened again.
- On Windows the folder is copied before the folder window opens. The page fits small screens and shows what this computer
  really is next to what pages see.
- It installs version 0.23.3: frames, pop-ups, workers and worklets are covered from the start, service workers are refused, and request bodies wait for the user's rules.
- When an older version still runs, the page asks for one click on the reload arrow and says "on" only after it.
- New test `poisoner/tests/server.sh`. It and `follow.sh` also run in Git Bash on Windows.

## 2026-12-29 — the Data Poisoner, one line

- `poisoner.sh`: fetches one exact version of the extension, checks every file and shows the four clicks a browser insists on. A page then
  looks for itself what a fresh page gets to see, once now and once after the browser was closed. "On" is said only when it was seen.
- It installs version 0.23.1, whose protection holds in whichever order the browser starts the extension's two scripts.
  `poisoner/tests/` does it all with real clicks: Chromium and Brave on Debian, Edge on Windows.

## 2026-12-29 — was the node on?

- `uptime/`: holders of a licence ask each other over Skywire and say yes or no, every three hours. Anybody with a licence adds up
  the same result. No wallet, no payment, no internet addresses, and off unless a signed list was put there (`./ness licence`).
- New licences only with the signed yes of more than half of the licences, and only so many a year.
- Skywire gets a door to `.dmsg` addresses on such a computer. It leads nowhere else.

## 2026-12-29 — in Docker or directly, never both

- With Docker, the NESS node, LBRTYnet, Skywire and Yggdrasil run in their containers only. If they were put directly on the computer
  before, they no longer start with it: both would want the same ports, and Docker does not try a second time (`hand/tests/either.sh`).
- On Linux, `ness-containers.service` (`lib/keep.sh`) brings NESS's containers back after a restart, LBRTYnet first, because the others
  share its network. When LBRTYnet alone starts again, it moves the others to the new network. It touches no other container, and what
  somebody stopped stays stopped.
- A computer of one's own without a screen gets NESS directly, also when Docker is there: only so can it earn. The tunnel, the names
  and the login need Docker, so a rented machine, which cannot earn, gets it there. Whoever has NESS already keeps it the way it is;
  `--docker` and `--native` choose. With `--native`, NESS's containers stop first; their data stays, and wallets in them do not move along.

## 2026-12-28 — without a screen

- The same line over SSH, on a server or a Raspberry Pi: plain words in the terminal, and it says when you may close the window.
  Without Docker, NESS starts again by itself after a power cut (`ness-start.service`).
- After a restart, a process number NESS wrote down before counts only if NESS's own program still has it. Other programs are left alone.
- Emercoin after a power cut (`emercoin-core/keep.sh`): it makes its list of names anew from its own blocks, and it writes the chain to
  the disk every ten minutes while it reads it, then every hour. Docker gives it two minutes to stop. `hand/tests/names.py` compares two nodes.
- NESS's ports (42424, 46600 to 46699) stay out of outgoing connections, on the machine (`ness-ports.service`) and inside the containers,
  so that none of them is taken when NESS starts. What others keep free stays so. If a connection sits on one already, NESS waits for its
  end, or takes another port. `hand/tests/ports.sh`.
- On Windows with only `py`, NESS uses the Python behind it.
- `ness`: one word, one screen. It shows whether NESS runs and what the computer earns, and opens NESS on your phone (Skywire) or
  your own computer (SSH), encrypted.
- Earning with Skywire is a question, once, and only on a computer of your own. Enter means no, and then nothing is told to anyone.
  With a yes, Skywire's reward service reads the machine's parts and internet address. NESS takes only a public key.
- The console and the DNS are no longer put on a home network by themselves: `--lan` is gone and `SUITE_BIND=lan` counts as this
  machine only. An address inside your own tunnel can still be set.

## 2026-12-28 — app store

- The hub is an app for Umbrel (`umbrel-app-store.yml`, `privateness-hub/`): this repository's address is the store. Same parts, same
  limits as with Docker, in a network of its own. Tested on real umbrelOS (`hand/tests/umbrel.sh`), compared with the hub (`hand/tests/store.py`).
- `.github/workflows/images.yml` publishes the app's images for Intel and ARM as `ghcr.io/jeff-bouchard/ness-*`.
- `ness-suite/door.py`: the door for an app store's login, port 46607, off unless `SUITE_DOOR_PORT` is set. Encrypted visits only.
- Mail addresses are made only on a domain of your own (`SUITE_MAIL_DOMAIN`). Without one, mail is off, the page says so, and no
  payment for it can be started.

## 2026-12-26 — layer by layer

- The one-line install now goes layer by layer, in plain words, English or French: one password, one question, and a page
  with a piano whose keys turn yellow as each layer is proven (`hand/`, `lib/hand.sh`, `./deploy-ness.sh --hand`). The page
  only shows; port 46605, this machine only, gone ten minutes after the end. `| bash -s -- --all` installs as before.
- See and hear it: `hand/film/` (English, French), and **Read aloud** on the page. The voice was made offline and is in the hub:
  no text leaves the computer. Silent until asked.
- Windows with Git Bash and no Docker: the install now runs to the end and says what has no Windows version. Finds a Python that
  runs, or offers one. The line itself is tested on real machines (`.github/workflows/one-line.yml`, `hand/tests/real_run.py`).
- Debian first: the same line needs no `curl` (a fresh Debian has `wget`), says in plain words which password is wanted, and works
  on a Debian set up with a root password and no `sudo`: root's password is asked once and gives your user the right to install.
- The install line and the first download try again by themselves when the network fails for a moment, and say so in plain words when it stays away.
- Skywire 1.3.143, and one set of rules for it in the container and directly on a machine (`skywire/private.jq`), applied before every start: no program starts by itself (no VPN server, no proxy), no survey, no terminal from outside, no transports to strangers by itself, Emercoin's STUN list. Without the rules it does not start.
- Skywire is now checked where it runs, also without Docker. If it is installed but has not joined yet, the page says exactly that.
- Docker on Debian: `--docker` installs everything Debian 13 needs. Debian 12's own compose is too old for the hub, so the hub installs there without Docker.
- With Docker the install leaves an Emercoin of your own, and its settings, alone: the hub has its own in a container.
- `hand/tests/this-pc.sh` tests the install on your own computer with Docker. It stops if anything of yours is in the way and leaves a report without personal data.
- DOOM runs on Debian 12. The game files come from Debian's own archive and are the same to the byte, so the CIDs in your records stay right.
- UHE-PRNG gives exactly what GRC's own program gives (`pyuheprng-privatenesstools/tests/uheprng_test.py`). Backups are read as before.
- `./assemble.sh`: starts the hub from layer 0 to 7, proves each layer before the next and compares each container's rights
  with a short list. `--check` only looks.
- `chain-gate/`: Emercoin's login is in one place. Everything above reads public chain data through the gate; only the
  suite may write, and only names that start with `ssh:`. Port 46663, inside the hub.
- DNS, SSH gateway, Skywire, Yggdrasil and I2P are rebuilt from fixed versions and run with few rights.
  DNS answers this machine, or your own network with `--lan`, no longer the internet. Set `SSH_GATEWAY_NAMES` and
  `YGGDRASIL_PEERS` in `.env` to use those two.
- `capabilities/`: the keybed is connected (`./capabilities/benji-worm.sh wire`). A model says yes or no to one question and nothing
  else. A signed grant and a separately signed sanity check decide outside it. The template comes blank.
- `./files.sh`: PrivatenessTools' file commands, repaired and sealed.
- `./cut-test.sh`: **11 of 13 parts work** with every outside host blocked. Details: `doc/NESS-LINK.md`.
- Not checked: Skywire, Yggdrasil and I2P over the real internet, IPv6, ARM builds, files on a public service node.

## 2026-12-25 — cut test and NESS link

- `./cut-test.sh`: two hubs from `docker-compose.yml`, every outside host blocked, one line per part. Exit code = parts
  that do not work. Result today: **7 of 12 work**. DNS, SSH gateway, Skywire, Yggdrasil and I2P do not, and
  are broken in Docker with the internet on as well. Not repaired here. Details: `doc/NESS-LINK.md`.
- `ness-link/`: joins the NESS nodes of hubs behind home routers, directly or over our own relays. Relays and hubs are
  named in `dpo:PrivateNESS.Network`. New ports: 46671/udp (link) and 46670 TCP + UDP (relay, only with
  `NESS_RELAY=on`). New settings in `.env`: `NESS_LINK`, `NESS_LINK_NODES`, `NESS_LINK_RELAYS`, `NESS_RELAY`.
- **No link is built or started until the record or your `.env` names a relay or a hub** (Docker profile `full` starts it
  idle). In Docker the two new ports are published from the next deploy on; nothing listens on them until then.
  No public relay runs yet.
- Not checked: real routers, a real Raspberry Pi, ARM builds, a rebuilt Pi image, the GitHub workflow.

## 2026-12-24 — the NESS node is unmodified Skycoin

- The node is no longer built from the 2021 copy in github.com/ness-network/ness but from
  github.com/skycoin/skycoin itself, at the commit in `privateness/SKYCOIN_COMMIT` (develop, 0.28.8). One file makes
  it NESS: `privateness/ness.toml` (6 decimals, 5% burn, 165M coins, nothing locked). Why and how it was
  measured: `doc/NESS-CATCH-UP.md`.
- **Update:** `./deploy-ness.sh`. The doctor sees the old program, builds the new one and restarts the node. The old
  chain is first copied to `data.db.before-develop`: the old node cannot open a chain the new one has opened.
  How to go back is at the top of `privateness/chain-backup.sh`.
- `privateness/ness-node-setup.sh replay` runs the whole real chain through the pinned Skycoin. Run it before
  moving the pin.
- `status` now also refuses a node that answers with another chain: with no configuration file, this program is
  silently a Skycoin node.
- No more `USER_BURN_FACTOR` / `USER_MAX_DECIMALS`, GUI files, or Debian's Go. The build fetches Go 1.27.5 by checksum
  and works with 450 MB of memory.
- Checked: blocks 1 to 2566 replayed with every hash equal; upgrade from a chain written by the real 0.27.1 node,
  native (systemd) and container; full disk; going back; 21 checks of the suite's wallet path; arm64 and armv7 builds.
  Not checked: a real Raspberry Pi, and a rebuilt Pi image.

## 2026-12-10 — executable scripts, however the hub arrives

- Eleven files that start with `#!` were stored without their exec bit: the five root wrappers
  (`emercoin-cli`, `privateness-cli`, `skywire-cli`, `yggdrasil-cli`, `i2p-yggdrasil-shell`) and six
  Python tools in `ness-suite` (`app.py`, `scripts/*.py`, `redteam/engine/run.py`). Now mode 755: the
  repository has 60 executable files, every `*.sh` among them.
- An unzip on Windows, or by a tool that ignores Unix permissions, drops every exec bit. The repair
  (`ness_fix_files`, run by `./deploy-ness.sh` and now at every `./menu` start) gives it back to every
  `*.sh`, the menu and every file that starts with `#!`, not only `*.sh` and the menu. Checked: the zip
  extracted with Python's zipfile (no permissions at all) comes back to exactly git's 60 files.
  Start a hand-unzipped hub once with `bash deploy-ness.sh` (README).
- `./push.sh` does the same in what it sends: every `*.sh`, the menu and every `#!` file is stored 755,
  even from Windows (`core.fileMode=false`), checked in a scratch repository.

## 2026-12-10 — cleaned: only what the hub runs, builds, tests or documents

137 files out (634 → 497 tracked; the zip from 21.7 MB to 3.3 MB). Everything stays in git history
(the last commit before the cleaning is 99e9520). Out:

- old menus, dashboards and HTML experiments at the root (ness-menu*, menu-v3/v4*, 1ness/2ness-menu,
  ness-tui.sh and .bak, ness-dashboard*.html and ness-dashboard/, ness-control-live, ness-mobile, ness-id,
  pax*, architecture*, index-load, hub-bootstrap, interactive-neural-network, production_doom (1),
  emerapi-benji-buttons, nessv0.4/0.5.sh, ness-status-http.py, ness_zk_ui_package_v1.0.zip, the casts);
- one-line wrappers kept "for old habits" (quick-start.sh, start-emercoin.sh, full-e2e.sh,
  e2e-ports-test.sh) and old tools nothing calls (build-all.sh, build-multiarch.sh, push-all.sh,
  corenode-testbench.sh, nvs-show.sh, emercoin-format.py, emercoin-value.py, access-qr.sh, fv.php,
  privateness-cli.sh, skywire-amneziawg-cli, Portainer files, ness-podman.sh, the Windows NRPT .reg and
  its generator, resolve_port_conflicts.bat, ness-suite start.bat/stop.bat);
- image directories no compose service builds: ness-blockchain/ (its entrypoint passed a flag the node
  does not have), privatenumer/, ipfs/;
- status reports and generated docs (INDEX.md, ADOPTION_SUMMARY, CHECKPOINT, DEPLOYMENT_CHECKLIST,
  DOCKER_FILESYSTEM_ISSUE, DOCUMENTATION_*, DOC_FOLDER_AUDIT, FACTCHECK_REPORT, HASHICORP_STACK_ANALYSIS,
  HTCondor-README, MENU_ISSUES_REPORT, QUICK_START.md and QUICK_START_BEAUTIFUL.md (QUICK_START_FACTCHECKED
  and QUICK_START_QUEBEC stay), READY_TO_DEPLOY, SETUP_CI_CD, VERSION_BUMP, YOUR_ACTION_ITEMS);
- papers and media not used by the hub (osi_layers_distributed_authentication .md/.tex, doc/draft-*,
  doc/identity_bedrock_final.md, doc/Privateness-Full-OSI-Stack-Codemap.md, the bedrock video and
  images, root images); doc/ARCHITECTURE (multi-arch build scripts), doc/IMAGES, doc/PORTAINER;
- editor and tool leftovers (.codex, .windsurf, .snapshots, athtcondor.code-workspace, lifeguard.yaml,
  __pycache__, local/apps-pid.txt);
- **skywire-config.json.template, which held a Skywire visor secret key** (`sk` of visor
  02e5b99b…f9acd), committed 2025-12-08. Gone from the tree, still in git history: that key is public.
- the three git submodule links with no `.gitmodules` (emcssh, emcssl, fv): a fresh clone got empty
  folders, so the ssh-gateway image could not build (`COPY emcssh/source` had nothing). The Dockerfile
  now fetches github.com/emercoin/emcssh at the same commit (c6a78ef, its master) and builds `source/`;
  built from that commit on x86_64. The "fallback patches" the old local copy mentioned were never in
  the repository and are not in this build.

Fixed while doing it: README and README-FR (title, a services table that matches docker-compose.yml,
a documentation list whose links all resolve, Docker Hub = GitHub Actions), doc/DEPLOY and doc/SERVICES
rewritten to what exists, `.env.example` without the variables nothing reads,
NESS-Node-lite-wizard.html moved into onboarding/ (its only link).

## 2026-12-09 (evening) — the NESS node, and NESS in Skywire's tab wallet

- **NESS node, natively** (`privateness/ness-node-setup.sh`, run by the doctor): built with Go from
  github.com/ness-network/ness at the pinned commit 9dd55e9 (its vendored modules, nothing else
  downloaded), `/usr/local/bin/privateness` as `ness-node.service` (system user `ness-node`, chain in
  `/var/lib/ness-node/chain`, sandboxed unit), P2P on PRIVATENESS_PORT_P2P=46606, API on
  127.0.0.1:46660 with the READ, STATUS and TXN sets only: no wallet, no seed. Before, the native stack
  (and so the Pi) had no NESS node at all. The Pi image builds it and drops Go afterwards.
- **Found in the NESS node**: its API and daemon import Skycoin's vendored params, so without
  `USER_BURN_FACTOR=20 USER_MAX_DECIMALS=6` it tells wallets burn factor 10 and 3 decimals (Skycoin's)
  instead of Privateness's 20 and 6 (fiber.toml). Measured on 9dd55e9's /api/v1/health, both ways.
  The hub's unit and container set both.
- **The Docker NESS node, fixed**: it ran on stock 6006/6660 inside; its data went to
  `/home/ness/.privateness` in no volume (the chain was lost at every recreation); its API was bound to
  loopback while a host port was published to it (that publish never reached it); and
  `USER_MAX_DECIMALS=${USER_MAX_DECIMALS:6}` (a substring, not a default) exported an empty value.
  Now: the same command line as the native unit, 466xx ports, `-data-dir=/data` in the
  `privateness-data` volume, no dead publish, the Dockerfile pinned to 9dd55e9, `CMD []` (the stray
  `privateness` argument is gone).
- **NESS for Skywire tab wallets** (`ness-suite/nessnode.py`): a loopback listener on
  NESS_WALLET_MESH_PORT=46604 that the doctor publishes on the mesh (`skynet port add --inject-pk`,
  not on the landing page). It forwards to the NESS node only the endpoints a browser wallet uses
  (balances, outputs, transactions, CSRF, inject, verify; never wallet, seed, network or storage),
  fetches the node's CSRF token itself for POSTs, 64 KiB bodies, 240 requests per key per minute.
  `NESS_WALLET_MESH=paired` (default: keys paired or invited), `open` or `off`. The console card and the
  guest page show the address to give the wallet. Tested against a real node:
  `ness-suite/tests/nessnode-live-test.sh`, 21 checks over real HTTP (a malformed transaction reaches
  the node past its CSRF check and is refused by the node itself); doctor publish checked against
  Skywire 1.3.117's CLI (`skynet port ls` shows 46603 and 46604). Not tested: the dmsg hop, a real wallet.
- **Upstream change for Skycoin** (`upstream/skywire/`, a git bundle + README): Privateness as coin 2
  in Skywire's wallet registry (NESS, NCH, coinType skycoin, browser-held keys) and a per-coin node
  backend so NESS is never asked of the Skycoin node. `go test` and the js/wasm build pass on it.

## 2026-12-09 (afternoon) — Raspberry Pi image; the console from anywhere over Skywire; invites

- **SD card image** (`pi-image/build-ness-pi-image.sh`, workflow `pi-image.yml` on GitHub's arm64 runner,
  attached to releases on `v*` tags): official Raspberry Pi OS Lite 64-bit (SHA-256 checked) + the hub in
  /opt/ness/hub + everything `./deploy-ness.sh --fix-only` installs, run inside the image with
  NESS_IMAGE_BUILD=1 (enable, never start; no keys). `ness.service` installs at first boot as the Imager
  user, then starts and repairs at every boot; ACT LED heartbeat / solid / fast blink; console QR on the
  screen before login; hostname `ness` + avahi. The build refuses to seal an image holding Skywire,
  Yggdrasil or SSH keys, a machine-id, a `.env` or its build CA. doc/PI-IMAGE.md.
  Built here on x86_64 through QEMU from the 2026-12-09 Trixie Lite image; not yet booted on a Pi.
- **From anywhere** (ness-suite/mesh.py): the console on Skynet, `<node key in base32>.skynet:46603`,
  published by the doctor with `skynet port add --inject-pk --preserve-host`. A separate loopback
  listener (SUITE_MESH_PORT=46603) is the only one that trusts the visor-injected X-Skywire-Remote-PK;
  mesh requests get the peer address 100:: (never loopback) so no loopback trust applies to them.
  Owners (paired with a one-time code: 15 min, single use, stored hashed) get the full console like this
  machine; guests the node card. Console card "From anywhere": node key, Pair my phone (owner), Invite a
  friend (guest), QR codes opening the browser visor (skywire.dev/?skynet=…&kiosk=1), owners/guests with
  Revoke. `python3 mesh.py code|peers|revoke|pk` on the box. Tested: tests/mesh-live-test.sh, 26 checks
  over real HTTP against the running suite (the Skynet hop itself needs a live visor: not tested here).
  Names use the key in base32: the 66-character hex form is not a valid DNS label (the suite refused it).
- `./deploy-ness.sh --fix-only`: update and fix this machine, deploy nothing.
- Doctor: creates Yggdrasil's missing config (Debian's package ships none, its service could not start);
  recreates a missing Skywire visor config; publishes the console on Skynet.
- docker-compose: Yggdrasil's config now lives in its volume (/etc/yggdrasil/yggdrasil.conf): before, it
  was written outside the volume and the node got a new identity at every container recreation.

## 2026-12-09 — one command does it all

- Fresh box, one line: `u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/get.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub did not answer. Check the internet connection, then paste the line again."') 2>/dev/null | bash`
  (get.sh: installs git if missing, clones master into ~/ness.hub.docker.com or reuses it, runs deploy-ness.sh).
- `./deploy-ness.sh` with no options does everything, in 5 shown steps: update the clone to GitHub master
  (fast-forward, only when safe, then restarts on the new scripts), check the machine (one question,
  Enter = fix all), deploy, test, and a last screen with the console address; on a LAN box, a QR code
  (qrencode, installed by the doctor). `--doctor` is what every run does now (still accepted).
- First run on a headless Linux box (no desktop, or over SSH) with a private LAN address: console on the LAN
  (SUITE_BIND=lan in .env); a desktop stays on loopback.
- `./push.sh` asks nothing (`--ask` to confirm), verifies GitHub master afterwards. Menu [19] = do it all.
- `.ssh-admin.env` untracked and ignored: the menu writes the generated SSH admin password into it.

## 2026-12-08 — the doctor fixes the machine; master only; CI fixed

- `sudo ./deploy-ness.sh --doctor` (lib/doctor.sh) lists every problem it can fix and asks once: Enter = all,
  `n` = none, or numbers; `--yes` = all. Fixes: missing apt packages (python3-venv/pip, build tools and
  headers for ARM wheels, libnanomsg-dev), a Python venv without pip, emercoin.conf on stock ports,
  Yggdrasil (apt, started), Skywire (Skycoin's skyrepo.deb + skywire-bin, then /etc/skywire.conf on 466xx:
  UI 46680 on the console's bind, desk 46681, skychat 46682, skycoin-web 46683, CLI 46684; started),
  LBRTYnet (Rat's sources, `--yes`, started), Docker with `--docker`, kernel RNG flags, 32-bit swap.
  A failed fix does not stop the others. Tested on Ubuntu 24.04 x86_64 from the Pi's failure state (venv
  without pip, stock emercoin.conf, nothing installed): every fix applied for real, then the native stack
  came up (Emercoin RPC 46662, entropy seed-bound, console 46601), LBRTYnet BREATHING on udp/42424. Not
  testable there: starting services through systemd (no systemd in that sandbox) and Skywire's live ports
  (its DMSG (Skywire's messaging network) servers were unreachable from it). Not yet run on a Pi.
- `ness-native.sh` rebuilds an entropy venv without pip; `up` starts whatever installed even if one part
  failed. The NESS Suite launcher treats a venv without pip as broken and rebuilds it.
- LBRTYnet is detected by Rat's install paths (/usr/local/bin/weave + /opt/lbrty/blades/peerd.blade), never
  by `command -v weave`: /usr/bin/weave is TeX's tool. Skywire is detected as `skywire` (current package) or
  `skywire-visor`.
- Stock ports refused in `.env` now also include Skywire's 3435, 8001, 8002, 8010, 8083.
- **master only.** In a git clone every deploy shows its commit and warns when GitHub's master is newer or
  the clone sits on another branch (main, dev). `push.sh` creates its repository on master, verifies after
  pushing that GitHub master is exactly the pushed commit, and shows any `main`/`dev` branch on GitHub with
  an offer to delete it (default: keep). Doc examples use `branches: [master]`.
- **CI:** removed `.github/workflows/docker-publish.yml` (generic template building a root Dockerfile that
  does not exist: it failed on every push and nightly). `build-push-multiarch.yml` builds the 11 images
  docker-compose.yml builds, each from its own context, amd64 + arm64 (arm/v7 on request); it pushes to
  Docker Hub only when the DOCKER_HUB_USERNAME/DOCKER_HUB_TOKEN secrets exist, otherwise it is a build check.

## 2026-12-07 (night) — every deploy is a repair; --doctor

- Every `./deploy-ness.sh` run repairs first (lib/repair.sh): chmod +x on all scripts, CRLF stripped from shell
  files and Dockerfiles, held ports resolved (own leftover / native stack stopped, systemd service
  `systemctl stop`, other project's container `docker stop`, anything else: hub moves to the next free 466xx
  port), containers of older deploys or stuck ones removed and recreated (volumes kept), health awaited with
  one automatic recreate. A lock makes a second concurrent run wait. Native start resolves its ports the same way.
- `./deploy-ness.sh --doctor` (menu [19]): machine checks (tools, disk, memory/swap on 32-bit ARM, Docker
  started if stopped), then the repair + deploy, then `./e2e-test.sh`.
- `docker-compose.yml` pins `name: privateness-network`: volumes (chain, wallet.dat) no longer depend on the
  folder name or on `.env`.
- `.gitattributes`: shell scripts, menu, Dockerfiles, Python and compose stay LF on every checkout.

## 2026-12-07 (evening) — console reachable on the LAN for headless boxes

- `./deploy-ness.sh --lan` (or `SUITE_BIND=lan` in `.env`) binds the NESS Suite to the box's private LAN
  address, never 0.0.0.0; `--loopback` reverts. Works in containers and native. Refuses non-private addresses
  and subnets wider than /16.
- The console gives statuses to peers on that LAN subnet naming the box by LAN IP, hostname or
  hostname.local; DNS-rebinding Hosts, proxies, other subnets and other containers on the box (Docker's
  proxy makes them the gateway) get nothing. The menu firewall opens the console port to that subnet only.
- `./e2e-test.sh` reads statuses from inside the suite and checks the published address, both bind modes.

## 2026-12-07 — SoftEther removed, no stock ports, one stack

- **SoftEther removed.** `softether-vpn` and `softether/` are gone. **lbrtynet** (Tier 0, started first)
  now holds the network every service shares (`network_mode: service:lbrtynet`) and publishes every port.
  `./deploy-ness.sh` runs compose with `--remove-orphans`, so an old `softether-vpn` container goes too.
- **No stock ports.** Every port is numbered once, in `lib/ports.sh` (466xx block): suite 46601, SMTP
  46602, Emercoin P2P 46661 / RPC 46662, NESS RPC 46660, SSH 46622, DNS 46653, DNS API 46654, Skywire
  46680, Yggdrasil 46691, I2P 46657/46644, DOOM 46666/46687. Fixed protocol constants: 42424/udp
  (LBRTY discovery) and 25/tcp (SMTP MX). A stock value in `.env` is rewritten to 466xx (backup
  `.env.before-466xx`). emercoind runs with `-port`/`-rpcport`; the suite's own defaults are 46601/46602.
- **Port conflicts found before compose.** `./deploy-ness.sh` names whoever holds a port (works without
  `ss`/`netstat` via `/proc/net`); `./resolve_port_conflicts.sh` reports the same and kills nothing.
- **One stack.** Removed `docker-compose.ness.yml`, `docker-compose.minimal.yml`, `portainer-stack*.yml`,
  `portainer-tier1-3.yml`, `portainer-skyminer.yml`, `fix-portainer-files.sh` (all stock ports, all pulling
  stale Docker Hub images). Old menus and start scripts forward to `./menu` / `./deploy-ness.sh`; the three
  end-to-end scripts are one: `./e2e-test.sh`, checking the running stack against the real services.
- **Secrets in `.env`** (mode 600), which Compose reads itself, so plain `docker compose ps/down/logs` work.
  An existing `.ness-secrets.env` is moved in once.
- **Native:** a fresh `emercoin.conf` gets `rpcport=46662`, `port=46661` even when Emercoin was already
  installed; an existing one is never rewritten (stock ports in it are reported). `stop` now waits for
  emercoind to finish flushing. A foreign program on the suite's port is named, not taken for the suite.
- **Honest status:** the menu's health check no longer reads an open port as a running service (lbrtynet's
  proxy holds them all); `docker ps` name filters are anchored (`privateness` no longer matches
  `pyuheprng-privatenesstools`). The menu cleanup no longer prunes volumes (it could delete the wallet).
- **Observatory:** L2 is WireGuard, observed from a kernel interface of type wireguard or a userspace process.
- **Console:** probes the configured Emercoin RPC first; the Docker gateway is trusted as this machine only
  with `CONSOLE_TRUST_DOCKER_GATEWAY=1` (Host must still be loopback, no forwarding headers).

## Summary (earlier)
Successfully removed all AmneziaWG services and switched Emercoin authentication from user/password to cookie-based authentication across all Docker Compose files.

## Changes Made

### 1. Main Docker Compose (`docker-compose.yml`)
- ✅ Removed `amneziawg` service
- ✅ Removed `skywire-amneziawg` service
- ✅ Removed `awg-config` volume
- ✅ Removed `EMERCOIN_RPC_USER` and `EMERCOIN_RPC_PASS` environment variables from `emercoin-core`
- ✅ Updated `dns-reverse-proxy` to use `EMERCOIN_COOKIE_FILE=/data/.cookie`
- ✅ Added read-only volume mount `emercoin-data:/data:ro` to `dns-reverse-proxy`

### 2. Environment Configuration (`.env`)
- ✅ Created `.env` from `.env.example`
- ✅ Removed `SKYWIRE_AWG_PORT`, `AMNEZIA_PORT`, and `AMNEZIA_ALT_PORT` variables
- ✅ Added `EMERCOIN_COOKIE_FILE=/data/.cookie` configuration
- ✅ Added documentation about cookie-based authentication

### 3. NESS Compose (`docker-compose.ness.yml`)
- ✅ Updated `dns-reverse-proxy` to use `EMERCOIN_COOKIE_FILE=/data/.cookie`
- ✅ Added read-only volume mount `emercoin-data:/data:ro` to `dns-reverse-proxy`

### 4. Portainer Tier 1 (`portainer-tier1.yml`)
- ✅ Updated `pyuheprng` to use `EMERCOIN_COOKIE_FILE=/data/.cookie`
- ✅ Added read-only volume mount `emercoin-data:/data:ro` to `pyuheprng`
- ✅ No AmneziaWG services (tier 1 is minimal)

### 5. Portainer Tier 2 (`portainer-tier2.yml`)
- ✅ Removed `amneziawg` service
- ✅ Removed `skywire-amneziawg` service
- ✅ Removed `amnezia-exit` service
- ✅ Removed `awg-config` volume
- ✅ Updated `pyuheprng` to use `EMERCOIN_COOKIE_FILE=/data/.cookie`

### 6. Portainer Tier 3 (`portainer-tier3.yml`)
- ✅ Removed `amneziawg` service
- ✅ Removed `skywire-amneziawg` service
- ✅ Removed `amnezia-exit` service
- ✅ Removed `awg-config` volume
- ✅ Updated `pyuheprng` to use `EMERCOIN_COOKIE_FILE=/data/.cookie`

### 7. Portainer Stack (`portainer-stack.yml`)
- ✅ Removed `amneziawg` service
- ✅ Removed `skywire-amneziawg` service
- ✅ Removed `awg-config` volume
- ✅ Updated `pyuheprng` to use `EMERCOIN_COOKIE_FILE=/data/.cookie`

### 8. Portainer Skyminer (`portainer-skyminer.yml`)
- ✅ Updated `pyuheprng` to use `EMERCOIN_COOKIE_FILE=/data/.cookie`
- ✅ No AmneziaWG services (skyminer profile doesn't use them)

### 9. User Interfaces
- ✅ Fixed `ness-dashboard.html` - switched from hardcoded `hub.private.ness` to dynamic hostname detection
- ✅ Fixed `ness-menu-v4.html` - improved API endpoint configuration UI
- ✅ Fixed `ness-status-http.py` - updated to reference correct `ness-menu-v4.sh` script

## Authentication Changes

### Before (User/Password)
```yaml
environment:
  - EMERCOIN_USER=${EMERCOIN_RPC_USER:-rpcuser}
  - EMERCOIN_PASS=${EMERCOIN_RPC_PASS:-rpcpassword}
```

### After (Cookie-based)
```yaml
environment:
  - EMERCOIN_COOKIE_FILE=/data/.cookie
volumes:
  - emercoin-data:/data:ro
```

## Benefits

1. **Security**: Cookie-based authentication is more secure than hardcoded credentials
2. **Simplicity**: No need to manage RPC username/password in environment variables
3. **Consistency**: All services now use the same authentication method
4. **Cleaner Stack**: Removed unused AmneziaWG services that were cluttering the configuration

## Next Steps

To start the stack with the new configuration:

```bash
# Validate the configuration
docker compose config --quiet

# Start the services
docker compose up -d

# Check service status
docker compose ps

# View logs
docker compose logs -f
```

## Notes

- The `.cookie` file is automatically generated by Emercoin core on startup
- Services that need Emercoin RPC access now mount the `emercoin-data` volume as read-only
- All AmneziaWG-related ports (51820, 51821, 8002) are now freed up
- User interfaces now work with both `localhost` and custom domains
