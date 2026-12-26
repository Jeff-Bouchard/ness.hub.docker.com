#!/bin/sh
# i2pd over Yggdrasil only: no IPv4, no IPv6 of its own, so nothing leaves beside the mesh.
# First routers come over Yggdrasil too (i2pd's own list, signatures checked).
set -eu
D=/var/lib/i2p
[ -w "$D" ] || { echo "[i2p] $D belongs to another user (an older version's volume): docker volume rm privateness-network_i2p-data, then start again" >&2; exit 1; }
[ -e "$D/certificates" ] || ln -s /usr/share/i2pd/certificates "$D/certificates"
until grep -q '^02' /proc/net/if_inet6 2>/dev/null || grep -q '^03' /proc/net/if_inet6 2>/dev/null; do
  [ -n "${said:-}" ] || { echo "[i2p] waiting for the Yggdrasil address"; said=1; }
  sleep 5
done
cat > /tmp/i2pd.conf <<CONF
log = stdout
loglevel = error
ipv4 = false
ipv6 = false
[ntcp2]
enabled = false
[ssu2]
enabled = false
[meshnets]
yggdrasil = true
[reseed]
verify = true
urls =
[persist]
profiles = false
[http]
address = 0.0.0.0
port = 7657
hostname = localhost
strictheaders = true
[httpproxy]
address = 0.0.0.0
port = 4444
[socksproxy]
enabled = false
[sam]
enabled = false
CONF
exec i2pd --datadir="$D" --conf=/tmp/i2pd.conf
