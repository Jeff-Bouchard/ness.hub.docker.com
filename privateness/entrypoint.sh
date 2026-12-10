#!/bin/bash
# Privateness (NESS) node in the hub's shared network. Same command line as the native unit
# (privateness/ness-node-setup.sh): 466xx ports from lib/ports.sh, API on loopback with the
# READ, STATUS and TXN sets only (no wallet, no seed: wallets sign in the browser).
set -e

: "${PRIVATENESS_PORT_RPC:?set by lib/ports.sh (docker-compose.yml)}"
: "${PRIVATENESS_PORT_P2P:?set by lib/ports.sh (docker-compose.yml)}"
# Privateness coin hour rules (fiber.toml): the node's API reads Skycoin's 10 / 3 decimals without them
export USER_BURN_FACTOR="${USER_BURN_FACTOR:-20}"
export USER_MAX_DECIMALS="${USER_MAX_DECIMALS:-6}"

echo "Privateness node: P2P ${PRIVATENESS_PORT_P2P}, API 127.0.0.1:${PRIVATENESS_PORT_RPC}, data /data"

exec privateness \
    -data-dir=/data \
    -port="${PRIVATENESS_PORT_P2P}" \
    -web-interface-addr=127.0.0.1 \
    -web-interface-port="${PRIVATENESS_PORT_RPC}" \
    -enable-api-sets=READ,STATUS,TXN \
    -enable-gui=false \
    -launch-browser=false \
    -disable-pex \
    -no-ping-log \
    -log-level=warn \
    "$@"
