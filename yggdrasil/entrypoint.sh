#!/bin/sh
# Yggdrasil for the hub's shared network. Everybody on the mesh could reach every port that listens here,
# so the wall goes up first: without it, Yggdrasil does not start.
#   YGGDRASIL_PEERS       where to join: tls://host:port, several with commas
#   YGGDRASIL_OPEN_PORTS  TCP ports the mesh may reach here, with commas. Empty: none
#   YGGDRASIL_IF          name of the interface (ygg0); none: carry traffic for others, take part in nothing
set -eu
C=/etc/yggdrasil/yggdrasil.conf
IF="${YGGDRASIL_IF:-ygg0}"
if [ "$IF" != none ]; then
  [ -d /proc/sys/net/ipv6 ] || { echo "[yggdrasil] this machine has no IPv6, Yggdrasil needs it" >&2; exit 1; }
  ip6tables -N NESS-YGG 2>/dev/null || ip6tables -F NESS-YGG
  ip6tables -A NESS-YGG -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  ip6tables -A NESS-YGG -p icmpv6 -j ACCEPT
  for p in $(printf '%s' "${YGGDRASIL_OPEN_PORTS:-}" | tr ',' ' '); do ip6tables -A NESS-YGG -p tcp --dport "$p" -j ACCEPT; done
  ip6tables -A NESS-YGG -j DROP
  ip6tables -C INPUT -i "$IF" -j NESS-YGG 2>/dev/null || ip6tables -I INPUT -i "$IF" -j NESS-YGG
  ip6tables -C FORWARD -i "$IF" -j DROP 2>/dev/null || ip6tables -I FORWARD -i "$IF" -j DROP
fi
umask 077
[ -s "$C" ] || yggdrasil -genconf -json > "$C.new"
[ -s "$C" ] || mv "$C.new" "$C"          # the key in it is this hub's address on the mesh
yggdrasil -useconffile "$C" -normaliseconf -json | jq --arg peers "${YGGDRASIL_PEERS:-}" --arg if "$IF" '
  .Peers = ($peers | split(",") | map(gsub("\\s"; "")) | map(select(. != ""))) | .IfName = $if |
  .Listen = ["tls://0.0.0.0:9001"] | .MulticastInterfaces = [] | .NodeInfoPrivacy = true | .NodeInfo = {} |
  .AdminListen = "unix:///run/yggdrasil.sock"' > /run/yggdrasil.conf
[ -n "${YGGDRASIL_PEERS:-}" ] || echo "[yggdrasil] no way in yet: set YGGDRASIL_PEERS in .env"
exec yggdrasil -useconffile /run/yggdrasil.conf
