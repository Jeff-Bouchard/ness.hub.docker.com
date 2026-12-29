#!/usr/bin/env bash
# deploy-ness.sh — deploy the NESS essential stack: LBRTYnet, Emercoin Core, entropy (UHE-PRNG +
# RC4OK), NESS Suite. Bash: Linux and Git Bash on Windows.
#
#   ./deploy-ness.sh            DO IT ALL, one command, nothing to remember:
#                                 1. updates this clone to GitHub master (fast-forward, when safe)
#                                 2. checks the machine and lists what it can fix (packages, venvs,
#                                    emercoin.conf ports, Yggdrasil, Skywire, LBRTYnet, kernel flags,
#                                    swap); asks once: Enter = fix all (sudo asks your password once)
#                                 3. the console stays on this machine; without a screen, ./ness opens it from afar, encrypted
#                                 4. deploys: Docker/Podman if one is running, otherwise native
#                                 5. tests what runs and prints the console address
#   Options, only if you want something else:
#   --yes                       fix everything without asking     --no-update   do not pull from GitHub
#   --fix-only                  steps 1-2 only: update and fix this machine, deploy nothing
#   --native / --docker         force native / containers (--docker with no Docker: installs it)
#   --hand                      what the one-line install runs: layer by layer, in plain words, with a page
#                               that shows how far it is. One question, one password, nothing else. Without a
#                               screen (SSH, Raspberry Pi) all in the terminal, then ./ness is your screen
#   --assemble                  layer by layer: prove each one before the next starts (./assemble.sh)
#   (--doctor is still accepted: it is what every run does now)
#
# Safe to run again and again over itself: every run is a repair. It makes the scripts executable,
# strips Windows line endings, frees or moves held ports (systemctl stop / docker stop / next free
# 466xx port), removes stale or stuck containers (volumes kept), deploys, and waits for health,
# recreating once whatever is still unhealthy. Two runs at once: the second waits for the first.
set -uo pipefail
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HUB"

MODE=auto DOCTOR_YES=0 UPDATE=1 FIXONLY=0 ASSEMBLE=0 HAND=0
for a in "$@"; do
  case "$a" in
    --lan) echo "[ness] --lan is gone: it sent the console over your network in clear. It stays on this machine; ./ness opens it from another one, encrypted" >&2 ;;
    --loopback) ;;                                  # always so now
    --native|--docker) MODE="$a" ;;
    --doctor|doctor|--repair|repair|--all|all) ;;   # what every run does
    -y|--yes) DOCTOR_YES=1 ;;
    --no-update) UPDATE=0 ;;
    --fix-only) FIXONLY=1 ;;
    --assemble) ASSEMBLE=1 ;;
    --hand) HAND=1 ;;
    -h|--help) sed -n '2,/^set /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "usage: $0 [--yes] [--no-update] [--fix-only] [--assemble] [--hand] [--native | --docker]"; exit 2 ;;
  esac
done

say()  { printf '\033[1;36m[ness]\033[0m %s\n' "$*"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$*"; }
ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; }
die()  { printf '  \033[31m✗\033[0m %s\n' "$*"; exit 1; }
step() { printf '\n\033[1;35m[%s/5]\033[0m \033[1m%s\033[0m\n' "$1" "$2"; }

# The last screen: where the console is.
finale() {
  local url; url="$(ness_suite_url)"
  if [ "$HAND" = 1 ]; then
    hand all done "$url"; return
  fi
  step 5 "NESS is up"
  printf '\n  \033[1;32mConsole:\033[0m  \033[1m%s\033[0m\n' "$url"
  echo "  Open it in a browser on this machine. No screen here? Type ./ness: it opens NESS on your phone or computer."
  echo
  if [ -n "$(ness_skywire_bin)" ]; then
    echo "  From anywhere: open the console, card \"From anywhere\", Pair my phone. Your phone joins over"
    echo "  Skywire as this node's owner: no port forwarding, no account, nothing to install."
  fi
  echo "  Every day:  ./menu      Something off?  ./deploy-ness.sh   (same command: it repairs)"
  echo
}

. "$HUB/lib/ports.sh"  || die "lib/ports.sh missing — is this the whole hub?"
. "$HUB/lib/repair.sh" || die "lib/repair.sh missing — is this the whole hub?"
. "$HUB/lib/secrets.sh" || die "lib/secrets.sh missing — is this the whole hub?"
. "$HUB/lib/doctor.sh" || die "lib/doctor.sh missing — is this the whole hub?"
. "$HUB/lib/hand.sh" || die "lib/hand.sh missing — is this the whole hub?"

# --hand talks to a person: without one it is a plain run
if [ "$HAND" = 1 ] && ! { : </dev/tty; } 2>/dev/null; then HAND=0; fi
if [ "$HAND" = 1 ]; then
  ASSEMBLE=1
  if [ -z "${NESS_HAND:-}" ] && kill -0 "$(cat "$HUB/.ness-deploy.lock/pid" 2>/dev/null || echo x)" 2>/dev/null; then hand_tell "  $(hand_word already)"; exit 1; fi
  hand_hello || die "cannot write in ${NESS_HOME:-$HOME/.ness}"
  trap hand_over EXIT
  hand_password || exit 1
  exec >> "$NESS_HAND/log" 2>&1
fi

if [ "$UPDATE" = 1 ] && [ -z "${NESS_HUB_UPDATED:-}" ]; then
  step 1 "updating the hub from GitHub"
  ness_hub_update "$HUB"
  if [ $? = 10 ]; then ness_fix_files "$HUB"; export NESS_HUB_UPDATED=1; exec bash "$HUB/deploy-ness.sh" "$@"; fi
fi
ness_lock "$HUB" || exit 1
[ "$HAND" = 0 ] || trap 'hand_over; rm -rf "$HUB/.ness-deploy.lock"' EXIT
ness_fix_files "$HUB"

E="" RT=""        # compose command, and the engine CLI (docker | podman), maybe behind sudo
engine() {
  local pre=""
  if command -v docker >/dev/null 2>&1; then
    if ! docker info >/dev/null 2>&1; then
      # not in the docker group yet (the doctor adds you; it takes effect at next login): use sudo meanwhile
      if ness_sudo docker info >/dev/null 2>&1; then pre="sudo"; fi
    fi
    # Docker on Windows can be set to Windows containers: ours are Linux
    if [ -n "$pre" ] || [ "$(docker info -f '{{.OSType}}' 2>/dev/null)" = linux ]; then
      RT="${pre:+$pre }docker"
      if $RT compose version >/dev/null 2>&1; then E="$RT compose"; return 0; fi
      # the old docker-compose 1.x (Debian 12's package) cannot read the hub's file
      if ness_compose_two; then E="${pre:+$pre }docker-compose"; return 0; fi
      warn "Docker runs, but without a compose the hub can use (2.0 or newer)"
    fi
  fi
  if command -v podman >/dev/null 2>&1 && podman info >/dev/null 2>&1; then
    RT=podman
    if command -v podman-compose >/dev/null 2>&1; then E="podman-compose"; return 0; fi
    if podman compose version >/dev/null 2>&1; then E="podman compose"; return 0; fi
  fi
  return 1
}

# Containers, or directly on this machine? Decided once, before anything is installed. Whoever has NESS already keeps it the way it is.
# New: in containers, with all its parts. Only a computer of one's own without a screen gets it directly, for only so can it earn.
IN_DOCKER=""
in_docker() {
  if [ -z "$IN_DOCKER" ]; then
    IN_DOCKER=no
    case "$MODE" in
      --docker) IN_DOCKER=yes ;;
      auto)
        if ! engine >/dev/null 2>&1; then :
        elif [ -n "$(ness_containers -q)" ]; then IN_DOCKER=yes
        elif [ "$(systemctl is-enabled ness-start 2>/dev/null)" = enabled ]; then :
        elif [ -n "$(ness_containers -aq)" ] || ! ness_headless || ness_virtual; then IN_DOCKER=yes; fi ;;
    esac
  fi
  [ "$IN_DOCKER" = yes ]
}
ness_containers() { $RT ps "$1" --filter "label=com.docker.compose.project=$(ness_project "$HUB")" 2>/dev/null; }
ness_containers_off() {      # directly on this machine from now on: what runs in containers stops, all of it. Their data stays
  local c
  ! systemctl is-enabled -q ness-containers 2>/dev/null || ness_sudo systemctl disable --now ness-containers >/dev/null 2>&1
  engine >/dev/null 2>&1 || return 0
  c="$(ness_containers -q)"; [ -n "$c" ] || return 0
  say "NESS runs in containers here: they stop, for it goes directly on this machine now (their data stays)"
  $RT stop $c >/dev/null || die "the containers do not stop; both at once would want the same ports"
}

why_no_engine() {
  if [ "$MODE" = auto ] && [ -n "$E" ]; then say "directly on this machine, not in Docker, though it is here (./deploy-ness.sh --docker does that)"; return; fi
  if [ "$MODE" = auto ]; then say "no Docker/Podman the hub can use here — deploying natively (that is the default without one)"; return; fi
  if command -v docker >/dev/null 2>&1; then warn "Docker is installed but not running (./deploy-ness.sh --docker starts it)"
  elif command -v podman >/dev/null 2>&1; then warn "Podman is installed but not answering"
  else warn "no Docker or Podman on this machine (./deploy-ness.sh --docker installs it)"; fi
}


native() {
  say "deploying natively (no containers) with ./ness-native.sh"
  ness_ports_load "$HUB" || die "fix the ports above in .env, then rerun"
  ness_containers_off
  hand_leave
  local rc=0
  if [ "$ASSEMBLE" = 1 ]; then bash "$HUB/ness-native.sh" install && ASSEMBLE_NATIVE=1 bash "$HUB/assemble.sh" || rc=1
  else bash "$HUB/ness-native.sh" up || rc=$?; fi
  step 4 "checking what runs"
  bash "$HUB/ness-native.sh" status
  ness_bind_load "$HUB" >/dev/null 2>&1
  [ "$rc" = 0 ] && finale || warn "some parts did not start (above); run ./deploy-ness.sh again — it repairs"
  exit "$rc"
}

CORE=(lbrtynet emercoin-core chain-gate pyuheprng-privatenesstools ness-suite)

containers() {
  ness_secrets_load "$HUB" || die "could not prepare the RPC secrets in .env"
  ness_ports_load "$HUB" || die "fix the ports above in .env, then rerun"
  say "repair: containers left by older deploys, or stuck"
  ness_containers_repair "$RT"
  ness_native_off
  say "repair: host ports (466xx)"
  if ! ness_ports_resolve_all "$RT"; then
    die "a port could not be freed or moved (above); nothing deployed"
  fi
  ness_ports_load "$HUB" >/dev/null 2>&1   # pick up any port that moved
  hand_leave
  if [ "$ASSEMBLE" = 1 ]; then
    say "images are built on this machine, layer by layer (first time: several minutes; 32-bit ARM: hours)"
    COMPOSE="$E" ENGINE="$RT" bash "$HUB/assemble.sh" || exit 1
    finale; exit 0
  fi
  say "deploying with $E: ${CORE[*]}"
  say "images are built on this machine from the hub's Dockerfiles (first time: several minutes;"
  say "  32-bit ARM builds Emercoin from source — hours on a Pi 3B)"
  # --remove-orphans: drops containers of services no longer in the stack (softether-vpn)
  if ! $E up -d --build --remove-orphans "${CORE[@]}"; then
    warn "compose up failed — repairing once more and retrying"
    ness_containers_repair "$RT"; ness_ports_resolve_all "$RT" >/dev/null 2>&1; ness_ports_load "$HUB" >/dev/null 2>&1
    $E up -d --build --remove-orphans "${CORE[@]}" || die "compose up failed twice — the error is above; run ./deploy-ness.sh again (it repairs)"
  fi
  say "waiting for the stack to be healthy"
  local left
  if ! left="$(ness_wait_healthy "$RT" 300 "${CORE[@]}")"; then
    warn "not healthy yet:$left — recreating them once"
    # shellcheck disable=SC2086
    $E up -d --force-recreate --no-deps $left
    if ! left="$(ness_wait_healthy "$RT" 300 "${CORE[@]}")"; then
      for s in $left; do warn "$s, last log lines:"; $RT logs --tail 8 "$s" 2>&1 | sed 's/^/      /'; done
      $E ps "${CORE[@]}"
      die "still not healthy:$left — run ./deploy-ness.sh again (it repairs)"
    fi
  fi
  $E ps "${CORE[@]}"
  ok "stack healthy"
  step 4 "end-to-end test against the running stack"
  bash "$HUB/e2e-test.sh" || die "end-to-end test failed (above)"
  finale
}

ness_ports_load "$HUB" >/dev/null 2>&1 || true
step 2 "checking this machine"
doctor_scan
if [ "$HAND" = 1 ]; then
  hand_ask ${DOC_DESC[@]+"${DOC_DESC[@]}"} || exit 1
  DOCTOR_YES=1; hand_earn; hand_page; hand setup now
fi
doctor_fix
ness_earn_apply || warn "Skywire: earning could not be set up. Run this again, or type ./ness"
ness_fix_files "$HUB"
if [ "$FIXONLY" = 1 ]; then ok "machine checked (--fix-only: nothing deployed)"; exit 0; fi
step 3 "deploying"
case "$MODE" in
  --native) native ;;
  --docker)
    if engine; then containers; else why_no_engine; die "nothing deployed. Native instead: ./deploy-ness.sh --native"; fi ;;
  auto)
    if in_docker; then containers; else why_no_engine; native; fi ;;
esac
