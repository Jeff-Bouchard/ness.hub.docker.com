#!/usr/bin/env bash
# door.sh: the only way to the guest. Linux, and Windows under Git Bash.
#
#   bash home/door.sh             the questions, and whether the door is open
#   bash home/door.sh open        you, at a terminal: read what may be asked, then type the word
#   bash home/door.sh shut        from now on every answer is no
#   bash home/door.sh <question>  yes or no, nothing else
#
# Opening writes the fingerprint of the guest, its questions and its list of files to ~/.ness/home.pin, outside
# this folder. If one of them changes by a single letter, every answer is no until you open again.
set -uo pipefail
umask 077
HOME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; HUB="$(dirname "$HOME_DIR")"
PIN="$HOME/.ness/home.pin"
PARTS="guest.py questions prints"
no() { echo no; exit 1; }

# A copy of its own is checked and then run, so nobody can swap a file in between
T="$(mktemp -d)" || no
trap 'rm -rf "${T:?}"' EXIT
for f in $PARTS; do cp "$HOME_DIR/$f" "$T/$f" 2>/dev/null || no; done
print() { (cd "$T" && for f in $PARTS; do sha256sum < "$f" | cut -c1-64; done | sha256sum | cut -c1-64); }
NOW="$(print)"; [ ${#NOW} = 64 ] || no
is_open() { [ -f "$PIN" ] && [ "$(cat "$PIN" 2>/dev/null)" = "$NOW" ]; }
list() { while IFS='|' read -r name text; do printf '  %-9s %s\n' "$name" "$text"; done < "$T/questions"; }

case "${1-list}" in
  list) [ $# = 0 ] || no
      echo "The guest answers these questions with yes or no, and nothing else:"; echo; list; echo
      if is_open; then echo "The door is open. Shut it: bash home/door.sh shut"
      elif [ -f "$PIN" ]; then echo "Something changed since you opened the door, so every answer is no. Look at it, then: bash home/door.sh open"
      else echo "The door is shut, so every answer is no. Open it: bash home/door.sh open"; fi
      exit 0 ;;
  open)
      { : < /dev/tty; } 2>/dev/null || { echo "Only a person at a terminal can open the door."; exit 1; }
      echo "A program may then ask these questions. The guest has no key and no wallet, and changes nothing."; echo; list; echo
      echo "  Fingerprint: $NOW"; echo
      printf '  Type open, then Enter. Anything else leaves it shut: '; read -r word < /dev/tty || word=""
      [ "$word" = open ] || { echo "  It stays as it was."; exit 1; }
      mkdir -p "$HOME/.ness" && printf '%s\n' "$NOW" > "$PIN" || { echo "  Could not write $PIN"; exit 1; }
      echo "  Open. Shut it any time: bash home/door.sh shut"; exit 0 ;;
  shut) rm -f "$PIN" && echo "Shut. Every answer is no now."; exit ;;
esac

[ $# = 1 ] && is_open || no
case "$1" in *[!a-z]*) no ;; esac
grep -q "^$1|" "$T/questions" || no
port() {   # name, usual number: what .env says, if it is a number
  local v; v="$(grep -E "^$1=" "$HUB/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' \r")"
  case "$v" in ''|*[!0-9]*) echo "$2" ;; *) echo "$v" ;; esac
}
GATE="$(port CHAIN_GATE_PORT 46663)"; NODE="$(port PRIVATENESS_PORT_RPC 46660)"

# In Docker the ports are open only inside the hub's own network: the guest goes in there, with no rights at all
R=""
if [ "$1" != files ]; then
  for r in docker podman; do [ "$(timeout 8 $r inspect -f '{{.State.Running}}' "lbrtynet" 2>/dev/null)" = true ] && { R=$r; break; }; done
fi
if [ -n "$R" ]; then
  said="$(MSYS2_ARG_CONV_EXCL='*' timeout 60 $R run --rm -i --pull never --network "container:lbrtynet" --cap-drop ALL --security-opt no-new-privileges \
    --read-only --user 1000:1000 --entrypoint python nessnetwork/chain-gate -I - "$1" "$GATE" "$NODE" / "" < "$T/guest.py" 2>/dev/null)"
else
  py=""; for p in python3 python; do "$p" -I -c 'import sys; raise SystemExit(sys.version_info < (3, 10))' >/dev/null 2>&1 </dev/null && { py="$(command -v "$p")"; break; }; done
  [ -n "$py" ] || no
  hub="$HUB"; ! command -v cygpath >/dev/null 2>&1 || hub="$(cygpath -m "$HUB")"
  said="$(env -i PATH="$PATH" ${SYSTEMROOT:+SYSTEMROOT="$SYSTEMROOT"} MSYS2_ARG_CONV_EXCL='*' timeout 60 "$py" -I - "$1" "$GATE" "$NODE" "$hub" "$(cat "$T/prints")" < "$T/guest.py" 2>/dev/null)"
fi
[ "${said%$'\r'}" = yes ] || no
echo yes
