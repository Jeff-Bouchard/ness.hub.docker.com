FROM alpine:latest AS downloader

ARG TARGETPLATFORM

RUN apk add --no-cache curl tar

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
    curl -fsSL "https://github.com/skycoin/skywire/releases/download/v1.3.31/skywire-v1.3.31-${ARCH}.tar.gz" -o skywire.tar.gz; \
    case "${ARCH}" in \
      linux-386)   SUM=229ec8e9edd9a25cc73e9b82f4f415bf2add9a66fb1b791166ba654cc6015904 ;; \
      linux-amd64) SUM=cfc8f538a475eda27946d8e1b88e758d7aec3f864b1ecf211d6da47afce8b41f ;; \
      linux-arm)   SUM=938363cf1a58e4bf086a2acf8c24de964005f9d76264f5a4b8acc06897b92ccb ;; \
      linux-arm64) SUM=95919212b0e102b276ce5335d76a6d281e1d404f97f7f2735c5cabf05e2882cc ;; \
      linux-armhf) SUM=26f9e6f8ab5fb9968bc5c207634b258df9b20492892d482bf5c685caa583c4d1 ;; \
    esac; \
    echo "${SUM}  skywire.tar.gz" | sha256sum -c -; \
    mkdir -p /opt/skywire; \
    tar -xzf skywire.tar.gz -C /opt/skywire; \
    # Flatten extracted directory so binaries like skywire-visor live directly under /opt/skywire
    if [ -d /opt/skywire/skywire-v1.3.31-${ARCH} ]; then \
      mv /opt/skywire/skywire-v1.3.31-${ARCH}/* /opt/skywire/; \
      rmdir /opt/skywire/skywire-v1.3.31-${ARCH}; \
    fi; \
    rm skywire.tar.gz

FROM alpine:latest

RUN apk add --no-cache ca-certificates jq

COPY --from=downloader /opt/skywire /opt/skywire
COPY entrypoint.sh /entrypoint.sh
COPY stun-emercoin.txt /stun-emercoin.txt
RUN chmod 755 /entrypoint.sh

ENV PATH="/opt/skywire:${PATH}"

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
