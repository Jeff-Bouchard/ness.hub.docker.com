# PrivateNess DOOM: licenses

Everything in this component is free software or free data. "When drinking from a well, remember who dug it."

| Part | License | Source |
|---|---|---|
| Chocolate Doom engine: `chocolate-server` (distribution package) and `public/websockets-doom.{js,wasm}` | GPL-2.0-or-later | https://github.com/chocolate-doom/chocolate-doom, WebAssembly + WebSocket net driver https://github.com/cloudflare/doom-wasm |
| Browser lobby page `public/index-privateness.html` | GPL-2.0 | Started from https://github.com/AndrewTKent/doom-lobby (commit b37a4e9), with PrivateNess branding and Freedoom |
| Relay `relay/` | GPL-2.0-or-later | Go reimplementation of the lobby/relay protocol of cloudflare/doom-workers (BSD-3-Clause) and doom-lobby (GPL-2.0) |
| Game data `freedoom1.wad`, `freedoom2.wad` (Ubuntu 24.04 package `freedoom` 0.13.0-1, SHA-256 checked at build, linked into the web root) | BSD-3-Clause | https://freedoom.github.io |
| `relay/vendor/github.com/gorilla/websocket` v1.5.3 | BSD-2-Clause | Vendored, verified against `relay/go.sum`; license in that folder |
| `public/qrcode.min.js` | MIT | qrcode 1.5.0; see `public/qrcode-LICENSE.txt` |

GPL-2.0 text: `COPYING-GPL-2.0.md`. The Freedoom license ships in the image at `/usr/share/doc/freedoom/copyright`.

No id Software data is distributed. The shareware `doom1.wad` that earlier bundles carried is gone; the browser client loads `freedoom2.wad`.

## Engine binary provenance

`public/websockets-doom.{js,wasm}` were carried over from the PrivateNess self-hosted bundle (Sep 2026), built from cloudflare/doom-wasm. That build was **not** reproduced in this repository. `scripts/build-wasm.sh` rebuilds both files from cloudflare/doom-wasm source with Emscripten, so the corresponding source is one command away, as GPL-2.0 requires.
