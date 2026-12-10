#!/usr/bin/env bash
# Runs both doors of the arena and stops the container if either one dies,
# so `docker compose` restarts it instead of leaving half a service up.
#
#   chocolate-server  native clients, UDP $DOOM_UDP_PORT.
#                     -privateserver: never register with the public
#                     Chocolate Doom master server. Discovery is EmerDNS
#                     (the _doom._skywire SRV record), not a third party.
#   doom-relay        browser lobby + WebSocket relay on $HOST:$PORT

set -u

/usr/games/chocolate-server -privateserver -port "${DOOM_UDP_PORT:-2342}" &
srv=$!
/usr/local/bin/doom-relay &
rel=$!

stop() { kill -TERM "$srv" "$rel" 2>/dev/null; }
trap stop TERM INT

wait -n "$srv" "$rel"
code=$?
stop
wait
exit "$code"
