# Les conteneurs : construction, images, Docker Hub

[English](DEPLOY.md)

## Sur votre machine

```bash
./deploy-ness.sh --docker     # construit chaque image ici, les démarre, les teste
./e2e-test.sh                 # vérifie la pile en marche contre les vrais services
```

`./deploy-ness.sh` construit chaque image depuis ce dépôt (un seul `docker-compose.yml`, un contexte de
build par service) : il n'a jamais besoin de Docker Hub. Les ports viennent de `lib/ports.sh` (466xx),
donc démarrez la pile par `./deploy-ness.sh` ou `./menu`, pas par un `docker compose` seul.

## Les images

| Image | Contexte de build |
|---|---|
| `nessnetwork/lbrtynet` | `lbrtynet/` |
| `nessnetwork/emercoin-core` | `emercoin-core/` |
| `nessnetwork/pyuheprng-privatenesstools` | `pyuheprng-privatenesstools/` |
| `nessnetwork/ness-suite` | `ness-suite/` |
| `nessnetwork/privateness` | `privateness/` |
| `nessnetwork/skywire` | `skywire/` |
| `nessnetwork/ssh-gateway` | `.` avec `ssh-gateway/Dockerfile` |
| `nessnetwork/dns-reverse-proxy` | `dns-reverse-proxy/` |
| `nessnetwork/yggdrasil` | `yggdrasil/` |
| `nessnetwork/i2p-yggdrasil` | `i2p-yggdrasil/` |
| `nessnetwork/doom` | `doom/` |

Une seule à la main : `docker build -t nessnetwork/emercoin-core ./emercoin-core`.

## Docker Hub (GitHub Actions)

`.github/workflows/build-push-multiarch.yml` construit chaque image ci-dessus, une tâche par image,
pour linux/amd64 et linux/arm64 (linux/arm/v7 sur demande : Actions › *Build images* › Run workflow).
Il pousse sur Docker Hub (`nessnetwork/<image>`) seulement quand le dépôt a les secrets
`DOCKER_HUB_USERNAME` et `DOCKER_HUB_TOKEN` (un jeton d'accès Docker Hub, Settings › Security) ;
sans eux, c'est une vérification de build. Branche : `master`.
