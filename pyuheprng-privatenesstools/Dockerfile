# syntax=docker/dockerfile:1
# [ness-hub] pyuheprng + PrivatenessTools, with the nessentropy fix applied.
#
# Sources are pinned to the commits the fix was verified against. Bump a ref
# only after `ness_entropy.py check` passes on it (the build runs it and fails
# if it does not).
#
# Behind a TLS-intercepting proxy, pass its CA for the build only (it is not
# kept in any layer):  docker build --secret id=ca,src=/path/ca.crt .

FROM python:3.11-slim AS sources
ARG PYUHEPRNG_REF=9039965a29f505383a1eb3b9ce274c3a3375c718
ARG PRIVATENESSTOOLS_REF=66ded9e3069fdeb7824ecfe27ae97b68b177aa64
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN --mount=type=secret,id=ca,required=false \
    set -e; [ -f /run/secrets/ca ] && export GIT_SSL_CAINFO=/run/secrets/ca; \
    git clone https://github.com/NESS-Network/PyUHEPRNG.git /src/pyuheprng; \
    git -C /src/pyuheprng checkout --detach "$PYUHEPRNG_REF"; \
    git clone https://github.com/NESS-Network/PrivatenessTools.git /src/privatenesstools; \
    git -C /src/privatenesstools checkout --detach "$PRIVATENESSTOOLS_REF"; \
    rm -rf /src/pyuheprng/.git /src/privatenesstools/.git

FROM python:3.11-slim
ARG PYUHEPRNG_REF=9039965a29f505383a1eb3b9ce274c3a3375c718
ARG PRIVATENESSTOOLS_REF=66ded9e3069fdeb7824ecfe27ae97b68b177aa64
ENV PYUHEPRNG_REF=${PYUHEPRNG_REF} \
    PRIVATENESSTOOLS_REF=${PRIVATENESSTOOLS_REF} \
    PYTHONDONTWRITEBYTECODE=1 \
    EMERCOIN_HOST=127.0.0.1 \
    EMERCOIN_PORT=6662 \
    EMERCOIN_COOKIE_FILE=/data/.cookie \
    ENTROPY_INTERVAL=10 \
    ENTROPY_SEED_BYTES=64 \
    ENTROPY_ROUNDS=8 \
    ENTROPY_SINK=/dev/random \
    ENTROPY_STATUS_DIR=/tmp/nessentropy

COPY --from=sources /src/pyuheprng /app/pyuheprng
COPY --from=sources /src/privatenesstools /app/privatenesstools

# One vendored copy of nessentropy, placed in both repos (each must run alone).
COPY nessentropy/ /app/privatenesstools/nessentropy/
COPY nessentropy/ /app/pyuheprng/nessentropy/
COPY ness_entropy.py /app/privatenesstools/ness_entropy.py
COPY privatenesstools-entropy.patch /tmp/privatenesstools-entropy.patch

RUN --mount=type=secret,id=ca,required=false \
    set -e; [ -f /run/secrets/ca ] && export PIP_CERT=/run/secrets/ca; \
    apt-get update && apt-get install -y --no-install-recommends patch \
    && rm -rf /var/lib/apt/lists/*; \
    cd /app/privatenesstools && patch -p1 --forward < /tmp/privatenesstools-entropy.patch; \
    rm /tmp/privatenesstools-entropy.patch; \
    cp /app/privatenesstools/NessKeys/Prng.py /app/pyuheprng/lib/prng.py; \
    pip install --no-cache-dir -r /app/privatenesstools/requirements.txt; \
    python3 /app/privatenesstools/ness_entropy.py check; \
    cd /app/pyuheprng && python3 -c "import lib.prng as p; g = p.UhePrng(); assert len(g.string(64)) == 64"

COPY entropy-feed.py /usr/local/bin/entropy-feed.py
COPY healthcheck.sh /usr/local/bin/healthcheck.sh
COPY entrypoint.sh /entrypoint.sh

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD ["/usr/local/bin/healthcheck.sh"]

ENTRYPOINT ["/entrypoint.sh"]
