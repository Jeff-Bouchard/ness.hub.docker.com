#!/bin/sh
# chain-backup.sh DIR — keep a copy of the chain the old node wrote, before the new one opens it
#
# Skycoin develop opens a 0.27.1 chain in place, but the old node then refuses it. So the first start
# copies DIR/data.db to DIR/data.db.before-develop, once. Run before every start (systemd
# ExecStartPre, docker entrypoint). To go back: stop the node, put the copy back as data.db, delete
# DIR/.skycoin-develop, and run the old hub.
set -eu
dir="${1:?chain directory}"
db="$dir/data.db" bak="$dir/data.db.before-develop" mark="$dir/.skycoin-develop"

[ -e "$mark" ] && exit 0
mkdir -p "$dir"
if [ -s "$db" ] && [ ! -e "$bak" ]; then
  if ! { cp -p "$db" "$bak.tmp" && sync && mv "$bak.tmp" "$bak"; }; then
    rm -f "$bak.tmp"
    echo "NESS node: could not copy $db to $bak (disk full?): not started, the old chain is untouched" >&2
    exit 1
  fi
  echo "NESS node: the chain of the old node is kept in $bak"
fi
: > "$mark"
