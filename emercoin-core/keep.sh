#!/bin/sh
# What a power cut does to Emercoin, and what is done about it. Emercoin writes its list of blocks to the disk
# once an hour and its full state once a day. When the power goes in between:
#  - its list of names is ahead of its blocks, and points at places on the disk where other blocks go when the last
#    ones are read again. Such a name cannot be read, or keeps an old value for good. So after a hard stop that list
#    is removed; Emercoin then makes it anew from its own blocks. Nothing else is touched, never the wallet
#  - what it read since then is read again, at worst the whole chain. So it is told to write what it has:
#    every ten minutes while it reads the chain, then every hour
#   keep.sh names <data folder>                            before a start: was the last stop a hard one?
#   keep.sh write <number file> <emercoin-cli ...>         goes on for as long as the number in that file is the same
#   keep.sh run [options for emercoind]                    the container's start: both, then Emercoin
set -u

runs() {   # is number $1 an Emercoin?
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) MSYS_NO_PATHCONV=1 tasklist /NH /FI "PID eq $1" 2>/dev/null | grep -qi '^emercoin' ;;
    *) if [ -r "/proc/$1/cmdline" ]; then tr '\0' '\n' < "/proc/$1/cmdline"; else ps -p "$1" -o comm=; fi 2>/dev/null | head -n 1 | grep -qE '(^|/)emercoin(d|-qt)$' ;;
  esac
}
names() {
  # Emercoin removes its number file last of all, when everything is on the disk
  for f in "$1/emercoin.pid" "$1/testnet/emercoin.pid" "$1/regtest/emercoin.pid"; do
    [ -e "$f" ] || continue
    n="$(tr -dc 0-9 < "$f")"
    if [ -n "$n" ] && [ "$n" != $$ ] && runs "$n"; then continue; fi
    [ -d "${f%/*}/indexes/nameindexV3" ] || continue
    rm -rf "${f%/*}/indexes/nameindexV3" "${f%/*}/indexes/nameaddressV3" || return 1
    echo "Emercoin was cut off last time: it makes its list of names anew from its blocks"
  done
}
write() {
  f="$1"; shift; mine="$(cat "$f" 2>/dev/null)"; every="${EMERCOIN_WRITE_EVERY:-600}"; i=0
  while sleep "$every"; do
    [ "$(cat "$f" 2>/dev/null)" = "$mine" ] || return 0
    case "$("$@" getblockchaininfo 2>/dev/null)" in
      *'"initialblockdownload": true'*) i=6 ;;
      *'"blocks"'*) i=$((i + 1)) ;;
      *) continue ;;                                      # it does not answer yet
    esac
    [ "$i" -lt 6 ] || { "$@" gettxoutsetinfo >/dev/null 2>&1; sync; i=0; }      # it counts the coins, and writes everything before that
  done
}

what="${1:-}"; [ $# = 0 ] || shift
case "$what" in
  names) names "$1" ;;
  write) write "$@" ;;
  run) names /data
       set -- -datadir=/data "$@"; to=""
       for a; do case "$a" in -regtest|-testnet|-rpcport=*|-rpccookiefile=*) to="$to $a" ;; esac; done
       # it has no number of its own to watch: it ends with the container
       ( sleep 5; write /dev/null emercoin-cli -datadir=/data $to ) </dev/null >/dev/null 2>&1 &
       exec emercoind "$@" ;;
  *) echo "keep.sh names | write | run" >&2; exit 2 ;;
esac
