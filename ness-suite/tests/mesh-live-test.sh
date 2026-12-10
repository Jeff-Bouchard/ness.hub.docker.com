#!/usr/bin/env bash
# ness-suite/tests/mesh-live-test.sh — checks the Skywire mesh access rules (mesh.py) against a RUNNING
# NESS Suite, over real HTTP: owner pairing, guest invites, single-use codes, revocation, and that no
# Host, X-Forwarded-For or forged key header ever passes for "this machine".
#   SUITE_MESH_PORT=46603 MESH_STATE_PATH=/tmp/mesh_peers.json python3 app.py &   # then:
#   bash tests/mesh-live-test.sh [main-url] [mesh-url] [state-file]
# On the mesh port this script sends X-Skywire-Remote-PK itself: that is what the visor adds with
# skynet --inject-pk, so this tests the suite's side of that contract, not the Skynet hop.
# The keys below are fixed test values, not anyone's key. It adds and revokes peers: use a scratch state.
set -u
M="${1:-http://127.0.0.1:46601}" S="${2:-http://127.0.0.1:46603}" STATE="${3:-/tmp/mesh_peers.json}"
A=02$(printf 'a%.0s' $(seq 64)) B=03$(printf 'b%.0s' $(seq 64)) C=02$(printf 'c%.0s' $(seq 64))
NODE=0281a102c82820e811368c8d028cf11b1a985043b726b1bcdb8fce89b27384b2cb; H="aka2cawifaqoqejwrsgqfdhrdmnjqucdw4tldpg3r7hitmttqszmw.skynet:46603"
probes() { curl -s "$@" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("probes"))'; }
n=0; pass=0; t() { n=$((n+1)); if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "ok   $1"; else echo "FAIL $1: got [$2] want [$3]"; fi; }

t "main port, this machine: statuses"                 "$(probes $M/api/console/status)" True
t "mesh port, no injected key: refused"               "$(curl -s -o /dev/null -w %{http_code} $S/api/console/status)" 403
t "mesh port, unknown key + Host 127.0.0.1: no statuses" "$(probes -H "X-Skywire-Remote-PK: $A" -H 'Host: 127.0.0.1:46601' $S/api/console/status)" False
t "mesh port, unknown key + forged XFF: no statuses"  "$(probes -H "X-Skywire-Remote-PK: $A" -H 'X-Forwarded-For: 127.0.0.1' $S/api/console/status)" False
t "mesh port, bad key format: refused"                "$(curl -s -o /dev/null -w %{http_code} -H 'X-Skywire-Remote-PK: 04zz' $S/mesh)" 403
t "main port: forged mesh header ignored (still local)" "$(probes -H "X-Skywire-Remote-PK: $A" $M/api/console/status)" True
TOK=$(curl -s $M/console | sed -n 's/.*name="ness-mesh-token" content="\([^"]*\)".*/\1/p')
t "console page gives this machine a mesh token"      "$([ -n "$TOK" ] && echo yes)" yes
t "mesh console page gives a stranger no token"       "$(curl -s -H "X-Skywire-Remote-PK: $A" -H "Host: $H" $S/console | sed -n 's/.*name="ness-mesh-token" content="\([^"]*\)".*/<\1>/p')" "<>"
t "code without token: refused"                       "$(curl -s -o /dev/null -w %{http_code} -X POST -H 'Content-Type: application/json' -H "Origin: $M" -d '{"role":"owner"}' $M/api/console/mesh/code)" 403
t "code with token, cross-site Origin: refused"       "$(curl -s -o /dev/null -w %{http_code} -X POST -H 'Content-Type: application/json' -H 'Origin: http://evil.example' -H "X-Mesh-Token: $TOK" -d '{"role":"owner"}' $M/api/console/mesh/code)" 403
OWN=$(curl -s -X POST -H 'Content-Type: application/json' -H "Origin: $M" -H "X-Mesh-Token: $TOK" -d '{"role":"owner"}' $M/api/console/mesh/code | python3 -c 'import sys,json;print(json.load(sys.stdin)["code"])')
t "owner code made on this machine"                   "$([ ${#OWN} -ge 12 ] && echo yes)" yes
t "pairing over the main port: refused"               "$(curl -s -o /dev/null -w %{http_code} $M/mesh/pair/$OWN)" 404
t "phone A pairs as owner -> /console"                "$(curl -s -o /dev/null -D - -H "X-Skywire-Remote-PK: $A" -H "Host: $H" $S/mesh/pair/$OWN | tr -d '\r' | awk '/^HTTP/{c=$2} tolower($1)=="location:"{l=$2} END{print c, l}')" "302 /console"
t "same code again (B): used up"                      "$(curl -s -o /dev/null -w %{http_code} -H "X-Skywire-Remote-PK: $B" -H "Host: $H" $S/mesh/pair/$OWN)" 410
t "owner A over the mesh: statuses"                   "$(probes -H "X-Skywire-Remote-PK: $A" -H "Host: $H" $S/api/console/status)" True
t "stranger B over the mesh: none"                    "$(probes -H "X-Skywire-Remote-PK: $B" -H "Host: $H" $S/api/console/status)" False
ATOK=$(curl -s -H "X-Skywire-Remote-PK: $A" -H "Host: $H" $S/console | sed -n 's/.*name="ness-mesh-token" content="\([^"]*\)".*/\1/p')
GST=$(curl -s -X POST -H "X-Skywire-Remote-PK: $A" -H "Host: $H" -H 'Content-Type: application/json' -H "Origin: http://$H" -H "X-Mesh-Token: $ATOK" -d '{"role":"guest","label":"Luc"}' $S/api/console/mesh/code | python3 -c 'import sys,json;print(json.load(sys.stdin).get("code",""))')
t "owner A invites a guest from the phone"            "$([ ${#GST} -ge 12 ] && echo yes)" yes
t "friend C joins as guest -> /mesh"                  "$(curl -s -o /dev/null -D - -H "X-Skywire-Remote-PK: $C" -H "Host: $H" $S/mesh/pair/$GST | tr -d '\r' | awk '/^HTTP/{c=$2} tolower($1)=="location:"{l=$2} END{print c, l}')" "302 /mesh"
t "guest C sees the guest card"                       "$(curl -s -H "X-Skywire-Remote-PK: $C" -H "Host: $H" $S/mesh | grep -c 'You are a guest')" 1
t "guest C: no statuses"                              "$(probes -H "X-Skywire-Remote-PK: $C" -H "Host: $H" $S/api/console/status)" False
t "guest C cannot make codes"                         "$(curl -s -o /dev/null -w %{http_code} -X POST -H "X-Skywire-Remote-PK: $C" -H "Host: $H" -H 'Content-Type: application/json' -H "Origin: http://$H" -H "X-Mesh-Token: $ATOK" -d '{"role":"owner"}' $S/api/console/mesh/code)" 403
t "owner A cannot revoke itself"                      "$(curl -s -o /dev/null -w %{http_code} -X POST -H "X-Skywire-Remote-PK: $A" -H "Host: $H" -H 'Content-Type: application/json' -H "Origin: http://$H" -H "X-Mesh-Token: $ATOK" -d "{\"pk\":\"$A\"}" $S/api/console/mesh/revoke)" 400
t "this machine revokes owner A"                      "$(curl -s -X POST -H 'Content-Type: application/json' -H "Origin: $M" -H "X-Mesh-Token: $TOK" -d "{\"pk\":\"$A\"}" $M/api/console/mesh/revoke)" '{"revoked":true}'
t "A after revoke: no statuses"                       "$(probes -H "X-Skywire-Remote-PK: $A" -H "Host: $H" $S/api/console/status)" False
t "state file is private (600)"                       "$(stat -c %a "$STATE")" 600
t "state holds no plain codes"                        "$(grep -cF -e "$GST" -e "$OWN" "$STATE")" 0
echo "$pass/$n passed"; [ "$pass" = "$n" ]
