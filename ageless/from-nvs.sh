#!/usr/bin/env bash
# from-nvs.sh — compare ageless/become-ageless.sh with the value stored in
# Emercoin NVS under ness:agelesslinux, read from YOUR node. Bash (Git Bash OK).
#
#   ./from-nvs.sh            compare only
#   ./from-nvs.sh --write    replace the local copy with the chain's value
#
# Uses emercoin-cli on PATH, or the hub's emercoin-core container.
# Nothing is fetched from an explorer: the node is the authority.
set -euo pipefail
NAME="ness:agelesslinux"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOCAL="$HERE/become-ageless.sh"

cli() {
  if command -v emercoin-cli >/dev/null 2>&1; then emercoin-cli "$@"
  elif command -v docker >/dev/null 2>&1 && docker inspect emercoin-core >/dev/null 2>&1; then
    docker exec emercoin-core emercoin-cli -datadir=/data "$@"
  else
    echo "not found: no emercoin-cli and no emercoin-core container" >&2; return 127
  fi
}

json=$(cli name_show "$NAME") || { echo "$NAME: not found on this node (not synced yet, or the name is absent)"; exit 1; }
tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
printf '%s' "$json" | python3 -c 'import json,sys; sys.stdout.write(json.load(sys.stdin)["value"])' > "$tmp"

sum() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d" " -f1; else shasum -a 256 "$1" | cut -d" " -f1; fi; }
chain=$(sum "$tmp"); here=$(sum "$LOCAL" 2>/dev/null || echo none)
echo "chain  $chain  ($NAME, $(wc -c < "$tmp") bytes)"
echo "local  $here  (ageless/become-ageless.sh)"
if [ "$chain" = "$here" ]; then echo "identical"; exit 0; fi
if [ "${1:-}" = "--write" ]; then cp "$tmp" "$LOCAL"; chmod 0755 "$LOCAL"; echo "local copy replaced with the chain's value"; exit 0; fi
echo "DIFFERENT — run with --write to take the chain's value"; exit 2
