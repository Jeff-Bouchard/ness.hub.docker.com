#!/bin/sh
# private.sh <settings.json>: applies private.jq before every start of Skywire, because its own updates
# write the settings anew. Without it Skywire does not start.
# Next to the settings may lie "ness-earn", written when the owner chose (./ness): the public account key that
# Skywire's rewards go to, or "no". No such file: nobody has been asked, and the private rules hold.
# And "ness-uptime": the port of the door to .dmsg addresses, for a machine with a licence (./ness licence).
set -eu
D="$(dirname "$0")"; C="$1"
[ -s "$C" ] || { echo "[skywire] no settings in $C" >&2; exit 1; }
stun="$(sed -n 's/^\([A-Za-z0-9.-]*\) \([0-9]*\)$/\1:\2/p' "$D/stun-emercoin.txt" | shuf -n 4 | jq -Rn '[inputs]')"
[ "$stun" != "[]" ] || { echo "[skywire] no STUN list" >&2; exit 1; }
E="$(dirname "$C")/ness-earn"; earn=""; keys="[]"
[ ! -s "$E" ] || earn="$(head -c 200 "$E" | tr -cd 'A-Za-z0-9')"
door="$(head -c 6 "$(dirname "$C")/ness-uptime" 2>/dev/null | tr -cd 0-9)"
case "$earn" in
  "") ;;
  no) l="$(jq -r '.local_path // ""' "$C")"; case "$l" in /*) rm -f "$l/reward.txt" "$l/node-info.json" ;; esac ;;
  *)  # who may read the survey: the reward service's own keys, as this Skywire brings them
      T="$(mktemp -d)"; ( cd "$T"; "$(command -v skywire || echo /opt/skywire/bin/skywire)" cli config gen -i -o "$T/c.json" ) >/dev/null 2>&1 || true
      keys="$(jq -c '.survey_whitelist // []' "$T/c.json" 2>/dev/null || true)"; rm -rf "${T:?}"
      [ -n "$keys" ] && [ "$keys" != "[]" ] || { keys="[]"; echo "[skywire] the reward service's keys are missing: private rules this time" >&2; } ;;
esac
( umask 077; jq --argjson stun "$stun" --arg earn "$earn" --argjson keys "$keys" --argjson door "${door:-0}" -f "$D/private.jq" "$C" > "$C.ness" )
[ -s "$C.ness" ] || exit 1
cat "$C.ness" > "$C"; rm -f "$C.ness"        # keeps the file's owner and rights
