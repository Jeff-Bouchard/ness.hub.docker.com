FROM docker.io/debian:12-slim

# --- Build dependencies ---
RUN apt-get update && apt-get install --yes --no-install-recommends \
    gcc libc6-dev make git \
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
    && sed -i 's|^  curl_easy_setopt(curl, CURLOPT_URL, g_emcurl);|&\n  curl_easy_setopt(curl, CURLOPT_UNIX_SOCKET_PATH, "/run/chain-gate/gate.sock");|' /build/emcssh/source/reqemc.c \
    && grep -q CURLOPT_UNIX_SOCKET_PATH /build/emcssh/source/reqemc.c \
    && make -C /build/emcssh/source \
    && install -s -m 755 /build/emcssh/source/emcssh /usr/sbin/emcssh \
    && rm -rf /build

# Strip build deps, keep runtime libs
RUN apt-get purge --yes gcc libc6-dev make git libcurl4-openssl-dev libjansson-dev \
    && apt-get install --yes --no-install-recommends \
       libcurl4 libjansson4 \
    && apt-get autoremove --yes \
    && rm -rf /var/lib/apt/lists/*

# --- emcssh config: no secret in it, Emercoin is asked through chain-gate's file ---
RUN mkdir -p /etc/emercoin /run/chain-gate
COPY ssh-gateway/emcssh.conf /etc/emercoin/emcssh.conf
RUN chmod 644 /etc/emercoin/emcssh.conf

# --- sshd setup: one user without rights. The config lives outside /etc/ssh, which is a volume (host key) ---
RUN rm -f /etc/ssh/ssh_host_* && useradd -m -s /bin/bash ness && passwd -d ness >/dev/null && usermod -p '*' ness
COPY ssh-gateway/sshd_config /usr/local/etc/sshd_config

# --- entrypoint ---
COPY ssh-gateway/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

EXPOSE 2222

ENTRYPOINT ["/entrypoint.sh"]
