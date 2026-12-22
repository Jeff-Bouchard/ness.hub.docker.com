# Emer-Voice: the NESS calling stack on Emercoin

Design, 2026-12-22. Status: proposal. Nothing below is built yet except where marked **exists**.

Goal: NESS Voice calls that need no central server to find each other. Emercoin ENUM tells you
*where* someone is. SIP carries the call setup between nodes. WebRTC carries the audio and video. The
NESS identity key proves *who* answered.

```
 L5  trust      NESS Voice P-256 identity key signs the DTLS fingerprint      (exists: identity-bound SDP)
 L4  media      WebRTC: ICE + DTLS-SRTP, Opus + VP8/H.264, audio and video     (exists: video added 2026-12-22)
 L3  signaling  SIP: Kamailio per node, WSS for browsers, UDP/TLS for phones   (to build)
 L2  resolve    EmcDNS (built into Emercoin Core): NAPTR from enum: records    (exists in emercoind, not enabled in the hub)
 L1  naming     Emercoin NVS: enum:<number>:<n>, signed by a ver:<name> verifier (exists: ness-enumer, ENUMER format)
 L0  reach      LAN, overlay (Yggdrasil, Skywire VPN), public IP; TURN on the node (exists: HTTPS dual-stack, TURN secret)
```

## What Emercoin already does (checked in emercoin/emercoin 69273be, `src/emcdns.cpp`)

- **Records:** `enum:<ITU-T digits>:<n>`, n = 0, 1, 2… all joined into one answer. Value lines:
  - `SIG=ver:<verifier>|<base64 signature>`: the verifier's signature over the record name
  - `TTL=<seconds>` (default 24 h)
  - `E2U+sip=<order>|<pref>|!^(.*)$!sip:\1@node.example!`. Any E2U service can appear here, e.g. `E2U+web:https`.
- **Verifier:** NVS record `ver:<name>`. Its owner address (p2pkh/p2wpkh) is the signing key. Its
  value may carry a revocation list (`SRL=<bits>|srl:<template>`), so a number can be withdrawn.
- **DNS service:** `emcdns=1`, `emcdnsport=…`, `emcdnsallowed=…$enum` (`$` = signed ENUM zone,
  `~` = unsigned/open), `enumtrust=ver:<name>,…` (verifiers this node trusts), `enumtollfree=…`.
  NAPTR (type 35) queries for `<reversed digits>.<zone>` are answered from `enum:` records with a
  valid trusted signature. Any standard SIP server (Kamailio `enum` module) or softphone with ENUM
  (Antisip) can use it as a plain DNS server.
- **ness-enumer** (Jeff-Bouchard/ness-enumer) already reads and writes ENUMER keys
  (`enum:12027139373:0`), parses the signed `SIG=… E2U+sip=…` value, and has the Kamailio ENUM
  route and an SMS gateway.

## The call, end to end

```
Alice (browser, node A)                     Emercoin                      Bob (tablet, node B)
  │  dial +<Bob's number>                                                     │ REGISTER sip:<bob>@nodeB (WSS)
  ├─ INVITE (SIP over WSS) ─▶ Kamailio A                                      │
  │                           ├─ NAPTR <digits>.enum ─▶ EmcDNS ── enum:<n>:0, SIG ok (ver:ness)
  │                           │◀─ sip:<bob>@nodeB ────────────────┘
  │                           ├─ INVITE ─▶ Kamailio B (overlay / public / TLS) ─▶ Bob's WSS
  │  SDP offer = WebRTC offer + X-NESS-Identity: sig(Alice key, DTLS fingerprint, call-id)
  │◀──────────────────────── 200 OK + SDP answer + X-NESS-Identity (Bob) ─────┤
  ╞════════════════ WebRTC media, peer to peer (DTLS-SRTP), TURN on a node if needed ═══════╡
```

- **Why SIP adds stability:** transaction retransmission and timers, REGISTER refresh with keepalive,
  forking to every device a person has registered, re-INVITE for ICE restart, and decades of
  NAT-traversal practice. NESS Voice's own HTTP signaling (exists) stays as the fallback path.
- **No central server:** each node is its own SIP domain. Emercoin is the only shared directory, and
  every node reads it from its own `emercoind`.
- **SIP proxies can't impersonate:** Kamailio only relays SDP. The DTLS fingerprint is signed by
  the NESS identity key, and the caller checks it against the key in the trusted contact (or
  published on chain). A proxy that rewrites SDP breaks the signature: exactly today's rule.
- **Interop:** the same `enum:` record makes a NESS user reachable from any SIP phone (Antisip, PBX).
  Bridging a WebRTC browser to a plain-RTP phone needs rtpengine on the node (DTLS-SRTP ↔ RTP).

## Decisions needed

1. **Numbers.** ENUM keys are digits.
   - a. Real E.164 numbers, verified by SMS. ness-enumer's SMS gateway does this; the verifier signs only proven numbers.
   - b. A NESS number space for identities with no phone number: the verifier signs a number it assigns and binds to a NESS key. Interoperable inside every node that sets `enumtrust=ver:ness`. Do not call it E.164.
   - Both can coexist under one verifier.
2. **Who verifies.** One project verifier `ver:ness` (one key, SRL for revocation), or each node
   operator's own `ver:<node>` and nodes trust a list. The first is simpler; the second has no single key to steal.
3. **Browser TLS for WSS.** Browsers refuse a WebSocket to a self-signed certificate they haven't
   accepted. Options: accept it once on the node's HTTPS page (works today on LAN and overlay), an
   EmerDNS name plus a real certificate, or carry SIP over the existing HTTPS origin (same certificate, no extra accept).

## Build order (each phase works on its own)

1. **Resolve** *(small)*: suite reads `enum:<n>:k` via `name_show` over the Emercoin RPC client the suite already has (`ssh.py` uses it for `name_new`),
   checks `SIG` with `verifymessage` against the `ver:` owner address, parses `E2U+sip`. Hub sets
   `emcdns=1`, `emcdnsallowed=…$enum`, `enumtrust=ver:ness` in emercoin.conf.
2. **Publish** *(small)*: register a NESS identity's number: the verifier signs, `name_new enum:<n>:0`
   with `SIG=`, `TTL=`, `E2U+sip=` (ness-enumer already has the write path).
3. **Signal** *(main work)*: Kamailio service in the hub (registrar + WSS + ENUM routing via EmcDNS);
   NESS Voice speaks SIP over WSS (vendored JsSIP) with its WebRTC engine unchanged; HTTP signaling kept as fallback.
4. **Interop** *(optional)*: rtpengine for SIP phones; Antisip config from the ENUM record.
