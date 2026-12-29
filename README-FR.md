# Réseau Privateness — le hub NESS

Une commande déploie la pile Privateness sur un PC, un serveur ou un Raspberry Pi : Emercoin, le
plancher d'entropie, la NESS Suite, le nœud NESS, Skywire, Yggdrasil et LBRTYnet, en natif ou en conteneurs.

### Raspberry Pi : flasher, démarrer, se connecter

Téléchargez `ness-pi-<date>.img.xz` dans les [Releases](https://github.com/Jeff-Bouchard/ness.hub.docker.com/releases),
flashez-la avec Raspberry Pi Imager (réglez-y votre utilisateur, votre Wi-Fi et SSH), démarrez. La lumière verte
reste allumée quand NESS tourne. Connectez-vous par SSH et tapez `ness`, puis `p` : votre téléphone joint ce nœud
de partout par Skywire, sans rien installer. Voir [doc/PI-IMAGE.md](doc/PI-IMAGE.md).

### Installer : une ligne

[![Installer NESS, étape par étape](hand/film/install-fr.gif)](https://github.com/Jeff-Bouchard/ness.hub.docker.com/raw/master/hand/film/install-fr.mp4)

**Avec une voix qui vous le lit :** téléchargez le film et ouvrez-le, [en français](https://github.com/Jeff-Bouchard/ness.hub.docker.com/raw/master/hand/film/install-fr.mp4) ou [in English](https://github.com/Jeff-Bouchard/ness.hub.docker.com/raw/master/hand/film/install-en.mp4).

```bash
u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/get.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub ne répond pas. Vérifiez la connexion internet, puis collez la ligne à nouveau."') 2>/dev/null | bash
```

C'est tout. Elle demande votre mot de passe une fois, montre ce qu'elle veut installer et pose **une** question
(Entrée = oui, `?` = la liste technique). Ensuite une page s'ouvre avec un piano : huit touches, une par couche. Une touche devient jaune quand
sa couche est prouvée, et la dernière apporte le bouton **Ouvrir NESS**. Si quelque chose n'est pas comme il faut,
tout s'arrête là, la page le dit et donne la ligne qui répare. En français ou en anglais, selon votre ordinateur. Appuyez sur **Lire à voix haute** et la page parle.

La page montre seulement l'avancement. Elle ne reçoit aucun ordre, ne demande jamais de mot de passe, ne charge rien de
l'extérieur et n'existe que pour cet ordinateur. La première fois prend des heures : votre propre nœud Emercoin lit toute la chaîne avant qu'on bâtisse dessus.

### Sans écran : Raspberry Pi, serveur

La même ligne, par SSH. Tout est dit dans le terminal, en mots simples. Quand NESS n'a plus besoin de vous, il vous dit que
vous pouvez fermer la fenêtre et continue tout seul, même après une panne de courant. Ensuite, un seul mot ouvre votre NESS :

```bash
ness
```

<img src="hand/film/ness-fr.png" width="440" alt="L'écran ness, un exemple : NESS est en marche, les gains sont activés, 81 pour cent de la journée, et cinq lettres : p téléphone, c ordinateur, e gains, r réparer, q fermer">

Il montre si NESS tourne et ce que l'ordinateur gagne, et ouvre NESS sur votre téléphone ou votre propre ordinateur, chiffré.

**Gagner.** Sur un ordinateur qui est à vous, la ligne pose une question de plus : peut-il gagner des Skycoin en transportant
le réseau de Skywire ? Entrée veut dire non. Avant de dire oui, sachez ceci :

- Skywire paie par jour, pour au moins 18 heures allumé. Le montant change chaque jour et personne ne le promet
  ([les règles de Skywire](https://github.com/skycoin/skywire/blob/develop/rewards/mainnet_rules.md)).
- Le service de récompense de Skywire lit alors chaque heure les composants de cet ordinateur et son adresse internet, et cet
  ordinateur se relie aux machines d'inconnus. **Si quelqu'un ne doit pas vous trouver, dites non.** Sans un oui, rien de cela n'arrive.
- Il faut une clé publique, l'*Account xPub* d'un portefeuille Skycoin. Cette clé ne peut rien dépenser, et NESS n'en prend pas d'autre.
- Les machines louées et virtuelles ne sont pas payées. NESS le dit et ne pose pas la question.
- Tant qu'il gagne, le paquet de Skywire est mis à jour une fois par semaine, car les vieilles versions ne sont pas payées.

`ness`, puis `e`, change cela à tout moment.

**Debian :** 12 et 13, sur PC ou ARM 64 bits. Si vous avez donné un mot de passe root à Debian à l'installation, la ligne demande
d'abord celui-là, une fois : votre utilisateur peut ensuite installer des programmes avec son propre mot de passe.

**Windows :** installez [Git for Windows](https://git-scm.com/download/win) et collez la ligne dans Git Bash. Sans Docker,
Emercoin, la suite d'entropie et la NESS Suite marchent ; la radio, le réseau maillé, le DNS, la passerelle SSH et votre propre nœud NESS demandent
Docker, et la page le dit. Si Python manque, elle propose de l'installer.

Elle clone le hub (master) dans `~/ness.hub.docker.com` et lance `./deploy-ness.sh --hand` : Docker ou Podman s'il
tourne, sinon directement sur l'ordinateur ; votre propre ordinateur sans écran toujours directement, car c'est
ainsi seulement qu'il peut gagner. Pressé, sans attendre les preuves : la même ligne avec `| bash -s -- --all`.

Hub décompressé à la main (sous Windows, ou avec un outil qui perd les permissions Unix) ? Lancez-le
une fois avec `bash deploy-ness.sh` : il rend chaque script exécutable de nouveau, puis fait le reste.

Vous avez déjà le hub ? `./deploy-ness.sh` fait la même chose, et c'est aussi la réparation : relancez-le
dès que quelque chose cloche. Au quotidien : `./menu`. Votre propre nœud Emercoin est réutilisé s'il tourne. Voir [doc/NATIVE.md](doc/NATIVE.md).

### Le Data Poisoner dans votre navigateur : une ligne

```bash
u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/poisoner.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub ne répond pas. Vérifiez la connexion internet, puis collez la ligne à nouveau."') 2>/dev/null | bash
```

Sur l'ordinateur où vous utilisez Brave ou Chromium : Debian et apparentés, ou Windows dans Git Bash. Elle télécharge une version exacte du
[Data Poisoner](https://github.com/Jeff-Bouchard/privateness-data-poisoner) (PrivateNESS), vérifie chaque fichier et ouvre une page qui montre
quatre clics. Un navigateur ne laisse jamais un programme ajouter une extension tout seul : ces quatre-là restent donc à vous. Ensuite la page
regarde elle-même : elle charge une page neuve et compare ce que celle-ci voit avec le vrai ordinateur. Une fois tout de suite, et une fois
après la fermeture du navigateur. C'est seulement alors qu'elle dit qu'il est actif. S'il est inactif, elle dit **inactif**.

- Il ne cache pas votre adresse internet. Pour cela, utilisez les tunnels de NESS.
- Sous Linux, il dit « Windows » aux pages, alors que le navigateur dit « Linux » à chaque requête. Un site qui compare les deux le remarque.
- Dans de rares cas, un site peut encore trouver le vrai fuseau horaire et le processeur. Ne comptez pas que sur lui.
- Certains sites perdent les notifications et l'usage hors ligne, car leurs service workers sont refusés.
- Un site ne marche plus ? Cliquez sur l'icône PrivateNESS et mettez en pause.
- Gardez le dossier `NESS-Data-Poisoner` dans votre dossier personnel : le navigateur le lance de là. La même ligne le met à jour.
- Une ancienne copie dans le navigateur ? Retirez-la d'abord. La copie de cette ligne est celle qui est vérifiée, aussi après la fermeture
  et la réouverture du navigateur.

Firefox ne peut pas le porter, et la ligne n'a pas été essayée sur un Mac.

### Umbrel : votre propre magasin, sans l'accord de personne

Sur umbrelOS 2.1.1 ou plus récent : **App Store**, les trois points en haut, **App Stores Communautaires**, collez cette adresse et ajoutez-la :

```
https://github.com/Jeff-Bouchard/ness.hub.docker.com
```

Ouvrez le magasin **Privateness** et installez **NESS**. Rien à taper, rien n'est compilé chez vous : il télécharge des images
finies, chacune désignée par son empreinte. NESS ne s'ouvre que chiffré. Votre navigateur peut vous avertir une fois, car c'est votre propre
Umbrel qui a créé le certificat ; sans chiffrement, l'application montre une seule page qui mène à la page chiffrée, et rien d'autre.
Un umbrelOS plus ancien n'a pas de chiffrement à la maison et ne reçoit pas l'application. Voir [privateness-hub/](privateness-hub/README.md).

[English](README.md)

## Comportement de sécurité (profil expérimental)

Ce projet propose un profil où certains traitements cryptographiques **préfèrent bloquer** plutôt que de continuer si l’entropie semble insuffisante. C’est un choix de conception volontaire, destiné aux environnements qui acceptent de sacrifier de la disponibilité pour renforcer la gestion de l’aléa.

Sur des hôtes Linux correctement configurés, le service `pyuheprng` alimente `/dev/random` avec un mélange contrôlé de sources :

- **RC4OK depuis Emercoin Core** (aléa dérivé de la blockchain)
- **Bits matériels bruts** (entropie matérielle directe)
- **Protocole UHEP** (Universal Hardware Entropy Protocol)

Pour ce profil, la configuration GRUB désactive la confiance explicite dans `/dev/urandom` pour la cryptographie et privilégie `/dev/random`. Il s’agit d’une politique **plus conservatrice que la pratique Linux standard**, à évaluer selon vos besoins ; ce n’est pas un jugement global sur `/dev/urandom`.

Voir [CRYPTOGRAPHIC-SECURITY-FR.md](doc/CRYPTOGRAPHIC-SECURITY-FR.md) et [doc/SOURCES.md](doc/SOURCES.md) pour tous les détails et références externes.

## Équivalence binaire (objectif de conception)

L’équivalence binaire est traitée comme un **objectif important** pour les déploiements réellement décentralisés : chaque nœud devrait pouvoir vérifier qu’il exécute le même binaire que ses pairs.

Sans builds reproductibles et sans comparaison de hash, il devient plus difficile de :

- Vérifier l’intégrité des nœuds
- Détecter des binaires compromis ou modifiés
- Avoir confiance dans le comportement global du réseau

Voir [REPRODUCIBLE-BUILDS-FR.md](doc/REPRODUCIBLE-BUILDS-FR.md) pour les profils de build de référence et les idées de vérification.

### Principe de conception – Sun Tzu

> The art of war teaches us to rely not on the likelihood of the enemy's not coming,
> but on our own readiness to receive him; not on the chance of his not attacking,
> but rather on the fact that we have made our position unassailable.

Ce projet applique ce principe : on ne parie pas sur l’absence d’attaquant ; on construit une position opérationnelle difficile à attaquer, même quand l’adversaire sait que vous existez.

## Documentation

- **[NATIVE.md](doc/NATIVE.md)** – la pile native (sans conteneurs) : ce qui tourne, où, comment la réparer
- **[PI-IMAGE.md](doc/PI-IMAGE.md)** – l'image Raspberry Pi : flasher, démarrer, scanner, jumeler son téléphone
- **[DEPLOY-FR.md](doc/DEPLOY-FR.md)** – les conteneurs : construction, images, Docker Hub
- **[SERVICES-FR.md](doc/SERVICES-FR.md)** – chaque service, ses dépendances et ses ports
- **[CRYPTOGRAPHIC-SECURITY-FR.md](doc/CRYPTOGRAPHIC-SECURITY-FR.md)** – architecture d'entropie (UHE-PRNG, RC4OK), options du noyau
- **[REPRODUCIBLE-BUILDS-FR.md](doc/REPRODUCIBLE-BUILDS-FR.md)** – équivalence binaire, builds déterministes, vérification
- **[INCENTIVE-SECURITY-FR.md](doc/INCENTIVE-SECURITY-FR.md)** – paiements sans confiance à des nœuds hostiles, théorie des jeux
- **[NETWORK-ARCHITECTURE-FR.md](doc/NETWORK-ARCHITECTURE-FR.md)** – saut de protocoles, routage de type MPLS
- **[CONCEPT-FR.md](doc/CONCEPT-FR.md)** – notes conceptuelles perception/réalité
- **[SOURCES.md](doc/SOURCES.md)** – références externes
- Composants : [ness-suite](ness-suite/README.md), [pyuheprng-privatenesstools](pyuheprng-privatenesstools/README-FR.md),
  [lbrtynet](lbrtynet/README.md), [i2p-yggdrasil](i2p-yggdrasil/README-FR.md), [doom](doom/README.md),
  [skywire/testnet](skywire/testnet/README.md), [observationary](observationary/README.md),
  [onboarding](onboarding/README.md), [ageless](ageless/README.md), [changement du portefeuille Skywire](upstream/skywire/README.md)

## Concept Perception → Réalité

1. **EmerDNS + EmerNVS** (`dpo:PrivateNESS.Network`, `ness:dns-reverse-proxy-config`) sont les seules sources de vérité pour les identités, le bootstrap, la politique DNS et les URL de services. Tout ce qui n’est pas atteignable depuis ces enregistrements est traité comme non fiable par défaut.
2. **L’application DNS** est assurée par `dns-reverse-proxy` sur `127.0.0.1:53/udp`, qui utilise EmerDNS (127.0.0.1:5335) pour les TLD possédés et, en option, ne relaie les autres TLD que via des serveurs amont de confiance.
3. **Le "commutateur d’existence" clearnet** inverse ou restaure l’accès aux TLD non‑Emer ; OFF signifie que les noms inconnus sont NXDOMAIN / mis en trou noir et que le nœud ne perçoit qu’EmerDNS, ON ajoute des redirecteurs clearnet contrôlés.
4. **Graphe de transport** : WG‑in → Skywire → Yggdrasil → (i2pd optionnel en mode Ygg‑only) → WG/XRAY‑out → clearnet. Tout le trafic visor‑à‑visor reste sur Ygg ; i2p optionnel tourne strictement dans le mode Ygg‑only.
5. **Pipeline identité → config** : un orchestrateur externe lit les entrées Emercoin, dérive `wg.conf`, `xray config.json`, la config Skywire/Ygg, la politique DNS, et écrit tout cela dans chaque conteneur, qui ne contacte jamais directement une infrastructure non fiable.
6. **Les sorties Amnezia** sont les seules surfaces visibles clearnet. La nouvelle image `amnezia-exit` construit `amnezia-xray-core`, installe `amneziawg-tools` et attend `wg.conf` + `config.json` dérivés de ces identités EmerDNS.

## Le tronc : NESS Suite

[`ness-suite/`](ness-suite/README.md) est l'application principale (TempMail, Burn, Pay,
Storage, Wormhole, EmerSSH, Voice) et sa **Console**,
`http://127.0.0.1:${SUITE_HTTP_PORT:-46601}/console`, qui montre chaque sous-système du hub
sous sa couche OSI, observé et non supposé : LBRTYnet par son propre protocole UDP 42424,
Emercoin par son RPC, UHE-PRNG + RC4OK par le fichier d'état du générateur d'entropie,
DOOM par son relais. Ce qui manque est marqué **not found**. Option 16 du menu.

## Images

Les conteneurs que `./deploy-ness.sh` construit (un seul `docker-compose.yml`, un contexte de build
chacun). Tous partagent le réseau tenu par **lbrtynet**.

| Service | Contexte | Ce que c'est |
|---|---|---|
| lbrtynet | `lbrtynet/` | maillage radio LBRTYnet (sources de Rat) ; tient le réseau partagé et tous les ports publiés |
| emercoin-core | `emercoin-core/` | nœud Emercoin : EmerNVS, EmerDNS, RC4OK |
| pyuheprng-privatenesstools | `pyuheprng-privatenesstools/` | plancher d'entropie : UHE-PRNG (Gibson) + RC4OK dans `/dev/random`, seulement quand Emercoin répond ; CLI PrivatenessTools inclus |
| ness-suite | `ness-suite/` | la NESS Suite et sa console (le tronc, plus haut) |
| privateness | `privateness/` | le nœud NESS : Skycoin non modifié à un commit épinglé + `ness.toml`, API en boucle locale : lecture + injection |
| ness-link, ness-link-record, ness-relay | `ness-link/` | relie le nœud NESS de ce hub à d'autres hubs, même derrière une box, par nos propres relais (profils `link`, `relay`, `full`) ; voir [NESS-LINK.md](doc/NESS-LINK.md) |
| skywire | `skywire/` | visor Skywire de Skycoin |
| ssh-gateway | `.` (`ssh-gateway/Dockerfile`) | passerelle EmerSSH : emcssh (Emercoin, épinglé) + OpenSSH, clés publiques depuis NVS |
| dns-reverse-proxy | `dns-reverse-proxy/` | DNS pour les noms EmerDNS, politique depuis NVS |
| yggdrasil | `yggdrasil/` | Yggdrasil (profil `overlay` ou `full`) |
| i2p-yggdrasil | `i2p-yggdrasil/` | I2P routé par Yggdrasil seulement (profil `overlay` ou `full`) |
| doom | `doom/` | serveur Chocolate Doom + client WebAssembly, Freedoom (profil `doom` ou `full`) ; voir [doom/README.md](doom/README.md) |

Dans un conteneur, les petits scripts à la racine lancent les outils : `./emercoin-cli`, `./privateness-cli`,
`./skywire-cli`, `./yggdrasil-cli`, `./i2p-yggdrasil-shell`.

### Outils côté hôte (hors conteneurs)

- [observationary/](observationary/README.md) — NESS Observationary 1.1 et `ness.sh` 2.9
  (assistant de nœud). Options 14 et 15 du menu.
- [skywire/testnet/](skywire/testnet/README.md) — réseau Skywire privé, épinglé à `b6e3b2a`.
- [lbrtynet/lbrtynet-setup.sh](lbrtynet/README.md) — LBRTYnet sans conteneurs.
- `privateness/ness-node-setup.sh` — le nœud NESS sans conteneurs (plus bas).
- [onboarding/](onboarding/README.md) et [ageless/](ageless/README.md) — options 18 et 17 du menu.

## Couche par couche

`./assemble.sh` démarre le hub depuis le socle et prouve chaque couche avant de démarrer la suivante. Il s'arrête à la
première couche non prouvée, et à tout conteneur qui a plus de droits que sa courte liste. `./assemble.sh --check` ne
démarre rien. `./files.sh` donne les commandes de fichiers de PrivatenessTools : tout est scellé ici, noms compris.

## Ports

Chaque port ouvert par le hub est numéroté à **un seul endroit**, [`lib/ports.sh`](lib/ports.sh),
dans le bloc 466xx. Aucun port par défaut : un port par défaut est le premier qu'un scanner essaie
et le premier qu'un autre programme occupe déjà (5000 : Flask et AirPlay de macOS). Une valeur par
défaut dans `.env` est réécrite vers son numéro 466xx au prochain `./deploy-ness.sh` ou `./menu`
(copie : `.env.before-466xx`). Avant de démarrer les conteneurs, `./deploy-ness.sh` vérifie que
chaque port est libre et nomme qui l'occupe ; `./resolve_port_conflicts.sh` donne le même rapport.

| Variable | Port | Lié à | Rôle |
|---|---|---|---|
| `SUITE_HTTP_PORT` | 46601 | 127.0.0.1 | NESS Suite web + `/console` (mettez votre frontal HTTPS devant) |
| `SUITE_SMTP_PORT` | 46602 | 127.0.0.1 | Réception SMTP TempMail (sans domaine à vous dans `SUITE_MAIL_DOMAIN`, le courrier est éteint) |
| `EMERCOIN_PORT_P2P` | 46661 | public | P2P Emercoin (emercoind tourne avec `-port=` ce port) |
| `CHAIN_GATE_PORT` | 46663 | intérieur du hub | guichet : lit la chaîne pour tout le reste, jamais le portefeuille |
| `EMERCOIN_PORT_RPC` | 46662 | intérieur du hub | JSON-RPC Emercoin (`-rpcport=` ce port) |
| `PRIVATENESS_PORT_RPC` | 46660 | 127.0.0.1 | API du nœud NESS : READ, STATUS, TXN (chaîne + injection ; ni portefeuille ni graine) |
| `PRIVATENESS_PORT_P2P` | 46606 | sortant | P2P du nœud NESS (`-port=` ce port ; échange de pairs désactivé) |
| `NESS_RELAY_PORT` | 46670 (TCP + UDP) | public, seulement avec `NESS_RELAY=on` | relais où se rejoignent les hubs derrière une box |
| `NESS_LINK_PORT` | 46671/udp | public | lien NESS vers d'autres hubs (marche aussi sans port ouvert, par un relais) |
| `SUITE_MESH_PORT` | 46603 | 127.0.0.1, Skynet | la console par Skywire (propriétaire/invité par clé Skywire) |
| `NESS_WALLET_MESH_PORT` | 46604 | 127.0.0.1, Skynet | le nœud NESS pour les portefeuilles Skywire dans l'onglet (lecture + injection, `NESS_WALLET_MESH`) |
| `NESS_UPTIME_PORT` | 46608 | 127.0.0.1, Skywire, seulement avec une licence | le compte de présence ([uptime/](uptime/README.md)) ; répond aux autres licences |
| `SKYWIRE_DOOR_PORT` | 46609 | 127.0.0.1, seulement avec une licence | la porte de Skywire vers les adresses `.dmsg`, et vers rien d'autre |
| `SSH_GATEWAY_PORT` | 46622 | public | Passerelle EmerSSH (clé publique seulement) |
| `DNS_PORT` | 46653 | 127.0.0.1 | Résolveur DNS NVS (UDP + TCP) |
| `SKYWIRE_PORT` | 46680 | 127.0.0.1 | Interface du visor Skywire |
| `YGGDRASIL_PORT` | 46691 | 127.0.0.1 | Yggdrasil |
| `I2P_CONSOLE_PORT` | 46657 | 127.0.0.1 | Console I2P |
| `I2P_HTTP_PROXY` | 46644 | 127.0.0.1 | Proxy HTTP I2P |
| `DOOM_PORT` | 46666/udp | 127.0.0.1 | Serveur Chocolate Doom |
| `DOOM_WEB_PORT` | 46687 | 127.0.0.1 | Lobby DOOM + relais WebSocket |

Deux exceptions fixes, des constantes de protocole et non des choix : **42424/udp** (découverte
des pairs LBRTYnet : les pairs se trouvent dessus) et **25/tcp** (MX SMTP : les serveurs de courrier
ne frappent qu'au 25 ; la suite ne le lie que si vous le publiez). Dans le réseau partagé des
conteneurs, les démons amont gardent leurs ports internes ; seuls les numéros du hub sont visibles
sur l'hôte.

Tous les conteneurs partagent un seul réseau, tenu par **lbrtynet** (niveau 0, démarré en premier),
qui publie tous les ports ci-dessus. SoftEther ne fait plus partie de la stack.

**Une machine sans écran** (un Raspberry Pi, un serveur par SSH) : la console y reste aussi sur 127.0.0.1. Elle parle HTTP en
clair, et sur un réseau maison tout le monde pourrait lire. Tapez `ness` sur la machine : la console s'ouvre sur votre
téléphone (par Skywire) ou sur votre propre ordinateur (par le SSH que vous utilisez déjà), chiffrée dans les deux cas. Un
`SUITE_BIND=lan` d'une version précédente redevient loopback. `SUITE_BIND=<adresse privée>` reste possible pour une adresse
dans votre propre tunnel ou derrière votre frontal HTTPS ; jamais 0.0.0.0.

## Options de déploiement

```bash
./deploy-ness.sh            # tout faire : mise à jour, réparer la machine, déployer, tester, adresse (+ QR)
./menu                      # tout le reste : niveaux, overlays, DOOM, santé, journaux ([19] = tout faire)
./push.sh                   # (mainteneurs) envoie ce dossier sur le master de GitHub, vérifié
```

**Chaque lancement est une réparation** : relancez-le dès que quelque chose cloche. Il rend chaque script
exécutable, retire les fins de ligne Windows et libère chaque port : un reste d'ancien déploiement ou de la
pile native est arrêté, un service systemd est arrêté (`systemctl stop`), le conteneur d'un autre projet est
arrêté (`docker stop`). Avec des conteneurs, les services du hub installés directement sur la machine ne démarrent plus avec elle.
Sous Linux, `ness-containers.service` relance les conteneurs dans le bon ordre après un redémarrage. Docker Desktop (Windows, Mac) n'a
pas cette aide : si quelque chose manque après un redémarrage, relancez-le. Tout le reste garde son port et le hub passe au prochain port 466xx libre (écrit
dans `.env`), sans jamais tuer ce qu'il ne connaît pas. Les conteneurs d'anciens déploiements ou bloqués
(arrêtés, en mauvaise santé, qui redémarrent) sont supprimés et recréés, volumes conservés. Deux lancements
en même temps : le second attend.

**Il vérifie aussi la machine** : il liste chaque problème qu'il sait réparer et demande une fois : **Entrée répare tout**, `n` rien, ou les numéros (`1 3`) ; `--yes` répare tout sans demander. Il
installe les paquets système manquants (python3-venv, python3-pip, outils de compilation et en-têtes pour
les paquets Python sur ARM, libnanomsg-dev), reconstruit un venv Python sans pip, sort votre `emercoin.conf`
des ports par défaut (copie gardée), installe et démarre **Yggdrasil** (apt), **Skywire** (dépôt apt de
Skycoin, réglé sur les ports 466xx du hub dans `/etc/skywire.conf`), **LBRTYnet** (compilé depuis les
sources de Rat) et le **nœud NESS** (compilé depuis github.com/skycoin/skycoin à un commit épinglé,
`ness-node.service`, voir plus bas), installe Docker avec `--docker`, ajoute `random.trust_cpu=off random.trust_bootloader=off`
(au prochain redémarrage, copie gardée) et monte le swap sur un Pi 32 bits. Une réparation qui échoue
n'arrête pas les autres ; sudo demande votre mot de passe une fois. Lancez-le en tant que vous-même : la
pile native vit dans votre dossier (`~/.ness`) ; lancée avec sudo, elle vit sous `/root/.ness`.

**Le nœud NESS, et NESS dans le portefeuille de Skywire.** La pile native fait tourner un nœud Privateness
(`privateness/ness-node-setup.sh` : utilisateur `ness-node`, chaîne dans `/var/lib/ness-node/chain`, P2P 46606,
API sur 127.0.0.1:46660 avec les ensembles READ, STATUS et TXN seulement : ni portefeuille ni graine). C'est
Skycoin non modifié (`privateness/SKYCOIN_COMMIT`), rendu NESS par un seul fichier, `privateness/ness.toml` ; la
chaîne de l'ancien nœud 0.27.1 est copiée dans `data.db.before-develop` avant le premier démarrage. La suite
l'offre au portefeuille de Skywire dans l'onglet, dont les clés restent dans le navigateur (`ness-suite/nessnode.py`) :
le docteur publie `<clé de ce visor>:46604` sur le mesh, et seuls les points d'accès qu'un portefeuille utilise
passent (soldes, sorties, transactions, injection). Qui peut s'en servir : `NESS_WALLET_MESH=paired` (par défaut :
les clés Skywire que vous avez jumelées ou invitées), `open` (toute clé Skywire : un nœud NESS public) ou `off`,
dans `.env`. La carte *De partout* de la console affiche l'adresse à entrer dans le portefeuille. Le portefeuille
de Skywire liste Privateness une fois que Skycoin aura intégré le changement préparé pour lui (`upstream/skywire/`) ;
d'ici là, le nœud sert le hub seulement.

Dans un clone git, il se met d'abord au **master** de GitHub (avance rapide, seulement si vous n'y avez ni
modifications ni commits à vous ; sinon il dit quoi taper). Le hub vit sur master seulement.

`./deploy-ness.sh` construit chaque image sur cette machine (les images `nessnetwork/*` de Docker
Hub sont vieilles ou absentes) et démarre **lbrtynet** (tient le réseau), **emercoin-core**,
**pyuheprng-privatenesstools** (UHE-PRNG + RC4OK) et **ness-suite**. `./e2e-test.sh` vérifie ensuite
la stack en marche contre les vrais services. Un seul fichier compose : `docker-compose.yml` ; ses
ports viennent de `lib/ports.sh`, donc passez par ces scripts (un `docker compose` seul s'arrête et
le dit).

### Ordre de démarrage des services

1. **lbrtynet** (niveau 0, tient le réseau partagé et tous les ports publiés)
2. **emercoin-core** (attend lbrtynet ; healthcheck requis)
3. **pyuheprng-privatenesstools**, **ness-suite**, **skywire** (attendent emercoin-core)
4. **ssh-gateway**, **dns-reverse-proxy**, **privateness**
5. **yggdrasil**, **i2p-yggdrasil** (profil `overlay`/`full`), **doom** (profil `doom`/`full`)

## Vue d’ensemble de l’architecture réseau

Voir [NETWORK-ARCHITECTURE-FR.md](doc/NETWORK-ARCHITECTURE-FR.md) pour une description détaillée. À haut niveau, un flux typique peut ressembler à :

`Skywire (maillage de type MPLS) → Yggdrasil (IPv6) → I2P (garlic) → DNS blockchain`.

Quelques points de design :

- **Pas de routage IP dans le cœur** : Skywire utilise la commutation de labels MPLS dans le mesh.
- **Plusieurs couches de chiffrement** : chaque protocole apporte son propre chiffrement.
- **Sélection de chemin dynamique** : les routes peuvent changer par paquet.

L’objectif est d’**augmenter l’effort nécessaire** pour une analyse de trafic à grande échelle et pour un blocage simple, sans revendiquer une intraçabilité mathématiquement démontrée.

## Images sur Docker Hub

GitHub Actions (`.github/workflows/build-push-multiarch.yml`) construit les onze images ci-dessus pour
**linux/amd64** et **linux/arm64** (**linux/arm/v7** sur demande : Actions › *Build images* › Run workflow), et les pousse sur Docker Hub (`nessnetwork/*`) quand
le dépôt a les secrets `DOCKER_HUB_USERNAME` et `DOCKER_HUB_TOKEN` ; sans eux, il construit seulement.
`./deploy-ness.sh` n'a jamais besoin de Docker Hub : il construit sur la machine.
