# Changes made to NESS_SUITE.zip (2026-12-03) when it became the hub's trunk

Everything else is exactly as received.

## Randomness: no Math.random, no `random`
- `static/js/app.js` — device ID: the `Math.random()` fallback is gone; no Web Crypto now fails closed, like `ness-native-host-adapter.js` already did.
- `static/js/storage.js`, `invoice.js`, `ness-crypto.js` — device IDs came from `Math.random()` + a timestamp; now 18 bytes from `crypto.getRandomValues` (`freshDeviceId`).
- `static/js/ssh.js` — the OpenSSH private-key check-int came from `Math.random()`; now `crypto.getRandomValues`.
- `static/js/voip.js` — tab-leadership retry jitter: `crypto.getRandomValues`.
- `static/js/console.js` — the rack's unobserved layers flickered random colours (invented activity). They now stay dark.
- `app.py` — random TempMail local parts used `random.choices` (Mersenne Twister); now `secrets.choice`. `import random` removed.

## Console: the hub's subsystems
- LBRTYnet is probed in its own protocol: `LBRTY PEERS` → `LBRTY PEERLIST` on UDP (`CONSOLE_PROBE_LBRTYNET_UDP`, default `127.0.0.1:42424`), then a `weave` / `lbrtynet-*` process.
- New L0 card **UHE-PRNG + RC4OK**: live only when the entropy feeder's status file (`ENTROPY_STATUS_FILE`) is fresh, Emercoin Core answered, the seed verified seed-bound and reached `/dev/random`.
- New L7 card **DOOM**: the relay's 404 for an unknown lobby (`CONSOLE_PROBE_DOOM`, default `127.0.0.1:8787`). It lights no layer.
- Absent components read **not found** instead of "not installed".

## Tests
- `tests/test_burn_download_quota.py` posted plaintext, which Burn has refused since client encryption became mandatory, so all 21 tests failed in setUp. The fixture now encrypts for real (AES-GCM-256 file + link-wrapped DEK, the layout of `burnE2E_buildEnvelope`). It also re-imports `app`/`config` with its own environment, because another test module may already have imported them against a different `DB_PATH`.

Result: 317 passed (311 Python including 6 real-Chromium WebRTC/UI browser tests) and the 10 Node tests pass. The browser tests look for `chromium` on `PATH`.

## Packaging (new files)
- `Dockerfile`, `.dockerignore` — `python app.py` as upstream runs it, user `ness`, data in `/data`, read-only root in compose. A wheel stage compiles `ed25519-blake2b` (pulled by `bip_utils`), which has no prebuilt wheel.

## Red Team tab in the Console (2026-12-05)
- `redteam_console.py` (new) runs `redteam/engine/run.py` from the console as a plain
  Python subprocess — no Docker, bash or curl needed, so it works under start.sh,
  start.bat or a service. Modes: **scratch copy** (default: boots a second real
  `app.py` on a free loopback port with a throwaway DB, attacks it, kills it, deletes
  its data) or **this suite, live**. Optional aggressive probes.
- Same gate as Start/Stop: loopback client and Host, same Origin, page token.
  `CONSOLE_REDTEAM=0` turns it off. Reports go to `REDTEAM_OUT_DIR`
  (default `redteam/out/`; `/data/redteam` in the hub image).
- `templates/console.html`: Console / Red Team tabs; `static/css/redteam.css`,
  `static/js/redteam.js` (no inline script). Live output, grade, severity-sorted
  findings with fixes, and a link to the engine's full HTML report.
- `.dockerignore`: `redteam/` now ships in the image (only `redteam/out/` excluded).

## Hardening to a clean red-team run (2026-12-05)
Red team, aggressive, real-browser probe, scratch copy: **6.9/10 → 10.0/10**
(score 69 → 100; high 1 → 0, medium 2 → 0, low 2 → 0).
- CSP (Content Security Policy) suite-wide: `script-src 'self'`, `object-src 'none'`,
  `font-src 'self'`, no third-party origin anywhere. `style-src` keeps `'unsafe-inline'`
  because legacy templates still carry style attributes.
- No inline script left: server values go in `<script type="application/json"
  id="ness-page-config">` (never executed), read by `static/js/page-config.js`;
  TempMail's 11 `onclick=` attributes and 2 generated ones → `static/js/index-actions.js`
  (named allowlist; inbox rows now also open with Enter/Space).
- Vendored: jQuery 3.7.1 (SRI-pinned, byte-identical to code.jquery.com), the QR library
  already in `static/vendor/`, and the fonts — Google no longer sees visitors' IPs.
  Dropped the unused `api.qrserver.com` from `img-src`.
- Burn notes: `sanitizeNoteHtml` rewritten as an allowlist with a re-parse stability
  check. The old denylist let through `java&#9;script:` links and a `<math>` mutation
  payload (both executable under the old policy) and remote images / `srcset` / CSS
  `url()` that leaked each reader's IP. 15 payloads tested in Chromium: all neutralised.
- `Server:` header no longer names Werkzeug and Python versions.
- `redteam/engine/probes/p_injection.py`: the Burn sanitiser finding was a fixed
  sentence; it now reads the served `burn.js` (still flags the old code — verified).
- Kept: `MAX_CONTENT_LENGTH_MB` 2048 by design (the 2 GB Burn tier uploads in one request).

## 2026-12-10: bash only

`start.bat` and `stop.bat` are gone (the hub's scripts are bash, Git Bash on Windows): `./start.sh` and
`./stop.sh` do the same everywhere. Messages in `scripts/launch.py` and `redteam_console.py` say so.

## Less leaves the device, less stays on the server (2026-12-26)
- TempMail: an expired mailbox takes its messages with it. Deleted rows are overwritten
  (`secure_delete`), the write-ahead log is emptied every clean-up round, and a database from
  an earlier version is compacted once at the first start. Payment records stay, so a
  transaction still counts only once.
- Burn: the voice mask attaches a masked recording or nothing.
- Burn: a passphrase stays in the browser. The server gets a separate one-way value
  (`burnAccessValue`), and new drops need at least 12 characters and 600,000 PBKDF2 rounds.
  Drops made before this version open as before.
- `tests/test_exposure_and_retention.py` checks all of this against the real app in Chromium.

## Everything sealed, a kill switch, STUN from Emercoin Core (2026-12-26)
- What people write is sealed before this server stores it (`static/js/ness-seal.js`, `sealed.py`):
  mail on arrival, to a key only the mailbox's browser holds; file names and types of drops and
  storage; storage labels; what a payment link is for; call set-up between the two devices.
  Mail for a mailbox without a key is dropped.
- `killswitch.py`: clear text in the server's own store is erased and stops the whole service, mail
  and calls included, over restarts too, until a person runs `python killswitch.py reset`. It looks
  before the service opens, on every clean-up round and at each write. Clear text sent from outside
  is refused on arrival and never stored, so it cannot stop the service. The console shows it in red.
- **At the first start after this update**: stored mail that is still readable, titles of payment
  links and drops from before encryption are deleted; readable file names and labels are blanked.
  Encrypted contents stay.
- Voice: past calls are listed on the device only. The server erases a call two minutes after it
  ended. `NESS_VOIP_MISSED_CALL_HOURS` is gone. A call missed while the device was offline shows
  only if alerts are on.
- Payments: a spent transaction leaves its bare hash, so it counts once. A day later its use,
  amount and date are gone; expired licences and requests are deleted. The prepaid time ledger is
  folded into totals.
- Voice: with your own relay (`NESS_VOIP_TURN_URLS`, `NESS_VOIP_TURN_SECRET`) calls go through it
  only. Without one, calls are direct and both people are asked before each call. STUN servers for
  direct calls come from Emercoin Core's own list (`stun-emercoin.txt`, `stun.py`).
- Storage: creating an object works again.
- `tests/test_sealing_and_stop.py` checks this against the real app and pages in Chromium.
