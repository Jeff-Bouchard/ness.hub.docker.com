#!/usr/bin/env bash
# In Docker or directly on the machine, never both: does NESS in Docker come back after a restart of the computer?
# A Debian with a real Docker in it, NESS's own services that want the same ports (small stand-ins), and a real restart.
# Run twice at the same time: with NESS's repair, and without it, which must go wrong or the test proves nothing.
#   hand/tests/either.sh <container>   the same for a Debian in which NESS was really installed with Docker
set -u
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; T="$(mktemp -d)"; chmod 755 "$T"; bad=0
ck() { if [ "$2" = "$3" ]; then echo "  ok   $1"; else echo "  FAIL $1: $3"; bad=1; fi; }
if [ -n "${1:-}" ]; then
  C="$1"; parts() { docker exec "$C" docker ps --format '{{.Names}}' 2>/dev/null | sort | tr '\n' ' '; }
  console() { docker exec "$C" python3 -I -c 'import urllib.request as u; print(u.urlopen("http://127.0.0.1:46601/", timeout=20).status)' 2>/dev/null; }
  was="$(parts)"; echo "in Docker: $was"; docker kill "$C" >/dev/null; sleep 2; docker start "$C" >/dev/null
  for i in $(seq 120); do sleep 5; [ "$(parts)" = "$was" ] && [ "$(console)" = 200 ] && break; done; echo "after $((i * 5)) s"
  ck "NESS was running in Docker" yes "$(case "$was" in *lbrtynet*ness-suite*) echo yes ;; *) echo "no: $was" ;; esac)"
  ck "after the restart the same parts run again" "$was" "$(parts)"
  ck "and the console answers" 200 "$(console)"
  ck "nothing of it starts directly on the computer as well" "" "$(for u in ness-node lbrtynet skywire ness-start; do [ "$(docker exec "$C" systemctl is-enabled "$u" 2>/dev/null)" != enabled ] || echo "$u"; done)"
  [ "$bad" = 0 ] || { docker exec "$C" docker ps -a; docker exec "$C" journalctl -u docker --no-pager -o cat | grep -i 'fail\|error' | tail -15 | cut -c1-300; }
  rm -rf "${T:?}"; exit $bad
fi
docker build -q -t either - >/dev/null <<'D' || exit 1
FROM debian:trixie
RUN apt-get update -q && apt-get install -y -q --no-install-recommends systemd systemd-sysv dbus python3 procps sudo docker.io docker-cli iptables busybox-static
RUN useradd -m -s /bin/bash -G docker ann && echo "ann ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ann && chmod 440 /etc/sudoers.d/ann
CMD ["/sbin/init"]
D
cat > "$T/prepare" <<'S'
set -e
# each binds its port at once, as the NESS node does; Skywire only after a while, once it has joined its network
one() { printf '[Unit]\nDefaultDependencies=no\n[Service]\nExecStart=/usr/bin/python3 -c "import socket,time; time.sleep(%s); s=socket.socket(%s); s.setsockopt(1,2,1); s.bind((chr(49)+chr(50)+chr(55)+\\".0.0.1\\",%s)); %s time.sleep(9**6)"\n[Install]\nWantedBy=sysinit.target\n' "$2" "$3" "$4" "$5" | sudo tee "/etc/systemd/system/$1.service" >/dev/null; }
one ness-node 0 "" 46660 "s.listen();"; one lbrtynet 0 "2,2" 42424 ""; one skywire "$1" "" 46680 "s.listen();"; one others 0 "" 8000 "s.listen();"
echo "HVHTTPADDR='127.0.0.1:46680'" | sudo tee /etc/skywire.conf >/dev/null
sudo systemctl daemon-reload; sudo systemctl enable --now ness-node lbrtynet skywire others 2>/dev/null
mkdir /tmp/i; cp /bin/busybox /tmp/i/; tar -C /tmp/i -c . | docker import - small >/dev/null
S
machine() {   # <with|without> the repair
  local C="either-$1" i s; docker rm -f -v "$C" >/dev/null 2>&1
  docker run -d --name "$C" --privileged --cgroupns=host -v /sys/fs/cgroup:/sys/fs/cgroup:rw --tmpfs /run -v /var/lib/docker -v "$HUB:/hub:ro" -v "$T:/t:ro" either >/dev/null
  for i in $(seq 40); do docker exec "$C" docker info >/dev/null 2>&1 && break; sleep 1; done
  docker exec -u ann "$C" bash /t/prepare 25 || return 1
  # what the install does before it starts containers: the ports, and with the repair the services too
  docker exec -u ann -e HOME=/home/ann -w /hub "$C" bash -c '. lib/ports.sh; . lib/repair.sh; HUB=/tmp/h; mkdir -p $HUB/lib; cp lib/portowner.py $HUB/lib; ness_ports_load $HUB >/dev/null 2>&1; [ "$1" = without ] || ness_native_off
    COMPOSE_PROJECT_NAME=x; for p in 42424:LBRTY 46660:PRIVATENESS_PORT_RPC 46680:SKYWIRE_PORT; do ness_port_resolve ${p#*:} ${p%:*} docker; done
    docker run -d --name ness --restart unless-stopped -p 127.0.0.1:46660:1 -p 127.0.0.1:46680:2 -p 42424:3/udp small /busybox sleep 99999' - "$1" > "$T/$1.said" 2>&1
  docker exec "$C" docker ps --format '{{.Names}}' > "$T/$1.first"
  docker kill "$C" >/dev/null; docker start "$C" >/dev/null
  for i in $(seq 40); do docker exec "$C" docker info >/dev/null 2>&1 && break; sleep 1; done
  sleep 12; docker exec "$C" docker ps --format '{{.Names}}' > "$T/$1.after"
  docker exec "$C" systemctl is-enabled ness-node lbrtynet skywire others 2>&1 | tr '\n' ' ' > "$T/$1.enabled"; docker rm -f -v "$C" >/dev/null
}
machine with & machine without & wait
ck "with the repair: NESS in Docker runs" ness "$(cat "$T/with.first")"
ck "and again after the restart of the computer" ness "$(cat "$T/with.after")"
ck "NESS's own services are off, another program's is left alone" "disabled disabled disabled enabled " "$(cat "$T/with.enabled")"
ck "without it, it runs only until the restart (so the test means something)" "first: ness, then: " "first: $(cat "$T/without.first"), then: $(cat "$T/without.after")"
[ "$bad" = 0 ] || for w in with without; do echo "--- $w"; cat "$T/$w.said"; done
rm -rf "${T:?}"; exit $bad
