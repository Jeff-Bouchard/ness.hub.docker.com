# LBRTYnet: upstream provenance

| | |
|---|---|
| Upstream | https://gitlab.com/FRXglobal/lbrtynet |
| Author | FReedom eXchange (FRX), Rat (@Rat_aargh) |
| License | BSD 2-Clause, kept unchanged in `upstream/LICENSE` |
| Branch | `master` |
| Pinned commit | `67ba9fae17b156a329958d1b3e7b707fcfe597f2` (2026-05-01, "updated and sorted files") |
| Repo VERSION | 0.7.0 |
| Vendored components | `src/weave` (weave 0.7.2 mesh kernel), `src/blades/peerd` (peerd blade 0.7.2) |

"When drinking from a well you must remember who dug it." This is Rat's code.
It is packaged here under the same license and credited in the image labels.

## History in this repo

Before this change, `lbrtynet` in this repository was a bare gitlink: submodule mode 160000 with no `.gitmodules` entry. It pointed at upstream commit `2285a0e27e95d5adc2d9755801cd70b3b6e3ae40` (2026-04-05), which is 275 commits behind the pinned commit. Every clone therefore produced an empty folder, and `docker compose` could not build the lbrtynet service. The gitlink is now replaced with tracked files.

## What is vendored and why

The compose file starts LBRTYnet first; it holds the shared network for the rest of the stack. It runs only the v0.7 runtime: `weave` with the `peerd` blade, which owns UDP 42424.

These are not vendored:

- The legacy v0.5 `src/*` daemons. At this commit `punch`, `peerd` (no Makefile), `noo-ebs`, `sync`, `httpd`, `splash` and others fail to build.
- `archive260403/`, `Op_In/` and `src/noo-ebs/ref_code/`, which is about 550 MB of reference trees.
- Committed binaries `src/weave/weave` and `src/blades/peerd/peerd.blade`. The image builds both from source.

`sync-upstream.sh` re-pulls the same paths from GitLab at any ref and diffs them against this tree.

## Fixes (proposed upstream as a merge request)

Every change is marked `[fix]` in the source. Without them, weave on `master` either never loads the blade or segfaults as soon as it does.

1. **Blade ABI (application binary interface) mismatch**, in `src/blades/peerd/peerd.c`. The blade exported `blade_info_t *blade_info = &data` (a pointer). weave `dlsym()`s `blade_info` and reads it as the struct, so `init` came out as garbage and the blade was silently dropped ("loaded 0 blades"). Fix: export `blade_info_t blade_info = {...}` directly.
2. **Dangling OS (operating system) API table**, in `src/weave/weave_blade.c`. The `blade_os_t` that weave passes to `init()` lived on `blade_load()`'s stack. peerd keeps the pointer, so its first `run()` called through freed stack memory and segfaulted at address 0 (confirmed with gdb). Fix: give the table static storage.
3. **`get_node_id` cast from a char array**, in `src/weave/weave_blade.c`. Upstream had `blade_os.get_node_id = (const char *(*)(void))g_ctx.node_id`, which casts the node-ID *string* to a function pointer. Fix: a real accessor function.
4. **Blades never run**, in `src/weave/weave_thread.c`, `weave_main.c` and `weave.h`. `blade_run_all()` existed but nothing called it, so peerd bound its port and never read it. Fix: a `blade_thread` that drives each blade's bounded `run()` pass. It is joined on shutdown.
5. **PEERS / DISCOVER replies**, in `src/blades/peerd/peerd.c`. These are implemented as documented in upstream's own `peerd.h` protocol:
   - `LBRTY PEERS` → `LBRTY PEERLIST <ip>:<port> ...`, from the live registry, capped to one 512-byte datagram.
   - `LBRTY DISCOVER <ver>` → `LBRTY PEER <manifest_url>`, only when `LBRTY_PEER_MANIFEST_URL` is set. Unset means no reply, so a bootstrapping node is never pointed at a URL nobody serves.
6. **Status file written once**, in `src/weave/weave_thread.c` and `weave_daemon.c`. weave wrote `/run/lbrty/weave.status` only at startup, so `state`, `peers`, `uptime` and the message counters were frozen. Whether that one write said `INIT` or `BREATHING` depended on a thread race. Fix: the heartbeat thread rewrites it every 10 s, through a temp file and `rename()` so readers never see a half-written file. The healthcheck now also fails when the file is older than 35 s, which catches a frozen weave whose pid and socket are still alive (tested with SIGSTOP).

   Correction to the earlier Docker verification: before fix 6, its "healthy" rested on that race landing on `BREATHING`. It is now a live signal.

## Emercoin and Skywire adapters upstream

`tools/emercoin/emercoin_lbrtynet_integration.md` and `tools/skycoin/skycoin_lbrtynet_integration.md` are **design documents** ("Status: Design Phase"). Each folder holds the `.md` and a `.gitkeep`; no blade code exists yet. `lbrtynet-setup.sh config` writes the two bridge configs those documents define, `/opt/lbrty/etc/emercoin_bridge.conf` and `skywire_bridge.conf`, from what it observes on the machine. Ports and addresses were checked against the real software, which corrects the documents in these places:

| Upstream doc says | Real software | Evidence |
|---|---|---|
| Emercoin P2P `8333` (field named `rpc_port`) | P2P 6661 main / 6663 test / 6664 regtest | `src/chainparams.cpp`; live `emercoind` regtest, port seen listening |
| Emercoin RPC `localhost:8888` | 6662 on every chain | `src/chainparamsbase.cpp`; live `emercoin-cli` |
| `connect=127.0.0.1:8333` in emercoin.conf | `-port`/`-rpcport` are `NETWORK_ONLY`: at top level they apply to mainnet only | `src/init.cpp`; live regtest ignored a top-level `port=` |
| `notary_publish()` runs `system("emercoin-cli name_new %s %s")` | `name_new <name> <value> <days>`: days is required; unescaped `system()` is a shell injection | `src/namecoin.cpp` RPC definition; code reading |
| Skywire visor RPC `localhost:8888` | `localhost:3435` | `pkg/skyenv` `RPCAddr`; live visor |
| Visor `"dmsg": {"discovery": "localhost:8888"}` | `dmsg.discovery` is a `dmsg://` address | config generated by current skywire |
| (none) | `skywire-tcp.pk_table` maps visor pk → `ip:port` for direct STCP transports, the natural hook for Skywire over mesh links | config generated by current skywire |

## Verification (real binaries, real sockets; no stand-ins)

- Built from this tree inside `debian:bookworm-slim`, image `nessnetwork/lbrtynet`.
- Ran via `docker compose up -d --no-deps lbrtynet`, as `./menu` starts it. Hardening matched the compose file: `cap_drop ALL` + `NET_ADMIN`, `no-new-privileges`, user `frx`. The healthcheck reported `healthy`. `LBRTY PEERS` sent from the host returned the live registry.
- `docker stop` exits 0 in about 4 s. `stop_grace_period: 15s` covers weave's 10 s heartbeat join.
- ASan/UBSan (AddressSanitizer / UndefinedBehaviorSanitizer) build with leak detection, run against 70 announcing peers, oversize and truncated fields, null bytes and repeated commands: 0 errors, 0 leaks, clean shutdown. Re-run after fix 6: 0 findings.
- Standalone, as root on Linux without systemd running: `lbrtynet-setup.sh install` → `start` (weave `-d` as user `frx`) → healthy with live heartbeat → SIGSTOP detected as unhealthy, SIGCONT recovers → `stop` (clean, about 11 s) → `uninstall` removed exactly the manifest's files.
- The systemd unit passes `systemd-analyze verify`. It was not run under a live systemd here.
- `config` against a real `emercoind` (Emercoin Core master `92a8a391`, `/Emercoin:0.8.6/`, regtest, 5 blocks mined) and a real Skywire visor (skycoin/skywire `fdd0afdb`, built from source). It was run with default ports, with `[regtest]` overrides plus a decoy top-level `port=`, against a mismatched visor config (rejected), and with Skywire absent (no file written).

Not verified: `doctor`/`config` under Git Bash on Windows; `config` run through `sudo` by a non-root user (the `SUDO_USER` path); Emercoin mainnet/testnet nodes (the code path is the same as regtest, but the defaults for those chains come from source, not from a live node); arm64 and armhf images were not built here because QEMU/buildx was not exercised. `build-multiarch.sh` lists lbrtynet in Tier 1 (amd64, arm64, arm/v7). Every build and runtime dependency (gcc, libnanomsg) is in Debian bookworm for all three architectures, but no ARM binary was produced or run.

## Known upstream properties, left as-is (Rat's design calls)

- `node_id` is the MAC address of the first non-loopback interface. In Docker that changes when the container is re-created unless `mac_address` is pinned in compose.
- STUN in the peerd blade is a stub that logs "STUN: discovery (stub)". Cross-NAT discovery is not functional yet; LAN broadcast discovery is.
- The weave nanomsg BUS is `ipc:///tmp/lbrtynet.ipc` and stays inside the container. The previous compose mapping `127.0.0.1:5555` pointed at nothing and has been removed.
- `peerd.c` and the version string in `send_announce` hardcode `0.7.2`.

## Rat's code run unmodified (2026-12-03, master `67ba9fa`)

Run to decide what the image should carry. Debian bookworm, real network, nothing patched.

- **weave + peerd, Rat's makefiles, no fixes.** Both build. With `peerd.blade` installed by its own `make install`, `weave -v` exits with a segmentation fault right after "BUS connected". With no blade installed, weave runs and shuts down cleanly, but nothing answers on UDP 42424 and `/run/lbrty/weave.status` is not written. The fixes above are what make the blade load and run.
- **INSTALL.md option A** (`curl … src/blackbox/stage1.sh | sudo sh`). stage1 finds no prebuilt amd64 binary, builds `lbrtynet-blackbox` from source, installs it, and starts it (init detected: sysv). blackbox fetches `scripts/manifest.sh`, caches it at `/root/.lbrtynet/cache/bb_fetch.sh` (mode 0750, root), then runs it as `su -s /bin/sh frx`: `cannot open /root/.lbrtynet/cache/bb_fetch.sh: Permission denied`. It logs "will retry" and sleeps 3600 s, so `node_install.sh` never runs. It also logs `cannot create cache dir` for `/home/frx/.lbrtynet/cache`.
- **INSTALL.md option B** (`make check`, `make`). The apt line lists `unbound-control`, which is not a Debian package (it ships inside `unbound`). Without it: identity, blackbox, stun, route, i2p, plugins, coord and chat build. These fail: punch (`optarg` undeclared; IPv6 struct members), noo-ebs and sync (link errors), httpd, splash, tor (`O_CREAT` undeclared), dns (`F_OK` undeclared) and bbs (`BBS_MAX_GROUPS` undeclared). `src/peerd` has no Makefile.

These are reports for Rat, not changes: nothing in `upstream/` touches them.
