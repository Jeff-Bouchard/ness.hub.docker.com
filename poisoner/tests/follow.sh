#!/usr/bin/env bash
# What the terminal says while it waits, without a browser: the page's word comes from this test. Time runs faster here.
set -u; cd "$(dirname "$0")/../.."; bad=0; W="$(mktemp -d)"
ok() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "BAD  $2"; bad=1; fi; }
sed '$d' poisoner.sh > "$W/parts.sh"
try() {   # try <name> <what the page says, one word per second: on off gone -> file> ; prints what is said, then "rc N"
  ( . "$W/parts.sh"; T="$(mktemp -d "$W/XXXXXX")"; L=en NAME=Brave EXT=brave://extensions SHOWN=/home/ann/NESS-Data-Poisoner; echo 4711 > "$T/port"
    n=0; clock=1000; set -- $1
    open_page() { echo "OPENS $1"; }
    date() { echo $clock; }
    sleep() { clock=$((clock + 1)); n=$((n + 1)); w="${1:-}"; w="${STEPS[$((n - 1))]:-$LAST}"; case "$w" in on|off) echo "$clock $w" > "$T/state" ;; esac; }
    STEPS=("$@"); LAST="${STEPS[$((${#STEPS[@]} - 1))]}"
    follow; echo "rc $?" ) 2>&1
}
o="$(try "off off on on on gone gone gone gone gone gone gone gone gone on")"
grep -q "is on: a page" <<< "$o" && grep -q "OPENS http://127.0.0.1:4711/again" <<< "$o" && grep -q "Still on after" <<< "$o" && grep -q "rc 0" <<< "$o"; ok $? "on, closed, opened again, still on"
o="$(try "on gone gone gone gone gone gone gone gone gone off")"
! grep -q "Still on" <<< "$o" && grep -q "rc 1" <<< "$o"; ok $? "off after opening again: ends with 1, claims nothing"
o="$(try "off")"; ! grep -q "is on" <<< "$o" && ! grep -q OPENS <<< "$o" && grep -q "rc 2" <<< "$o"; ok $? "never on: nothing is claimed"
o="$(try "gone")"; [ "$(grep -c "http://127.0.0.1:4711/$" <<< "$o")" = 1 ]; ok $? "the page never opens: the address, once"
o="$(try "on gone")"; [ "$(grep -c "^    http://127.0.0.1:4711/again$" <<< "$o")" = 1 ] && ! grep -q "Still on" <<< "$o"; ok $? "the browser does not come back: the address for that, once"
rm -rf "${W:?}"; exit $bad
