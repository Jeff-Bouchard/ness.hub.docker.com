#!/usr/bin/env bash
# Skywire as the hub installs it on Debian 13, against its real network: does it join, and does the hub's
# own check see it? "direct": installed on the system; "docker": the hub's container. Needs Docker and internet.
# "earning": the owner's yes and no, in Skywire's real settings. Skywire itself is not started there: this is no
# computer that should be counted, and the key is a public test key.
#   hand/tests/mesh.sh direct|docker|earning [minutes]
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
    '"$([ "$how" = earning ] && echo 'sudo systemctl mask --runtime skywire; _dfix_skywire && _dfix_skywire_ports' || echo '_dfix_skywire && _dfix_skywire_ports && _dfix_skywire_start')" 2>&1 | tail -5 | no_keys
  log() { docker exec mesh journalctl -u skywire --no-pager -o cat; }; net=container:mesh panel=127.0.0.1:46680
  conf() { docker exec mesh cat /opt/skywire/skywire.json; }
fi
if [ "$how" = earning ]; then
  K=xpub6D4BDPcP2GT577Vvch3R8wDkScZWzQzMMUm3PWbmWvVJrZwQY4VUNgqFJPMM3No2dFDFGTsxxpG5uJh7n7epu4trkrX7x7DogT5Uv6fcLW5; rc=0     # BIP 32, test vector 1
  choose() {   # what ./ness does with the answer, then what happens before every start of Skywire
    docker exec -u ann -e HOME=/home/ann mesh bash -c 'cd ~/hub; export HUB=$PWD NESS_HOME=$HOME/.ness MODE=auto; . lib/ports.sh; . lib/repair.sh; . lib/hand.sh; . lib/doctor.sh
      ness_ports_load "$HUB" >/dev/null; [ -z "$1" ] || ness_env_set "$HUB" NESS_EARN "$1"; ness_earn_apply && sudo sh /usr/local/lib/ness/skywire/private.sh /opt/skywire/skywire.json' - "$1" || rc=1
    conf | python3 -I "$HUB/hand/tests/mesh_rules.py" "$HUB/skywire/stun-emercoin.txt" ${2:+"$2"} || rc=1
  }
  timer() { local s; s="$(docker exec mesh systemctl is-enabled ness-skywire-update.timer 2>/dev/null)"; [ "$s" = enabled ] || s=gone; [ "$s" = "$1" ] || { echo "the weekly update should be $1, it is $s"; rc=1; }; }
  echo "-- never asked"; choose ""; timer gone
  echo "-- yes"; choose "$K" "$K"; timer enabled
  docker exec mesh skywire skycoin cli verifyXpub "$K" >/dev/null || { echo "Skywire does not take this kind of key"; rc=1; }
  docker exec mesh stat -c '%a %U' /opt/skywire/ness-earn | grep -qx '600 root' || { echo "ness-earn is not for root alone"; rc=1; }
  echo "-- the weekly update"; docker exec mesh systemctl start ness-skywire-update.service || { docker exec mesh journalctl -u ness-skywire-update --no-pager -o cat | tail -20; rc=1; }
  choose "" "$K"
  echo "-- no"; choose no; timer gone
  exit "$rc"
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
