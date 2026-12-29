#!/usr/bin/env bash
# poisoner.sh — the Data Poisoner (PrivateNESS) in your browser, in one line (Debian and relatives; Git Bash):
#
#   u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/poisoner.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub did not answer. Check the internet connection, then paste the line again."') 2>/dev/null | bash
#
# It fetches one exact version from github.com/Jeff-Bouchard/privateness-data-poisoner, checks every
# file against the fingerprint below, puts it in ~/NESS-Data-Poisoner and opens a page that shows the
# four clicks a browser insists on. That page then looks for itself whether pages are protected, once
# now and once after the browser was closed: "on" is only said when it was seen.
# Run it again any time: it brings the files up to date and looks again.
#
#   ... | bash -s -- --files     only put the files there (no browser, no page)
#
# Nothing is sent anywhere, no administrator rights are used (only to install a browser, if there is
# none and you say yes). All of it sits in main(), run on the last line: half a download runs nothing.

VERSION=0.23.3
COMMIT=6db33b671b6b75f8e69307486cf1580ee4c17fc5
PRINT=6dac579b44381b9b87450772cadd61932be448df5b8e297346cf420456e5188d     # of all files below
FILES="LICENSE PRIVACY.md cleanup-packet.schema.json collector-catalog.json content.js favicon.ico live.html live.js manifest.json ness128x128.png ness16x16.png ness32x32.png ness48x48.png options.html options.js page.js privacy.html rules_analytics.json service_worker.js suite-core.js suite.css suite.html suite.js worm-benji.xsd"

L=en; case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) L=fr ;; esac
say() { if [ "$L" = fr ]; then printf '  %s\n' "$2"; else printf '  %s\n' "$1"; fi; }
bold() { printf '\033[1;%sm' "$1"; shift; say "$@"; printf '\033[0m'; }
stop() { echo; bold 31 "$1" "$2"; [ $# -lt 4 ] || say "$3" "$4"; echo; exit 1; }
yes_no() {   # Enter = yes
  local x=""; { : < /dev/tty; } 2>/dev/null || return 1
  printf '  %s ' "$([ "$L" = fr ] && echo "$2 (Entrée = oui, n = non)" || echo "$1 (Enter = yes, n = no)")" > /dev/tty
  read -r x < /dev/tty || return 1
  case "$x" in ''|y|Y|yes|o|O|oui) return 0 ;; *) return 1 ;; esac
}
windows() { case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) return 0 ;; *) return 1 ;; esac; }
print_of() { ( cd "$1" && for f in $FILES; do sha256sum < "$f" | cut -c1-64; done | sha256sum | cut -c1-64 ) 2>/dev/null; }

fetch() {   # the exact version into $1, or nothing
  local u="https://github.com/Jeff-Bouchard/privateness-data-poisoner/archive/$COMMIT.tar.gz" i f
  mkdir -p "$1"
  for i in 1 2 3 4 5; do
    { wget -T20 -t2 -qO "$T/a.tgz" "$u" || curl -m90 -fsSL -o "$T/a.tgz" "$u"; } 2>/dev/null && break
    [ "$i" != 5 ] || return 1; sleep 3
  done
  tar -xzf "$T/a.tgz" -C "$T" 2>/dev/null || return 1
  for f in $FILES; do cp "$T/privateness-data-poisoner-$COMMIT/$f" "$1/$f" 2>/dev/null || return 1; done
  [ "$(print_of "$1")" = "$PRINT" ]
}

place() {   # $T/new to $DIR; what the browser itself keeps in that folder stays
  local f
  if [ -e "$DIR" ] && ! grep -q '"name": "PrivateNESS"' "$DIR/manifest.json" 2>/dev/null && [ -n "$(ls -A "$DIR" 2>/dev/null)" ]; then
    stop "There is already something else in $DIR" "Il y a déjà autre chose dans $DIR" \
         "Nothing was touched. Give that folder another name, then paste the line again." "Rien n'a été touché. Renommez ce dossier, puis collez la ligne à nouveau."
  fi
  mkdir -p "$DIR" && for f in $FILES; do cp "$T/new/$f" "$DIR/.$f.new" && mv -f "$DIR/.$f.new" "$DIR/$f" || return 1; done
  { echo "Do not delete or move this folder: your browser runs the Data Poisoner from here."
    echo "Ne supprimez pas et ne déplacez pas ce dossier : votre navigateur y prend le Data Poisoner."; } > "$DIR/DO-NOT-DELETE.txt"
  [ "$(print_of "$DIR")" = "$PRINT" ]
}

browsers() {   # one per line: name <tab> its page for extensions <tab> how to start it
  local n p a
  if windows; then
    while IFS='|' read -r n p a; do
      for b in "$PROGRAMFILES" "${PROGRAMFILES% (x86)} (x86)" "$LOCALAPPDATA"; do      # Git Bash hides the name with brackets
        [ -n "$b" ] && b="$(cygpath -u "$b")/$p" && [ -f "$b" ] && { printf '%s\t%s\t%s\n' "$n" "$a" "$b"; break; }
      done
    done <<'E'
Brave|BraveSoftware/Brave-Browser/Application/brave.exe|brave://extensions
Chromium|Chromium/Application/chrome.exe|chrome://extensions
Edge|Microsoft/Edge/Application/msedge.exe|edge://extensions
Chrome|Google/Chrome/Application/chrome.exe|chrome://extensions
E
    return 0
  fi
  while IFS='|' read -r n p a; do
    for b in $p; do
      case "$b" in
        flatpak:*) command -v flatpak >/dev/null 2>&1 && flatpak info "${b#*:}" >/dev/null 2>&1 && { printf '%s\t%s\t%s\n' "$n" "$a" "$b"; break; } ;;
        *) b="$(command -v "$b" 2>/dev/null)" && { printf '%s\t%s\t%s\n' "$n" "$a" "$b"; break; } ;;
      esac
    done
  done <<'E'
Brave|brave-browser brave-browser-stable brave flatpak:com.brave.Browser|brave://extensions
Chromium|chromium chromium-browser flatpak:org.chromium.Chromium|chrome://extensions
Edge|microsoft-edge-stable microsoft-edge|edge://extensions
Chrome|google-chrome-stable google-chrome|chrome://extensions
E
}

choose() {   # sets NAME, EXT, RUN
  local all n i x; all="$(browsers)"
  if [ -z "$all" ] && command -v apt-get >/dev/null 2>&1; then
    say "No browser here can carry the Data Poisoner yet. (Firefox can't.)" "Aucun navigateur ici ne peut encore porter le Data Poisoner. (Firefox ne peut pas.)"
    if yes_no "Shall I install Chromium from your system's own store?" "J'installe Chromium depuis les dépôts de votre système ?"; then
      say "This computer asks for the password you log in with. Nothing shows while you type." "Cet ordinateur demande le mot de passe de votre session. Rien ne s'affiche pendant que vous tapez."
      { sudo -p "  > " -v < /dev/tty && sudo apt-get update -q && sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -q chromium; } > "$T/apt.log" 2>&1 < /dev/null || true
      all="$(browsers)"
    fi
  fi
  [ -n "$all" ] || stop "A browser is missing: Brave or Chromium." "Il manque un navigateur : Brave ou Chromium." \
    "Install one of them, then paste the line again. The files are ready in $DIR" "Installez l'un des deux, puis collez la ligne à nouveau. Les fichiers sont prêts dans $DIR"
  n="$(wc -l <<< "$all")"; i=1
  if [ "$n" -gt 1 ] && { : < /dev/tty; } 2>/dev/null; then
    say "In which browser?" "Dans quel navigateur ?"
    cut -f1 <<< "$all" | awk '{ print "    " NR "  " $0 }'
    printf '  %s ' "$([ "$L" = fr ] && echo "Le numéro, ou Entrée pour 1 :" || echo "The number, or Enter for 1:")" > /dev/tty
    read -r x < /dev/tty || x=1; case "$x" in [1-9]) [ "$x" -le "$n" ] && i="$x" ;; esac
  fi
  IFS=$'\t' read -r NAME EXT RUN <<< "$(sed -n "${i}p" <<< "$all")"
}
open_page() {
  case "$RUN" in flatpak:*) set -- flatpak run "${RUN#*:}" "$1" ;; *) set -- "$RUN" "$1" ;; esac
  if command -v setsid >/dev/null 2>&1; then setsid "$@" >/dev/null 2>&1 < /dev/null & else "$@" >/dev/null 2>&1 < /dev/null & fi
}

# The page, only for this computer (127.0.0.1). It writes what a freshly loaded page got to see to $T/state:
# "on" when that is not this computer's real clock, "off" when it is, "old" when a version before 0.23.3 still runs:
# there a new frame or a worker shows the real clock. New files alone do not change that, the reload arrow does.
serve() {
  page > "$T/page.html"
  P_DIR="$SHOWN" P_EXT="$EXT" P_NAME="$NAME" P_LANG="$L" P_OS="$(windows && echo win || echo linux)" P_REAL="$(date +%z)" P_T="$T" P_FROM=$$ PERL_BADLANG=0 \
  perl -MIO::Socket::INET -MIO::Select -e '
    my $t = $ENV{P_T}; my $s = IO::Socket::INET->new(LocalAddr => "127.0.0.1", LocalPort => 0, Listen => 20) or exit 1; my $port = $s->sockport;
    $ENV{P_REAL} =~ /([+-])(\d\d)(\d\d)/; my $real = ($1 eq "+" ? -1 : 1) * ($2 * 60 + $3);
    sub put { my ($f, $x) = @_; open(my $h, ">", "$t/$f.new"); print $h $x; close $h; rename "$t/$f.new", "$t/$f"; }
    open(my $h, "<", "$t/page.html"); local $/; my $page = <$h>; close $h; $/ = "\n";
    for my $k (qw(DIR EXT NAME LANG OS)) { my $v = $ENV{"P_$k"}; $v =~ s/([\\"<>&\x27])/sprintf("\\u%04x", ord $1)/ge; $page =~ s/\@$k\@/$v/g; }
    put("port", "$port\n"); $SIG{PIPE} = "IGNORE"; my %held; sub here { put("here", scalar(keys %held) . "\n"); }
    # Browsers keep spare connections open and say nothing on them: all are heard at once, none is waited for.
    # /here stays open as long as the page is there, and tells it every 2 seconds to look: the clock of a tab in the background is too slow.
    my $all = IO::Select->new($s); my %in; my ($end, $beat) = (time + 1800, 0);
    sub answer { my ($c, $q) = @_;
      my ($l) = $q =~ /^([^\r\n]*)/; my ($host) = $q =~ /^Host:\s*(\S+)/im; $l = "" if ($host || "") ne "127.0.0.1:$port"; my $b;
      if ($l =~ m{^GET /(again|later)? HTTP}) { $b = $page; }
      elsif ($l =~ m{^GET /look}) { $b = q{<!doctype html><script>const n = navigator, s = screen, zone = w => w.Intl.DateTimeFormat().resolvedOptions().timeZone, f = document.createElement("iframe"); f.src = "/in"; document.documentElement.append(f); const frame = zone(window[0]); f.remove(); const w = new Worker("data:text/javascript,postMessage(Intl.DateTimeFormat().resolvedOptions().timeZone)"); new Promise(r => { w.onmessage = e => r(e.data); w.onerror = () => r(zone(window)); }).then(worker => { const old = [frame, worker].some(z => z !== zone(window)); return fetch("/saw?o=" + new Date().getTimezoneOffset() + (old ? "&old" : ""), {cache: "no-store"}); }).then(r => r.text()).then(is => parent.postMessage({is, sees: [Intl.DateTimeFormat().resolvedOptions().timeZone, n.platform, s.width + " x " + s.height, n.hardwareConcurrency]}, location.origin))</script>}; }
      elsif ($l =~ m{^GET /saw\?o=(-?\d+)(&old)?}) { $b = $1 == $real ? "off" : $2 ? "old" : "on"; put("state", time . " $b\n"); }
      print $c defined $b ? "HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\nContent-Length: " . length($b) . "\r\nConnection: close\r\n\r\n$b"
        : "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
    }
    while (time < $end) {
      kill(0, $ENV{P_FROM}) or exit; for my $c ($all->can_read(1)) {
        if ($c == $s) { my $n = $s->accept or next; $n->autoflush(1); $all->add($n); $in{$n} = ["", time, $n]; $end = time + 1800; next; }
        my $got = sysread($c, my $x, 8192);
        if ($held{$c}) { next if $got; delete $held{$c}; $all->remove($c); close $c; here(); next; }
        $in{$c}[0] .= $x if $got;
        my $whole = $in{$c}[0] =~ /\r?\n\r?\n/; next if $got && !$whole && length $in{$c}[0] < 16384;
        if ($whole && $in{$c}[0] =~ m{^GET /here HTTP} && $in{$c}[0] =~ /^Host:\s*127\.0\.0\.1:$port\s*$/im) {
          print $c "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\n\r\ndata: look\n\n"; $held{$c} = $c; delete $in{$c}; here(); next; }
        answer($c, $in{$c}[0]) if $whole; $all->remove($c); delete $in{$c}; close $c;
      }
      for (grep { $_->[1] < time - 120 } values %in) { my $c = $_->[2]; $all->remove($c); delete $in{$c}; close $c; }
      if (time - $beat >= 2) { $beat = time; print $_ "data: look\n\n" for values %held; }
    }' &
  SERVER=$!
  local i; for i in $(seq 40); do [ ! -s "$T/port" ] || break; sleep .25; done
  [ -s "$T/port" ]
}

by_hand() {
  say "The page did not open by itself. Open $NAME, type this at the top and press Enter:" "La page ne s'est pas ouverte toute seule. Ouvrez $NAME, tapez ceci en haut et appuyez sur Entrée :"
  printf '\n    http://127.0.0.1:%s/%s\n\n' "$(cat "$T/port")" "$again"
}
owner() {   # which program holds the page's open line? Its number, or nothing
  local port x; port="$(cat "$T/port")"
  if windows; then netstat -ano -p tcp 2>/dev/null | tr -d '\r' | awk -v a="127.0.0.1:$port" '$3 == a && $NF > 0 { print $NF; exit }'; return; fi
  for x in $(awk -v a="0100007F:$(printf '%04X' "$port")" '$3 == a && $4 == "01" { print $10 }' /proc/net/tcp 2>/dev/null); do
    find /proc/[0-9]*/fd -lname "socket:\[$x\]" 2>/dev/null | cut -d/ -f3 | head -1
  done | head -1
}
alive() { if windows; then ps -W | awk -v p="$1" '$4 == p { f = 1 } END { exit !f }'; else grep -q "^State:[[:space:]]*[^ZX[:space:]]" "/proc/$1/status" 2>/dev/null; fi; }
follow() {   # waits for what the page saw: "on" -> closed -> opened again -> still "on"?  Ends with 0 well, 1 off, 2 never on, 3 on but not closed
  local phase=1 t s here who="" shut=0 off=0 miss=0 again="" told="" i
  for i in $(seq 1800); do
    sleep 1; here=0; [ ! -s "$T/here" ] || read -r here < "$T/here"
    # Which browser is it? Asked while the page is there: when it is closed, nobody can tell any more.
    if [ "$here" = 0 ]; then shut=$((shut + 1)); else [ $shut = 0 ] || who=""; shut=0; [ -n "$who" ] || [ $phase = 3 ] || who="$(owner)"; fi
    if [ $phase = 2 ]; then
      [ $shut -ge 3 ] || continue
      if [ -z "$who" ]; then again=later
      elif ! alive "$who"; then again=again
      else
        [ $shut != 5 ] || say "$NAME still runs. If it has more windows, close them too." "$NAME tourne encore. S'il a d'autres fenêtres, fermez-les aussi."
        [ $shut -ge 25 ] || continue; again=later
      fi
      rm -f "$T/state"; open_page "http://127.0.0.1:$(cat "$T/port")/$again"; phase=3; continue
    fi
    [ -s "$T/state" ] || { miss=$((miss + 1)); [ $miss != 25 ] || by_hand; continue; }; miss=0
    read -r t s < "$T/state" || continue
    if [ "$s" = old ]; then
      [ -n "$told" ] || { told=1; echo; say "The files are new, but $NAME still runs the older version. Open $EXT and press the round arrow on PrivateNESS." "Les fichiers sont à jour, mais $NAME utilise encore l'ancienne version. Ouvrez $EXT et cliquez sur la flèche ronde de PrivateNESS."; }
      continue
    fi
    if [ $phase = 1 ]; then
      [ "$s" = on ] || continue
      echo; bold 32 "♪ The Data Poisoner is on: a page just now did not get to see this computer's real values." "♪ Le Data Poisoner est actif : une page vient de ne pas voir les vraies valeurs de cet ordinateur."
      say "One last test, when it suits you: close $NAME completely. I open it again and look once more." "Un dernier test, quand vous voulez : fermez $NAME complètement. Je le rouvre et je regarde encore une fois."; phase=2; [ $shut = 0 ] || shut=1
    elif [ "$s" = on ]; then
      echo
      if [ $again = again ]; then bold 32 "♪ Still on after closing and opening. Done." "♪ Toujours actif après fermeture et réouverture. C'est fait."
      else
        bold 32 "♪ On in a newly opened window too." "♪ Actif aussi dans une nouvelle fenêtre."
        say "$NAME may have kept running in the background, so one thing is not tested yet: a full restart." "$NAME a pu continuer à tourner en arrière-plan. Il reste donc une chose à tester : un vrai redémarrage."
        say "After the next start of this computer, paste the same line once more. Then I look again." "Après le prochain démarrage de cet ordinateur, collez la même ligne encore une fois. Je regarderai de nouveau."; echo
      fi
      notes; sleep 3; return 0
    else off=$((off + 1)); [ $off -lt 12 ] || return 1; fi
  done
  [ $phase = 1 ] && return 2; return 3
}
notes() {
  say "Good to know:" "Bon à savoir :"
  say "- It does not hide your internet address. For that, use the tunnels of NESS." "- Il ne cache pas votre adresse internet. Pour cela, utilisez les tunnels de NESS."
  if ! windows; then say "- It tells pages 'Windows', while $NAME itself says 'Linux' with every request. A site that compares the two notices." "- Il dit « Windows » aux pages, alors que $NAME dit « Linux » à chaque requête. Un site qui compare les deux le remarque."; fi
  say "- In rare cases a site can still find this computer's real time zone and processor. Don't count on it alone." "- Dans de rares cas, un site peut encore trouver le vrai fuseau horaire et le processeur de cet ordinateur. Ne comptez pas que sur lui."
  say "- Some sites lose push messages and offline use." "- Certains sites perdent les notifications et l'usage hors ligne."
  say "- A site stops working? Click the PrivateNESS icon and pause it." "- Un site ne marche plus ? Cliquez sur l'icône PrivateNESS et mettez en pause."
  say "- Keep the folder $SHOWN: the browser runs it from there." "- Gardez le dossier $SHOWN : le navigateur le lance de là."
  say "- Paste the same line again to bring it up to date and to look again." "- Collez la même ligne pour le mettre à jour et vérifier de nouveau."
  echo
}

page() { cat <<'PAGE'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data Poisoner</title>
<style>
:root { color-scheme: light dark;
  --sky: light-dark(#bfdcf7, #0d2747); --ink: light-dark(#0d2747, #e6f1fc); --soft: light-dark(#2b4a6e, #a9c6e4);
  --key: light-dark(#fff, #dfeaf6); --well: light-dark(#e2effb, #1c3d66); --edge: light-dark(#8db8e2, #06172c);
  --sun: #ffc933; --stop: #ff8f7a; --blue: #4890d8; }
* { box-sizing: border-box; }
body { margin: 0; min-height: 100dvh; background: var(--sky); color: var(--ink); font: 400 1.1rem/1.4 Fredoka, ui-rounded, "Nunito", system-ui, sans-serif; }
body[data-is=on] { --sky: light-dark(#ffe08a, #0d2747); --well: light-dark(#fff1c4, #2b4a6e); } body[data-is=on] :is(h1, td:last-child) { color: light-dark(#0d2747, #ffc933); }
body:is([data-is=on], [data-is=off]) h1 { font-size: clamp(2rem, 5.4vw, 3.6rem); }
body[data-is=off] { --sky: light-dark(#ffc6ba, #5a1f12); --well: light-dark(#ffe3dc, #7a2f1e); }
main { max-width: 60rem; margin: 0 auto; padding: clamp(1rem, 3vh, 2.4rem) clamp(1.1rem, 4vw, 2.5rem) 1rem; }
h1 { margin: 0 0 .4rem; font-size: clamp(1.7rem, 3.6vw, 2.5rem); line-height: 1.1; font-weight: 700; text-wrap: balance; }
p { margin: 0 0 .9rem; max-width: 40em; text-wrap: pretty; }
[hidden] { display: none !important; }
ol { list-style: none; margin: .8rem 0; padding: 0; display: grid; gap: .5rem; counter-reset: n; }
li { counter-increment: n; display: grid; grid-template-columns: 3rem minmax(0, 1fr) auto; gap: .4rem 1rem; align-items: center; background: var(--well); border-radius: 1.1rem; padding: .55rem 1.1rem; }
li::before { content: counter(n); font-size: 2rem; font-weight: 700; text-align: center; }
li small { display: block; color: var(--soft); font-size: 1rem; }
code { font: 500 1rem/1.4 ui-monospace, Consolas, monospace; overflow-wrap: anywhere; }
button { font: inherit; font-weight: 600; cursor: pointer; border: 0; color: #0d2747; background: var(--sun); border-radius: 1rem; padding: .5rem 1.1rem; box-shadow: 0 5px 0 #d69d00; }
button:active { transform: translateY(4px); box-shadow: 0 1px 0 #d69d00; }
:focus-visible { outline: 4px solid var(--blue); outline-offset: 3px; }
.pic { display: inline-flex; align-items: center; gap: .6rem; background: #fff; color: #1f2937; border-radius: .6rem; padding: .55rem .9rem; font: 500 .95rem/1.2 system-ui, sans-serif; } .pic * { white-space: nowrap; } li > .pic, li > button { justify-self: start; }
.pic i { width: 2.3rem; height: 1.3rem; border-radius: 1rem; background: #0b57d0; position: relative; } .pic i::after { content: ""; position: absolute; right: .18rem; top: .18rem; width: .94rem; height: .94rem; border-radius: 50%; background: #fff; }
.pic b { border: 1.5px solid #0b57d0; color: #0b57d0; border-radius: 1rem; padding: .25rem .8rem; font-weight: 600; }
.pic u { text-decoration: none; background: #2f7fe0; color: #fff; padding: .2rem .6rem; border-radius: .3rem; }
#look { display: flex; gap: .7rem; align-items: center; font-weight: 600; } #look::before { content: ""; width: 1rem; height: 1rem; border-radius: 50%; background: var(--blue); animation: hum 1.2s ease-in-out infinite alternate; }
@keyframes hum { from { opacity: .25; } to { opacity: 1; } }
@media (max-width: 700px) { .pic { flex-wrap: wrap; } h1 { overflow-wrap: anywhere; }  li { grid-template-columns: 2.4rem minmax(0, 1fr); } li > :nth-child(2) { grid-column: 2; } }
@media (max-height: 740px) and (min-width: 701px) { body { font-size: 1rem; } li small { font-size: .95rem; line-height: 1.3; } li::before { font-size: 1.6rem; } main { padding-top: .8rem; } p { margin-bottom: .5rem; } h1 { font-size: 1.8rem; } ol { margin: .5rem 0; gap: .4rem; } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }
iframe { display: none; }
#arrow { display: flex; flex-wrap: wrap; gap: .6rem 1rem; align-items: center; background: var(--well); border-radius: 1.1rem; padding: 1rem 1.1rem; margin: .8rem 0; }
table { border-collapse: collapse; margin: 1.4rem 0; } th, td { text-align: left; padding: .5rem 1.6rem .5rem 0; font-weight: 400; color: var(--soft); } tr + tr > * { border-top: 2px solid var(--well); }
td { font: 500 1.05rem/1.4 ui-monospace, Consolas, monospace; } td:nth-child(2) { text-decoration: line-through; } td:last-child { color: var(--ink); font-weight: 700; } tr:first-child th:last-child { color: var(--ink); font-weight: 600; }
</style>
</head>
<body>
<main>
  <h1 id="h" aria-live="polite"></h1>
  <p id="p"></p>
  <p><button id="voice" type="button" hidden></button></p>
  <ol id="steps"></ol>
  <div id="arrow" hidden><code></code><span class="pic">PrivateNESS <b>↻</b></span></div>
  <p id="look"></p>
  <table id="proof" hidden></table>
  <p id="more"></p>
</main>
<script>
"use strict";
const V = { dir: "@DIR@", ext: "@EXT@", name: "@NAME@", lang: "@LANG@", win: "@OS@" === "win" }, again = location.pathname !== "/", last = location.pathname === "/later" ? "later" : "end";
const W = {
 en: { h: "Four clicks, and trackers get nonsense", p: "The files are on this computer already. A browser never lets a program add an extension by itself, so these clicks are yours. This page notices by itself when it works.",
  copy: "Copy", copied: "Copied", look: "Not on yet. I look every two seconds and tell you here.", voice: "Read it to me", hush: "Quiet",
  s: [["Open the extensions page", "Press Copy, open a new tab, paste it at the top and press Enter:"], ["Switch on Developer mode", "Top right on that page. An older PrivateNESS in the list? Remove it first."],
      V.win ? ["Press Copy here, then Load unpacked there", "It is at the top left of the extensions page and appears after step 2."] : ["Press Load unpacked", "Top left, it appears after step 2."],
      V.win ? ["Choose the folder", "A window opens. Paste into the line Folder, then press Select Folder."] : ["Choose the folder", "Click Home on the left, click NESS-Data-Poisoner once, then click Open with the mouse. Enter does not work there."]],
  dev: "Developer mode", load: "Load unpacked", home: "Home", open: "Open", line: "Folder:", pick: "Select Folder", rows: ["Time zone", "System", "Screen", "Processor cores"], cols: ["Really", "Pages see"],
  on: ["It works", "A page just now got made-up values instead of this computer's real ones. One last test, when it suits you: finish what you have open in other tabs, then close " + V.name + " completely, all windows. It opens again by itself and looks once more."],
  later: ["On in this new window too", V.name + " may have kept running in the background. After the next start of this computer, paste the same line once more: then I look again."],
  gone: ["This page has stopped looking", "The window where you pasted the line is closed, or half an hour is over. Paste the line again to go on."],
  end: ["Still on after closing", "The Data Poisoner stays on. You can close this page."],
  more: "It does not hide your internet address, and in rare cases a site can still find the real time zone and processor. Some sites lose push messages and offline use. A site stops working? Click the PrivateNESS icon and pause it. Keep the folder: the browser runs it from there.",
  old: ["One more click for the new version", "The new files are here, but " + V.name + " still runs the older ones. Press Copy, open a new tab, paste it at the top and press Enter. Then press the round arrow on PrivateNESS. This page notices by itself."],
  wait: ["One moment", "I am looking whether it is still on."],
  off: ["It is off", "Pages see this computer's real values right now. Do not count on it. Open the extensions page: is PrivateNESS there, switched on, and there only once? Remove an older copy. Then reload this page."] },
 fr: { h: "Quatre clics, et les traqueurs reçoivent n'importe quoi", p: "Les fichiers sont déjà sur cet ordinateur. Un navigateur ne laisse jamais un programme ajouter une extension tout seul : ces clics sont donc pour vous. Cette page remarque toute seule quand cela marche.",
  copy: "Copier", copied: "Copié", look: "Pas encore actif. Je regarde toutes les deux secondes et je vous le dis ici.", voice: "Lisez-le-moi", hush: "Silence",
  s: [["Ouvrez la page des extensions", "Appuyez sur Copier, ouvrez un nouvel onglet, collez en haut et appuyez sur Entrée :"], ["Activez le mode développeur", "En haut à droite de cette page (parfois écrit Developer mode). Un ancien PrivateNESS dans la liste ? Retirez-le d'abord."],
      V.win ? ["Copiez ici, puis cliquez là-bas sur Charger l'extension non empaquetée", "En haut à gauche de la page des extensions, après l'étape 2 (parfois écrit Load unpacked)."] : ["Cliquez sur Charger l'extension non empaquetée", "En haut à gauche, après l'étape 2 (parfois écrit Load unpacked)."],
      V.win ? ["Choisissez le dossier", "Une fenêtre s'ouvre. Collez dans la ligne Dossier, puis cliquez sur Sélectionner un dossier."] : ["Choisissez le dossier", "Cliquez sur Dossier personnel à gauche, une fois sur NESS-Data-Poisoner, puis sur Ouvrir avec la souris. Entrée n'y marche pas."]],
  dev: "Mode développeur", load: "Charger l'extension…", home: "Dossier personnel", open: "Ouvrir", line: "Dossier :", pick: "Sélectionner un dossier", rows: ["Fuseau horaire", "Système", "Écran", "Cœurs du processeur"], cols: ["En vrai", "Ce que voient les pages"],
  on: ["Ça marche", "Une page vient de recevoir des valeurs inventées au lieu des vraies valeurs de cet ordinateur. Un dernier test, quand vous voulez : terminez ce qui est ouvert dans d'autres onglets, puis fermez " + V.name + " complètement, toutes les fenêtres. Il se rouvre tout seul et regarde encore une fois."],
  later: ["Actif aussi dans cette nouvelle fenêtre", V.name + " a pu continuer à tourner en arrière-plan. Après le prochain démarrage de cet ordinateur, collez la même ligne encore une fois : je regarderai de nouveau."],
  gone: ["Cette page ne regarde plus", "La fenêtre où vous avez collé la ligne est fermée, ou une demi-heure est passée. Collez la ligne à nouveau pour continuer."],
  end: ["Toujours actif après fermeture", "Le Data Poisoner reste actif. Vous pouvez fermer cette page."],
  more: "Il ne cache pas votre adresse internet, et dans de rares cas un site peut encore trouver le vrai fuseau horaire et le processeur. Certains sites perdent les notifications et l'usage hors ligne. Un site ne marche plus ? Cliquez sur l'icône PrivateNESS et mettez en pause. Gardez le dossier : le navigateur le lance de là.",
  old: ["Encore un clic pour la nouvelle version", "Les nouveaux fichiers sont là, mais " + V.name + " utilise encore les anciens. Appuyez sur Copier, ouvrez un nouvel onglet, collez en haut et appuyez sur Entrée. Puis cliquez sur la flèche ronde de PrivateNESS. Cette page le remarque toute seule."],
  wait: ["Un instant", "Je regarde s'il est toujours actif."],
  off: ["Il est inactif", "En ce moment, les pages voient les vraies valeurs de cet ordinateur. Ne comptez pas dessus. Ouvrez la page des extensions : PrivateNESS y est-il, activé, et une seule fois ? Retirez une ancienne copie. Puis rechargez cette page."] }
}[V.lang === "fr" ? "fr" : "en"];
document.documentElement.lang = V.lang;
const $ = id => document.getElementById(id), el = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; };
const copyable = text => { const b = el("button", W.copy); b.type = "button"; b.dataset.copy = text; b.onclick = async () => { await navigator.clipboard.writeText(text); b.textContent = W.copied; setTimeout(() => { b.textContent = W.copy; }, 2500); }; return b; };
const pics = [() => copyable(V.ext), () => { const s = el("span", W.dev, "pic"); s.append(el("i")); return s; }, () => { if (V.win) return copyable(V.dir); const s = el("span", "", "pic"); s.append(el("b", W.load)); return s; },
  () => { const s = el("span", "", "pic"); s.append(V.win ? W.line : W.home, el("u", V.win ? "…\\NESS-Data-Poisoner" : "NESS-Data-Poisoner"), el("b", V.win ? W.pick : W.open)); return s; }];
W.s.forEach(([head, how], i) => { const li = el("li"), d = el("div"), sm = el("small", how); d.append(el("strong", head), sm); if (i === 0 || (i === 2 && V.win)) d.append(el("code", i ? V.dir : V.ext)); li.append(d, pics[i]()); $("steps").append(li); });
$("arrow").firstChild.textContent = V.ext; $("arrow").firstChild.after(copyable(V.ext));
let is = "", misses = 0;
function show(now) {
  if (now === is) return; is = now;
  const t = { steps: [W.h, W.p], on: W.on, end: W.end, later: W.later, gone: W.gone, wait: W.wait, off: W.off, old: W.old }[now], good = ["on", "end", "later"].includes(now);
  document.body.dataset.is = good ? "on" : now === "off" ? "off" : ""; document.title = (good ? "♪ " : "") + (now === "steps" ? "Data Poisoner" : t[0]); $("h").textContent = t[0]; $("p").textContent = t[1];
  $("arrow").hidden = now !== "old"; $("steps").hidden = $("look").hidden = now !== "steps"; $("look").textContent = W.look; $("more").textContent = now === last ? W.more : ""; $("proof").hidden = now !== "on" || !$("proof").rows.length; if (now === "on") chime();
  if (talking) read();
}
// Three quiet notes for whoever is still on the other tab. Browsers allow them only after a click on this page.
function chime() {
  if (!navigator.userActivation?.hasBeenActive) return;
  try { const a = new AudioContext(); [523.25, 659.25, 783.99].forEach((f, i) => { const o = a.createOscillator(), g = a.createGain(), t = a.currentTime + i * .16; o.type = "triangle"; o.frequency.value = f; g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(.1, t + .02); g.gain.exponentialRampToValueAtTime(.0001, t + 1); o.connect(g).connect(a.destination); o.start(t); o.stop(t + 1); }); } catch {}
}
// This page was loaded before the extension: what it sees itself is real, as long as its first look says "off".
const real = [Intl.DateTimeFormat().resolvedOptions().timeZone, navigator.platform, screen.width + " x " + screen.height, navigator.hardwareConcurrency]; let honest = false;
function prove(sees) {
  const t = $("proof"); if (!honest || t.rows.length) return;
  const row = (tag, cells) => { const r = el("tr"); r.append(...cells.map((c, i) => el(i ? tag : "th", String(c)))); t.append(r); };
  const differ = W.rows.map((name, i) => [name, real[i], sees[i]]).filter(r => String(r[1]) !== String(r[2])); if (!differ.length) return;
  row("th", ["", ...W.cols]); differ.forEach(r => row("td", r));
}
// Only voices that live on this computer: the others send the text away.
let talking = false;
const voice = () => (window.speechSynthesis ? speechSynthesis.getVoices() : []).find(v => v.localService && v.lang.toLowerCase().startsWith(V.lang));
function read() {
  speechSynthesis.cancel(); if (!talking) return;
  const u = new SpeechSynthesisUtterance([$("h").textContent, $("p").textContent, ...(is === "steps" ? W.s.map(([a, b], i) => (i + 1) + ". " + a + ". " + b) : [])].join(". ")); u.voice = voice(); u.lang = V.lang; speechSynthesis.speak(u);
}
const offer = () => { $("voice").hidden = !voice(); $("voice").textContent = talking ? W.hush : W.voice; };
$("voice").onclick = () => { talking = !talking; offer(); read(); };
if (window.speechSynthesis) speechSynthesis.onvoiceschanged = offer;
show(again ? "wait" : "steps"); offer();
// What does a page see that is loaded this very moment?
addEventListener("message", e => {
  if (e.origin !== location.origin) return;
  document.querySelector("iframe")?.remove();
  heard = Date.now(); const { is: now, sees } = e.data;
  if (now === "on") { misses = 0; if (!again) prove(sees); show(again ? last : "on"); return; }
  if (now === "old") { misses = 0; if (is !== "on" && is !== last) show("old"); return; }
  if (is === "old") show(again ? "wait" : "steps");
  if (!again && is === "steps") honest = true;
  if (is === "gone") show(again ? "wait" : "steps");
  if (again && ++misses >= 5) show("off");
  else if (!again && is === "on") show("off");
});
let since = 0;      // a look that is still under way is not cut off, unless it takes very long
function look() { const old = document.querySelector("iframe"), age = Date.now() - since; if (age < (old ? 8000 : 1500)) return; old?.remove(); since = Date.now(); const f = el("iframe"); f.src = "/look?" + Date.now(); document.body.append(f); }
let heard = Date.now(), line;
const hold = () => { line = new EventSource("/here"); line.onmessage = look; };
hold(); look();
setInterval(() => {      // the terminal is closed: say so, and do not pretend to look
  look(); if (line.readyState === 2) hold();
  if (line.readyState !== 1 && Date.now() - heard > 10000 && is !== last) show("gone");
}, 2000);
</script>
</body>
</html>
PAGE
}

main() {
  set -uo pipefail
  local only=""; [ "${1:-}" != --files ] || only=1
  T="$(mktemp -d)"; SERVER=""; trap '[ -z "$SERVER" ] || kill "$SERVER" 2>/dev/null; rm -rf "${T:?}"' EXIT
  DIR="$HOME/NESS-Data-Poisoner"; SHOWN="$DIR"
  if windows; then DIR="$(cygpath -u "$USERPROFILE")/NESS-Data-Poisoner"; SHOWN="$(cygpath -w "$DIR")"; fi
  echo; bold 33 "♪ The Data Poisoner: trackers get nonsense instead of you." "♪ Le Data Poisoner : les traqueurs reçoivent n'importe quoi à votre place."
  case "$(uname -s)" in Darwin) stop "This line was not tried on a Mac yet, so it does nothing here." "Cette ligne n'a pas encore été essayée sur un Mac, elle ne fait donc rien ici." ;; esac
  [ "$(id -u)" != 0 ] || windows || [ -n "$only" ] || stop "Please run this as yourself, not as root: browsers refuse to run as root." "Lancez ceci avec votre propre utilisateur, pas root : les navigateurs refusent root."
  if [ "$(print_of "$DIR")" = "$PRINT" ]; then say "The files are here already, checked: $SHOWN" "Les fichiers sont déjà là, vérifiés : $SHOWN"
  else
    fetch "$T/new" || stop "The files did not arrive as they should. Nothing was installed." "Les fichiers ne sont pas arrivés comme il faut. Rien n'a été installé." \
      "Check the internet connection, then paste the line again." "Vérifiez la connexion internet, puis collez la ligne à nouveau."
    place || stop "The files could not be written to $SHOWN" "Les fichiers n'ont pas pu être écrits dans $SHOWN"
    say "Version $VERSION is here, every file checked: $SHOWN" "La version $VERSION est là, chaque fichier vérifié : $SHOWN"
  fi
  [ -z "$only" ] || { echo; return 0; }
  windows || [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || stop "This computer has no screen. Paste the line on the computer where you use the browser." "Cet ordinateur n'a pas d'écran. Collez la ligne sur l'ordinateur où vous utilisez le navigateur."
  choose
  serve || stop "The page that helps could not start." "La page d'aide n'a pas pu démarrer." "Open $EXT, switch on Developer mode, press Load unpacked and choose $SHOWN" "Ouvrez $EXT, activez le mode développeur, cliquez sur Charger l'extension non empaquetée et choisissez $SHOWN"
  open_page "http://127.0.0.1:$(cat "$T/port")/"
  echo; say "$NAME opens now with a page that shows four clicks. Leave this window open." "$NAME s'ouvre avec une page qui montre quatre clics. Laissez cette fenêtre ouverte."
  say "To stop: Ctrl and C." "Pour arrêter : Ctrl et C."
  follow; case $? in
    0) return 0 ;;
    1) stop "It is OFF after opening $NAME again: pages see this computer's real values. Do not count on it." "Il est INACTIF après la réouverture de $NAME : les pages voient les vraies valeurs. Ne comptez pas dessus." \
            "Open $EXT. PrivateNESS must be there, switched on, and only once. Then paste the line again." "Ouvrez $EXT. PrivateNESS doit y être, activé, une seule fois. Puis collez la ligne à nouveau." ;;
    3) echo; bold 33 "It was on when I last looked. The last test is still open." "Il était actif la dernière fois que j'ai regardé. Le dernier test reste à faire."
       say "Paste the line again when it suits you to close $NAME." "Collez la ligne à nouveau quand vous pourrez fermer $NAME."; echo; return 1 ;;
    *) stop "Half an hour is over and it is not on yet. Paste the line again when you have time." "Une demi-heure est passée et il n'est pas encore actif. Collez la ligne à nouveau quand vous aurez le temps." ;;
  esac
}
main "$@"
