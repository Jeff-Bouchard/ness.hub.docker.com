#!/usr/bin/env bash
# files.sh — your files on a NESS service node, sealed on this machine before they leave it.
# These are PrivatenessTools' own file commands, with the hub's repairs.
#
#   ./files.sh ls | tree | mkdir <in> <name> | cd <folder> | upload <file> | download <file> [folder]
#   ./files.sh move | remove | rmdir | fileinfo | jobs | quota
#   ./files.sh keygen | user | node | nodes-update | key | backup | sync        keys, users and nodes
#
# Keys stay in ~/.privateness-keys. Emercoin is read through the chain gate, the wallet is out of reach.
set -uo pipefail
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HUB/lib/ports.sh"; ness_ports_load "$HUB" >/dev/null || exit 1
ENT="${NESS_HOME:-$HOME/.ness}/entropy"
ALL="ls tree mkdir cd upload download move remove rmdir fileinfo jobs quota keygen user node nodes-update key backup sync human"
cmd="${1:-}"; [ $# -gt 0 ] && shift
case " $ALL " in *" ${cmd:-?} "*) ;; *) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;; esac

work="$ENT/files"; mkdir -p "$HOME/.privateness-keys" && chmod 700 "$HOME/.privateness-keys"
args=("$@")
if [ -x "$ENT/venv/bin/python" ] || [ -x "$ENT/venv/Scripts/python.exe" ]; then
  py="$ENT/venv/bin/python"; [ -x "$py" ] || py="$ENT/venv/Scripts/python.exe"
  # the tools keep unfinished, sealed pieces in their own folder; what you name counts from where you are
  ( umask 077; mkdir -p "$work" )
  case "$cmd" in
    upload)   for i in "${!args[@]}"; do [ -f "${args[$i]}" ] && args[$i]="$(cd "$(dirname "${args[$i]}")" && pwd)/$(basename "${args[$i]}")"; done ;;
    download) if [ $# = 1 ]; then args+=("$PWD"); elif [ $# = 2 ]; then args[1]="$(cd "$2" 2>/dev/null && pwd)" || { echo "[files] no folder $2" >&2; exit 1; }; fi ;;
  esac
  cd "$work" && CHAIN_GATE_PORT="$CHAIN_GATE_PORT" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$ENT/privatenesstools" \
    exec "$py" -W ignore "$ENT/privatenesstools/$cmd.py" ${args[@]+"${args[@]}"}
fi
R=docker; docker info >/dev/null 2>&1 || R=podman
$R inspect lbrtynet >/dev/null 2>&1 || { echo "[files] the hub does not run here: ./deploy-ness.sh first" >&2; exit 1; }
( umask 077; mkdir -p "$HOME/.privateness-keys/unfinished" )
more=()
here() { if ness_windows; then cygpath -m "$1"; else printf '%s\n' "$1"; fi; }     # a folder of this computer, as Docker wants to hear it
case "$cmd" in
  upload) for i in "${!args[@]}"; do if [ -f "${args[$i]}" ]; then
            f="$(cd "$(dirname "${args[$i]}")" && pwd)/$(basename "${args[$i]}")"; more+=(-v "$(here "$f"):/up/$(basename "$f"):ro"); args[$i]="/up/$(basename "$f")"; fi; done ;;
  download) to="${args[1]:-$PWD}"; to="$(cd "$to" 2>/dev/null && pwd)" || { echo "[files] no folder ${args[1]}" >&2; exit 1; }
            more+=(-v "$(here "$to"):/down"); args=("${args[0]:-}" /down) ;;
esac
tty=(-i); [ -t 0 ] && [ -t 1 ] && tty=(-it)
$R run --rm "${tty[@]}" --network container:lbrtynet --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp --cap-drop ALL \
  --security-opt no-new-privileges -e HOME=/home/me -e "CHAIN_GATE_PORT=$CHAIN_GATE_PORT" -e PYTHONPATH=/app/privatenesstools \
  -v "$(here "$HOME/.privateness-keys"):/home/me/.privateness-keys" -w /home/me/.privateness-keys/unfinished ${more[@]+"${more[@]}"} \
  --entrypoint python3 nessnetwork/pyuheprng-privatenesstools -W ignore "/app/privatenesstools/$cmd.py" ${args[@]+"${args[@]}"}
