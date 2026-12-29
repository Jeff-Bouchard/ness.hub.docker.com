# shellcheck shell=bash
# lib/doctor.sh — run by every ./deploy-ness.sh: find what this machine is missing, list it, ask once
# (Enter = fix all, n = none, or the numbers to fix), fix with sudo, then deploy.
# Needs lib/ports.sh and lib/repair.sh (ness_sudo) loaded, and HUB, MODE, DOCTOR_YES set.

DOC_DESC=() DOC_FIX=()
_d_add() { DOC_DESC+=("$1"); DOC_FIX+=("$2"); }
_d_ok()  { printf '  \033[32m✓\033[0m %s\n' "$*"; }
_d_bad() { printf '  \033[31m✗\033[0m %s\n' "$*"; }
_d_say() { printf '\033[1;36m[doctor]\033[0m %s\n' "$*"; }

_d_has_apt() { command -v apt-get >/dev/null 2>&1 && command -v dpkg-query >/dev/null 2>&1; }
_d_pkg_ok()  { dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q "install ok installed"; }
_d_apt() {   # apt-get install, non-interactive, with one update first
  [ -n "${_D_APT_UPDATED:-}" ] || { ness_sudo env DEBIAN_FRONTEND=noninteractive apt-get update -q >/dev/null; _D_APT_UPDATED=1; }
  ness_sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends "$@"
}
# the user the stack runs as (sudo ./deploy-ness.sh runs it as root: that is who it is)
_d_user() { id -un; }
_d_home() { echo "$HOME"; }

# does NESS run in containers here? ./deploy-ness.sh decides it once (in_docker); whoever else asks has only the word --docker
_d_in_docker() { [ "$MODE" = --docker ] || { [ "$MODE" = auto ] && declare -F in_docker >/dev/null && in_docker; }; }

# ── checks ──────────────────────────────────────────────────────────────────────────────────────
_D_PKGS=""
doctor_scan() {
  _d_say "checking this machine ($(uname -s)/$(uname -m), user $(_d_user))"
  local p need=""

  # 1. system packages: python venv + pip, and what pip needs to build packages that ship no
  #    wheel for this CPU (ARM), plus git/curl/iproute2 for the hub itself
  if _d_has_apt; then
    need="curl ca-certificates git tar xz-utils iproute2 procps python3 python3-venv python3-pip python3-dev build-essential pkg-config libffi-dev libssl-dev libxml2-dev libxslt1-dev qrencode"
    ness_lbrty_installed || need="$need libnanomsg-dev"
    for p in $need; do _d_pkg_ok "$p" || _D_PKGS="$_D_PKGS $p"; done
    if [ -n "$_D_PKGS" ]; then _d_bad "missing packages:$_D_PKGS"; _d_add "install packages:$_D_PKGS" _dfix_packages
    else _d_ok "system packages"; fi
  else
    if ness_windows && ! ness_py; then
      _d_bad "Python 3.10 or newer is missing"
      if command -v winget >/dev/null 2>&1; then _d_add "install Python 3.12 for this user (winget, from python.org)" _dfix_python_win
      else _d_bad "no winget here: install Python from python.org, then run this again"; fi
    fi
    for p in curl git; do command -v "$p" >/dev/null 2>&1 || _d_bad "$p missing — install it with your package manager"; done
    ness_windows || "$NESS_PY" -c "import venv, ensurepip" 2>/dev/null || _d_bad "python3 venv/pip missing — install your distribution's python3 venv and pip packages"
  fi

  # 2. Python virtual environments that exist but have no pip (created before python3-venv was there)
  local v
  for v in "${NESS_HOME:-$HOME/.ness}/entropy/venv" "$HUB/ness-suite/.venv"; do
    if [ -d "$v" ] && ! "$v/bin/python" -m pip --version >/dev/null 2>&1 && ! "$v/Scripts/python.exe" -m pip --version >/dev/null 2>&1; then
      _d_bad "broken Python venv (no pip): $v"; _d_add "rebuild the broken venv $v" "_dfix_venv $(printf %q "$v")"
    fi
  done

  # 3. your emercoin.conf on stock ports (native). With containers the hub has an Emercoin of its own: yours is left alone
  if ! _d_in_docker; then
    local dd conf rp
    dd="$HOME/.emercoin"; [ -n "${APPDATA:-}" ] && dd="$APPDATA/Emercoin"
    conf="$dd/emercoin.conf"
    if [ -f "$conf" ]; then
      rp="$(sed -n 's/^[[:space:]]*rpcport[[:space:]]*=[[:space:]]*//p' "$conf" | tail -1 | tr -d ' \r')"; rp="${rp:-6662}"
      if [[ "$NESS_STOCK_PORTS" == *" $rp "* ]]; then
        _d_bad "emercoin.conf: RPC on stock port $rp"
        _d_add "emercoin.conf: rpcport=$EMERCOIN_PORT_RPC, port=$EMERCOIN_PORT_P2P (backup kept; Emercoin is stopped here, the deploy starts it again)" "_dfix_emcconf $(printf %q "$conf")"
      else _d_ok "emercoin.conf ports ($rp)"; fi
    fi
  fi

  # 4. Docker (only when you asked for containers)
  if [ "$MODE" = --docker ]; then
    if ! command -v docker >/dev/null 2>&1; then
      _d_bad "Docker is not installed"; _d_add "install Docker + compose from your distribution, start it, add $(_d_user) to the docker group" _dfix_docker_install
    elif ! docker info >/dev/null 2>&1; then
      if ness_sudo docker info >/dev/null 2>&1; then
        _d_bad "$(_d_user) is not in the docker group"; _d_add "add $(_d_user) to the docker group (takes effect at next login; sudo is used meanwhile)" _dfix_docker_group
      else _d_bad "Docker is installed but not running"; _d_add "start Docker now and at boot (systemctl enable --now docker)" _dfix_docker_start; fi
    else _d_ok "Docker"; fi
  fi

  # a machine without a screen (not the Raspberry Pi image, which has its own start)
  if ness_headless && [ "${NESS_IMAGE_BUILD:-0}" != 1 ]; then
    if [ "$(readlink -f "$_D_CMD" 2>/dev/null)" = "$(readlink -f "$HUB/ness")" ]; then _d_ok "the command ness"
    elif [ ! -e "$_D_CMD" ] || [ -L "$_D_CMD" ]; then _d_bad "no command ness yet"; _d_add "the command ness: $_D_CMD -> $HUB/ness" _dfix_cmd; fi
    if [ -d /run/systemd/system ] && [ ! -e /etc/systemd/system/ness.service ] && ! _d_in_docker; then
      if _d_boot_unit | cmp -s - "$_D_BOOT"; then _d_ok "NESS starts again after a power cut"
      else _d_bad "after a power cut NESS would stay off"; _d_add "start NESS again after a power cut (${_D_BOOT##*/}, as $(_d_user))" _dfix_boot; fi
    fi
  fi

  if [ -d /run/systemd/system ] && _d_in_docker && [ "${RT:-}" != podman ]; then
    if _d_keep_ok; then _d_ok "NESS's containers come back after a restart, the network first"
    else _d_bad "after a restart some of NESS's containers could stay off"
      _d_add "start NESS again after a restart, the network first (${_D_BACK##*/}: root's own copy of lib/keep.sh; it starts this project's containers and nothing else)" _dfix_keep; fi
  fi

  # NESS's ports lie among those Linux gives to outgoing connections: without a word of ours one of them can be taken at a start
  if [ -e "$_D_KEPT" ] && ! grep -qE '^[^ ]+ /proc/sys [^ ]+ ro' /proc/mounts; then      # in some containers nobody may set it
    if _d_ports_kept < "$_D_KEPT" && { [ ! -d /run/systemd/system ] || _d_ports_unit | cmp -s - "$_D_PORTS"; }; then _d_ok "NESS's ports are kept free"
    else _d_bad "an outgoing connection of any program could take one of NESS's ports"
      _d_add "keep the ports 42424 and 46600-46699 out of outgoing connections, at every start of this machine (${_D_PORTS##*/}; what others keep free stays so)" _dfix_ports; fi
  fi

  # 5. the mandatory floor around Emercoin: Yggdrasil, Skywire, LBRTYnet (native)
  #    With containers they run there. Directly on the machine as well, both would want the same ports at every start.
  if [ "$(uname -s)" = Linux ] && ! _d_in_docker; then
    if command -v yggdrasil >/dev/null 2>&1; then
      if [ ! -f /etc/yggdrasil/yggdrasil.conf ] && [ "${NESS_IMAGE_BUILD:-0}" != 1 ]; then
        # Debian's package ships no config, and its service starts with -useconffile
        _d_bad "Yggdrasil has no /etc/yggdrasil/yggdrasil.conf (its service cannot start)"
        _d_add "create Yggdrasil's config on this machine (yggdrasil -genconf: its own new keys), then start it" "_dfix_ygg_conf && _dfix_ygg_start"
      elif pgrep -x yggdrasil >/dev/null 2>&1; then _d_ok "Yggdrasil running"
      else _d_bad "Yggdrasil installed, not running"; _d_add "start Yggdrasil now and at boot (systemctl enable --now yggdrasil)" _dfix_ygg_start; fi
    elif _d_has_apt; then _d_bad "Yggdrasil not installed"; _d_add "install Yggdrasil (apt) and start it" _dfix_ygg_install; fi
    if [ -n "$(ness_skywire_bin)" ] && [ ! -f /opt/skywire/skywire.json ] && [ "${NESS_IMAGE_BUILD:-0}" != 1 ]; then
      _d_bad "Skywire has no visor config (/opt/skywire/skywire.json)"
      _d_add "create Skywire's visor config on this machine (its own new keys), on the hub's 466xx ports, and start it" "_dfix_skywire_ports && _dfix_skywire_start"
    elif [ -n "$(ness_skywire_bin)" ]; then
      local sp kv off=""
      sp="$(sed -n "s/^HVHTTPADDR='.*:\([0-9]*\)'.*/\1/p" /etc/skywire.conf 2>/dev/null)"        # its own settings are root's
      if ! _d_sky_private_ok; then
        _d_bad "Skywire's own defaults apply: a VPN server and a proxy open to everyone, a survey of this machine"
        _d_add "Skywire by the hub's rules, before every start: no program by itself, no survey, no transports to strangers by itself, Emercoin's STUN list" "_dfix_sky_private"
      fi
      for kv in $(_d_sky_want); do grep -qxF "${kv%%=*}='${kv#*=}'" /etc/skywire.conf 2>/dev/null || off="$off ${kv%%=*}"; done
      if [ -f /etc/skywire.conf ] && [ -n "$off" ]; then
        _d_bad "Skywire addresses not on the hub's 466xx ports / bind (hypervisor UI now ${sp:-?}; to set:$off)"
        _d_add "Skywire on 466xx: UI $SKYWIRE_PORT, desk $SKYWIRE_DESK_PORT, chat $SKYWIRE_CHAT_PORT, web $SKYWIRE_WEB_PORT, CLI $SKYWIRE_CLI_PORT (/etc/skywire.conf, backup kept), then start it" "_dfix_skywire_ports && _dfix_skywire_start"
      elif ness_skywire_running; then
        _d_ok "Skywire running (UI port ${sp:-?})"
        if _d_skynet_published "$SUITE_MESH_PORT"; then _d_ok "NESS console on Skynet (port $SUITE_MESH_PORT, owner/guest by Skywire key)"
        else _d_bad "NESS console not on Skynet yet"
          _d_add "publish the console on Skynet: <this visor's key>.skynet:$SUITE_MESH_PORT, caller's key injected (pair your phone from the console)" _dfix_skynet_publish; fi
        if [ "$(_d_wallet_mode)" = off ]; then :
        elif _d_skynet_published "$NESS_WALLET_MESH_PORT"; then _d_ok "NESS node for Skywire tab wallets on the mesh (port $NESS_WALLET_MESH_PORT, $(_d_wallet_mode))"
        else _d_bad "NESS node not offered to Skywire tab wallets yet"
          _d_add "offer this NESS node to Skywire tab wallets: <this visor's key>:$NESS_WALLET_MESH_PORT, read + inject only, $(_d_wallet_mode) keys" _dfix_wallet_publish; fi
        if ! _d_uptime_wanted; then :
        elif _d_uptime_ok; then _d_ok "up-time count: this licence answers and asks"
        else _d_bad "up-time count: the service of this licence does not run as it should"
          _d_add "start the up-time count for this licence: it answers and asks over Skywire, and cannot spend" _dfix_uptime; fi
      else _d_bad "Skywire installed, not running"; _d_add "start Skywire now and at boot (systemctl enable --now skywire)" _dfix_skywire_start; fi
    elif _d_has_apt; then _d_bad "Skywire not installed"; _d_add "install Skywire from Skycoin's apt repository (skyrepo.deb, then skywire-bin), on 466xx ports, and start it" "_dfix_skywire && _dfix_skywire_ports && _dfix_skywire_start"; fi
    # the NESS node (Privateness): this box's chain, and the node Skywire tab wallets use over the mesh
    if [ -x /usr/local/bin/privateness ] && ! bash "$HUB/privateness/ness-node-setup.sh" bin-ok; then
      _d_bad "NESS node program is not the hub's Skycoin commit"
      _d_add "move the NESS node to the hub's Skycoin commit: build it, keep a copy of a 0.27.1 chain, restart ness-node.service" "_dfix_nessnode && _dfix_nessnode_start"
    elif [ -x /usr/local/bin/privateness ] && bash "$HUB/privateness/ness-node-setup.sh" unit-ok; then
      local nst
      if nst="$(bash "$HUB/privateness/ness-node-setup.sh" status 2>/dev/null)"; then _d_ok "$nst"
      elif [ "${NESS_IMAGE_BUILD:-0}" = 1 ]; then systemctl is-enabled -q ness-node 2>/dev/null && _d_ok "NESS node installed (starts at first boot)" \
        || { _d_bad "NESS node not enabled"; _d_add "start the NESS node at every boot" _dfix_nessnode_start; }
      else _d_bad "NESS node installed, not answering on 127.0.0.1:$PRIVATENESS_PORT_RPC"
        _d_add "start the NESS node now and at boot (systemctl enable --now ness-node)" _dfix_nessnode_start; fi
    elif [ -x /usr/local/bin/privateness ]; then
      _d_bad "NESS node unit or ness.toml not the hub's"
      _d_add "rewrite ness-node.service: P2P $PRIVATENESS_PORT_P2P, API 127.0.0.1:$PRIVATENESS_PORT_RPC, then restart it" "_dfix_nessnode_unit && _dfix_nessnode_start"
    else
      _d_bad "NESS node not installed"
      _d_add "build the NESS node (Skycoin develop at the hub's commit, with ness.toml), run it as ness-node.service on 466xx ports (API on loopback: read + inject, no wallet)" "_dfix_nessnode && _dfix_nessnode_start"
    fi
    # the NESS link: other hubs' NESS nodes over our own relays. Nothing needs it, so a failed build stops nothing.
    if bash "$HUB/ness-link/ness-link-setup.sh" wanted; then
      local lst
      if ! bash "$HUB/ness-link/ness-link-setup.sh" bin-ok; then
        _d_bad "NESS link not installed, or not this hub's version"
        _d_add "build the NESS link and run it as ness-link.service (UDP $NESS_LINK_PORT; half an hour or more on a Raspberry Pi; NESS works without it)" "_dfix_link install && _dfix_link start"
      elif ! bash "$HUB/ness-link/ness-link-setup.sh" unit-ok; then
        _d_bad "NESS link units do not match .env"; _d_add "rewrite the NESS link's units from .env and restart it" "_dfix_link unit && _dfix_link start"
      elif lst="$(bash "$HUB/ness-link/ness-link-setup.sh" status 2>/dev/null)"; then _d_ok "$(head -2 <<<"$lst" | paste -sd' ' -)"
      elif [ "${NESS_IMAGE_BUILD:-0}" = 1 ]; then _d_ok "NESS link installed (starts at first boot)"
      else _d_bad "NESS link installed, not running"; _d_add "start the NESS link now and at boot" "_dfix_link start"; fi
    elif [ -x /usr/local/bin/ness-link ]; then
      _d_bad "NESS link installed, but NESS_LINK=off in .env"; _d_add "take the NESS link off this machine (its keys stay)" "_dfix_link remove"
    else _d_ok "NESS link not installed: NESS_LINK=off, or no relay and no hub is named in the record or in .env"; fi
    if ness_lbrty_installed; then
      if pgrep -x weave >/dev/null 2>&1; then _d_ok "LBRTYnet (weave) running"
      else _d_bad "LBRTYnet (weave) installed, not running"; _d_add "start LBRTYnet now and at boot (lbrtynet-setup.sh start)" _dfix_lbrty_start; fi
    else _d_bad "LBRTYnet (weave) not installed"; _d_add "build and install LBRTYnet from Rat's sources (lbrtynet-setup.sh install), and start it" "_dfix_lbrty && _dfix_lbrty_start"; fi
  fi

  # 6. kernel entropy flags (production advice; takes effect after a reboot)
  if [ "$(uname -s)" = Linux ] && ! grep -q "random.trust_cpu=off" /proc/cmdline 2>/dev/null; then
    local cl=""
    for p in /boot/firmware/cmdline.txt /boot/cmdline.txt; do [ -f "$p" ] && { cl="$p"; break; }; done
    if [ -n "$cl" ] && grep -q "random.trust_cpu=off" "$cl"; then _d_ok "kernel entropy flags set (active after reboot)"
    elif [ -n "$cl" ] || [ -f /etc/default/grub ]; then
      _d_bad "kernel trusts the CPU/bootloader RNG"
      _d_add "kernel: random.trust_cpu=off random.trust_bootloader=off in ${cl:-/etc/default/grub} (backup kept; after next reboot)" _dfix_kernel
    fi
  fi

  # 7. 32-bit ARM: Emercoin compiles from source and needs memory
  case "$(uname -m)" in armv7l|armv6l)
    local mem swap; mem="$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)"; swap="$(awk '/SwapTotal/{print int($2/1024)}' /proc/meminfo)"
    if [ $((mem + swap)) -lt 1800 ] && [ -f /etc/dphys-swapfile ]; then
      _d_bad "RAM ${mem} MB + swap ${swap} MB: too little to compile Emercoin"; _d_add "raise swap to 1 GB (dphys-swapfile)" _dfix_swap
    fi ;;
  esac

  local kb; kb="$(df -Pk "$HUB" 2>/dev/null | awk 'NR==2{print $4}')"
  if [ -n "$kb" ] && [ "$kb" -lt 4194304 ]; then _d_bad "only $((kb / 1024)) MB free disk (the Emercoin chain needs several GB) — not something the doctor can fix"
  elif [ -n "$kb" ]; then _d_ok "disk: $((kb / 1048576)) GB free"; fi
}

# ── fixes ───────────────────────────────────────────────────────────────────────────────────────
_dfix_packages() { _d_apt $_D_PKGS; }
_dfix_python_win() {
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity </dev/null
  ness_py
}
_dfix_venv() { rm -rf -- "$1" && _d_ok "removed $1 — rebuilt by the install"; }
_dfix_emcconf() {
  local conf="$1"
  bash "$HUB/ness-native.sh" stop >/dev/null 2>&1 || true
  cp -p "$conf" "$conf.before-466xx"
  _d_setkv "$conf" rpcport "$EMERCOIN_PORT_RPC"; _d_setkv "$conf" port "$EMERCOIN_PORT_P2P"
  _d_ok "$conf: rpcport=$EMERCOIN_PORT_RPC port=$EMERCOIN_PORT_P2P (backup: $conf.before-466xx)"
}
_d_setkv() {   # key=value in an ini-like file: replace the line, or append it
  if grep -qE "^[[:space:]]*$2[[:space:]]*=" "$1"; then sed -i -E "s|^[[:space:]]*$2[[:space:]]*=.*|$2=$3|" "$1"
  else printf '%s=%s\n' "$2" "$3" >> "$1"; fi
}
_dfix_docker_install() {
  local compose="" more="" p
  for p in docker-compose-plugin docker-compose-v2 docker-compose; do
    case "$(apt-cache policy "$p" 2>/dev/null | sed -n 's/^ *Candidate: *\([0-9]*:\)\{0,1\}//p')" in ''|'(none)'|0.*|1.*) ;; *) compose="$p"; break ;; esac
  done
  [ -n "$compose" ] || { _d_bad "your distribution has no Docker compose of version 2 or newer. Run ./deploy-ness.sh --native: the hub needs no Docker"; return 1; }
  for p in docker-cli docker-buildx; do apt-cache show "$p" >/dev/null 2>&1 && more="$more $p"; done      # packages of their own on Debian 13
  _d_apt docker.io "$compose" $more || return 1
  ness_sudo systemctl enable --now docker
  [ "$(id -u)" = 0 ] || ness_sudo usermod -aG docker "$(_d_user)"
  docker compose version >/dev/null 2>&1 || ness_sudo docker compose version >/dev/null 2>&1 || { command -v docker >/dev/null 2>&1 && ness_compose_two; } \
    || { _d_bad "Docker installed but no compose for it in your distribution's packages"; return 1; }
}
_dfix_docker_start() { ness_sudo systemctl enable --now docker; }
_dfix_docker_group() { ness_sudo usermod -aG docker "$(_d_user)"; }
# start a service now and at every boot; while building an SD card image only "at every boot"
_d_unit_on() {
  if [ "${NESS_IMAGE_BUILD:-0}" = 1 ]; then ness_sudo systemctl enable "$1"
  else ness_sudo systemctl enable --now "$1"; fi
}
_dfix_ygg_conf() {
  [ "${NESS_IMAGE_BUILD:-0}" = 1 ] && return 0   # keys are made on each Pi at first boot, never in the image
  [ -f /etc/yggdrasil/yggdrasil.conf ] && return 0
  ness_sudo mkdir -p /etc/yggdrasil
  yggdrasil -genconf | ness_sudo tee /etc/yggdrasil/yggdrasil.conf >/dev/null || return 1
  ness_sudo chgrp yggdrasil /etc/yggdrasil/yggdrasil.conf 2>/dev/null || true
  ness_sudo chmod 640 /etc/yggdrasil/yggdrasil.conf
  _d_ok "Yggdrasil config created (new keys, this machine only)"
}
_dfix_ygg_start()   { _d_unit_on yggdrasil; }
_dfix_ygg_install() { _d_apt yggdrasil && _dfix_ygg_conf && _dfix_ygg_start; }
# The hub's rules for Skywire (skywire/private.jq), applied by systemd before every start, also after Skywire's own updates
_SKY_DROP=/etc/systemd/system/skywire.service.d/ness.conf
_d_sky_drop() { printf '%s\n' '# written by the NESS hub: without these rules Skywire does not start' '[Service]' 'ExecStartPre=+/bin/sh /usr/local/lib/ness/skywire/private.sh /opt/skywire/skywire.json'; }
_d_sky_private_ok() {
  local f; for f in private.sh private.jq update.sh stun-emercoin.txt; do cmp -s "$HUB/skywire/$f" "/usr/local/lib/ness/skywire/$f" || return 1; done
  command -v jq >/dev/null 2>&1 && _d_sky_drop | cmp -s - "$_SKY_DROP"
}
_dfix_sky_private() {
  local f; command -v jq >/dev/null 2>&1 || _d_apt jq || return 1
  ness_sudo mkdir -p /usr/local/lib/ness/skywire "${_SKY_DROP%/*}" || return 1
  for f in private.sh private.jq update.sh stun-emercoin.txt; do ness_sudo install -m 644 "$HUB/skywire/$f" "/usr/local/lib/ness/skywire/$f" || return 1; done
  _d_sky_drop | ness_sudo tee "$_SKY_DROP" >/dev/null && ness_sudo chmod 644 "$_SKY_DROP" || return 1
  [ ! -d /run/systemd/system ] || ness_sudo systemctl daemon-reload || return 1
  if ness_skywire_running; then ness_sudo systemctl restart skywire || return 1; fi
  _d_sky_private_ok && _d_ok "Skywire: the hub's rules apply before every start"
}
# Earning with Skywire, only after the owner's yes (./ness): the public key the coins go to, or "no". It lies next
# to Skywire's settings, where private.sh reads it before every start. While it is a key, a timer keeps Skywire new.
_SKY_UPD=/etc/systemd/system/ness-skywire-update
ness_earn_ok() { [[ "$1" = no || "$1" =~ ^[1-9A-HJ-NP-Za-km-z]{30,120}$ ]]; }
ness_earn_kept() {   # a reward key this machine had before the hub came
  ness_sudo sh -c 'jq -r ".reward_address // empty" /opt/skywire/skywire.json 2>/dev/null; cat /opt/skywire/local/reward.txt 2>/dev/null; true' 2>/dev/null \
    | tr -d ' \r' | grep -m1 -E '^[1-9A-HJ-NP-Za-km-z]{30,120}$'
}
_d_earn_write() {    # the choice, for root alone; ".todo" lies there until Skywire has started with it
  [ "$(ness_sudo cat /opt/skywire/ness-earn 2>/dev/null)" = "$1" ] && return 0
  printf '%s\n' "$1" | ness_sudo sh -c 'umask 077; cd /opt/skywire && : > ness-earn.todo && cat > ness-earn.new && mv ness-earn.new ness-earn'
}
ness_earn_apply() {
  local want; want="$(ness_env_get "$HUB" NESS_EARN)"
  [ -n "$want" ] && ! _d_in_docker && [ -n "$(ness_skywire_bin)" ] && ness_sudo test -f /opt/skywire/skywire.json || return 0
  ness_earn_ok "$want" || return 1
  if [ "$want" = no ]; then      # a no holds from the first moment, whatever fails after it
    _d_earn_write no || return 1
    [ ! -e "$_SKY_UPD.timer" ] || { ness_sudo systemctl disable --now "${_SKY_UPD##*/}.timer" >/dev/null 2>&1; ness_sudo rm -f "$_SKY_UPD.timer" "$_SKY_UPD.service"; ness_sudo systemctl daemon-reload; }
    _d_sky_private_ok || _dfix_sky_private || { ness_sudo systemctl stop skywire; return 1; }
  else
    _d_sky_private_ok || _dfix_sky_private || return 1       # it starts Skywire anew, so only when needed
    printf '%s\n' '# written by the NESS hub: Skywire pays only for its newest releases' '[Unit]' 'Description=Skywire kept new, because this machine earns with it' 'Wants=network-online.target' 'After=network-online.target' \
      '[Service]' 'Type=oneshot' 'ExecStart=/bin/sh /usr/local/lib/ness/skywire/update.sh' | ness_sudo tee "$_SKY_UPD.service" >/dev/null || return 1
    printf '%s\n' '[Unit]' 'Description=Skywire kept new, once a week' '[Timer]' 'OnCalendar=weekly' 'RandomizedDelaySec=2d' 'Persistent=true' '[Install]' 'WantedBy=timers.target' | ness_sudo tee "$_SKY_UPD.timer" >/dev/null || return 1
    if [ -d /run/systemd/system ]; then ness_sudo systemctl daemon-reload && ness_sudo systemctl enable --now "${_SKY_UPD##*/}.timer" >/dev/null 2>&1 || return 1; fi
  fi
  _d_earn_write "$want" || return 1
  ness_sudo test -e /opt/skywire/ness-earn.todo || return 0
  if ness_skywire_running && ! ness_sudo systemctl restart skywire; then
    [ "$want" != no ] || ness_sudo systemctl stop skywire       # better off than telling anyone anything
    return 1
  fi
  ness_sudo rm -f /opt/skywire/ness-earn.todo
  _d_ok "Skywire: $([ "$want" = no ] && echo "not earning, private rules" || echo "earning, as its owner chose")"
}

# Linux gives outgoing connections the ports 32768 to 60999, so any program could sit on one of NESS's when NESS starts, and
# Docker does not try again. Ports in the kernel's list below are never given out like that; who asks for one by number gets it.
# Added to what is in the list already, before there is a network.
_D_KEPT=/proc/sys/net/ipv4/ip_local_reserved_ports _D_PORTS=/etc/systemd/system/ness-ports.service
_D_KEEP="o=\"\$(cat $_D_KEPT)\"; echo \"\${o:+\$o,}42424,46600-46699\" > $_D_KEPT"
_d_ports_kept() { tr ',' '\n' | awk -F- '{ b = NF > 1 ? $2 : $1; if ($1 <= 42424 && b >= 42424) x = 1; if ($1 <= 46600 && b >= 46699) y = 1 } END { exit !(x && y) }'; }
_d_ports_unit() {
  printf '%s\n' '# written by the NESS hub' '[Unit]' "Description=NESS's ports stay out of outgoing connections" 'DefaultDependencies=no' "ConditionPathIsReadWrite=/proc/sys/net/" \
    'After=systemd-sysctl.service' 'Before=network-pre.target docker.service ness-start.service shutdown.target' 'Wants=network-pre.target' 'Conflicts=shutdown.target' \
    '[Service]' 'Type=oneshot' 'RemainAfterExit=yes' "ExecStart=/bin/sh -c '${_D_KEEP//\$/\$\$}'" '[Install]' 'WantedBy=multi-user.target'
}
_dfix_ports() {
  if [ "${NESS_IMAGE_BUILD:-0}" = 1 ] || [ -d /run/systemd/system ]; then
    _d_ports_unit | ness_sudo tee "$_D_PORTS" >/dev/null && ness_sudo systemctl enable ness-ports >/dev/null 2>&1 || return 1
    [ "${NESS_IMAGE_BUILD:-0}" != 1 ] || return 0
    ness_sudo systemctl daemon-reload || return 1
  fi
  ness_sudo sh -c "$_D_KEEP" && _d_ports_kept < "$_D_KEPT"
}

# A machine without a screen: the word "ness" opens its screen, and after a power cut everything starts again
_D_CMD=/usr/local/bin/ness _D_BOOT=/etc/systemd/system/ness-start.service
_d_boot_unit() {
  printf '%s\n' '# written by the NESS hub' '[Unit]' 'Description=NESS starts again after a power cut' 'Wants=network-online.target' 'After=network-online.target' \
    '[Service]' 'Type=oneshot' 'RemainAfterExit=yes' "User=$(_d_user)" "Environment=\"NESS_HOME=${NESS_HOME:-$HOME/.ness}\"" "ExecStart=/bin/bash \"$HUB/ness-native.sh\" boot" \
    'TimeoutStartSec=infinity' 'TimeoutStopSec=300' 'Restart=on-failure' 'RestartSec=60' '[Install]' 'WantedBy=multi-user.target'
}
# NESS in Docker: what Docker does not do by itself after a restart (lib/keep.sh). As root, for whoever may talk to Docker is root
# anyway; from root's own copy, without a network, and it can write nowhere
_D_BACK=/etc/systemd/system/ness-containers.service
_d_keep_unit() {
  printf '%s\n' '# written by the NESS hub' '[Unit]' 'Description=NESS in Docker comes back after a restart, the network first' 'After=docker.service' 'PartOf=docker.service' \
    '[Service]' "ExecStart=/bin/sh /usr/local/lib/ness/keep.sh $(ness_project "$HUB")" 'Environment=DOCKER_CONFIG=/nonexistent' 'Restart=always' 'RestartSec=10' \
    'NoNewPrivileges=yes' 'CapabilityBoundingSet=CAP_SYS_PTRACE' 'ProtectSystem=strict' 'ProtectHome=yes' 'PrivateTmp=yes' 'PrivateNetwork=yes' 'RestrictAddressFamilies=AF_UNIX' \
    '[Install]' 'WantedBy=multi-user.target docker.service'
}
_d_keep_ok() { _d_keep_unit | cmp -s - "$_D_BACK" && cmp -s "$HUB/lib/keep.sh" /usr/local/lib/ness/keep.sh && systemctl -q is-enabled ness-containers 2>/dev/null; }
_dfix_keep() {
  ness_sudo mkdir -p /usr/local/lib/ness && ness_sudo install -m 644 "$HUB/lib/keep.sh" /usr/local/lib/ness/keep.sh && _d_keep_unit | ness_sudo tee "$_D_BACK" >/dev/null \
    && ness_sudo systemctl daemon-reload && ness_sudo systemctl enable ness-containers >/dev/null 2>&1 && ness_sudo systemctl restart ness-containers
}
_dfix_cmd()  { ness_sudo ln -sfn "$HUB/ness" "$_D_CMD"; }
_dfix_boot() { _d_boot_unit | ness_sudo tee "$_D_BOOT" >/dev/null && ness_sudo systemctl daemon-reload && ness_sudo systemctl enable ness-start >/dev/null 2>&1; }

_dfix_skywire() {
  _dfix_sky_private || return 1                 # first the rules: the package may start Skywire by itself
  # Skycoin's documented install (github.com/skycoin/skywire docs/guides/install.md -> deb.skywire.skycoin.com):
  # the skyrepo.deb bootstrap adds their apt source, then apt installs skywire-bin.
  local t m; t="$(mktemp -d)"
  for m in https://deb.skywire.skycoin.com https://deb.theskywirenetwork.net https://deb.skywire.dev; do
    curl -fsSL --max-time 60 -o "$t/skyrepo.deb" "$m/skyrepo.deb" && [ "$(dpkg-deb -f "$t/skyrepo.deb" Package 2>/dev/null)" = skyrepo ] && break
    rm -f "$t/skyrepo.deb"
  done
  [ -s "$t/skyrepo.deb" ] || { _d_bad "could not download skyrepo.deb from Skycoin's mirrors"; rm -rf "$t"; return 1; }
  ness_sudo dpkg -i "$t/skyrepo.deb" >/dev/null && rm -rf "$t" || { rm -rf "$t"; return 1; }
  _D_APT_UPDATED="" _d_apt skywire-bin
}
# what /etc/skywire.conf must say: the UI follows the console's bind (loopback or LAN), the rest stay loopback.
# DMSGRELAYADDR stays unset: setting it turns on a TCP relay that needs keys (off by default).
_d_sky_want() {
  printf '%s\n' "HVHTTPADDR=${SUITE_BIND_ADDR:-127.0.0.1}:$SKYWIRE_PORT" "HVDESKADDR=127.0.0.1:$SKYWIRE_DESK_PORT" \
    "SKYCHATADDR=127.0.0.1:$SKYWIRE_CHAT_PORT" "SKYCOINWEBADDR=127.0.0.1:$SKYWIRE_WEB_PORT" "CLIADDR=localhost:$SKYWIRE_CLI_PORT"
}
_dfix_skywire_ports() {
  # skywire.conf is what "skywire autoconfig" rebuilds the visor config from (also on every package
  # update), so the 466xx addresses go there, never only into skywire.json
  local c=/etc/skywire.conf hv="${SUITE_BIND_ADDR:-127.0.0.1}"
  [ -f "$c" ] || { _d_bad "$c missing — is skywire-bin installed?"; return 1; }
  [ -f "$c.before-ness" ] || ness_sudo cp -p "$c" "$c.before-ness"
  local kv
  for kv in $(_d_sky_want); do
    local k="${kv%%=*}" v="${kv#*=}"
    if grep -qE "^$k=" "$c"; then ness_sudo sed -i -E "s|^$k=.*|$k='$v'|" "$c"
    else printf "%s='%s'\n" "$k" "$v" | ness_sudo tee -a "$c" >/dev/null; fi
  done
  [ "${NESS_IMAGE_BUILD:-0}" = 1 ] && { _d_ok "Skywire: 466xx addresses set in $c (visor config made at first boot)"; return 0; }
  local log; log="$(ness_sudo env SKYENV="$c" skywire autoconfig </dev/null 2>&1)" || true   # also (re)starts the unit under systemd
  ness_sudo grep -q "\"$hv:$SKYWIRE_PORT\"" /opt/skywire/skywire.json 2>/dev/null \
    || { printf '%s\n' "$log" | grep -E "FATAL|ERROR" | tail -3; _d_bad "skywire autoconfig did not write $hv:$SKYWIRE_PORT into /opt/skywire/skywire.json"; return 1; }
  _d_ok "Skywire: UI http://$hv:$SKYWIRE_PORT (backup $c.before-ness)"
}
# skywire cli talks to this box's visor on the hub's CLI port
_d_sky() { SKYWIRE_RPC="localhost:$SKYWIRE_CLI_PORT" skywire cli "$@"; }
_d_skynet_published() { _d_sky skynet port ls 2>/dev/null | grep -qwE "$1"; }
_d_wallet_mode() {
  local m="${NESS_WALLET_MESH:-$(grep -E '^NESS_WALLET_MESH=' "$HUB/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' \r")}"
  case "$m" in open|off) echo "$m" ;; *) echo paired ;; esac
}
_dfix_wallet_publish() {
  # a wallet's node request is HTTP over dmsg/skynet to <pk>:port; the visor injects the caller's key
  # (nessnode.py lets paired keys in, or any key with NESS_WALLET_MESH=open). Not on the landing page.
  _d_sky skynet port add "$NESS_WALLET_MESH_PORT" --label "NESS-node" --desc "Privateness (NESS) node for Skywire wallets: read + inject" \
    --inject-pk --landing=false || return 1
  _d_skynet_published "$NESS_WALLET_MESH_PORT" && _d_ok "NESS node offered to tab wallets: <this visor's key>:$NESS_WALLET_MESH_PORT"
}
# A licence for the up-time count (uptime/node.py): only where its owner put a signed list (./ness licence <file>).
# The service answers and asks, through Skywire alone: systemd lets it reach this machine and nothing else, and write its own folder only.
_D_UP=/etc/systemd/system/ness-uptime.service
_D_UP_MESH=46608          # the same on every machine, for they knock there; here it leads to NESS_UPTIME_PORT
_d_uptime_dir() { echo "${NESS_HOME:-$HOME/.ness}/uptime"; }
_d_uptime_unit() {
  local d base py="$HUB/ness-suite/.venv/bin/python"; d="$(_d_uptime_dir)"
  base="$("$py" -I -c 'import sys; print(sys.base_prefix)' 2>/dev/null)"; case "$base" in "$HOME"/*|/home/*|/root/*) base=" \"$base\"" ;; *) base="" ;; esac   # a Python in the home folder
  printf '%s\n' '# written by the NESS hub (./ness licence)' '[Unit]' 'Description=NESS up-time count: answers and asks, cannot spend' 'After=network.target' '[Service]' \
    "User=$(id -un)" "Environment=\"NESS_UPTIME_HOME=$d\" NESS_UPTIME_PORT=$NESS_UPTIME_PORT NESS_UPTIME_DOOR=$SKYWIRE_DOOR_PORT NESS_UPTIME_CHAIN=http://127.0.0.1:$CHAIN_GATE_PORT/" \
    "ExecStart=\"$py\" -I -B \"$HUB/uptime/node.py\" run" 'Restart=always' 'RestartSec=30' 'UMask=0077' 'NoNewPrivileges=yes' 'CapabilityBoundingSet=' 'ProtectSystem=strict' \
    'ProtectHome=tmpfs' "BindReadOnlyPaths=\"$HUB/uptime\" \"$HUB/ness-suite/.venv\"$base" "BindPaths=\"$d\"" "InaccessiblePaths=\"-$HUB/.env\"" \
    'PrivateTmp=yes' 'PrivateDevices=yes' 'ProtectKernelTunables=yes' 'ProtectControlGroups=yes' 'ProtectProc=invisible' 'RestrictNamespaces=yes' 'SystemCallFilter=@system-service' 'RestrictAddressFamilies=AF_INET' 'IPAddressDeny=any' 'IPAddressAllow=localhost' 'MemoryMax=256M' '[Install]' 'WantedBy=multi-user.target'
}
_d_uptime_wanted() { [ -s "$(_d_uptime_dir)/list.json" ] && ! _d_in_docker && [ -n "$(ness_skywire_bin)" ] && [ -d /run/systemd/system ]; }
_d_uptime_ok() {
  _d_uptime_unit | cmp -s - "$_D_UP" && systemctl -q is-active ness-uptime && (: < "/dev/tcp/127.0.0.1/$SKYWIRE_DOOR_PORT") 2>/dev/null && _d_skynet_published "$_D_UP_MESH"
}
_dfix_uptime() {
  local i
  if [ "$(ness_sudo cat /opt/skywire/ness-uptime 2>/dev/null)" != "$SKYWIRE_DOOR_PORT" ] || ! _d_sky_private_ok; then
    _d_sky_private_ok || _dfix_sky_private || return 1
    printf '%s\n' "$SKYWIRE_DOOR_PORT" | ness_sudo sh -c 'umask 077; cat > /opt/skywire/ness-uptime' && ness_sudo systemctl restart skywire || return 1
  fi
  for i in $(seq 40); do      # Skywire takes a moment; it keeps the port itself from then on
    _d_sky skynet port add "$_D_UP_MESH" --local-port "$NESS_UPTIME_PORT" --label "NESS-uptime" --desc "NESS up-time count, for licences only" --inject-pk --landing=false --skynet=false >/dev/null 2>&1
    _d_skynet_published "$_D_UP_MESH" && break; [ "$i" != 40 ] || { _d_bad "Skywire does not answer"; return 1; }; sleep 3
  done
  _d_uptime_unit | ness_sudo tee "$_D_UP" >/dev/null && ness_sudo systemctl daemon-reload && ness_sudo systemctl enable ness-uptime >/dev/null 2>&1 && ness_sudo systemctl restart ness-uptime || return 1
  sleep 3; _d_uptime_ok && _d_ok "up-time count: this licence answers and asks"
}
ness_uptime_off() {      # the key and the list stay where they are, the list under another name
  ness_sudo systemctl disable --now ness-uptime >/dev/null 2>&1; ness_sudo rm -f "$_D_UP"; ness_sudo systemctl daemon-reload
  _d_sky skynet port rm "$_D_UP_MESH" >/dev/null 2>&1
  if ness_sudo test -e /opt/skywire/ness-uptime; then ness_sudo rm -f /opt/skywire/ness-uptime; ness_sudo systemctl restart skywire; fi
  [ ! -e "$(_d_uptime_dir)/list.json" ] || mv "$(_d_uptime_dir)/list.json" "$(_d_uptime_dir)/list.off"
}
_dfix_nessnode() {
  # the script brings its own pinned Go
  command -v git >/dev/null 2>&1 || { _d_has_apt && _d_apt git; } || { _d_bad "git is needed to build the NESS node"; return 1; }
  bash "$HUB/privateness/ness-node-setup.sh" install
}
_dfix_link() { bash "$HUB/ness-link/ness-link-setup.sh" "$1"; }
_dfix_nessnode_unit() { bash "$HUB/privateness/ness-node-setup.sh" unit; }
_dfix_nessnode_start() {
  if [ "${NESS_IMAGE_BUILD:-0}" = 1 ]; then ness_sudo systemctl enable ness-node; return; fi
  ness_sudo systemctl enable ness-node >/dev/null 2>&1 && ness_sudo systemctl restart ness-node || return 1
  local i; for i in $(seq 1 30); do bash "$HUB/privateness/ness-node-setup.sh" status 2>/dev/null && return 0; sleep 1; done
  _d_bad "ness-node started but does not answer on 127.0.0.1:$PRIVATENESS_PORT_RPC (journalctl -u ness-node)"; return 1
}
_dfix_skynet_publish() {
  # --inject-pk: the visor authenticates the caller and passes its key (X-Skywire-Remote-PK), dropping
  # any copy the caller sent; --preserve-host keeps the browser's Host so the console's Origin check holds
  _d_sky skynet port add "$SUITE_MESH_PORT" --label "NESS" --desc "NESS node console (owner and guests by Skywire key)" \
    --inject-pk --preserve-host --landing || return 1
  _d_skynet_published "$SUITE_MESH_PORT" && _d_ok "console published: <this visor's key>.skynet:$SUITE_MESH_PORT"
}
_dfix_skywire_start() { ness_skywire_running || _d_unit_on skywire; }
_dfix_lbrty() {
  _d_pkg_ok libnanomsg-dev || _d_apt libnanomsg-dev build-essential || return 1
  # choosing this fix at the doctor's prompt is the consent: no second typed "yes"
  ness_sudo bash "$HUB/lbrtynet/lbrtynet-setup.sh" install --yes
}
_dfix_lbrty_start() {
  if [ "${NESS_IMAGE_BUILD:-0}" = 1 ]; then ness_sudo systemctl enable lbrtynet; return; fi
  if [ -d /run/systemd/system ]; then ness_sudo systemctl enable lbrtynet >/dev/null 2>&1 || true; fi
  ness_sudo bash "$HUB/lbrtynet/lbrtynet-setup.sh" start
}
_dfix_kernel() {
  local f
  for f in /boot/firmware/cmdline.txt /boot/cmdline.txt; do
    if [ -f "$f" ]; then
      ness_sudo cp -p "$f" "$f.before-ness" || return 1
      # cmdline.txt is ONE line: append to it, never add a line
      ness_sudo sed -i '1 s/$/ random.trust_cpu=off random.trust_bootloader=off/' "$f" || return 1
      [ "$(wc -l < "$f")" -le 1 ] || { ness_sudo cp -p "$f.before-ness" "$f"; _d_bad "$f is not one line; restored"; return 1; }
      _d_ok "$f updated (backup $f.before-ness) — active after the next reboot"; return 0
    fi
  done
  if [ -f /etc/default/grub ]; then
    ness_sudo cp -p /etc/default/grub /etc/default/grub.before-ness || return 1
    ness_sudo sed -i -E 's/^GRUB_CMDLINE_LINUX="([^"]*)"/GRUB_CMDLINE_LINUX="\1 random.trust_cpu=off random.trust_bootloader=off"/' /etc/default/grub
    grep -q "random.trust_cpu=off" /etc/default/grub || { _d_bad "no GRUB_CMDLINE_LINUX line to extend"; return 1; }
    if command -v update-grub >/dev/null 2>&1; then ness_sudo update-grub >/dev/null 2>&1
    elif command -v grub2-mkconfig >/dev/null 2>&1; then ness_sudo grub2-mkconfig -o /boot/grub2/grub.cfg >/dev/null 2>&1; fi
    _d_ok "/etc/default/grub updated (backup /etc/default/grub.before-ness) — active after the next reboot"
  fi
}
_dfix_swap() {
  ness_sudo sed -i 's/^#\{0,1\}CONF_SWAPSIZE=.*/CONF_SWAPSIZE=1024/' /etc/dphys-swapfile \
    && ness_sudo dphys-swapfile setup >/dev/null 2>&1 && ness_sudo dphys-swapfile swapon >/dev/null 2>&1
}

# ── ask once, fix ───────────────────────────────────────────────────────────────────────────────
doctor_fix() {
  local n=${#DOC_DESC[@]} i ans pick=()
  if [ "$n" = 0 ]; then _d_say "nothing to fix"; return 0; fi
  echo
  _d_say "the doctor can fix $n problem(s):"
  for i in $(seq 1 "$n"); do printf '    %2d) %s\n' "$i" "${DOC_DESC[$((i - 1))]}"; done
  local q="  Fix: [Enter] all, n = none, or numbers (e.g. 1 3): "
  if [ "${DOCTOR_YES:-0}" = 1 ]; then ans=""
  elif [ -t 0 ]; then read -rp "$q" ans || ans=""
  elif { : </dev/tty; } 2>/dev/null; then read -rp "$q" ans </dev/tty || ans=""   # curl ... | bash
  else ans=""; fi
  case "$ans" in
    ''|a|A|all|y|Y|yes) pick=($(seq 1 "$n")) ;;
    n|N|no|none) _d_say "nothing fixed"; return 0 ;;
    *) for i in ${ans//,/ }; do [[ "$i" =~ ^[0-9]+$ ]] && [ "$i" -ge 1 ] && [ "$i" -le "$n" ] && pick+=("$i"); done ;;
  esac
  [ "${#pick[@]}" -gt 0 ] || { _d_say "no valid number given (1-$n): nothing fixed"; return 0; }
  local failed=0
  for i in "${pick[@]}"; do
    _d_say "fixing $i) ${DOC_DESC[$((i - 1))]}"
    if eval "${DOC_FIX[$((i - 1))]}"; then _d_ok "done"; else _d_bad "fix $i failed (above) — the rest goes on"; failed=$((failed + 1)); fi
  done
  hash -r
  [ "$failed" = 0 ] && _d_say "all chosen fixes applied" || _d_say "$failed fix(es) failed"
  return 0
}
