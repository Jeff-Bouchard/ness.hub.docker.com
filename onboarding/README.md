# NESS Onboarding (Identity Bedrock)

Open `index.html` from disk (double-click, or menu item 18). No server, no Docker.

| Step | What | Where it comes from |
|---|---|---|
| 1 | Identity and node keys with PrivatenessTools (`keygen user`, `key nvs`, `key worm`) | `NESS-Node-lite-wizard.html` in this folder |
| 2 | QR code of anything step 1 prints, to carry it to the device with the wallet | `onboarding.js` + the suite's encoder `../ness-suite/static/js/wormhole-qr.js` |
| 3 | Offline sealed-pair QR between two devices | NESS Suite `/wormhole/offline` (suite must run) |
| 4 | PAX / SIWE (EIP-4361) Ethereum binding | `identity-bedrock/PAX-ETH-wizard.html` |
| 5 | Skycoin/Privateness transaction signer, UTXO viewer | `identity-bedrock/` |
| — | Bedrock wizard (one button, via MCP) | `identity-bedrock/NESS-Bedrock-wizard.html` — **backend not found** |

`identity-bedrock/*.html` are byte-for-byte copies of
https://github.com/Jeff-Bouchard/Identity-Bedrock at commit `3f86849` (2026-11-22);
hashes in `identity-bedrock/SHA256SUMS`. They load ethers 5.7.2 and two helpers from
cdn.jsdelivr.net, as upstream does.

## Not found / not taken
- The Bedrock wizard calls `bedrock_create_account`, `bedrock_create_node`,
  `bedrock_put_worm` on an MCP server. No repository has them (checked
  emercoin-mcp-server 8d9f1da, privateness-mcp-server, ness-live, 1-NESS). Its
  entropy check reads the NESS Suite console (`http://127.0.0.1:46601/api/console/status`)
  and allows key generation only when entropy is `live`.
- `install-ness.sh` and `menu-v0.3.sh` were not taken: the installer clones
  `ness-network/EIP4361`, which does not exist (the repo is Jeff-Bouchard/EIP4361 =
  Identity-Bedrock), launches a `menu-v3.sh` the repo does not have, and installs
  Docker. The hub has its own menu.
- `scripts/identities/pax-proof0.*.key.json` holds an Ed25519 **private** key and is
  public in that repository. Not copied. Treat that key as burned.
- Papers, media, `chain_data/`, `mina_lab/`, `ness-attack/` and `.pyc` files: not
  onboarding, not copied.

## Tested (2026-12-05, headless Chromium, page opened from file://)
- QR step: module matrices identical to the `qrcode` Python library (same version, level, mask) for 7 cases, versions 1–40, levels L/M/Q/H; text read back with OpenCV for versions 5, 9 and 27; 2,954 bytes at level L refused with a message, nothing drawn. No page errors.
