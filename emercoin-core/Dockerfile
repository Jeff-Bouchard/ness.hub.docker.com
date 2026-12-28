# syntax=docker/dockerfile:1
# Emercoin Core 0.8.6 — release v0.8.6emc (commit 815248e3), one Dockerfile for every machine.
# Docker picks the path from the target architecture (TARGETARCH):
#   amd64, arm64  official release binaries from github.com/emercoin/emercoin/releases/tag/v0.8.6emc,
#                 checked against the release's SHA256SUMS (hashes pinned below). Minutes.
#   arm (32-bit)  no official binary exists, so the SAME release commit is built from source, the
#                 way upstream documents it (doc/build-unix.md), with Berkeley DB 4.8 as upstream's
#                 contrib/install_db4.sh builds it (SHA-256 pinned). Slow: on a Raspberry Pi 3B
#                 count hours and give it 1 GB of swap. A 64-bit OS on the same Pi uses the
#                 official arm64 binary instead.
# Behind a TLS-intercepting proxy, pass its CA for the build only: --secret id=ca,src=/path/ca.crt
ARG DEBIAN_RELEASE=bookworm
ARG TARGETARCH
ARG EMERCOIN_VERSION=0.8.6
ARG EMERCOIN_REF=815248e3615e55927b3e10e718b4d3f81fe0789b

# ── official release binaries (amd64, arm64) ────────────────────────────────
FROM debian:${DEBIAN_RELEASE}-slim AS official
ARG TARGETARCH
ARG EMERCOIN_VERSION
ARG SHA256_AMD64=7892817e1fae6c720155c3d4327899fa349ac51224fc239e819798d1b8f7d351
ARG SHA256_ARM64=ff133c0e28a94deeb469411c82de3d32f2dee425ee1b0182b3ec996fa354b224
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*
RUN --mount=type=secret,id=ca,required=false \
    set -eu; \
    [ -s /run/secrets/ca ] && export CURL_CA_BUNDLE=/run/secrets/ca; \
    case "${TARGETARCH:-amd64}" in \
      amd64) A=x86_64;  H="$SHA256_AMD64" ;; \
      arm64) A=aarch64; H="$SHA256_ARM64" ;; \
      *) echo "no official binary for ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    T="emercoin-${EMERCOIN_VERSION}-${A}-linux-gnu.tar.gz"; \
    curl -fsSL --retry 3 -o "/tmp/$T" \
      "https://github.com/emercoin/emercoin/releases/download/v${EMERCOIN_VERSION}emc/$T"; \
    echo "$H  /tmp/$T" | sha256sum -c -; \
    mkdir -p /opt/emercoin; \
    tar xzf "/tmp/$T" -C /opt/emercoin --strip-components=1; \
    /opt/emercoin/bin/emercoind -version | head -1 | grep -q "v${EMERCOIN_VERSION}"
FROM official AS emc-amd64
FROM official AS emc-arm64

# ── 32-bit ARM: the same release commit, from source ────────────────────────
FROM debian:${DEBIAN_RELEASE}-slim AS emc-arm
ARG EMERCOIN_REF
ARG EMERCOIN_VERSION
# 1 compile job by default: each C++ job can take ~600 MB; a Pi 3B has 1 GB.
ARG MAKE_JOBS=1
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential libtool autotools-dev automake pkg-config bsdmainutils python3 \
      libssl-dev libevent-dev libboost-system-dev libboost-filesystem-dev \
      libboost-chrono-dev libboost-thread-dev \
      git ca-certificates wget \
 && rm -rf /var/lib/apt/lists/*
RUN --mount=type=secret,id=ca,required=false \
    set -e; if [ -f /run/secrets/ca ]; then export GIT_SSL_CAINFO=/run/secrets/ca; fi; \
    git clone https://github.com/emercoin/emercoin.git /src/emercoin; \
    git -C /src/emercoin checkout --detach "$EMERCOIN_REF"
WORKDIR /src/emercoin
ARG BDB_HASH=12edc0df75bf9abd7f82f821795bcee50f42cb2e5f76a6a281b85732798364ef
ARG CLANG_PATCH_HASH=7a9a47b03fd5fb93a16ef42235fa9512db9b0829cfc3bdf90edd3ec1f44d637c
RUN --mount=type=secret,id=ca,required=false \
    set -e; if [ -f /run/secrets/ca ]; then printf 'ca_certificate = /run/secrets/ca\n' > /tmp/wgetrc; export WGETRC=/tmp/wgetrc; fi; \
    mkdir -p /opt/db4 && cd /opt/db4; \
    wget -q -O db-4.8.30.NC.tar.gz https://download.oracle.com/berkeley-db/db-4.8.30.NC.tar.gz; \
    echo "${BDB_HASH}  db-4.8.30.NC.tar.gz" | sha256sum -c; \
    tar -xzf db-4.8.30.NC.tar.gz; cd db-4.8.30.NC; \
    wget -q -O clang.patch https://gist.githubusercontent.com/LnL7/5153b251fd525fe15de69b67e63a6075/raw/7778e9364679093a32dec2908656738e16b6bdcb/clang.patch; \
    echo "${CLANG_PATCH_HASH}  clang.patch" | sha256sum -c; \
    patch -p2 < clang.patch; \
    cp /usr/share/misc/config.guess /usr/share/misc/config.sub dist/; \
    cd build_unix; \
    ../dist/configure --enable-cxx --disable-shared --disable-replication --with-pic --prefix=/opt/db4 >/dev/null; \
    make -j"$MAKE_JOBS" >/dev/null; make install >/dev/null; \
    test -f /opt/db4/lib/libdb_cxx-4.8.a
RUN ./autogen.sh \
 && ./configure --prefix=/opt/emercoin \
      BDB_LIBS="-L/opt/db4/lib -ldb_cxx-4.8" BDB_CFLAGS="-I/opt/db4/include" \
      --without-gui --disable-tests --disable-bench --without-miniupnpc --disable-zmq \
 && make -j"$MAKE_JOBS" \
 && make install-strip \
 && /opt/emercoin/bin/emercoind -version | head -1 | grep -q "v${EMERCOIN_VERSION}"

FROM emc-${TARGETARCH} AS emc

# ── runtime ─────────────────────────────────────────────────────────────────
FROM debian:${DEBIAN_RELEASE}-slim
ARG TARGETARCH
ARG EMERCOIN_VERSION
ARG EMERCOIN_REF
# The official binaries need only glibc; the source build links boost/libevent/openssl.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && if [ "$TARGETARCH" = arm ]; then apt-get install -y --no-install-recommends \
      libssl3 libevent-2.1-7 libevent-pthreads-2.1-7 \
      libboost-system1.74.0 libboost-filesystem1.74.0 libboost-chrono1.74.0 libboost-thread1.74.0; fi \
 && rm -rf /var/lib/apt/lists/*
COPY --from=emc /opt/emercoin/bin/emercoind /opt/emercoin/bin/emercoin-cli /usr/local/bin/
RUN emercoind -version | head -1 | grep -q "v${EMERCOIN_VERSION}"

LABEL org.opencontainers.image.title="emercoin-core" \
      org.opencontainers.image.version="${EMERCOIN_VERSION}" \
      org.opencontainers.image.revision="${EMERCOIN_REF}" \
      org.opencontainers.image.source="https://github.com/emercoin/emercoin" \
      org.opencontainers.image.licenses="MIT"

ENV EMERCOIN_DATA=/data
VOLUME ["/data"]
EXPOSE 6661 6662

# Healthy = the RPC answers (cookie auth from the data dir), not just "pid 1 exists".
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD ["emercoin-cli", "-datadir=/data", "getblockcount"]

# keep.sh: what a power cut would do to the names and the chain, then emercoind -datadir=/data
COPY --chmod=755 keep.sh /usr/local/bin/keep.sh
ENTRYPOINT ["/usr/local/bin/keep.sh", "run"]
