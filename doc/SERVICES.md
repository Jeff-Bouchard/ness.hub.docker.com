# Services

[Français](SERVICES-FR.md)

What the hub runs, what each piece needs, and where its data lives. Ports: every number comes from
[`lib/ports.sh`](../lib/ports.sh) (466xx block, never stock ports); see the **Ports** table in
[README.md](../README.md).

## Containers (`docker-compose.yml`)

| Service | Starts after | Data (volume) | What it is |
|---|---|---|---|
| lbrtynet | — | `lbrtynet-conf`, `lbrtynet-cache` | LBRTYnet radio mesh; holds the shared network and every published port |
| emercoin-core | lbrtynet | `emercoin-data` | Emercoin node: EmerNVS, EmerDNS, RC4OK; everything else depends on it |
| pyuheprng-privatenesstools | emercoin-core | `nessentropy-status` (+ Emercoin data, read only) | entropy floor: UHE-PRNG + RC4OK into `/dev/random`, only while Emercoin answers; PrivatenessTools CLI |
| ness-suite | emercoin-core | `suite-data` | the NESS Suite and its console; the Skynet listeners for the console and for wallets |
| skywire | emercoin-core | `skywire-data` | Skywire visor |
| ssh-gateway | emercoin-core | `ssh-gateway-config` | EmerSSH: OpenSSH with public keys from EmerNVS (emcssh) |
| dns-reverse-proxy | emercoin-core | (Emercoin data, read only) | DNS for EmerDNS names, policy from NVS |
| privateness | emercoin-core, dns-reverse-proxy | `privateness-data` | the NESS node: API READ, STATUS, TXN on loopback (no wallet, no seed) |
| ness-link | privateness, ness-link-record | `ness-link-data` | joins the NESS node to other hubs over our own relays; sees the NESS peer port only; profile `link` or `full` |
| ness-link-record | emercoin-core | `ness-link-record` | reads the link's two lines of `dpo:PrivateNESS.Network`; profile `link` or `full` |
| ness-relay | lbrtynet | `ness-relay-data` | a relay for other hubs, only with `NESS_RELAY=on`; profile `relay` |
| yggdrasil | lbrtynet | `yggdrasil-data` | Yggdrasil; profile `overlay` or `full` |
| i2p-yggdrasil | yggdrasil | `i2p-data` | I2P over Yggdrasil only; profile `overlay` or `full` |
| doom | lbrtynet | — | Chocolate Doom server + WebAssembly client (Freedoom); profile `doom` or `full` |

`./deploy-ness.sh` (or `./menu`) starts them; `./e2e-test.sh` checks them against the real services.

## Native (no containers, `./ness-native.sh`)

| Piece | Runs as | Data |
|---|---|---|
| Emercoin, entropy feeder, NESS Suite | you | `~/.ness` (Emercoin data: `~/.emercoin`) |
| NESS node (`privateness/ness-node-setup.sh`) | `ness-node` (systemd) | `/var/lib/ness-node/chain` |
| NESS link (`ness-link/ness-link-setup.sh`), when the record or `.env` names a relay or a hub | `ness-link` (systemd) | `/var/lib/ness-link`, relay: `/var/lib/ness-relay` |
| Skywire | systemd (Skycoin's package) | `/opt/skywire` (config from `/etc/skywire.conf`) |
| Yggdrasil | systemd (Debian package) | `/etc/yggdrasil/yggdrasil.conf` |
| LBRTYnet (`lbrtynet/lbrtynet-setup.sh`) | systemd | `/opt/lbrty` |

`./deploy-ness.sh` installs and repairs all of them; see [NATIVE.md](NATIVE.md).

## What to back up

Your Emercoin wallet (`emercoin-data`, or `~/.emercoin`), the suite's data (`suite-data`, or
`~/.ness`), and the keys that make this node itself: Skywire (`skywire-data` or `/opt/skywire`),
Yggdrasil, SSH host keys. The NESS chain (`privateness-data`, `/var/lib/ness-node`) re-syncs on its own.
Never commit `.env`, `wallet.dat` or `mesh_peers.json`.

## Links

- [NESS-LINK.md](NESS-LINK.md) – the NESS link, our relays, the cut test
- [NETWORK-ARCHITECTURE.md](NETWORK-ARCHITECTURE.md) – protocol hopping
- [CRYPTOGRAPHIC-SECURITY.md](CRYPTOGRAPHIC-SECURITY.md) – the entropy floor
- [REPRODUCIBLE-BUILDS.md](REPRODUCIBLE-BUILDS.md) – binary equivalence
