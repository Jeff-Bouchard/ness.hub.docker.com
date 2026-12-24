#!/usr/bin/env bash
# ness-node-setup.sh — the Privateness (NESS) blockchain node on this machine, no Docker
#
# Builds unmodified Skycoin (github.com/skycoin/skycoin, branch develop) at the commit in
# SKYCOIN_COMMIT, from its vendored modules, with one pinned Go. ness.toml makes it the NESS node.
# Installs /usr/local/bin/privateness and runs it as the system user ness-node under systemd, on the
# hub's 466xx ports (lib/ports.sh), API on loopback only.
#
#   ./ness-node-setup.sh build            compile into ./build (no root; needs git, curl, python3)
#   sudo ./ness-node-setup.sh install     build + install the program, the user, ness.toml and the unit
#   sudo ./ness-node-setup.sh unit        (re)write the unit from the current ports, and ness.toml
#   sudo ./ness-node-setup.sh start       (re)start it now and at boot
#   ./ness-node-setup.sh status           is the NESS chain answering on 127.0.0.1:$PRIVATENESS_PORT_RPC
#   ./ness-node-setup.sh replay           before SKYCOIN_COMMIT moves: the whole NESS chain, checked by it
#   ./ness-node-setup.sh bin-ok           exit 0 when the installed program is the pinned commit
#   ./ness-node-setup.sh unit-ok          exit 0 when the unit and ness.toml match this hub
#
# The API carries READ, STATUS and TXN only: chain data and transaction injection. No WALLET set,
# so the node holds no wallet and no seed; wallets sign in the browser (the Skywire tab wallet).
#
# FIBER_TOML names ness.toml. With an empty FIBER_TOML the same program is a Skycoin node, so
# "status" checks the chain's public key, not only that something answers.
#
# The first start keeps a copy of a chain written by the old 0.27.1 node (chain-backup.sh).

set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HUB="$(cd "$HERE/.." && pwd)"
BUILD="$HERE/build"
SRC="$BUILD/skycoin"
REPO_URL=https://github.com/skycoin/skycoin
SKYCOIN_COMMIT="$(tr -d '[:space:]' < "$HERE/SKYCOIN_COMMIT")"
BIN=/usr/local/bin/privateness
CONF=/etc/ness-node            # ness.toml, and "built": the commit and checksum of $BIN
LIBD=/usr/local/lib/ness-node  # chain-backup.sh
UNIT=/etc/systemd/system/ness-node.service
SVC_USER=ness-node
# The Go that builds it, the same on every machine and in the Dockerfile (Skycoin needs 1.27.4 or newer;
# distributions carry older ones). Go's own module proxy; sha256 of each zip, checked against sum.golang.org.
GO_VERSION=1.27.5
go_sum() {
  case "$1" in
    amd64) echo 4759eb3a2fe575e774414e1d470f4ba6306dabcd41721064d788ef09836a1476 ;;
    arm64) echo 925e6c32e83fc4081e5728484cfb43feefb530e39d38ee355a9753dba7d0993e ;;
    arm)   echo 8e5970c73cd43987828529a8262f2aee33aa6ac9c8acdcff82bd8eb7fd0dbd51 ;;
  esac
}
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
  a="$(printf '%s ' daemon --data-dir="$DATA/chain" --port="$PRIVATENESS_PORT_P2P" \
    --web-interface-addr=127.0.0.1 --web-interface-port="$PRIVATENESS_PORT_RPC" \
    --enable-api-sets=READ,STATUS,TXN --enable-gui=false --launch-browser=false \
    --disable-pex --no-ping-log --log-level=warn)"
  printf '%s' "${a% }"
}

# the source at SKYCOIN_COMMIT, nothing else, in ./build/skycoin
use_source() {
  command -v git >/dev/null 2>&1 || die "git missing"
  mkdir -p "$BUILD"
  [ -d "$SRC/.git" ] || { git init -q "$SRC" && git -C "$SRC" remote add origin "$REPO_URL"; } || die "could not create $SRC"
  if ! git -C "$SRC" cat-file -e "$SKYCOIN_COMMIT^{commit}" 2>/dev/null; then
    say "fetching Skycoin ${SKYCOIN_COMMIT:0:9} (that commit only)"
    git -C "$SRC" fetch -q --depth 1 origin "$SKYCOIN_COMMIT" || die "could not fetch $SKYCOIN_COMMIT from $REPO_URL"
  fi
  git -C "$SRC" -c advice.detachedHead=false checkout -q -f "$SKYCOIN_COMMIT" || die "commit $SKYCOIN_COMMIT not found"
  [ "$(git -C "$SRC" rev-parse HEAD)" = "$SKYCOIN_COMMIT" ] || die "source is not at $SKYCOIN_COMMIT"
}
# GOTMPDIR: /tmp is memory on some systems. Under 1.2 GB (Pi Zero 2, Pi 3): one package at a time and a tight
# compiler heap, slower but it fits in 450 MB, where the usual settings are killed. Same program either way.
gobuild() { local slim=() gc=100
  [ "$(awk '/^MemTotal/{print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 9999)" -ge 1200 ] || { slim=(-p 1); gc=25; }
  ( cd "$SRC" && mkdir -p "$BUILD/tmp" && GOGC=$gc CGO_ENABLED=0 GOTMPDIR="$BUILD/tmp" GOTOOLCHAIN=local GOFLAGS=-mod=vendor GOPATH="$BUILD/gopath" GOCACHE="$BUILD/gocache" "$GO" build "${slim[@]}" -trimpath "$@" ); }

# sets GO: this machine's go when it is exactly GO_VERSION, else the pinned one, downloaded into ./build
use_go() {
  GO=go; [ "$(GOTOOLCHAIN=local go env GOVERSION 2>/dev/null)" = "go$GO_VERSION" ] && return 0
  local arch zip d
  arch="$(dpkg --print-architecture 2>/dev/null || uname -m)"
  case "$arch" in amd64|x86_64) arch=amd64 ;; arm64|aarch64) arch=arm64 ;; arm*) arch=arm ;; *) die "no pinned Go for $arch: install Go $GO_VERSION yourself" ;; esac
  d="$BUILD/golang.org/toolchain@v0.0.1-go$GO_VERSION.linux-$arch"; GO="$d/bin/go"
  [ "$("$GO" env GOVERSION 2>/dev/null)" = "go$GO_VERSION" ] && return 0
  command -v curl >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1 || die "curl and python3 are needed to fetch Go $GO_VERSION"
  zip="$BUILD/go.zip"
  say "fetching Go $GO_VERSION ($arch)"
  curl -fsSL --retry 3 -o "$zip" "https://proxy.golang.org/golang.org/toolchain/@v/v0.0.1-go$GO_VERSION.linux-$arch.zip" || die "could not fetch Go $GO_VERSION"
  [ "$(sha256sum "$zip" | cut -d' ' -f1)" = "$(go_sum "$arch")" ] || { rm -f "$zip"; die "the Go download does not match its pinned checksum: not used"; }
  rm -rf "$BUILD/golang.org"
  python3 -m zipfile -e "$zip" "$BUILD" && rm -f "$zip" || die "could not unpack Go"
  chmod -R u+x "$d/bin" "$d/pkg/tool" || die "could not unpack Go"   # a zip drops the exec bits
  [ "$("$GO" env GOVERSION 2>/dev/null)" = "go$GO_VERSION" ] || die "the fetched Go does not run here"
}

cmd_build() {
  use_source
  use_go
  # the release the source itself names: one commit has no tags for Go to read it from
  local v; v="$(sed -n 's/^const ReleaseFallback = "\(.*\)"$/\1/p' "$SRC/src/util/buildinfo/buildinfo.go")"
  [ -n "$v" ] || die "no release number in the Skycoin source"
  say "building Skycoin $v at ${SKYCOIN_COMMIT:0:9} with Go $GO_VERSION (a few minutes, longer on a Pi)"
  gobuild -ldflags="-s -w -X github.com/skycoin/skycoin/cmd/skycoin/commands.Version=$v" -o "$BUILD/privateness" . || die "build failed"
  # the two commands the hub uses must be there (./cmd/skycoin, for one, builds a node without them)
  local h; h="$("$BUILD/privateness" --help 2>&1)"
  grep -qE '^ *daemon ' <<<"$h" && grep -qE '^ *cli ' <<<"$h" || die "this Skycoin has no 'daemon' or 'cli' command"
  say "built $BUILD/privateness"
}

# the test program is compiled into the unmodified source through an overlay: nothing is written there
cmd_replay() {
  local node="${NESS_REPLAY_NODE:-https://ness.magnetosphere.net}"
  use_source
  use_go
  printf '{"Replace":{"%s/cmd/nessreplay/main.go":"%s/replay/main.go"}}\n' "$SRC" "$HERE" > "$BUILD/overlay.json"
  gobuild -overlay "$BUILD/overlay.json" -o "$BUILD/nessreplay" ./cmd/nessreplay || die "build failed"
  say "replaying the NESS chain of $node on Skycoin ${SKYCOIN_COMMIT:0:9}"
  "$BUILD/nessreplay" "$HERE/ness.toml" "$node"
}

write_unit() {
  as_root install -d -m 755 "$CONF" "$LIBD" && as_root install -m 644 "$HERE/ness.toml" "$CONF/ness.toml" \
    && as_root install -m 755 "$HERE/chain-backup.sh" "$LIBD/chain-backup.sh" || die "could not install $CONF and $LIBD"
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
Environment=FIBER_TOML=$CONF/ness.toml
ExecStartPre=$LIBD/chain-backup.sh $DATA/chain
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

# the checksum too: an older hub replaces $BIN without knowing about this note
stamp() { printf '%s %s\n' "$SKYCOIN_COMMIT" "$(sha256sum "$1" | cut -d' ' -f1)"; }
cmd_bin_ok() { [ -x "$BIN" ] && [ "$(cat "$CONF/built" 2>/dev/null)" = "$(stamp "$BIN")" ]; }
cmd_unit_ok() {
  [ -x "$BIN" ] && [ -f "$UNIT" ] && grep -qxF "ExecStart=$BIN $(node_args)" "$UNIT" && grep -qxF "Environment=FIBER_TOML=$CONF/ness.toml" "$UNIT" \
    && cmp -s "$HERE/ness.toml" "$CONF/ness.toml" && cmp -s "$HERE/chain-backup.sh" "$LIBD/chain-backup.sh"
}

cmd_install() {
  cmd_build
  as_root install -m 755 "$BUILD/privateness" "$BIN" || die "install failed"
  id -u "$SVC_USER" >/dev/null 2>&1 || as_root useradd --system --home-dir "$DATA" --no-create-home --shell /usr/sbin/nologin "$SVC_USER" \
    || die "could not create user $SVC_USER"
  write_unit
  stamp "$BIN" > "$BUILD/built" && as_root install -m 644 "$BUILD/built" "$CONF/built" || die "install failed"
  rm -rf "$BUILD/gocache"
  say "installed $BIN (chain in $DATA/chain)"
}

cmd_start() {
  [ -f "$UNIT" ] || die "not installed: sudo $0 install"
  if [ "${NESS_IMAGE_BUILD:-0}" = 1 ]; then as_root systemctl enable ness-node; return; fi
  as_root systemctl enable ness-node >/dev/null 2>&1 && as_root systemctl restart ness-node || die "systemd could not start ness-node (journalctl -u ness-node)"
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
key = d.get("blockchain_pubkey")
if key is None: print("NESS node: block %d, still the old 0.27.1 node (./deploy-ness.sh moves it to Skycoin develop)" % b["seq"]); sys.exit(1)
if key != sys.argv[2]: print("NOT the NESS chain on this port: its public key is %s (ness.toml not read?)" % key); sys.exit(1)
rules = (u["burn_factor"], u["max_decimals"])
print("NESS node %s: block %d, %d peer(s), burn factor %d, %d decimals%s" % ((d["version"]["version"], b["seq"], d["open_connections"]) + rules
      + ("" if rules == (20, 6) else "  <-- not Privateness values (20, 6): ness.toml not read?",)))
sys.exit(rules != (20, 6))
' "$h" "$(sed -n 's/^blockchain_pubkey_str = "\(.*\)"$/\1/p' "$HERE/ness.toml")"
}

case "${1:-status}" in
  build) cmd_build ;;
  install) cmd_install ;;
  unit) write_unit ;;
  replay) cmd_replay ;;
  bin-ok) cmd_bin_ok ;;
  unit-ok) cmd_unit_ok ;;
  start) cmd_start ;;
  status) cmd_status ;;
  *) sed -n '2,19p' "$0"; exit 2 ;;
esac
