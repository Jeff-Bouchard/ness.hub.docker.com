#!/usr/bin/env bash
# ness-node-setup.sh — the Privateness (NESS) blockchain node on this machine, no Docker
#
# Builds the node from github.com/ness-network/ness at a pinned commit (its vendored modules:
# nothing else is downloaded), installs /usr/local/bin/privateness and runs it as the system
# user ness-node under systemd, on the hub's 466xx ports (lib/ports.sh), API on loopback only.
#
#   ./ness-node-setup.sh build            compile into ./build (no root; needs git + Go)
#   sudo ./ness-node-setup.sh install     build + install the binary, the user and the unit
#   sudo ./ness-node-setup.sh unit        (re)write the unit from the current ports
#   sudo ./ness-node-setup.sh start       start it now and at boot
#   ./ness-node-setup.sh status           is it answering on 127.0.0.1:$PRIVATENESS_PORT_RPC
#   ./ness-node-setup.sh unit-ok          exit 0 when the installed unit matches the current ports
#
# The API carries READ, STATUS and TXN only: chain data and transaction injection. No WALLET set,
# so the node holds no wallet and no seed; wallets sign in the browser (the Skywire tab wallet).
#
# Two settings are passed as environment, not flags. The node's API and daemon import Skycoin's
# own params package (vendored), whose defaults are Skycoin's: coin hour burn factor 10 and
# 3 decimals. Privateness (fiber.toml) is 20 and 6. Without USER_BURN_FACTOR=20 and
# USER_MAX_DECIMALS=6 the node would tell wallets the wrong burn factor (verified on
# 9dd55e9: /api/v1/health says 10/3 without them, 20/6 with them).

set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HUB="$(cd "$HERE/.." && pwd)"
BUILD="$HERE/build"
SRC="$BUILD/ness"
REPO_URL=https://github.com/ness-network/ness
NESS_COMMIT=9dd55e9ee8fec7de9e195cce7d8c98fb922ae648
BIN=/usr/local/bin/privateness
UNIT=/etc/systemd/system/ness-node.service
SVC_USER=ness-node
DATA=/var/lib/ness-node        # the user's home; the chain is in $DATA/chain (the node refuses its home as data dir)

say() { printf '\033[1;36m[ness-node]\033[0m %s\n' "$*"; }
die() { printf '\033[31m[ness-node]\033[0m %s\n' "$*" >&2; exit 1; }

# shellcheck source=../lib/ports.sh
. "$HUB/lib/ports.sh"
ness_ports_load "$HUB" >/dev/null || die "lib/ports.sh refused the ports in $HUB/.env"
: "${PRIVATENESS_PORT_RPC:?}" "${PRIVATENESS_PORT_P2P:?}"

as_root() { [ "$(id -u)" = 0 ] && "$@" || sudo "$@"; }

# the exact command line the unit runs (and the docker entrypoint mirrors)
node_args() {
  local a
  a="$(printf '%s ' -data-dir="$DATA/chain" -port="$PRIVATENESS_PORT_P2P" \
    -web-interface-addr=127.0.0.1 -web-interface-port="$PRIVATENESS_PORT_RPC" \
    -enable-api-sets=READ,STATUS,TXN -enable-gui=false -launch-browser=false \
    -disable-pex -no-ping-log -log-level=warn)"
  printf '%s' "${a% }"
}

cmd_build() {
  command -v git >/dev/null 2>&1 || die "git missing"
  command -v go >/dev/null 2>&1 || die "Go missing (apt install golang-go)"
  mkdir -p "$BUILD"
  if [ ! -d "$SRC/.git" ]; then
    say "cloning $REPO_URL"
    git clone -q "$REPO_URL" "$SRC" || die "clone failed"
  fi
  git -C "$SRC" cat-file -e "$NESS_COMMIT^{commit}" 2>/dev/null || git -C "$SRC" fetch -q origin || die "fetch failed"
  git -C "$SRC" -c advice.detachedHead=false checkout -q "$NESS_COMMIT" || die "commit $NESS_COMMIT not found"
  [ "$(git -C "$SRC" rev-parse HEAD)" = "$NESS_COMMIT" ] || die "source is not at $NESS_COMMIT"
  say "building privateness at ${NESS_COMMIT:0:7} with $(go version | awk '{print $3}')"
  ( cd "$SRC" && CGO_ENABLED=0 GOFLAGS=-mod=vendor go build -trimpath -ldflags="-s -w" -o "$BUILD/privateness" ./cmd/privateness ) \
    || die "build failed"
  say "built $BUILD/privateness"
}

write_unit() {
  local t; t="$(mktemp)"
  cat > "$t" <<EOF
# written by ness.hub privateness/ness-node-setup.sh — rerun "unit" after changing ports in .env
[Unit]
Description=Privateness (NESS) blockchain node (NESS hub)
After=network-online.target
Wants=network-online.target

[Service]
User=$SVC_USER
Group=$SVC_USER
Environment=USER_BURN_FACTOR=20 USER_MAX_DECIMALS=6
ExecStart=$BIN $(node_args)
StateDirectory=ness-node
StateDirectoryMode=0700
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes

[Install]
WantedBy=multi-user.target
EOF
  as_root install -m 644 "$t" "$UNIT" && rm -f "$t"
  [ -d /run/systemd/system ] && as_root systemctl daemon-reload
  say "unit $UNIT: P2P $PRIVATENESS_PORT_P2P, API 127.0.0.1:$PRIVATENESS_PORT_RPC"
}

cmd_unit_ok() { [ -x "$BIN" ] && [ -f "$UNIT" ] && grep -qF "ExecStart=$BIN $(node_args)" "$UNIT"; }

cmd_install() {
  cmd_build
  as_root install -m 755 "$BUILD/privateness" "$BIN" || die "install failed"
  id -u "$SVC_USER" >/dev/null 2>&1 || as_root useradd --system --home-dir "$DATA" --no-create-home --shell /usr/sbin/nologin "$SVC_USER" \
    || die "could not create user $SVC_USER"
  write_unit
  say "installed $BIN (chain in $DATA/chain)"
}

cmd_start() {
  [ -f "$UNIT" ] || die "not installed: sudo $0 install"
  if [ "${NESS_IMAGE_BUILD:-0}" = 1 ]; then as_root systemctl enable ness-node; return; fi
  as_root systemctl enable --now ness-node
  local i
  for i in $(seq 1 30); do cmd_status >/dev/null 2>&1 && { cmd_status; return 0; }; sleep 1; done
  die "started, but no answer on 127.0.0.1:$PRIVATENESS_PORT_RPC after 30 s (journalctl -u ness-node)"
}

cmd_status() {
  local h
  h="$(curl -fsS -m 5 "http://127.0.0.1:$PRIVATENESS_PORT_RPC/api/v1/health" 2>/dev/null)" || { echo "NESS node: no answer on 127.0.0.1:$PRIVATENESS_PORT_RPC"; return 1; }
  python3 -c '
import json, sys
d = json.loads(sys.argv[1]); b = d["blockchain"]["head"]; u = d["user_verify_transaction"]
print("NESS node: block %d, %d peer(s), burn factor %d, %d decimals%s" % (b["seq"], d["open_connections"], u["burn_factor"], u["max_decimals"],
      "" if (u["burn_factor"], u["max_decimals"]) == (20, 6) else "  <-- not Privateness values (20, 6): USER_BURN_FACTOR/USER_MAX_DECIMALS missing"))
' "$h"
}

case "${1:-status}" in
  build) cmd_build ;;
  install) cmd_install ;;
  unit) write_unit ;;
  unit-ok) cmd_unit_ok ;;
  start) cmd_start ;;
  status) cmd_status ;;
  *) sed -n '2,15p' "$0"; exit 2 ;;
esac
