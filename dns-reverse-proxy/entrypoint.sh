#!/bin/sh
# DNS for this machine: the zones of the record ness:dns-reverse-proxy-config are answered by our own
# Emercoin node (EmerDNS), everything else goes to the record's default server, over TLS only.
# The record is data: only "-route .zone=127.0.0.1:…" and "-default address:port" are read from it.
set -eu
GATE="http://127.0.0.1:${CHAIN_GATE_PORT:?set by lib/ports.sh}/"
EMERDNS="127.0.0.1:${EMERDNS_PORT:?set by lib/ports.sh}"
LISTEN=":${DNS_PORT:?set by lib/ports.sh}"
KEY="${DNS_NVS_KEY:-ness:dns-reverse-proxy-config}"

record() {
  curl -s --max-time 20 -H 'Content-Type: application/json' \
    -d "$(jq -cn --arg k "$KEY" '{method:"name_show",params:[$k],id:1}')" "$GATE" | jq -r '.result.value // empty' 2>/dev/null || true
}

args_of() {   # the record's text on stdin -> safe arguments, one per line
  sed 's/^DAEMON_ARGS="//; s/"$//; s/\\$//' | tr -s ' \t\r\n' '\n' | awk -v emer="$EMERDNS" -v clear="${DNS_DEFAULT:-}" '
    prev == "-route" && match($0, /^\.[a-z0-9.-]+=127\.0\.0\.1:[0-9]+$/) { split($0, r, "="); print "-route"; print r[1] "=" emer; zones++ }
    prev == "-default" && match($0, /^([0-9]+\.){3}[0-9]+:[0-9]+$/) && clear == "" { split($0, d, ":"); print "-default"; print "tls://" d[1] ":853" }
    { prev = $0 }
    END { if (clear != "" && clear != "none") { print "-default"; print clear } exit !zones }'
}

case "${DNS_DEFAULT:-}" in ''|none|tls://*:*) ;; *) echo "[dns] DNS_DEFAULT must be tls://address:853 or none: ordinary names are never asked in clear" >&2; exit 1 ;; esac

said=""
while :; do
  if ARGS="$(record | args_of)"; then break; fi
  [ -n "$said" ] || { echo "[dns] waiting for $KEY from our Emercoin node (a new node reads the chain first)"; said=1; }
  sleep 15
done
# shellcheck disable=SC2086  # every word was checked above
set -- $ARGS
echo "[dns] on $LISTEN: $*"
exec dns-reverse-proxy -address "$LISTEN" "$@"
