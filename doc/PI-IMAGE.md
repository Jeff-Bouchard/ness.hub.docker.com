# NESS on a Raspberry Pi: flash, boot, log in

One SD card image, and one word to type: `ness`.

1. **Flash**: [Raspberry Pi Imager](https://www.raspberrypi.com/software/) › *Choose OS* › *Use custom* ›
   `ness-pi-<date>-<commit>.img.xz`. In **Edit settings** (OS customisation) set a user name and password,
   your Wi-Fi if you have no cable, and turn SSH on. The image has **no default password**.
2. **Boot** the Pi with the card. The green light **beats** while NESS installs (a few minutes the first
   time: Emercoin, entropy, NESS Suite), stays **on** when NESS is up, **blinks fast** if something needs a look.
3. **Log in** from your computer: `ssh <your user>@ness.local`, then type `ness`. It shows whether NESS runs, asks
   whether this Pi may earn with Skywire (`e`), and opens NESS on your own computer (`c`), encrypted.
4. **From anywhere**: press `p` there (or, in the console, card *From anywhere*, **Pair my phone**). Scan that QR with your phone:
   it opens this node over Skywire in the browser visor (skywire.dev), nothing to install, and your phone's
   Skywire key becomes the node's owner. From then on it reaches the console from anywhere: no port
   forwarding, no account, no password. **Invite a friend** does the same with a guest role. The card also shows *NESS node for wallets*: the
   address a Skywire wallet (keys in the browser) uses to read the NESS chain and send what it signed.

Models: every 64-bit Raspberry Pi (3, 4, 5, 400, 500, Zero 2 W, CM3/4/5). Card: 8 GB or more.

## What is in the image

The official **Raspberry Pi OS Lite (64-bit)**, its SHA-256 checked against raspberrypi.com, plus:

| | |
|---|---|
| `/opt/ness/hub` | this hub, a git clone of `master` at the commit the image was built from |
| packages | what `./deploy-ness.sh` installs: Python build tools, qrencode, avahi (`ness.local`) |
| Yggdrasil | Debian package, enabled (its config and keys are made on the Pi at first boot) |
| Skywire | Skycoin's apt repository, set to the hub's 466xx ports in `/etc/skywire.conf`, enabled |
| LBRTYnet | built from Rat's sources, enabled |
| NESS node | `/usr/local/bin/privateness`, built from github.com/skycoin/skycoin at the hub's pinned commit with `/etc/ness-node/ness.toml`, `ness-node.service` enabled (its chain syncs on the Pi; the Go it was built with is removed) |
| kernel | `random.trust_cpu=off random.trust_bootloader=off` |
| `ness.service` | `/opt/ness/ness-boot.sh` at every boot (below) |

**No identity is in the image.** Skywire, Yggdrasil, NESS link and SSH keys, the machine ID, the Emercoin wallet and
the hub's `.env` are all made on each Pi at its first boot. The build checks this before it seals the
image and stops if any of them is there.

## Every boot

`ness.service` runs `/opt/ness/ness-boot.sh` as root:

- first boot: waits for the user Imager made, copies the hub to `~/ness.hub.docker.com`, runs
  `./deploy-ness.sh --yes` as that user (update from GitHub master, fix this machine, deploy, test);
- later boots: `./deploy-ness.sh --yes --no-update` (every run repairs; updating is yours to choose:
  `./deploy-ness.sh` or the menu);
- writes how to log in to the screen before login (`/etc/issue`);
- log: `/var/log/ness/boot.log`. Not at boot: `sudo touch /etc/ness/no-autostart`.

## Build it yourself

```bash
sudo ./pi-image/build-ness-pi-image.sh                 # latest Raspberry Pi OS Lite (64-bit)
sudo ./pi-image/build-ness-pi-image.sh base.img.xz     # one you already have (checked if base.img.xz.sha256 is next to it)
```

Output: `pi-image/out/ness-pi-<date>-<commit>.img.xz` and `.sha256`. It needs root, Linux, and either an
arm64 machine or `qemu-user-static` (an x86 PC builds it through QEMU, slower). On GitHub: Actions ›
*Pi image* › Run workflow, or push a `v*` tag to attach it to the release.

## Not yet verified

Built on x86_64 through QEMU from Raspberry Pi OS Lite 2026-12-09 (Trixie): every doctor fix succeeded
inside the image, the image was sealed (the build checked: no keys, no machine-id, no `.env`), shrunk and
compressed (4.0 GB raw, about 1 GB `.img.xz`); its contents were inspected afterwards.
Not yet run on a real Pi: the first boot, the LED, the text on the screen, `ness.local`, Imager's settings with
this image. An emulated Pi 3 (QEMU `raspi3b`) boots the kernel but stops in Raspberry Pi OS's initramfs,
so the first boot could not be exercised there. Pairing a phone over Skywire: the console side passes
26 checks over real HTTP (`ness-suite/tests/mesh-live-test.sh`); the Skynet hop needs a live visor.
The image has not been rebuilt since the NESS node was added (2026-12-09 evening): the node's install,
unit and API were verified on x86_64 (below in CHANGES.md); its Go build inside the image runs on the
next build (GitHub's arm64 runner builds it natively).
