#!/bin/bash
# [ness-hub] pyuheprng + PrivatenessTools entropy container.
# Refuses to start if the entropy suite fails its own checks (RC4OK KAT,
# legacy backup vectors, 48/48 slots, seed binding, four negative controls).
set -euo pipefail

echo "=========================================="
echo " nessentropy — UHE-PRNG (GRC) + RC4OK (Emercoin)"
echo " PyUHEPRNG       ${PYUHEPRNG_REF:-?}"
echo " PrivatenessTools ${PRIVATENESSTOOLS_REF:-?}"
echo " Emercoin Core   ${EMERCOIN_HOST:-127.0.0.1}:${EMERCOIN_PORT:?EMERCOIN_PORT must be set (lib/ports.sh)} (cookie ${EMERCOIN_COOKIE_FILE:-/data/.cookie})"
echo "=========================================="

if ! python3 /app/privatenesstools/ness_entropy.py check; then
    echo "FATAL: entropy suite self-check failed; refusing to feed anything." >&2
    exit 1
fi

if [ "$#" -gt 0 ]; then
    exec "$@"
fi
exec python3 /usr/local/bin/entropy-feed.py
