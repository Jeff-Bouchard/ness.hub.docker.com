#!/usr/bin/env bash
# lbrtynet healthcheck — observation only, never acts.
#
# Healthy means all four are observed, not assumed:
#   1. weave wrote its status file and the pid in it is alive
#   2. the status file is fresh: weave rewrites it every 10 s heartbeat,
#      so an old file means the heartbeat thread stopped
#   3. weave reports a running state (not INIT)
#   4. something holds UDP 42424 (the peerd blade) per /proc/net/udp{,6}
#
# Exit 0 = healthy, 1 = unhealthy (reason on stdout for `docker inspect`).

set -u

STATUS=/run/lbrty/weave.status
PORT_HEX=A5B8   # 42424
MAX_AGE=35      # seconds: three missed heartbeats plus slack

if [[ ! -r "$STATUS" ]]; then
  echo "unhealthy: no status file at $STATUS"
  exit 1
fi

pid=$(sed -n 's/^pid=//p' "$STATUS")
state=$(sed -n 's/^state=//p' "$STATUS")

if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
  echo "unhealthy: weave pid '${pid:-none}' not running"
  exit 1
fi

age=$(( $(date +%s) - $(stat -c %Y "$STATUS") ))
if (( age > MAX_AGE )); then
  echo "unhealthy: status file is ${age}s old (heartbeat stopped?)"
  exit 1
fi

if [[ -z "$state" || "$state" == "INIT" ]]; then
  echo "unhealthy: weave state '${state:-none}'"
  exit 1
fi

bound=0
for f in /proc/net/udp /proc/net/udp6; do
  [[ -r "$f" ]] || continue
  if awk -v p=":$PORT_HEX" 'NR>1 && substr($2, length($2)-4) == p {found=1} END {exit !found}' "$f"; then
    bound=1
    break
  fi
done

if [[ $bound -ne 1 ]]; then
  echo "unhealthy: nothing bound on udp/42424 (peerd blade not loaded?)"
  exit 1
fi

echo "healthy: weave pid=$pid state=$state heartbeat ${age}s ago, udp/42424 bound"
exit 0
