#!/usr/bin/env bash
# assemble.sh — the whole hub, from the floor up: start a layer, prove it, only then the next one.
#
#   ./assemble.sh             start and prove layer after layer; stop at the first that is not proven
#   ./assemble.sh --check     start nothing, prove what runs
#
#   0  identity     Emercoin with dpo:PrivateNESS.Network, signatures (Rompel's floor), entropy, the chain gate
#   1  radio        LBRTYnet          2  tunnel  your own WireGuard, outside the hub       2.5  mesh  Skywire
#   3  names        EmerDNS           4  login   EmerSSH
#   5  trust        this hub's coin against the record
#   7  services     NESS node, NESS Suite, files
#
# No layer gets more than the one beneath gives: only Emercoin has the wallet, only the chain gate its
# login, and what each container holds is compared with the short list below. More than that: stop.
# Skywire needs others outside to join: when it cannot, that is said and the rest goes on, for nothing uses it.
# A new machine first reads Emercoin's chain (hours). This waits; stop it any time, it goes on where it was.
set -uo pipefail
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; cd "$HUB"
START=1
case "${1:-}" in "") ;; --check) START=0 ;; *) sed -n '2,/^set /p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 2 ;; esac
. "$HUB/lib/ports.sh"; ness_ports_load "$HUB" || exit 1
. "$HUB/lib/hand.sh"; [ "$START" = 1 ] || NESS_HAND=""
P="${ASSEMBLE_PREFIX:-}"      # container name prefix, for the cut test

R="${ENGINE:-}"
if [ -n "$R" ]; then :
elif [ "$(docker info -f '{{.OSType}}' 2>/dev/null)" = linux ]; then R=docker; elif ! ness_windows && sudo -n docker info >/dev/null 2>&1; then R="sudo -n docker"; elif podman info >/dev/null 2>&1; then R=podman; fi
[ -n "$R" ] && { [ "$START" = 1 ] && [ "${ASSEMBLE_NATIVE:-0}" != 1 ] || $R inspect "${P}lbrtynet" >/dev/null 2>&1; } || R=""
[ "${ASSEMBLE_NATIVE:-0}" = 1 ] && R=""
[ -z "$R" ] || [ "$START" = 0 ] || [ -n "${COMPOSE:-}" ] || $R compose version >/dev/null 2>&1 || R=""      # nothing to start containers with
if [ -n "$R" ]; then . "$HUB/lib/secrets.sh"; ness_secrets_load "$HUB" || exit 1; fi

ok()   { printf '     \033[32mproven\033[0m      %s\n' "$*"; hand "$L" proof "$*"; }
note() { printf '     \033[33mnot here\033[0m    %s\n' "$*"; IS=skip; }
stop() { printf '     \033[31mnot proven\033[0m  %s\n' "$*"; printf '\n[ness] Stopped at layer %s. Nothing above it was started.\n' "$L"; hand "$L" stop "$*"; exit 1; }
[ "$START" = 1 ] || stop() { printf '     \033[31mnot proven\033[0m  %s\n' "$*"; printf '\n[ness] Proven up to here. Layer %s is not.\n' "$L"; exit 1; }
L=""; IS=ok
layer() { [ -z "$L" ] || hand "$L" "$IS"; L="${1:-}"; IS=ok; [ -n "$L" ] || return 0; hand "$L" now; printf '\n \033[1m%-4s %s\033[0m\n' "$1" "$2"; }

up() {   # services of this layer
  [ -n "$R" ] && [ "$START" = 1 ] || return 0
  local log; log="$(mktemp)"
  COMPOSE_PROFILES=full,link,overlay ${COMPOSE:-$R compose} up -d --build --no-deps "$@" > "$log" 2>&1 || { tail -5 "$log" | sed 's/^/     /'; rm -f "$log"; stop "$* does not start"; }
  rm -f "$log"
}
in_hub() {   # python in the hub's own network, with no rights and no secret
  if [ -n "$R" ]; then
    $R run --rm -i --network "container:${P}lbrtynet" --cap-drop ALL --security-opt no-new-privileges --read-only --user 1000:1000 \
      -e CHAIN_GATE_PORT="$CHAIN_GATE_PORT" -e EMERCOIN_PORT_RPC="$EMERCOIN_PORT_RPC" -e DNS_PORT="$DNS_PORT" -e PRIVATENESS_PORT_RPC="$PRIVATENESS_PORT_RPC" \
      -e SUITE_HTTP_PORT="$SUITE_HTTP_PORT" -e NESS_TOML="$NESS_TOML" \
      --entrypoint python nessnetwork/chain-gate -I - "$@" < "$HUB/lib/assemble.py"
  else MSYS2_ENV_CONV_EXCL=NESS_TOML EMERCOIN_PORT_RPC="$RPC" PANEL="${SUITE_BIND_ADDR:-127.0.0.1}:$SKYWIRE_PORT" "$NESS_PY" -I - "$@" < "$HUB/lib/assemble.py"; fi
}
RPC=""; [ -n "$R" ] || RPC="$(bash "$HUB/ness-native.sh" rpc-port | tail -1 | tr -d '\r')"
[ -n "$R" ] || case "$RPC" in ''|*[!0-9]*) echo "[ness] cannot tell Emercoin's port" >&2; exit 1 ;; esac
export NESS_TOML; NESS_TOML="$(cat "$HUB/privateness/ness.toml")"
OPEN=""
prove() {   # proof, seconds to wait while it says "not yet" (0: as long as it takes)
  local end=$((SECONDS + ${2:-60})) out rc said=""
  while :; do
    out="$(in_hub "$1" 2>&1)"; rc=$?; out="$(tail -1 <<< "$out" | tr -d '\r')"
    [ $rc = 0 ] && { ok "$out"; return 0; }
    [ $rc = 3 ] || stop "$out"
    if [ "$START" = 0 ] && [ "${2:-60}" = 0 ]; then stop "$out"; fi
    if [ "${3:-}" = optional ] && { [ "$START" = 0 ] || [ "$SECONDS" -ge "$end" ]; }; then note "$out. Nothing above stands on it"; IS=later; OPEN="$OPEN layer $L,"; return 0; fi
    [ "${2:-60}" = 0 ] || [ "$SECONDS" -lt "$end" ] || stop "$out"
    if [ "${2:-60}" = 0 ]; then [ "$out" = "$said" ] || printf '     waiting     %s\n' "$out"; [ "$out" = "$said" ] || hand "$L" wait "$out"; said="$out"; sleep 30; else sleep 3; fi
  done
}
# what a container may hold: capabilities, networks and volumes. Anything beyond is a stop.
holds() {
  [ -n "$R" ] || return 0
  local out
  out="$($R inspect "${@/#/$P}" 2>/dev/null | P="$P" "$NESS_PY" -I -c '
import json, os, sys
MAY = {   # capabilities | its own volumes
  "emercoin-core": ("DAC_OVERRIDE", "emercoin-data"), "chain-gate": ("", "chain-gate-socket"), "keybed": ("", "keybed-home keybed-socket keybed-ask"),
  "pyuheprng-privatenesstools": ("", "nessentropy-status"), "lbrtynet": ("NET_ADMIN", "lbrtynet-conf lbrtynet-cache"),
  "skywire": ("DAC_OVERRIDE", "skywire-data"), "yggdrasil": ("NET_ADMIN", "yggdrasil-data"), "dns-reverse-proxy": ("", ""),
  "ssh-gateway": ("SETUID SETGID SYS_CHROOT", "ssh-gateway-config chain-gate-socket"), "privateness": ("", "privateness-data"),
  "ness-suite": ("", "suite-data nessentropy-status"), "ness-link": ("NET_ADMIN SETUID SETGID SETPCAP", "ness-link-data ness-link-record"),
  "ness-link-record": ("", "ness-link-record")}
P, wallet, bad = os.environ["P"], os.environ.get("EMERCOIN_RPC_PASS") or None, []
got = json.load(sys.stdin)
for c in got:
    n = c["Name"].lstrip("/")[len(P):]; h = c["HostConfig"]; caps, vols = MAY[n]
    has = {x.replace("CAP_", "") for x in h["CapAdd"] or []}
    if h["Privileged"] or "ALL" not in [x.replace("CAP_", "") for x in h["CapDrop"] or []]: bad.append(n + " keeps every right Docker gives")
    if has - set(caps.split()): bad.append(n + " also has " + " ".join(sorted(has - set(caps.split()))))
    if not any("no-new-privileges" in o for o in h["SecurityOpt"] or []): bad.append(n + " may gain rights")
    for m in c["Mounts"]:
        v = m.get("Name", "")
        if m["Type"] == "bind" and m["Destination"] != "/etc/ness-node/ness.toml": bad.append("%s reaches %s of this machine" % (n, m["Source"]))
        elif m["Type"] == "volume" and "_" in v and v.split("_", 1)[1] not in vols.split(): bad.append("%s holds the volume %s" % (n, v))
    if wallet and n != "chain-gate" and any(wallet in e for e in c["Config"]["Env"] or []): bad.append(n + " knows the wallet login")
    mode = h["NetworkMode"]
    if n == "ssh-gateway" and mode.startswith("container:"): bad.append("the SSH gateway stands in the network of the hub")
if len(got) < int(sys.argv[1]): bad.append("not all of them run")
print("; ".join(bad)); sys.exit(bool(bad))' "$#")" || stop "${out:-cannot look into $*}"
  ok "$(tr ' ' ',' <<< "$*" | sed 's/,/, /g'): no more rights than listed"
}
runs() { local s i; for s in "$@"; do for i in $(seq 40); do case "$($R inspect -f '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$P$s" 2>/dev/null)" in running\|healthy|running\|) break ;; esac; [ "$i" = 40 ] && stop "$s does not run well: $($R logs --tail 1 "$P$s" 2>&1)"; sleep 3; done; done; }

echo "[ness] the hub, layer by layer$([ -n "$R" ] || echo ' (installed on this machine, no containers)')"

layer 0 "Identity: what everything above stands on"
[ -n "$R" ] || [ "$START" = 0 ] || bash "$HUB/ness-native.sh" start-floor || stop "Emercoin, the chain gate or entropy does not start"
up lbrtynet          # the containers' common network lives in it; it is proven as layer 1
[ -z "$R" ] || runs lbrtynet
up emercoin-core chain-gate pyuheprng-privatenesstools
FLOOR='
import nacl.signing, nacl.exceptions
k = nacl.signing.SigningKey.generate(); s = k.sign(b"ness")
k.verify_key.verify(s)
for bad in (s[:-1] + bytes([s[-1] ^ 1]), bytes([s[0] ^ 1]) + s[1:]):
    try: k.verify_key.verify(bad); raise SystemExit("a forged signature passes")
    except nacl.exceptions.BadSignatureError: pass
try: nacl.signing.SigningKey.generate().verify_key.verify(s); raise SystemExit("a stranger may sign")
except nacl.exceptions.BadSignatureError: pass'
if [ -n "$R" ]; then
  runs chain-gate pyuheprng-privatenesstools
  $R exec "${P}pyuheprng-privatenesstools" python3 -c "$FLOOR" >/dev/null 2>&1 || stop "signatures"
  ok "signatures: the right key passes, a changed text, a changed signature and a stranger's key do not"
  $R exec "${P}pyuheprng-privatenesstools" python3 /app/privatenesstools/ness_entropy.py check >/dev/null 2>&1 || stop "the entropy suite fails its own check"
  $R exec "${P}pyuheprng-privatenesstools" /usr/local/bin/healthcheck.sh >/dev/null 2>&1 || stop "the entropy feeder is not seeded"
  ok "entropy: UHE-PRNG and RC4OK pass their own check, the feeder is seeded"
  holds emercoin-core chain-gate pyuheprng-privatenesstools
else
  E="${NESS_HOME:-$HOME/.ness}/entropy"; py="$E/venv/bin/python"; [ -x "$py" ] || py="$E/venv/Scripts/python.exe"
  "$py" -c "$FLOOR" >/dev/null 2>&1 || stop "signatures"
  ok "signatures: the right key passes, a changed text, a changed signature and a stranger's key do not"
  "$py" "$E/privatenesstools/ness_entropy.py" check >/dev/null 2>&1 || stop "the entropy suite fails its own check"
  ok "entropy: UHE-PRNG and RC4OK pass their own check"
fi
prove gate 60
prove chain 0
prove anchor 60

layer 1 "Radio"
if [ -z "$R" ] && ness_windows; then note "LBRTYnet has no Windows version. It runs in Docker"
else
  [ -n "$R" ] || ness_lbrty_installed || stop "LBRTYnet is not installed"
  prove radio 20
  holds lbrtynet
fi

layer 2 "Tunnel"
note "WireGuard is yours, outside the hub: nothing here to prove"

layer 2.5 "Mesh"
up skywire
if [ -n "$R" ] || [ -n "$(ness_skywire_bin)" ]; then prove panel 180 optional; else note "Skywire is not installed. Nothing above stands on it"; OPEN="$OPEN layer $L,"; fi
holds skywire

layer 3 "Names"
if [ -n "$R" ]; then up dns-reverse-proxy; prove names 60; holds dns-reverse-proxy
else note "the DNS part runs in Docker only"; fi

layer 4 "Login"
if [ -n "$R" ]; then
  up ssh-gateway; runs ssh-gateway
  $R exec "${P}ssh-gateway" sh -c '/usr/sbin/sshd -T -f /usr/local/etc/sshd_config' 2>/dev/null | "$NESS_PY" -I -c '
import sys
c = dict(l.strip().split(" ", 1) for l in sys.stdin if " " in l)
want = dict(permitrootlogin="no", passwordauthentication="no", kbdinteractiveauthentication="no", allowusers="ness", allowtcpforwarding="no", authorizedkeyscommand="/usr/sbin/emcssh %u")
sys.exit(any(c.get(k) != v for k, v in want.items()))' || stop "the SSH gateway would let others in than it should"
  ok "EmerSSH: no root, no password, no forwarding, keys from Emercoin"
  holds ssh-gateway
else note "the SSH gateway runs in Docker only"; fi

layer 5 "Trust"
prove coin 30

layer 7 "Services"
if [ -n "$R" ]; then
  up privateness ness-suite; prove node 120; prove suite 120; holds privateness ness-suite
  $R exec "${P}pyuheprng-privatenesstools" python3 - >/dev/null 2>&1 <<'PY' || stop "the file commands would send in clear"
import os, sys
os.environ["HOME"] = "/tmp"; sys.path.insert(0, "/app/privatenesstools")
from ness import Web
from NessKeys.exceptions.NodeError import NodeError
for url in ("http://1.1.1.1/", "ftp://1.1.1.1/"):
    try: Web.get(url); sys.exit(1)
    except NodeError: pass
PY
else
  [ "$START" = 0 ] || bash "$HUB/ness-native.sh" start-suite || stop "the NESS Suite does not start"
  if ness_windows; then
    printf '     \033[33mnot here\033[0m    %s\n' "your own NESS node has no Windows version yet. It runs in Docker"; hand "$L" part
  else prove node 120; fi
  prove suite 60
fi
ok "files: sealed here, never sent in clear (./files.sh)"
layer
printf '\n[ness] Every layer stands on the one beneath it%s. Console: %s\n' "${OPEN:+, except${OPEN%,} (above)}" "$(ness_suite_url)"
