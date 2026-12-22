# Emer-Voice: NESS calls addressed by Skywire public key

Design, 2026-12-22. Status: proposal. Nothing below is built yet except where marked **exists**.

Goal: real-time **HD video** calls (720p30 minimum, 1080p30 target) that need no central server.
You call a **Skywire public key**, or a name that DNS (RFC 1035) resolves to one. Skywire carries
the call setup, proves who is on the other end, and carries the media too. WebRTC does the codecs,
jitter buffer and encryption. Emercoin gives keys human names. SIP is kept only as a bridge to phone numbers.

```
 L5  trust      NESS Voice P-256 identity key signs the DTLS fingerprint        (exists: identity-bound SDP)
 L4  media      WebRTC: ICE + DTLS-SRTP, Opus + VP8/H.264, audio and video       (exists: video added 2026-12-22)
 L3  signaling  node to node over Skywire dmsg/skynet; the caller's key is
                authenticated by the visor (X-Skywire-Remote-PK)                (exists: inbound mesh listener; to build: call relay)
 L2  address    Skywire public key (66 hex)                                     (exists: mesh pairing, mesh_peers.json)
 L1  naming     RFC 1035 DNS: EmerDNS names → <pk>.skynet (CNAME/SRV/TXT), served by
                emercoind's EmcDNS and Skywire's own mesh DNS (meshgw)          (to build: the bridge; both DNS servers exist)
 L0  media path TURN on the callee's node, its UDP port forwarded over a Skywire
                datagram route (squicr = real datagrams); LAN/overlay IP as an option (to build: config; Skywire parts exist)
 gw  phones     Emercoin ENUM (EmcDNS) + SIP (Kamailio), for numbers only        (optional, ness-enumer)
```

## Why the Skywire key instead of SIP and phone numbers

What SIP would add, Skywire already gives the suite:

| Need | SIP + ENUM | Skywire key |
|---|---|---|
| Address | a phone number in an `enum:` record (digits only) | the visor's public key: no registration, no number to verify |
| Find the node | NAPTR lookup, then DNS/IP for the SIP host | dmsg finds the visor by key through the dmsg servers, behind any NAT |
| Who is calling | SIP digest or TLS client cert, set up per node | the visor authenticates the caller (Noise handshake) and injects its key; the suite trusts only that header (**exists**, `mesh.py`) |
| Reliable delivery | SIP retransmission timers | dmsg streams are reliable; the suite retries on its own |
| Browser transport | SIP over WSS, which needs a certificate the browser accepts | the browser talks only to its own node, over the same origin it already uses |
| Extra service | Kamailio on every node, plus rtpengine for phones | TURN on each node (already configured in the suite) |
| HD media | SIP doesn't carry media; RTP goes over the open internet | datagram routes carry it inside the mesh (see below) |

SIP is still the right tool for one job: reaching people who only have a phone number or a SIP
phone. That is the optional gateway at the end, and ness-enumer already covers it.

## The call, end to end

```
Alice's browser ── node A (suite) ═══ Skywire dmsg/skynet ═══ node B (suite) ── Bob's browser
     │                  │                                          │                 │
     │ call <pk_B>      │ POST <pk_B>.skynet:46603/api/voip/relay  │                 │
     ├─────────────────▶├─────────────── offer (signed SDP) ──────▶│ caller = pk_A   │
     │                  │                                          │ (visor-injected)│
     │                  │                                          ├── ring ────────▶│
     │                  │◀──────────── answer (signed SDP) ────────┤◀── accept ──────┤
     │◀─────────────────┤                                          │                 │
     ╞════════════ WebRTC media peer to peer over LAN / overlay / public IP; TURN on a node if needed ═══════╡
```

- **Alice's browser** talks only to its own node over the existing NESS Voice API (**exists**).
- **Node A → node B:** a new relay endpoint on the mesh listener. Node A reaches it through its
  visor's resolving proxy (`<pk>.skynet:46603`, SOCKS5). Node B reads the caller's key from the
  visor's header, never from the message.
- **Who may ring you:** node B rings only for keys in its contacts (a paired mesh peer or a NESS
  trusted contact). Unknown keys get the same treatment as today's unknown callers.
- **Proxies can't impersonate:** the DTLS fingerprint in the SDP is signed with the NESS identity
  key, and the browser checks it against the trusted contact. That's today's rule, unchanged.
- **Fallback:** today's polling signaling on one node stays as it is.

### HD media over Skywire

Skywire already has what real-time video needs (checked in skycoin/skywire a199b751):

- **Datagram routes** (`pkg/router/datagram_route_group.go`, RFC #2607, all landed): `net.PacketConn`
  semantics over routed hops, each packet sealed with ChaCha20-Poly1305 plus anti-replay. Over the
  **QUIC transport (`squicr`)** they travel as real unreliable datagrams (RFC 9221): a late packet
  is dropped, never waited for. Over other transports, packets are carried reliably and in order,
  which is fine on one clean hop but stalls on loss.
- **UDP port forwarding** (`pkg/visor/udp_bridge.go`, `forwarded_ports.json` with the `udp` flag):
  a local UDP port tied to a peer's UDP port over a datagram route.
- Skywire's own voice design says the same: media on datagram routes, never on a raw internet path (`docs/skychat-voice-rfc.md`).

A browser can't speak Skywire, but it speaks TURN. So:

```
Alice's browser ──UDP── 127.0.0.1:<fwd> ═══ datagram route (squicr) ═══ Bob's node: TURN :3478 ──UDP── Bob's browser
   iceTransportPolicy: "relay", TURN = the forwarded port                    Bob's browser uses the same TURN locally
```

- Bob's node runs TURN (the suite already has a TURN secret). Alice's node forwards one local UDP
  port to Bob's TURN port over Skywire. Alice's browser uses only that TURN server, with relay-only
  ICE, so no media touches the open internet. TURN relays between the two allocations on Bob's machine.
- All TURN traffic for one client goes to the server's single listening port, so one forwarded port is enough.
- Media stays WebRTC end to end: DTLS-SRTP inside the Skywire encryption, and the NESS identity
  signature on the fingerprint still applies.
- **Bandwidth for HD:** 720p30 about 1.5–2.5 Mbit/s, 1080p30 about 3–4.5 Mbit/s each way, plus
  audio. Each hop of the route must sustain that. Prefer one hop over a direct `squicr` (or `sudph`)
  transport between the two visors; the suite should check route latency and throughput before
  offering HD and fall back to 720p or 480p.
- **Option:** direct IP (LAN, Yggdrasil, the Skywire VPN) when both sides allow it. It's faster to
  set up but the media then leaves the mesh. The operator chooses.

### HTTPS for the camera, from Skywire itself

Skywire's resolver mints certificates for `*.skynet` and `*.dmsg` from a local CA
(`pkg/skynetca`), so `https://<pk>.skynet:<port>/voip` is a secure context **at the top level**.
The camera works there, unlike in the skywire.dev tab (an iframe without camera permission). On
the tablet this needs a native visor or the Skywire VPN router, not the browser visor.

## RFC 1035: names for Skywire keys

A 66-character key is hard to read out on a call. Two DNS servers already exist, and the work is to join them:

- **Skywire's mesh DNS** (`pkg/vpnrouter/meshgw/dns.go`, miekg/dns): answers `<pk>.skynet` and
  `<pk>.dmsg` with a leased synthetic IPv4 that the VPN router tunnels to that key. Any unmodified
  program can then connect by name. It has one handler per zone, so adding a zone is a small change.
- **EmcDNS** (in emercoind): an RFC 1035 server for Emercoin `dns:` records (A, AAAA, CNAME, MX,
  NS, PTR, SRV, TXT, NAPTR), signed with `SIG=` when the zone requires it.

The bridge: an EmerDNS name carries standard records that point at the key:

```
dns:alice.ness   CNAME=<pk>.skynet
                 TXT=nessid=<P-256 identity key>
                 SRV=_turn._udp|0|0|3478|<pk>.skynet
                 SIG=<signature, for a signed zone>
```

- The mesh DNS gets a handler for the EmerDNS zones that asks the local emercoind and follows the
  CNAME into its own `.skynet` handler, so `alice.ness` resolves straight to a tunnel to Alice's visor.
- The suite does the same lookup itself (`name_show dns:alice.ness`) for contacts and dialing.
- The `nessid` TXT lets the caller check that the NESS identity matches before ringing.

## Gateway to phone numbers (optional, SIP + ENUM)

Only for calls to or from people with a phone number or SIP phone. Checked in emercoin/emercoin
69273be, `src/emcdns.cpp`:

- **Records:** `enum:<ITU-T digits>:<n>` with lines `SIG=ver:<verifier>|<signature>`,
  `TTL=<seconds>`, `E2U+sip=<order>|<pref>|!^(.*)$!sip:\1@host!`.
- **Verifier:** NVS `ver:<name>`. Its owner address signs, and its value can carry a revocation list (`SRL=`).
- **DNS:** `emcdns=1`, `emcdnsallowed=…$enum` (signed zone) or `~enum` (open), `enumtrust=ver:<name>`.
  Emercoin then answers NAPTR queries itself, so Kamailio's `enum` module or Antisip can use it as a plain DNS server.
- **ness-enumer** already reads and writes these records and has the Kamailio route and an SMS gateway for verifying numbers.
- A browser-to-phone call needs rtpengine on the node to turn DTLS-SRTP into plain RTP.

## Build order (each step works on its own)

1. **Relay** *(main work)*: `/api/voip/relay` on the mesh listener (offer, answer, ICE, hangup);
   the outbound client through the visor's resolving proxy; contacts keyed by Skywire key; ringing
   only for known keys.
2. **HD media over Skywire**: TURN on each node, the UDP forward to the callee's TURN over a
   datagram route, relay-only ICE, prefer a direct `squicr` transport, HD only when the route can carry it.
3. **Names (RFC 1035)**: the EmerDNS zone handler in Skywire's mesh DNS (an upstream change to
   skycoin/skywire), plus `dns:<name>` publish and resolve in the suite.
4. **Phone gateway** *(optional)*: ness-enumer + Kamailio + rtpengine, with EmcDNS answering ENUM.
