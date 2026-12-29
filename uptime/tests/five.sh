#!/usr/bin/env bash
# Five real machines with Debian 13, each with a licence, over Skywire's real network:   five.sh a|b|c|d|e <word> <start>
# Each is set up the way its owner would do it (./ness licence <list>) and then left alone for three cycles.
#   b loses its internet for 90 seconds in the first cycle: that costs it nothing
#   e is switched off for the second cycle, and comes back by itself: that costs it exactly this cycle
# At the end all five must have counted the same. Only two things are not real: a round takes 45 seconds instead of ten
# minutes, and the Emercoin chain is a stand-in. The keys come from the word, for this test only.
set -u
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; me="$1"; word="$2"; start="$3"; T="$(mktemp -d)"; ROUND=45; CYCLE=$((ROUND * 18))
no_keys() { sed -E 's/\x1b\[[0-9;]*m//g; s/[0-9a-f]{40,}/(key)/g; s/([0-9]{1,3}\.){3}[0-9]{1,3}/(ip)/g'; }
say() { echo "$(date -u +%H:%M:%S)  $*"; }
upto() { local s=$(($1 - $(date +%s))); [ "$s" -le 0 ] || sleep "$s"; }
ann() { docker exec -u ann -e HOME=/home/ann -e USER=ann five bash -c "cd ~/hub; $1" - "${@:2}"; }
cat > "$T/list.py" <<'P'
"""list.py <hub> <word> <start>: the made-up list; prints it. list.py <hub> <word> <start> <letter>: this machine's secrets."""
import hashlib, json, sys
sys.path.insert(0, sys.argv[1] + "/uptime")
import rules
word, start = sys.argv[2], int(sys.argv[3])
p, n = 2**256 - 2**32 - 977, 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)
def add(a, b):
    if a is None: return b
    if b is None: return a
    if a[0] == b[0] and (a[1] + b[1]) % p == 0: return None
    m = (3 * a[0] * a[0] * pow(2 * a[1], -1, p) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, p)) % p
    x = (m * m - a[0] - b[0]) % p; return x, (m * (a[0] - x) - a[1]) % p
h = lambda what: hashlib.sha256(("ness five machines %s %s" % (word, what)).encode()).digest()
def sky(c):
    k = e = int.from_bytes(h("sky" + c), "big") % n; r, q = None, G
    while e:
        if e & 1: r = add(r, q)
        q = add(q, q); e >>= 1
    return "%064x" % k, "%02x%064x" % (2 + (r[1] & 1), r[0])
if sys.argv[4:]:
    c = sys.argv[4]; print(h("licence" + c).hex(), *sky(c)); sys.exit()
f = {"start": start // rules.CYCLE, "new": 1, "licences": {"0x%03X" % i: {"key": rules.public(h("licence" + c)), "sky": sky(c)[1]} for i, c in enumerate("abcde", 1)}}
F = rules.public(h("founder")); print(json.dumps({"founder": F, "list": {"first": f, "sig": rules.sign(h("founder"), F, "first", f), "changes": []}}))
P
cat > "$T/chain.py" <<'P'
import hashlib, http.server as h, json, time
class A(h.BaseHTTPRequestHandler):       # a stand-in for the chain gate: a new block every 45 seconds, the same on every machine
    def do_POST(s):
        q = json.loads(s.rfile.read(int(s.headers["Content-Length"]))); tip = int(time.time()) // 45; n = (q["params"] or [0])[0]
        r = tip if q["method"] == "getblockcount" else hashlib.sha256(b"%d" % n).hexdigest() if q["method"] == "getblockhash" and n <= tip else None
        b = json.dumps({"id": 1, "result": r}).encode(); s.send_response(200); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def log_message(s, *a): pass
h.ThreadingHTTPServer(("127.0.0.1", 46663), A).serve_forever()
P
docker build -q -t five-deb - >/dev/null <<'D' || exit 1
FROM debian:trixie
RUN apt-get update -q && apt-get install -y -q --no-install-recommends systemd systemd-sysv dbus curl ca-certificates python3 python3-venv procps sudo git iproute2 jq
RUN useradd -m -s /bin/bash -G sudo ann && echo "ann ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ann && chmod 440 /etc/sudoers.d/ann
RUN printf '[Service]\nExecStart=/usr/bin/python3 -I /opt/chain.py\nRestart=always\n[Install]\nWantedBy=multi-user.target\n' > /etc/systemd/system/chain.service && systemctl enable chain
CMD ["/sbin/init"]
D
docker network create five-net >/dev/null; mkdir "$T/hub"; cp -r "$HUB/." "$T/hub"; rm -rf "$T/hub/.git"; chmod -R a+rX "$T"
sed -i "s/^ROUND, CYCLE = 600, 10800\$/ROUND, CYCLE = $ROUND, $CYCLE/" "$T/hub/uptime/rules.py"; grep -q "^ROUND, CYCLE = $ROUND, $CYCLE\$" "$T/hub/uptime/rules.py" || { echo "the rules look different"; exit 1; }
docker create --name five --network five-net --privileged --cgroupns=host -v /sys/fs/cgroup:/sys/fs/cgroup:rw --tmpfs /run five-deb >/dev/null
docker cp -q "$T/chain.py" five:/opt/chain.py; docker start five >/dev/null; sleep 5; docker cp -q "$T/hub" five:/home/ann/hub; docker cp -q "$T/list.py" five:/opt/list.py; docker exec five chown -R ann:ann /home/ann/hub
ann 'python3 -m venv ness-suite/.venv && ness-suite/.venv/bin/python -m pip install -q "$(grep ^cryptography ness-suite/requirements.txt)"' 2>&1 | tail -3
V=ness-suite/.venv/bin/python; read -r LK SK PK <<< "$(ann "$V -I /opt/list.py ~/hub \"\$1\" \"\$2\" \"\$3\"" "$word" "$start" "$me")"
ann 'export HUB=$PWD NESS_HOME=$HOME/.ness MODE=--native SUITE_BIND=loopback; . lib/ports.sh; . lib/repair.sh; . lib/doctor.sh; ness_ports_load "$HUB" >/dev/null
  sudo systemctl mask --runtime skywire; _dfix_skywire && _dfix_skywire_ports; sudo systemctl unmask --runtime skywire
  sudo sh -c '\''cd /opt/skywire; jq --arg s "$1" --arg p "$2" ".sk=\$s|.pk=\$p" skywire.json > /run/c && cat /run/c > skywire.json && rm /run/c'\'' - "$1" "$2"; sudo systemctl daemon-reload; _dfix_skywire_start
  for i in $(seq 40); do _d_sky visor pk >/dev/null 2>&1 && break; sleep 3; done; umask 077; mkdir -p ~/.ness/uptime; echo "$3" > ~/.ness/uptime/key' "$SK" "$PK" "$LK" 2>&1 | tail -4 | no_keys
ann "$V -I /opt/list.py ~/hub \"\$1\" \"\$2\" > ~/given.json" "$word" "$start"
say "what the owner does: ./ness licence given.json"; ann 'bash ness licence ~/given.json' </dev/null 2>&1 | no_keys
logs() { docker exec five systemctl --no-pager -l status ness-uptime skywire chain | no_keys | head -50 | cut -c1-220; docker exec five journalctl -u ness-uptime -u skywire --no-pager -o cat | no_keys | tail -40 | cut -c1-220; ann 'curl -s http://127.0.0.1:46608/mine'; }
bad=0; ck() { if [ "$2" = "$3" ]; then echo "  ok   $1"; else echo "  FAIL $1: $3"; bad=1; fi; }
ck "the machine check finds it in order" 0 "$(ann 'export HUB=$PWD NESS_HOME=$HOME/.ness MODE=--native; . lib/ports.sh; . lib/repair.sh; . lib/doctor.sh; ness_ports_load "$HUB" >/dev/null; _d_uptime_wanted && _d_uptime_ok; echo $?' | tail -1)"
ck "Skywire keeps the hub's rules" 0 "$(docker exec five cat /opt/skywire/skywire.json | python3 -I "$HUB/hand/tests/mesh_rules.py" "$HUB/skywire/stun-emercoin.txt" >&2; echo $?)"
web() { docker exec five curl -s -m 20 "$@" http://detectportal.firefox.com/success.txt | head -c 7; }
ck "the internet is there (so the next line means something)" success "$(web)"
ck "Skywire's door lets nothing out to the ordinary internet" no "$([ "$(web --socks5-hostname 127.0.0.1:46609)" = success ] && echo yes || echo no)"
# the service's own unit with another program in it: what could it do if somebody took it over?
cat > "$T/try.py" <<'P'
import os, socket
def net(to):
    try: socket.create_connection(to, timeout=8).close(); return "yes"
    except OSError: return "no"
def can(path):
    try: open(path, "a").close(); return "yes"
    except OSError: return "no"
def see(path):
    try: open(path).close(); return "yes"
    except OSError: return "no"
print("chain %s, internet %s, own folder %s, writes to the hub %s, reads the wallet %s, the hub's settings %s, anything else at home %s" % (net(("127.0.0.1", 46663)), net(("1.1.1.1", 443)), can(os.environ["NESS_UPTIME_HOME"] + "/try"),
      can("/home/ann/hub/uptime/try"), see("/home/ann/.ness/a-wallet"), see("/home/ann/hub/.env"), see("/home/ann/.bashrc")), flush=True)
P
docker cp -q "$T/try.py" five:/opt/try.py; ann 'echo x > ~/.ness/a-wallet; [ -f .env ] || echo x > .env'; docker exec five sh -c 'sed "s|^ExecStart=.*|ExecStart=/usr/bin/python3 -I /opt/try.py|; s|^Restart=.*|Type=oneshot|; /^RestartSec/d; /WantedBy/d" /etc/systemd/system/ness-uptime.service > /run/systemd/system/try.service; systemctl daemon-reload; systemctl start try'
ck "the same program outside the service reaches everything (so the next line means something)" "chain yes, internet yes, own folder yes, writes to the hub yes, reads the wallet yes, the hub's settings yes, anything else at home yes" "$(docker exec -u ann -e NESS_UPTIME_HOME=/home/ann/.ness/uptime five python3 -I /opt/try.py)"
ck "inside the service: this machine and its own folder, nothing else" "chain yes, internet no, own folder yes, writes to the hub no, reads the wallet no, the hub's settings no, anything else at home no" "$(docker exec five journalctl -u try -o cat --no-pager | grep '^chain')"
[ "$(date +%s)" -lt "$start" ] || { say "not ready in time for the start"; bad=1; }
[ "$bad" = 0 ] || { logs; exit 1; }              # the count means nothing if a machine was not set up
say "waits for the start"; upto "$start"; say "first cycle"
if [ "$me" = b ]; then upto $((start + 4 * ROUND)); docker network disconnect five-net five; say "no internet"; sleep 90; docker network connect five-net five; say "internet again"; fi
upto $((start + CYCLE)); say "second cycle"
if [ "$me" = e ]; then docker kill five >/dev/null; say "off, without a goodbye"; upto $((start + 2 * CYCLE - 60)); docker start five >/dev/null; say "on again, and nobody touches it"; fi
upto $((start + 2 * CYCLE)); say "third cycle"; upto $((start + 3 * CYCLE + 6 * ROUND))
cat > "$T/end.py" <<'P'
import json, os, sqlite3, sys
sys.path.insert(0, "/home/ann/hub/uptime"); sys.dont_write_bytecode = True
import node, rules
n = node.load(); s = n.book.start; w = lambda c: " ".join(k[-1] + ("+" if v else "-") for k, v in sorted(rules.count(n.book, c, n.store.votes(c)).items()))
for c in range(s, s + 3): print("%d  %s   (%d votes)" % (c - s + 1, w(c), len(n.store.votes(c))))
P
docker cp -q "$T/end.py" five:/opt/end.py; got="$(ann "NESS_UPTIME_HOME=~/.ness/uptime $V -I -B /opt/end.py")"; echo "$got"
ck "first cycle: all five, also b, which had no internet for 90 seconds" "1+ 2+ 3+ 4+ 5+" "$(sed -n 's/^1  \(.*[+-]\) .*/\1/p' <<< "$got")"
ck "second: all but the one that was off" "1+ 2+ 3+ 4+ 5-" "$(sed -n 's/^2  \(.*[+-]\) .*/\1/p' <<< "$got")"
ck "third: all five again" "1+ 2+ 3+ 4+ 5+" "$(sed -n 's/^3  \(.*[+-]\) .*/\1/p' <<< "$got")"
# the screen leaves out the newest cycle that is over, for its votes are still on their way: two of the three
ck "what the screen shows is that too, without the newest" "$([ "$me" = e ] && echo "1 of 2" || echo "2 of 2")" "$(ann 'curl -s http://127.0.0.1:46608/mine' | python3 -I -c 'import json, sys; d = json.load(sys.stdin); print(d["yes"], "of", d["of"])')"
[ "$bad" = 0 ] || logs
exit "$bad"
