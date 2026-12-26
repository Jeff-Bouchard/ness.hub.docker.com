#!/usr/bin/env bash
# e2e-test.sh — end-to-end check of the RUNNING containers stack, against the real services.
# Nothing is started, stopped or faked here: run ./deploy-ness.sh first, then this.
#   ./e2e-test.sh            essential stack (lbrtynet, emercoin-core, entropy, ness-suite)
#   ./e2e-test.sh --all      also every other service defined in docker-compose.yml
# Ports come from lib/ports.sh (466xx, never stock). Exit code = number of failures.
set -uo pipefail
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HUB"
. "$HUB/lib/ports.sh"; ness_ports_load "$HUB" || exit 1
. "$HUB/lib/secrets.sh"; ness_secrets_load "$HUB" >/dev/null || exit 1

if docker info >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then E="docker compose"; R=docker
elif podman info >/dev/null 2>&1; then E="podman compose"; R=podman
else echo "[e2e] no running Docker/Podman — the native stack is checked by: ./ness-native.sh status"; exit 1; fi

fails=0
pass() { printf '  \033[32mPASS\033[0m %s\n' "$*"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$*"; fails=$((fails + 1)); }
skip() { printf '  \033[33mSKIP\033[0m %s\n' "$*"; }

health() { $R inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$1" 2>/dev/null; }

echo "[e2e] containers"
svcs="lbrtynet emercoin-core chain-gate pyuheprng-privatenesstools ness-suite"
[ "${1:-}" = --all ] && svcs="$($E config --services 2>/dev/null | tr '\n' ' ')"
for s in $svcs; do
  h="$(health "$s")"
  case "$h" in
    healthy|running) pass "$s $h" ;;
    "") fail "$s not created" ;;
    *) fail "$s $h"; $R logs --tail 5 "$s" 2>&1 | sed 's/^/        /' ;;
  esac
done

echo "[e2e] Emercoin Core (through the chain gate, as the layers above ask it)"
if out="$($R exec ness-suite python -c "
import base64,json,os,urllib.request
u='http://127.0.0.1:'+os.environ['EMERCOIN_RPC_URL'].rsplit(':',1)[1]
r=urllib.request.Request(u,json.dumps({'method':'getnetworkinfo','params':[],'id':1}).encode())
r.add_header('Authorization','Basic '+base64.b64encode((os.environ['EMERCOIN_RPC_USER']+':'+os.environ['EMERCOIN_RPC_PASS']).encode()).decode())
print(json.load(urllib.request.urlopen(r,timeout=8))['result']['subversion'])" 2>&1)"; then
  pass "getnetworkinfo: $out through chain-gate on port $CHAIN_GATE_PORT"
else fail "Emercoin RPC: $(echo "$out" | tail -1)"; fi
if (exec 3<>"/dev/tcp/127.0.0.1/$EMERCOIN_PORT_P2P") 2>/dev/null; then
  pass "Emercoin P2P accepts connections on $EMERCOIN_PORT_P2P (published by lbrtynet)"
else fail "Emercoin P2P not reachable on $EMERCOIN_PORT_P2P"; fi

echo "[e2e] entropy (UHE-PRNG + RC4OK feeder status, written by the real feeder)"
if st="$($R exec ness-suite cat /run/nessentropy/status.json 2>/dev/null)" && [ -n "$st" ]; then
  echo "$st" | grep -q '"level": *"seed-bound"' && pass "feeder: $(echo "$st" | tr -d '\n' | cut -c1-140)" || fail "feeder status not ok: $(echo "$st" | tr -d '\n' | cut -c1-140)"
else fail "no /run/nessentropy/status.json yet"; fi

echo "[e2e] NESS Suite console"
# Statuses: asked from inside the suite's own network (a loopback peer), the way the box sees itself.
# From the host, a LAN-bound console (SUITE_BIND=lan) answers statuses to LAN clients only.
inside() { $R exec ness-suite python -c "
import sys,urllib.request
r=urllib.request.Request('http://127.0.0.1:'+__import__('os').environ['HTTP_PORT']+'/api/console/status')
if len(sys.argv)>1: r.add_header('Host', sys.argv[1])
print(urllib.request.urlopen(r,timeout=8).read().decode())" "$@" 2>/dev/null; }
if js="$(inside)" && [ -n "$js" ]; then
  if echo "$js" | grep -q '"emercoin":{"state":"live"'; then pass "console sees emercoin live"; else fail "console does not show emercoin live: $(echo "$js" | cut -c1-160)"; fi
  if echo "$js" | grep -q '"entropy":{"state":"live"'; then pass "console sees entropy live"; else fail "console does not show entropy live"; fi
else fail "console not answering inside ness-suite"; fi
evil="$(inside evil.example)"
if echo "$evil" | grep -q '"components":{}'; then pass "foreign Host header gets no statuses (DNS rebinding refused)"
else fail "foreign Host header was answered with statuses"; fi
code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "$(ness_suite_url)")"
if [ "$code" = 200 ]; then pass "published: $(ness_suite_url) serves the console (SUITE_BIND=$SUITE_BIND)"
else fail "$(ness_suite_url) answered HTTP $code"; fi
if [ "$SUITE_BIND" != loopback ]; then
  st="$(curl -fsS --max-time 8 "http://$SUITE_BIND_ADDR:$SUITE_HTTP_PORT/api/console/status")"
  # from this box the kernel NATs the call, so the peer is this box's own LAN IP (inside the subnet)
  if echo "$st" | grep -q '"emercoin":{"state":"live"'; then pass "LAN address answers statuses to this box (its own LAN IP is in $CONSOLE_TRUST_LAN)"
  else fail "LAN address gave this box no statuses: $(echo "$st" | cut -c1-120)"; fi
  # another container on this host reaches the LAN address through Docker's proxy (the gateway): refused
  img="$($R inspect -f '{{.Config.Image}}' ness-suite 2>/dev/null)"
  if [ -n "$img" ] && oc="$($R run --rm --network bridge --entrypoint python "$img" -c "
import urllib.request; print(urllib.request.urlopen('http://$SUITE_BIND_ADDR:$SUITE_HTTP_PORT/api/console/status',timeout=8).read().decode())" 2>/dev/null)"; then
    if echo "$oc" | grep -q '"components":{}'; then pass "another container on this host gets no statuses"
    else fail "another container on this host was answered with statuses"; fi
  fi
fi

echo "[e2e] LBRTYnet peer discovery (udp 42424, as the suite console sees it)"
if echo "${js:-}" | grep -q '"lbrtynet":{"state":"live"'; then
  pass "weave answers on udp 42424: $(echo "$js" | grep -o '"lbrtynet":{[^}]*}' | cut -c1-120)"
else fail "LBRTYnet not live: $(echo "${js:-}" | grep -o '"lbrtynet":{[^}]*}')"; fi

echo "[e2e] $fails failure(s)"
exit "$fails"
