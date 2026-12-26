# I2P over Yggdrasil

[Français](README-FR.md)

i2pd, reachable only over the hub's Yggdrasil network. It uses the Yggdrasil address of the `yggdrasil` container, with
which it shares the network, and needs no rights of its own. Without Yggdrasil peers (`YGGDRASIL_PEERS` in `.env`) and
IPv6 on the machine it has nobody to talk to.

| | |
|---|---|
| Console | `http://localhost:46657` (by that name; `127.0.0.1` is refused) |
| HTTP proxy | `127.0.0.1:46644` |
| Data | volume `i2p-data` |

An `i2p-data` volume from an earlier version belongs to another user. If the container cannot write to it, remove the
volume: the router then makes itself a new identity.
