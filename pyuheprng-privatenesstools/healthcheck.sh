#!/bin/bash
# [ness-hub] healthy = the feeder wrote a status in the last 3 intervals,
# Emercoin Core answered, the suite verified seed-bound, and the seed reached the sink.
set -u
st="${ENTROPY_STATUS_DIR:-/tmp/nessentropy}/status.json"
max=$(( ${ENTROPY_INTERVAL:-10} * 3 + 5 ))
[ -f "$st" ] || { echo "no status yet"; exit 1; }
age=$(( $(date +%s) - $(stat -c %Y "$st") ))
[ "$age" -le "$max" ] || { echo "status is ${age}s old (limit ${max}s)"; exit 1; }
python3 -I - "$st" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
if not d.get("emercoin", {}).get("ok"):
    print("emercoin-core:", d.get("emercoin", {}).get("detail")); sys.exit(1)
v = d.get("verdict", {})
if not (v.get("ok") and v.get("suite_used") and v.get("level") == "seed-bound"):
    print("suite verdict not seed-bound:", v); sys.exit(1)
if not d.get("fed"):
    print("seed not fed:", d.get("sink_error")); sys.exit(1)
print("ok: height", d["emercoin"]["blockcount"], "cycle", d["cycle"])
PY
