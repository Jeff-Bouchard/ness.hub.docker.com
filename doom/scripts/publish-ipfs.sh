#!/usr/bin/env bash
# publish-ipfs.sh — add the static browser client to your IPFS node and print
# the CIDs you would anchor. Prints real CIDs from your node or nothing.
#
#   ./scripts/publish-ipfs.sh            # uses the `ipfs` on PATH
#
# The live game cannot run over an IPFS gateway: the WebSocket relay stays on
# Skywire/HTTPS. IPFS mirrors the immutable client and the Freedoom data.
# The Freedoom WADs already have verified records in doom-emernvs-records.txt
# (CIDv1 of the distribution's freedoom 0.13.0 package), so they are listed
# here only to show they match.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
command -v ipfs >/dev/null || { echo "no ipfs on PATH (the hub's ipfs service, or kubo)"; exit 1; }

client="$(ipfs add -r --pin --cid-version=1 --quieter "$HERE/public")"
echo "static client  $client"

for w in freedoom1 freedoom2; do
  f="/usr/share/games/doom/$w.wad"
  [[ -r "$f" ]] || continue
  echo "$w.wad   $(ipfs add --pin --cid-version=1 --quieter "$f")"
done
