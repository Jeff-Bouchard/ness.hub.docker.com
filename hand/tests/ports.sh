#!/usr/bin/env bash
# Linux gives any program's outgoing connection a port between 32768 and 60999, and NESS's own ports lie there.
# When such a connection sits on one of them, NESS must still start, and must leave the other program alone. Linux only.
set -u
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; T="$(mktemp -d)"; bad=0
ck() { if [ "$2" = "$3" ]; then echo "  ok   $1"; else echo "  FAIL $1: $3"; bad=1; fi; }
. "$HUB/lib/ports.sh"; . "$HUB/lib/repair.sh"; ness_py || { echo "  FAIL no Python"; exit 1; }
cat > "$T/out.py" <<'P'
# an outgoing connection from port P: "short" is over after two seconds, "long" stays
import socket, sys, time
t = socket.socket(); t.bind(("127.0.0.1", 0)); t.listen()
c = socket.socket(); c.bind(("127.0.0.1", int(sys.argv[1]))); c.connect(t.getsockname()); a, _ = t.accept(); print("on", flush=True)
time.sleep(2 if sys.argv[2] == "short" else 200)
a.close(); time.sleep(.2)          # the other side closes first, so nothing of it stays behind
P
usable() { "$NESS_PY" -c 'import socket,sys; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", int(sys.argv[1])))' "$1" 2>/dev/null; }
free() { for p in $(seq "$1" 46699); do usable "$p" && { echo "$p"; return; }; done; }      # the check itself must not meet a port that is in use
resolve() {   # <short|long>: what NESS makes of a port with such a connection
  local d="$T/$1" p pid; mkdir -p "$d"; p="$(free "$2")"; "$NESS_PY" "$T/out.py" "$p" "$1" > "$d/on" & pid=$!
  for _ in $(seq 50); do [ -s "$d/on" ] && break; sleep .1; done
  ( HUB="$d"; COMPOSE_PROJECT_NAME=x; export DOOM_PORT="$p"; NESS_PORT_WAIT=${3:-70}; ness_port_resolve DOOM_PORT "$p" >"$d/said" 2>&1; echo "$? $(usable "$DOOM_PORT" && echo usable) $([ "$DOOM_PORT" = "$p" ] && echo same || echo another) $(kill -0 $pid 2>/dev/null && echo runs || echo over)" )
  kill $pid 2>/dev/null
}
ness_ports_load "$T" >/dev/null 2>&1
ck "a connection that ends: NESS waits and keeps its port" "0 usable same over" "$(resolve short 46672)"
ck "a connection that stays: NESS takes another port, the other program goes on" "0 usable another runs" "$(resolve long 46688 4)"
for f in docker-compose.yml privateness-hub/docker-compose.yml; do
  ck "$f: the containers' own network keeps the ports free" 1 "$(grep -c 'net.ipv4.ip_local_reserved_ports=42424,46600-46699$' "$HUB/$f")"
done
rm -rf "${T:?}"; exit $bad
