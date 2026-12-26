#!/bin/sh
# Skywire visor with its panel on port 8000. The config (with the visor's key) is made once and kept;
# what may differ from Skywire's own defaults is set again at every start:
#   Skywire's directory is asked over its own sealed connections (-d), never over plain http,
#   nobody gets this machine's survey or a remote terminal, the panel asks for a password,
#   transport records stay in memory, no program starts by itself, STUN servers come from Emercoin's list
set -eu
umask 077
D=/root/.skywire
C=$D/skywire-config.json
mkdir -p "$D"; cd "$D"
[ -s "$C" ] || skywire cli config gen -w -i -e -y -d --nofetch --noproxyserver -o "$C" >/dev/null
[ -s "$C" ] || { echo "[skywire] no config could be made" >&2; exit 1; }
stun="$(sed -n 's/^\([A-Za-z0-9.-]*\) \([0-9]*\)$/\1:\2/p' /stun-emercoin.txt | shuf -n 4 | jq -Rn '[inputs]')"
jq --argjson stun "$stun" --arg d "$D" '
  .survey_whitelist = [] | del(.dmsgpty) | .transport.log_store = {type: "memory"} | .stun_servers = $stun |
  .transport.public_autoconnect = false | .is_public = false | .launcher.display_node_ip = false |
  .launcher.bin_path = "/opt/skywire" | .launcher.apps |= map(.auto_start = false) | .cli_addr = "localhost:3435" |
  if .hypervisor then .hypervisor.enable_auth = true | .hypervisor.db_path = ($d + "/users.db") | .hypervisor.http_addr = ":8000" else . end
' "$C" > "$C.new"
mv "$C.new" "$C"
exec skywire visor -c "$C"
