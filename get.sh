#!/usr/bin/env bash
# get.sh — the whole NESS hub on a fresh box, in one line (Raspberry Pi OS, Debian, Ubuntu; Git Bash):
#
#   curl -fsSL https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/get.sh | bash
#
# It installs git if missing, clones the hub's master branch into ~/ness.hub.docker.com (or reuses
# that clone), then runs ./deploy-ness.sh, which does the rest: update, fix this machine (one
# question, Enter = all), deploy, test, print the console address. Run it again any time: same thing.
# A person at the keyboard gets it in plain words, with a page that shows each layer being proven.
# The bare run without that:  ... | bash -s -- --all
# Options go after "bash -s --", e.g.  ... | bash -s -- --yes      (fix everything without asking)
# Another folder:  ... | NESS_HUB_DIR=/opt/ness bash
# Another branch:  ... | NESS_HUB_BRANCH=<branch> bash      (remembered in .env until master has it all)
#
# All of it sits in main(), run on the last line: a download cut halfway runs nothing.

main() {
  set -euo pipefail
  local repo="https://github.com/Jeff-Bouchard/ness.hub.docker.com.git"
  local dir="${NESS_HUB_DIR:-$HOME/ness.hub.docker.com}"
  local br="${NESS_HUB_BRANCH:-master}"
  local sudo=""; [ "$(id -u)" = 0 ] || sudo="sudo"

  if ! command -v git >/dev/null 2>&1; then
    if command -v apt-get >/dev/null 2>&1; then
      echo "[ness] installing git"
      $sudo env DEBIAN_FRONTEND=noninteractive apt-get update -q
      $sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends git ca-certificates
    else
      echo "[ness] git is missing: install it (Windows: Git for Windows), then run this line again"; exit 1
    fi
  fi

  if [ -d "$dir/.git" ]; then
    echo "[ness] hub already here: $dir (deploy-ness.sh brings it to GitHub's $br)"
    if [ "$br" != master ] && [ "$(git -C "$dir" rev-parse --abbrev-ref HEAD)" != "$br" ]; then
      # its own scripts may be older than this one: change branch here, and only if nothing of yours is in the way
      git -C "$dir" fetch -q origin master "$br:refs/remotes/origin/$br" || { echo "[ness] GitHub has no branch $br, or can't be reached"; exit 1; }
      if [ -n "$(git -C "$dir" -c core.fileMode=false status --porcelain --untracked-files=no)" ] || ! git -C "$dir" merge-base --is-ancestor HEAD "origin/$br"; then
        echo "[ness] $dir has changes of your own: nothing touched. Use another folder: NESS_HUB_DIR=..."; exit 1
      fi
      git -C "$dir" checkout -q -B "$br" "origin/$br"
    fi
  elif [ -e "$dir" ]; then
    echo "[ness] $dir exists but is not a git clone of the hub: rename it, or choose another folder with NESS_HUB_DIR=..."; exit 1
  else
    echo "[ness] cloning the hub ($br) into $dir"
    git clone -q -c core.autocrlf=false --branch "$br" "$repo" "$dir"      # Git for Windows would change the line ends
  fi

  # under "curl | bash" this script's stdin is the download: give deploy-ness.sh the keyboard back
  # nothing asked for: the friendly way, one question and a page that shows how far it is
  [ $# -gt 0 ] || ! grep -q -- '--hand)' "$dir/deploy-ness.sh" || set -- --hand
  if { : </dev/tty; } 2>/dev/null; then exec bash "$dir/deploy-ness.sh" "$@" </dev/tty
  else exec bash "$dir/deploy-ness.sh" "$@"; fi
}

main "$@"
