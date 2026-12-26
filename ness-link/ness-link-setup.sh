#!/usr/bin/env bash
# ness-link-setup.sh — the NESS link on this machine, no Docker: this hub's NESS peer port, joined to
# other hubs also when both sit behind home routers, over relays that are ours.
#
# Builds ness-link (this folder: our program on the iroh library, every dependency pinned by checksum in
# Cargo.lock) with one pinned Rust, and installs /usr/local/bin/ness-link and its systemd units:
#   ness-link          the link, as the system user ness-link. It reaches the NESS peer port and nothing else.
#   ness-link-record   reads the link's two lines of dpo:PrivateNESS.Network from this machine's Emercoin
#                      node, as you (only you may read your node's password), into /var/lib/ness-link-record
#   ness-relay         only with NESS_RELAY=on: be a relay for other hubs (needs a public address)
#
#   ./ness-link-setup.sh build            compile into ./build (no root; needs cc, curl, tar with xz)
#   ./ness-link-setup.sh install          build + install the program, the user and the units
#   ./ness-link-setup.sh unit             (re)write the units from .env
#   ./ness-link-setup.sh start            (re)start what .env asks for, now and at boot
#   ./ness-link-setup.sh status           what the link is doing
#   ./ness-link-setup.sh lines            this hub's lines for dpo:PrivateNESS.Network, or for a friend's .env
#   ./ness-link-setup.sh wanted           exit 0 when this hub has a use for the link (NESS_LINK in .env)
#   ./ness-link-setup.sh remove           take it off this machine; the NESS node works on without it
#   ./ness-link-setup.sh bin-ok|unit-ok   exit 0 when the program | the units match this hub
#
# In .env:
#   NESS_LINK=auto         auto: installed once the record or .env names a relay or a hub; on; off
#   NESS_LINK_NODES=       hubs to link to besides those in the record: id, id@ip:port
#   NESS_LINK_RELAYS=      relays besides those in the record: ip:port/checksum
#   NESS_RELAY=off         on: this machine is a relay

set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HUB="$(cd "$HERE/.." && pwd)"
BUILD="$HERE/build"
BIN=/usr/local/bin/ness-link
CONF=/etc/ness-link            # "built": what $BIN was built from, and its checksum
STATE=/var/lib/ness-link       # link.key: this hub's identity on the link
RSTATE=/var/lib/ness-relay     # relay.key, relay.crt: the relay's
RECDIR=/var/lib/ness-link-record
UNITS=/etc/systemd/system
SVC_USER=ness-link
IP="$(command -v ip || echo /usr/sbin/ip)"
# Peers of the NESS node need an address that is not 127.x: this range exists on this machine only.
RANGE=198.19.66.0/24
# The Rust that builds it, the same as in the Dockerfile. sha256 of each archive, from the release's own list.
RUST_VERSION=1.100.1
RUST_DATE=2026-11-27
rust_sums() {   # rustc, cargo, rust-std
  case "$1" in
    x86_64-unknown-linux-gnu)      echo e8e8f0a79da23a7526aea34f2da59e96ea8f51e4ef5e5a3831f71f41e63a495e f0a81f7ea2e3238e85fadb3b9f5bc03111ed368697a04dd350567f6ed836d638 27c6ff8ce7d6a968dc98c74e0c214a92a1e7b61d7c2b027189040bc649a4bdc1 ;;
    aarch64-unknown-linux-gnu)     echo 1c195c642704e29d908f784e4df6b3fd90bc792f8ac8a1b222b1dfa36c8f9e40 c1996df187de68a3b637a211424ad17988c78eed483199067333081f38989ee9 0d3133492cb063e54073458f05dc59d7ec05a944f6942f47854b6aef74b6ec26 ;;
    armv7-unknown-linux-gnueabihf) echo 6a2f2b21b5c747eb4e76afdbc30a34473987877622f40205b588d0d882ebd7e9 7a069a2615a48f0dfdf402ec805294a07be2aaef13b16443af2e613bea51fda2 2b5b51b72e43eba1bcffd54e7dd1a2942309a9df41cdaa0966ed4ddafd45bdc9 ;;
    arm-unknown-linux-gnueabihf)   echo b979a676eeac33acabd960c229ba7145bf7dbfdb6079e60b4a54b17ce49feabe 24802483aeeea417067366772cde06bd97441c16e032e44e332fe5c6aedd921e e7cbc8629261e5117d395c9c7421d4b988c01786a989d1e7ca9f076c3cf55292 ;;
  esac
}

say() { printf '\033[1;36m[ness-link]\033[0m %s\n' "$*"; }
die() { printf '\033[31m[ness-link]\033[0m %s\n' "$*" >&2; exit 1; }

# shellcheck source=../lib/ports.sh
. "$HUB/lib/ports.sh"
ness_ports_load "$HUB" >/dev/null || die "lib/ports.sh refused the ports in $HUB/.env"
: "${NESS_RELAY_PORT:?}" "${NESS_LINK_PORT:?}" "${PRIVATENESS_PORT_P2P:?}" "${EMERCOIN_PORT_RPC:?}" "${CHAIN_GATE_PORT:?}"

as_root() { [ "$(id -u)" = 0 ] && "$@" || sudo "$@"; }
setting() {   # NAME default: the environment, else .env
  local v="${!1:-}"
  [ -n "$v" ] || v="$(grep -E "^$1=" "$HUB/.env" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"'\r" | sed 's/^ *//; s/ *$//')"
  printf '%s' "${v:-$2}"
}
relay_on() { [ "$(setting NESS_RELAY off)" = on ]; }
emc_dir() { echo "${EMERCOIN_DATADIR:-$HOME/.emercoin}"; }

# the record as this machine's Emercoin node has it now (native, else the hub's container): does it name relays or hubs?
record_names_any() {
  local show=(name_show dpo:PrivateNESS.Network) cli="${NESS_HOME:-$HOME/.ness}/emercoin/bin/emercoin-cli"
  { [ -x "$cli" ] && timeout 10 "$cli" -datadir="$(emc_dir)" "${show[@]}" 2>/dev/null \
    || timeout 10 docker exec emercoin-core emercoin-cli -datadir=/data -rpcport="$EMERCOIN_PORT_RPC" "${show[@]}" 2>/dev/null
  } | grep -qE 'NESS-link-(relays|nodes)='
}
cmd_wanted() {
  case "$(setting NESS_LINK auto)" in
    on) return 0 ;;
    off) return 1 ;;
  esac
  # installed stays installed: Emercoin may just not be up at this moment
  [ -x "$BIN" ] || relay_on || [ -n "$(setting NESS_LINK_NODES "")$(setting NESS_LINK_RELAYS "")" ] || record_names_any
}

rust_ok() { [ -x "$RUST/cargo" ] && [ "$("$RUST/rustc" --version 2>/dev/null | cut -d' ' -f2)" = "$RUST_VERSION" ]; }
# sets RUST: the folder with cargo and rustc. This machine's own when it is exactly RUST_VERSION.
use_rust() {
  RUST="$(dirname "$(command -v rustc 2>/dev/null || echo /nowhere/rustc)")"
  rust_ok && return 0
  RUST="$BUILD/rust/bin"
  rust_ok && return 0
  local t sums part f got i=0
  case "$(uname -m)" in
    x86_64) t=x86_64-unknown-linux-gnu ;;
    # a 64-bit kernel can run a 32-bit system (some Raspberry Pi OS): the system decides
    aarch64) if [ "$(getconf LONG_BIT)" = 64 ]; then t=aarch64-unknown-linux-gnu; else t=armv7-unknown-linux-gnueabihf; fi ;;
    armv7l) t=armv7-unknown-linux-gnueabihf ;;
    armv6l) t=arm-unknown-linux-gnueabihf ;;
    *) die "no pinned Rust for $(uname -m): install Rust $RUST_VERSION yourself" ;;
  esac
  read -ra sums <<< "$(rust_sums "$t")"
  rm -rf "${BUILD:?}/rust" "${BUILD:?}/unpack"
  mkdir -p "$BUILD/rust" "$BUILD/unpack"
  for part in rustc cargo rust-std; do
    f="$part-$RUST_VERSION-$t"
    say "fetching Rust $RUST_VERSION: $part"
    curl -fsSL --retry 3 -o "$BUILD/$part.tar.xz" "https://static.rust-lang.org/dist/$RUST_DATE/$f.tar.xz" || die "could not fetch $f"
    got="$(sha256sum "$BUILD/$part.tar.xz" | cut -d' ' -f1)"
    [ "$got" = "${sums[$i]}" ] || { rm -f "${BUILD:?}/$part.tar.xz"; die "$f does not match its pinned checksum: not used"; }
    i=$((i + 1))
    # each archive holds one folder per component, laid out like the finished toolchain
    tar -xJf "$BUILD/$part.tar.xz" -C "$BUILD/unpack" || die "could not unpack $f"
    [ "$part" = rust-std ] && part="rust-std-$t"
    tar -C "$BUILD/unpack/$f/$part" --exclude=manifest.in -cf - . | tar -C "$BUILD/rust" -xf - || die "could not unpack $f"
  done
  rm -rf "${BUILD:?}/unpack" "${BUILD:?}/rustc.tar.xz" "${BUILD:?}/cargo.tar.xz" "${BUILD:?}/rust-std.tar.xz"
  rust_ok || die "the fetched Rust does not run here"
}

cmd_build() {
  local t; for t in cc curl xz; do
    command -v "$t" >/dev/null 2>&1 || die "$t is needed (Debian, Raspberry Pi OS: sudo apt-get install gcc libc6-dev curl xz-utils)"
  done
  local mem all jobs=()
  read -r mem all <<< "$(awk '/^MemTotal/{m=$2} /^SwapTotal/{s=$2} END{print int(m/1024), int((m+s)/1024)}' /proc/meminfo)"
  # measured: 900 MB without swap is enough, with 450 MB the compiler is killed
  [ "$all" -ge 800 ] || die "building needs 800 MB of memory and swap together, this machine has $all MB: add swap, or NESS_LINK=off in .env"
  [ "$mem" -ge 3000 ] || jobs=(-j1)   # small machines: one part at a time
  use_rust
  say "building ness-link with Rust $RUST_VERSION (a few minutes; on a Raspberry Pi half an hour or more)"
  mkdir -p "$BUILD/tmp"
  ( cd "$HERE" && PATH="$RUST:$PATH" TMPDIR="$BUILD/tmp" CARGO_HOME="$BUILD/cargo" CARGO_TARGET_DIR="$BUILD/target" \
      cargo build --release --locked "${jobs[@]}" ) || die "build failed"
  install -m 755 "$BUILD/target/release/ness-link" "$BUILD/ness-link" || die "build failed"
  say "built $BUILD/ness-link"
}

# what the program is made of: a change in any of these files means a new build
sources() { (cd "$HERE" && cat Cargo.toml Cargo.lock src/*.rs | sha256sum | cut -d' ' -f1); }
stamp() { printf '%s %s %s\n' "$RUST_VERSION" "$(sources)" "$(sha256sum "$1" | cut -d' ' -f1)"; }
cmd_bin_ok() { [ -x "$BIN" ] && [ "$(cat "$CONF/built" 2>/dev/null)" = "$(stamp "$BIN")" ]; }

units() { echo ness-link ness-link-record; if relay_on; then echo ness-relay; fi; }
# $1 = unit name: its text. One function, so "unit" and "unit-ok" cannot disagree.
unit_text() {
  local harden="NoNewPrivileges=yes
ProtectSystem=strict
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_NETLINK AF_UNIX
CapabilityBoundingSet=
Restart=always
RestartSec=10"
  echo "# written by ness.hub ness-link/ness-link-setup.sh — rerun \"unit\" after changing .env"
  case "$1" in
    ness-link) cat <<EOF
[Unit]
Description=NESS link: this hub's NESS peer port, joined to other hubs (NESS hub)
After=network-online.target ness-node.service
Wants=network-online.target ness-link-record.service

[Service]
User=$SVC_USER
Group=$SVC_USER
Environment=NESS_LINK_STATE=$STATE NESS_LINK_RECORD=$RECDIR/record NESS_LINK_PORT=$NESS_LINK_PORT PRIVATENESS_PORT_P2P=$PRIVATENESS_PORT_P2P
Environment="NESS_LINK_RELAYS=$(setting NESS_LINK_RELAYS "")" "NESS_LINK_NODES=$(setting NESS_LINK_NODES "")"
# an address for each linked hub, on this machine only (+: this one line runs as root)
ExecStartPre=+$IP route replace local $RANGE dev lo
ExecStart=$BIN run
ExecStopPost=-+$IP route del local $RANGE dev lo
StateDirectory=ness-link
StateDirectoryMode=0755
ProtectHome=yes
$harden

[Install]
WantedBy=multi-user.target
EOF
      ;;
    ness-link-record) cat <<EOF
[Unit]
Description=NESS link: relays and hubs from dpo:PrivateNESS.Network, through this machine's Emercoin node (NESS hub)
After=network.target

[Service]
User=$(id -un)
Environment=NESS_LINK_RECORD=$RECDIR/record EMERCOIN_PORT_RPC=$CHAIN_GATE_PORT EMERCOIN_RPC_USER=reader EMERCOIN_RPC_PASS=none
ExecStart=$BIN record --loop
StateDirectory=ness-link-record
StateDirectoryMode=0755
ProtectHome=yes
$harden

[Install]
WantedBy=multi-user.target
EOF
      ;;
    ness-relay) cat <<EOF
[Unit]
Description=NESS relay: where hubs behind home routers meet (NESS hub)
After=network-online.target
Wants=network-online.target

[Service]
User=$SVC_USER
Group=$SVC_USER
Environment=NESS_LINK_STATE=$RSTATE NESS_RELAY_PORT=$NESS_RELAY_PORT
ExecStart=$BIN relay
StateDirectory=ness-relay
StateDirectoryMode=0700
LimitNOFILE=8192
MemoryMax=512M
ProtectHome=yes
$harden

[Install]
WantedBy=multi-user.target
EOF
      ;;
  esac
}

systemd_here() { [ -d /run/systemd/system ]; }
drop_unit() {
  [ -f "$UNITS/$1.service" ] || return 0
  if systemd_here; then as_root systemctl disable -q --now "$1" || die "could not stop $1"; fi
  as_root rm -f "${UNITS:?}/${1:?}.service" || die "could not remove $UNITS/$1.service"
}

cmd_unit() {
  local u t; t="$(mktemp)"
  for u in $(units); do
    unit_text "$u" > "$t"
    as_root install -m 644 "$t" "$UNITS/$u.service" || die "could not write $UNITS/$u.service"
  done
  rm -f "${t:?}"
  if ! relay_on && [ -f "$UNITS/ness-relay.service" ]; then
    drop_unit ness-relay; say "relay taken off (NESS_RELAY is not on); its keys stay in $RSTATE"
  fi
  if systemd_here; then as_root systemctl daemon-reload; fi
  say "units: $(units | xargs) (link UDP $NESS_LINK_PORT$(relay_on && echo ", relay TCP and UDP $NESS_RELAY_PORT"))"
}
cmd_unit_ok() {
  local u
  for u in $(units); do unit_text "$u" | cmp -s - "$UNITS/$u.service" || return 1; done
  relay_on || [ ! -f "$UNITS/ness-relay.service" ]
}

cmd_install() {
  cmd_build
  as_root install -m 755 "$BUILD/ness-link" "$BIN" || die "install failed"
  id -u "$SVC_USER" >/dev/null 2>&1 || as_root useradd --system --home-dir "$STATE" --no-create-home --shell /usr/sbin/nologin "$SVC_USER" \
    || die "could not create user $SVC_USER"
  cmd_unit
  stamp "$BIN" > "$BUILD/built" && as_root install -D -m 644 "$BUILD/built" "$CONF/built" || die "install failed"
  rm -rf "${BUILD:?}/target" "${BUILD:?}/tmp"
  say "installed $BIN"
}

cmd_start() {
  local u i
  for u in $(units); do [ -f "$UNITS/$u.service" ] || die "not installed: $0 install"; done
  if [ "${NESS_IMAGE_BUILD:-0}" = 1 ]; then for u in $(units); do as_root systemctl enable "$u" || return 1; done; return 0; fi
  for u in $(units); do
    as_root systemctl enable -q "$u" && as_root systemctl restart "$u" || die "systemd could not start $u (journalctl -u $u)"
  done
  for i in $(seq 1 20); do cmd_status >/dev/null 2>&1 && { cmd_status; return 0; }; sleep 1; done
  die "started, but the link gives no sign of life after 20 s (journalctl -u ness-link)"
}

cmd_status() {
  [ -x "$BIN" ] || { echo "NESS link: not installed"; return 1; }
  if relay_on; then
    systemctl is-active -q ness-relay 2>/dev/null || { echo "NESS relay: not running (journalctl -u ness-relay)"; return 1; }
    echo "NESS relay: running on port $NESS_RELAY_PORT"
  fi
  NESS_LINK_STATE="$STATE" "$BIN" status
}

cmd_lines() {
  [ -x "$BIN" ] || die "not installed: $0 install"
  local id rid
  # as the service's own user, so that a key made here belongs to it
  id="$(as_root runuser -u "$SVC_USER" -- env NESS_LINK_STATE="$STATE" "$BIN" id)" || die "no link key yet: $0 start"
  echo "This hub's link id. A friend's hub links to it with this line in its .env:"
  echo "  NESS_LINK_NODES=$id"
  echo "For dpo:PrivateNESS.Network (behind a home router leave out @ and what follows):"
  echo "  NESS-link-nodes=$id@<public address>:$NESS_LINK_PORT"
  relay_on || return 0
  rid="$(as_root runuser -u "$SVC_USER" -- env NESS_LINK_STATE="$RSTATE" "$BIN" relay-id)" || die "no relay certificate yet: $0 start"
  echo "  NESS-link-relays=<public address>:$NESS_RELAY_PORT/$rid"
}

cmd_remove() {
  local u; for u in ness-link ness-link-record ness-relay; do drop_unit "$u"; done
  if systemd_here; then as_root systemctl daemon-reload; fi
  as_root rm -f /usr/local/bin/ness-link /etc/ness-link/built && as_root rm -rf /var/lib/ness-link-record || die "could not remove the program"
  say "removed. This hub's link and relay keys stay in $STATE and $RSTATE; NESS_LINK=off in .env keeps it off"
}

case "${1:-status}" in
  build) cmd_build ;;
  install) cmd_install ;;
  unit) cmd_unit ;;
  start) cmd_start ;;
  status) cmd_status ;;
  lines) cmd_lines ;;
  wanted) cmd_wanted ;;
  remove) cmd_remove ;;
  bin-ok) cmd_bin_ok ;;
  unit-ok) cmd_unit_ok ;;
  *) sed -n '2,27p' "$0"; exit 2 ;;
esac
