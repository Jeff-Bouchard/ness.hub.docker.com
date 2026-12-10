#!/usr/bin/env bash
# NESS Skywire testnet — 20: join THIS host to the testnet.
# Run as root on each node after 00-install.sh:
#   scripts/20-node.sh /path/to/deployment-services.json
# (the file the seed wrote to /opt/skywire/deployment-services.json)
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DEP="${1:?usage: $0 /path/to/deployment-services.json}"
[ "$(id -u)" -eq 0 ] || { echo "run as root"; exit 1; }
command -v skywire >/dev/null || { echo "run scripts/00-install.sh first"; exit 1; }
[ -s "$DEP" ] || { echo "no such file: $DEP"; exit 1; }

# seed visor pk = the deployment's dmsg server key (it runs on the visor key)
SEED_PK="$(grep -o '"static": *"[0-9a-f]\{66\}"' "$DEP" | head -1 | grep -o '[0-9a-f]\{66\}')"
[ -n "$SEED_PK" ] || { echo "cannot read the dmsg server key from $DEP"; exit 1; }
echo "joining deployment of seed $SEED_PK"

mkdir -p /opt/skywire
install -m 0644 "$DEP" /opt/skywire/deployment-services.json
[ -f /etc/skywire.conf ] && cp -a /etc/skywire.conf "/etc/skywire.conf.bak.$(date +%Y%m%d%H%M%S)"
sed "s/SEED_PK/$SEED_PK/" "$HERE/node/skywire.conf" > /etc/skywire.conf
chmod 0644 /etc/skywire.conf

# autoconfig reads SKYDEPLOY from skywire.conf, hands it to config gen and
# writes the systemd drop-in. Exporting it too guards the gen step.
SKYDEPLOY=/opt/skywire/deployment-services.json SKYENV=/etc/skywire.conf skywire autoconfig

# refuse to start a node that silently fell back to prod
if grep -q 'skycoin\.com' /opt/skywire/skywire.json; then
  echo "FAIL: generated config references prod services, not the testnet"; exit 1
fi
grep -q "$SEED_PK" /opt/skywire/skywire.json || { echo "FAIL: config does not reference the seed"; exit 1; }
grep -q 'SKYDEPLOY=/opt/skywire/deployment-services.json' /etc/systemd/system/skywire.service.d/skywire-deployment.conf \
  || { echo "FAIL: SKYDEPLOY drop-in missing"; exit 1; }

systemctl daemon-reload
systemctl enable --now skywire
echo "node joined. verify with: scripts/30-verify.sh $SEED_PK"
