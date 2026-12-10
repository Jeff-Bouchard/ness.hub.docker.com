#!/usr/bin/env bash
# /opt/ness/ness-boot.sh — run as root by ness.service at every boot of the NESS Raspberry Pi image.
#
# First boot: waits for the user Raspberry Pi Imager created, copies the hub to ~/ness.hub.docker.com,
# runs ./deploy-ness.sh --yes as that user (update from GitHub master, fix, deploy, test), then shows
# the console address and its QR code on the screen before the login prompt.
# Later boots: ./deploy-ness.sh --yes --no-update (every run repairs; updates are yours to run).
# Green ACT LED: beating = working, solid = NESS is up, fast blink = look at the screen or
# /var/log/ness/boot.log. Opt out of the boot run: touch /etc/ness/no-autostart

main() {
  set -uo pipefail
  mkdir -p /var/log/ness /var/lib/ness /etc/ness
  local LOG=/var/log/ness/boot.log
  if [ -w /dev/tty1 ]; then exec > >(tee -a "$LOG" > /dev/tty1) 2>&1; else exec >>"$LOG" 2>&1; fi
  echo; echo "=== NESS boot $(date -Is) — $(cat /opt/ness/IMAGE 2>/dev/null)"

  led() { local l; for l in /sys/class/leds/ACT /sys/class/leds/led0; do [ -w "$l/trigger" ] && echo "$1" > "$l/trigger"; done; }
  [ -e /etc/ness/no-autostart ] && { echo "NESS: /etc/ness/no-autostart is set, nothing started"; return 0; }
  led heartbeat

  # the user from Raspberry Pi Imager (cloud-init makes it early in the first boot)
  local u="" i
  for i in $(seq 1 120); do
    u="$(getent passwd | awk -F: '$3>=1000 && $3<60000 && $6 ~ "^/home/" {print $1; exit}')"
    [ -n "$u" ] && break; sleep 5
  done
  if [ -z "$u" ]; then
    issue "No user on this card yet. Flash it again with Raspberry Pi Imager and set a user name and
password in OS customisation (Edit settings): NESS installs for that user."
    led timer; return 1
  fi
  local home hub first=0
  home="$(getent passwd "$u" | cut -d: -f6)"; hub="$home/ness.hub.docker.com"
  [ -f /var/lib/ness/installed ] || first=1
  if [ ! -d "$hub/.git" ]; then
    cp -a /opt/ness/hub "$hub" && chown -R "$u:$(id -gn "$u")" "$hub"
    echo "NESS: hub copied to $hub (user $u)"
  fi

  # network first (Wi-Fi from Imager can take a while)
  for i in $(seq 1 60); do ip route get 1.1.1.1 >/dev/null 2>&1 && break; sleep 2; done

  local args=(--yes); [ "$first" = 1 ] || args+=(--no-update)
  [ "$first" = 1 ] && echo "NESS: first boot — installing (Emercoin, entropy, NESS Suite); this takes a few minutes"
  sudo -u "$u" -H env NESS_BOOT=1 bash "$hub/deploy-ness.sh" "${args[@]}" </dev/null
  local rc=$?

  local url
  url="$(cd "$hub" && sudo -u "$u" -H bash -c '. lib/ports.sh; ness_ports_load "$PWD" >/dev/null 2>&1; ness_suite_url' 2>/dev/null)"
  if [ "$rc" = 0 ]; then
    touch /var/lib/ness/installed; led default-on
    issue "NESS is up.  Console: ${url:-http://ness.local:46601/console}
Then, to reach it from anywhere: card \"From anywhere\" > Pair my phone (Skywire)." "${url:-}"
  else
    led timer
    issue "NESS did not fully start (rc $rc): see /var/log/ness/boot.log, or log in and run
  cd ~/ness.hub.docker.com && ./deploy-ness.sh      (it repairs)" ""
  fi
  return 0
}

# the screen before login: /etc/issue (re-read by the login prompt), with a QR code of the console
issue() {
  local text="$1" url="${2:-}"
  {
    printf '\n  NESS node \\n  (\\l)\n\n'
    printf '%s\n' "$text" | sed 's/^/  /'
    if [ -n "$url" ] && command -v qrencode >/dev/null 2>&1; then
      printf '\n  Scan with a phone or laptop on the same network:\n\n'
      qrencode -t UTF8 -m 2 "$url" | sed 's/^/    /'
    fi
    printf '\n'
  } > /etc/issue
  cat /etc/issue
  # show it now on the screen, unless someone is logged in there
  if ! who | grep -q ' tty1 '; then systemctl restart getty@tty1 2>/dev/null || true; fi
}

main "$@"
