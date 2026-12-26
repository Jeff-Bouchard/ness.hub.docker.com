# shellcheck shell=bash
# lib/hand.sh: the friendly side of the install (./deploy-ness.sh --hand, what get.sh runs).
# deploy-ness.sh and assemble.sh say what happens with "hand"; it goes as one plain sentence to the
# terminal and, on a desktop, to a page that only shows it (hand/hand.py). Details go to a log.
# Without --hand NESS_HAND is empty and nothing here does anything.

hand_word() {   # one sentence, in the user's language
  local l=en; case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) l=fr ;; esac
  awk -v k="$1" 'index($0, k "=") == 1 { print substr($0, length(k) + 2); exit }' "$HUB/hand/words.$l"
}
hand_tell() { printf '%s\n' "$*" > /dev/tty; }

# hand <layer|setup|all> <now|ok|skip|later|proof|wait|stop|done> [detail]
hand() {
  [ -n "${NESS_HAND:-}" ] && [ -d "$NESS_HAND" ] || return 0
  local t; t="$(printf '%s' "${3:-}" | tr '\t\r\n' '   ')"
  printf '%s\t%s\t%s\n' "$1" "$2" "$t" >> "$NESS_HAND/events"
  case "$2" in
    now)  hand_tell ""; hand_tell "  $(hand_word "$1.now") ..." ;;
    ok)   printf '\r\033[K' > /dev/tty; hand_tell "  $(printf '\033[1;33m♪ %s\033[0m' "$(hand_word "$1")")  $(hand_word proven)" ;;
    skip|later) hand_tell "  - $(hand_word "$1")  $(hand_word "$2")" ;;
    wait) [ -n "${HAND_SAID:-}" ] || case "$t" in *block*) hand_tell "  $(hand_word chain)"; HAND_SAID=1 ;; esac
          printf '\r\033[K    %s' "$t" > /dev/tty ;;
    stop) hand_tell ""; hand_tell "  $(printf '\033[1;31m%s\033[0m' "$(hand_word stop)")${t:+: $t}"
          hand_tell "  $(hand_word stop.do)"; hand_tell ""; hand_tell "    $(hand_line)"; hand_tell ""
          hand_tell "  $(hand_word stop.log)"; hand_tell "    $NESS_HAND/log" ;;
    done) hand_tell ""; hand_tell "  $(printf '\033[1;32m%s\033[0m' "$(hand_word done)")  $t"
          ! grep -q "	part	" "$NESS_HAND/events" || hand_tell "  $(hand_word part)"
          hand_tell "  $(hand_word done.again)  $(hand_line)"; hand_tell "" ;;
  esac
}
hand_line() { printf 'bash %q --hand' "$HUB/deploy-ness.sh"; }
hand_over() { [ -n "${NESS_HAND:-}" ] && [ -d "$NESS_HAND" ] && ! grep -qE $'\t(stop|done)\t' "$NESS_HAND/events" && hand all stop; return 0; }

# greets, gets the password once. After it nothing of the machine's own talk reaches the terminal.
hand_hello() {
  [ -n "${NESS_HAND:-}" ] && return 0
  local d="${NESS_HOME:-$HOME/.ness}/hand"
  rm -rf "${d:?}"; sleep 1                     # a page of an earlier run ends when its folder is gone
  ( umask 077; mkdir -p "$d" && : > "$d/events" && : > "$d/log" ) || return 1
  export NESS_HAND="$d"
  hand_tell ""; hand_tell "  $(hand_word hello)"; hand_tell "  $(hand_word hello.more)"
}
hand_password() {
  ness_windows && return 0                     # nothing there needs it, and Windows 11 has a "sudo" of its own
  [ "$(id -u)" != 0 ] && command -v sudo >/dev/null 2>&1 && ! sudo -n true 2>/dev/null || return 0
  hand_tell ""; hand_tell "  $(hand_word pw)"
  sudo -p "  > " -v </dev/tty 2>/dev/tty && return 0
  hand_tell "  $(hand_word pw.no)"; rm -rf "${NESS_HAND:?}"; return 1
}
hand_plain() {   # what the machine check wants to do, in plain words; what has none is shown as it is
  local k=""
  case "$1" in
    "install packages"*|*venv*) k=small ;;      emercoin.conf*) k=emercoin ;;
    "install Python"*) k=python ;;
    *"on Skynet"*) k=phone ;;                   *wallets:*) k=wallets ;;
    *[Dd]ocker*) k=docker ;;                    *Yggdrasil*) k=yggdrasil ;;
    *Skywire*) k=skywire ;;                     "take the NESS link off"*) k=unlink ;;
    *"NESS link"*) k=link ;;                    *"NESS node"*|*ness-node*) k=node ;;
    *LBRTYnet*) k=radio ;;                      kernel:*) k=kernel ;;
    *swap*) k=swap ;;
  esac
  [ -n "$k" ] && hand_word "fix.$k" || printf '%s\n' "$1"
}
hand_ask() {   # the one question: 0 yes, 1 no. "?" shows the exact list and asks again
  local x l; [ "$#" -gt 0 ] || return 0
  hand_tell ""; hand_tell "  $(hand_word ask)"
  for x in "$@"; do hand_plain "$x"; done | awk '!seen[$0]++' | while IFS= read -r l; do hand_tell "    - $l"; done
  while :; do
    printf '\n  %s ' "$(hand_word ask.q)" > /dev/tty; read -r x < /dev/tty || x=n
    [ "$x" = "?" ] || break
    hand_tell ""; for x in "$@"; do hand_tell "    - $x"; done
  done
  case "$x" in ''|y|Y|yes|o|O|oui) return 0 ;; esac
  hand_tell "  $(hand_word ask.no)"; rm -rf "${NESS_HAND:?}"; return 1
}

hand_page() {   # a desktop gets the page; over SSH the terminal says the same
  local open="" i url
  case "$(uname -s)" in
    Darwin) open=open ;;
    MINGW*|MSYS*) open=start ;;
    *) if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && [ -z "${SSH_CONNECTION:-}" ]; then command -v xdg-open >/dev/null 2>&1 && open=xdg-open
       elif command -v wslview >/dev/null 2>&1; then open=wslview; fi ;;
  esac
  if [ -n "$open" ] && ness_py; then
    local pid=$$; case "$(uname -s)" in MINGW*|MSYS*) pid=0 ;; esac
    # it outlives this window by a few minutes, or the page could not say how it ended
    ( trap '' HUP; umask 077; export HAND_LINE; HAND_LINE="$(hand_line)"
      exec "$NESS_PY" -I "$HUB/hand/hand.py" "$NESS_HAND" "$HAND_PORT" "$pid" </dev/null >/dev/null 2>>"$NESS_HAND/log" ) &
    for i in $(seq 25); do [ -s "$NESS_HAND/url" ] && break; sleep 0.2; done
    url="$(cat "$NESS_HAND/url" 2>/dev/null)"
    if [ -n "$url" ]; then
      "$open" "$url" >/dev/null 2>&1 </dev/null &
      hand_tell ""; hand_tell "  $(hand_word page)"; hand_tell "  $(hand_word page.again) $url"
    fi
  fi
  hand_tell "  $(hand_word keep)"
  ! ness_windows || hand_tell "  $(hand_word wall)"
}
