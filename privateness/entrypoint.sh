#!/bin/bash
# Privateness (NESS) node in the hub's shared network. Same command line as the native unit
# (privateness/ness-node-setup.sh): 466xx ports from lib/ports.sh, API on loopback with the
# READ, STATUS and TXN sets only (no wallet, no seed: wallets sign in the browser).
set -e

: "${PRIVATENESS_PORT_RPC:?set by lib/ports.sh (docker-compose.yml)}"
: "${PRIVATENESS_PORT_P2P:?set by lib/ports.sh (docker-compose.yml)}"
# The NESS chain and its rules. Fixed here: with an empty FIBER_TOML the same program is a Skycoin node.
export FIBER_TOML=/etc/ness-node/ness.toml

/usr/local/lib/ness-node/chain-backup.sh /data

echo "Privateness node: P2P ${PRIVATENESS_PORT_P2P}, API 127.0.0.1:${PRIVATENESS_PORT_RPC}, data /data"

exec privateness daemon \
    --data-dir=/data \
    --port="${PRIVATENESS_PORT_P2P}" \
    --web-interface-addr=127.0.0.1 \
    --web-interface-port="${PRIVATENESS_PORT_RPC}" \
    --enable-api-sets=READ,STATUS,TXN \
    --enable-gui=false \
    --launch-browser=false \
    --disable-pex \
    --no-ping-log \
    --log-level=warn \
    "$@"
