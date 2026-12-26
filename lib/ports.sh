# shellcheck shell=bash
# lib/ports.sh — the ONE place that numbers every port the hub opens.
#
# Rule: no stock ports. A stock port (5000, 6661, 2222, 8000, …) is the first one a scanner
# tries and the first one another program already holds (5000: Flask dev servers, macOS AirPlay).
# Every NESS port lives in the 466xx block. Change any of them in .env; a stock value is refused.
#
# Two fixed exceptions, both protocol constants rather than choices:
#   42424/udp  LBRTYnet peer discovery: peers find each other on it, it is LBRTY's protocol port
#   25/tcp     SMTP MX intake: mail servers only ever knock on 25 (the suite binds it only if asked)
#
#   . lib/ports.sh && ness_ports_load "$HUB" || exit 1

NESS_PORT_DEFAULTS="
SUITE_HTTP_PORT=46601
SUITE_SMTP_PORT=46602
SUITE_MESH_PORT=46603
NESS_WALLET_MESH_PORT=46604
PRIVATENESS_PORT_RPC=46660
PRIVATENESS_PORT_P2P=46606
EMERCOIN_PORT_P2P=46661
EMERCOIN_PORT_RPC=46662
CHAIN_GATE_PORT=46663
EMERDNS_PORT=46635
SSH_GATEWAY_PORT=46622
DNS_PORT=46653
SKYWIRE_PORT=46680
SKYWIRE_DESK_PORT=46681
SKYWIRE_CHAT_PORT=46682
SKYWIRE_WEB_PORT=46683
SKYWIRE_CLI_PORT=46684
YGGDRASIL_PORT=46691
I2P_CONSOLE_PORT=46657
I2P_HTTP_PROXY=46644
DOOM_PORT=46666
DOOM_WEB_PORT=46687
NESS_RELAY_PORT=46670
NESS_LINK_PORT=46671
"

# The Python that really runs: on Windows "python3" is often a stand-in that only opens a shop.
# Looks again when called, for one may have been installed meanwhile. Empty name: none.
ness_py() {
  local p
  for p in python3 python py "${LOCALAPPDATA:-/nowhere}"/Programs/Python/Python3*/python.exe "${PROGRAMFILES:-/nowhere}"/Python3*/python.exe; do
    if "$p" -c 'import sys; raise SystemExit(sys.version_info < (3, 10))' >/dev/null 2>&1 </dev/null; then NESS_PY="$p"; export NESS_PY; return 0; fi
  done
  NESS_PY="python3"; export NESS_PY; return 1
}
ness_py || true
ness_windows() { case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) return 0 ;; esac; return 1; }
if ness_windows; then    # Git Bash turns /usr/... into C:/Program Files/Git/usr/...; what Docker is told is about the inside of a container
  docker() { MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' MSYS2_ENV_CONV_EXCL=NESS_TOML command docker "$@"; }
  podman() { MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' MSYS2_ENV_CONV_EXCL=NESS_TOML command podman "$@"; }
fi

# The page that shows the install (hand/). On this machine only, and only while installing.
export HAND_PORT="${HAND_PORT:-46605}"

# Stock ports of everything the hub runs or used to run. Any of these in .env is refused.
NESS_STOCK_PORTS=" 22 25 53 80 443 666 1053 2222 2342 2525 3000 3435 4444 5000 5550 5555 5556 6006 6660 6661 6662 6668 7657 8000 8001 8002 8010 8025 8053 8080 8083 8775 8787 8888 9001 9002 "

# Reads VAR from the environment, else from <hub>/.env (no shell expansion), else the default above.
# A stock port found in .env (old .env.example values) is rewritten there to its 466xx number,
# once, with a backup in .env.before-466xx. A stock port set in the environment is refused.
# Exports every port variable so docker compose and the scripts see the same numbers.
ness_ports_load() {
  local hub="${1:-.}" line var def val bad=0 fixed=""
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    var="${line%%=*}"; def="${line#*=}"
    [ -f "$hub/.env" ] && [ -z "${!var:-}" ] || continue
    val="$(grep -E "^${var}=" "$hub/.env" | tail -1 | cut -d= -f2- | tr -d "\"' \r")"
    if [ -n "$val" ] && [[ "$NESS_STOCK_PORTS" == *" $val "* ]]; then
      [ -f "$hub/.env.before-466xx" ] || { cp "$hub/.env" "$hub/.env.before-466xx"; chmod 600 "$hub/.env.before-466xx" 2>/dev/null; }
      sed -i.tmp -E "s/^${var}=.*/${var}=${def}/" "$hub/.env" && rm -f "$hub/.env.tmp"
      fixed="$fixed $var:$val->$def"
    fi
  done <<< "$NESS_PORT_DEFAULTS"
  [ -n "$fixed" ] && echo "[ness] .env had stock ports, now 466xx (backup .env.before-466xx):$fixed" >&2
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    var="${line%%=*}"; def="${line#*=}"
    val="${!var:-}"
    if [ -z "$val" ] && [ -f "$hub/.env" ]; then
      val="$(grep -E "^${var}=" "$hub/.env" | tail -1 | cut -d= -f2- | tr -d "\"' \r")"
    fi
    [ -n "$val" ] || val="$def"
    case "$val" in ''|*[!0-9]*) echo "[ness] $var=$val is not a port number" >&2; bad=1; continue ;; esac
    if [ "$val" -lt 1024 ] || [ "$val" -gt 65535 ] || [[ "$NESS_STOCK_PORTS" == *" $val "* ]]; then
      echo "[ness] $var=$val is a stock or privileged port — refused. Use $def (or any free 466xx) in .env" >&2
      bad=1; continue
    fi
    export "$var=$val"
    if [ -d "$hub" ] && ! grep -qE "^${var}=${val}\$" "$hub/.env" 2>/dev/null; then ness_env_set "$hub" "$var" "$val"; fi
  done <<< "$NESS_PORT_DEFAULTS"
  ness_bind_load "$hub" || bad=1
  # Yggdrasil needs IPv6 inside the containers' network; a machine without IPv6 could not even start it with this
  [ -z "${LBRTYNET_SYSCTL:-}" ] && [ -d /proc/sys/net/ipv6 ] && export LBRTYNET_SYSCTL=net.ipv6.conf.all.disable_ipv6=0
  [ -n "${LBRTYNET_SYSCTL:-}" ] && [ -d "$hub" ] && ness_env_set "$hub" LBRTYNET_SYSCTL "$LBRTYNET_SYSCTL"
  return "$bad"
}

# Where the NESS Suite (web + /console) listens. SUITE_BIND in .env or the environment:
#   loopback (default)  127.0.0.1 — this machine only
#   lan                 this machine's private LAN address (headless Pi: browse from another box)
#   <ip>                that private address
# Never 0.0.0.0: that would also expose it on Yggdrasil/public interfaces. A non-private address
# is refused. Exports SUITE_BIND_ADDR, CONSOLE_TRUST_LAN (the LAN subnet the console trusts) and
# CONSOLE_LAN_HOSTS (Host names a LAN browser may use: the IP, hostname, hostname.local).
# No SUITE_BIND chosen yet (none in .env, no --lan/--loopback)? A headless Linux box (no desktop
# session; a Pi over SSH) gets the console on its private LAN address, a desktop stays on loopback.
# Written to .env once, so it is decided only the first time; --loopback or --lan changes it.
ness_bind_auto() {
  local hub="${1:-.}" ip
  [ "${NESS_IMAGE_BUILD:-0}" = 1 ] && return 0   # decided on the Pi itself, at first boot
  [ -z "${SUITE_BIND:-}" ] && ! grep -qE "^SUITE_BIND=" "$hub/.env" 2>/dev/null || return 0
  [ "$(uname -s)" = Linux ] && [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || return 0
  if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ] && [ -z "${SSH_CONNECTION:-}" ]; then
    [ "$(systemctl get-default 2>/dev/null)" = graphical.target ] && return 0
  fi
  command -v ip >/dev/null 2>&1 || return 0
  ip="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<NF;i++) if($i=="src"){print $(i+1); exit}}')"
  "$NESS_PY" -c "import ipaddress,sys; a=ipaddress.ip_address(sys.argv[1]); sys.exit(0 if any(a in ipaddress.ip_network(r) for r in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')) else 1)" "$ip" 2>/dev/null || return 0
  ness_env_set "$hub" SUITE_BIND lan
  echo "[ness] headless box: the console will be on this machine's LAN address $ip (./deploy-ness.sh --loopback keeps it on this machine only)"
}

ness_bind_load() {
  local hub="${1:-.}" mode ip cidr host
  mode="${SUITE_BIND:-}"
  [ -n "$mode" ] || mode="$(grep -E "^SUITE_BIND=" "$hub/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' \r")"
  mode="${mode:-loopback}"
  case "$mode" in
    loopback|127.0.0.1|localhost)
      export SUITE_BIND=loopback SUITE_BIND_ADDR=127.0.0.1 CONSOLE_TRUST_LAN="" CONSOLE_LAN_HOSTS="" ;;
    *)
      if [ "$mode" = lan ]; then
        command -v ip >/dev/null 2>&1 || { echo "[ness] SUITE_BIND=lan needs the ip command (iproute2); or set SUITE_BIND=<your LAN IP>" >&2; return 1; }
        ip="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<NF;i++) if($i=="src"){print $(i+1); exit}}')"
        [ -n "$ip" ] || ip="$(ip -4 -o addr show scope global 2>/dev/null | awk '{sub(/\/.*/,"",$4); print $4; exit}')"
        [ -n "$ip" ] || { echo "[ness] SUITE_BIND=lan: no LAN IPv4 address found on this machine" >&2; return 1; }
      else
        ip="$mode"
      fi
      if ! "$NESS_PY" -c "import ipaddress,sys; a=ipaddress.ip_address(sys.argv[1]); sys.exit(0 if a.version==4 and any(a in ipaddress.ip_network(r) for r in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')) else 1)" "$ip" 2>/dev/null; then
        echo "[ness] SUITE_BIND: $ip is not a private LAN address (10/8, 172.16/12, 192.168/16) — refused (the console must never face the internet over plain HTTP)" >&2
        return 1
      fi
      cidr="${SUITE_LAN_CIDR:-}"
      [ -n "$cidr" ] || cidr="$(grep -E "^SUITE_LAN_CIDR=" "$hub/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' \r")"
      if [ -z "$cidr" ] && command -v ip >/dev/null 2>&1; then
        cidr="$(ip -4 -o addr show 2>/dev/null | awk -v a="$ip" '{split($4,x,"/"); if (x[1]==a) {print $4; exit}}')"
      fi
      [ -n "$cidr" ] || { echo "[ness] SUITE_BIND=$ip: cannot read its subnet — set SUITE_LAN_CIDR (e.g. 192.168.1.0/24) in .env" >&2; return 1; }
      cidr="$("$NESS_PY" -c "import ipaddress,sys; n=ipaddress.ip_network(sys.argv[1], strict=False); print(n if n.version==4 and n.prefixlen>=16 and any(n.subnet_of(ipaddress.ip_network(r)) for r in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')) else '')" "$cidr" 2>/dev/null)"
      [ -n "$cidr" ] || { echo "[ness] the LAN subnet must be inside 10/8, 172.16/12 or 192.168/16 and no wider than /16" >&2; return 1; }
      host="$(hostname 2>/dev/null | tr 'A-Z' 'a-z')"
      export SUITE_BIND="$mode" SUITE_BIND_ADDR="$ip" CONSOLE_TRUST_LAN="$cidr" \
             CONSOLE_LAN_HOSTS="$ip${host:+,$host,$host.local}" ;;
  esac
  local k
  for k in SUITE_BIND SUITE_BIND_ADDR CONSOLE_TRUST_LAN CONSOLE_LAN_HOSTS; do
    [ -d "$hub" ] && ! grep -qxF "$k=${!k}" "$hub/.env" 2>/dev/null && ness_env_set "$hub" "$k" "${!k}"
  done
  return 0
}

# The console URL to print or open (the address the suite is bound to).
ness_suite_url() { echo "http://${SUITE_BIND_ADDR:-127.0.0.1}:${SUITE_HTTP_PORT}/console"; }

# Set VAR=VALUE in <hub>/.env (replace the line, or append), mode 600. VALUE is written raw;
# pass it pre-quoted if it holds '$'. Docker Compose reads .env by itself, so plain
# `docker compose down/ps/logs` see the same ports and secrets as the scripts.
ness_env_set() {
  local hub="$1" var="$2" val="$3" f="$1/.env"
  ( umask 077; touch "$f" )
  if grep -qE "^${var}=" "$f"; then
    awk -v k="$var" -v v="$val" 'BEGIN{FS=OFS="="} $1==k {print k "=" v; next} {print}' "$f" > "$f.tmp" && cat "$f.tmp" > "$f" && rm -f "$f.tmp"
  else
    printf '%s=%s\n' "$var" "$val" >> "$f"
  fi
  chmod 600 "$f" 2>/dev/null || true
}

# Who already holds a host port (TCP or UDP). Prints the holder, returns 0 if the port is taken.
# Works without ss/netstat: falls back to /proc/net (Linux) and then to a plain TCP connect.
ness_port_holder() {
  local p="$1" out="" hex f
  if command -v ss >/dev/null 2>&1; then
    out="$(ss -Hltnup "( sport = :$p )" 2>/dev/null | head -2)"
    [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }
    return 1
  fi
  if command -v netstat >/dev/null 2>&1; then
    out="$(netstat -ano 2>/dev/null | grep -E "[:.]$p[[:space:]]" | grep -iE "listen|udp" | head -2)"
    [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }
    return 1
  fi
  if [ -r /proc/net/tcp ]; then
    hex="$(printf '%04X' "$p")"
    for f in tcp tcp6; do   # state 0A = LISTEN
      [ -r "/proc/net/$f" ] && awk -v h=":$hex" 'NR>1 && $4=="0A" && substr($2, length($2)-4)==h {found=1} END {exit !found}' "/proc/net/$f" \
        && { echo "$f port $p LISTEN (process name needs ss: sudo apt install iproute2)"; return 0; }
    done
    for f in udp udp6; do   # bound UDP sockets
      [ -r "/proc/net/$f" ] && awk -v h=":$hex" 'NR>1 && substr($2, length($2)-4)==h {found=1} END {exit !found}' "/proc/net/$f" \
        && { echo "$f port $p bound (process name needs ss: sudo apt install iproute2)"; return 0; }
    done
    return 1
  fi
  (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null && { echo "something answers on 127.0.0.1:$p"; return 0; }
  return 1
}

# ── is a floor component installed natively? (one definition for deploy, doctor, menu, status) ──
# LBRTYnet: Rat's make install puts weave in /usr/local/bin and the peerd blade in /opt/lbrty/blades.
# Never "command -v weave": /usr/bin/weave is TeX's WEB tool (texlive-binaries), not LBRTYnet.
ness_lbrty_installed() { [ -x /usr/local/bin/weave ] && [ -f /opt/lbrty/blades/peerd.blade ]; }
# a separate docker-compose of version 2 or newer
ness_compose_two() { case "$(docker-compose version --short 2>/dev/null | tr -d 'v\r')" in ''|0.*|1.*) return 1 ;; esac; }
# Skywire: the skywire-bin package ships "skywire" (visor = "skywire visor"); older ones "skywire-visor".
ness_skywire_bin() { command -v skywire 2>/dev/null || command -v skywire-visor 2>/dev/null || { [ -x /opt/skywire/skywire ] && echo /opt/skywire/skywire; }; }
ness_skywire_running() { pgrep -x skywire >/dev/null 2>&1 || pgrep -x skywire-visor >/dev/null 2>&1; }
