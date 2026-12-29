# shellcheck shell=bash
# lib/hand.sh: the friendly side of the install (./deploy-ness.sh --hand, what get.sh runs).
# deploy-ness.sh and assemble.sh say what happens with "hand"; it goes as one plain sentence to the
# terminal and, on a desktop, to a page that only shows it (hand/hand.py). Details go to a log.
# Without --hand NESS_HAND is empty and nothing here does anything.

hand_word() {   # one sentence, in the user's language; with "home" as second word: from the screen's own (./ness)
  local l=en; case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) l=fr ;; esac
  awk -v k="$1" 'index($0, k "=") == 1 { print substr($0, length(k) + 2); exit }' "$HUB/hand/${2:-words}.$l"
}
# the window may be closed by now (hand_leave): then nobody is told, and the work goes on
hand_raw() { { printf "$@" > /dev/tty; } 2>/dev/null || true; }
hand_tell() { hand_raw '%s\n' "$*"; }
hand_text() { fold -s -w 74 <<< "$(hand_word "$1" home)" | while IFS= read -r l; do hand_tell "  $l"; done; }

# hand <layer|setup|all> <now|ok|skip|later|proof|wait|stop|done> [detail]
hand() {
  [ -n "${NESS_HAND:-}" ] && [ -d "$NESS_HAND" ] || return 0
  local t; t="$(printf '%s' "${3:-}" | tr '\t\r\n' '   ')"
  printf '%s\t%s\t%s\n' "$1" "$2" "$t" >> "$NESS_HAND/events"
  case "$2" in
    now)  hand_tell ""; hand_tell "  $(hand_word "$1.now") ..." ;;
    ok)   hand_raw '\r\033[K'; hand_tell "  $(printf '\033[1;33m♪ %s\033[0m' "$(hand_word "$1")")  $(hand_word proven)" ;;
    skip|later) hand_tell "  - $(hand_word "$1")  $(hand_word "$2")" ;;
    wait) [ -n "${HAND_SAID:-}" ] || case "$t" in *block*) hand_tell "  $(hand_word chain)"; HAND_SAID=1 ;; esac
          hand_raw '\r\033[K    %s' "$t" ;;
    stop) hand_tell ""; hand_tell "  $(printf '\033[1;31m%s\033[0m' "$(hand_word stop)")${t:+: $t}"
          hand_tell "  $(hand_word stop.do)"; hand_tell ""; hand_tell "    $(hand_line)"; hand_tell ""
          hand_tell "  $(hand_word stop.log)"; hand_tell "    $NESS_HAND/log" ;;
    done) hand_tell ""
          if ness_headless; then hand_tell "  $(printf '\033[1;32m%s\033[0m' "$(hand_word done)")"; hand_tell "  $(hand_word ready home)"; hand_tell ""; hand_tell "    $(hand_cmd)"; hand_tell ""
          else hand_tell "  $(printf '\033[1;32m%s\033[0m' "$(hand_word done)")  $t"; fi
          ! grep -q "	part	" "$NESS_HAND/events" || hand_tell "  $(hand_word part)"
          hand_tell "  $(hand_word done.again)  $(hand_line)"; hand_tell "" ;;
  esac
}
hand_line() { printf 'bash %q --hand' "$HUB/deploy-ness.sh"; }
hand_cmd() { if [ "$(readlink -f /usr/local/bin/ness 2>/dev/null)" = "$(readlink -f "$HUB/ness")" ]; then echo ness; else printf 'bash %q' "$HUB/ness"; fi; }
hand_over() { [ -n "${NESS_HAND:-}" ] && [ -d "$NESS_HAND" ] && ! grep -qE $'\t(stop|done)\t' "$NESS_HAND/events" && hand all stop; return 0; }

# greets, gets the password once. After it nothing of the machine's own talk reaches the terminal.
hand_hello() {
  [ -n "${NESS_HAND:-}" ] && return 0
  local d="${NESS_HOME:-$HOME/.ness}/hand"
  rm -rf "${d:?}"; sleep 1                     # a page of an earlier run ends when its folder is gone
  ( umask 077; mkdir -p "$d" && : > "$d/events" && : > "$d/log" ) || return 1
  export NESS_HAND="$d"
  hand_tell ""; hand_tell "  $(hand_word hello)"
  if hand_may_earn && ! ness_virtual; then hand_tell "  $(hand_word two home)"; else hand_tell "  $(hand_word hello.more)"; fi
}
hand_sudo() {    # the password, with a word of explanation, and only when it is needed
  ness_windows && return 0                     # nothing there needs it, and Windows 11 has a "sudo" of its own
  [ "$(id -u)" != 0 ] && command -v sudo >/dev/null 2>&1 && ! sudo -n true 2>/dev/null || return 0
  hand_tell ""; hand_tell "  $(hand_word pw)"
  sudo -p "  > " -v </dev/tty 2>/dev/tty && return 0
  hand_tell "  $(hand_word pw.no)"; return 1
}
hand_password() { hand_sudo && return 0; rm -rf "${NESS_HAND:?}"; return 1; }
hand_plain() {   # what the machine check wants to do, in plain words; what has none is shown as it is
  local k=""
  case "$1" in
    "install packages"*|*venv*) k=small ;;      emercoin.conf*) k=emercoin ;;
    "install Python"*) k=python ;;              "start the up-time count"*) k=uptime ;;
    *"on Skynet"*) k=phone ;;                   *wallets:*) k=wallets ;;
    *[Dd]ocker*) k=docker ;;                    *Yggdrasil*) k=yggdrasil ;;
    *Skywire*) k=skywire ;;                     "take the NESS link off"*) k=unlink ;;
    *"NESS link"*) k=link ;;                    *"NESS node"*|*ness-node*) k=node ;;
    *LBRTYnet*) k=radio ;;                      kernel:*) k=kernel ;;
    "the command ness"*) k=command ;;           "start NESS again"*) k=boot ;;
    "keep the ports"*) k=ports ;;               *swap*) k=swap ;;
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

# Without a screen, once: may this computer earn with Skywire? No answer, or "no", and nothing is given away.
hand_may_earn() { ness_headless && ! _d_in_docker && [ -z "$(ness_env_get "$HUB" NESS_EARN)" ]; }
hand_earn() {
  # a rented machine is told so in any case, in Docker too
  if ness_headless && ness_virtual && [ -z "$(ness_env_get "$HUB" NESS_EARN)" ]; then hand_tell ""; hand_text virtual; return 0; fi
  # in Docker nothing is earned: whoever wants to, or was never asked, hears how it can
  if ness_headless && _d_in_docker && [ "$(ness_env_get "$HUB" NESS_EARN)" != no ]; then
    hand_tell ""; hand_text docker; hand_tell ""; hand_tell "    bash $HUB/deploy-ness.sh --hand --native"; return 0
  fi
  hand_may_earn || return 0
  ness_py || { _d_apt python3 && ness_py; } || return 0      # a yes to the list was a yes to Python
  local k; k="$(NESS_EARN_BEFORE="$(ness_earn_kept)" "$NESS_PY" -I "$HUB/hand/home.py" "$HUB" ask)" || return 0
  ! ness_earn_ok "$k" || ness_env_set "$HUB" NESS_EARN "$k"
}
# From here on nobody is asked anything: the window may go. Not when Docker still needs the password now and then.
hand_leave() {
  [ -n "${NESS_HAND:-}" ] && ness_headless || return 0
  case "${E:-}" in sudo*) [ "$(id -u)" = 0 ] || sudo -k -n true 2>/dev/null || return 0 ;; esac
  trap '' HUP
  hand_tell ""; hand_text leave; hand_text look; hand_tell ""; hand_tell "    $(hand_cmd)"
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
  if ness_headless; then hand_tell ""; hand_text stay; else hand_tell "  $(hand_word keep)"; fi
  ! ness_windows || hand_tell "  $(hand_word wall)"
}
