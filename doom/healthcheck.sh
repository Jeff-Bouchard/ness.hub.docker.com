#!/usr/bin/env bash
# PrivateNess DOOM healthcheck — observation only.
# Healthy when the relay answers HTTP on $PORT and something holds the
# Chocolate Doom UDP port, both observed, not assumed.

set -u
port="${PORT:-8787}"
udp="${DOOM_UDP_PORT:-2342}"

if ! exec 3<>"/dev/tcp/127.0.0.1/$port" 2>/dev/null; then
  echo "unhealthy: relay not listening on tcp/$port"
  exit 1
fi
printf 'GET /api/lobby/zzzzzz HTTP/1.0\r\nHost: localhost\r\n\r\n' >&3
status="$(head -1 <&3 | tr -d '\r')"
exec 3<&-
case "$status" in
  "HTTP/1."?" 404"*) ;;   # the relay's own answer for an unknown lobby
  *) echo "unhealthy: relay answered '${status:-nothing}'"; exit 1 ;;
esac

hex="$(printf '%04X' "$udp")"
bound=0
for f in /proc/net/udp /proc/net/udp6; do
  [[ -r "$f" ]] || continue
  if awk -v p=":$hex" 'FNR>1 && substr($2, length($2)-4) == p {f=1} END {exit !f}' "$f"; then
    bound=1; break
  fi
done
if [[ $bound -ne 1 ]]; then
  echo "unhealthy: nothing bound on udp/$udp (chocolate-server down?)"
  exit 1
fi

echo "healthy: relay tcp/$port, chocolate-server udp/$udp"
