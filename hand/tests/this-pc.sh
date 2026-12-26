#!/usr/bin/env bash
# Tests the install on this computer with Docker, the way a person does it: looks first and stops if anything
# of yours is in the way, then runs the real line, then once more, and leaves a report without personal data
# in ~/ness-report.txt and on the clipboard. It deletes nothing, stops nothing and sends nothing.
main() {
  local br="${NESS_HUB_BRANCH:-claude/gallant-mayer-ffklms}" t0=$SECONDS
  local url="${NESS_GET:-https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/$br/get.sh}"
  local R="$HOME/ness-report.txt" H="${NESS_HOME:-$HOME/.ness}/hand" win=0 x room=0 stop=() note=() rc="not started" rc2="not run"
  case "$(uname -s)" in MINGW*|MSYS*) win=1 ;; esac
  say() { printf '%s\n' "$*"; }
  dk() { MSYS_NO_PATHCONV=1 docker "$@" 2>/dev/null | tr -d '\r'; }
  # nothing that says who or where you are, nothing that opens anything
  clean() { sed -E -e "s#$(printf '%s' "$HOME" | sed 's/[][\.*^$#+?(){}|]/\\&/g')#~#g" -e 's#([A-Za-z]:[\\/]+|/[a-z]/)Users[\\/]+[^\\/ "]+#~#g' \
      -e 's/([Pp]ass(word)?|[Tt]oken|[Ss]ecret|[Kk]ey|cookie)([A-Za-z_]*)["'"'"']? ?[:=] ?[^ ]+/\1\3=(removed)/g' \
      -e 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+/(address)/g' -e 's/[A-Za-z0-9+\/_=-]{33,}/(long)/g' \
      -e 's/\b(127\.0\.0\.1|0\.0\.0\.0)\b/<\1>/g; s/(^|[^<0-9.])[0-9]{1,3}(\.[0-9]{1,3}){3}/\1(ip)/g; s/<(127\.0\.0\.1|0\.0\.0\.0)>/\1/g' \
      -e "s/\b(${USERNAME:-${USER:-nobody-here}}|${COMPUTERNAME:-${HOSTNAME:-no-name-here}})\b/(name)/gI" -e 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r'; }

  say ""; say "  First I only look. Nothing is changed."
  [ "$(dk info -f '{{.OSType}}')" = linux ] || stop+=("Docker does not answer, or is set to Windows containers. Start Docker Desktop, wait until it says it is running, then paste the same line again.")
  if [ "${#stop[@]}" = 0 ]; then
    for x in lbrtynet emercoin-core chain-gate keybed ness-suite yggdrasil i2p-yggdrasil skywire ssh-gateway privateness ness-link ness-link-record ness-relay pyuheprng-privatenesstools dns-reverse-proxy doom; do
      [ -z "$(dk ps -aq -f "name=^/?$x\$")" ] || stop+=("There is already a container named $x.")
    done
    x="$(dk volume ls -q | grep -cE '(^|_)(emercoin-data|suite-data|privateness-data|skywire-data|keybed-home|yggdrasil-data)$')"
    [ "$x" = 0 ] || stop+=("There are already $x Docker volumes of an earlier NESS.")
  fi
  [ ! -e "$HOME/ness.hub.docker.com" ] || stop+=("There is already a folder ness.hub.docker.com in your home folder.")
  [ ! -e "${NESS_HOME:-$HOME/.ness}" ] || stop+=("There is already a folder .ness in your home folder.")
  x="$( { if [ "$win" = 1 ]; then netstat -ano; else ss -tuln; fi; } 2>/dev/null | grep -oE ':466[0-9][0-9]\b' | sort -u | tr -d ':\n' | sed 's/466/ 466/g')"
  [ -z "$x" ] || stop+=("Something already uses these ports:$x.")
  room="$(df -Pk "$HOME" | awk 'NR==2 { print int($4 / 1048576) }')"
  [ "${room:-0}" -ge "${NESS_PC_ROOM:-30}" ] || stop+=("Only $room GB of disk is free. It needs about ${NESS_PC_ROOM:-30}.")
  if [ "$win" = 1 ]; then
    ! tasklist 2>/dev/null | grep -qi emercoin || note+=("An Emercoin of your own is running. It is left alone.")
    [ ! -e "${APPDATA:-/nowhere}/Emercoin" ] || note+=("You have an Emercoin data folder. It is left alone.")
  fi

  report() {
    trap - EXIT INT TERM
    { say "NESS install test, $br"
      say "system: $(uname -sr), $(bash --version | head -1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1) bash, $(git --version)"
      say "docker: $(dk version -f '{{.Server.Version}} on {{.Server.Os}}/{{.Server.Arch}}'), compose $(dk compose version --short), $(dk info -f '{{.NCPU}} CPUs, {{.MemTotal}} bytes memory, {{.OperatingSystem}}'), disk free $room GB"
      say "first run: $rc, second run: $rc2, $(( (SECONDS - t0) / 60 )) minutes in all"
      for x in "${stop[@]}"; do say "STOPPED BEFORE STARTING: $x"; done
      for x in "${note[@]}"; do say "note: $x"; done
      if [ -s "$H/events" ] && [ "$rc" != "not started" ]; then
        say "-- steps"; grep -vE $'\twait\t' "$H/events" | tail -n 60 | tr '\t' ' '; grep -E $'\twait\t' "$H/events" | tail -n 1 | tr '\t' ' '
        say "-- containers"; dk ps -a --format '{{.Names}}: {{.Status}}' | grep -E '^(lbrtynet|emercoin-core|chain-gate|keybed|ness-suite|yggdrasil|skywire|ssh-gateway|privateness|pyuheprng-privatenesstools|dns-reverse-proxy|ness-link|doom)'
        [ "$rc" = 0 ] && [ "$rc2" = 0 ] || { say "-- last lines of the log"; tail -n 70 "$H/log"; }
      fi
    } 2>/dev/null | clean > "$R"
    say ""
    if [ "$win" = 1 ] && cat "$R" > /dev/clipboard 2>/dev/null; then say "  The report is copied. Go to the conversation and press Ctrl and V. It holds no name, address or password."
    else say "  The report is in $R"; fi
    say ""
  }
  trap report EXIT; trap 'exit 130' INT TERM

  for x in "${note[@]}"; do say "  - $x"; done
  if [ "${#stop[@]}" -gt 0 ]; then
    say ""; say "  I stop here, so that nothing of yours is touched:"; printf '    - %s\n' "${stop[@]}"; exit 1
  fi
  say "  Nothing is in the way."
  say "  Next is the real install. It downloads and builds for a while, then reads the public record. That can take hours."
  if [ "${NESS_PC_YES:-}" != 1 ]; then
    printf '  Press Enter to start, or n and Enter to stop: ' > /dev/tty; read -r x < /dev/tty || x=n
    case "$x" in ''|y|Y|yes|o|O|oui) ;; *) say "  All right. Nothing was changed."; exit 0 ;; esac
  fi
  curl -fsSL "$url" | NESS_HUB_BRANCH="$br" bash; rc=$?
  if [ "$rc" = 0 ]; then
    say ""; say "  Now the same once more, as after a restart. This is short."
    curl -fsSL "$url" | NESS_HUB_BRANCH="$br" bash; rc2=$?
  fi
  report
  [ "$rc" = 0 ] && [ "$rc2" = 0 ]
}
main "$@"
