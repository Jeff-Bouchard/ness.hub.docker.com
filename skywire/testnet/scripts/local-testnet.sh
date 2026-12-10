#!/usr/bin/env bash
# NESS Skywire testnet — two REAL visors on one machine over loopback.
# A seed visor running the whole deployment + one node joined to it, then a
# real dmsg transport and a real route ping between them. No root, no
# systemd, nothing written outside WORKDIR. This is the run in proof/.
#
#   scripts/local-testnet.sh [path/to/skywire] [WORKDIR]
#   scripts/local-testnet.sh stop [WORKDIR]
set -euo pipefail
if [ "${1:-}" = stop ]; then
  W="${2:-$PWD/ness-local-testnet}"
  for f in "$W"/*/visor.pid; do [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null || true; done
  echo "stopped"; exit 0
fi
B="${1:-$(command -v skywire)}"; W="${2:-$PWD/ness-local-testnet}"
[ -x "$B" ] || { echo "skywire binary not found"; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required (port rewrite)"; exit 1; }
SEEDPORT=18080   # loopback-only test port, away from a real seed's 8080
mkdir -p "$W/seed" "$W/node1"
echo "binary: $("$B" cli version 2>/dev/null | head -1)"

echo "== seed: generate (whole deployment embedded)"
( cd "$W/seed" && SKYENV= "$B" cli config gen --deployment "127.0.0.1:$SEEDPORT" -o skywire-config.json > gen.log 2>&1 ) || { cat "$W/seed/gen.log"; exit 1; }
( cd "$W/seed" || exit 1; nohup "$B" visor -c skywire-config.json > visor.log 2>&1 < /dev/null & echo $! > visor.pid )
sleep 30
"$B" cli config deployment -i "$W/seed/skywire-config.json" > "$W/deployment-services.json"
SEED_PK="$(grep -o '"static": *"[0-9a-f]\{66\}"' "$W/deployment-services.json" | head -1 | grep -o '[0-9a-f]\{66\}')"
echo "seed pk: $SEED_PK"
"$B" cli visor state --select services --json 2>/dev/null | python3 -c '
import json,sys
for s in json.load(sys.stdin)["services"]: print("  %-20s running=%s" % (s["type"], s["running"]))'

echo "== node1: generate from the seed export"
( cd "$W/node1" && SKYENV= SKYDEPLOY="$W/deployment-services.json" "$B" cli config gen -o skywire-config.json > gen.log 2>&1 ) || { cat "$W/node1/gen.log"; exit 1; }
# second visor on the same host: move its local listeners off the seed's
python3 - "$W/node1/skywire-config.json" <<'EOF'
import json,sys
p=sys.argv[1]; s=open(p).read()
for a,b in [('"localhost:3435"','"localhost:3436"'),('"127.0.0.1:8000"','"127.0.0.1:8001"'),
            ('"127.0.0.1:8010"','"127.0.0.1:8011"'),('"/tmp/pty.sock"','"/tmp/pty-node1.sock"'),
            ('":7777"','":7778"'),('"localhost:5505"','"localhost:5506"'),(': 8050',': 8060'),(': 8051',': 8061')]:
    assert s.count(a)==1, (a, s.count(a)); s=s.replace(a,b)
json.loads(s); open(p,"w").write(s)
EOF
grep -q 'skycoin\.com' "$W/node1/skywire-config.json" && { echo "FAIL: node1 fell back to prod"; exit 1; }
( cd "$W/node1" || exit 1; nohup "$B" visor -c skywire-config.json > visor.log 2>&1 < /dev/null & echo $! > visor.pid )
sleep 45
N1_PK="$(python3 -c "import json;print(json.load(open('$W/node1/skywire-config.json'))['pk'])")"
echo "node1 pk: $N1_PK"

echo "== checks"
curl -s "http://127.0.0.1:$((SEEDPORT + 10))/dmsg-discovery/entries" | grep -q "$N1_PK" \
  && echo "  [checked, ok]     node1 registered in the seed's dmsg discovery" \
  || echo "  [checked, FAILED] node1 not in the seed's dmsg discovery"
"$B" cli tp add -t dmsg "$SEED_PK" --rpc localhost:3436 2>&1 | grep -i "established" \
  && echo "  [checked, ok]     dmsg transport node1 -> seed" \
  || echo "  [checked, FAILED] dmsg transport node1 -> seed"
echo "  seed sees:"; "$B" cli tp ls 2>/dev/null | sed 's/^/    /'
timeout 90 "$B" cli visor ping "$SEED_PK" --rpc localhost:3436 2>&1 | sed 's/^/    /'
echo "stop with: $0 stop $W"
