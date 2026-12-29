#!/usr/bin/env bash
# What the terminal says while it waits, without a browser: the page's word comes from this test. Time runs faster here.
set -u; cd "$(dirname "$0")/../.."; bad=0; W="$(mktemp -d)"
ok() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "BAD  $2"; bad=1; fi; }
sed '$d' poisoner.sh > "$W/parts.sh"
# One word per second:  on off   the page is there and says so      quiet  it is there and says nothing (a tab in the background)
#                       tab      only the page was closed           gone   the browser has ended
#                       blink    it says on, and the browser has ended within the same second
#                       other    on, but in a browser that was started anew: another number
try() {   # prints what is said, then "rc N"
  ( . "$W/parts.sh"; T="$(mktemp -d "$W/XXXXXX")"; L=en NAME=Brave EXT=brave://extensions SHOWN=/home/ann/NESS-Data-Poisoner; echo 4711 > "$T/port"
    n=0; clock=1000; w=""; set -- $1
    open_page() { echo "OPENS $1"; }
    date() { echo $clock; }
    owner() { [ "${WHO-77}" = "" ] || case "$w" in tab|gone|blink) ;; other) echo 88 ;; *) echo "${WHO-77}" ;; esac; }
    alive() { case "$w" in gone|blink) return 1 ;; tab88) [ "$1" = 88 ] ;; esac; }
    sleep() { clock=$((clock + 1)); n=$((n + 1)); w="${STEPS[$((n - 1))]:-$LAST}"
      case "$w" in on|off|old) echo "$clock $w" > "$T/state"; echo 1 > "$T/here" ;; other) echo "$clock on" > "$T/state"; echo 1 > "$T/here" ;; blink) echo "$clock on" > "$T/state"; echo 0 > "$T/here" ;; quiet) echo 1 > "$T/here" ;; *) echo 0 > "$T/here" ;; esac; }
    STEPS=("$@"); LAST="${STEPS[$((${#STEPS[@]} - 1))]}"
    follow; echo "rc $?" ) 2>&1
}
many() { local i; for i in $(seq "$1"); do printf '%s ' "$2"; done; }
o="$(try "off off on on on $(many 9 gone) on")"
grep -q "is on: a page" <<< "$o" && grep -q "OPENS http://127.0.0.1:4711/again" <<< "$o" && grep -q "Still on after" <<< "$o" && grep -q "rc 0" <<< "$o"; ok $? "on, closed, opened again, still on"
o="$(try "on $(many 9 gone) off")"
! grep -q "Still on" <<< "$o" && grep -q "rc 1" <<< "$o"; ok $? "off after opening again: ends with 1, claims nothing"
o="$(try "off")"; ! grep -q "is on" <<< "$o" && ! grep -q OPENS <<< "$o" && grep -q "rc 2" <<< "$o"; ok $? "never on: nothing is claimed"
o="$(try "gone")"; [ "$(grep -c "http://127.0.0.1:4711/$" <<< "$o")" = 1 ]; ok $? "the page never opens: the address, once"
o="$(try "on gone")"; [ "$(grep -c "^    http://127.0.0.1:4711/again$" <<< "$o")" = 1 ] && ! grep -q "Still on" <<< "$o"; ok $? "the browser does not come back: the address for that, once"
o="$(try "on $(many 70 quiet) on $(many 70 quiet) on $(many 70 quiet) on")"
! grep -q OPENS <<< "$o" && ! grep -q "Still on" <<< "$o"; ok $? "the page sits in a background tab: nobody takes it for closed"
grep -q "rc 3" <<< "$o"; ok $? "  on, but never closed: half an hour later that is what it says, not \"not on\""
o="$(try "on on $(many 40 tab) on")"
[ "$(grep -c "still runs" <<< "$o")" = 1 ] && ! grep -q "Still on after\|Done" <<< "$o" && grep -q "OPENS http://127.0.0.1:4711/later" <<< "$o" && grep -q "next start" <<< "$o" && grep -q "rc 0" <<< "$o"
ok $? "only the page was closed: it says the browser still runs, and does not claim a restart"
o="$(WHO="" try "on on $(many 40 gone) on")"; ! grep -q "Still on after\|Done" <<< "$o" && grep -q "next start" <<< "$o"; ok $? "it cannot tell whether the browser ended: no claim either"
o="$(try "on gone on $(many 9 on) $(many 9 gone) on")"; [ "$(grep -c OPENS <<< "$o")" = 1 ] && grep -q "Still on after" <<< "$o"; ok $? "the page is loaded again: not taken for closed"
o="$(try "off off blink $(many 9 gone) on")"; grep -q "OPENS http://127.0.0.1:4711/again" <<< "$o" && grep -q "Still on after" <<< "$o" && grep -q "rc 0" <<< "$o"
ok $? "the browser is closed in the very second in which it says on: it still knows which one it was"
o="$(try "off off blink other other $(many 40 tab88) on")"; ! grep -q "Still on after\|Done" <<< "$o" && grep -q "still runs" <<< "$o"; ok $? "  and one that was started anew is another one: it is not taken for closed"
o="$(try "old old old on $(many 9 gone) on")"; [ "$(grep -c "round arrow" <<< "$o")" = 1 ] && grep -q "Still on after" <<< "$o"; ok $? "an older version still runs: it asks for the arrow, once, and goes on after it"
o="$(try "old")"; ! grep -q "is on" <<< "$o" && grep -q "rc 2" <<< "$o"; ok $? "  and without the arrow it claims nothing"
rm -rf "${W:?}"; exit $bad
