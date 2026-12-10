# NESS Skywire testnet

A private Skywire network: one **seed** host runs the entire deployment inside
its visor, and any number of **nodes** join it instead of prod.

Pinned to upstream `github.com/skycoin/skywire` commit
`b6e3b2a45950002a8ace524efa9c0218360a05ee` (v1.3.108-0, built with Go 1.27.3).

## Why this shape

Upstream no longer ships a hosted "test" environment. `deployment/services-config.json`
only defines `prod`, and the `*.skywire.dev` test endpoints from older configs
are gone. The supported way to run a separate network is a self-hosted
deployment (upstream `docs/guides/custom-deployment.md`). The seed visor runs:

| Service | Address |
|---|---|
| dmsg discovery | own key, `127.0.0.1:P+10` plain HTTP |
| dmsg server | on the visor key, public `P` (TCP, UDP, ws, QUIC, WebTransport) |
| setup node | own key |
| transport setup | own key |
| transport discovery | `dmsg://<seed pk>:80/tpd` |
| service discovery | `dmsg://<seed pk>:80/sd` |
| address resolver | `dmsg://<seed pk>:80/ar` + public UDP `P+13` |
| route finder | `dmsg://<seed pk>:80/rf` |

With `P = 8080`, only **8080/tcp, 8080/udp and 8093/udp** need to be open on the seed.

## Files

| File | What it is |
|---|---|
| `seed/skywire.conf` | Upstream template; `PKGENV`, `ISHYPERVISOR`, `DEPLOYMENT='192.243.100.192:8080'`, `DEPLOYMENTREDIS='redis://127.0.0.1:6379'` set. Each change is marked `[NESS]`. |
| `node/skywire.conf` | Upstream template; `PKGENV`, `SKYDEPLOY`, `HYPERVISORPKS=(<seed pk>)` set. The seed pk is filled in by `20-node.sh`. |
| `scripts/00-install.sh` | Builds the pinned commit from `$HOME/go/src/github.com/skycoin/skywire`, installs `/usr/bin/skywire` and the upstream `skywire.service`. Every host. |
| `scripts/10-seed.sh` | Seed: port check, Redis, ufw, `/etc/skywire.conf`, `skywire autoconfig`, key backup, start. |
| `scripts/20-node.sh` | Node: installs the seed's `deployment-services.json`, `skywire autoconfig`, **refuses to start if the config fell back to prod**, start. |
| `scripts/30-verify.sh` | Live checks. On the seed: all 7 services running. On a node: dmsg transport + route ping to the seed. |
| `scripts/local-testnet.sh` | Seed + node as two real visors on one machine over loopback, no root. |
| `proof/` | Output of the runs below. |

## Deploy

```
# every host
sudo scripts/00-install.sh

# seed (192.243.100.192)
sudo scripts/10-seed.sh
scp /opt/skywire/deployment-services.json node:/tmp/

# each node
sudo scripts/20-node.sh /tmp/deployment-services.json
sudo scripts/30-verify.sh <SEED_PK>      # printed by 20-node.sh
```

## Keys

The seed's visor, dmsg discovery, setup node and transport setup keys exist
**only** in `/opt/skywire/skywire.json`. `10-seed.sh` copies it to
`/root/ness-skywire-seed-<date>.json` (mode 600). Copy that off the host. A
new seed visor or dmsg-discovery key means every node must be given the new
`deployment-services.json`. Re-running `autoconfig` keeps existing keys.

## Gotcha found while testing

`SKYDEPLOY` in `skywire.conf` is read by `skywire autoconfig`, which passes
it to config gen and writes the systemd drop-in
`/etc/systemd/system/skywire.service.d/skywire-deployment.conf`. A bare
`skywire cli config gen` ignores it in the file and **silently generates a
prod config**. Always use `autoconfig` (the scripts do), or export
`SKYDEPLOY`. `20-node.sh` greps the result and aborts on any `skycoin.com`
reference.

## What was tested, and how

All of this ran on the real binary built from the pinned commit, in a cloud
Linux container (`proof/`):

1. `config gen` from `seed/skywire.conf`: seven embedded services, transport
   port 8080, the Redis URL and the public address `192.243.100.192:8080` present.
2. `skywire autoconfig` with each `skywire.conf`. The seed wrote
   `deployment-services.json` + the drop-in. The node's config pointed only at
   the seed (one dmsg server, `192.243.100.192:8080`) with the seed as hypervisor,
   and had zero prod references.
3. `local-testnet.sh`: seed and node as two live visors. Node registered in
   the seed's dmsg discovery, dmsg transport established (seen from both
   sides), route ping through the seed's route finder + setup node succeeded.
4. `30-verify.sh` against those live visors: seed 8/8, node 3/3.

**Not tested:** the run on 192.243.100.192 itself, systemd start under a real
init (the container has no running systemd), Redis persistence, ufw, and
traffic across the public internet between separate hosts. Those can only be
checked on the real machines, and `30-verify.sh` is the tool for it.
