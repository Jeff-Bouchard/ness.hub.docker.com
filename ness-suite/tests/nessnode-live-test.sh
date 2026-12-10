#!/usr/bin/env bash
# ness-suite/tests/nessnode-live-test.sh — checks the NESS node path Skywire tab wallets use
# (nessnode.py) against a RUNNING NESS node, over real HTTP: who gets in, which endpoints pass,
# that the node's CSRF is handled on inject, and that nothing of a wallet ever passes.
#
#   1. a NESS node on 127.0.0.1:$PRIVATENESS_PORT_RPC (privateness/ness-node-setup.sh install + start)
#   2. bash tests/nessnode-live-test.sh            (starts nessnode.py's listener itself, twice:
#                                                   paired mode, then open mode, on a scratch state)
#
# As in mesh-live-test.sh, this script sends X-Skywire-Remote-PK itself: that is what the visor adds
# with --inject-pk, so this tests the suite's side of that contract, not the Skynet hop.
# The keys below are fixed test values, not anyone's key.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RPC="${PRIVATENESS_PORT_RPC:-46660}" PORT="${NESS_WALLET_MESH_PORT:-46604}"
STATE="$(mktemp -d)/mesh_peers.json"
G=02$(printf 'a%.0s' $(seq 64)) X=03$(printf 'b%.0s' $(seq 64))
GENESIS=24GJTLPMoz61sV4J4qg1n14x5qqDwXqyJJy
W="http://127.0.0.1:$PORT"
n=0; pass=0; t() { n=$((n+1)); if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "ok   $1"; else echo "FAIL $1: got [$2] want [$3]"; fi; }
code() { curl -s -o /dev/null -w %{http_code} "$@"; }
PID=""
listen() {   # $1 = mode
  [ -n "$PID" ] && kill "$PID" 2>/dev/null && wait "$PID" 2>/dev/null
  (cd "$HERE" && exec env MESH_STATE_PATH="$STATE" NESS_WALLET_MESH="$1" NESS_WALLET_MESH_PORT="$PORT" PRIVATENESS_PORT_RPC="$RPC" \
     python3 -c 'import nessnode, time, sys; sys.exit(0 if nessnode.start_listener() and not time.sleep(3600) else 1)') >/dev/null &
  PID=$!
  [ "$1" = off ] && { sleep 1; return 0; }
  local i; for i in $(seq 1 50); do curl -s -o /dev/null "$W/" && return 0; sleep 0.1; done
  echo "listener did not start"; exit 1
}
trap '[ -n "$PID" ] && kill "$PID" 2>/dev/null' EXIT

curl -fsS -m 5 "http://127.0.0.1:$RPC/api/v1/health" >/dev/null || { echo "no NESS node on 127.0.0.1:$RPC"; exit 1; }
# the test runs its own listener: a running suite already holds the port
curl -s -o /dev/null -m 2 "$W/" && { echo "127.0.0.1:$PORT is in use (a running NESS Suite?): stop it, or NESS_WALLET_MESH_PORT=<free port> bash $0"; exit 1; }
# a paired guest, as mesh.py writes it after an invite (single-use code redeemed)
(cd "$HERE" && MESH_STATE_PATH="$STATE" python3 -c "
import mesh; c = mesh.new_code('guest', 'test'); assert mesh.redeem(c['code'], '$G') == 'guest'")

listen paired
t "no injected key: refused"                      "$(code $W/api/v1/health)" 403
t "stranger key, paired mode: refused"            "$(code -H "X-Skywire-Remote-PK: $X" $W/api/v1/health)" 403
t "paired guest: health"                          "$(curl -s -H "X-Skywire-Remote-PK: $G" $W/api/v1/health | python3 -c 'import sys,json;d=json.load(sys.stdin);print(d["fiber"]["ticker"], d["fiber"]["coin_hours_ticker"])')" "NESS NCH"
t "burn factor and decimals are Privateness's"    "$(curl -s -H "X-Skywire-Remote-PK: $G" $W/api/v1/health | python3 -c 'import sys,json;u=json.load(sys.stdin)["user_verify_transaction"];print(u["burn_factor"], u["max_decimals"])')" "20 6"
t "outputs of the genesis address"                "$(code -H "X-Skywire-Remote-PK: $G" "$W/api/v1/outputs?addrs=$GENESIS")" 200
t "balance of the genesis address"                "$(curl -s -H "X-Skywire-Remote-PK: $G" "$W/api/v1/balance?addrs=$GENESIS" | python3 -c 'import sys,json;print("confirmed" in json.load(sys.stdin))')" True
t "csrf token for the wallet"                     "$(code -H "X-Skywire-Remote-PK: $G" $W/api/v1/csrf)" 200
t "wallets: not a wallet endpoint here"           "$(code -H "X-Skywire-Remote-PK: $G" $W/api/v1/wallets)" 405
t "wallet seed: blocked"                          "$(code -H "X-Skywire-Remote-PK: $G" "$W/api/v1/wallet/seed?id=x")" 405
t "network disconnect: blocked"                   "$(code -X POST -H "X-Skywire-Remote-PK: $G" $W/api/v1/network/connection/disconnect)" 405
t "storage: blocked"                              "$(code -H "X-Skywire-Remote-PK: $G" $W/api/v2/data)" 405
t "outside the API: not found"                    "$(code -H "X-Skywire-Remote-PK: $G" $W/gui/)" 404
t "inject GET: wrong method"                      "$(code -H "X-Skywire-Remote-PK: $G" $W/api/v1/injectTransaction)" 405
# a bad transaction reaches the node, passes its CSRF check (403 if not) and is refused by the node itself
INJ="$(curl -s -w ' %{http_code}' -X POST -H "X-Skywire-Remote-PK: $G" -H 'Content-Type: application/json' -d '{"rawtx":"00"}' $W/api/v1/injectTransaction)"
t "inject a malformed transaction: the node's 400" "${INJ##* }" 400
t "...for the transaction, not CSRF"              "$(echo "$INJ" | grep -ci csrf)" 0
t "verify an address (v2 POST)"                   "$(code -X POST -H "X-Skywire-Remote-PK: $G" -H 'Content-Type: application/json' -d "{\"address\":\"$GENESIS\"}" $W/api/v2/address/verify)" 200
t "body over 64 KiB: refused"                     "$(head -c 70000 /dev/zero | tr '\0' 'a' | curl -s -o /dev/null -w %{http_code} -X POST -H "X-Skywire-Remote-PK: $G" -H 'Content-Type: application/json' --data-binary @- $W/api/v1/injectTransaction)" 413

listen open
t "open mode: a stranger key reads the chain"     "$(code -H "X-Skywire-Remote-PK: $X" $W/api/v1/health)" 200
t "open mode: still no key, no entry"             "$(code $W/api/v1/health)" 403
t "open mode: still no wallet endpoint"           "$(code -H "X-Skywire-Remote-PK: $X" $W/api/v1/wallets)" 405

listen off
t "off: nothing listens"                          "$(code -H "X-Skywire-Remote-PK: $G" $W/api/v1/health)" 000

echo "$pass/$n passed"
[ "$pass" = "$n" ]
