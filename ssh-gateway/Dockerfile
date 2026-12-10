FROM docker.io/debian:12-slim

# --- Build dependencies ---
RUN apt-get update && apt-get install --yes --no-install-recommends \
    gcc make git \
    libcurl4-openssl-dev \
    libjansson-dev \
    openssh-server \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# --- Build emcssh from Emercoin's source, at a pinned commit ---
# (the hub used to carry it as a git submodule with no .gitmodules: a fresh clone had an empty
#  emcssh/ and this build failed)
ARG EMCSSH_COMMIT=c6a78efdb4af58961d07dc60eea67fb2d0ddd5ed
RUN git init -q /build/emcssh \
    && git -C /build/emcssh fetch -q --depth 1 https://github.com/emercoin/emcssh "$EMCSSH_COMMIT" \
    && git -C /build/emcssh -c advice.detachedHead=false checkout -q FETCH_HEAD \
    && test "$(git -C /build/emcssh rev-parse HEAD)" = "$EMCSSH_COMMIT" \
    && make -C /build/emcssh/source \
    && install -s -m 755 /build/emcssh/source/emcssh /usr/sbin/emcssh \
    && rm -rf /build

# Strip build deps, keep runtime libs
RUN apt-get purge --yes gcc make git libcurl4-openssl-dev libjansson-dev \
    && apt-get install --yes --no-install-recommends \
       libcurl4 libjansson4 \
    && apt-get autoremove --yes \
    && rm -rf /var/lib/apt/lists/*

# --- emcssh config ---
# emcurl points to emercoin-core on localhost (same network namespace, held by lbrtynet)
# RPC credentials injected at runtime via environment
RUN mkdir -p /etc/emercoin /etc/emercoin/emcssh.keys.d
COPY ssh-gateway/emcssh.conf /etc/emercoin/emcssh.conf
RUN chmod 600 /etc/emercoin/emcssh.conf

# --- sshd setup ---
RUN mkdir -p /var/run/sshd /root/.ssh \
    && chmod 700 /root/.ssh

COPY ssh-gateway/sshd_config /etc/ssh/sshd_config

# --- entrypoint ---
COPY ssh-gateway/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

EXPOSE 2222

ENTRYPOINT ["/entrypoint.sh"]
