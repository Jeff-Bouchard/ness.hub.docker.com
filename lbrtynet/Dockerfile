# LBRTYnet — weave mesh kernel + peerd blade
#
# Upstream: https://gitlab.com/FRXglobal/lbrtynet  (FReedom eXchange, BSD 2-Clause)
# Pinned:   master @ 67ba9fae17b156a329958d1b3e7b707fcfe597f2 (2026-05-01)
# Vendored: upstream/ (weave v0.7.2 mesh kernel + peerd blade), see UPSTREAM.md
#
# Runs weave in the foreground with the peerd blade loaded:
#   UDP 42424  peer discovery (ANNOUNCE / PEERS / DISCOVER)
#   nanomsg BUS is ipc:///tmp/lbrtynet.ipc inside the container (no TCP port)
#
# Multi-arch: builds natively on amd64, arm64 and armhf (Pi 3 class and up).

ARG DEBIAN_RELEASE=bookworm

# ------------------------------------------------------------------ build
FROM debian:${DEBIAN_RELEASE}-slim AS build

RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc libc6-dev make libnanomsg-dev \
 && rm -rf /var/lib/apt/lists/*

COPY upstream/ /src/lbrtynet/
WORKDIR /src/lbrtynet

# Rat's own makefiles: build and install targets
RUN make -C src/weave install \
 && make -C src/blades/peerd install \
 && test -x /usr/local/bin/weave \
 && test -f /opt/lbrty/blades/peerd.blade

# ---------------------------------------------------------------- runtime
FROM debian:${DEBIAN_RELEASE}-slim

ARG LBRTY_UID=4242
ARG LBRTY_GID=4242

RUN apt-get update \
 && apt-get install -y --no-install-recommends libnanomsg5 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd -g ${LBRTY_GID} frx \
 && useradd -u ${LBRTY_UID} -g frx -d /home/frx -m -s /usr/sbin/nologin frx \
 && install -d -o frx -g frx -m 0755 \
      /opt/lbrty /opt/lbrty/blades \
      /run/lbrty /var/log/lbrty /var/lib/lbrty \
      /etc/lbrtynet /home/frx/.lbrtynet

COPY --from=build /usr/local/bin/weave           /usr/local/bin/weave
COPY --from=build /opt/lbrty/blades/peerd.blade  /opt/lbrty/blades/peerd.blade
COPY --from=build /src/lbrtynet/LICENSE                      /usr/share/doc/lbrtynet/LICENSE
COPY --from=build /src/lbrtynet/VERSION                      /usr/share/doc/lbrtynet/VERSION
COPY healthcheck.sh /usr/local/bin/lbrtynet-healthcheck

RUN chmod 0755 /usr/local/bin/weave /usr/local/bin/lbrtynet-healthcheck


LABEL org.opencontainers.image.title="lbrtynet" \
      org.opencontainers.image.description="LBRTYnet weave mesh kernel + peerd blade" \
      org.opencontainers.image.source="https://gitlab.com/FRXglobal/lbrtynet" \
      org.opencontainers.image.revision="67ba9fae17b156a329958d1b3e7b707fcfe597f2" \
      org.opencontainers.image.version="0.7.2" \
      org.opencontainers.image.licenses="BSD-2-Clause" \
      org.opencontainers.image.vendor="FReedom eXchange (FRX)"

# Optional: advertise a manifest URL to nodes sending "LBRTY DISCOVER".
# Left empty, peerd stays silent on DISCOVER rather than point a
# bootstrapping node at a URL nobody serves.
ENV LBRTY_PEER_MANIFEST_URL=""

USER frx
WORKDIR /home/frx
EXPOSE 42424/udp

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["/usr/local/bin/lbrtynet-healthcheck"]

STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/local/bin/weave"]
CMD ["-v"]
