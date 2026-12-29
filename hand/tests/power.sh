#!/usr/bin/env bash
# The power is cut and nobody logs in: does NESS start again by itself, and does the word "ness" say so?
#   hand/tests/power.sh <container>   cuts the power of this Debian, in which NESS is installed (without a screen)
#   hand/tests/power.sh               the same in a minute: a fresh Debian, the real start, and layers that are stand-ins;
#                                     three at the same time: NESS was simply running, it was in the middle of an install,
#                                     and the start itself is killed once
set -u
HUB="$(cd "$(dirname "$0")/../.." && pwd)"; C="${1:-}"
bad() { echo "FAIL $*"; docker exec "$C" systemctl status ness-start --no-pager -l 2>&1 | tail -40; docker exec "$C" journalctl -u ness-start --no-pager -o cat 2>&1 | tail -80; exit 1; }
as_ann() { docker exec -i -u ann -w /home/ann -e HOME=/home/ann -e "SSH_CONNECTION=203.0.113.9 50000 203.0.113.20 22" -e LANG=C.UTF-8 "$C" "$@"; }
if [ -z "$C" ]; then
  o="$(mktemp -d)"; all="running installing killed"; bad=0; pids=""
  for w in $all; do bash "$0" --quick $w > "$o/$w" 2>&1 & pids="$pids $!"; done
  for p in $pids; do wait "$p" || bad=1; done
  for w in $all; do sed "s/^/$w: /" "$o/$w"; done; rm -r "${o:?}"; exit $bad
fi
if [ "$C" = --quick ]; then
  was="$2"; C="power-$was"; docker rm -f "$C" >/dev/null 2>&1
  docker build -q -t "$C" - >/dev/null <<'D' || exit 1
FROM debian:trixie
RUN apt-get update -q && apt-get install -y -q --no-install-recommends systemd systemd-sysv dbus python3 procps sudo curl git
RUN useradd -m -s /bin/bash -G sudo ann && echo "ann ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ann && chmod 440 /etc/sudoers.d/ann
CMD ["/sbin/init", "--log-target=console"]
D
  docker run -d -t --name "$C" --privileged --cgroupns=host -v /sys/fs/cgroup:/sys/fs/cgroup:rw --tmpfs /run -v "$HUB:/hub:ro" "$C" >/dev/null; sleep 4
  as_ann bash -s "$was" <<'S' || { echo "could not prepare"; exit 1; }
mkdir "a hub" && cd "a hub" && (cd /hub && tar -c --exclude=.git --exclude='.env*' --exclude=film --exclude=voice .) | tar -x
sed -i 's/60 : 600/2 : 2/' ness-native.sh; sed -i 's/RestartSec=60/RestartSec=2/' lib/doctor.sh; echo "$1" > ~/was
# the stand-in: at first there is no internet yet; the second time a console answers
cat > assemble.sh <<'A'
# numbers from before the cut belong to other programs now: whoever trusts them stops the wrong one
ls "$HOME"/.ness/run/*.pid ness-suite/ness-suite.pid 2>/dev/null && { echo "old process numbers are still here"; echo x > "$HOME/old"; }
[ -e "$HOME/tried" ] || { echo x > "$HOME/tried"; [ "$(cat "$HOME/was")" != killed ] || kill -9 "$(systemctl show ness-start -p MainPID --value)"; echo "no internet yet"; exit 1; }
cat > "$HOME/s.py" <<'P'
import http.server as h
class A(h.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b"NESS")
    def log_message(s, *a): pass
h.HTTPServer(("127.0.0.1", 46601), A).serve_forever()
P
python3 "$HOME/s.py" </dev/null >/dev/null 2>&1 & sleep 1
A
HUB="$PWD" MODE=auto; . lib/ports.sh; . lib/repair.sh; . lib/hand.sh; . lib/doctor.sh
ness_ports_load "$HUB" >/dev/null && ness_headless && _dfix_cmd && _dfix_boot && echo net.ipv4.ip_local_reserved_ports=48270-48279 | sudo tee /etc/sysctl.d/90-other.conf >/dev/null && _dfix_ports && mkdir -p ~/.ness/run ~/.ness/hand && echo 1 > ~/.ness/run/suite.pid && echo "1 46601" > ness-suite/ness-suite.pid
[ "$1" != installing ] || { mkdir .ness-deploy.lock && echo 1 > .ness-deploy.lock/pid; }
S
fi
docker kill "$C" >/dev/null && sleep 2 && docker start "$C" >/dev/null || exit 1
s=""; for i in $(seq 360); do sleep 5; s="$(docker exec "$C" systemctl is-active ness-start 2>/dev/null)"; case "$s" in active|failed) break ;; inactive) [ "$i" -lt 60 ] || break ;; esac; done
again="$(docker exec "$C" systemctl show ness-start -p NRestarts --value)"
echo "ness-start: ${s:-no answer} after $((i * 5)) s, ${again:-?} times started again by the system"
[ "$s" = active ] || bad "NESS did not start again"
as_ann python3 - --screen < "$HUB/hand/tests/real_run.py" || bad "the screen does not say that NESS runs"
[ "$(docker exec "$C" systemctl show ness-start -p User --value)" = ann ] || bad "it should run as the person"
kept="$(docker exec "$C" cat /proc/sys/net/ipv4/ip_local_reserved_ports)"; echo "kept free of outgoing connections: $kept"
case ",$kept," in *,42424,*46600-46699,*) ;; *) bad "NESS's ports are not kept free" ;; esac
[ "${1:-}" != --quick ] || case "$kept" in *48270-48279) ;; *) bad "what another program keeps free was lost" ;; esac
loop="$([ "${1:-}" != --quick ] || docker logs "$C" 2>&1 | grep -i 'ordering cycle' | head -3)"; [ -z "$loop" ] || bad "the order of the start contradicts itself: $loop"
if [ "${1:-}" != --quick ]; then      # the chain it had read is still there, and its list of names was made anew
  docker exec "$C" journalctl -u ness-start --no-pager -o cat | grep -E 'emercoind (started|is up)|list of names' | head -3
  docker exec "$C" grep -hE 'Scanning blockchain for names|init message: Loading wallet' /home/ann/.emercoin/debug.log | tail -2
  ! docker exec "$C" journalctl -u ness-start --no-pager -o cat | grep -q 'emercoind started .* block 0$' || bad "Emercoin reads the chain again from the start"
fi
want=0; if [ "${1:-}" = --quick ]; then
  [ "$was" != killed ] || want=1
  as_ann test -e /home/ann/tried || bad "it should have tried a second time"
  as_ann test ! -e /home/ann/old || bad "it trusts process numbers from before the cut"
fi
[ "$again" = $want ] || bad "the start died $again times, expected: $want"
[ "${1:-}" != --quick ] || docker rm -f "$C" >/dev/null
echo "NESS is back after the power cut"
