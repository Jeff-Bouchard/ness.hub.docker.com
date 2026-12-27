# NESS Network Guide de Démarrage Rapide - Version Québécoise

Mettez en place un nœud maille axé sur la confidentialité en quelques minutes, pas des heures.

**Dernière vérification**: 7 mars 2026  
**Version NESS**: v0.5.0  
**Responsable**: Jeff Bouchard (https://github.com/Jeff-Bouchard/)  
**Mise à jour**: 7 décembre 2026 — ports 466xx (plus aucun port par défaut), SoftEther retiré, une seule pile `docker-compose.yml`. Rédigée après la vérification du 7 mars : à revérifier.

---

## TL;DR (Résumé en 1 minute)

```bash
u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/get.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub ne répond pas. Vérifiez la connexion internet, puis collez la ligne à nouveau."') 2>/dev/null | bash
```

Une ligne, une question (Entrée = réparer tout ce qui manque à la machine). Elle finit par l'adresse de
la console : **http://127.0.0.1:46601/console** sur un poste avec écran ; sur un Pi sans écran, son
adresse locale (**http://<IP locale du Pi>:46601/console**, ou `http://rpi3b.local:46601/console`) avec
un code QR à scanner au téléphone. Vous avez déjà le hub ? `./deploy-ness.sh` fait la même chose. Voir la section Ports du README.

**Ce qui s'exécute** : LBRTYnet (tient le réseau partagé), Emercoin Core 0.8.6, l'entropie
UHE-PRNG + RC4OK (pyuheprng-privatenesstools) et la NESS Suite (le tronc).

Pas besoin de copier `.env.example` : les ports viennent de `lib/ports.sh` et les secrets RPC sont
générés une fois dans `.env` (mode 600, jamais dans git), que Docker Compose lit lui-même.

---

## Docker ou pas

- **Docker ou Podman en marche** : chaque image est construite sur cette machine (les images
  `nessnetwork/*` de Docker Hub sont vieilles ou absentes). Première fois : plusieurs minutes.
- **Raspberry Pi** : vérifiez `uname -m`.
  - `aarch64` : binaire officiel Emercoin 0.8.6, SHA-256 vérifié — quelques minutes.
  - `armv7l` (OS 32 bits) : Emercoin est compilé depuis la source — des heures sur un Pi 3B, et
    environ 1 Go de swap. Un Raspberry Pi OS 64 bits l'évite (le Pi 3B le supporte).
- **Pas de Docker** : `./deploy-ness.sh` passe en natif (`./ness-native.sh up`) : Emercoin officiel
  dans `~/.ness`, votre `~/.emercoin` habituel, l'entropie et la suite. Voir [doc/NATIVE.md](doc/NATIVE.md).

Tout le reste (niveaux, overlays Yggdrasil/I2P, DOOM, santé, journaux) : `./menu`.

---

## Ports (jamais de ports par défaut)

Un port par défaut est le premier qu'un scanner essaie et le premier qu'un autre programme occupe
déjà (5000 : Flask, AirPlay). Tous les ports du hub sont dans le bloc 466xx, définis à **un seul
endroit** : [`lib/ports.sh`](lib/ports.sh).

| Variable | Port | Lié à | Rôle |
|---|---|---|---|
| `SUITE_HTTP_PORT` | 46601 | 127.0.0.1 | NESS Suite web + `/console` |
| `SUITE_SMTP_PORT` | 46602 | 127.0.0.1 | Réception SMTP TempMail |
| `EMERCOIN_PORT_P2P` | 46661 | public | P2P Emercoin |
| `CHAIN_GATE_PORT` | 46663 | intérieur du hub | guichet : lit la chaîne pour tout le reste, jamais le portefeuille |
| `EMERCOIN_PORT_RPC` | 46662 | intérieur du hub | JSON-RPC Emercoin |
| `PRIVATENESS_PORT_RPC` | 46660 | 127.0.0.1 | JSON-RPC NESS |
| `SSH_GATEWAY_PORT` | 46622 | public | Passerelle EmerSSH |
| `DNS_PORT` | 46653 | 127.0.0.1, ou l'IP locale avec `--lan` | Résolveur DNS NVS (UDP + TCP) |
| `SKYWIRE_PORT` | 46680 | 127.0.0.1 | Interface du visor Skywire |
| `YGGDRASIL_PORT` | 46691 | 127.0.0.1 | Yggdrasil |
| `I2P_CONSOLE_PORT` | 46657 | 127.0.0.1 | Console I2P |
| `I2P_HTTP_PROXY` | 46644 | 127.0.0.1 | Proxy HTTP I2P |
| `DOOM_PORT` | 46666/udp | 127.0.0.1 | Serveur Chocolate Doom |
| `DOOM_WEB_PORT` | 46687 | 127.0.0.1 | Lobby DOOM |

Deux constantes de protocole restent fixes : **42424/udp** (découverte des pairs LBRTYnet) et
**25/tcp** (MX SMTP, seulement si vous le publiez).

Un ancien `.env` avec des ports par défaut est corrigé automatiquement vers les 466xx au prochain
`./deploy-ness.sh` ou `./menu` (copie : `.env.before-466xx`).

---

## Dépannage

### Quelque chose cloche : relancez
```bash
./deploy-ness.sh            # chaque lancement répare : mise à jour, paquets/services manquants (Entrée = tout), ports, conteneurs bloqués
./resolve_port_conflicts.sh # qui occupe quel port, ne tue rien
```
Un port tenu par un service systemd est libéré avec `systemctl stop` ; par un autre programme, le hub passe au prochain port 466xx libre.

### Le conteneur s'arrête ou redémarre
```bash
./e2e-test.sh                    # quel service, et ses 5 dernières lignes de journal
docker logs <nom-du-conteneur> --tail 100
```

### Espace disque
```bash
docker system df
docker volume rm emercoin-data   # ATTENTION : supprime la chaîne téléchargée
```

---

## Notes de sécurité

- Tous les services partagent le réseau de **lbrtynet** ; seuls P2P Emercoin, EmerSSH, DNS NVS et
  42424/udp sont publics, le reste est lié à 127.0.0.1.
- **RPC Emercoin** : `rpcauth` (hachage salé) seulement ; le mot de passe reste dans
  `.env`. Le fichier cookie sert au générateur d'entropie.
- **Console** : elle ne montre les états qu'à cette machine (pair loopback ou passerelle Docker,
  en-tête Host loopback, aucun en-tête de transfert).

---

## Prochaines étapes

1. **Menu** : `./menu`
2. **Console** : http://127.0.0.1:46601/console
3. **Documentation** : [SERVICES-FR.md](./doc/SERVICES-FR.md), [NATIVE.md](./doc/NATIVE.md),
   [CRYPTOGRAPHIC-SECURITY-FR.md](./doc/CRYPTOGRAPHIC-SECURITY-FR.md)

---

## Obtenir de l'Aide

- **Problèmes GitHub**: https://github.com/Jeff-Bouchard/ness.hub.docker.com/issues
- **Documentation Réseau NESS**: Voir le répertoire `./doc/`
- **Documentation Docker**: https://docs.docker.com/compose/reference/

---

## Arrêt

```bash
docker compose down              # données préservées
docker compose down -v           # supprime aussi les volumes (toutes les données)
./ness-native.sh stop            # mode natif
```

---

**Bon maillage!**

**Version du document**: 0.5.0-factchecked-fr-ca, mise à jour 466xx du 7 décembre 2026  
**Dernière mise à jour**: 7 décembre 2026  
**Vérifié par**: Jeff Bouchard (responsable NESS)
