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

## Over Skywire (from anywhere)

The suite is also reachable through Skywire on its mesh port (`SUITE_MESH_PORT`, 46603): the
browser visor link the console shows for pairing (`https://skywire.dev/?skynet=<node>:46603/...`).
A paired guest's card now links **NESS Voice: video calls** (`/voip`). Skywire carries the page and the
call signaling. The audio and video go peer to peer over WebRTC (STUN in `NESS_VOIP_STUN_URLS`).
On networks that block that, a TURN relay is needed (`NESS_VOIP_TURN_URLS`, `NESS_VOIP_TURN_SECRET`).

## Checked so far

- Two Chromium browsers (fake camera), PC-sized and Galaxy-Tab-sized, completed a call with video both
  ways over the HTTPS listener; Camera off and End call worked on both sides.
- The same call through the Skywire mesh listener, with a stand-in for the visor's key injection.
- **Not yet tested:** a real Android tablet, real Brave, or the real skywire.dev browser visor
  (whether its tab lets the page use the camera).
