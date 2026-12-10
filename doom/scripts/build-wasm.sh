#!/usr/bin/env bash
# build-wasm.sh — rebuild public/websockets-doom.{js,wasm} from source.
#
# Source:  https://github.com/cloudflare/doom-wasm (Chocolate Doom + WebSocket
#          net driver, GPL-2.0-or-later). Pin a commit with DOOM_WASM_REF.
# Needs:   git, emcc (Emscripten), autoconf, automake, make.
#          Emscripten's USE_SDL=2 ports are fetched from GitHub on first build.
#
#   ./scripts/build-wasm.sh                # cloudflare/doom-wasm master
#   DOOM_WASM_REF=65e0d3a ./scripts/build-wasm.sh
#
# Bash, Git Bash OK for the git part; the build itself wants Linux or WSL.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REF="${DOOM_WASM_REF:-65e0d3ae2ffa604155eebd96ed40da6567bd08f4}"   # same commit as ~/ness-doom-wasm/doom-wasm

for t in git emcc emconfigure emmake autoreconf make; do
  command -v "$t" >/dev/null || { echo "missing: $t (install Emscripten, autoconf, automake, make)"; exit 1; }
done

work="$(mktemp -d "${TMPDIR:-/tmp}/doom-wasm.XXXXXX")"
trap 'rm -rf -- "$work"' EXIT

git clone --quiet https://github.com/cloudflare/doom-wasm "$work/doom-wasm"
git -C "$work/doom-wasm" checkout --quiet "$REF"
echo "building cloudflare/doom-wasm @ $(git -C "$work/doom-wasm" rev-parse HEAD)"

( cd "$work/doom-wasm" && ./scripts/build.sh )

for f in websockets-doom.js websockets-doom.wasm; do
  test -s "$work/doom-wasm/src/$f" || { echo "build produced no $f"; exit 1; }
  cp "$work/doom-wasm/src/$f" "$HERE/public/$f"
  echo "updated public/$f  sha256 $(sha256sum "$HERE/public/$f" | cut -d' ' -f1)"
done
