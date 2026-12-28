#!/usr/bin/env bash
# After a restart the process numbers NESS wrote down can belong to other programs. Nobody else may be stopped,
# and NESS must not think that it runs. Its own programs must still be known. Linux and Git Bash.
set -u
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; T="$(mktemp -d)"; bad=0
ck() { if [ "$2" = "$3" ]; then echo "  ok   $1"; else echo "  FAIL $1: $3"; bad=1; fi; }
. "$HUB/lib/ports.sh"; . "$HUB/lib/repair.sh"; ness_py || { echo "  FAIL no Python"; exit 1; }
yes_no() { "$@" >/dev/null 2>&1 && echo yes || echo no; }
win() { if ness_windows; then cat "/proc/$1/winpid"; else echo "$1"; fi; }      # the number Windows itself uses
sleep 90 & other=$!; sleep 1
# what ./ness-native.sh starts
printf 'import time\ntime.sleep(90)\n' | tee "$T/gate.py" > "$T/entropy-feed.py"
for n in chain-gate:gate.py entropy-feed:entropy-feed.py; do
  nohup "$NESS_PY" "$T/${n#*:}" >/dev/null 2>&1 & echo $! > "$T/${n%%:*}.pid"; sleep 2
  ck "${n%%:*}: its own program is known" yes "$(yes_no ness_pid_ours "$T/${n%%:*}.pid")"
  kill "$(cat "$T/${n%%:*}.pid")"; echo "$other" > "$T/${n%%:*}.pid"
  ck "${n%%:*}: another program with its old number is not" no "$(yes_no ness_pid_ours "$T/${n%%:*}.pid")"
done
x=""; ! ness_windows || x=.exe; cp "$(command -v sleep)$([ -e "$(command -v sleep)$x" ] && echo "$x")" "$T/emercoind$x"      # a stand-in with its name
nohup "$T/emercoind$x" 90 >/dev/null 2>&1 & echo $! > "$T/emercoind.pid"; sleep 1
ck "Emercoin: its own program is known" yes "$(yes_no ness_pid_ours "$T/emercoind.pid")"; kill "$(cat "$T/emercoind.pid")"
echo "$other" > "$T/emercoind.pid"; ck "Emercoin: another program with its old number is not" no "$(yes_no ness_pid_ours "$T/emercoind.pid")"
echo "" > "$T/emercoind.pid";       ck "an empty file (the power went while it was written) is nobody" no "$(yes_no ness_pid_ours "$T/emercoind.pid")"
# Emercoin's list of names is made anew after a hard stop only, and never under a running Emercoin (emercoin-core/keep.sh)
list() { D="$T/emc"; rm -rf "${D:?}"; mkdir -p "$D/indexes/nameindexV3" "$D/indexes/txindex"; echo mine > "$D/wallet.dat"; [ -z "$1" ] || echo "$1" > "$D/emercoin.pid"; bash "$HUB/emercoin-core/keep.sh" names "$D" >/dev/null
  echo "$([ -d "$D/indexes/nameindexV3" ] && echo stays || echo goes) $(cat "$D/wallet.dat") $(ls "$D/indexes" | grep -c txindex)"; }
nohup "$T/emercoind$x" 90 >/dev/null 2>&1 & emc=$!; sleep 1; ck "a running Emercoin: its list of names stays" "stays mine 1" "$(list "$(win $emc)")"
gone="$(win $emc)"; kill $emc; sleep 1;    ck "it was cut off: the list goes, nothing else" "goes mine 1" "$(list "$gone")"
ck "cut off, and its number is another program's: the list goes too" "goes mine 1" "$(list "$(win $other)")"
ck "it stopped cleanly: the list stays" "stays mine 1" "$(list "")"
# the NESS Suite
S="$T/a suite"; mkdir -p "$S/scripts"; cp "$HUB/ness-suite/scripts/launch.py" "$S/scripts/"; cp "$T/gate.py" "$S/app.py"
"$NESS_PY" -m venv --without-pip "$S/.venv" >/dev/null; V="$S/.venv/bin/python"; [ -x "$V" ] || V="$S/.venv/Scripts/python.exe"
echo "$(win $other) 46601" > "$S/ness-suite.pid"; (cd "$S" && "$NESS_PY" scripts/launch.py stop) > "$T/out" 2>&1
ck "the Suite's old number: the other program goes on" "yes 1" "$(yes_no kill -0 "$other") $(grep -c 'not running' "$T/out")"
(cd "$S" && "$NESS_PY" - "$V" <<'P'
import os, subprocess, sys
p = subprocess.Popen([os.path.abspath(sys.argv[1]), os.path.abspath("app.py")], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
open("ness-suite.pid", "w").write("%d 46601\n" % p.pid); p.returncode = 0
P
); (cd "$S" && "$NESS_PY" scripts/launch.py stop) > "$T/out" 2>&1
ck "the Suite itself is still stopped" 1 "$(grep -c 'stopped (PID' "$T/out")"; [ "$bad" = 0 ] || { echo "with $NESS_PY:"; cat "$T/out"; }
kill "$other" 2>/dev/null; cd /; rm -rf "${T:?}"; exit "$bad"
