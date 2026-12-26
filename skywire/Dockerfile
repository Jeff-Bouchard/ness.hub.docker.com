FROM alpine:latest AS downloader

ARG TARGETPLATFORM

RUN apk add --no-cache curl tar xz

WORKDIR /tmp

RUN set -e; \
    if [ -z "${TARGETPLATFORM}" ]; then \
      # Plain `docker build` path: infer ARCH from uname -m
      case "$(uname -m)" in \
        x86_64)  ARCH="linux-amd64" ;; \
        aarch64) ARCH="linux-arm64" ;; \
        armv7l|armv7) ARCH="linux-armhf" ;; \
        armv6l|armv6) ARCH="linux-arm" ;; \
        i386|i686)    ARCH="linux-386" ;; \
        *) echo "Unsupported build architecture: $(uname -m)" >&2; exit 1 ;; \
      esac; \
    else \
      # buildx / multi-arch path: trust TARGETPLATFORM from the builder
      case "${TARGETPLATFORM}" in \
        "linux/amd64")  ARCH="linux-amd64" ;; \
        "linux/arm64")  ARCH="linux-arm64" ;; \
        "linux/arm/v7") ARCH="linux-armhf" ;; \
        "linux/arm/v6") ARCH="linux-arm" ;; \
        "linux/386")    ARCH="linux-386" ;; \
        *) echo "Unsupported TARGETPLATFORM: ${TARGETPLATFORM}" >&2; exit 1 ;; \
      esac; \
    fi; \
    curl -fsSL "https://github.com/skycoin/skywire/releases/download/v1.3.143/skywire-v1.3.143-${ARCH}.tar.xz" -o skywire.tar.xz; \
    case "${ARCH}" in \
      linux-386)   SUM=2a332390bef7ee17fe60ebbf23abb0f26fa212c8bfa7631b41fcdf005876cf20 ;; \
      linux-amd64) SUM=de1b6d988170eefb6ccea2a6a616de44493294112047e6d20bc6a04392c24ae7 ;; \
      linux-arm)   SUM=348480ecafb5f5483729d3d9f21278f1ee62b4017c81ce0e793443f44fb5ea17 ;; \
      linux-arm64) SUM=244215f471ea784a9d957f8e0f359b95f4e86f5b21a45160e0fbf4658cfd4d1d ;; \
      linux-armhf) SUM=0b54c3401b9075a9e1c443efa4268e8525fb44ce84e353c52dc9021065d6eafa ;; \
    esac; \
    echo "${SUM}  skywire.tar.xz" | sha256sum -c -; \
    mkdir -p /opt/skywire; \
    tar -xJf skywire.tar.xz -C /opt/skywire; \
    # Flatten extracted directory so binaries like skywire-visor live directly under /opt/skywire
    if [ -d /opt/skywire/skywire-v1.3.143-${ARCH} ]; then \
      mv /opt/skywire/skywire-v1.3.143-${ARCH}/* /opt/skywire/; \
      rmdir /opt/skywire/skywire-v1.3.143-${ARCH}; \
    fi; \
    rm skywire.tar.xz

FROM alpine:latest

RUN apk add --no-cache ca-certificates jq coreutils

COPY --from=downloader /opt/skywire /opt/skywire
COPY entrypoint.sh /entrypoint.sh
COPY private.sh private.jq stun-emercoin.txt /ness/
RUN chmod 755 /entrypoint.sh

ENV PATH="/opt/skywire:${PATH}"

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
