# I2P sur Yggdrasil

[English](README.md)

i2pd, joignable seulement par le réseau Yggdrasil du hub. Il utilise l'adresse du conteneur `yggdrasil`, dont il partage
le réseau, et n'a besoin d'aucun droit. Sans pairs Yggdrasil (`YGGDRASIL_PEERS` dans `.env`) et sans IPv6 sur la
machine, il n'a personne à qui parler.

| | |
|---|---|
| Console | `http://localhost:46657` (par ce nom ; `127.0.0.1` est refusé) |
| Proxy HTTP | `127.0.0.1:46644` |
| Données | volume `i2p-data` |
