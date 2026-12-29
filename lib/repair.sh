# shellcheck shell=bash
# lib/repair.sh — self-repair, run by EVERY ./deploy-ness.sh (so it can be rerun over itself as a
# repair). Needs lib/ports.sh loaded first.
#
#   ness_lock <hub>              one deploy at a time (a second run waits); stale locks are cleared
#   ness_fix_files <hub>         chmod +x every script, strip Windows CRLF from shell files/Dockerfiles
#   ness_port_resolve VAR PORT   a held port: our own leftover -> stop it; a systemd service ->
#                                systemctl stop; another container -> docker stop; anything else is
#                                never killed blindly: the hub moves to the next free 466xx port
#   ness_containers_repair <rt>  stale containers from older deploys (same name, other project) and
#                                exited / unhealthy / restarting ones are removed, volumes kept

_r_say()  { printf '\033[1;36m[repair]\033[0m %s\n' "$*"; }
_r_warn() { printf '  \033[33m!\033[0m %s\n' "$*"; }

# root, or passwordless sudo, or sudo that may prompt on a terminal; otherwise refuse.
ness_sudo() {
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) return 1 ;; esac      # the "sudo" of Windows 11 is another program
  if [ "$(id -u 2>/dev/null)" = 0 ]; then "$@"
  elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then sudo -n "$@"
  elif command -v sudo >/dev/null 2>&1 && [ -t 0 ]; then sudo "$@"
  else return 1; fi
}

# Does the program that wrote its number into this file still run? After a restart of the machine the same
# number can belong to another program: that one is not ours, and is never stopped.
ness_pid_ours() {
  local p w; p="$(tr -dc 0-9 2>/dev/null < "$1")"; [ -n "$p" ] && kill -0 "$p" 2>/dev/null || return 1
  case "${1##*/}" in emercoind.pid) w=emercoind ;; chain-gate.pid) w=gate.py ;; entropy-feed.pid) w=entropy-feed.py ;; *) return 1 ;; esac
  if ness_windows; then                        # Git Bash shows only the path: its own tools are never ours
    case "$(ps -p "$p" | tail -n 1)" in */nohup*) return 0 ;; */usr/bin/*) return 1 ;; *) return 0 ;; esac
  fi
  if [ -r "/proc/$p/cmdline" ]; then w="$(tr '\0' '\n' < "/proc/$p/cmdline" | grep -cE "(^|/)$w\$")"; else w="$(ps -p "$p" -o args= | grep -cF -- "$w")"; fi
  [ "$w" != 0 ]
}

ness_lock() {
  local hub="$1" d="$1/.ness-deploy.lock" i=0 other
  while ! mkdir "$d" 2>/dev/null; do
    other="$(cat "$d/pid" 2>/dev/null)"
    if [ -n "$other" ] && ! kill -0 "$other" 2>/dev/null; then
      _r_say "clearing a stale deploy lock (PID $other is gone)"; rm -rf "$d"; continue
    fi
    [ $((i % 15)) = 0 ] && _r_say "another deploy is running (PID ${other:-?}) — waiting for it"
    i=$((i + 1)); sleep 2
    [ "$i" -gt 900 ] && { _r_warn "waited 30 min for the other deploy; giving up"; return 1; }
  done
  echo $$ > "$d/pid"
  trap 'rm -rf "'"$d"'"' EXIT
}

# Bring this clone to GitHub's master before deploying, so a box never runs old scripts.
# Fast-forward only, and only when it is safe: on master (or main/dev with nothing of yours on it),
# no uncommitted edits to tracked files, no local commits GitHub lacks. Otherwise it says why and
# what to type, and deploys what is here. Silent for a plain unzipped folder. Returns 10 when it
# updated the scripts (the caller restarts itself on the new version).
# NESS_HUB_BRANCH (environment, then .env) follows another branch until master contains it.
ness_hub_update() {
  local hub="$1" br behind ahead owner
  [ -d "$hub/.git" ] && command -v git >/dev/null 2>&1 || return 0
  local G=(git -C "$hub" -c safe.directory="$hub")
  # under sudo in a clone that belongs to your user: run git as you, so no root-owned files appear
  owner="$(stat -c %U "$hub/.git" 2>/dev/null || echo "")"
  if [ "$(id -u)" = 0 ] && [ -n "$owner" ] && [ "$owner" != root ] && command -v sudo >/dev/null 2>&1; then
    G=(sudo -u "$owner" -H git -C "$hub" -c safe.directory="$hub")
  fi
  br="$("${G[@]}" rev-parse --abbrev-ref HEAD 2>/dev/null)" || return 0
  local want="${NESS_HUB_BRANCH:-}"
  [ -n "$want" ] || want="$(grep -E '^NESS_HUB_BRANCH=' "$hub/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' \r")"
  if [ -n "$want" ] && [ "$want" != master ] && [ "$br" = "$want" ]; then
    ness_env_set "$hub" NESS_HUB_BRANCH "$want"
    if timeout 30 "${G[@]}" fetch -q origin master 2>/dev/null && ! "${G[@]}" merge-base --is-ancestor HEAD FETCH_HEAD; then
      if timeout 30 "${G[@]}" fetch -q origin "$want" 2>/dev/null && [ "$("${G[@]}" rev-list --count HEAD..FETCH_HEAD)" != 0 ]; then
        if "${G[@]}" merge -q --ff-only FETCH_HEAD 2>/dev/null; then echo "[ness] hub: $want is now $("${G[@]}" log -1 --format='%h %cs')"; return 10; fi
        echo "[ness] hub: $want has changes of your own: not updated"; return 0
      fi
      echo "[ness] hub: $want $("${G[@]}" log -1 --format='%h %cs')"; return 0
    fi
  fi
  if ! timeout 30 "${G[@]}" fetch -q origin master 2>/dev/null; then
    echo "[ness] hub: $br $("${G[@]}" log -1 --format='%h %cs' 2>/dev/null) (GitHub not reachable: deploying what is here)"; return 0
  fi
  behind="$("${G[@]}" rev-list --count HEAD..FETCH_HEAD 2>/dev/null || echo 0)"
  ahead="$("${G[@]}" rev-list --count FETCH_HEAD..HEAD 2>/dev/null || echo 0)"
  local dirty; dirty="$("${G[@]}" -c core.fileMode=false status --porcelain --untracked-files=no 2>/dev/null)"
  if [ "$br" = master ] && [ "$behind" = 0 ]; then
    echo "[ness] hub: master $("${G[@]}" log -1 --format='%h %cs' 2>/dev/null) — same as GitHub"
    [ "$ahead" -gt 0 ] && echo "[ness]   $ahead local commit(s) not on GitHub yet (./push.sh sends them)"
    return 0
  fi
  if [ -z "$dirty" ] && [ "$ahead" = 0 ]; then
    echo "[ness] hub: updating $br $("${G[@]}" log -1 --format='%h %cs' 2>/dev/null) -> GitHub master $("${G[@]}" log -1 --format='%h %cs' FETCH_HEAD)"
    if [ "$br" = master ]; then "${G[@]}" merge -q --ff-only FETCH_HEAD || return 0
    else "${G[@]}" checkout -q -B master FETCH_HEAD && "${G[@]}" branch -q -u origin/master 2>/dev/null; fi
    return 10
  fi
  echo "[ness] hub: $br $("${G[@]}" log -1 --format='%h %cs' 2>/dev/null); GitHub master $("${G[@]}" log -1 --format='%h %cs' FETCH_HEAD) — not updated:"
  [ -n "$dirty" ] && echo "[ness]   you edited tracked files here (git status shows them); keep them with: git stash; git pull --rebase origin master; git stash pop"
  [ "$ahead" -gt 0 ] && echo "[ness]   $ahead local commit(s) GitHub lacks: send them with ./push.sh, or: git pull --rebase origin master"
  [ "$br" != master ] && echo "[ness]   on branch '$br': the hub lives on master (git checkout -B master origin/master)"
  return 0
}

ness_fix_files() {
  # An unzip on Windows, or by a tool that ignores Unix permissions, drops the exec bit:
  # every *.sh, the menu and every file that starts with #! (the root wrappers, Python tools) gets it back.
  local hub="$1" f nx=0 ncr=0
  # a clone made by Git for Windows has Windows line ends: containers and patches need them as they are on GitHub
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*)
    if [ -d "$hub/.git" ] && [ "$(git -C "$hub" config --local core.autocrlf)" != false ]; then
      while IFS= read -r f; do sed -i 's/\r$//' "$hub/$f" 2>/dev/null && ncr=$((ncr + 1))
      done < <(git -C "$hub" ls-files --eol | awk -F'\t' '$1 ~ /^i\/lf/ && $1 ~ /w\/(crlf|mixed)/ { print $2 }')
      git -C "$hub" config core.autocrlf false
      # git goes by the old sizes and would call every one of them edited: let it look again (your own edits stay)
      [ "$ncr" = 0 ] || { rm -f "$hub/.git/index"; git -C "$hub" reset -q; }
    fi ;;
  esac
  while IFS= read -r -d '' f; do
    case "$f" in
      *.sh|*/menu|*/Dockerfile*) ;;
      *) [ "$(head -c2 "$f" 2>/dev/null | tr -d '\0')" = '#!' ] || continue ;;
    esac
    case "$f" in
      *.sh|*/menu|*/Dockerfile*)
        if [ -s "$f" ] && grep -q $'\r' "$f" 2>/dev/null; then
          sed -i 's/\r$//' "$f" 2>/dev/null && ncr=$((ncr + 1))
        fi ;;
    esac
    case "$f" in
      */Dockerfile*) ;;
      *) [ -x "$f" ] || { chmod +x "$f" 2>/dev/null && nx=$((nx + 1)); } ;;
    esac
  done < <(find "$hub" \( -name .git -o -name .git-push -o -name node_modules -o -name .venv -o -name venv \
                          -o -name vendor -o -name __pycache__ -o -name build \) -prune \
             -o -type f \( -name '*.sh' -o -name menu -o -name 'Dockerfile*' -o -name '*.py' -o ! -name '*.*' \) \
             -size -1024k -print0 2>/dev/null)
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) nx=0 ;; esac         # Windows keeps no such mark: nothing to say
  [ "$nx" -gt 0 ] && _r_say "made $nx script(s) executable"
  [ "$ncr" -gt 0 ] && _r_say "stripped Windows line endings (CRLF) from $ncr file(s)"
  return 0
}

# Compose project of this hub: COMPOSE_PROJECT_NAME (env, then .env), else the compose file's name:.
ness_project() {
  local hub="$1" p="${COMPOSE_PROJECT_NAME:-}"
  [ -n "$p" ] || p="$(grep -E '^COMPOSE_PROJECT_NAME=' "$hub/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' \r")"
  [ -n "$p" ] || p="$(sed -n 's/^name:[[:space:]]*//p' "$hub/docker-compose.yml" | head -1 | tr -d "\"' \r")"
  echo "$p"
}

_ness_port_vars() { echo "$NESS_PORT_DEFAULTS" | sed -n 's/=.*//p'; }

ness_port_next_free() {
  local p v used=" 42424 "
  for v in $(_ness_port_vars); do used="$used${!v} "; done
  for p in $(seq 46600 46699); do
    [[ "$used" == *" $p "* ]] && continue
    ness_port_holder "$p" >/dev/null 2>&1 && continue
    ness_port_usable "$p" || continue
    echo "$p"; return 0
  done
  return 1
}

# Units the hub never stops, whatever holds a port.
_ness_protected_unit() {
  case "$1" in
    docker.service|containerd.service|podman.service|ssh.service|sshd.service|dbus*|systemd-*|user@*|getty*|NetworkManager*|networking.service|init.scope|-) return 0 ;;
  esac
  return 1
}

# ness_port_resolve VAR PORT [RUNTIME]  — returns 0 when PORT (or its replacement) is usable.
ness_port_resolve() {
  local var="$1" p="$2" rt="${3:-}" hub="${HUB:-.}" proj owners line pid comm unit scope cmd acted=0 c name cproj
  if ! ness_port_holder "$p" >/dev/null 2>&1; then     # nobody listens there, but a connection may sit on it (lib/ports.sh)
    ness_port_usable "$p" && return 0
    _r_say "port $p: a connection of another program uses it, waiting for its end"
    for ((c = 0; c < ${NESS_PORT_WAIT:-70}; c += 2)); do sleep 2; ness_port_usable "$p" && return 0; done
    rt="" acted=2                                       # it stays: nobody is stopped for it, the hub moves (3.)
  fi
  proj="$(ness_project "$hub")"

  # 1. a container publishes it: ours is fine; another project's is stopped
  if [ -n "$rt" ]; then
    while IFS='|' read -r name cproj; do
      [ -n "$name" ] || continue
      if [ "$cproj" = "$proj" ]; then return 0; fi
      _r_say "port $p: container $name (${cproj:-not compose}) holds it — docker stop $name"
      $rt stop "$name" >/dev/null 2>&1 && acted=1
    done < <({ $rt ps --filter "publish=$p" --format '{{.Names}}|{{.Label "com.docker.compose.project"}}'
               $rt ps --filter "publish=$p/udp" --format '{{.Names}}|{{.Label "com.docker.compose.project"}}'; } 2>/dev/null | sort -u)
  fi

  # 2. a process: who is it, under which systemd unit
  if [ "$acted" = 0 ]; then
    if [ "$(id -u)" = 0 ]; then owners="$(python3 "$hub/lib/portowner.py" "$p" 2>/dev/null)"
    else owners="$(ness_sudo python3 "$hub/lib/portowner.py" "$p" 2>/dev/null || "${NESS_PY:-python3}" "$hub/lib/portowner.py" "$p" 2>/dev/null)"; fi
    while IFS=$'\t' read -r pid comm unit scope cmd; do
      [ -n "$pid" ] || continue
      # our own native stack (./ness-native.sh) — containers replace it
      if [ -n "$rt" ] && { grep -qx "$pid" "${NESS_HOME:-$HOME/.ness}"/run/*.pid 2>/dev/null \
           || [[ "$cmd" == *ness-suite/scripts/launch.py* || "$cmd" == *entropy-feed.py* || "$cmd" == *"/.ness/emercoin/"* ]]; }; then
        _r_say "port $p: the native NESS stack holds it — ./ness-native.sh stop (containers take over)"
        bash "$hub/ness-native.sh" stop >/dev/null 2>&1; acted=1; continue
      fi
      if [ "$comm" = docker-proxy ]; then
        _r_warn "port $p: a Docker proxy with no running container holds it — restarting Docker clears it"
        ness_sudo systemctl restart docker >/dev/null 2>&1 && acted=1; continue
      fi
      if [[ "$unit" == *.service ]] && ! _ness_protected_unit "$unit"; then
        if [[ "$scope" == user:* ]]; then
          _r_say "port $p: $comm (PID $pid) of user unit $unit — systemctl --user stop $unit"
          if [ "${scope#user:}" = "$(id -u)" ]; then systemctl --user stop "$unit" && acted=1
          else ness_sudo systemctl --user -M "$(id -nu "${scope#user:}" 2>/dev/null)@" stop "$unit" >/dev/null 2>&1 && acted=1; fi
        else
          _r_say "port $p: $comm (PID $pid) of service $unit — systemctl stop $unit"
          if ness_sudo systemctl stop "$unit"; then acted=1
            ness_sudo systemctl is-enabled "$unit" >/dev/null 2>&1 && _r_warn "$unit starts again at boot: sudo systemctl disable $unit if it should stay off"
          else _r_warn "could not stop $unit (no sudo)"; fi
        fi
        continue
      fi
      _r_say "port $p: $comm (PID $pid${unit:+, $unit}) holds it — not a service the hub may stop"
    done <<< "$owners"
  fi

  if [ "$acted" = 1 ]; then
    for c in 1 2 3 4 5 6 7 8 9 10; do ness_port_holder "$p" >/dev/null 2>&1 || { _r_say "port $p is free now"; return 0; }; sleep 1; done
  fi

  # 3. still held by something we must not kill: the hub moves, not the other program
  if [ "$var" = LBRTY ]; then
    _r_warn "42424/udp is LBRTY's protocol port and cannot move; the holder above must be stopped by hand"
    return 1
  fi
  local np; np="$(ness_port_next_free)" || { _r_warn "no free port left in 46600-46699"; return 1; }
  ness_env_set "$hub" "$var" "$np"; export "$var=$np"
  _r_say "port $p stays with its holder; $var moves to $np (written to .env)"
  return 0
}

# Containers do the work: the same programs must not start directly on this machine as well. At the next start whoever is first
# takes the port, and Docker does not try a second time. Skywire opens its port only once it has joined its network, so it may be
# running without being seen at the ports. What is installed and its keys stay; ./deploy-ness.sh --native starts them again.
ness_native_off() {
  local u own=1
  command -v systemctl >/dev/null 2>&1 || return 0
  grep -qs ":$SKYWIRE_PORT'" "${NESS_SKYWIRE_CONF:-/etc/skywire.conf}" || own=0      # somebody's own Skywire, on ports of its own
  for u in ness-start ness-node lbrtynet ness-link ness-link-record ness-uptime ness-skywire-update.timer skywire; do
    systemctl is-enabled -q "$u" 2>/dev/null || systemctl is-active -q "$u" 2>/dev/null || continue
    case "$u" in *skywire*) [ "$own" = 1 ] || continue ;; esac
    _r_say "$u: containers do this work here — systemctl disable --now $u"
    ness_sudo systemctl disable --now "$u" >/dev/null 2>&1 || _r_warn "could not stop $u; it may take a port from the containers at the next start"
  done
}

# Every host port this hub publishes, resolved in one pass.
ness_ports_resolve_all() {
  local rt="${1:-}" v bad=0
  ness_port_resolve LBRTY 42424 "$rt" || bad=1
  # lbrtynet publishes every port of the table, whichever services run behind it
  for v in $(_ness_port_vars); do
    ness_port_resolve "$v" "${!v}" "$rt" || bad=1
  done
  return "$bad"
}

# Containers left by older deploys or stuck: removed (named volumes stay), compose recreates them.
ness_containers_repair() {
  local rt="$1" hub="${HUB:-.}" proj n info st cproj health
  proj="$(ness_project "$hub")"
  for n in $(sed -n 's/^[[:space:]]*container_name:[[:space:]]*//p' "$hub/docker-compose.yml" | tr -d "\"' \r"); do
    info="$($rt inspect -f '{{.State.Status}}|{{index .Config.Labels "com.docker.compose.project"}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$n" 2>/dev/null)" || continue
    IFS='|' read -r st cproj health <<< "$info"
    if [ "$cproj" != "$proj" ]; then
      _r_say "container $n belongs to an older deploy (${cproj:-no project}) — removing it (volumes kept)"
      $rt rm -f "$n" >/dev/null 2>&1; continue
    fi
    case "$st:$health" in
      created:*|exited:*|dead:*|restarting:*|*:unhealthy)
        [ "$st" = running ] && st="$health"
        _r_say "container $n is $st — removing it so it is recreated (volumes kept)"
        $rt rm -f "$n" >/dev/null 2>&1 ;;
    esac
  done
}

# Wait until the given services are healthy (or running without a healthcheck). Returns the
# names still not healthy on stdout after the timeout.
ness_wait_healthy() {
  local rt="$1" timeout="$2"; shift 2
  local t=0 s left
  while :; do
    left=""
    for s in "$@"; do
      case "$($rt inspect -f '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$s" 2>/dev/null)" in
        running\|healthy|running\|none) ;;
        *) left="$left $s" ;;
      esac
    done
    [ -z "$left" ] && return 0
    [ "$t" -ge "$timeout" ] && { echo "$left"; return 1; }
    sleep 5; t=$((t + 5))
  done
}
