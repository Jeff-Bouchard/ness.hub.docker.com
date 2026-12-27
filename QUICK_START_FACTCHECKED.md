# NESS Network Quick Start Guide - Fact-Checked Version

Get a privacy-focused mesh node running in minutes, not hours.

**Last verified**: 2026-03-07  
**NESS Version**: v0.5.0  
**Maintainer**: Jeff Bouchard (https://github.com/Jeff-Bouchard/)  
**Update**: 2026-12-07 — 466xx ports (no stock ports anywhere), SoftEther removed, one stack: `docker-compose.yml`. Written after the March 7 verification: to be re-checked.

French (Quebec) version: [QUICK_START_QUEBEC.md](QUICK_START_QUEBEC.md).

---

## 1-Minute TL;DR

```bash
u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/get.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub did not answer. Check the internet connection, then paste the line again."') 2>/dev/null | bash
```

One line, one question (Enter = fix everything this machine is missing). It ends by printing the
console address: **http://127.0.0.1:46601/console** on a desktop; on a headless Pi, its LAN address
(**http://<the Pi's LAN IP>:46601/console**, or `http://rpi3b.local:46601/console`) with a QR code
to scan from your phone. Already have the hub? `./deploy-ness.sh` does the same. See the README's Ports section.

**What runs**: LBRTYnet (holds the shared network), Emercoin Core 0.8.6, UHE-PRNG + RC4OK entropy
(pyuheprng-privatenesstools) and the NESS Suite (the trunk).

No need to copy `.env.example`: ports come from `lib/ports.sh` and the RPC secrets are generated once
into `.env` (mode 600, never in git), which Docker Compose reads by itself.

---

## Docker or not

- **Docker or Podman running**: every image is built on this machine (Docker Hub's `nessnetwork/*`
  images are old or missing). First time: several minutes.
- **Raspberry Pi**: check `uname -m`.
  - `aarch64`: official Emercoin 0.8.6 binary, SHA-256 checked — minutes.
  - `armv7l` (32-bit OS): Emercoin is compiled from source — hours on a Pi 3B, and about 1 GB of
    swap. A 64-bit Raspberry Pi OS avoids it (the Pi 3B runs it).
- **No Docker**: `./deploy-ness.sh` goes native (`./ness-native.sh up`): official Emercoin in
  `~/.ness`, your usual `~/.emercoin`, the entropy feeder and the suite. See [doc/NATIVE.md](doc/NATIVE.md).

Everything else (tiers, Yggdrasil/I2P overlays, DOOM, health, logs): `./menu`.

---

## Ports (never stock ports)

A stock port is the first one a scanner tries and the first one another program already holds
(5000: Flask, AirPlay). Every hub port lives in the 466xx block, numbered in **one place**:
[`lib/ports.sh`](lib/ports.sh). The full table is in the [README](README.md#ports).

Two protocol constants stay fixed: **42424/udp** (LBRTYnet peer discovery) and **25/tcp** (SMTP MX,
only if you publish it). An old `.env` with stock ports is rewritten to 466xx on the next
`./deploy-ness.sh` or `./menu` run (backup: `.env.before-466xx`).

---

## Troubleshooting

### Anything wrong: rerun it
```bash
./deploy-ness.sh            # every run repairs: update, missing packages/services (Enter = all), ports, stuck containers
./resolve_port_conflicts.sh # who holds which port, kills nothing
```
A port held by a systemd service is freed with `systemctl stop`; by another program, the hub moves to the next free 466xx port.

### A container stops or restarts
```bash
./e2e-test.sh                    # which service, with its last 5 log lines
docker logs <container-name> --tail 100
```

### Disk space
```bash
docker system df
docker volume rm emercoin-data   # WARNING: deletes the downloaded chain AND the wallet
```

---

## Security notes

- Every service shares **lbrtynet**'s network; only Emercoin P2P, EmerSSH, NVS DNS and 42424/udp
  are public, everything else is bound to 127.0.0.1.
- **Emercoin RPC**: `rpcauth` (salted hash) only; the password stays in `.env`. The cookie file is
  what the entropy feeder uses.
- **Console**: shows statuses only to this machine (loopback peer or the Docker gateway, loopback
  Host header, no forwarding headers).

---

## Next steps

1. **Menu**: `./menu`
2. **Console**: http://127.0.0.1:46601/console
3. **Docs**: [SERVICES.md](./doc/SERVICES.md), [NATIVE.md](./doc/NATIVE.md),
   [CRYPTOGRAPHIC-SECURITY.md](./doc/CRYPTOGRAPHIC-SECURITY.md)

---

## Getting Help

- **GitHub Issues**: https://github.com/Jeff-Bouchard/ness.hub.docker.com/issues
- **NESS Network Docs**: See `./doc/` directory
- **Docker Docs**: https://docs.docker.com/compose/reference/

---

## Stopping

```bash
docker compose down              # data kept
docker compose down -v           # also deletes the volumes (all data, wallet included)
./ness-native.sh stop            # native mode
```

---

**Happy networking!**

**Document version**: 0.5.0-factchecked, 466xx update of 2026-12-07  
**Last updated**: 2026-12-07  
**Verified by**: Jeff Bouchard (NESS maintainer)
