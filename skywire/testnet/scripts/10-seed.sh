#!/usr/bin/env bash
# NESS Skywire testnet — 10: turn THIS host into the testnet seed.
# Run as root on the seed host after 00-install.sh.
#
# The seed visor runs the whole deployment inside itself (dmsg discovery,
# dmsg server, setup node, transport setup, transport + service discovery,
# address resolver, route finder), backed by local Redis so a restart keeps
# its registrations. Its public address comes from seed/skywire.conf:
#   DEPLOYMENT='192.243.100.192:8080'
# Edit that line first if the seed lives elsewhere or 8080 is taken.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
[ "$(id -u)" -eq 0 ] || { echo "run as root"; exit 1; }
command -v skywire >/dev/null || { echo "run scripts/00-install.sh first"; exit 1; }

DEPLOY="$(grep -E "^DEPLOYMENT='" "$HERE/seed/skywire.conf" | cut -d"'" -f2)"
PORT="${DEPLOY##*:}"; [ "$PORT" = "$DEPLOY" ] && PORT=8080
AR_UDP=$((PORT + 13))
echo "seed public address: $DEPLOY  (open: $PORT/tcp, $PORT/udp, $AR_UDP/udp)"

# --- port check: refuse to start on a port something else already owns
if ss -Hltn "sport = :$PORT" | grep -q . || ss -Hlun "sport = :$PORT" | grep -q .; then
  echo "port $PORT is already in use on this host:"; ss -ltnup "sport = :$PORT" || true
  echo "change DEPLOYMENT in seed/skywire.conf and re-run"; exit 1
fi

# --- redis (persistence for discovery entries)
if ! command -v redis-server >/dev/null; then
  if command -v apt-get >/dev/null; then apt-get update -qq && apt-get install -y -qq redis-server
  elif command -v pacman >/dev/null; then pacman -S --noconfirm redis
  elif command -v dnf >/dev/null; then dnf install -y redis
  else echo "install redis manually, or comment DEPLOYMENTREDIS out to keep entries in memory"; exit 1; fi
fi
systemctl enable --now redis-server 2>/dev/null || systemctl enable --now redis
redis-cli -h 127.0.0.1 -p 6379 ping | grep -q PONG || { echo "redis is not answering on 127.0.0.1:6379"; exit 1; }

# --- firewall: only P (tcp+udp) and P+13 (udp) need to be public
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow "$PORT/tcp"; ufw allow "$PORT/udp"; ufw allow "$AR_UDP/udp"
else
  echo "no active ufw; make sure $PORT/tcp, $PORT/udp and $AR_UDP/udp are open/forwarded"
fi

# --- config
[ -f /etc/skywire.conf ] && cp -a /etc/skywire.conf "/etc/skywire.conf.bak.$(date +%Y%m%d%H%M%S)"
install -m 0644 "$HERE/seed/skywire.conf" /etc/skywire.conf
mkdir -p /opt/skywire
SKYENV=/etc/skywire.conf skywire autoconfig

grep -q '"embedded_services"' /opt/skywire/skywire.json || { echo "FAIL: generated config has no embedded_services"; exit 1; }
[ -s /opt/skywire/deployment-services.json ] || { echo "FAIL: no deployment-services.json written"; exit 1; }

# --- back up the keys: the visor, dmsg discovery, setup and transport-setup
#     keys live ONLY in this file. Losing it means every node must re-join.
BK="/root/ness-skywire-seed-$(date +%Y%m%d%H%M%S).json"
install -m 0600 /opt/skywire/skywire.json "$BK"
echo "key backup: $BK  (copy it off this host)"

systemctl enable --now skywire
echo
echo "seed is up. give every node this file:"
echo "  /opt/skywire/deployment-services.json"
echo "check: skywire cli visor state --select services"
