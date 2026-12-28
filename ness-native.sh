#!/usr/bin/env bash
# ness-native.sh — the NESS essential stack WITHOUT Docker or Podman.
# Bash: Linux (x86_64, aarch64) and Git Bash on Windows (64-bit).
#
#   ./ness-native.sh install   fetch + verify + set up (idempotent)
#   ./ness-native.sh start     start what is not already running
#   ./ness-native.sh stop      stop what this script started
#   ./ness-native.sh status    one line per component
#
# Components (the floor that runs natively):
#   1. Emercoin Core 0.8.6  official release binaries, SHA-256 checked against the release's
#                           SHA256SUMS. Uses YOUR usual data dir (~/.emercoin, %APPDATA%\Emercoin),
#                           so an existing wallet/chain is reused. If emercoind or emercoin-qt
#                           already answers on its RPC port (read from your emercoin.conf), it is used as is and never touched.
#   2. Entropy (UHE-PRNG + RC4OK)  PyUHEPRNG + PrivatenessTools at the hub's pinned commits, the
#                           hub's nessentropy patch, its self-check, then the feeder. On Windows
#                           there is no /dev/random: the feeder runs and its status says so.
#   3. NESS Suite           ness-suite/start.sh (its own .venv), console on 127.0.0.1:46601 (lib/ports.sh),
#                           from another machine: ./ness, over SSH or Skywire, encrypted.
# The NESS node (privateness/ness-node-setup.sh), Skywire, Yggdrasil and LBRTYnet
# (lbrtynet/lbrtynet-setup.sh) install natively with their own installers (the doctor runs them);
# `status` shows each as found or not found.
#
# Everything lives under $NESS_HOME (default ~/.ness). Nothing runs as root.
set -euo pipefail

HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NESS_HOME="${NESS_HOME:-$HOME/.ness}"
EMC_VER="0.8.6"
EMC_TAG="v0.8.6emc"
PYUHEPRNG_REF="9039965a29f505383a1eb3b9ce274c3a3375c718"
PRIVATENESSTOOLS_REF="66ded9e3069fdeb7824ecfe27ae97b68b177aa64"
# Port numbers: lib/ports.sh (466xx block, a stock port in .env is refused).
. "$HUB/lib/ports.sh"
. "$HUB/lib/repair.sh"
ness_fix_files "$HUB"
ness_ports_load "$HUB" || { echo "[ness] fix the ports above in .env, then rerun" >&2; exit 1; }
SUITE_PORT="$SUITE_HTTP_PORT"

case "$(uname -s)" in
  Linux*) OS=linux ;;
  MINGW*|MSYS*|CYGWIN*) OS=windows ;;
  Darwin*) OS=macos ;;
  *) OS=other ;;
esac
ARCH="$(uname -m)"

say()  { printf '\033[1;36m[ness]\033[0m %s\n' "$*"; }
ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$*"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$*"; }
die()  { printf '\033[31m[ness] %s\033[0m\n' "$*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || die "$1 not found — $2"; }
pick_python() {
  ness_py && echo "$NESS_PY"
}
sha256() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
port_open() {  # bash /dev/tcp works in Linux bash and Git Bash
  (exec 3<>"/dev/tcp/127.0.0.1/$1") >/dev/null 2>&1
}
pid_alive() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }      # just started here; for a number from before: ness_pid_ours (lib/repair.sh)

# ── Emercoin ────────────────────────────────────────────────────────────────
emc_asset() {
  case "$OS/$ARCH" in
    linux/x86_64)        echo "emercoin-${EMC_VER}-x86_64-linux-gnu.tar.gz 7892817e1fae6c720155c3d4327899fa349ac51224fc239e819798d1b8f7d351" ;;
    linux/aarch64|linux/arm64) echo "emercoin-${EMC_VER}-aarch64-linux-gnu.tar.gz ff133c0e28a94deeb469411c82de3d32f2dee425ee1b0182b3ec996fa354b224" ;;
    windows/x86_64)      echo "emercoin-${EMC_VER}-win64.zip ddb3d54d219b430feb57c886c9ae161c64cec7c657a038b1a929855247036dff" ;;
    *) return 1 ;;
  esac
}
EXE=""; [ "$OS" = windows ] && EXE=".exe"
EMC_BIN="$NESS_HOME/emercoin/bin"
emc_datadir() {
  if [ -n "${EMERCOIN_DATADIR:-}" ]; then echo "$EMERCOIN_DATADIR"
  elif [ "$OS" = windows ]; then
    local a="${APPDATA:-$HOME/AppData/Roaming}"
    command -v cygpath >/dev/null 2>&1 && a="$(cygpath -u "$a")"
    echo "$a/Emercoin"
  else echo "$HOME/.emercoin"; fi
}
# Your own emercoin.conf decides where YOUR node listens; the hub never rewrites it.
# Only a fresh install (no emercoin.conf yet) gets the hub's 466xx ports.
emc_rpc_port() {
  local c; c="$(emc_datadir)/emercoin.conf"
  if [ -f "$c" ]; then
    local p; p="$(grep -E '^[[:space:]]*rpcport[[:space:]]*=' "$c" | tail -1 | cut -d= -f2 | tr -d ' \r')"
    [ -n "$p" ] && { echo "$p"; return 0; }
    echo 6662; return 0       # emercoind's built-in RPC port: your conf does not set one
  fi
  echo "$EMERCOIN_PORT_RPC"
}
# Writes emercoin.conf only when there is none (emercoind would otherwise write its own,
# with stock ports, on first start). An existing conf is yours and is never rewritten.
emc_conf_write() {
  local dd; dd="$(emc_datadir)"
  mkdir -p "$dd"
  if [ ! -f "$dd/emercoin.conf" ]; then
    ness_port_resolve EMERCOIN_PORT_P2P "$EMERCOIN_PORT_P2P" >/dev/null || true
    ness_port_resolve EMERCOIN_PORT_RPC "$EMERCOIN_PORT_RPC" >/dev/null || true
    printf 'server=1\nrpcbind=127.0.0.1\nrpcallowip=127.0.0.1\nrpcport=%s\nport=%s\n' "$EMERCOIN_PORT_RPC" "$EMERCOIN_PORT_P2P" > "$dd/emercoin.conf"
    ok "wrote $dd/emercoin.conf (RPC 127.0.0.1:$EMERCOIN_PORT_RPC only, P2P $EMERCOIN_PORT_P2P, cookie authentication)"
  else
    ok "kept your existing $dd/emercoin.conf"
  fi
}
emc_conf_note() {   # never rewrites your conf; says so when it uses stock ports
  local rp; rp="$(emc_rpc_port)"
  if [[ "$NESS_STOCK_PORTS" == *" $rp "* ]]; then
    warn "your emercoin.conf puts RPC on the stock port $rp — used as you set it. To follow the no-stock-ports"
    warn "  rule: rpcport=$EMERCOIN_PORT_RPC and port=$EMERCOIN_PORT_P2P in $(emc_datadir)/emercoin.conf, then restart your node"
  fi
}
emc_cli() {
  local d; d="$(emc_datadir)"
  [ "$OS" = windows ] && command -v cygpath >/dev/null 2>&1 && d="$(cygpath -w "$d")"
  "$EMC_BIN/emercoin-cli$EXE" -datadir="$d" "$@"
}

install_emercoin() {
  say "Emercoin Core $EMC_VER (official $EMC_TAG release)"
  if [ -x "$EMC_BIN/emercoind$EXE" ] && "$EMC_BIN/emercoind$EXE" -version 2>/dev/null | head -1 | grep -q "v$EMC_VER"; then
    ok "already installed in $NESS_HOME/emercoin"; emc_conf_write; return 0
  fi
  local spec; spec="$(emc_asset)" || { bad "no official $EMC_VER binary for $OS/$ARCH — not found (release has Linux x86_64/aarch64 and Windows 64-bit)"; return 1; }
  local file="${spec% *}" want="${spec#* }" tmp="$NESS_HOME/tmp"
  need curl "install curl"
  mkdir -p "$tmp"
  curl -fL --retry 3 -o "$tmp/$file" "https://github.com/emercoin/emercoin/releases/download/$EMC_TAG/$file" \
    || { rm -f "$tmp/$file"; bad "download failed: $file (network, proxy or GitHub) — nothing installed"; return 1; }
  local got; got="$(sha256 "$tmp/$file")"
  [ "$got" = "$want" ] || { rm -f "$tmp/$file"; bad "SHA-256 mismatch for $file (got $got, release says $want) — deleted, nothing installed"; return 1; }
  ok "SHA-256 matches the release's SHA256SUMS"
  rm -rf "$NESS_HOME/emercoin.new"; mkdir -p "$NESS_HOME/emercoin.new"
  case "$file" in
    *.tar.gz) tar xzf "$tmp/$file" -C "$NESS_HOME/emercoin.new" --strip-components=1 || { bad "could not unpack $file"; return 1; } ;;
    *.zip)    ness_py || { bad "Python 3.10+ not found"; return 1; }      # Git Bash has no unzip
              "$NESS_PY" -I -m zipfile -e "$tmp/$file" "$NESS_HOME/emercoin.new" || { bad "could not unpack $file"; return 1; }
              local top; top="$(find "$NESS_HOME/emercoin.new" -mindepth 1 -maxdepth 1 -type d | head -1)"
              [ -d "$top/bin" ] && { mv "$top"/* "$NESS_HOME/emercoin.new/"; rmdir "$top"; } ;;
  esac
  rm -rf "$NESS_HOME/emercoin"; mv "$NESS_HOME/emercoin.new" "$NESS_HOME/emercoin"; rm -f "$tmp/$file"
  "$EMC_BIN/emercoind$EXE" -version 2>/dev/null | head -1 | grep -q "v$EMC_VER" || { bad "installed emercoind does not report v$EMC_VER"; return 1; }
  ok "$("$EMC_BIN/emercoind$EXE" -version | head -1)"
  emc_conf_write
}

start_emercoin() {
  if port_open "$RPC_PORT"; then
    if [ -x "$EMC_BIN/emercoin-cli$EXE" ] && ! emc_cli getblockcount >/dev/null 2>&1; then
      bad "127.0.0.1:$RPC_PORT is held by something that does not answer Emercoin RPC with your datadir's credentials"
      ness_port_holder "$RPC_PORT" | sed 's/^/      /'; return 1
    fi
    ok "Emercoin RPC already answering on 127.0.0.1:$RPC_PORT — using it as is"; return 0
  fi
  [ -x "$EMC_BIN/emercoind$EXE" ] || { bad "Emercoin not installed — run: $0 install"; return 1; }
  emc_conf_write >/dev/null
  local d; d="$(emc_datadir)"; mkdir -p "$d" "$NESS_HOME/run" "$NESS_HOME/log"
  local dw="$d"; [ "$OS" = windows ] && command -v cygpath >/dev/null 2>&1 && dw="$(cygpath -w "$d")"
  local cut; cut="$(bash "$HUB/emercoin-core/keep.sh" names "$d")" || { bad "cannot renew Emercoin's list of names in $d/indexes"; return 1; }
  [ -z "$cut" ] || ok "$cut"
  nohup "$EMC_BIN/emercoind$EXE" -datadir="$dw" > "$NESS_HOME/log/emercoind.log" 2>&1 &
  echo $! > "$NESS_HOME/run/emercoind.pid"
  nohup bash "$HUB/emercoin-core/keep.sh" write "$NESS_HOME/run/emercoind.pid" "$EMC_BIN/emercoin-cli$EXE" -datadir="$dw" </dev/null >/dev/null 2>&1 &
  for _ in $(seq 1 60); do
    if emc_cli getblockcount >/dev/null 2>&1; then ok "emercoind started (datadir $d), block $(emc_cli getblockcount)"; return 0; fi
    pid_alive "$NESS_HOME/run/emercoind.pid" || { bad "emercoind exited — see $NESS_HOME/log/emercoind.log and $d/debug.log"; tail -5 "$d/debug.log" 2>/dev/null; return 1; }
    sleep 1
  done
  warn "emercoind is up but RPC not ready yet (loading blocks) — check: $0 status"
}

# ── Chain gate: what everything above gets to see of Emercoin (chain-gate/gate.py) ──────────
GATE_TOKEN_FILE="$NESS_HOME/run/chain-gate.token"
start_gate() {
  local pidf="$NESS_HOME/run/chain-gate.pid" conf dd ru="" rp="" PY
  if ness_pid_ours "$pidf"; then ok "chain gate already running (PID $(cat "$pidf"))"; return 0; fi
  PY="$(pick_python)" || { bad "Python 3.10+ not found"; return 1; }
  dd="$(emc_datadir)"; conf="$dd/emercoin.conf"
  # Your node may use rpcuser/rpcpassword instead of a cookie: read them from its emercoin.conf.
  if [ -f "$conf" ]; then
    ru="$(sed -n 's/^[[:space:]]*rpcuser[[:space:]]*=[[:space:]]*//p' "$conf" | tail -1 | tr -d '\r')"
    rp="$(sed -n 's/^[[:space:]]*rpcpassword[[:space:]]*=[[:space:]]*//p' "$conf" | tail -1 | tr -d '\r')"
  fi
  local cookie="$dd/.cookie"; [ -n "$ru" ] && [ -n "$rp" ] && cookie=""
  mkdir -p "$NESS_HOME/run" "$NESS_HOME/log"
  [ -s "$GATE_TOKEN_FILE" ] || ( umask 077; "$PY" -c 'import secrets; print(secrets.token_urlsafe(32))' | tr -d '\r' > "$GATE_TOKEN_FILE" )
  EMERCOIN_PORT_RPC="$RPC_PORT" EMERCOIN_COOKIE_FILE="$cookie" EMERCOIN_RPC_USER="$ru" EMERCOIN_RPC_PASS="$rp" \
  CHAIN_GATE_PORT="$CHAIN_GATE_PORT" CHAIN_GATE_TOKEN="$(cat "$GATE_TOKEN_FILE")" \
    nohup "$PY" -I "$HUB/chain-gate/gate.py" > "$NESS_HOME/log/chain-gate.log" 2>&1 &
  echo $! > "$pidf"
  sleep 1
  # a feeder or suite from before the gate still holds Emercoin's login: started again below, without it
  if ness_pid_ours "$NESS_HOME/run/entropy-feed.pid"; then kill "$(cat "$NESS_HOME/run/entropy-feed.pid")" 2>/dev/null; rm -f "$NESS_HOME/run/entropy-feed.pid"; fi
  (cd "$HUB/ness-suite" && "$PY" scripts/launch.py stop) >/dev/null 2>&1 || true
  if pid_alive "$pidf" && port_open "$CHAIN_GATE_PORT"; then ok "chain gate on 127.0.0.1:$CHAIN_GATE_PORT: public chain data, never the wallet"
  else bad "chain gate exited, see $NESS_HOME/log/chain-gate.log"; tail -3 "$NESS_HOME/log/chain-gate.log"; return 1; fi
}

# ── Entropy ─────────────────────────────────────────────────────────────────
ENT="$NESS_HOME/entropy"
ENT_STATUS_DIR="$NESS_HOME/run/nessentropy"
venv_py() { if [ -x "$1/Scripts/python.exe" ]; then echo "$1/Scripts/python.exe"; else echo "$1/bin/python"; fi; }

install_entropy() {
  say "Entropy: UHE-PRNG (GRC) + RC4OK (Emercoin)"
  command -v git >/dev/null 2>&1 || { bad "git not found — install git (Git for Windows on Windows)"; return 1; }
  local PY; PY="$(pick_python)" || { bad "Python 3.10+ not found"; return 1; }
  mkdir -p "$ENT"
  clone_at() {  # dir url ref
    if [ ! -d "$1/.git" ]; then git clone -q -c core.autocrlf=false "$2" "$1" || return 1
    elif [ "$OS" = windows ] && [ "$(git -C "$1" config --local core.autocrlf)" != false ]; then rm -rf "$1"; git clone -q -c core.autocrlf=false "$2" "$1" || return 1; fi
    if [ "$(git -C "$1" rev-parse HEAD)" != "$3" ]; then
      git -C "$1" fetch -q origin && git -C "$1" checkout -q --detach "$3" || return 1
    fi
    [ "$(git -C "$1" rev-parse HEAD)" = "$3" ]
  }
  clone_at "$ENT/pyuheprng" https://github.com/NESS-Network/PyUHEPRNG.git "$PYUHEPRNG_REF" \
    || { bad "could not get PyUHEPRNG at ${PYUHEPRNG_REF:0:7}"; return 1; }
  clone_at "$ENT/privatenesstools" https://github.com/NESS-Network/PrivatenessTools.git "$PRIVATENESSTOOLS_REF" \
    || { bad "could not get PrivatenessTools at ${PRIVATENESSTOOLS_REF:0:7}"; return 1; }
  ok "PyUHEPRNG ${PYUHEPRNG_REF:0:7}, PrivatenessTools ${PRIVATENESSTOOLS_REF:0:7}"
  local P="$HUB/pyuheprng-privatenesstools"
  rm -f "$ENT/entropy-feed.py"   # only (re)installed once every check below passes
  git -C "$ENT/privatenesstools" checkout -q -- . && git -C "$ENT/privatenesstools" clean -qfd
  tr -d '\r' < "$P/privatenesstools-entropy.patch" | git -C "$ENT/privatenesstools" apply - || { bad "hub entropy patch did not apply"; return 1; }
  tr -d '\r' < "$P/privatenesstools-files.patch" | git -C "$ENT/privatenesstools" apply - || { bad "hub file commands patch did not apply"; return 1; }
  rm -rf "$ENT/privatenesstools/nessentropy" "$ENT/pyuheprng/nessentropy"
  cp -r "$P/nessentropy" "$ENT/privatenesstools/nessentropy"
  cp -r "$P/nessentropy" "$ENT/pyuheprng/nessentropy"
  cp "$P/ness_entropy.py" "$ENT/privatenesstools/ness_entropy.py"
  cp "$ENT/privatenesstools/NessKeys/Prng.py" "$ENT/pyuheprng/lib/prng.py"
  ok "hub entropy patch applied"
  local VPY; VPY="$(venv_py "$ENT/venv")"
  # a venv made before python3-venv/pip were installed has no pip: rebuild it
  if [ -d "$ENT/venv" ] && ! "$VPY" -m pip --version >/dev/null 2>&1; then warn "entropy venv has no pip — rebuilding it"; rm -rf "$ENT/venv"; fi
  [ -d "$ENT/venv" ] || "$PY" -m venv "$ENT/venv" || { bad "could not create a Python venv — ./deploy-ness.sh installs python3-venv"; return 1; }
  VPY="$(venv_py "$ENT/venv")"      # only now is it known where: Scripts/ on Windows, bin/ elsewhere
  "$VPY" -m pip --version >/dev/null 2>&1 || { rm -rf "$ENT/venv"; bad "Python venv has no pip (Debian/Raspberry Pi OS: python3-venv python3-pip) — ./deploy-ness.sh installs them"; return 1; }
  "$VPY" -m pip install -q --disable-pip-version-check -r "$ENT/privatenesstools/requirements.txt" \
    || { bad "pip could not install PrivatenessTools requirements (build tools missing? ./deploy-ness.sh installs them)"; return 1; }
  if "$VPY" "$ENT/privatenesstools/ness_entropy.py" check; then ok "entropy self-check passed"
  else rm -f "$ENT/entropy-feed.py"; bad "entropy self-check FAILED — feeder not installed"; return 1; fi
  (cd "$ENT/pyuheprng" && "$VPY" -c "import lib.prng as p; g = p.UhePrng(); assert len(g.string(64)) == 64") \
    && ok "UHE-PRNG generator answers" || { bad "UHE-PRNG generator failed"; return 1; }
  cp "$P/entropy-feed.py" "$ENT/entropy-feed.py"
}

start_entropy() {
  local pidf="$NESS_HOME/run/entropy-feed.pid"
  if ness_pid_ours "$pidf"; then ok "entropy feeder already running (PID $(cat "$pidf"))"; return 0; fi
  [ -f "$ENT/entropy-feed.py" ] || { bad "entropy not installed — run: $0 install"; return 1; }
  local VPY; VPY="$(venv_py "$ENT/venv")"
  mkdir -p "$ENT_STATUS_DIR" "$NESS_HOME/log"
  local sink="/dev/random"; [ "$OS" = windows ] && sink=none      # Windows takes no seed from outside
  PRIVATENESSTOOLS_DIR="$ENT/privatenesstools" ENTROPY_STATUS_DIR="$ENT_STATUS_DIR" \
  EMERCOIN_HOST=127.0.0.1 EMERCOIN_PORT="$CHAIN_GATE_PORT" ENTROPY_SINK="$sink" \
  EMERCOIN_RPC_USER=reader EMERCOIN_RPC_PASS=none \
    nohup "$VPY" "$ENT/entropy-feed.py" > "$NESS_HOME/log/entropy-feed.log" 2>&1 &
  echo $! > "$pidf"
  sleep 3
  if pid_alive "$pidf"; then ok "entropy feeder started (status: $ENT_STATUS_DIR/status.json)"
  else bad "entropy feeder exited — see $NESS_HOME/log/entropy-feed.log"; tail -5 "$NESS_HOME/log/entropy-feed.log"; return 1; fi
}

# ── NESS Suite ──────────────────────────────────────────────────────────────
suite_ports_fix() {   # ness-suite/.env from an older .env.example may say 5000 / 2525
  local f="$HUB/ness-suite/.env" k v
  [ -f "$f" ] || return 0
  for k in HTTP_PORT SMTP_FALLBACK_PORT; do
    v="$(grep -E "^$k=" "$f" | tail -1 | cut -d= -f2- | tr -d "\"' \r")"
    if [ -n "$v" ] && [[ "$NESS_STOCK_PORTS" == *" $v "* ]]; then
      case "$k" in HTTP_PORT) ness_env_set "$HUB/ness-suite" "$k" "$SUITE_HTTP_PORT" ;; *) ness_env_set "$HUB/ness-suite" "$k" "$SUITE_SMTP_PORT" ;; esac
      ok "ness-suite/.env: $k $v (stock) -> $(grep -E "^$k=" "$f" | cut -d= -f2)"
    fi
  done
}
suite_env() {
  suite_ports_fix
  export ENTROPY_STATUS_FILE="$ENT_STATUS_DIR/status.json"
  export EMERCOIN_RPC_URL="http://127.0.0.1:$CHAIN_GATE_PORT" EMERCOIN_RPC_USER=writer EMERCOIN_RPC_PASS
  EMERCOIN_RPC_PASS="$(cat "$GATE_TOKEN_FILE" 2>/dev/null || true)"
  export CONSOLE_PROBE_EMERCOIN="127.0.0.1:$RPC_PORT"     # is Core itself up, not only its gate
  # Voice calls: your own relay or STUN servers, as in docker-compose.yml
  local v
  for v in NESS_VOIP_TURN_URLS NESS_VOIP_TURN_SECRET NESS_VOIP_STUN_URLS NESS_VOIP_ICE_TRANSPORT_POLICY; do
    [ -n "${!v:-}" ] || printf -v "$v" '%s' "$(grep -E "^$v=" "$HUB/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"'\r")"
    if [ -n "${!v}" ]; then export "${v?}"; else unset "$v"; fi
  done
  export HTTP_PORT="$SUITE_PORT" HTTP_HOST="$SUITE_BIND_ADDR"
  export SUITE_MESH_PORT SKYWIRE_CLI_PORT     # Skynet listener (loopback) + this box's visor RPC
  # Skywire tab wallets: this box's NESS node over the mesh, read + inject only (nessnode.py);
  # NESS_WALLET_MESH in .env: paired (default), open or off
  export NESS_WALLET_MESH_PORT PRIVATENESS_PORT_RPC
  NESS_WALLET_MESH="${NESS_WALLET_MESH:-$(grep -E '^NESS_WALLET_MESH=' "$HUB/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' \r" || true)}"
  export NESS_WALLET_MESH="${NESS_WALLET_MESH:-paired}"
  export CONSOLE_TRUST_LAN CONSOLE_LAN_HOSTS
  export SMTP_FALLBACK_PORT="$SUITE_SMTP_PORT"
}
install_suite() {
  say "NESS Suite (the trunk)"
  pick_python >/dev/null || die "Python 3.10+ not found"
  [ -f "$HUB/ness-suite/scripts/launch.py" ] || die "ness-suite/ — not found in $HUB"
  ok "ness-suite present; its launcher creates .venv on first start"
}
suite_answers() { curl -fsS -o /dev/null --max-time 4 "http://$SUITE_BIND_ADDR:$SUITE_PORT/console" 2>/dev/null; }
start_suite() {
  if suite_answers; then ok "NESS Suite already answering on $SUITE_BIND_ADDR:$SUITE_PORT"; return 0; fi
  if ness_port_holder "$SUITE_PORT" >/dev/null || port_open "$SUITE_PORT"; then
    warn "port $SUITE_PORT is held by another program, not the NESS Suite:"
    ness_port_holder "$SUITE_PORT" | sed 's/^/      /'
    # a service is stopped (systemctl), anything else keeps its port and the suite moves
    ness_port_resolve SUITE_HTTP_PORT "$SUITE_PORT" || { bad "could not free or move the suite's port"; return 1; }
    SUITE_PORT="$SUITE_HTTP_PORT"
  fi
  local PY; PY="$(pick_python)" || { bad "Python 3.10+ not found"; return 1; }
  suite_env
  (cd "$HUB/ness-suite" && "$PY" scripts/launch.py start --background --no-browser) || { bad "NESS Suite did not start"; return 1; }
  ok "console: $(ness_suite_url)"
}

# ── commands ────────────────────────────────────────────────────────────────
cmd_install() {
  say "native install into $NESS_HOME ($OS/$ARCH) — no Docker"
  mkdir -p "$NESS_HOME"
  local rc=0
  install_emercoin || rc=1
  install_entropy  || rc=1
  install_suite    || rc=1
  [ $rc -eq 0 ] && say "installed. Next: $0 start" || say "installed with problems above"
  return $rc
}
cmd_start() {
  say "starting the native stack"
  local rc=0
  start_floor    || rc=1
  start_suite    || rc=1
  return $rc
}
start_floor() {
  local rc=0
  start_emercoin || rc=1     # nothing happens without an Emercoin core
  start_gate     || rc=1
  start_entropy  || rc=1
  return $rc
}
cmd_boot() {   # nothing of an earlier life runs any more, so its numbers and its lock mean nothing
  . "$HUB/lib/repair.sh"; . "$HUB/lib/hand.sh"
  local n=0; rm -f "$NESS_HOME"/run/*.pid "$HUB/ness-suite/ness-suite.pid" "$HUB/.ness-deploy.lock/pid"
  [ ! -d "$HUB/.ness-deploy.lock" ] || rmdir "$HUB/.ness-deploy.lock" || true      # there is one only if an install was cut off
  # layer by layer, as at the install. The internet may come back later than this machine: what runs stays, and it tries again
  until ( boot_try ); do n=$((n + 1)); say "try $n did not get to the end; the next one follows"; sleep $((n < 10 ? 60 : 600)); done
}
boot_try() {
  ness_lock "$HUB" || return 1
  if [ -d "$NESS_HOME/hand" ]; then export NESS_HAND="$NESS_HOME/hand"; : > "$NESS_HAND/events"; fi
  ASSEMBLE_NATIVE=1 bash "$HUB/assemble.sh" || return 1
  hand all done "$(ness_suite_url)"
}
cmd_stop() {
  say "stopping what ness-native started"
  local PY; PY="$(pick_python || true)"
  [ -n "$PY" ] && [ -f "$HUB/ness-suite/scripts/launch.py" ] && (cd "$HUB/ness-suite" && "$PY" scripts/launch.py stop) || true
  if ness_pid_ours "$NESS_HOME/run/entropy-feed.pid"; then kill "$(cat "$NESS_HOME/run/entropy-feed.pid")" && ok "entropy feeder stopped"
  else ok "entropy feeder — not running"; fi
  rm -f "$NESS_HOME/run/entropy-feed.pid"
  if ness_pid_ours "$NESS_HOME/run/chain-gate.pid"; then kill "$(cat "$NESS_HOME/run/chain-gate.pid")" && ok "chain gate stopped"; fi
  rm -f "$NESS_HOME/run/chain-gate.pid"
  if ness_pid_ours "$NESS_HOME/run/emercoind.pid"; then
    if emc_cli stop >/dev/null 2>&1; then ok "emercoind stopping (it flushes the chain state first)"
    else kill "$(cat "$NESS_HOME/run/emercoind.pid")" 2>/dev/null && ok "emercoind signalled to stop"; fi
    # wait for the flush to finish: a start right after must not meet a node that is shutting down
    local i; for i in $(seq 1 120); do ness_pid_ours "$NESS_HOME/run/emercoind.pid" || break; sleep 1; done
    if ness_pid_ours "$NESS_HOME/run/emercoind.pid"; then warn "emercoind still flushing after 120 s — wait before starting again"
    else ok "emercoind stopped"; fi
  elif port_open "$RPC_PORT"; then
    warn "an Emercoin node this script did not start answers on 127.0.0.1:$RPC_PORT — left running"
  else
    ok "Emercoin — not running"
  fi
  rm -f "$NESS_HOME/run/emercoind.pid"
}
cmd_status() {
  say "native stack ($OS/$ARCH, $NESS_HOME)"
  emc_conf_note
  if port_open "$RPC_PORT"; then
    if [ -x "$EMC_BIN/emercoin-cli$EXE" ] && h="$(emc_cli getblockcount 2>/dev/null)"; then
      ok "Emercoin Core — RPC 127.0.0.1:$RPC_PORT, block $h, $(emc_cli getnetworkinfo 2>/dev/null | grep -o '"subversion": "[^"]*"' | cut -d'"' -f4), peers $(emc_cli getconnectioncount 2>/dev/null)"
    else ok "Emercoin Core — RPC port 127.0.0.1:$RPC_PORT answering"; fi
  else bad "Emercoin Core — not running"; fi
  if ness_pid_ours "$NESS_HOME/run/chain-gate.pid"; then ok "Chain gate — 127.0.0.1:$CHAIN_GATE_PORT"; else bad "Chain gate — not running"; fi
  local st="$ENT_STATUS_DIR/status.json"
  if ness_pid_ours "$NESS_HOME/run/entropy-feed.pid" && [ -f "$st" ]; then
    ok "Entropy feeder — PID $(cat "$NESS_HOME/run/entropy-feed.pid"): $(tr -d '\n' < "$st" | cut -c1-160)"
  elif ness_pid_ours "$NESS_HOME/run/entropy-feed.pid"; then warn "Entropy feeder — running, no status yet"
  else bad "Entropy feeder — not running"; fi
  if suite_answers; then ok "NESS Suite — $(ness_suite_url)"
  elif ness_port_holder "$SUITE_PORT" >/dev/null || port_open "$SUITE_PORT"; then bad "NESS Suite — port $SUITE_PORT is held by another program"
  else bad "NESS Suite — not running"; fi
  if [ -x /usr/local/bin/privateness ]; then
    local nst; if nst="$(bash "$HUB/privateness/ness-node-setup.sh" status 2>/dev/null)"; then ok "${nst/NESS node:/NESS node —}"
    else warn "NESS node — installed, not answering on 127.0.0.1:$PRIVATENESS_PORT_RPC (./deploy-ness.sh starts it)"; fi
  else warn "NESS node — not found (./deploy-ness.sh builds and installs it)"; fi
  if [ -x /usr/local/bin/ness-link ]; then
    local lst; if lst="$(bash "$HUB/ness-link/ness-link-setup.sh" status 2>&1)"; then ok "$lst"
    else warn "${lst:-NESS link: installed, not running} (./deploy-ness.sh starts it)"; fi
  fi
  for t in skywire yggdrasil weave; do
    local name="$t" have=1 run=1
    case "$t" in
      skywire) name="Skywire"; [ -n "$(ness_skywire_bin)" ] || have=0; ness_skywire_running || run=0 ;;
      weave)   name="LBRTYnet (weave)"; ness_lbrty_installed || have=0; pgrep -x weave >/dev/null 2>&1 || run=0 ;;
      *)       command -v "$t" >/dev/null 2>&1 || have=0; pgrep -x "$t" >/dev/null 2>&1 || run=0 ;;
    esac
    if [ "$have" = 1 ]; then
      if [ "$run" = 1 ]; then ok "$name — running"; else warn "$name — installed, not running (./deploy-ness.sh starts it)"; fi
    else warn "$name — not found (./deploy-ness.sh installs it)"; fi
  done
}

RPC_PORT="$(emc_rpc_port)"

case "${1:-}" in
  install) cmd_install ;;
  start)   cmd_start ;;
  stop)    cmd_stop ;;
  status)  cmd_status ;;
  start-floor) start_floor || exit 1 ;;     # these two for ./assemble.sh, which proves what lies between
  start-suite) start_suite || exit 1 ;;
  boot)    cmd_boot ;;                      # ness-start.service, after a power cut (lib/doctor.sh)
  rpc-port) echo "$RPC_PORT" ;;
  # up: start whatever installed fine even if something else did not (Emercoin first, always)
  up)      rc=0; cmd_install || rc=1; cmd_start || rc=1; exit $rc ;;
  *) echo "usage: $0 install | start | stop | status | up"; exit 2 ;;
esac
