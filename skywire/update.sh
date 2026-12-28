#!/bin/sh
# Skywire pays only for its newest releases. So once a week, and only on a machine whose owner chose to earn,
# this brings Skywire's own package up to date, and nothing else. private.sh applies again before it starts.
set -eu
earn="$(head -c 200 /opt/skywire/ness-earn 2>/dev/null || true)"
case "$earn" in ''|no) exit 0 ;; esac
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=3 update -q >/dev/null
apt-get install -y -q --only-upgrade --no-install-recommends -o Dpkg::Options::=--force-confold skywire-bin
