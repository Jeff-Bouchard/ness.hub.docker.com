#!/bin/sh
# The link in the hub's shared network. As root only for one line: the NESS node refuses peers from 127.x,
# so each linked hub gets an address of its own in a range that exists in this network only.
set -e
ip route replace local 198.19.66.0/24 dev lo
exec setpriv --reuid=1000 --regid=1000 --clear-groups --inh-caps=-all --bounding-set=-all ness-link "$@"
