#!/usr/bin/env bash
# NESS Skywire testnet — 00: build and install the pinned upstream Skywire.
# Run as root on EVERY host (seed and nodes). Idempotent.
#
# Builds github.com/skycoin/skywire at the exact commit this package was
# tested with, from the classic GOPATH checkout location, and installs:
#   /usr/bin/skywire                      (single binary: visor + cli + autoconfig)
#   /etc/systemd/system/skywire.service   (upstream init/skywire.service, unmodified)
#   /opt/skywire/                         (package-mode config dir that autoconfig expects)
set -euo pipefail

SKYWIRE_COMMIT="${SKYWIRE_COMMIT:-b6e3b2a45950002a8ace524efa9c0218360a05ee}"   # v1.3.108-0, tested
GO_MIN="1.27.3"
SRC="${SKYWIRE_SRC:-$HOME/go/src/github.com/skycoin/skywire}"

[ "$(id -u)" -eq 0 ] || { echo "run as root"; exit 1; }
command -v git >/dev/null || { echo "git is required"; exit 1; }
command -v go  >/dev/null || { echo "Go >= $GO_MIN is required (https://go.dev/dl/)"; exit 1; }

have="$(go env GOVERSION | sed 's/^go//')"
if [ "$(printf '%s\n%s\n' "$GO_MIN" "$have" | sort -V | head -1)" != "$GO_MIN" ]; then
  echo "Go $have is too old; upstream go.mod requires $GO_MIN"; exit 1
fi

if [ ! -d "$SRC/.git" ]; then
  mkdir -p "$(dirname "$SRC")"
  git clone https://github.com/skycoin/skywire "$SRC"
fi
git -C "$SRC" fetch --quiet origin
git -C "$SRC" checkout --quiet "$SKYWIRE_COMMIT"
echo "skywire source: $SRC @ $(git -C "$SRC" rev-parse --short HEAD)"

( cd "$SRC" && CGO_ENABLED=0 go build -mod=vendor -tags "withoutsystray withoutgotop" -o build/skywire . )
install -m 0755 "$SRC/build/skywire" /usr/bin/skywire
install -m 0644 "$SRC/init/skywire.service" /etc/systemd/system/skywire.service
mkdir -p /opt/skywire
systemctl daemon-reload

/usr/bin/skywire cli version | head -2
echo "installed. next: scripts/10-seed.sh on the seed, scripts/20-node.sh on each node."
