#!/usr/bin/env bash
# pi-image/build-ness-pi-image.sh — build the NESS SD card image for Raspberry Pi (64-bit: Pi 3, 4, 5,
# Zero 2 W, 400, 500, CM3/4/5). Flash it with Raspberry Pi Imager, boot, scan the QR code. That's it.
#
#   sudo ./pi-image/build-ness-pi-image.sh                    latest Raspberry Pi OS Lite (64-bit)
#   sudo ./pi-image/build-ness-pi-image.sh base.img.xz        a Raspberry Pi OS Lite image you already have
#
# Output: pi-image/out/ness-pi-<date>-<commit>.img.xz and its .sha256
#
# What it does, on the official Raspberry Pi OS Lite image (its SHA-256 checked against raspberrypi.com):
#   - puts this hub (a git clone of master, at the commit you build from) in /opt/ness/hub
#   - runs ./deploy-ness.sh --fix-only inside the image: the same doctor every NESS box runs, so the
#     packages, Yggdrasil, Skywire (Skycoin's apt repository, 466xx ports) and LBRTYnet (built from Rat's
#     sources) are installed and enabled, and the kernel RNG flags set. NESS_IMAGE_BUILD=1 makes it
#     enable services without starting them and create NO keys: every Pi makes its own identity
#     (Skywire, Yggdrasil, SSH, Emercoin wallet) at its first boot. The build checks that none shipped.
#   - adds ness.service: at first boot it copies the hub into the user's home, runs ./deploy-ness.sh
#     (update from GitHub master, fix, deploy, test), then shows the console address and its QR code on
#     the screen (HDMI) before the login prompt. At every later boot it starts the stack again.
#     The green ACT LED beats while it works, stays on when NESS is up, blinks fast on a problem.
#   - hostname "ness" (http://ness.local:46601/console, avahi), unless you set another one in Imager.
#
# User, password, Wi-Fi, SSH: set them in Raspberry Pi Imager (OS customisation, works with this image).
# No default password is ever baked in.
#
# Needs: root, Linux, curl xz parted e2fsck resize2fs losetup sfdisk mtools git; and either an arm64 host
# (GitHub's ubuntu-24.04-arm runners) or qemu-user-static with the qemu-aarch64 binfmt handler registered.
# Works without udev and without a vfat driver (partitions by loop offset, boot files through mtools).
# Behind a TLS-inspecting proxy: NESS_IMG_EXTRA_CA=/path/ca.crt is trusted during the build only and
# removed from the image before it is sealed.

main() {
  set -euo pipefail
  local HUB; HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  local WORK="${NESS_IMG_WORK:-/var/tmp/ness-img/build}"
  local OUT="${NESS_IMG_OUT:-$HUB/pi-image/out}"
  local GROW_MB="${NESS_IMG_GROW_MB:-3072}"
  local LATEST="https://downloads.raspberrypi.com/raspios_lite_arm64_latest"

  say()  { printf '\033[1;35m[pi-image]\033[0m %s\n' "$*"; }
  die()  { printf '\033[31m[pi-image] ✗ %s\033[0m\n' "$*" >&2; exit 1; }

  [ "$(id -u)" = 0 ] || die "run it with sudo (it attaches loop devices and chroots)"
  local t; for t in curl xz parted e2fsck resize2fs losetup sfdisk mcopy mtype git sha256sum; do
    command -v "$t" >/dev/null 2>&1 || die "missing $t (Debian/Ubuntu: apt install curl xz-utils parted e2fsprogs mount fdisk mtools git)"
  done
  if [ "$(uname -m)" != aarch64 ]; then
    grep -q '^enabled' /proc/sys/fs/binfmt_misc/qemu-aarch64 2>/dev/null \
      || die "not an arm64 host and no qemu-aarch64 binfmt handler: apt install qemu-user-static binfmt-support (then: update-binfmts --enable qemu-aarch64)"
  fi

  # ---------- the commit we bake
  local REV DATE
  REV="$(git -C "$HUB" -c safe.directory="$HUB" rev-parse --short HEAD)" || die "$HUB is not a git clone"
  DATE="$(date -u +%Y%m%d)"
  [ -z "$(git -C "$HUB" -c safe.directory="$HUB" status --porcelain --untracked-files=no)" ] \
    || say "note: uncommitted changes are NOT in the image (it bakes commit $REV)"

  mkdir -p "$WORK" "$OUT"
  local IMG="$WORK/ness-pi.img" ROOT="$WORK/root" BOOTX="$WORK/bootfs"

  # ---------- 1. base image, checksum verified
  local BASE="${1:-}"
  if [ -z "$BASE" ]; then
    local url; url="$(curl -fsSI "$LATEST" | awk -F': ' 'tolower($1)=="location"{print $2}' | tr -d '\r')"
    [ -n "$url" ] || die "could not resolve $LATEST"
    BASE="$WORK/$(basename "$url")"
    curl -fsSL "$url.sha256" -o "$BASE.sha256"
    if [ -f "$BASE" ] && (cd "$WORK" && sha256sum -c --status "$(basename "$BASE").sha256"); then say "base image already here: $(basename "$BASE")"
    else say "downloading $(basename "$url")"; curl -fL --progress-bar "$url" -o "$BASE"; fi
    (cd "$WORK" && sha256sum -c "$(basename "$BASE").sha256") || die "checksum mismatch for $BASE"
  elif [ -f "$BASE.sha256" ]; then (cd "$(dirname "$BASE")" && sha256sum -c "$(basename "$BASE").sha256") || die "checksum mismatch"
  else say "note: no $BASE.sha256 next to it, checksum not verified"; fi

  say "unpacking"
  case "$BASE" in *.xz) xz -dc "$BASE" > "$IMG" ;; *) cp --sparse=always "$BASE" "$IMG" ;; esac

  # ---------- 2. room for NESS
  truncate -s "+${GROW_MB}M" "$IMG"
  parted -s "$IMG" resizepart 2 100%
  local BSTART BSIZE RSTART RSIZE
  read -r BSTART BSIZE < <(sfdisk -d "$IMG" | awk -F'[=,]' '/img1 :/{gsub(/ /,"");print $2,$4}')
  read -r RSTART RSIZE < <(sfdisk -d "$IMG" | awk -F'[=,]' '/img2 :/{gsub(/ /,"");print $2,$4}')
  [ -n "$RSTART" ] && [ -n "$BSTART" ] || die "unexpected partition table"

  local LR="" ; cleanup() {
    set +e
    for m in dev/pts dev proc sys run; do mountpoint -q "$ROOT/$m" && umount -l "$ROOT/$m"; done
    mountpoint -q "$ROOT" && umount "$ROOT"
    [ -n "$LR" ] && losetup -d "$LR" 2>/dev/null
  }
  trap cleanup EXIT
  LR="$(losetup -f --show -o $((RSTART*512)) --sizelimit $((RSIZE*512)) "$IMG")"
  e2fsck -fy "$LR" >/dev/null 2>&1 || true
  resize2fs "$LR" >/dev/null
  mkdir -p "$ROOT"; mount "$LR" "$ROOT"
  # the host's /dev, /proc, /sys; NEVER its /run: with it, systemctl inside the image would reach the
  # host's own systemd (daemon-reload on the build machine). A fresh tmpfs /run makes every build host
  # look the same to the image: no systemd running, units only enabled.
  local f; for f in dev dev/pts proc sys; do mount --bind "/$f" "$ROOT/$f"; done
  mount -t tmpfs -o mode=755 tmpfs "$ROOT/run"

  # boot partition (FAT) through mtools: copy out, edit in the chroot, copy back
  rm -rf "$BOOTX"; mkdir -p "$BOOTX"
  local MI="$IMG@@$((BSTART*512))"
  MTOOLS_SKIP_CHECK=1 mcopy -i "$MI" ::cmdline.txt "$BOOTX/cmdline.txt"
  cp "$BOOTX/cmdline.txt" "$ROOT/boot/firmware/cmdline.txt"

  # network inside the chroot (resolv.conf and proxy), only for the build
  local RESOLV_BAK=""
  if [ -e "$ROOT/etc/resolv.conf" ] || [ -L "$ROOT/etc/resolv.conf" ]; then RESOLV_BAK="$ROOT/etc/resolv.conf.ness-build"; mv "$ROOT/etc/resolv.conf" "$RESOLV_BAK"; fi
  cat /etc/resolv.conf > "$ROOT/etc/resolv.conf"
  local CA=""
  if [ -n "${NESS_IMG_EXTRA_CA:-}" ]; then
    CA="$ROOT/usr/local/share/ca-certificates/ness-build-extra.crt"; cp "$NESS_IMG_EXTRA_CA" "$CA"
    chroot "$ROOT" update-ca-certificates >/dev/null 2>&1
  fi
  printf '#!/bin/sh\nexit 101\n' > "$ROOT/usr/sbin/policy-rc.d"; chmod 755 "$ROOT/usr/sbin/policy-rc.d"   # no daemons in the chroot

  # ---------- 3. the hub: a clone of master at $REV, origin = GitHub
  say "putting the hub ($REV) in /opt/ness/hub"
  rm -rf "$ROOT/opt/ness/hub"; mkdir -p "$ROOT/opt/ness"
  git -c safe.directory="$HUB" clone -q --no-hardlinks "$HUB" "$ROOT/opt/ness/hub"
  git -C "$ROOT/opt/ness/hub" checkout -q -B master "$REV"
  git -C "$ROOT/opt/ness/hub" remote set-url origin https://github.com/Jeff-Bouchard/ness.hub.docker.com.git
  install -m 755 "$HUB/pi-image/ness-boot.sh" "$ROOT/opt/ness/ness-boot.sh"
  install -m 644 "$HUB/pi-image/ness.service" "$ROOT/etc/systemd/system/ness.service"

  # ---------- 4. the doctor, inside the image (installs + enables, makes no keys)
  say "running the doctor inside the image (apt, NESS node, Yggdrasil, Skywire, LBRTYnet, kernel flags)"
  local envs=(HOME=/root PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 NESS_IMAGE_BUILD=1 DEBIAN_FRONTEND=noninteractive)
  local v; for v in http_proxy https_proxy HTTP_PROXY HTTPS_PROXY no_proxy NO_PROXY; do [ -n "${!v:-}" ] && envs+=("$v=${!v}"); done
  chroot "$ROOT" /usr/bin/env -i "${envs[@]}" bash -c 'cd /opt/ness/hub && bash ./deploy-ness.sh --fix-only --yes --no-update --native' \
    || say "the doctor reported problems (above): the first boot runs it again"
  chroot "$ROOT" /usr/bin/env -i "${envs[@]}" apt-get install -y -q --no-install-recommends avahi-daemon qrencode >/dev/null
  chroot "$ROOT" systemctl enable ness.service avahi-daemon >/dev/null 2>&1

  # ---------- 5. seal: no build leftovers, no identities
  say "sealing (no keys, no secrets, no build CA)"
  rm -f "$ROOT/usr/sbin/policy-rc.d"
  rm -f "$ROOT"/opt/ness/hub/.env "$ROOT"/opt/ness/hub/.env.* "$ROOT"/opt/ness/hub/.ness-secrets.env
  rm -rf "$ROOT"/opt/ness/hub/.ness-deploy.lock "$ROOT"/opt/ness/hub/lbrtynet/build   # weave is installed in /usr/local/bin
  rm -rf "$ROOT"/opt/ness/hub/privateness/build   # the NESS node is installed in /usr/local/bin; its Go was in there
  rm -rf "${ROOT:?}"/opt/ness/hub/ness-link/build "${ROOT:?}"/var/lib/ness-link "${ROOT:?}"/var/lib/ness-relay   # link keys: made by each Pi
  rm -rf "$ROOT"/var/lib/ness-node                                # its chain is made by each Pi (none was started here)
  rm -f "$ROOT/opt/skywire/skywire.json"; rm -rf "$ROOT"/opt/skywire/local/*
  rm -f "$ROOT/etc/yggdrasil/yggdrasil.conf"
  rm -f "$ROOT"/etc/ssh/ssh_host_*
  rm -rf "$ROOT"/root/.ness "$ROOT"/root/.emercoin "$ROOT"/root/.cache "$ROOT"/root/.bash_history
  : > "$ROOT/etc/machine-id"; rm -f "$ROOT/var/lib/dbus/machine-id"
  if [ -n "$CA" ]; then rm -f "$CA"; chroot "$ROOT" update-ca-certificates --fresh >/dev/null 2>&1; fi
  rm -f "$ROOT/etc/resolv.conf"; [ -n "$RESOLV_BAK" ] && mv "$RESOLV_BAK" "$ROOT/etc/resolv.conf"
  chroot "$ROOT" apt-get clean
  echo ness > "$ROOT/etc/hostname"; sed -i 's/\braspberrypi\b/ness/g' "$ROOT/etc/hosts"
  printf 'NESS image %s, hub %s, built %s from %s\n' "$DATE" "$REV" "$(date -u +%FT%TZ)" "$(basename "$BASE")" > "$ROOT/opt/ness/IMAGE"

  # kernel flags written by the doctor go back to the FAT partition
  if ! cmp -s "$ROOT/boot/firmware/cmdline.txt" "$BOOTX/cmdline.txt"; then
    MTOOLS_SKIP_CHECK=1 mcopy -o -i "$MI" "$ROOT/boot/firmware/cmdline.txt" ::cmdline.txt
    say "cmdline.txt: $(cat "$ROOT/boot/firmware/cmdline.txt")"
  fi
  rm -f "$ROOT"/boot/firmware/cmdline.txt "$ROOT"/boot/firmware/cmdline.txt.before-ness

  # what must NOT be in an image: checked, not assumed
  local leak=""
  [ -e "$ROOT/opt/skywire/skywire.json" ] && leak="$leak skywire.json"
  [ -e "$ROOT/etc/yggdrasil/yggdrasil.conf" ] && leak="$leak yggdrasil.conf"
  ls "$ROOT"/etc/ssh/ssh_host_* >/dev/null 2>&1 && leak="$leak ssh-host-keys"
  [ -s "$ROOT/etc/machine-id" ] && leak="$leak machine-id"
  ls "$ROOT"/opt/ness/hub/.env* "$ROOT"/home/*/.ness 2>/dev/null | grep -q . && leak="$leak hub-env"
  [ -e "$ROOT/usr/local/share/ca-certificates/ness-build-extra.crt" ] && leak="$leak build-ca"
  [ -e "$ROOT/var/lib/ness-node" ] && leak="$leak ness-node-chain"
  ls -d "$ROOT"/var/lib/ness-link "$ROOT"/var/lib/ness-relay >/dev/null 2>&1 && leak="$leak ness-link-keys"
  [ -z "$leak" ] || die "the image still holds:$leak"
  say "checked: no Skywire/Yggdrasil/SSH keys, no machine-id, no .env, no build CA in the image"

  for f in dev/pts dev proc sys run; do umount -l "$ROOT/$f"; done
  umount "$ROOT"

  # ---------- 6. shrink to what is used (+512 MB); Raspberry Pi OS grows it to the card at first boot
  e2fsck -fy "$LR" >/dev/null 2>&1 || true
  resize2fs -M "$LR" >/dev/null 2>&1
  local BC BS NEWSEC
  BC="$(dumpe2fs -h "$LR" 2>/dev/null | awk -F: '/^Block count/{gsub(/ /,"",$2);print $2}')"
  BS="$(dumpe2fs -h "$LR" 2>/dev/null | awk -F: '/^Block size/{gsub(/ /,"",$2);print $2}')"
  NEWSEC=$(( (BC*BS + 512*1024*1024) / 512 ))
  losetup -d "$LR"; LR=""
  echo "$RSTART,$NEWSEC" | sfdisk -q -N 2 --no-reread "$IMG" >/dev/null
  LR="$(losetup -f --show -o $((RSTART*512)) --sizelimit $((NEWSEC*512)) "$IMG")"
  resize2fs "$LR" >/dev/null 2>&1; e2fsck -fy "$LR" >/dev/null 2>&1 || true
  losetup -d "$LR"; LR=""
  truncate -s $(( (RSTART + NEWSEC) * 512 )) "$IMG"
  trap - EXIT

  # ---------- 7. compress
  local NAME="ness-pi-$DATE-$REV.img"
  say "compressing $(du -h --apparent-size "$IMG" | cut -f1) -> $NAME.xz"
  xz -T0 -6 -c "$IMG" > "$OUT/$NAME.xz"
  (cd "$OUT" && sha256sum "$NAME.xz" > "$NAME.xz.sha256")
  rm -f "$IMG"
  say "done: $OUT/$NAME.xz ($(du -h "$OUT/$NAME.xz" | cut -f1))"
  say "flash it with Raspberry Pi Imager (Choose OS > Use custom), set user/Wi-Fi/SSH there, boot, scan the QR."
}

main "$@"
