#!/usr/bin/env bash
# The install line itself: the same in every place, tries again when the network fails for a moment, and
# says so in plain words when it stays away. Stand-ins for wget and curl; nothing is installed.
set -u
cd "$(dirname "$0")/../.."; bad=0
ok() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "BAD  $2"; bad=1; fi; }
line="$(grep -m1 '^u=https://raw' README.md)"; fr="$(grep -m1 '^u=https://raw' README-FR.md)"
[ -n "$line" ] && [ -n "$fr" ]; ok $? "the line is in both READMEs"
grep -qF "$line" get.sh && grep -qF "$line" QUICK_START_FACTCHECKED.md && grep -qF "$line" CHANGES.md && grep -qF "$fr" QUICK_START_QUEBEC.md; ok $? "the same line everywhere"
mid="${line#*; }"; mid="${mid% bash}"; grep -qF "get.sh; $mid " hand/tests/real_run.py; ok $? "the real test types this line"
T="$(mktemp -d)"; trap 'rm -rf "${T:?}"' EXIT; mkdir "$T/bin"
printf '#!/bin/sh\nexit 0\n' > "$T/bin/sleep"
tool() { printf '#!/bin/sh\necho x >> "%s/%s.n"; n=$(wc -l < "%s/%s.n")\n[ "$n" -gt %s ] || { echo "%s: failed" >&2; exit 4; }\necho "echo installed"\n' "$T" "$1" "$T" "$1" "$2" "$1" > "$T/bin/$1"; chmod +x "$T/bin/"*; }
gone() { printf '#!/bin/sh\necho "%s: command not found" >&2; exit 127\n' "$1" > "$T/bin/$1"; chmod +x "$T/bin/"*; }
try() { rm -f "$T"/*.n; out="$(PATH="$T/bin:$PATH" bash -c "$1" 2>&1)"; [ "$out" = "$2" ]; ok $? "$3"; [ "$out" = "$2" ] || echo "     got: $out"; }
tool wget 0; gone curl; try "$line" installed "Debian: wget, no curl"
tool wget 3; gone curl; try "$line" installed "Debian: wget fails three times, then works"
gone wget; tool curl 0; try "$line" installed "Git Bash: curl, no wget"
gone wget; tool curl 2; try "$line" installed "Git Bash: curl fails twice, then works"
gone wget; gone curl; try "$line" "GitHub did not answer. Check the internet connection, then paste the line again." "no network: plain words, nothing else"
try "$fr" "GitHub ne répond pas. Vérifiez la connexion internet, puis collez la ligne à nouveau." "no network, French"

# get.sh: the clone, with a git that fails first
printf '#!/bin/sh\n[ "$1" = clone ] || exit 0\necho x >> "%s/git.n"; [ $(wc -l < "%s/git.n") -gt "$GIT_BAD" ] || { echo "fatal: no network" >&2; exit 128; }\nfor d; do :; done; mkdir -p "$d/.git"; echo "echo deployed" > "$d/deploy-ness.sh"\n' "$T" "$T" > "$T/bin/git"; chmod +x "$T/bin/git"
clone() { rm -rf "${T:?}/hub" "${T:?}/git.n"; out="$(GIT_BAD=$1 NESS_HUB_DIR="$T/hub" PATH="$T/bin:$PATH" bash get.sh --x 2>&1 < /dev/null)"; rc=$?; printf '%s\n' "$out" | grep -q "$2" && [ $rc = "$3" ]; ok $? "$4"; }
clone 0 deployed 0 "the clone works"
clone 2 deployed 0 "the clone fails twice, then works"
clone 9 "Nothing was installed. Check the internet connection" 1 "the clone never works: plain words"
exit $bad
