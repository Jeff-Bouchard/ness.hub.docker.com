#!/bin/sh
# Skywire visor with its panel on port 8000. The settings (with the visor's key) are made once and kept, and
# made again with the same key when Skywire itself is newer. private.jq then says what the hub wants different.
set -eu
umask 077
D=/root/.skywire
C=$D/skywire-config.json
mkdir -p "$D"; cd "$D"
v="$(skywire --version 2>/dev/null | grep -oE 'v?[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
if [ ! -s "$C" ]; then skywire cli config gen -i -o "$C" >/dev/null
elif [ -n "$v" ] && [ "$(jq -r .version "$C")" != "v${v#v}" ]; then cp "$C" "$C.before"; skywire cli config gen -r -i -o "$C" >/dev/null; fi
[ -s "$C" ] || { echo "[skywire] no config could be made" >&2; exit 1; }
sh /ness/private.sh "$C"
jq --arg d "$D" '.launcher.bin_path = "/opt/skywire" | .local_path = $d + "/local" | .cli_addr = "localhost:3435" | .hypervisor.db_path = ($d + "/users.db") | .hypervisor.http_addr = ":8000"' "$C" > "$C.new"
mv "$C.new" "$C"
exec skywire visor -c "$C"
