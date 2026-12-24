# The Privateness (NESS) node: unmodified Skycoin (branch develop) at the commit in SKYCOIN_COMMIT, made
# the NESS node by ness.toml. Same commit, Go and build as the native install (ness-node-setup.sh).
FROM golang:1.27.5-bookworm AS builder

ARG TARGETOS
ARG TARGETARCH

WORKDIR /build
COPY SKYCOIN_COMMIT .
RUN c="$(tr -d '[:space:]' < SKYCOIN_COMMIT)" \
 && git init -q skycoin && cd skycoin && git remote add origin https://github.com/skycoin/skycoin \
 && git fetch -q --depth 1 origin "$c" && git -c advice.detachedHead=false checkout -q "$c"
# the release number the source itself names: one commit has no tags for Go to read it from
RUN cd skycoin && v="$(sed -n 's/^const ReleaseFallback = "\(.*\)"$/\1/p' src/util/buildinfo/buildinfo.go)" && test -n "$v" \
 && CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} GOTOOLCHAIN=local GOFLAGS=-mod=vendor go build -trimpath \
      -ldflags="-s -w -X github.com/skycoin/skycoin/cmd/skycoin/commands.Version=$v" -o /usr/local/bin/privateness .

FROM debian:bookworm-slim

# for the peer list (https)
COPY --from=builder /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=builder /usr/local/bin/privateness /usr/local/bin/privateness
COPY ness.toml /etc/ness-node/ness.toml
COPY chain-backup.sh /usr/local/lib/ness-node/chain-backup.sh
COPY entrypoint.sh /entrypoint.sh
# privateness-cli: the command people know (./privateness-cli status), now part of the one program
RUN printf '#!/bin/sh\nexport FIBER_TOML=/etc/ness-node/ness.toml\nexec privateness cli "$@"\n' > /usr/local/bin/privateness-cli \
 && chmod 755 /usr/local/bin/privateness-cli /usr/local/lib/ness-node/chain-backup.sh /entrypoint.sh \
 && privateness --help > /tmp/h 2>&1 && grep -qE '^ *daemon ' /tmp/h && grep -qE '^ *cli ' /tmp/h && rm /tmp/h \
 && useradd -m -u 1000 -s /bin/bash ness && mkdir -p /data && chown ness:ness /data

USER ness

# Ports come from lib/ports.sh at run time (PRIVATENESS_PORT_P2P, PRIVATENESS_PORT_RPC: 466xx), see entrypoint.sh

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD RPC_ADDR="http://127.0.0.1:${PRIVATENESS_PORT_RPC}" privateness-cli status || exit 1

VOLUME /data

ENTRYPOINT ["/entrypoint.sh"]
CMD []
