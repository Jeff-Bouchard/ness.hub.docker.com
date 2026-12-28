# NESS as an app for Umbrel

The store is this repository: `umbrel-app-store.yml` at the top, the app in this folder. How to add it: [README](../README.md).

| Part | What it is |
|---|---|
| `docker-compose.yml` | The hub's parts with the hub's limits. Every image is named by its fingerprint |
| `umbrel-app.yml` | What the store shows |
| `exports.sh` | The passwords between the parts, made on each machine from its own seed |

**Who gets in.** Umbrel asks for the owner's password, then passes the visit to the Suite's door (`ness-suite/door.py`). The door
takes visits from Umbrel itself only, and only those that came encrypted. Whoever you give this app to in Umbrel's own user
settings gets the whole console. Do not turn off the app's login in Umbrel: anyone at home would then be the owner.

**Open to the network:** 26661 (Emercoin, other nodes), 42424/udp (LBRTY discovery) and 26622 (SSH, for nobody until you name
the Emercoin names in the app's settings). Other apps on the same Umbrel do not
reach into it. The hub's usual 466xx ports are kept by umbrelOS for its virtual machines; if you make one there, leave it 42424/udp.

**Not in the app:** Yggdrasil, I2P, DOOM, the NESS link and the agents' keybed. They come with the hub itself.
Mail is off: it needs a domain of your own and mail reaching it from outside.

**Backups.** The wallet, the keys and the Suite's data are in Umbrel's backup, the Emercoin chain is not: it is read again.

## A new version

1. Push the change. `.github/workflows/images.yml` builds the images of that commit.
2. `python3 hand/tests/store.py --pin <commit>` writes their fingerprints into `docker-compose.yml`.
3. Raise `version` in `umbrel-app.yml` and push. `.github/workflows/umbrel.yml` installs, restarts, updates and removes it on real umbrelOS.
