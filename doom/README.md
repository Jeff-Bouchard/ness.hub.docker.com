# PrivateNess DOOM: FOSS multiplayer

One arena host, two doors, one game data set. Everything is free software or free data (see `LICENSES.md`).

| Door | For | Port (container → compose) |
|---|---|---|
| Chocolate Doom dedicated server | native clients: `ness.sh doom join <arena>`, or `chocolate-doom -connect host:666` | udp 2342 → **666** (the port in the `_doom._skywire` SRV record) |
| Browser lobby + WebSocket relay | anyone with a browser: open the site, HOST DEATHMATCH, share the link | tcp 8787 → 127.0.0.1:8787, behind your HTTPS/Skywire edge |

The game data is **Freedoom** from Debian's own [`freedoom 0.13.0-1`](https://snapshot.debian.org/package/freedoom/0.13.0-1/) package, and the image is built on Debian 12. The image build checks both WADs' SHA-256 and fails if one byte differs, because every player of a lockstep game must run the identical IWAD. These are the exact bytes your on-chain records name (CIDv1 recomputed here and matched):

| IWAD | CIDv1 | Size |
|---|---|---|
| `freedoom1.wad` | `bafybeigo53ye7ugvhmzsb6pfiezjtsjrrr7z33x4ck2deulhefrdi2rq6q` | 28,795,080 |
| `freedoom2.wad` | `bafybeibrm7nyj62gbsshbxgvdgd263w5f5g4cmq66ja5e5kfcruhftf5ry` | 28,787,752 |

Two other builds have **different bytes**: the GitHub release zip (4 bytes smaller) and Debian trixie's `0.13.0-2` (same size). Native players should install Freedoom from that Debian package, or fetch the WAD by its CID.

## Run

```bash
docker compose up -d --no-deps doom
docker inspect -f '{{.State.Health.Status}}' doom
```

The dedicated server runs with `-privateserver`, so it never registers with the public Chocolate Doom master server. Players find the arena through EmerDNS (the SRV record that `ness.sh doom host --publish` proposes), not through a third party.

## What changed from the self-hosted bundle

- **Removed a keystroke logger inherited from upstream doom-lobby.** The page logged every key press (including lobby chat typing), click positions, focus changes and the browser user-agent, and POSTed them to `/api/debug` every 3 seconds. Upstream's server stored them and served them on `GET /api/debug`. The Go relay never had that endpoint, but the page still sent the data.
- `doom1.wad` (id Software shareware, not free software) replaced by `freedoom2.wad`.
- The default nickname now comes from `crypto.getRandomValues`, not `Math.random`.
- The canvas is renamed `#canvas`, the element the engine glue looks up. Before this, the host's waiting-for-players screen crashed the engine.
- Relay fixes, each with a test that fails on the old relay:
  - A guest can no longer forge the host's restart signal and kick everyone.
  - Lobbies expire even if nobody joins, with at most 256 open at once.
  - A fresh guest racing the host's start is no longer dropped.
- `gorilla/websocket` is vendored, so the relay builds offline.
- Dropped: the PowerShell publish script (bash only), placeholder `mirror-manifest.json` and `discovery-record` templates, and the unbranded duplicate `index.html`.

## Verified here (real binaries, real sockets, no stand-ins)

- **Native multiplayer.** Two Chocolate Doom clients (headless SDL) joined the container's dedicated server over UDP. The engine reported `player 1 of 2` and `player 2 of 2`, deathmatch, `freedoom2.wad`.
- **Browser multiplayer.** Two headless Chromium pages ran the shipped page, the WebAssembly engine and `freedoom2.wad` through the relay container: lobby → START → host presses SPACE on the in-engine "Waiting for game start" screen. The engine reported `player 1 of 2` / `player 2 of 2`. All 20 requests went to the relay; none left it.
- **Relay tests.** 6 Go tests with the race detector, run against the real router on a loopback socket. They also run during `docker build`.
- **Hardening.** Health checks pass with all capabilities dropped, `no-new-privileges`, user `doom`. Path traversal is refused.

## Not verified

- **Engine rebuild.** `public/websockets-doom.{js,wasm}` were not rebuilt from source here (see `LICENSES.md`); `scripts/build-wasm.sh` does it.
- **Skywire routing.** The SRV records and routing UDP 666 / the relay over Skywire were not tested.
- **ARM images.** Not built.
- **Guest reconnect blip.** When the host starts, a guest whose engine already sent packets is still dropped once. Its engine reconnects by itself and the game proceeds, as above.

## Your EmerNVS records

`doom-emernvs-records.txt` (in your Documents) carries the CIDs above, which are correct for this image. Its `"schema":"ness:worm:content:1"` uses a `ness:worm:` prefix; by your namespace rule `WORM:` and `NESS:` are separate top-level prefixes. Check it before running any `name_new`.
