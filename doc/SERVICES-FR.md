# Services

[English](SERVICES.md)

Ce que le hub fait tourner, ce dont chaque morceau a besoin et où vivent ses données. Ports : chaque
numéro vient de [`lib/ports.sh`](../lib/ports.sh) (bloc 466xx, jamais de ports par défaut) ; voir le
tableau **Ports** dans [README-FR.md](../README-FR.md).

## Conteneurs (`docker-compose.yml`)

| Service | Démarre après | Données (volume) | Ce que c'est |
|---|---|---|---|
| lbrtynet | — | `lbrtynet-conf`, `lbrtynet-cache` | maillage radio LBRTYnet ; tient le réseau partagé et tous les ports publiés |
| emercoin-core | lbrtynet | `emercoin-data` | nœud Emercoin : EmerNVS, EmerDNS, RC4OK ; tout le reste en dépend |
| pyuheprng-privatenesstools | emercoin-core | `nessentropy-status` (+ données Emercoin, en lecture) | plancher d'entropie : UHE-PRNG + RC4OK dans `/dev/random`, seulement quand Emercoin répond ; CLI PrivatenessTools |
| ness-suite | emercoin-core | `suite-data` | la NESS Suite et sa console ; les écouteurs Skynet de la console et des portefeuilles |
| skywire | emercoin-core | `skywire-data` | visor Skywire |
| ssh-gateway | emercoin-core | `ssh-gateway-config` | EmerSSH : OpenSSH avec les clés publiques d'EmerNVS (emcssh) |
| dns-reverse-proxy | emercoin-core | (données Emercoin, en lecture) | DNS pour les noms EmerDNS, politique depuis NVS |
| privateness | emercoin-core, dns-reverse-proxy | `privateness-data` | le nœud NESS : API READ, STATUS, TXN en boucle locale (ni portefeuille ni graine) |
| yggdrasil | lbrtynet | `yggdrasil-data` | Yggdrasil ; profil `overlay` ou `full` |
| i2p-yggdrasil | yggdrasil | `i2p-data` | I2P par Yggdrasil seulement ; profil `overlay` ou `full` |
| doom | lbrtynet | — | serveur Chocolate Doom + client WebAssembly (Freedoom) ; profil `doom` ou `full` |

`./deploy-ness.sh` (ou `./menu`) les démarre ; `./e2e-test.sh` les vérifie contre les vrais services.

## En natif (sans conteneurs, `./ness-native.sh`)

| Morceau | Tourne comme | Données |
|---|---|---|
| Emercoin, alimentation d'entropie, NESS Suite | vous | `~/.ness` (données Emercoin : `~/.emercoin`) |
| Nœud NESS (`privateness/ness-node-setup.sh`) | `ness-node` (systemd) | `/var/lib/ness-node/chain` |
| Skywire | systemd (paquet de Skycoin) | `/opt/skywire` (config depuis `/etc/skywire.conf`) |
| Yggdrasil | systemd (paquet Debian) | `/etc/yggdrasil/yggdrasil.conf` |
| LBRTYnet (`lbrtynet/lbrtynet-setup.sh`) | systemd | `/opt/lbrty` |

`./deploy-ness.sh` les installe et les répare tous ; voir [NATIVE.md](NATIVE.md).

## Quoi sauvegarder

Votre portefeuille Emercoin (`emercoin-data`, ou `~/.emercoin`), les données de la suite
(`suite-data`, ou `~/.ness`), et les clés qui font ce nœud : Skywire (`skywire-data` ou `/opt/skywire`),
Yggdrasil, clés d'hôte SSH. La chaîne NESS (`privateness-data`, `/var/lib/ness-node`) se resynchronise
seule. Ne commitez jamais `.env`, `wallet.dat` ni `mesh_peers.json`.

## Liens

- [NETWORK-ARCHITECTURE-FR.md](NETWORK-ARCHITECTURE-FR.md) – saut de protocoles
- [CRYPTOGRAPHIC-SECURITY-FR.md](CRYPTOGRAPHIC-SECURITY-FR.md) – le plancher d'entropie
- [REPRODUCIBLE-BUILDS-FR.md](REPRODUCIBLE-BUILDS-FR.md) – équivalence binaire
