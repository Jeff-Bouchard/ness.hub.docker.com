# The containers: build, images, Docker Hub

[Français](DEPLOY-FR.md)

## On your machine

```bash
./deploy-ness.sh --docker     # builds every image here, starts them, tests them
./e2e-test.sh                 # checks the running stack against the real services
```

`./deploy-ness.sh` builds each image from this repository (one `docker-compose.yml`, one build context
per service): it never needs Docker Hub. Ports come from `lib/ports.sh` (466xx), so start the stack
through `./deploy-ness.sh` or `./menu`, not with a bare `docker compose`.

## The images

| Image | Build context |
|---|---|
| `nessnetwork/lbrtynet` | `lbrtynet/` |
| `nessnetwork/emercoin-core` | `emercoin-core/` |
| `nessnetwork/pyuheprng-privatenesstools` | `pyuheprng-privatenesstools/` |
| `nessnetwork/ness-suite` | `ness-suite/` |
| `nessnetwork/privateness` | `privateness/` |
| `nessnetwork/skywire` | `skywire/` |
| `nessnetwork/ssh-gateway` | `.` with `ssh-gateway/Dockerfile` |
| `nessnetwork/dns-reverse-proxy` | `dns-reverse-proxy/` |
| `nessnetwork/yggdrasil` | `yggdrasil/` |
| `nessnetwork/i2p-yggdrasil` | `i2p-yggdrasil/` |
| `nessnetwork/doom` | `doom/` |

One of them by hand: `docker build -t nessnetwork/emercoin-core ./emercoin-core`.

## Docker Hub (GitHub Actions)

`.github/workflows/build-push-multiarch.yml` builds every image above, one job per image, for
linux/amd64 and linux/arm64 (linux/arm/v7 on request: Actions › *Build images* › Run workflow). It
pushes to Docker Hub (`nessnetwork/<image>`) only when the repository has the `DOCKER_HUB_USERNAME`
and `DOCKER_HUB_TOKEN` secrets (a Docker Hub access token, Settings › Security); without them it is a
build check. Branch: `master`.
