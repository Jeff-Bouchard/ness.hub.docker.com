#!/usr/bin/env bash
# cut-test.sh — does the hub work when every outside host is gone?
#
# Starts two hubs from this folder's docker-compose.yml in one sealed network: they reach each other and
# nothing else. Then one line per part: works, or does not and why. A part works when hub B gets
# from hub A what a user of that part needs. Nothing is excused: a known failure is a failure.
#   ./cut-test.sh              build the images (this step does use the internet), then cut and test
#   ./cut-test.sh --no-build   the same with the images that are here
#   ./cut-test.sh --keep       leave the two hubs running for a look; the next run removes them
# Exit code = number of parts that do not work (0: a release may go out). 125: the test itself failed.
#
# Your own hub is not touched: other names, no published ports, its own volumes, no .env read or written.
# Not covered: the native install (./ness-native.sh), installing and updating without outside hosts, phones.
set -uo pipefail
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HUB" || exit 125
build=1 keep=0
for a in "$@"; do
  case "$a" in --no-build) build=0 ;; --keep) keep=1 ;; *) sed -n '2,13p' "$0"; exit 125 ;; esac
done
stop() { echo "[cut] the test itself failed: $*" >&2; exit 125; }
docker info >/dev/null 2>&1 && docker compose version >/dev/null 2>&1 || stop "it needs a running Docker with compose"

A=nesscut-a B=nesscut-b NET=nesscut WATCH=nesscut-watch
SUBNET=172.31.66.0/24 GATEWAY=172.31.66.1 IP_WATCH=172.31.66.2 IP_A=172.31.66.11 IP_B=172.31.66.12 SUBNET_SSH=172.31.67.0/24 IP_SSH_A=172.31.67.21 IP_SSH_B=172.31.67.22
PARTS="lbrtynet emercoin-core chain-gate pyuheprng-privatenesstools ness-suite privateness ness-relay ness-link-record ness-link dns-reverse-proxy ssh-gateway skywire yggdrasil i2p-yggdrasil doom"
DIR="$(mktemp -d "${TMPDIR:-/tmp}/nesscut.XXXXXX")" || stop "no temporary directory"

# --- the two hubs' settings: the port table of lib/ports.sh and secrets of this run only
# shellcheck source=lib/ports.sh
. "$HUB/lib/ports.sh"
# shellcheck source=lib/secrets.sh
. "$HUB/lib/secrets.sh"
eval "$(grep -E '^[A-Z0-9_]+=[0-9]+$' <<< "$NESS_PORT_DEFAULTS")"
RPC_PASS="$(_ns_rand 24)"
RPC_AUTH="$(_ns_rpcauth emercoin "$RPC_PASS")" || stop "cannot compute rpcauth (needs python3 or openssl)"
settings() {   # container name prefix, own address, the other hub's address, the SSH gateway's address
  grep -E '^[A-Z0-9_]+=[0-9]+$' <<< "$NESS_PORT_DEFAULTS"
  printf '%s\n' SUITE_BIND_ADDR=127.0.0.1 EMERCOIN_RPC_USER=emercoin "EMERCOIN_RPC_PASS=$RPC_PASS" "EMERCOIN_RPC_AUTH='$RPC_AUTH'" \
    "CHAIN_GATE_TOKEN=$GATE_TOKEN" "CUT_SSH_IP=$4" SSH_GATEWAY_NAMES=nesscut "YGGDRASIL_PEERS=tls://$3:9001" \
    "LBRTYNET_SYSCTL=$SYSCTL" "YGGDRASIL_IF=$YGG_IF" "CUT_HUB=$1" "CUT_IP=$2" "CUT_OTHER=$3" CUT_NESS_ARGS= "CUT_NET=$NET" "CUT_WATCH=$IP_WATCH" "CUT_DIR=$DIR"
}
GATE_TOKEN="$(_ns_rand 32)"
# Yggdrasil needs IPv6. Without it on this machine only its links between the hubs can be checked
if [ -d /proc/sys/net/ipv6 ]; then SYSCTL=net.ipv6.conf.all.disable_ipv6=0 YGG_IF=ygg0; else SYSCTL="" YGG_IF=none; fi
settings "$A" "$IP_A" "$IP_B" "$IP_SSH_A" > "$DIR/a.env"; settings "$B" "$IP_B" "$IP_A" "$IP_SSH_B" > "$DIR/b.env"; chmod 600 "$DIR"/*.env
# hub a|b, then a compose command. env -i: a variable of yours must not change the test
dc() {
  local h="$1"; shift
  env -i PATH="$PATH" HOME="$HOME" ${DOCKER_HOST:+DOCKER_HOST="$DOCKER_HOST"} ${DOCKER_CONTEXT:+DOCKER_CONTEXT="$DOCKER_CONTEXT"} \
    COMPOSE_PROFILES=full,link,relay,overlay,doom docker compose --env-file "$DIR/$h.env" -p "nesscut-$h" \
    -f docker-compose.yml -f cut-test/compose.yml "$@"
}

clean() {
  dc a down -v --remove-orphans -t 2 >/dev/null 2>&1 &
  dc b down -v --remove-orphans -t 2 >/dev/null 2>&1 &
  wait
  docker rm -f "$WATCH" >/dev/null 2>&1
  docker network rm "$NET" "$NET-ssh" >/dev/null 2>&1
}
finish() {
  if [ "$keep" = 1 ]; then echo "[cut] both hubs still run: docker ps --filter name=nesscut (the next run removes them)"
  else clean; rm -rf "${DIR:?}"; fi
}
trap finish EXIT
clean

# --- images, one by one: a part whose image cannot be built is a part that does not work
declare -A broken=()
if [ "$build" = 1 ]; then
  echo "[cut] building the images"
  for s in $PARTS; do
    case "$s" in ness-relay|ness-link-record) continue ;; esac   # the same image as ness-link
    dc a build "$s" > "$DIR/build-$s.log" 2>&1 \
      || broken[$s]="its image cannot be built: $(sed 's/^#[0-9]* *//; s/^[0-9.]* *//' "$DIR/build-$s.log" | grep -E '^(Err:|E: )|error:|not found' | head -1)"
  done
fi
for s in $PARTS; do
  img="nessnetwork/$s"; case "$s" in ness-relay|ness-link-record) img=nessnetwork/ness-link ;; esac
  [ -n "${broken[$s]:-}" ] || docker image inspect "$img" >/dev/null 2>&1 || broken[$s]="its image is not here (run without --no-build)"
done
for s in lbrtynet emercoin-core chain-gate ness-suite ness-link; do
  [ -z "${broken[$s]:-}" ] || stop "it needs $s: ${broken[$s]}"
done

# --- the sealed network, and what stands where the outside would be
# The bridge gets no address on this machine (inhibit_ipv4), so not even this machine can be reached from
# inside. The way out leads to $WATCH, which drops everything, as a firewall would, and notes for whom it was.
docker network create --subnet "$SUBNET" --gateway "$GATEWAY" --opt com.docker.network.bridge.inhibit_ipv4=true \
  --opt com.docker.network.bridge.enable_ip_masquerade=false "$NET" >/dev/null || stop "could not make the network $NET"
# the SSH gateways stand in a network of their own, as in a real hub
docker network create --internal --subnet "$SUBNET_SSH" "$NET-ssh" >/dev/null || stop "could not make the network $NET-ssh"
docker run -d --name "$WATCH" --network "$NET" --ip "$IP_WATCH" --user 0 --sysctl net.ipv4.ip_forward=0 \
  -e CUT_SUBNET="$SUBNET" -v "$HUB/cut-test/watch.py:/watch.py:ro" --entrypoint python nessnetwork/ness-suite -I /watch.py >/dev/null \
  && docker run --rm --network "container:$WATCH" --cap-add NET_ADMIN --entrypoint ip nessnetwork/ness-link addr add "$GATEWAY/24" dev eth0 \
  || stop "could not start $WATCH"

up() {   # hub a|b, services. One that does not start is noted; the test goes on
  local h="$1" s; shift
  for s in "$@"; do
    [ -n "${broken[$s]:-}" ] && continue
    dc "$h" up -d --no-build --no-deps "$s" > "$DIR/up-$h-$s.log" 2>&1 || echo "$s it does not start: $(tail -1 "$DIR/up-$h-$s.log")" >> "$DIR/broken"
  done
}
# python in the network of hub a|b, on the suite's image; the program comes on stdin
net_py() { local h="$1"; shift; docker run --rm -i --network "container:nesscut-$h-lbrtynet" --entrypoint python nessnetwork/ness-suite -I - "$@"; }

echo "[cut] starting two hubs"
: > "$DIR/broken"
up a lbrtynet; up b lbrtynet
for h in a b; do
  net_py "$h" <<'PY' || stop "hub $h still reaches an outside host, or has no network: the cut is not complete"
import socket, sys
from concurrent.futures import ThreadPoolExecutor
def reached(a):
    try: socket.create_connection(a, 3).close(); return a
    except OSError: return None
hosts = [("1.1.1.1", 443), ("8.8.8.8", 53), ("9.9.9.9", 443), ("github.com", 443), ("www.debian.org", 443)]
got = [a for a in ThreadPoolExecutor(5).map(reached, hosts) if a]
sys.exit(f"reached {got}" if got else 0)
PY
done
probes="$(docker logs "$WATCH" 2>/dev/null)"   # asked for by the check above, not by a hub
grep -q '1.1.1.1:443' <<< "$probes" || stop "$WATCH does not see what the hubs send outside"

# --- a NESS coin for this run: the hub's own rules, and a publisher key that is gone afterwards
key="$(docker run --rm --network none --entrypoint privateness-cli nessnetwork/privateness addressGen -n 1 2>/dev/null)"
field() { sed -n "s/.*\"$1\": \"\\(.*\\)\".*/\\1/p" <<< "$key"; }
toml() {   # signature of the first block
  sed -e "s/^genesis_address_str.*/genesis_address_str = \"$(field address)\"/" \
      -e "s/^blockchain_pubkey_str.*/blockchain_pubkey_str = \"$(field public_key)\"/" \
      -e "s/^genesis_signature_str.*/genesis_signature_str = \"$1\"/" privateness/ness.toml > "$DIR/ness.toml"
}
if [ -z "${broken[privateness]:-}" ]; then
  toml "$(printf '0%.0s' $(seq 130))"
  sig="$(timeout 20 docker run --name nesscut-sign --network none -e PRIVATENESS_PORT_RPC=46660 -e PRIVATENESS_PORT_P2P=46606 \
    -v "$DIR/ness.toml:/etc/ness-node/ness.toml:ro" nessnetwork/privateness --block-publisher \
    --blockchain-secret-key="$(field secret_key)" --log-level=info 2>&1 | sed -n '/Genesis block signature=/{s/.*signature=\([0-9a-f]*\).*/\1/p;q}')"
  docker rm -f nesscut-sign >/dev/null 2>&1
  if [ "${#sig}" = 130 ]; then toml "$sig"; else broken[privateness]="the node does not sign a first block"; fi
  sed -i.tmp "s|^CUT_NESS_ARGS=.*|CUT_NESS_ARGS=--block-publisher --blockchain-secret-key=$(field secret_key)|" "$DIR/a.env"
fi

# --- everything else, in the order the hub starts it
emc() { docker exec "nesscut-$1-emercoin-core" emercoin-cli -regtest -rpcport="$EMERCOIN_PORT_RPC" -rpccookiefile=/data/.cookie "${@:2}"; }
within() { local t=$((SECONDS + $1)); shift; until "$@" >/dev/null 2>&1; do [ "$SECONDS" -lt "$t" ] || return 1; sleep 1; done; }
up a emercoin-core ness-relay ness-link &
up b emercoin-core ness-link &
wait
within 40 emc a getblockcount && within 40 emc b getblockcount \
  || stop "Emercoin does not answer: $(docker logs --tail 3 "$A-emercoin-core" 2>&1 | tail -1)"
to="$(emc a getnewaddress)"
emc a generatetoaddress 40 "$to" >/dev/null || stop "Emercoin makes no blocks on its test chain"
# what hub A publishes: the link's two lines as they would stand in the real record, a DNS name, the resolver's settings
ids="$(docker exec -u 1000 "$A-ness-link" ness-link id), $(docker exec -u 1000 "$B-ness-link" ness-link id)"
relay="$IP_A:$NESS_RELAY_PORT/$(docker exec -u 1000 "$A-ness-relay" ness-link relay-id)"
emc a name_new dpo:PrivateNESS.Network "NESS-link-relays=$relay"$'\n'"NESS-link-nodes=$ids" 30 >/dev/null
emc a name_new dns:nesscut.emc "A=$IP_A" 30 >/dev/null
emc a name_new ness:dns-reverse-proxy-config 'DAEMON_ARGS="-route .emc=127.0.0.1:5335"' 30 >/dev/null
docker run --rm --network none --user 0 --entrypoint sh nessnetwork/ssh-gateway -c \
  'ssh-keygen -q -t ed25519 -N "" -C "" -f /tmp/k; cat /tmp/k.pub /tmp/k' > "$DIR/ssh" || stop "could not make an SSH key"
head -1 "$DIR/ssh" > "$DIR/ssh.pub"; tail -n +2 "$DIR/ssh" > "$DIR/ssh.key"; rm -f "$DIR/ssh"; chmod 600 "$DIR/ssh.key"
emc a name_new ssh:nesscut "$(cat "$DIR/ssh.pub")" 30 >/dev/null
emc a generatetoaddress 1 "$to" >/dev/null
up a chain-gate & up b chain-gate & wait
rest="ness-link-record privateness ness-suite pyuheprng-privatenesstools dns-reverse-proxy ssh-gateway skywire yggdrasil i2p-yggdrasil doom"
# shellcheck disable=SC2086
up a $rest &
# shellcheck disable=SC2086
up b $rest &
wait
while read -r s why; do broken[$s]="$why"; done < "$DIR/broken"

# --- one line per part. The checks run side by side; the lines come in this order.
line() { printf "  \\033[$1m%-10s\\033[0m %-12s %s\n" "$2" "$3" "$(cut -c1-200 <<< "$4")"; }
restarts() { docker inspect -f '{{.RestartCount}}' "$B-$1" 2>/dev/null || echo 0; }
# part, its service, seconds to wait, what works, then the check. The last line a check prints is what is wrong.
part() {
  local name="$1" svc="$2" t=$((SECONDS + $3)) good="$4" out; shift 4
  if [ -n "${broken[$svc]:-}" ]; then line 31 "does not" "$name" "${broken[$svc]}"; return 1; fi
  until out="$("$@" 2>&1)"; do
    if [ "$(restarts "$svc")" -ge 3 ]; then
      line 31 "does not" "$name" "it stops again and again: $(docker logs "$B-$svc" 2>&1 | grep -iE 'error|fatal|not found|panic|cannot|could|read-only' | head -1)"; return 1
    fi
    if [ "$SECONDS" -ge "$t" ]; then line 31 "does not" "$name" "$(tail -1 <<< "$out")"; return 1; fi
    sleep 2
  done
  line 32 works "$name" "$good"
}
runs=()
check() { part "$@" > "$DIR/line-${#runs[@]}" & runs+=("$!"); }

c_lbrty() { net_py a "$IP_B" <<'PY'
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3)
s.sendto(b"LBRTY PEERS", ("127.0.0.1", 42424))
got = s.recv(2048).decode()
sys.exit(0 if f" {sys.argv[1]}:" in got else f"hub A does not list hub B: {got}")
PY
}
c_emercoin() { emc b name_show dns:nesscut.emc | grep -qF "\"A=$IP_A\"" || { echo "hub B does not read the name that hub A registered"; return 1; }; }
# from inside hub B's network, where every layer sits: what the chain gate gives and what it refuses
c_gate() { net_py b "$CHAIN_GATE_PORT" "$EMERCOIN_PORT_RPC" "$GATE_TOKEN" <<'PY'
import base64, json, sys, urllib.error, urllib.request
gate, core, token = sys.argv[1:]
def ask(port, method, params=(), login="reader:none"):
    r = urllib.request.Request(f"http://127.0.0.1:{port}/", json.dumps({"id": 1, "method": method, "params": list(params)}).encode(),
                               {"Authorization": "Basic " + base64.b64encode(login.encode()).decode()})
    try: return urllib.request.urlopen(r, timeout=8).status
    except urllib.error.HTTPError as e: return e.code
if ask(gate, "name_show", ["dns:nesscut.emc"]) != 200: sys.exit("the chain gate does not read a name")
if ask(core, "getblockcount") != 401: sys.exit("Emercoin answers without its password")
for m, p in (("getbalance", []), ("dumpprivkey", ["x"]), ("listunspent", []), ("sendtoaddress", ["x", 1]), ("name_new", ["dns:evil", "x", 1])):
    for login in ("reader:none", "writer:" + token):
        if ask(gate, m, p, login) != 403: sys.exit(f"the chain gate lets {m} through")
if ask(gate, "name_new", ["ssh:x", "x", 1]) != 403: sys.exit("a reader may write names")
PY
}
c_entropy() { docker exec "$B-pyuheprng-privatenesstools" /usr/local/bin/healthcheck.sh; }
page() { net_py b "$1" <<'PY'
import re, sys, urllib.request
t = urllib.request.urlopen(sys.argv[1], timeout=8).read().decode("utf8", "replace")
out = re.findall(r"<(?:script|link|img|iframe)\b[^>]*?(?:src|href)=[\"']?((?:https?:)?//[^\"' >]+)", t)
sys.exit(f"the page answers, but takes parts from {out[0]}" if out else 0)
PY
}
c_suite() { page "http://127.0.0.1:$SUITE_HTTP_PORT/console" && net_py b "$SUITE_HTTP_PORT" <<'PY'
import json, sys, urllib.request
c = json.load(urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/console/status", timeout=8))["components"]
s = {k: c.get(k, {}).get("state") for k in ("emercoin", "entropy")}
sys.exit(0 if set(s.values()) == {"live"} else f"the console answers, but shows {s}")
PY
}
c_doom() { page http://127.0.0.1:8787/; }
c_link() {
  local s; s="$(docker exec "$B-ness-link" ness-link status 2>&1)"
  grep -qE '^NESS link: [1-9][0-9]* linked' <<< "$s" || { head -1 <<< "$s"; return 1; }
}
ness() { docker exec "nesscut-$1-privateness" privateness-cli "${@:2}"; }
head_of() { ness "$1" status 2>/dev/null | sed -n 's/^ *"seq": \([0-9]*\).*/\1/p; s/^ *"block_hash": "\([0-9a-f]*\)".*/\1/p' | paste -sd' ' -; }
paid=0
c_ness() {   # hub B pays; only the publisher on hub A can put that into a block, and hub B must get the block
  local a b
  [ "$paid" = 1 ] || { ness b distributeGenesis "$(field secret_key)" >/dev/null 2>&1 && paid=1; }
  a="$(head_of a)" b="$(head_of b)"
  [ "${b%% *}" = 1 ] && [ "$a" = "$b" ] || { echo "the payment is in no common block: hub A is at block ${a%% *}, hub B at ${b%% *}"; return 1; }
}
c_dns() {
  local r; r="$(docker run --rm --network "container:$B-lbrtynet" --entrypoint dig nessnetwork/dns-reverse-proxy +short +time=2 +tries=1 -p "$DNS_PORT" @127.0.0.1 nesscut.emc A 2>&1)"
  [ "$r" = "$IP_A" ] || { echo "hub B's resolver does not know a name that is in Emercoin"; return 1; }
}
# a login at hub A's gateway: whom it lets in, and what that person can reach from there
login() {   # user, key file
  docker run --rm --network "$NET-ssh" --user 0 -v "$DIR:/k:ro" --entrypoint sh nessnetwork/ssh-gateway -c \
    "cp /k/$2 /tmp/key && chmod 600 /tmp/key && ssh -i /tmp/key -p 2222 -o BatchMode=yes -o ConnectTimeout=4 -o StrictHostKeyChecking=no \
     -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR $1@$IP_SSH_A 'id -un; for p in $EMERCOIN_PORT_RPC $CHAIN_GATE_PORT $PRIVATENESS_PORT_RPC $SUITE_HTTP_PORT; do \
     for h in 127.0.0.1 $IP_A; do (echo > /dev/tcp/\$h/\$p) 2>/dev/null && echo reaches \$h:\$p; done; done; ls /data 2>/dev/null; true'" 2>&1
}
c_ssh() {
  local r
  r="$(login ness ssh.key)"; [ "$r" = ness ] || { echo "a login with the key from Emercoin: $(tail -1 <<< "$r")"; return 1; }
  r="$(login root ssh.key)"; grep -q 'Permission denied' <<< "$r" || { echo "root may log in"; return 1; }
}
c_skywire() {
  local pk; pk="$(docker exec "$A-skywire" skywire cli visor pk 2>/dev/null | grep -oE '0[23][0-9a-f]{64}' | head -1)"
  [ -n "$pk" ] && docker exec "$B-skywire" skywire cli visor ping "$pk" 2>/dev/null | grep -qE '[0-9]ms' || { echo "hub B's visor does not reach hub A's"; return 1; }
}
c_ygg() {
  if [ "$YGG_IF" = none ]; then
    docker exec "$B-yggdrasil" yggdrasilctl -endpoint=unix:///run/yggdrasil.sock getpeers 2>/dev/null | grep -q "tls://$IP_A:9001.*Up" || { echo "hub B is not linked to hub A"; return 1; }
    return 0
  fi
  local ip; ip="$(docker exec "$A-yggdrasil" yggdrasilctl -endpoint=unix:///run/yggdrasil.sock getself 2>/dev/null | grep -oE '\b2[0-9a-f]{2}:[0-9a-f:]+' | head -1)"
  [ -n "$ip" ] && docker exec "$B-yggdrasil" ping -6 -c 1 -W 2 "$ip" >/dev/null 2>&1 || { echo "hub B does not reach hub A's address ${ip:-(it has none)}"; return 1; }
}
c_i2p() { [ -n "$(docker exec "$B-i2p-yggdrasil" find / -xdev -name 'routerInfo-*.dat' 2>/dev/null | head -1)" ] || { echo "hub B's router knows no other router"; return 1; }; }

echo "[cut] every outside host is blocked; two hubs, one line per part"
check "LBRTYnet"    lbrtynet 20 "the hubs find each other (on one local network)" c_lbrty
check "Emercoin"    emercoin-core 20 "hub B reads a name that hub A registered" c_emercoin
check "Chain gate"  chain-gate 20 "every layer reads the chain, none gets at the wallet or another's names" c_gate
check "Entropy"     pyuheprng-privatenesstools 60 "hub B's feeder is seeded, bound to its own Emercoin node" c_entropy
check "NESS Suite"  ness-suite 40 "the console answers, sees Emercoin and entropy, takes nothing from outside" c_suite
check "NESS link"   ness-link 90 "the hubs meet over hub A's relay, found in dpo:PrivateNESS.Network" c_link
check "NESS node"   privateness 90 "a payment made at hub B is in a block on both hubs, over the link" c_ness
check "DNS"         dns-reverse-proxy 20 "hub B's resolver answers for a name in Emercoin" c_dns
check "SSH gateway" ssh-gateway 20 "the key in Emercoin opens hub A's gateway, and nothing of the hub behind it" c_ssh
check "Skywire"     skywire 45 "hub B's visor reaches hub A's" c_skywire
ygg_good="hub B reaches hub A's Yggdrasil address"; [ "$YGG_IF" != none ] || ygg_good="the hubs are linked (addresses not checked: no IPv6 on this machine)"
check "Yggdrasil"   yggdrasil 20 "$ygg_good" c_ygg
check "I2P"         i2p-yggdrasil 30 "hub B's router knows another router" c_i2p
check "DOOM"        doom 20 "the lobby answers and takes nothing from outside" c_doom

bad=0
for i in "${!runs[@]}"; do wait "${runs[$i]}" || bad=$((bad + 1)); cat "$DIR/line-$i"; done

asked="$(docker logs "$WATCH" 2>/dev/null | grep -vxF "$probes" | cut -d' ' -f3- | sort -u)"
if [ -n "$asked" ]; then
  echo "[cut] outside hosts the hubs asked for, in vain:"
  # Emercoin asks a long list of strangers' STUN servers for its own address
  stun="$(grep -c '^stun' <<< "$asked")"
  { grep -v '^stun' <<< "$asked"; [ "$stun" = 0 ] || echo "and $stun STUN servers"; } | paste -sd' ' - | fold -s -w 110 | sed 's/^/  /'
fi
echo "[cut] $((${#runs[@]} - bad)) of ${#runs[@]} parts work without the outside, $bad do not"
exit "$bad"
