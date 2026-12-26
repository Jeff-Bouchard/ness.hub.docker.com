#!/usr/bin/env bash
# Every file command against a real NessNode on this machine: private Emercoin chain, throwaway keys,
# nothing outside is asked except to fetch the two programs. About a minute.
# Needs: emercoind and emercoin-cli (EMERCOIN_BIN=<folder>), php with sodium, composer, git, and
# PY=<python with PrivatenessTools' requirements> (default: the native hub's own).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-${NESS_HOME:-$HOME/.ness}/entropy/venv/bin/python}"
EMERCOIN_BIN="${EMERCOIN_BIN:-${NESS_HOME:-$HOME/.ness}/emercoin/bin}"
for t in "$PY" "$EMERCOIN_BIN/emercoind" php composer git; do command -v "$t" >/dev/null || { echo "NOT RUN: $t is missing" >&2; exit 125; }; done
W="$(mktemp -d)"; pids=()
trap 'kill "${pids[@]}" 2>/dev/null || true; wait 2>/dev/null || true; rm -rf "${W:?}"' EXIT
export HOME="$W/home" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$HERE" no_proxy=127.0.0.1 NO_PROXY=127.0.0.1
mkdir -p "$HOME" "$W/chain" "$W/nh/storage" "$W/nh/data" "$W/nh/log"
get() { git init -q "$W/$1"; git -C "$W/$1" fetch -q --depth 1 "https://github.com/$2" "$3"; git -C "$W/$1" checkout -q FETCH_HEAD; }
CORE=47811 WALLET=47812 NODE=47813 GATE=47814
get tools Jeff-Bouchard/PrivatenessTools 66ded9e3069fdeb7824ecfe27ae97b68b177aa64
git -C "$W/tools" apply "$HERE/privatenesstools-entropy.patch" && git -C "$W/tools" apply "$HERE/privatenesstools-files.patch"
get node Jeff-Bouchard/NessNode b60e43cfca4e29c637c4b366e5fc53da2c49db74
git -C "$W/node" apply "$HERE/nessnode.patch"
for s in node files prng; do composer install -q --no-interaction --no-dev -d "$W/node/services/$s" & done; wait

"$EMERCOIN_BIN/emercoind" -regtest -datadir="$W/chain" -rpcport=$CORE -rpcuser=u -rpcpassword=p -listen=0 -printtoconsole=0 & pids+=($!)
cli() { "$EMERCOIN_BIN/emercoin-cli" -regtest -datadir="$W/chain" -rpcport=$CORE -rpcuser=u -rpcpassword=p "$@"; }
for _ in $(seq 60); do cli getblockcount >/dev/null 2>&1 && break; sleep 0.5; done
EMERCOIN_PORT_RPC=$CORE EMERCOIN_RPC_USER=u EMERCOIN_RPC_PASS=p CHAIN_GATE_PORT=$GATE python3 -I "$HERE/../chain-gate/gate.py" & pids+=($!)
export CHAIN_GATE_PORT=$GATE
python3 -I - $WALLET <<'PY' & pids+=($!)
import http.server, itertools, json, sys     # stands in for the NESS wallet calls the node makes
n = itertools.count(1)
class H(http.server.BaseHTTPRequestHandler):
    def out(s, d): b = json.dumps(d).encode(); s.send_response(200); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s): s.out({"csrf_token": "t"} if "csrf" in s.path else {"confirmed": {"coins": 5000000, "hours": 100000}, "predicted": {}})
    def do_POST(s): s.rfile.read(int(s.headers.get("Content-Length", 0))); s.out({"addresses": ["TESTADDR%d" % next(n)]})
    def log_message(s, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
PY
cat > "$W/router.php" <<'PHP'
<?php $_GET['path'] = rawurldecode(ltrim(explode('?', $_SERVER['REQUEST_URI'])[0], '/')); chdir(__DIR__ . '/node/web'); require __DIR__ . '/node/web/index.php';
PHP
cd "$W/tools"
t() { "$PY" -W ignore "$@"; }
t keygen.py user tester 2 >/dev/null; t keygen.py node "http://127.0.0.1:$NODE" 10 tester files inet 2 >/dev/null
to="$(cli getnewaddress)"; cli generatetoaddress 40 "$to" >/dev/null
nn="$(t key.py nvs node.key.json | grep worm:)"
cli name_new "$(t user.py nvs)" "$(t user.py worm)" 100 >/dev/null; cli name_new "$nn" "$(t key.py worm node.key.json)" 100 >/dev/null
cli generatetoaddress 3 "$to" >/dev/null
python3 -I - "$W" $CORE $WALLET <<'PY'
import json, secrets, sys
w, core, wallet = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
n = json.load(open(w + "/tools/node.key.json"))
put = lambda f, x: json.dump(x, open(f"{w}/nh/{f}", "w"))
put("emer.json", dict(host="127.0.0.1", port=core, user="u", password="p"))
put("ness.json", dict(host="127.0.0.1", port=wallet, password="x", wallet_id="w.wlt"))
put("node.json", {**{k: n[k] for k in ("services", "master-user", "nonce", "tariff", "url", "network")}, **n["keys"], "delta": "4", "period": "24", "slots": 10})
put("files.json", dict(dir="storage", quota=1 << 30, salt=secrets.token_urlsafe(32)))
open(w + "/node/homedir", "w").write(w + "/nh")
PY
mkdir -p "$W/node/services/files/storage"
( cd "$W" && PHP_CLI_SERVER_WORKERS=4 exec php -d error_log="$W/php.log" -S 127.0.0.1:$NODE router.php >/dev/null 2>&1 ) & pids+=($!)
sleep 1
t nodes-update.py >/dev/null; t node.py sel "http://127.0.0.1:$NODE" >/dev/null; t keygen.py backup 2 >/dev/null
"$PY" -W ignore "$HERE/tests/files_test.py" "$W/tools" "$W/node/services/files/storage"
