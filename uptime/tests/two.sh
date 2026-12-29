#!/usr/bin/env bash
# Two machines that know nothing of each other but a Skywire key: can one ask the other a question over Skywire's real
# network, and does it still work after an internet outage?   two.sh a|b <word both know>
#   a: Skywire in the hub's container.   b: installed directly on Debian 13, and it loses its internet for 90 seconds.
# The keys come from the word, so that both sides can work them out. For this test only.
set -u
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; me="$1"; word="$2"; T="$(mktemp -d)"; P=46608
[ "$me" = a ] && other=b || other=a
no_keys() { sed -E 's/\x1b\[[0-9;]*m//g; s/[0-9a-f]{40,}/(key)/g; s/([0-9]{1,3}\.){3}[0-9]{1,3}/(ip)/g'; }
key() { python3 -I - "$word" "$1" <<'P'
import hashlib, sys
p, n = 2**256 - 2**32 - 977, 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)
def add(a, b):
    if a is None: return b
    if b is None: return a
    if a[0] == b[0] and (a[1] + b[1]) % p == 0: return None
    m = (3 * a[0] * a[0] * pow(2 * a[1], -1, p) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, p)) % p
    x = (m * m - a[0] - b[0]) % p; return x, (m * (a[0] - x) - a[1]) % p
k = int.from_bytes(hashlib.sha256(("ness two machines %s %s" % tuple(sys.argv[1:3])).encode()).digest(), "big") % n; r, q, e = None, G, k
while e:
    if e & 1: r = add(r, q)
    q = add(q, q); e >>= 1
print("%064x %02x%064x" % (k, 2 + (r[1] & 1), r[0]))
P
}
read -r SK PK <<< "$(key "$me")"; read -r _ THEIRS <<< "$(key "$other")"
cat > "$T/answer.py" <<'P'
import http.server as h, os, sys
class A(h.BaseHTTPRequestHandler):
    def do_GET(s):
        b = ("%s %s %s" % (s.path, s.headers.get("X-Skywire-Remote-PK"), "finished" if os.path.exists("/tmp/finished") else "busy")).encode()
        s.send_response(200); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def log_message(s, *a): pass
h.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), A).serve_forever()
P
if [ "$me" = a ]; then
  docker build -q -t two-sky "$HUB/skywire" >/dev/null && docker volume create two >/dev/null || exit 1
  docker run --rm -v two:/root/.skywire --entrypoint sh two-sky -c 'cd /root/.skywire; umask 077; skywire cli config gen -i -o c >/dev/null 2>&1; jq --arg s "$1" --arg p "$2" ".sk=\$s|.pk=\$p" c > skywire-config.json; rm c' - "$SK" "$PK"
  docker run -d --name two -v two:/root/.skywire --cap-drop ALL --cap-add DAC_OVERRIDE --security-opt no-new-privileges two-sky >/dev/null
  docker run -d --name two-answer --network container:two -v "$T:/t:ro" python:3-alpine python -I /t/answer.py $P >/dev/null
  sky() { timeout 40 docker exec two skywire cli "$@" 2>&1; }; finish() { docker exec two-answer touch /tmp/finished; }
else
  docker build -q -t two-deb - >/dev/null <<'D' || exit 1
FROM debian:trixie
RUN apt-get update -q && apt-get install -y -q --no-install-recommends systemd systemd-sysv dbus curl ca-certificates python3 procps sudo git iproute2 jq
RUN useradd -m -s /bin/bash -G sudo ann && echo "ann ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ann && chmod 440 /etc/sudoers.d/ann
CMD ["/sbin/init"]
D
  docker network create two-net >/dev/null
  docker run -d --name two --network two-net --privileged --cgroupns=host -v /sys/fs/cgroup:/sys/fs/cgroup:rw --tmpfs /run -v "$HUB:/hub:ro" -v "$T:/t:ro" two-deb >/dev/null; sleep 5
  docker exec -u ann -e HOME=/home/ann two bash -c 'cp -r /hub ~/hub; cd ~/hub; export HUB=$PWD NESS_HOME=$HOME/.ness MODE=--native SUITE_BIND=loopback; . lib/ports.sh; . lib/repair.sh; . lib/doctor.sh; ness_ports_load "$HUB" >/dev/null
    sudo systemctl mask --runtime skywire; _dfix_skywire && _dfix_skywire_ports; sudo systemctl unmask --runtime skywire
    sudo sh -c '\''cd /opt/skywire; jq --arg s "$1" --arg p "$2" ".sk=\$s|.pk=\$p" skywire.json > /run/c && cat /run/c > skywire.json && rm /run/c'\'' - "$1" "$2"; sudo systemctl daemon-reload; _dfix_skywire_start' - "$SK" "$PK" 2>&1 | tail -4 | no_keys
  docker exec -d two python3 -I /t/answer.py $P
  sky() { timeout 40 docker exec -e SKYWIRE_RPC=localhost:46684 two skywire cli "$@" 2>&1; }; finish() { docker exec two touch /tmp/finished; }
fi
t0=$SECONDS; say() { echo "$(date -u +%H:%M:%S) +$((SECONDS - t0)) s  $*"; }
for i in $(seq 60); do case "$(sky skynet port add $P --inject-pk --landing=false --skynet=false)" in *forwarded*) break ;; esac; sleep 3; done
say "my own Skywire runs, and my door is there: $(sky visor pk | grep -c "$PK") $(sky skynet port ls | grep -c $P)"
ask() { got="$(sky got req GET "dmsg://$THEIRS:$P/q$1")"; case "$got" in "/q$1 $PK "*) return 0 ;; esac; return 1; }
for i in $(seq 100); do ask "$i" && break; sleep 6; done
ask 0 || { say "no answer in ten minutes: $(no_keys <<< "$got" | tail -2)"; docker logs two 2>&1 | no_keys | tail -20 | cut -c1-200; exit 1; }
say "the first answer, from the other machine, and it saw my key"
# seven minutes, a question every 10 seconds; b is without internet from the 60th second to the 150th
line="" ms=""; good=0; late=0; n=0; s0=$SECONDS; cut=0
while [ $((SECONDS - s0)) -lt 420 ]; do
  now=$((SECONDS - s0))
  if [ "$me" = b ] && [ $cut = 0 ] && [ $now -ge 60 ]; then docker network disconnect two-net two; cut=1; say "my internet is gone"; fi
  if [ "$me" = b ] && [ $cut = 1 ] && [ $now -ge 150 ]; then docker network connect two-net two; cut=2; back=$SECONDS; say "my internet is back"; fi
  a0=$(date +%s%3N); if ask "$now"; then line="$line+"; good=$((good + 1)); [ -z "${back:-}" ] || { say "the first answer $((SECONDS - back)) s after that"; back=""; }; ms="$ms $(( $(date +%s%3N) - a0 ))"; else line="$line."; fi; n=$((n + 1)); sleep 10
done
say "$good of $n answered: $line"; say "milliseconds each:$ms"
finish; for i in $(seq 60); do ask x; case "$got" in *finished) break ;; esac; sleep 5; done
last="$(printf %s "$line" | tail -c 5)"; [ "$last" = "+++++" ] || { say "the last five were not all answered"; exit 1; }
