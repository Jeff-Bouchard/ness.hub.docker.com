#!/usr/bin/env bash
# benji-worm.sh: create the closed capability set on Emercoin.   ness.cx
# Linux, macOS, and Windows under Git Bash. Save with LF line endings.
#
#   ./benji-worm.sh check              can this machine do it? changes nothing
#   ./benji-worm.sh setup [key.json]   signing key, salt, agent id, lists.txt
#                                      key.json: a PrivatenessTools key to upgrade
#   ./benji-worm.sh root               shows the one line for the root record
#   ./benji-worm.sh build [template]   signs every object into a new folder
#   ./benji-worm.sh publish            shows what it would write. Writes nothing
#   ./benji-worm.sh publish --really   asks, then writes to the chain
#   ./benji-worm.sh open               starts the agent's ledger, once per grant
#   ./benji-worm.sh wire               gives the keybed container this agent's id, salt
#                                      and pinned key, never the signing key, and starts it
#   ./benji-worm.sh permit < file      asks about one proposal
#   ./benji-worm.sh watch              alerts on records we did not sign
#   ./benji-worm.sh stop-all           signs the stop list with all="yes"
#
# Nothing here writes to the chain without --really and you typing the word
# out in full. It never writes the root record: that stays in your hands.
#
#   EMC_CLI      default "emercoin-cli". Extra options may follow the name
#   BENJI_HOME   default ~/.privateness-keys/benji
#   NESS_OPENSSL default "openssl". Has to be 3.5 or newer
#
# Heals its own CRLF first, so a mangled download cannot kill it.
[ -n "${BENJI_LF:-}" ] || exec env BENJI_LF=1 BENJI_HERE="$(cd "$(dirname "$0")" && pwd)" bash -c 'exec bash <(tr -d "\r" <"$0") "$@"' "$0" "$@" #

set -uo pipefail
umask 077
# Git Bash rewrites arguments that look like paths. Record names do.
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'

HERE="$BENJI_HERE"
export BENJI_HOME="${BENJI_HOME:-$HOME/.privateness-keys/benji}"
EMC_CLI="${EMC_CLI:-emercoin-cli}"
export EMC_RPC="cli:$EMC_CLI"
read -r -a CLI <<<"$EMC_CLI"
read -r -a CHAIN <<<"${BENJI_CHAIN_ARGS:-}"      # test chain only
OUT="$BENJI_HOME/objects"

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  X=$'\033[0m'; B=$'\033[1m'; D=$'\033[2m'; R=$'\033[31m'; G=$'\033[32m'; Y=$'\033[33m'
else X=""; B=""; D=""; R=""; G=""; Y=""; fi
ok(){ printf '  %s+%s %s\n' "$G" "$X" "$*"; }
hm(){ printf '  %s!%s %s\n' "$Y" "$X" "$*"; }
no(){ printf '  %sx%s %s\n' "$R" "$X" "$*" >&2; }
nn(){ printf '    %s%s%s\n' "$D" "$*" "$X"; }
die(){ no "$1"; [ -n "${2:-}" ] && nn "$2"; exit 1; }

PY=""
for p in "${BENJI_PYTHON:-}" python3 python; do
  [ -n "$p" ] && "$p" -c 'import nacl.signing' >/dev/null 2>&1 && { PY="$p"; break; }
done
benji(){ "$PY" "$HERE/benji.py" "$@" ${CHAIN[@]+"${CHAIN[@]}"} | tr -d '\r'; return "${PIPESTATUS[0]}"; }
need(){ [ -n "$PY" ] || die "no Python with pynacl" "pip install pynacl"; }
need_cli(){ command -v "${CLI[0]}" >/dev/null 2>&1 || die "no ${CLI[0]} here" "run this where your Emercoin wallet is"; }

cmd_check(){
  [ -n "$PY" ] && ok "Python with pynacl" || no "no Python with pynacl: pip install pynacl"
  "${NESS_OPENSSL:-openssl}" list -signature-algorithms 2>/dev/null | grep -q SLH-DSA-SHA2-128s && ok "openssl with SLH-DSA" || no "openssl 3.5 or newer is needed. Set NESS_OPENSSL to it"
  command -v "${CLI[0]}" >/dev/null 2>&1 && ok "${CLI[0]}" || { no "no ${CLI[0]}"; return 1; }
  local h; h=$("${CLI[@]}" getblockcount 2>/dev/null | tr -d '\r') && [ -n "$h" ] && ok "node answers, block $h" || { no "the node does not answer"; return 1; }
  [ -f "$BENJI_HOME/authority.json" ] && ok "signing key present" || hm "no signing key yet: setup"
  [ -n "$PY" ] && { benji watch --once >/dev/null && ok "root record names a signing key" || { hm "root record not ready:"; benji watch --once | sed 's/^/    /'; }; }
  return 0
}

cmd_setup(){
  need
  local line; line=$(benji init ${1:+--from-key "$1"}) || die "$line"
  ok "keys and salt in $BENJI_HOME"
  if [ ! -f "$BENJI_HOME/lists.txt" ]; then
    cp "$HERE/lists.example.txt" "$BENJI_HOME/lists.txt"
    hm "edit $BENJI_HOME/lists.txt: who and what the agent may reach. It never leaves this machine"
  fi
  hm "back up $BENJI_HOME offline. Lose it and every object has to be signed anew"
  cmd_root
}

cmd_root(){
  need
  printf '\n  Add this one line to %sdpo:PrivateNESS.Network%s, by hand:\n\n' "$B" "$X"
  benji root-line | sed 's/^/    /'
  printf '\n'; nn "until it is in a block, every check answers UNPROVEN and refuses"
}

cmd_build(){
  need; need_cli
  [ ! -e "$OUT" ] || die "$OUT exists" "publish it, or move it away first"
  benji build "${1:-$HERE/benji-worm.template.xml}" "$OUT" || { rmdir "$OUT" 2>/dev/null; exit 1; }
  nn "look at them, then: ./benji-worm.sh publish"
}

cmd_publish(){
  need; need_cli
  local really=0; [ "${1:-}" = "--really" ] && really=1
  local f name st n=0 bad=0; local -a todo=() how=()
  for f in "$OUT"/*.obj; do
    [ -f "$f" ] || die "no objects" "./benji-worm.sh build"
    IFS= read -r name < "$f"
    if ! st=$(benji state "$f" </dev/null); then no "$name  $st"; bad=$((bad+1)); continue; fi
    case "$st" in
      new|update) printf '  %s%-6s%s %s\n' "$B" "$st" "$X" "$name"; todo+=("$f"); how+=("$st") ;;
      same)       ok "$name already says this" ;;
      waiting)    hm "$name is waiting for a block" ;;
      *)          no "$name: $st"; bad=$((bad+1)) ;;
    esac
  done
  [ "$bad" = 0 ] || die "$bad object(s) refused. Nothing written"
  [ "${#todo[@]}" -gt 0 ] || { ok "nothing to write"; return 0; }
  printf '\n  %s to write. Wallet: %s EMC\n' "${#todo[@]}" "$("${CLI[@]}" getbalance 2>/dev/null </dev/null | tr -d '\r')"
  if [ "$really" = 0 ]; then nn "dry run, nothing written. For real: ./benji-worm.sh publish --really"; return 0; fi
  printf '  %sPublic, and it can never be undone.%s Type %spublish%s to go on: ' "$R" "$X" "$B" "$X"
  local word; read -r word || word=""
  [ "$word" = publish ] || die "not written"
  for n in "${!todo[@]}"; do
    f="${todo[$n]}"; IFS= read -r name < "$f"
    # name, value, days and owner come from the file, one per line
    if st=$("${CLI[@]}" -stdin "name_${how[$n]}" < "$f" 2>&1 | tr -d '\r') && [[ "$st" =~ ^[0-9a-f]{64}$ ]]; then
      ok "$name"; nn "$st"
    else
      no "$name"; nn "$st"
      die "stopped after $n written" "wait for a block, then run the same command again. It goes on where it stopped"
    fi
  done
  ok "all announced. They count once they are in a block"
}

cmd_stop_all(){
  need; need_cli
  local t; t=$(mktemp -d) || die "no temp folder"
  sed 's/<stop all="no"/<stop all="yes"/' "${1:-$HERE/benji-worm.template.xml}" > "$t/t.xml"
  benji build "$t/t.xml" "$t/o" || die "could not sign the stop list"
  [ ! -e "$OUT" ] || mv "$OUT" "$OUT.before-stop.$(date -u +%Y%m%dT%H%M%SZ)"
  mkdir -p "$OUT"; grep -lx 'worm:stop:ness' "$t"/o/*.obj | while read -r f; do cp "$f" "$OUT/01.obj"; done
  rm -rf "${t:?}"
  [ -f "$OUT/01.obj" ] || die "no stop list made"
  ok "stop list signed. It works as soon as it is announced:"
  nn "./benji-worm.sh publish --really"
}

cmd_wire(){
  local hub; hub="$(dirname "$HERE")"
  # shellcheck disable=SC1091
  . "$hub/lib/ports.sh"; ness_ports_load "$hub" || die "the hub's ports are not set" "./deploy-ness.sh"
  . "$hub/lib/secrets.sh"; ness_secrets_load "$hub" || die "the hub is not set up here" "./deploy-ness.sh"
  local -a dc; read -r -a dc <<<"${COMPOSE:-docker compose}"
  cd "$hub" || exit 1
  local out; out="$("${dc[@]}" --profile agents build -q keybed 2>&1)" || die "the keybed cannot be built" "$(tail -3 <<<"$out")"
  printf '{"agent":"%s","salt":"%s","pin":"%s"}' "$(agent)" "$(tr -d '\r\n' < "$BENJI_HOME/salt")" "$(tr -d '\r\n' < "$BENJI_HOME/worm-key.pin")" \
    | "${dc[@]}" --profile agents run --rm --no-deps -T keybed enroll 2>/dev/null || die "not wired"
  "${dc[@]}" --profile agents up -d --no-deps --no-build keybed >/dev/null 2>&1 || die "the keybed does not start" "look: docker logs keybed"
  ok "the keybed answers. The model's container gets the volume keybed-socket and nothing else, the program that asks gets keybed-ask"
}

agent(){ tr -d '\r\n' < "$BENJI_HOME/agent.id"; }
case "${1:-}" in
  check)    cmd_check ;;
  setup)    shift; cmd_setup "$@" ;;
  root)     cmd_root ;;
  build)    shift; cmd_build "$@" ;;
  publish)  shift; cmd_publish "$@" ;;
  open)     need; benji open "$(agent)" ;;
  wire)     cmd_wire ;;
  permit)   need; benji permit "$(agent)" ;;
  watch)    need; shift; benji watch "$@" ;;
  stop-all) shift; cmd_stop_all "$@" ;;
  keys)     need; benji keys ;;
  *)        sed -n '2,29p' "$HERE/benji-worm.sh" | tr -d '\r' | sed 's/^# \{0,1\}//' ;;
esac
