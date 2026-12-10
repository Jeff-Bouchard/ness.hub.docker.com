#!/usr/bin/env bash
# Who holds the hub's ports right now. Reads the numbers from lib/ports.sh (466xx, never stock)
# and reports; it never kills anything. ./deploy-ness.sh runs the same check before compose.
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HUB/lib/ports.sh"
ness_ports_load "$HUB" || exit 1
busy=0
while IFS= read -r line; do
  [ -n "$line" ] || continue
  var="${line%%=*}"; p="${!var}"
  if out="$(ness_port_holder "$p")"; then busy=1; printf '%-22s %-6s in use:\n' "$var" "$p"; printf '      %s\n' "$out"
  else printf '%-22s %-6s free\n' "$var" "$p"; fi
done <<< "$NESS_PORT_DEFAULTS"
if out="$(ness_port_holder 42424)"; then busy=1; echo "LBRTY (udp)            42424  in use:"; printf '      %s\n' "$out"; else echo "LBRTY (udp)            42424  free"; fi
exit "$busy"
