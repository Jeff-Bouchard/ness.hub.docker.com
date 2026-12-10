#!/usr/bin/env bash
# lib/notfound.sh — one place every hub menu asks "is this here?".
# Sourced, not run. Bash (Git Bash on Windows too). Nothing here starts,
# pulls or builds anything: it only looks.
#
#   nf_svc  <service> [compose-file]   ""  or  " — not found (<why>)"
#   nf_img  <image-dir>                ""  or  " — not found (<why>)"
#   nf_file <path>                     ""  or  " — not found"
#
# A service counts as found when its compose file defines it AND either a
# local image for it exists or the hub has a build directory for it.
# An image only on a registry is "not found locally": Update Images pulls it.

NF_ROOT="${NF_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

_nf_rt() {
  if command -v docker >/dev/null 2>&1; then echo docker
  elif command -v podman >/dev/null 2>&1; then echo podman
  fi
}

# Print the service's block from a compose file (2-space service keys).
_nf_block() {
  awk -v s="  $1:" '
    $0 == s { on = 1; next }
    on && /^  [^ #]/ { exit }
    on && /^[^ #]/   { exit }
    on { print }' "$2"
}

nf_svc() {
  local svc="$1" f="${2:-${COMPOSE_FILE:-docker-compose.yml}}" block img ctx rt
  f="${f%%:*}"   # COMPOSE_FILE may list several files separated by ':' — the first is the stack
  case "$f" in /*|[A-Za-z]:*) ;; *) f="$NF_ROOT/$f" ;; esac
  if [ ! -f "$f" ]; then printf ' — not found (%s missing)' "$(basename "$f")"; return 1; fi
  if ! grep -qx "  $svc:" "$f"; then printf ' — not found (not in %s)' "$(basename "$f")"; return 1; fi
  block=$(_nf_block "$svc" "$f")
  img=$(printf '%s\n' "$block" | sed -n 's/^    image: *//p' | head -1 | tr -d '"'"'")
  ctx=$(printf '%s\n' "$block" | sed -n 's/^    build: *\([^ ]\{1,\}\)$/\1/p; s/^      context: *//p' | head -1 | tr -d '"'"'")
  rt=$(_nf_rt)
  if [ -n "$rt" ] && [ -n "$img" ] && "$rt" image inspect "$img" >/dev/null 2>&1; then return 0; fi
  if [ -n "$ctx" ] && [ -d "$NF_ROOT/$ctx" ]; then return 0; fi
  if [ -f "$NF_ROOT/$svc/Dockerfile" ]; then return 0; fi
  printf ' — not found locally (no image%s, no build directory)' "${img:+ $img}"
  return 1
}

nf_img() {
  local d="$1" rt
  [ -f "$NF_ROOT/$d/Dockerfile" ] && return 0
  rt=$(_nf_rt)
  if [ -n "$rt" ] && "$rt" image inspect "nessnetwork/$d" >/dev/null 2>&1; then return 0; fi
  printf ' — not found (no %s/Dockerfile)' "$d"
  return 1
}

nf_file() {
  local p="$1"
  case "$p" in /*|[A-Za-z]:*) ;; *) p="$NF_ROOT/$p" ;; esac
  [ -e "$p" ] && return 0
  printf ' — not found'
  return 1
}

# nf_fn <function>: for a menu entry whose handler this script never defines.
nf_fn() {
  [ -n "$(type -t "$1" 2>/dev/null)" ] && return 0
  printf ' — not found (%s is not defined)' "$1"
  return 1
}


# Legacy container menus call this first. With no running Docker/Podman they
# hand over to the current ./menu, which runs the stack natively (ness-native.sh).
nf_engine_or_native() {
  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then return 0; fi
  if command -v podman >/dev/null 2>&1 && podman info >/dev/null 2>&1; then return 0; fi
  printf '[ness] %s manages containers, and no Docker/Podman is running.\n' "$(basename "$0")"
  printf '[ness] Opening the current menu in native mode (no containers)...\n'
  sleep 1
  exec bash "$NF_ROOT/menu"
}
