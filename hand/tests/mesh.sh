#!/usr/bin/env bash
# Skywire as the hub installs it on Debian 13, against its real network: does it join, and does the hub's
# own check see it? "direct": installed on the system; "docker": the hub's container. Needs Docker and internet.
#   hand/tests/mesh.sh direct|docker [minutes]
set -u
HUB="$(cd "$(dirname "$0")/../.." && pwd)"; how="${1:-direct}"; min="${2:-8}"
no_keys() { sed -E 's/\x1b\[[0-9;]*m//g; s/[0-9a-f]{40,}/(key)/g; s/([0-9]{1,3}\.){3}[0-9]{1,3}/(ip)/g'; }
if [ "$how" = docker ]; then
  docker build -q -t mesh-test "$HUB/skywire" >/dev/null || exit 1
  docker run -d --name mesh --read-only --tmpfs /tmp:noexec,nosuid,size=16m -v /root/.skywire --cap-drop ALL --cap-add DAC_OVERRIDE --security-opt no-new-privileges mesh-test >/dev/null
  log() { docker logs mesh 2>&1; }; net=container:mesh panel=127.0.0.1:8000
  conf() { docker exec mesh cat /root/.skywire/skywire-config.json; }
else
  docker build -q -t mesh-deb - >/dev/null <<'D' || exit 1
FROM debian:trixie
RUN apt-get update -q && apt-get install -y -q --no-install-recommends systemd systemd-sysv dbus curl ca-certificates python3 procps sudo git iproute2
RUN useradd -m -s /bin/bash -G sudo ann && echo "ann ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ann && chmod 440 /etc/sudoers.d/ann
CMD ["/sbin/init"]
D
  docker run -d --name mesh --privileged --cgroupns=host -v /sys/fs/cgroup:/sys/fs/cgroup:rw --tmpfs /run -v "$HUB:/hub:ro" mesh-deb >/dev/null; sleep 5
  docker exec -u ann -e HOME=/home/ann mesh bash -c 'cp -r /hub ~/hub; cd ~/hub; export HUB=$PWD NESS_HOME=$HOME/.ness MODE=--native SUITE_BIND=loopback; . lib/ports.sh; . lib/repair.sh; . lib/doctor.sh; ness_ports_load "$HUB" >/dev/null
    _dfix_skywire && _dfix_skywire_ports && _dfix_skywire_start' 2>&1 | tail -5 | no_keys
  log() { docker exec mesh journalctl -u skywire --no-pager -o cat; }; net=container:mesh panel=127.0.0.1:46680
  conf() { docker exec mesh cat /opt/skywire/skywire.json; }
fi
t0=$SECONDS; rc=3
while [ $((SECONDS - t0)) -lt $((min * 60)) ]; do
  said="$(docker run --rm -i --network "$net" -e PANEL=$panel -e CHAIN_GATE_PORT=0 -e EMERCOIN_PORT_RPC=0 python:3-alpine python -I - panel < "$HUB/lib/assemble.py" 2>&1 | tail -1)"; rc=${PIPESTATUS[0]}
  case "$said" in *"asks for a password"*) rc=0; break ;; *"without a password"*) rc=1; break ;; esac
  rc=3; sleep 5
done
echo "after $((SECONDS - t0)) s: $said"
sleep 60        # time enough for Skywire to fetch settings of its own
conf | python3 -I "$HUB/hand/tests/mesh_rules.py" "$HUB/skywire/stun-emercoin.txt" || rc=1
[ "$rc" = 0 ] && exit 0
echo "-- settings"; conf | python3 -I -c '
import json, sys
c = json.load(sys.stdin); d = c.get("dmsg") or {}
print({"version": c.get("version"), "discovery": d.get("discovery"), "servers": len(d.get("servers") or []), "sessions": d.get("sessions_count"), "hypervisor": {k: v for k, v in (c.get("hypervisor") or {}).items() if k in ("http_addr", "enable_auth")}})' | no_keys
echo "-- first lines"; log | no_keys | head -60 | cut -c1-300
echo "-- last lines"; log | no_keys | tail -60 | cut -c1-300
exit "$rc"
