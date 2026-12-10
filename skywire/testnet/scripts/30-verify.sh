#!/usr/bin/env bash
# NESS Skywire testnet — 30: verify a node against the seed, live.
# Run on a joined node:   scripts/30-verify.sh <SEED_PK>
# Run on the seed:        scripts/30-verify.sh            (service check only)
#
# Every line reports what was checked and what came back. A check that could
# not run says so; it is never counted as a pass.
set -uo pipefail
SEED_PK="${1:-}"
RPC="${SKYWIRE_RPC:-localhost:3435}"
pass=0; fail=0; skip=0
ok()   { echo "  [checked, ok]     $*"; pass=$((pass+1)); }
bad()  { echo "  [checked, FAILED] $*"; fail=$((fail+1)); }
nope() { echo "  [not checked]     $*"; skip=$((skip+1)); }

echo "== local visor"
if pk="$(skywire cli visor pk --rpc "$RPC" 2>/dev/null | grep -o '[0-9a-f]\{66\}' | head -1)" && [ -n "$pk" ]; then
  ok "visor answers on $RPC, pk $pk"
else
  bad "visor does not answer on $RPC"; echo; echo "pass=$pass fail=$fail not-checked=$skip"; exit 1
fi

out="$(skywire cli visor state --select services --json --rpc "$RPC" 2>/dev/null | tr -d ' \n')"
if echo "$out" | grep -q '"type":"dmsg-discovery"'; then
  echo "== seed: embedded services (as reported by the running visor)"
  for t in dmsg-discovery setup-node transport-setup transport-discovery route-finder service-discovery address-resolver; do
    if echo "$out" | grep -q "\"type\":\"$t\"[^}]*\"running\":true"; then ok "$t running"; else bad "$t not running"; fi
  done
fi

if [ -z "$SEED_PK" ]; then
  nope "route to seed (no SEED_PK given; pass it to test a node)"
elif [ "$SEED_PK" = "$pk" ]; then
  nope "route to seed (this IS the seed)"
else
  echo "== node -> seed"
  if skywire cli tp add -t dmsg "$SEED_PK" --rpc "$RPC" 2>&1 | grep -qi "established\|already"; then
    ok "dmsg transport to seed"
  else bad "dmsg transport to seed"; fi
  p="$(timeout 90 skywire cli visor ping "$SEED_PK" --rpc "$RPC" 2>&1)"
  if echo "$p" | grep -q "^Ping 1:"; then ok "route ping: $(echo "$p" | grep -m1 '^Route setup'); $(echo "$p" | grep -m1 '^Ping 1:')"
  else bad "route ping to seed: $(echo "$p" | tail -1)"; fi
fi

echo; echo "pass=$pass fail=$fail not-checked=$skip"
[ "$fail" -eq 0 ]
