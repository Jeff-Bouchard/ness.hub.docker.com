#!/usr/bin/env bash
# lbrtynet-setup.sh — standalone (no Docker) setup and config for LBRTYnet
#
# Builds and installs weave 0.7.2 + the peerd blade from ./upstream, and
# writes the Emercoin and Skywire bridge configs defined in Rat's upstream
# design docs (gitlab.com/FRXglobal/lbrtynet: tools/emercoin, tools/skycoin)
# from what it OBSERVES on this machine. Nothing is invented: a value the
# script could not observe is left out and the reason is printed.
#
#   ./lbrtynet-setup.sh doctor            read-only report (default)
#   ./lbrtynet-setup.sh build             compile into ./build (no root)
#   sudo ./lbrtynet-setup.sh install      build + install + service user
#   ./lbrtynet-setup.sh config            probe Emercoin + Skywire, write confs
#   sudo ./lbrtynet-setup.sh start|stop   run/stop weave (systemd if present)
#   ./lbrtynet-setup.sh status            is weave alive and serving udp/42424
#   sudo ./lbrtynet-setup.sh uninstall    remove what install put down
#
# Options:
#   --yes                    skip the typed "yes" on install/uninstall
#   --out DIR                where config writes (default /opt/lbrty/etc when
#                            writable, else ./etc)
#   --manifest-url URL       URL peerd returns to "LBRTY DISCOVER" (install)
#   --emercoin-cli PATH      emercoin-cli to use
#   --emercoin-datadir DIR   Emercoin data dir (default ~/.emercoin)
#   --skywire-bin PATH       skywire (unified) or skywire-cli (legacy)
#   --skywire-config FILE    the running visor's config file
#
# weave compiles its paths in (/opt/lbrty, /run/lbrty, /var/log/lbrty,
# /var/lib/lbrty), so install/start/stop need root and Linux. doctor and
# config also run under Git Bash on Windows (probes only).

set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/upstream"
BUILD="$HERE/build"

LBRTY_ROOT=/opt/lbrty
LBRTY_ETC=$LBRTY_ROOT/etc
LBRTY_BLADES=$LBRTY_ROOT/blades
BIN_WEAVE=/usr/local/bin/weave
BIN_HC=/usr/local/bin/lbrtynet-healthcheck
UNIT=/etc/systemd/system/lbrtynet.service
SVC_USER=frx
MANIFEST="$LBRTY_ETC/INSTALLED"
UPSTREAM_COMMIT=67ba9fae17b156a329958d1b3e7b707fcfe597f2

ASSUME_YES=0
OUTDIR=""
MANIFEST_URL=""
EMC_CLI=""
EMC_DATADIR=""
SKY_BIN=""
SKY_CONF=""

# ---------------------------------------------------------------- output
if [[ -t 1 ]]; then
  C_OK=$'\e[32m'; C_BAD=$'\e[31m'; C_DIM=$'\e[2m'; C_HI=$'\e[1;36m'; C_0=$'\e[0m'
else
  C_OK=""; C_BAD=""; C_DIM=""; C_HI=""; C_0=""
fi
ok()   { printf '  %s[ OK ]%s %-22s %s\n' "$C_OK" "$C_0" "$1" "$2"; }
bad()  { printf '  %s[FAIL]%s %-22s %s\n' "$C_BAD" "$C_0" "$1" "$2"; }
nc()   { printf '  %s[ -- ]%s %-22s %s\n' "$C_DIM" "$C_0" "$1" "not checked: $2"; }
hdr()  { printf '\n%s%s%s\n' "$C_HI" "$1" "$C_0"; }
die()  { printf '%serror:%s %s\n' "$C_BAD" "$C_0" "$1" >&2; exit 1; }

usage() { sed -n '2,32p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

# ---------------------------------------------------------------- args
CMD="${1:-doctor}"
[[ $# -gt 0 ]] && shift
while [[ $# -gt 0 ]]; do
  case "$1" in
    --yes) ASSUME_YES=1 ;;
    --out) OUTDIR="${2:?--out needs a directory}"; shift ;;
    --manifest-url) MANIFEST_URL="${2:?--manifest-url needs a URL}"; shift ;;
    --emercoin-cli) EMC_CLI="${2:?}"; shift ;;
    --emercoin-datadir) EMC_DATADIR="${2:?}"; shift ;;
    --skywire-bin) SKY_BIN="${2:?}"; shift ;;
    --skywire-config) SKY_CONF="${2:?}"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
  shift
done

# ---------------------------------------------------------------- context
OS="$(uname -s)"
IS_LINUX=0; [[ "$OS" == Linux ]] && IS_LINUX=1

# When run through sudo, probe the invoking user's Emercoin/Skywire, not root's.
REAL_USER="$(id -un)"
REAL_HOME="$HOME"
RUN_AS=()
if [[ $EUID -eq 0 && -n "${SUDO_USER:-}" && "${SUDO_USER}" != root ]]; then
  REAL_USER="$SUDO_USER"
  REAL_HOME="$(getent passwd "$SUDO_USER" 2>/dev/null | cut -d: -f6)"
  [[ -n "$REAL_HOME" ]] || REAL_HOME="/home/$SUDO_USER"
  RUN_AS=(sudo -u "$SUDO_USER" -H)
fi

have() { command -v "$1" >/dev/null 2>&1; }

need_root() {
  [[ $IS_LINUX -eq 1 ]] || die "$CMD needs Linux: weave uses nanomsg, dlopen and /proc. On Windows use the Docker image (docker compose up -d lbrtynet) or WSL."
  [[ $EUID -eq 0 ]] || die "$CMD writes $LBRTY_ROOT, /run/lbrty and /usr/local/bin (paths compiled into weave): run it with sudo."
}

confirm() {
  [[ $ASSUME_YES -eq 1 ]] && return 0
  printf '%s\nType yes to continue: ' "$1"
  local a; read -r a
  [[ "$a" == yes ]] || die "not confirmed, nothing changed"
}

# json_get FILE-or-"-" KEY.PATH  — needs python3; prints nothing on miss
json_get() {
  have python3 || return 1
  python3 -I -c '
import json, sys
src, path = sys.argv[1], sys.argv[2]
d = json.load(sys.stdin if src == "-" else open(src))
for k in path.split("."):
    if not isinstance(d, dict) or k not in d: sys.exit(0)
    d = d[k]
if d is None: sys.exit(0)
print(json.dumps(d) if isinstance(d, (dict, list)) else d)
' "$1" "$2" 2>/dev/null
}

# udp_bound / tcp_listening PORT — observed from /proc/net. Only existing
# tables are read: a host without IPv6 has no /proc/net/udp6.
port_hex() { printf '%04X' "$1"; }
proc_tables() { local f; for f in "$@"; do [[ -r "$f" ]] && printf '%s\n' "$f"; done; }
udp_bound() {
  local h t; h="$(port_hex "$1")"
  mapfile -t t < <(proc_tables /proc/net/udp /proc/net/udp6)
  [[ ${#t[@]} -gt 0 ]] || return 1
  awk -v p=":$h" 'FNR>1 && substr($2, length($2)-4) == p {f=1} END {exit !f}' "${t[@]}"
}
tcp_listening() {
  local h t; h="$(port_hex "$1")"
  mapfile -t t < <(proc_tables /proc/net/tcp /proc/net/tcp6)
  [[ ${#t[@]} -gt 0 ]] || return 1
  # state 0A = LISTEN
  awk -v p=":$h" 'FNR>1 && $4 == "0A" && substr($2, length($2)-4) == p {f=1} END {exit !f}' "${t[@]}"
}

# ---------------------------------------------------------------- probes
# Results land in these variables; empty means "not observed".
EMC_STATE=""        # ok | fail | absent
EMC_WHY=""
EMC_CHAIN="" EMC_BLOCKS="" EMC_HEADERS="" EMC_SUBVER="" EMC_CONNS=""
EMC_P2P="" EMC_P2P_SRC="" EMC_P2P_LISTEN=""
EMC_RPC="" EMC_RPC_SRC="" EMC_RPC_LISTEN=""
EMC_CONF=""

find_emercoin_cli() {
  [[ -n "$EMC_CLI" ]] && { [[ -x "$EMC_CLI" ]] && return 0; EMC_CLI=""; return 1; }
  if have emercoin-cli; then EMC_CLI="$(command -v emercoin-cli)"; return 0; fi
  local c
  for c in "$REAL_HOME/emercoin/bin/emercoin-cli" "$REAL_HOME/emercoin/src/emercoin-cli" \
           /usr/local/bin/emercoin-cli /opt/emercoin/bin/emercoin-cli \
           "$REAL_HOME/.local/bin/emercoin-cli" \
           "$REAL_HOME/.ness/emercoin/bin/emercoin-cli"; do   # [hub] ness-native.sh install
    [[ -x "$c" ]] && { EMC_CLI="$c"; return 0; }
  done
  return 1
}

# conf_value FILE KEY [SECTION] [NETONLY] — prints "value<TAB>where".
# A key inside [SECTION] ([main], [test], [regtest]) beats the same key at
# top level. With NETONLY=1 the top level counts for main only: Emercoin
# Core registers -port and -rpcport as ArgsManager::NETWORK_ONLY
# (src/init.cpp), so off mainnet only the network section applies.
conf_value() {
  [[ -r "$1" ]] || return 0
  local want="${3:-}" netonly="${4:-0}"
  awk -v k="$2" -v want="$want" -v netonly="$netonly" '
    { line=$0; sub(/#.*/, "", line) }
    line ~ /^[[:space:]]*\[[^]]*\][[:space:]]*$/ {
      sec=line; gsub(/[[:space:]\[\]]/, "", sec); next }
    {
      key=line; sub(/=.*/, "", key); gsub(/[[:space:]]/, "", key)
      if (key != k || index(line, "=") == 0) next
      val=line; sub(/^[^=]*=[[:space:]]*/, "", val); sub(/[[:space:]]+$/, "", val)
      if (sec == "") { if (!netonly || want == "" || want == "main") top=val }
      else if (sec == want) secv=val
    }
    END {
      if (secv != "") printf "%s\t[%s] %s=\n", secv, want, k
      else if (top != "") printf "%s\t%s=\n", top, k
    }' "$1"
}

probe_emercoin() {
  [[ -n "$EMC_DATADIR" ]] || {
    if [[ $IS_LINUX -eq 1 ]]; then EMC_DATADIR="$REAL_HOME/.emercoin"
    elif [[ -n "${APPDATA:-}" ]]; then EMC_DATADIR="$APPDATA/Emercoin"
    else EMC_DATADIR="$REAL_HOME/.emercoin"; fi
  }
  EMC_CONF="$EMC_DATADIR/emercoin.conf"

  if ! find_emercoin_cli; then
    EMC_STATE=absent; EMC_WHY="emercoin-cli not found (PATH, ~/emercoin/bin, /usr/local/bin); use --emercoin-cli"
    return
  fi

  local args=() out
  [[ -d "$EMC_DATADIR" ]] && args+=("-datadir=$EMC_DATADIR")
  if ! out="$("${RUN_AS[@]}" "$EMC_CLI" "${args[@]}" getblockchaininfo 2>&1)"; then
    EMC_STATE=fail; EMC_WHY="$(printf '%s' "$out" | tail -1)"
    return
  fi
  EMC_STATE=ok
  EMC_CHAIN="$(printf '%s' "$out"   | sed -n 's/.*"chain": *"\([^"]*\)".*/\1/p' | head -1)"
  EMC_BLOCKS="$(printf '%s' "$out"  | sed -n 's/.*"blocks": *\([0-9]*\).*/\1/p' | head -1)"
  EMC_HEADERS="$(printf '%s' "$out" | sed -n 's/.*"headers": *\([0-9]*\).*/\1/p' | head -1)"
  if out="$("${RUN_AS[@]}" "$EMC_CLI" "${args[@]}" getnetworkinfo 2>/dev/null)"; then
    EMC_SUBVER="$(printf '%s' "$out" | sed -n 's/.*"subversion": *"\([^"]*\)".*/\1/p' | head -1)"
    EMC_CONNS="$(printf '%s' "$out"  | sed -n 's/.*"connections": *\([0-9]*\).*/\1/p' | head -1)"
  fi

  # Ports: emercoin.conf wins; otherwise Emercoin Core's compiled defaults
  # (src/chainparams.cpp: main 6661, test 6663, regtest 6664;
  #  src/chainparamsbase.cpp: RPC 6662 on every chain).
  local v sect
  case "$EMC_CHAIN" in main|test|regtest) sect="$EMC_CHAIN" ;; *) sect="" ;; esac
  v="$(conf_value "$EMC_CONF" port "$sect" 1)"
  if [[ -n "$v" ]]; then EMC_P2P="${v%%$'\t'*}"; EMC_P2P_SRC="emercoin.conf ${v#*$'\t'}"
  else
    case "$EMC_CHAIN" in
      main) EMC_P2P=6661 ;; test) EMC_P2P=6663 ;; regtest) EMC_P2P=6664 ;;
    esac
    [[ -n "$EMC_P2P" ]] && EMC_P2P_SRC="Emercoin Core default for chain=$EMC_CHAIN"
  fi
  v="$(conf_value "$EMC_CONF" rpcport "$sect" 1)"
  if [[ -n "$v" ]]; then EMC_RPC="${v%%$'\t'*}"; EMC_RPC_SRC="emercoin.conf ${v#*$'\t'}"
  else EMC_RPC=6662; EMC_RPC_SRC="Emercoin Core default"; fi

  if [[ $IS_LINUX -eq 1 ]]; then
    [[ -n "$EMC_P2P" ]] && { tcp_listening "$EMC_P2P" && EMC_P2P_LISTEN=yes || EMC_P2P_LISTEN=no; }
    tcp_listening "$EMC_RPC" && EMC_RPC_LISTEN=yes || EMC_RPC_LISTEN=no
  fi
}

SKY_STATE="" SKY_WHY="" SKY_CLI=()
SKY_PK="" SKY_LOCAL_IP="" SKY_VERSION="" SKY_SYMNAT=""
SKY_CLIADDR="" SKY_CLIADDR_SRC="" SKY_STCP="" SKY_CONF_PK="" SKY_CONF_NOTE=""

find_skywire() {
  local c
  if [[ -n "$SKY_BIN" ]]; then
    [[ -x "$SKY_BIN" ]] || return 1
    case "$(basename "$SKY_BIN")" in
      skywire-cli*) SKY_CLI=("$SKY_BIN") ;;
      *)            SKY_CLI=("$SKY_BIN" cli) ;;
    esac
    return 0
  fi
  for c in skywire skywire-cli; do
    if have "$c"; then
      [[ $c == skywire ]] && SKY_CLI=("$(command -v skywire)" cli) || SKY_CLI=("$(command -v skywire-cli)")
      return 0
    fi
  done
  local gp="${GOPATH:-$REAL_HOME/go}" src="$REAL_HOME/go/src/github.com/skycoin/skywire"
  for c in "$gp/bin/skywire" "$src/skywire" "$src/build/skywire" /opt/skywire/skywire; do
    [[ -x "$c" ]] && { SKY_CLI=("$c" cli); return 0; }
  done
  for c in "$gp/bin/skywire-cli" "$src/build/skywire-cli" /opt/skywire/skywire-cli; do
    [[ -x "$c" ]] && { SKY_CLI=("$c"); return 0; }
  done
  return 1
}

probe_skywire() {
  if ! find_skywire; then
    SKY_STATE=absent; SKY_WHY="skywire / skywire-cli not found (PATH, \$GOPATH/bin, ~/go/src/github.com/skycoin/skywire, /opt/skywire); use --skywire-bin"
    return
  fi
  local out
  if ! out="$("${RUN_AS[@]}" "${SKY_CLI[@]}" visor pk 2>&1)" || ! [[ "$(printf '%s' "$out" | tail -1)" =~ ^0[23][0-9a-f]{64}$ ]]; then
    SKY_STATE=fail; SKY_WHY="visor RPC did not answer 'visor pk': $(printf '%s' "$out" | tail -1)"
  else
    SKY_STATE=ok
    SKY_PK="$(printf '%s' "$out" | tail -1)"
    if out="$("${RUN_AS[@]}" "${SKY_CLI[@]}" visor info --json 2>/dev/null)"; then
      SKY_LOCAL_IP="$(printf '%s' "$out" | sed -n 's/.*"local_ip": *"\([^"]*\)".*/\1/p' | head -1)"
      SKY_VERSION="$(printf '%s' "$out"  | sed -n 's/.*"visor_version": *"\([^"]*\)".*/\1/p' | head -1)"
      SKY_SYMNAT="$(printf '%s' "$out"   | sed -n 's/.*"symmetric_nat": *\([a-z]*\).*/\1/p' | head -1)"
    fi
  fi

  # The visor's config file: trust it only if its pk matches the live visor.
  local c
  if [[ -z "$SKY_CONF" ]]; then
    for c in /opt/skywire/skywire.json "$REAL_HOME/skywire-config.json" \
             "$REAL_HOME/go/src/github.com/skycoin/skywire/skywire-config.json" \
             "$PWD/skywire-config.json"; do
      [[ -r "$c" ]] && { SKY_CONF="$c"; break; }
    done
  fi
  if [[ -z "$SKY_CONF" ]]; then
    SKY_CONF_NOTE="no visor config found; use --skywire-config"
  elif ! have python3; then
    SKY_CONF_NOTE="python3 absent: cannot read $SKY_CONF"
  else
    SKY_CONF_PK="$(json_get "$SKY_CONF" pk)"
    if [[ -z "$SKY_PK" ]]; then
      SKY_CONF_NOTE="found $SKY_CONF, but no live visor to match its pk against: not trusted"
    elif [[ -z "$SKY_CONF_PK" ]]; then
      SKY_CONF_NOTE="$SKY_CONF has no pk field: not trusted"
    elif [[ "$SKY_CONF_PK" != "$SKY_PK" ]]; then
      SKY_CONF_NOTE="$SKY_CONF belongs to visor $SKY_CONF_PK, not the running one: ignored"
    else
      SKY_CLIADDR="$(json_get "$SKY_CONF" cli_addr)"
      [[ -n "$SKY_CLIADDR" ]] && SKY_CLIADDR_SRC="$SKY_CONF cli_addr"
      SKY_STCP="$(json_get "$SKY_CONF" skywire-tcp.listening_address)"
    fi
  fi
  if [[ -z "$SKY_CLIADDR" && "$SKY_STATE" == ok ]]; then
    SKY_CLIADDR="localhost:3435"; SKY_CLIADDR_SRC="Skywire default (pkg/skyenv RPCAddr); the CLI reached it"
  fi
}

# ---------------------------------------------------------------- weave state
weave_report() {
  if [[ -x "$BIN_WEAVE" ]]; then
    ok "weave binary" "$("$BIN_WEAVE" -h 2>&1 | head -1 | sed 's/ —.*//')"
  else
    nc "weave binary" "$BIN_WEAVE not installed"
  fi
  if [[ -f "$LBRTY_BLADES/peerd.blade" ]]; then ok "peerd blade" "$LBRTY_BLADES/peerd.blade"
  else nc "peerd blade" "not installed"; fi
  if [[ $IS_LINUX -ne 1 ]]; then nc "weave running" "not Linux"; return; fi
  local st=/run/lbrty/weave.status pid state
  if [[ -r $st ]]; then
    pid="$(sed -n 's/^pid=//p' $st)"; state="$(sed -n 's/^state=//p' $st)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      ok "weave running" "pid=$pid state=$state node_id=$(sed -n 's/^node_id=//p' $st)"
    else
      bad "weave running" "status file names pid ${pid:-none}, which is not alive"
    fi
  else
    nc "weave running" "no /run/lbrty/weave.status"
  fi
  if udp_bound 42424; then ok "udp/42424" "bound (peer discovery)"
  else bad "udp/42424" "nothing bound"; fi
}

# ---------------------------------------------------------------- commands
cmd_doctor() {
  printf '%sLBRTYnet standalone doctor%s  %s\n' "$C_HI" "$C_0" "${C_DIM}observe, never act${C_0}"
  hdr "host"
  ok "os/arch" "$OS $(uname -m)"
  if [[ $IS_LINUX -ne 1 ]]; then
    bad "weave runtime" "Linux only (nanomsg, dlopen, /proc); on Windows use Docker or WSL"
  fi
  if have cc || have gcc; then ok "c compiler" "$(command -v cc || command -v gcc)"; else bad "c compiler" "install gcc"; fi
  if have make; then ok "make" "$(command -v make)"; else bad "make" "install make"; fi
  if [[ -r /usr/include/nanomsg/bus.h || -r /usr/local/include/nanomsg/bus.h ]]; then
    ok "nanomsg headers" "found"
  else
    bad "nanomsg headers" "install libnanomsg-dev (Debian/Ubuntu/Raspberry Pi OS)"
  fi
  if have python3; then ok "python3" "for reading the Skywire JSON config"
  else nc "python3" "absent: Skywire config file will not be read"; fi

  hdr "lbrtynet"
  ok "vendored source" "$SRC (upstream $UPSTREAM_COMMIT)"
  weave_report

  hdr "emercoin"
  probe_emercoin
  emercoin_report

  hdr "skywire"
  probe_skywire
  skywire_report
  echo
}

emercoin_report() {
  case "$EMC_STATE" in
    absent) nc "emercoin-cli" "$EMC_WHY" ;;
    fail)   bad "emercoin RPC" "$EMC_CLI: $EMC_WHY" ;;
    ok)
      ok "emercoin RPC" "$EMC_CLI answered getblockchaininfo"
      ok "chain" "$EMC_CHAIN, blocks=$EMC_BLOCKS headers=$EMC_HEADERS"
      [[ -n "$EMC_SUBVER" ]] && ok "node" "$EMC_SUBVER, connections=$EMC_CONNS"
      if [[ -n "$EMC_P2P" ]]; then
        case "$EMC_P2P_LISTEN" in
          yes) ok "p2p port" "$EMC_P2P listening ($EMC_P2P_SRC)" ;;
          no)  bad "p2p port" "$EMC_P2P not listening ($EMC_P2P_SRC; listen=0?)" ;;
          *)   nc "p2p port" "$EMC_P2P from $EMC_P2P_SRC, socket not checked off Linux" ;;
        esac
      else
        nc "p2p port" "unknown chain '$EMC_CHAIN' and no port= in $EMC_CONF"
      fi
      case "$EMC_RPC_LISTEN" in
        yes) ok "rpc port" "$EMC_RPC listening ($EMC_RPC_SRC)" ;;
        no)  bad "rpc port" "$EMC_RPC not seen listening ($EMC_RPC_SRC) although the CLI answered" ;;
        *)   nc "rpc port" "$EMC_RPC from $EMC_RPC_SRC, socket not checked off Linux" ;;
      esac ;;
  esac
}

skywire_report() {
  case "$SKY_STATE" in
    absent) nc "skywire" "$SKY_WHY" ;;
    fail)   bad "visor RPC" "${SKY_CLI[*]}: $SKY_WHY" ;;
    ok)
      ok "visor RPC" "${SKY_CLI[*]} visor pk answered"
      ok "visor pk" "$SKY_PK"
      [[ -n "$SKY_VERSION" ]] && ok "visor" "version=$SKY_VERSION local_ip=$SKY_LOCAL_IP symmetric_nat=$SKY_SYMNAT"
      ok "visor rpc addr" "$SKY_CLIADDR ($SKY_CLIADDR_SRC)" ;;
  esac
  if [[ -n "$SKY_CONF_NOTE" ]]; then nc "visor config" "$SKY_CONF_NOTE"
  elif [[ -n "$SKY_CONF" ]]; then ok "visor config" "$SKY_CONF (pk matches the running visor)"
    if [[ -n "$SKY_STCP" ]]; then ok "skywire-tcp listen" "$SKY_STCP"
    else nc "skywire-tcp listen" "not set in $SKY_CONF"; fi
  fi
}

cmd_build() {
  [[ $IS_LINUX -eq 1 ]] || die "build needs Linux (see doctor)"
  rm -rf "$BUILD"; mkdir -p "$BUILD"
  cp -pR "$SRC/." "$BUILD/"
  find "$BUILD" -name '*.o' -delete
  local log="$BUILD/build.log"
  if ! { make -C "$BUILD/src/weave" && make -C "$BUILD/src/blades/peerd"; } > "$log" 2>&1; then
    tail -30 "$log" >&2
    die "build failed (full log: $log; run doctor)"
  fi
  [[ -x "$BUILD/src/weave/weave" && -f "$BUILD/src/blades/peerd/peerd.blade" ]] || die "build produced no binaries"
  ok "weave" "$BUILD/src/weave/weave"
  ok "peerd blade" "$BUILD/src/blades/peerd/peerd.blade"
}

write_unit() {
  cat > "$UNIT" <<'EOF'
# LBRTYnet weave mesh kernel + peerd blade (written by lbrtynet-setup.sh)
[Unit]
Description=LBRTYnet weave mesh kernel (peerd blade, udp/42424)
Documentation=https://gitlab.com/FRXglobal/lbrtynet
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=frx
Group=frx
EnvironmentFile=-/opt/lbrty/etc/lbrtynet.env
ExecStart=/usr/local/bin/weave -v
Restart=on-failure
RestartSec=5
# weave joins a 10 s heartbeat thread on SIGTERM
TimeoutStopSec=15
RuntimeDirectory=lbrty
RuntimeDirectoryPreserve=no
LogsDirectory=lbrty
StateDirectory=lbrty
NoNewPrivileges=true
ProtectSystem=full
ProtectHome=true
# weave's BUS socket is ipc:///tmp/lbrtynet.ipc, shared with local tools:
# PrivateTmp stays off on purpose.

[Install]
WantedBy=multi-user.target
EOF
}

cmd_install() {
  need_root
  confirm "Install LBRTYnet weave + peerd from $SRC:
  $BIN_WEAVE, $LBRTY_BLADES/peerd.blade, $BIN_HC,
  $LBRTY_ETC/lbrtynet.env, service user '$SVC_USER'$(have systemctl && [[ -d /run/systemd/system ]] && echo ", $UNIT")"
  cmd_build
  if ! id "$SVC_USER" >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/lbrty --no-create-home --shell /usr/sbin/nologin "$SVC_USER" \
      || die "could not create user $SVC_USER"
    ok "service user" "$SVC_USER created"
  else
    ok "service user" "$SVC_USER exists"
  fi
  install -d -m 0755 "$LBRTY_ROOT" "$LBRTY_BLADES" "$LBRTY_ETC"
  install -d -o "$SVC_USER" -g "$SVC_USER" -m 0755 /run/lbrty /var/log/lbrty /var/lib/lbrty
  # Rat's makefile install targets: weave -> /usr/local/bin, peerd.blade -> /opt/lbrty/blades
  make -s -C "$BUILD/src/weave" install || die "weave make install failed"
  make -s -C "$BUILD/src/blades/peerd" install || die "peerd make install failed"
  install -m 0755 "$HERE/healthcheck.sh" "$BIN_HC"
  install -d -m 0755 /usr/share/doc/lbrtynet
  install -m 0644 "$SRC/LICENSE" /usr/share/doc/lbrtynet/LICENSE
  if [[ ! -f "$LBRTY_ETC/lbrtynet.env" || -n "$MANIFEST_URL" ]]; then
    {
      echo "# LBRTYnet runtime environment (read by systemd and lbrtynet-setup.sh start)"
      echo "# URL peerd returns to \"LBRTY DISCOVER\". Empty = no reply."
      echo "LBRTY_PEER_MANIFEST_URL=$MANIFEST_URL"
    } > "$LBRTY_ETC/lbrtynet.env"
  fi
  local files=("$BIN_WEAVE" "$LBRTY_BLADES/peerd.blade" "$BIN_HC" "$LBRTY_ETC/lbrtynet.env" /usr/share/doc/lbrtynet/LICENSE)
  if have systemctl && [[ -d /run/systemd/system ]]; then
    write_unit; systemctl daemon-reload; files+=("$UNIT")
    ok "systemd unit" "$UNIT (enable with: systemctl enable --now lbrtynet)"
  elif [[ "${NESS_IMAGE_BUILD:-0}" = 1 ]]; then
    # [hub] building an SD card image (chroot): the unit goes in now, systemd reads it at first boot
    write_unit; files+=("$UNIT")
    ok "systemd unit" "$UNIT (written into the image: systemd reads it at first boot)"
  else
    nc "systemd unit" "systemd not running here; use: sudo $0 start"
  fi
  printf '%s\n' "# installed by lbrtynet-setup.sh, upstream $UPSTREAM_COMMIT" "${files[@]}" > "$MANIFEST"
  ok "installed" "manifest at $MANIFEST"
}

read_env_url() {
  [[ -r "$LBRTY_ETC/lbrtynet.env" ]] && sed -n 's/^LBRTY_PEER_MANIFEST_URL=//p' "$LBRTY_ETC/lbrtynet.env" | tail -1
}

cmd_start() {
  need_root
  [[ -x "$BIN_WEAVE" ]] || die "not installed: sudo $0 install"
  if have systemctl && [[ -d /run/systemd/system && -f "$UNIT" ]]; then
    systemctl start lbrtynet && ok "start" "systemctl start lbrtynet"
  else
    install -d -o "$SVC_USER" -g "$SVC_USER" -m 0755 /run/lbrty /var/log/lbrty /var/lib/lbrty
    if [[ -r /run/lbrty/weave.pid ]] && kill -0 "$(cat /run/lbrty/weave.pid)" 2>/dev/null; then
      ok "start" "already running, pid $(cat /run/lbrty/weave.pid)"; return
    fi
    local url; url="$(read_env_url)"
    runuser -u "$SVC_USER" -- env LBRTY_PEER_MANIFEST_URL="$url" "$BIN_WEAVE" -d \
      || die "weave -d failed (see /var/log/lbrty/weave.log)"
    ok "start" "weave -d as $SVC_USER, log /var/log/lbrty/weave.log"
  fi
  for _ in 1 2 3 4 5 6 7 8 9 10; do udp_bound 42424 && break; sleep 0.5; done
  cmd_status
}

cmd_stop() {
  need_root
  if have systemctl && [[ -d /run/systemd/system && -f "$UNIT" ]]; then
    systemctl stop lbrtynet && ok "stop" "systemctl stop lbrtynet"; return
  fi
  local pid=""
  [[ -r /run/lbrty/weave.pid ]] && pid="$(cat /run/lbrty/weave.pid)"
  [[ -z "$pid" && -r /run/lbrty/weave.status ]] && pid="$(sed -n 's/^pid=//p' /run/lbrty/weave.status)"
  if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then ok "stop" "weave not running"; return; fi
  kill -TERM "$pid"
  for _ in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || { ok "stop" "pid $pid exited"; return; }; sleep 0.5; done
  bad "stop" "pid $pid still alive after 15 s"
  return 1
}

cmd_status() {
  weave_report
  if [[ -x "$BIN_HC" ]]; then
    local r; r="$("$BIN_HC")" && ok "healthcheck" "$r" || bad "healthcheck" "$r"
  fi
}

# ------------------------------------------------------------ config output
stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }

write_atomic() {  # write_atomic FILE < content
  local tmp; tmp="$(mktemp "$1.XXXXXX")" || die "cannot write in $(dirname "$1")"
  cat > "$tmp"; chmod 0644 "$tmp"; mv -f "$tmp" "$1"
}

cmd_config() {
  if [[ -z "$OUTDIR" ]]; then
    if [[ -d "$LBRTY_ETC" && -w "$LBRTY_ETC" ]]; then OUTDIR="$LBRTY_ETC"
    else OUTDIR="$HERE/etc"; fi
  fi
  mkdir -p "$OUTDIR" || die "cannot create $OUTDIR"
  local when; when="$(stamp)"

  hdr "emercoin"
  probe_emercoin
  emercoin_report
  if [[ "$EMC_STATE" == ok ]]; then
    write_atomic "$OUTDIR/emercoin_bridge.conf" <<EOF
# LBRTYnet <-> Emercoin bridge config, observed by lbrtynet-setup.sh
# observed: $when on $(hostname) as $REAL_USER
# schema:   tools/emercoin/emercoin_lbrtynet_integration.md
#           (gitlab.com/FRXglobal/lbrtynet @ $UPSTREAM_COMMIT)
#
# STATUS: the Emercoin transport/notary blades are design-phase upstream.
# No blade reads this file yet; it records this node's real endpoints.
#
# Corrections to the upstream doc, from Emercoin Core source:
#   Emercoin P2P is 6661 (main) / 6663 (test) / 6664 (regtest); RPC is 6662.
#   The doc's "rpc_port = 8333  # Local port for Emercoin P2P" is Bitcoin's
#   P2P port under an RPC name, so this file uses p2p_port and rpc_port.

# emercoin-cli getblockchaininfo
chain = $EMC_CHAIN
blocks = $EMC_BLOCKS
headers = $EMC_HEADERS
$( [[ -n "$EMC_SUBVER" ]] && printf '\n# emercoin-cli getnetworkinfo\nnode_subversion = %s\nconnections = %s\n' "$EMC_SUBVER" "$EMC_CONNS" )
$( [[ -n "$EMC_P2P" ]] && printf '\n# %s%s\np2p_port = %s\n' "$EMC_P2P_SRC" "$( [[ -n "$EMC_P2P_LISTEN" ]] && echo "; listening=$EMC_P2P_LISTEN (/proc/net/tcp)")" "$EMC_P2P" )

# $EMC_RPC_SRC$( [[ -n "$EMC_RPC_LISTEN" ]] && echo "; listening=$EMC_RPC_LISTEN (/proc/net/tcp)")
rpc_port = $EMC_RPC

# how this script reached the node (credentials stay in emercoin.conf)
emercoin_cli = $EMC_CLI
datadir = $EMC_DATADIR
EOF
    ok "wrote" "$OUTDIR/emercoin_bridge.conf"
  else
    nc "emercoin_bridge.conf" "not written: nothing observed to put in it"
  fi

  hdr "skywire"
  probe_skywire
  skywire_report
  if [[ "$SKY_STATE" == ok ]]; then
    write_atomic "$OUTDIR/skywire_bridge.conf" <<EOF
# LBRTYnet <-> Skywire bridge config, observed by lbrtynet-setup.sh
# observed: $when on $(hostname) as $REAL_USER
# schema:   tools/skycoin/skycoin_lbrtynet_integration.md
#           (gitlab.com/FRXglobal/lbrtynet @ $UPSTREAM_COMMIT)
#
# STATUS: the Skywire bridge blade is design-phase upstream.
# No blade reads this file yet; it records this node's real endpoints.
#
# Corrections to the upstream doc, from current Skywire (skycoin/skywire):
#   The visor RPC is localhost:3435 (pkg/skyenv RPCAddr), not 8888.
#   dmsg.discovery is now a dmsg:// address, so pointing it at a local
#   bridge ("discovery": "localhost:8888") does not fit current Skywire.
#   The hook Skywire does have: skywire-tcp.pk_table, which maps a visor
#   pk to ip:port for direct STCP transports. Over LBRTYnet that is each
#   peer visor's pk -> its mesh address + skywire-tcp port.

# ${SKY_CLI[*]} visor pk / visor info
visor_pk = $SKY_PK
$( [[ -n "$SKY_VERSION" ]] && printf 'visor_version = %s\nlocal_ip = %s\nsymmetric_nat = %s\n' "$SKY_VERSION" "$SKY_LOCAL_IP" "$SKY_SYMNAT" )
# $SKY_CLIADDR_SRC
rpc_addr = $SKY_CLIADDR
$( [[ -n "$SKY_STCP" ]] && printf '\n# %s skywire-tcp.listening_address\nstcp_listen = %s\n' "$SKY_CONF" "$SKY_STCP" )$( [[ -n "$SKY_CONF" && -z "$SKY_CONF_NOTE" ]] && printf '\nvisor_config = %s\n' "$SKY_CONF" )
EOF
    ok "wrote" "$OUTDIR/skywire_bridge.conf"
  else
    nc "skywire_bridge.conf" "not written: nothing observed to put in it"
  fi
  echo
}

cmd_uninstall() {
  need_root
  [[ -r "$MANIFEST" ]] || die "no $MANIFEST: nothing recorded as installed by this script"
  confirm "Remove these files (bridge confs and $SVC_USER user are kept):
$(grep -v '^#' "$MANIFEST" | sed 's/^/  /')"
  if have systemctl && [[ -d /run/systemd/system && -f "$UNIT" ]]; then
    systemctl disable --now lbrtynet 2>/dev/null || true
  else
    cmd_stop || true
  fi
  local f
  while IFS= read -r f; do
    [[ -z "$f" || "$f" == \#* ]] && continue
    rm -f -- "$f" && ok "removed" "$f"
  done < "$MANIFEST"
  rm -f -- "$MANIFEST"
  have systemctl && [[ -d /run/systemd/system ]] && systemctl daemon-reload
}

case "$CMD" in
  doctor)    cmd_doctor ;;
  build)     cmd_build ;;
  install)   cmd_install ;;
  config)    cmd_config ;;
  start)     cmd_start ;;
  stop)      cmd_stop ;;
  status)    cmd_status ;;
  uninstall) cmd_uninstall ;;
  -h|--help|help) usage ;;
  *) die "unknown command: $CMD (try --help)" ;;
esac
