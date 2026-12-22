# NESS Voice video call: two-party demo

Linux PC (Brave) and Android tablet (Brave or Chrome), both trusted contacts of each other.
NESS Voice now sends camera and microphone. If a device has no camera, or its camera is refused, the
call goes on as audio only on that side. During a call, **Camera off** pauses your video.

## 1. Run the suite on the Linux PC (native)

```bash
cd ness-suite
grep -q '^HTTPS_PORT=' .env 2>/dev/null || echo 'HTTPS_PORT=46643' >> .env   # LAN HTTPS for the tablet
./start.sh
```

The start output lists `HTTPS : https://<LAN-IP>:46643/voip`. Browsers give the camera and
microphone only to HTTPS pages (or `localhost`), so the tablet must use that HTTPS address. The
first start makes a self-signed certificate in `ness-suite/tls/`. If a firewall runs: `sudo ufw allow 46643/tcp`.

- **PC (Brave):** open `http://127.0.0.1:46601/voip`.
- **Tablet (Brave):** open `https://<PC LAN IP>:46643/voip`, then **Advanced → Proceed** (once).
  Allow camera and microphone when asked. Turn Brave Shields off for this address if the page
  does not load fully.

## 2. Make each other trusted contacts (once)

1. Tablet: **Contacts → Scan their QR → Open scanner**, pointed at the PC's **Voice → Show QR code**.
2. PC: paste the tablet's identity code into **Contacts** (tablet: **Voice → Show QR code → copy**), then import.
3. Each side: compare the fingerprint with the other screen → tick the box → **Save trusted contact**.

## 3. Call

PC: **Voice → Call a contact →** pick the tablet → **Start voice call**. Tablet: **Accept call**. The other party's
video fills the call panel, your own preview sits in the corner.

## Remote machines on one overlay "LAN"

The same setup works between distant machines joined by an overlay network: Yggdrasil, the
Skywire VPN, WireGuard, Tailscale, ZeroTier. Each machine then has an overlay address the other can reach.

- The HTTPS listener binds every IPv4 **and IPv6** address (`HTTPS_HOST=::`), so Yggdrasil's
  `200::/7` addresses reach it. At start it prints one URL per address, e.g.
  `https://[200:1234:...]:46643/voip`: open that one on the remote device.
- The self-signed certificate lists every address this machine has. When a new overlay
  address appears it is made again (the remote device then asks for **Advanced → Proceed** once more).
- The video goes directly between the two machines (WebRTC). Over an overlay, the browsers find
  each other by their overlay addresses, so no STUN or TURN server is needed.
- **Brave:** Settings → Privacy and security → **WebRTC IP handling policy** must be **Default**.
  "Default public interface only" or "Disable non-proxied UDP" hides the overlay interface, and the
  call then connects but shows no video and plays no sound. Check it on both devices.

## Over Skywire: not for camera or microphone (checked 2026-12-22)

The suite is reachable through Skywire (mesh port 46603, `https://skywire.dev/?skynet=<node>:46603/...`),
but **no page opened in the skywire.dev tab browser can use the camera or microphone**, NESS Voice
included. The tab browser (vendored `0magnet/netscrape`, `browser.go`) puts each site in a cross-origin
`<iframe>` and never sets `allow="camera; microphone"`, so the browser refuses `getUserMedia`. A test
in Chromium: such an iframe gets `NotAllowedError`, and the same iframe with that `allow` gets the camera.
The SOCKS-proxy route opens `http://<pk>.skynet`: plain http, not a secure context, so no camera either.

What Skywire itself offers (skycoin/skywire at a199b751, 2026-12-19):
- **Skychat voice calls**: live, audio only (Opus), all media over the mesh, in the native visor and
  in the skywire.dev browser visor (`pkg/skychat/call`, `docs/skychat-voice-rfc.md`).
- **Skychat video messages**: recorded clips sent in the chat, not live video.
- **No live video calls** anywhere in Skywire or Skychat.

For a live video demo, use the LAN HTTPS setup above. For a call over Skywire, use Skychat voice.

## Checked so far

- Two Chromium browsers (fake camera), PC-sized and Galaxy-Tab-sized, completed a call with video both
  ways over the HTTPS listener; Camera off and End call worked on both sides.
- The same call through the Skywire mesh listener with a stand-in visor (direct to the mesh port, not inside the skywire.dev tab browser, where the camera is blocked as above).
- **Not yet tested:** a real Android tablet, real Brave, and a real overlay (this test machine has
  no IPv6, so the listener's IPv4 fallback ran here, not its IPv6 path).
