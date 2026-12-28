#!/usr/bin/env bash
# The power is cut and nobody logs in: does NESS start again by itself, and does the word "ness" say so?
#   hand/tests/power.sh <container>   cuts the power of this Debian, in which NESS is installed (without a screen)
#   hand/tests/power.sh               the same in a minute: a fresh Debian, the real start, and layers that are stand-ins
set -u
HUB="$(cd "$(dirname "$0")/../.." && pwd)"; C="${1:-}"
bad() { echo "FAIL $*"; docker exec "$C" systemctl status ness-start --no-pager -l 2>&1 | tail -40; docker exec "$C" journalctl -u ness-start --no-pager -o cat 2>&1 | tail -80; exit 1; }
as_ann() { docker exec -i -u ann -w /home/ann -e HOME=/home/ann -e "SSH_CONNECTION=203.0.113.9 50000 203.0.113.20 22" -e LANG=C.UTF-8 "$C" "$@"; }
if [ -z "$C" ]; then
  C=power
  docker build -q -t power-deb - >/dev/null <<'D' || exit 1
FROM debian:trixie
RUN apt-get update -q && apt-get install -y -q --no-install-recommends systemd systemd-sysv dbus python3 procps sudo curl git
RUN useradd -m -s /bin/bash -G sudo ann && echo "ann ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ann && chmod 440 /etc/sudoers.d/ann
CMD ["/sbin/init"]
D
  docker run -d --name "$C" --privileged --cgroupns=host -v /sys/fs/cgroup:/sys/fs/cgroup:rw --tmpfs /run -v "$HUB:/hub:ro" power-deb >/dev/null; sleep 4
  as_ann bash -s <<'S' || { echo "could not prepare"; exit 1; }
mkdir "a hub" && cd "a hub" && (cd /hub && tar -c --exclude=.git --exclude='.env*' --exclude=film --exclude=voice .) | tar -x
sed -i 's/60 : 600/2 : 2/' ness-native.sh
# the stand-in: at first there is no internet yet; the second time a console answers
cat > assemble.sh <<'A'
[ -e "$HOME/tried" ] || { echo x > "$HOME/tried"; echo "no internet yet"; exit 1; }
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
ness_ports_load "$HUB" >/dev/null && ness_headless && _dfix_cmd && _dfix_boot && mkdir -p ~/.ness/run ~/.ness/hand && echo 1 > ~/.ness/run/suite.pid
mkdir .ness-deploy.lock && echo 1 > .ness-deploy.lock/pid                       # it was in the middle of something
S
fi
docker kill "$C" >/dev/null && sleep 2 && docker start "$C" >/dev/null || exit 1
s=""; for i in $(seq 360); do sleep 5; s="$(docker exec "$C" systemctl is-active ness-start 2>/dev/null)"; case "$s" in active|failed) break ;; inactive) [ "$i" -lt 60 ] || break ;; esac; done
echo "ness-start: ${s:-no answer} after $((i * 5)) s"
[ "$s" = active ] || bad "NESS did not start again"
as_ann python3 - --screen < "$HUB/hand/tests/real_run.py" || bad "the screen does not say that NESS runs"
[ "$(docker exec "$C" systemctl show ness-start -p User --value)" = ann ] || bad "it should run as the person"
[ "$C" != power ] || as_ann test -e /home/ann/tried || bad "it should have tried a second time"
echo "NESS is back after the power cut"
