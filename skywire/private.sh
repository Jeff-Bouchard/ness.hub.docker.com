#!/bin/sh
# private.sh <settings.json>: applies private.jq before every start of Skywire, because its own updates
# write the settings anew. Without it Skywire does not start.
set -eu
D="$(dirname "$0")"; C="$1"
[ -s "$C" ] || { echo "[skywire] no settings in $C" >&2; exit 1; }
stun="$(sed -n 's/^\([A-Za-z0-9.-]*\) \([0-9]*\)$/\1:\2/p' "$D/stun-emercoin.txt" | shuf -n 4 | jq -Rn '[inputs]')"
[ "$stun" != "[]" ] || { echo "[skywire] no STUN list" >&2; exit 1; }
( umask 077; jq --argjson stun "$stun" -f "$D/private.jq" "$C" > "$C.ness" )
[ -s "$C.ness" ] || exit 1
cat "$C.ness" > "$C"; rm -f "$C.ness"        # keeps the file's owner and rights
