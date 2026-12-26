# PrivateNess DOOM: FOSS multiplayer, two doors to one arena host
#
#   udp/2342  Chocolate Doom dedicated server, for native clients
#             (`ness.sh doom join`, `chocolate-doom -connect host:666`).
#             Compose publishes it on 666, the port the _doom._skywire SRV
#             record advertises.
#   tcp/8787  Browser lobby + WebSocket relay (Chocolate Doom in WebAssembly).
#
# Game data is Freedoom (BSD-3-Clause) from Debian's own `freedoom`
# 0.13.0-1 package (kept at snapshot.debian.org), whose freedoom1/2.wad match the CIDs anchored in
# doom-emernvs-records.txt byte for byte. The build checks their SHA-256 and
# fails if one byte differs: native clients and browser clients must
# play the exact same IWAD, and that IWAD must be the one on-chain.
# (Debian trixie installs 0.13.0-2: the same sizes but different bytes.)
# No id Software WAD is shipped.

# ------------------------------------------------------------------ relay
FROM golang:1.24-bookworm AS relay
WORKDIR /src
# gorilla/websocket is vendored (relay/vendor, checked against go.sum):
# the relay builds with no network.
ENV GOFLAGS=-mod=vendor GOPROXY=off
COPY relay/ ./
RUN go vet ./... \
 && go test -count=1 ./... \
 && CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/doom-relay .

# ------------------------------------------------------------------- wads
FROM golang:1.24-bookworm AS wads
# Canonical Freedoom 0.13.0-1 bytes (CIDv1 in doom-emernvs-records.txt):
#   freedoom1.wad bafybeigo53ye7ugvhmzsb6pfiezjtsjrrr7z33x4ck2deulhefrdi2rq6q
#   freedoom2.wad bafybeibrm7nyj62gbsshbxgvdgd263w5f5g4cmq66ja5e5kfcruhftf5ry
ARG FREEDOOM_DEB=https://snapshot.debian.org/file/72ad5f69c65f7013bfb82d7850e5e17539e1b0dd
ARG FREEDOOM_DEB_SHA256=130a110318a9136b0c4f8e681a347862feadaa620cf7380545220031ed4921d6
ARG FREEDOOM1_SHA256=5920dd3f11264075dd1488e57b2617c89da71a425491306718c181de3ecdc8cd
ARG FREEDOOM2_SHA256=5a9315fb7dedac6d11b42034d15b7f6828826b94c84c14078087fa4c97d88474
RUN curl -fsSL --retry 5 --retry-all-errors -o /tmp/freedoom.deb "$FREEDOOM_DEB" \
 && echo "$FREEDOOM_DEB_SHA256  /tmp/freedoom.deb" | sha256sum -c - \
 && dpkg-deb -x /tmp/freedoom.deb /tmp/x \
 && mkdir -p /out/games/doom /out/doc/freedoom \
 && cp /tmp/x/usr/share/games/doom/freedoom1.wad /tmp/x/usr/share/games/doom/freedoom2.wad /out/games/doom/ \
 && cp /tmp/x/usr/share/doc/freedoom/copyright /out/doc/freedoom/ \
 && printf '%s  %s\n' "$FREEDOOM1_SHA256" /out/games/doom/freedoom1.wad \
                       "$FREEDOOM2_SHA256" /out/games/doom/freedoom2.wad | sha256sum -c -

# ---------------------------------------------------------------- runtime
FROM debian:bookworm-slim

ARG DOOM_UID=6666
ARG DOOM_GID=6666
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends chocolate-doom \
 && rm -rf /var/lib/apt/lists/* \
 && test -x /usr/games/chocolate-server \
 && groupadd -g ${DOOM_GID} doom \
 && useradd -u ${DOOM_UID} -g doom -d /home/doom -m -s /usr/sbin/nologin doom

COPY --from=wads /out/ /usr/share/
COPY --from=relay /out/doom-relay /usr/local/bin/doom-relay
COPY public/ /srv/doom/public/
COPY entrypoint.sh /usr/local/bin/doom-entrypoint
COPY healthcheck.sh /usr/local/bin/doom-healthcheck
COPY COPYING-GPL-2.0.md LICENSES.md /usr/share/doc/privateness-doom/

# The browser client loads freedoom2.wad from the web root: link the
# package's file in rather than keep a second copy of 28 MB.
RUN chmod -R a+rX /srv/doom/public \
 && ln -s /usr/share/games/doom/freedoom2.wad /srv/doom/public/freedoom2.wad \
 && ln -s /usr/share/games/doom/freedoom1.wad /srv/doom/public/freedoom1.wad \
 && chmod 0755 /usr/local/bin/doom-entrypoint /usr/local/bin/doom-healthcheck

LABEL org.opencontainers.image.title="privateness-doom" \
      org.opencontainers.image.description="FOSS DOOM multiplayer: Chocolate Doom dedicated server + browser lobby/relay, Freedoom data" \
      org.opencontainers.image.licenses="GPL-2.0-or-later AND BSD-3-Clause AND MIT"

ENV HOST=0.0.0.0 \
    PORT=8787 \
    PUBLIC_DIR=/srv/doom/public \
    PUBLIC_ORIGIN=http://localhost:8787 \
    DOOM_UDP_PORT=2342

USER doom
WORKDIR /home/doom
EXPOSE 2342/udp 8787/tcp

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["/usr/local/bin/doom-healthcheck"]

STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/local/bin/doom-entrypoint"]
