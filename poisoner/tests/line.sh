#!/usr/bin/env bash
# The line in both READMEs and in the script is the same as the install line, except for the file it fetches.
set -u; cd "$(dirname "$0")/../.."; bad=0
ok() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "BAD  $2"; bad=1; fi; }
for f in README.md README-FR.md; do
  a="$(grep -m1 '^u=https://raw.*get\.sh;' $f)"; b="$(grep -m1 '^u=https://raw.*poisoner\.sh;' $f)"
  [ -n "$a" ] && [ "${a/get.sh/poisoner.sh}" = "$b" ]; ok $? "$f: the same line, for poisoner.sh"
done
grep -qF "$(grep -m1 '^u=https://raw.*poisoner\.sh;' README.md)" poisoner.sh; ok $? "the script names its own line"
bash -n poisoner.sh; ok $? "the script reads well"
[ "$(tail -n 1 poisoner.sh)" = 'main "$@"' ]; ok $? "nothing runs before the last line"
! grep -nE 'curl|wget' poisoner.sh | grep -oE 'https?://[^ "$;]+' | grep -vE '^https://(raw\.githubusercontent|github)\.com/Jeff-Bouchard/'; ok $? "it fetches from github.com/Jeff-Bouchard only"
exit $bad
