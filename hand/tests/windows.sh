#!/usr/bin/env bash
# What Windows does differently, on a real one with Git Bash and docker.exe (.github/workflows/one-line.yml).
set -u
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; T="$(mktemp -d)"; bad=0
ck() { if [ "$2" = "$3" ]; then echo "  ok   $1"; else echo "  FAIL $1: $3"; bad=1; fi; }
. "$HUB/lib/ports.sh"; . "$HUB/lib/repair.sh"

ck "a path for the inside of a container arrives as it is" /usr/local/bin/healthcheck.sh "$(docker version -f /usr/local/bin/healthcheck.sh | head -1 | tr -d '\r')"
ck "and it would not without our care" no "$([ "$(command docker version -f /usr/local/bin/healthcheck.sh | head -1 | tr -d '\r')" = /usr/local/bin/healthcheck.sh ] && echo yes || echo no)"
R=docker; ck "also the way assemble.sh calls it" /app/x "$(COMPOSE_PROFILES=full $R version -f /app/x | head -1 | tr -d '\r')"

git clone -q -c core.autocrlf=true "$HUB" "$T/hub" 2>/dev/null
printf 'mine\r\n' >> "$T/hub/README.md"
crlf() { git -C "$T/hub" ls-files --eol | grep -c "^i/lf *w/crlf"; }
ck "a clone by Git for Windows has Windows line ends" yes "$([ "$(crlf)" -gt 0 ] && echo yes || echo no)"
ness_fix_files "$T/hub" > /dev/null
ck "after the repair none are left" 0 "$(crlf)"
ck "and only what I edited counts as edited" " M README.md" "$(git -C "$T/hub" -c core.fileMode=false status --porcelain --untracked-files=no)"

ck "sudo is never used here" 1 "$(ness_sudo true; echo $?)"
W="$(command -v winget || true)"
if [ -n "$W" ]; then
  mkdir -p "$T/none"; printf '#!/bin/sh\nexit 49\n' > "$T/none/python3"; cp "$T/none/python3" "$T/none/python"; cp "$T/none/python3" "$T/none/py"   # as the shop's stand-in does
  chmod +x "$T/none/"*
  out="$(PATH="$T/none:$(dirname "$W"):/usr/bin:/mingw64/bin:/c/Windows/System32"; PROGRAMFILES=/nowhere; HUB="$HUB"; MODE=auto; DOCTOR_YES=1
    say() { :; }; ok() { :; }; warn() { :; }
    . "$HUB/lib/ports.sh"; . "$HUB/lib/doctor.sh"
    ness_py && { echo "found $NESS_PY too early"; exit; }
    doctor_scan > "$T/scan" 2>&1; echo "${DOC_DESC[*]}"; doctor_fix > "$T/fix" 2>&1; ness_py && "$NESS_PY" -c 'print("runs")')"
  ck "no Python: it offers one, and that one runs" "install Python 3.12 for this user (winget, from python.org)|runs" "$(tr -d '\r' <<< "$out" | tr '\n' '|' | sed 's/|$//')"
  [ "$bad" = 0 ] || tail -n 15 "$T/scan" "$T/fix"
else echo "  --   no winget on this Windows: installing Python is not tried"; fi

if command -v py >/dev/null 2>&1; then       # only py works, and the python3 it finds does not
  mkdir -p "$T/only"; cp /usr/bin/false.exe "$T/only/python3.exe"; cp /usr/bin/false.exe "$T/only/python.exe"; printf '#!/usr/bin/env python3\nprint("runs")\n' > "$T/only/x.py"
  only() { ( cd "$T/only" && PATH="$T/only:$(dirname "$(command -v py)"):/usr/bin:/c/Windows/System32" LOCALAPPDATA=/nowhere PROGRAMFILES=/nowhere; . "$HUB/lib/ports.sh"; ness_py; "${1:-$NESS_PY}" x.py 2>&1 | tr -d '\r' ); }
  ck "only py works: a script that asks for python3 runs" runs "$(only)"
  ck "and with py alone it would not" no "$([ "$(only py)" = runs ] && echo yes || echo no)"
else echo "  --   no py on this Windows"; fi

# the test for a computer with Docker (this-pc.sh), with stand-ins for docker and for the install
mkdir -p "$T/pc/bin" "$T/pc/home"; printf '%s\n' '#!/bin/sh' 'case "$1 $2" in "info -f") case "$3" in *OSType*) echo "${PC_OS:-linux}" ;; *) echo "4 CPUs" ;; esac ;; "ps -aq") case "$4" in *"${PC_HAS:-none}"*) echo abc ;; esac ;; "ps -a") echo "chain-gate: Up 2 hours" ;; esac' > "$T/pc/bin/docker"; chmod +x "$T/pc/bin/docker"
cat > "$T/pc/get.sh" <<'G'
echo ran >> "$HOME/ran"; mkdir -p "$HOME/.ness/hand"; printf '0\tok\t\n7\tstop\tthe suite\n' > "$HOME/.ness/hand/events"
printf 'in %s for %s at 203.0.113.9 and 127.0.0.1\nrpcpassword=hunter22 token: abcdef\nC:\\Users\\somebody\\x me@example.org\nEZPK72zGzbAdzBGuHjx2kyw9oZm8f7us3Mxyz\n' "$HOME" "${USERNAME:-$USER}" > "$HOME/.ness/hand/log"; exit "${PC_RC:-0}"
G
pc() { rm -rf "${T:?}/pc/home"; mkdir -p "$T/pc/home"; [ -z "${PC_DIR:-}" ] || mkdir "$T/pc/home/$PC_DIR"; ( export HOME="$T/pc/home" PATH="$T/pc/bin:$PATH" NESS_PC_YES=1 NESS_PC_ROOM=1 NESS_GET="file://$(cygpath -m "$T/pc/get.sh" 2>/dev/null || echo "$T/pc/get.sh")"; bash "$HUB/hand/tests/this-pc.sh" ) > "$T/pc/out" 2>&1; }
ran() { wc -l < "$T/pc/home/ran" 2>/dev/null || echo 0; }
pc; ck "a free computer: the line runs, then once more" 2 "$(ran | tr -d ' ')"
PC_RC=1 pc; ck "it stops: no second run, and the log is in the report" "1 1" "$(ran | tr -d ' ') $(grep -c 'last lines of the log' "$T/pc/home/ness-report.txt")"
ck "the report holds no name, address, password or key" "" "$(grep -iE "hunter22|abcdef|203\.0|somebody|example\.org|EZPK72|$T|${USERNAME:-${USER:-nobody-here}}" "$T/pc/home/ness-report.txt")"
PC_HAS=emercoin-core pc; ck "a container of yours: nothing is started" "0 1" "$(ran | tr -d ' ') $(grep -c 'STOPPED BEFORE STARTING: There is already a container named emercoin-core' "$T/pc/home/ness-report.txt")"
PC_DIR=.ness pc; ck "a folder of yours: nothing is started" "0 1" "$(ran | tr -d ' ') $(grep -c 'STOPPED BEFORE STARTING.*\.ness' "$T/pc/home/ness-report.txt")"
PC_OS=windows pc; ck "Docker not ready: it says so" "0 1" "$(ran | tr -d ' ') $(grep -c 'STOPPED BEFORE STARTING: Docker' "$T/pc/home/ness-report.txt")"
[ "$bad" = 0 ] || cat "$T/pc/out" "$T/pc/home/ness-report.txt"
bash "$HUB/hand/tests/line.sh" || bad=1
bash "$HUB/hand/tests/numbers.sh" || bad=1
exit "$bad"
