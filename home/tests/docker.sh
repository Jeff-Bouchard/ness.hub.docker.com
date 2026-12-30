#!/usr/bin/env bash
# The door where the hub runs in Docker: the node's ports are open only inside the hub's network, so the guest is
# asked in there. A pretend node stands in for the hub. Stops if a container of a real hub is here.
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
! docker inspect lbrtynet >/dev/null 2>&1 || { echo "a container named lbrtynet is here already: not touched"; exit 1; }
BAD=0; ok() { if [ "$1" = "$2" ]; then echo "ok   $3"; else echo "BAD  $3 (it said: $1)"; BAD=1; fi; }
W="$(mktemp -d)"; mkdir -p "$W/me/.ness" "$W/hub"; cp -r home "$W/hub/"
trap 'docker rm -f "${ID:-none}" >/dev/null 2>&1; rm -rf "${W:?}"' EXIT
docker image inspect nessnetwork/chain-gate >/dev/null 2>&1 || docker build -q -t nessnetwork/chain-gate chain-gate >/dev/null || exit 1
cat > "$W/node.py" <<'P'
import http.server, json, time, threading
P = "02933015bd2fa1e0a885c05fb08eb7c647bf8c3188ed5120b51d0d09ccaf525036"; V = {"burn_factor": 20, "max_decimals": 6}
A = {"getblockchaininfo": {"chain": "main", "blocks": 7, "headers": 7, "bestblockhash": "aa", "initialblockdownload": False}, "getconnectioncount": 8,
     "name_show": {"name": "dpo:PrivateNESS.Network", "address": "EZPK72zGzbAdzBGuHjx2kyw9oZm8f7us3M", "expires_in": 9}}
class N(http.server.BaseHTTPRequestHandler):
    def say(self, x):
        b = json.dumps(x).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["method"]
        self.say({"result": {"time": int(time.time())} if m == "getblockheader" else A[m]})
    def do_GET(self): self.say({"blockchain_pubkey": P, "open_connections": 2, "user_verify_transaction": V, "unconfirmed_verify_transaction": V})
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 46663), N).serve_forever).start()
http.server.ThreadingHTTPServer(("127.0.0.1", 46660), N).serve_forever()
P
ID="$(docker run -d --name lbrtynet --entrypoint python nessnetwork/chain-gate -c "$(cat "$W/node.py")")" || exit 1
door() { HOME="$W/me" bash "$W/hub/home/door.sh" "$@" < /dev/null; }
ok "$(door ness)" no "shut: no"
door | grep -q "The door is shut" && ok 1 1 "the list says that it is shut"
(cd "$W/hub/home" && for f in guest.py questions prints; do sha256sum < "$f" | cut -c1-64; done | sha256sum | cut -c1-64) > "$W/me/.ness/home.pin"
for i in $(seq 1 20); do docker exec "$ID" python -c 'import socket; socket.create_connection(("127.0.0.1", 46660), 1)' 2>/dev/null && break; sleep .5; done
for q in emercoin record ness; do ok "$(door $q)" yes "open, asked inside the hub's network: $q is yes"; done
docker stop -t 1 "$ID" >/dev/null; ok "$(door ness)" no "the hub is stopped: no"
[ -z "$(docker ps -aq --filter ancestor=nessnetwork/chain-gate | grep -v "^${ID:0:12}")" ]; ok $? 0 "no container of the guest is left"
exit $BAD
