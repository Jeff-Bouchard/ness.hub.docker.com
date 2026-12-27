#!/usr/bin/env bash
# get.sh — the whole NESS hub on a fresh box, in one line (Debian, Raspberry Pi OS and their relatives; Git Bash):
#
#   u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/master/get.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub did not answer. Check the internet connection, then paste the line again."') 2>/dev/null | bash
#
# (a fresh Debian has wget and no curl, Git Bash has curl and no wget)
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

say2() { case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) printf '%s\n' "$2" ;; *) printf '%s\n' "$1" ;; esac > /dev/tty; }

# Installing programs takes this user's password, once. Debian set up with a separate root password has no
# "sudo" for its first user: then root's password is asked, once, and gives this user that right.
may_install() {
  { : </dev/tty; } 2>/dev/null || return 0                      # nobody at the keyboard: nothing to ask
  local me; me="$(id -un)"
  ! command -v sudo >/dev/null 2>&1 || ! sudo -n true 2>/dev/null || return 0
  if command -v sudo >/dev/null 2>&1 && { id -nG | grep -qwE 'sudo|wheel|admin' || [ -e "/etc/sudoers.d/ness-$me" ]; }; then
    say2 "" ""
    say2 "  Hello. To install NESS, this computer asks for the password you log in with." "  Bonjour. Pour installer NESS, cet ordinateur demande le mot de passe de votre session."
    say2 "  Nothing shows while you type. That is normal. Press Enter when done." "  Rien ne s'affiche pendant que vous tapez. C'est normal. Appuyez sur Entrée à la fin."
    sudo -p "  > " -v < /dev/tty && return 0
    say2 "  The password was not accepted. Nothing was changed. Run the same line again." "  Le mot de passe n'a pas été accepté. Rien n'a été changé. Relancez la même ligne."; exit 1
  fi
  case "$me" in *[!a-z0-9_-]*|-*) say2 "  Your user cannot install programs here. Ask who looks after this computer for sudo." "  Votre utilisateur ne peut pas installer de programmes ici. Demandez sudo à la personne qui gère cet ordinateur."; exit 1 ;; esac
  say2 "" ""
  say2 "  Hello. On this computer, only the administrator (root) can install programs." "  Bonjour. Sur cet ordinateur, seul l'administrateur (root) peut installer des programmes."
  say2 "  Type the administrator password chosen when Debian was installed. From then on, $me can install programs with their own password." "  Tapez le mot de passe administrateur choisi à l'installation de Debian. Ensuite, $me pourra installer des programmes avec son propre mot de passe."
  say2 "  Nothing shows while you type. That is normal. To stop here, press Ctrl and C." "  Rien ne s'affiche pendant que vous tapez. C'est normal. Pour arrêter ici, appuyez sur Ctrl et C."
  local f="/etc/sudoers.d/ness-$me"
  local wait="  Good. One moment ..."; case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) wait="  Bien. Un instant ..." ;; esac
  # not "su -": root's own profile runs "mesg n", which on Debian 12 would shut /dev/tty for everybody
  if ! su root -s /bin/sh -c "PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH; cd /; printf '\n%s\n' '$wait'
      { command -v sudo || { apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends sudo; }; } >/dev/null 2>&1 </dev/null \
      && umask 227 && echo '$me ALL=(ALL:ALL) ALL' > $f.new && visudo -cqf $f.new && mv $f.new $f" < /dev/tty > /dev/tty 2>&1; then
    say2 "  That did not work: a wrong password, or this computer is not online. Run the same line again." "  Cela n'a pas marché : mauvais mot de passe, ou pas d'internet. Relancez la même ligne."; exit 1
  fi
  say2 "" ""
  say2 "  Good. Now your own password, the one you log in with." "  Bien. Maintenant votre propre mot de passe, celui de votre session."
  sudo -p "  > " -v < /dev/tty && return 0
  say2 "  The password was not accepted. Run the same line again." "  Le mot de passe n'a pas été accepté. Relancez la même ligne."; exit 1
}

main() {
  set -euo pipefail
  local repo="https://github.com/Jeff-Bouchard/ness.hub.docker.com.git"
  local dir="${NESS_HUB_DIR:-$HOME/ness.hub.docker.com}"
  local br="${NESS_HUB_BRANCH:-master}"
  local sudo=""; [ "$(id -u)" = 0 ] || sudo="sudo"
  case "$(uname -s)" in Linux) [ -z "$sudo" ] || ! command -v apt-get >/dev/null 2>&1 || may_install ;; esac

  if ! command -v git >/dev/null 2>&1; then
    if command -v apt-get >/dev/null 2>&1; then
      echo "[ness] installing git"; local out; out="$(mktemp)"
      { $sudo env DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 update -q &&
        $sudo env DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y -q --no-install-recommends git ca-certificates; } > "$out" 2>&1 < /dev/null \
        || { tail -n 15 "$out"; echo "[ness] git could not be installed (above). Is this computer online? Run the same line again"; exit 1; }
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
    local i got=""; for i in 1 2 3 4 5; do                                # git takes a half-made clone away itself
      git clone -q -c core.autocrlf=false --branch "$br" "$repo" "$dir" && { got=1; break; }      # Git for Windows would change the line ends
      [ ! -e "$dir" ] || break; sleep 3
    done
    [ -n "$got" ] || { echo "[ness] the hub could not be fetched from GitHub (above). Nothing was installed. Check the internet connection, then run the same line again"; exit 1; }
  fi

  # under "curl | bash" this script's stdin is the download: give deploy-ness.sh the keyboard back
  # nothing asked for: the friendly way, one question and a page that shows how far it is
  [ $# -gt 0 ] || ! grep -q -- '--hand)' "$dir/deploy-ness.sh" || set -- --hand
  if { : </dev/tty; } 2>/dev/null; then exec bash "$dir/deploy-ness.sh" "$@" </dev/tty
  else exec bash "$dir/deploy-ness.sh" "$@"; fi
}

main "$@"
