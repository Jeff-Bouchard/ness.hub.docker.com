# lbrtynet

LBRTYnet ("for when all else failed") by FReedom eXchange / Rat: https://gitlab.com/FRXglobal/lbrtynet. In this compose file it starts first and holds the network every other service shares (`network_mode: service:lbrtynet`); they wait for it to be healthy.

This image runs **weave 0.7.2** (the LBRTYnet mesh kernel) with the **peerd blade**, built from source vendored from https://gitlab.com/FRXglobal/lbrtynet. See `UPSTREAM.md` for the pinned commit, the fixes and how it was verified.

## Ports

| Port | Purpose |
|---|---|
| `42424/udp` | Peer discovery: `ANNOUNCE`, `PEERS` → `PEERLIST`, `DISCOVER` → `PEER` |

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `LBRTY_PEER_MANIFEST_URL` | empty | URL returned to `LBRTY DISCOVER`. Empty means no reply. |

## Run

```bash
docker compose up -d --no-deps lbrtynet      # what ./menu does
docker inspect -f '{{.State.Health.Status}}' lbrtynet
```

Ask a running node who it knows (bash, no extra tools):

```bash
exec 3<>/dev/udp/127.0.0.1/42424; printf 'LBRTY PEERS' >&3; timeout 3 dd bs=512 count=1 <&3 2>/dev/null; echo
```

## Health

`lbrtynet-healthcheck` only observes. It reports healthy when:

- weave's status file exists,
- its pid is alive,
- its state is past INIT, and
- UDP 42424 is bound according to `/proc/net/udp`.

Every other service waits on this (`condition: service_healthy`).

## Standalone (no Docker)

`lbrtynet-setup.sh` builds and installs the same weave + peerd directly on a Linux host (Raspberry Pi OS, Debian, Ubuntu), and writes the Emercoin/Skywire bridge configs from what it observes.

```bash
./lbrtynet-setup.sh doctor                 # read-only: deps, weave, emercoind, skywire visor
sudo ./lbrtynet-setup.sh install           # build + install, service user frx, systemd unit if present
sudo ./lbrtynet-setup.sh start             # systemd, or weave -d without systemd
./lbrtynet-setup.sh status
./lbrtynet-setup.sh config                 # writes emercoin_bridge.conf / skywire_bridge.conf
sudo ./lbrtynet-setup.sh stop
sudo ./lbrtynet-setup.sh uninstall         # removes what install recorded in /opt/lbrty/etc/INSTALLED
```

Install dependencies on Debian/Pi OS: `sudo apt install gcc make libnanomsg-dev` (`python3` is optional; it is used only to read the Skywire JSON config).

`config` writes nothing it did not observe. If emercoind or the Skywire visor does not answer, that file is not written and the reason is printed. A Skywire config file is trusted only when its `pk` matches the running visor. The Emercoin and Skywire blades are still design-phase upstream (see `UPSTREAM.md`), so these files record real endpoints for them but nothing reads them yet.

weave compiles in `/opt/lbrty`, `/run/lbrty`, `/var/log/lbrty` and `/var/lib/lbrty`, so `install`/`start`/`stop` need root and Linux. `doctor` and `config` are plain bash and only probe.

## Refresh from GitLab

```bash
./sync-upstream.sh            # diff vendored tree against upstream master
./sync-upstream.sh <ref>      # against a branch, tag or commit
```
