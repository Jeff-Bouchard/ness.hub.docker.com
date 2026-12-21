# Alex's design articles: what the hub must follow

Source: Aleksej Sokolov (Alex), <https://ness-main-dev.medium.com/>, read on 2026-12-21 from the
author's RSS feed (`https://medium.com/feed/@ness-main-dev`), which carries the **10 newest** posts in
full. Medium refuses automated reads of article pages, so the older posts below are listed but **not
yet digested**. Each section gives the article's rules as written, then what it asks of this hub.

## Not yet read (older posts the feed does not carry)

| Article | URL |
|---|---|
| Nodes | https://ness-main-dev.medium.com/nodes-b1391ad5e607 |
| Microservices | https://ness-main-dev.medium.com/microservices-d56eb8021112 |
| Public Key Infrastructure (PKI subsystem) | https://ness-main-dev.medium.com/public-key-infrastructure-da78a9ab58ed |
| Token authentication (part 1) | https://ness-main-dev.medium.com/token-authentication-5683eecc7b30 |
| Token authentication complete (part 2) | https://ness-main-dev.medium.com/token-authentication-complete-3ae633c9a75e |

The profile links suggest about 20 posts in all; any others are also still to read.

Code Alex links from these articles: `NESS-Network/NessNode`, `NESS-Network/PrivatenessTools`,
`Alex014/PrivateNode-WebFace`, `Alex014/Service-Controller`, `Alex014/PrivateBlog`, `ipfs/ipget`.

---

## 1. Addition to nodes (2026-04-27)

Three node types:

- **Crypto-device**: "a GPG on a device", like a Trezor. **No internet connection**; you carry it.
  Generates cryptographic keys, stores them and signs data with them (PKI subsystem); may store other
  vulnerable data. The keypair, once generated, **must be registered in the Emercoin wallet**.
  Connects by USB cable or Bluetooth (Bluetooth to reach a smartphone) and has a web interface reached
  from a browser. Inside: Privateness Tools with a web interface.
- **Personal node** (also called Private Node): your always-on device at home, for Privateness Wallet
  (payments), Emercoin Wallet (storage), file sharing, websites in IPFS, a private blog and third-party
  apps. **No access from outside the LAN**; only the blockchains (NESS, Emercoin) and the torrent
  network (IPFS) reach the internet. Reached from the LAN through its web interface. **Stores only the
  public part of a keypair.** Connects by RJ45 or Wi-Fi. Inside: the applications, a service controller
  (connected to systemd) and a web face.
- **Service node**: sells microservices to clients; connects to the internet or a DPN (Tor, I2P,
  Yggdrasil, …) directly. Files service under construction.

**For the hub:** the Pi image and native install are the personal node. Its console must stay
LAN-only (the Skywire pairing path is the exception to check against this rule), and it must never
hold a private key that the client or crypto-device should hold.

## 2. Dockerization (2026-06-12)

Two kinds of users: **service provider** (owns NESS services) and **client** (uses them). A client
needs at least a personal node, but a separate device costs money and some networks allow only one
device. Docker answers that: no device to buy, runs on almost any OS (Linux default; Windows; Mac;
Android without root). Drawback: keys are safer **outside** the main device, so a separate device keeps
the advantage for key storage.

**For the hub:** Docker/Podman deploy is the "personal node without a device" path; document that
keys belong on a separate device when one exists.

## 3. Emersite (2026-06-12)

A website in IPFS with its **sitemap in Emercoin NVS**.

- Every page, image, etc. is an IPFS file; links inside HTML use `ipfs://<hash>`.
- NVS name: `worm.emersite.<sitename>`; value: the sitemap in `<WORM>` format.
- Link to a site: `nsite://sitename`. Link to a resource: `nsite://emersite/<hash>`.
- Sitemap shape:

```xml
<worm>
  <site>
    <title>Emersite</title>
    <description>Hello world from emersite !</description>
    <keywords>Hello,world</keywords>
    <sitemap>
      <page url="ipfs://..." description="Main page" keywords="Main,page">Main page</page>
      <folder name="Folder 1"></folder>
      <folder name="Sub folder">
        <page url="ipfs://..." description="Page inside folder" keywords="one,two">Page inside folder</page>
      </folder>
    </sitemap>
  </site>
</worm>
```

(The article's own sample has typos: `<sitemeap>`, `<keywords>…</description>`, an extra `</folder>`;
the block above is the evident intent.)

## 4. Memorandum of free internet (2026-07-12)

Principles: support publicity, privacy, and freedom of creative and productive collaboration.
Privacy = the right to anonymity and private communication for any entity (human, cyborg, device,
software, neural network), and therefore the right to **any kind of encryption**. Publicity = the
right to be heard, freedom of knowledge, transparency of law and contracts. Decentralized services
(no central authority, no intermediaries: cryptocurrency, blockchain, torrent) are the basis of free
communication; centralized communication will always be controlled. Open source = publicity +
creative collaboration; cryptocurrency = decentralized productive collaboration.

Adoption: place the text in a public place with your name. Amendment rules: every later version
contains the first one unchanged in meaning; authors of additions name themselves; a new version has
a readable, meaningful name (and a description if large); it applies to whoever publishes it with
their name.

**For the hub:** no central service may be required for a node to work; any change that adds one
contradicts this.

## 5. Blockchain and its role (2026-08-23)

The blockchain is the **glue**: a container of links to all kinds of data.

- **WORM** = "World Object MaRkup language", HTML for data: a collection of objects, real-world
  (human, location, product) or cyber (user, server, encrypted data).
- **Entity** = an object with a **keypair**. With it, an entity **owns** other objects and entities
  (electronic signature) and **sends encrypted messages** to other entities (public-key encryption).
- Small WORM files live **in Emercoin**; big ones in a torrent network (**IPFS**).

**For the hub:** an identity on the chain (chain_identity) is a WORM *entity*: a keypair whose public
part is published in Emercoin NVS, that signs what it owns.

## 6. Token authentication: final cut (2026-10-18)

"Pay for registration": no CAPTCHA, no OAuth, no two-factor.

- Tokens are generated on request, **never stored**: a token is checked by its signature.
- **Burnable**: unpaid within `BURN_TIME` (5 minutes suggested) it is burned.
- A token holds: cryptocurrency **address**, **unix timestamp** (creation), **random data**,
  **signature**.
- **SLOT** = the signature of (address, timestamp, random data); it is the registered user's access
  key once the token is paid and checked.
- Addresses are **pre-generated** ("as many as better", `BURN_TIME * 2` suggested), kept in the
  wallet and in a JSON file, each with the timestamp of the token using it:
  - new token → takes an address not used by any unburned token;
  - address older than `BURN_TIME` → free again; younger → in use;
  - token shown to the user → its address's timestamp is renewed to now;
  - token paid and `check()`ed → the address is **deleted** from the list and the user's SLOT is
    created.
- Pay but never check → you paid someone else's token. No free addresses left → someone is
  brute-forcing.

## 7. Node and client communication (2026-11-17)

Client ↔ service node is solved (public keys in the blockchain; tokens). Client ↔ **personal node**:
the client needs a place for its keypair, ciphers, tokens and other sensitive data, and access to
Emercoin (NVS read/write) and NESS (payments). Rejected: SSH (safe, inconvenient), copy-paste via the
node's web UI (unsafe, inconvenient). Chosen: **UI on the client, HTTP where every request and
response is encrypted and signed with public-key cryptography.**

Initialization:

1. The client generates a keypair for talking to the personal node.
2. The user copies the client's public key.
3. The user logs into the personal node through the standard SSH gateway.
4. Runs `generate_keypair.sh` on the personal node.
5. Runs `add_pubkey.sh <client pubkey>` on the personal node.

Each exchange:

1. Client reads the personal node's public key and keeps it in memory.
2. Client encrypts the message with the node's public key, signs everything with its own key, and
   wraps it as JSON.
3. Node verifies the signature with the client's public key; if valid, decrypts with its private key.
4. Node answers in the same JSON form: encrypted to the client's public key, signed with the node's
   private key.
5. Client verifies with the node's public key and decrypts with its private key.

## 8. Services and tokens (2026-11-21)

**"Blind Service, Smart Client"**: the service does simple work and does not know what the client
does; all logic (encryption, decryption, search, rendering) runs on the client.

- **File service**: touch, upload, download, delete. One token type: time token. Every file can be
  downloaded by anyone with its link; the file tree lives on the client.
- **Mail service**: send, read. Time token for slot registration; **payment token** per message sent
  (spam protection). One or more message containers, reached by the registration slot; writing needs
  registration slot + payment slot. Messages may be anonymous or signed and addressed to any user
  registered in the blockchain. Bots like Telegram bots are possible.

Tokens:

- **Time token**: for registration/subscription; timestamp = registration time; address receives the
  payment. Validity:
  `if (sum > ((timestamp - token.timestamp) / seconds_in_day) * price_of_day) subscription_is_valid = true`
  where `sum` = incoming NCH (coin hours) to `token.address`.
- **Payment token**: for products, traffic, any service, also beyond services.

Terms: **Token** = NESS address + data + random data + timestamp + signature of all of them.
**Slot** = the signature part of a token, usable in a URL. **Container** = storage for files,
messages, other data, reached by slot.

## 9. Personal node (2026-12-12)

"The core of the whole system."

- **OS: Alpine Linux** (small, low memory, many architectures including RISC-V, well documented).
- **Packages:** Emercoin, Privateness, Privateness Tools = 3 packages + **1 meta-package** installing
  all, integrated with Alpine's **OpenRC**. The meta-package holds a **Python script that installs and
  checks** the child packages.
- **Distribution: IPFS** (no costly hosting; content hash built in), downloaded with **ipget**.
- **Four encryption layers:**
  1. client ↔ personal node
  2. client ↔ service node
  3. client data stored encrypted inside a service node
  4. user ↔ user (through service nodes or otherwise)

  ed25519 is enough for layer 1; post-quantum **ML-KEM and ML-DSA** for layers 2 and 4; **AES-256**
  for layer 3; future ciphers must be pluggable. (The article's text says "for layer 1, 2 and 3 we
  need post-quantum"; with the rest of the paragraph the meaning is: layer 1 ed25519, layers 2 and 4
  ML-KEM/ML-DSA, layer 3 AES-256.)
- **Public key exchange:** same 5 steps as §7; can be automated in the client with **paramiko**.
- **Commands** (three groups): Emercoin blockchain; NESS blockchain; client secure storage (the client
  stores, lists and deletes its own records: keys and other client data).

**For the hub:** the hub today targets Debian/Raspberry Pi OS with systemd and its own installers,
from GitHub. Alex's direction is Alpine + OpenRC + IPFS packages. Those are two different install
paths; deciding whether the hub follows, offers both, or differs on purpose is an open decision.

## 10. Messages (2026-12-20)

Messages in `<WORM>` format, exchanged by anyone (humans, devices, entities), stored anywhere
(blockchain, e-mail, messenger, mail service). Only the client encodes/decodes; carriers do not need
to know the content.

Fields: **From** (user, device, anything), **To**, **ID** (unique), **Reply** (another message's ID),
**Time** (Unix timestamp, UTC, creation), **`<body>`** (may be encrypted), **`<signature>`** (of
`<body>`).

---

## Checklist for the hub (to verify against the code)

- [ ] Console and personal-node services LAN-only; only chain + IPFS traffic leaves the LAN (§1).
- [ ] Personal node holds public keys only; private keys on client / crypto-device (§1, §2).
- [ ] Client ↔ node protocol: signed+encrypted JSON over HTTP; `generate_keypair.sh`,
      `add_pubkey.sh <pubkey>` via the SSH gateway (§7, §9).
- [ ] chain_identity = WORM entity: keypair, public part in Emercoin NVS, signs what it owns (§5).
- [ ] Token/SLOT rules: burnable tokens, `BURN_TIME`, pre-generated address pool in wallet + JSON,
      `check()` deletes the address and creates the SLOT (§6); time-token subscription formula on NCH
      (§8).
- [ ] Blind service / smart client: file service (touch/upload/download/delete), mail service
      (send/read, payment token per message) (§8).
- [ ] Emersite: `worm.emersite.<site>` NVS sitemap, `ipfs://` and `nsite://` links (§3).
- [ ] WORM message fields From/To/ID/Reply/Time/body/signature (§10).
- [ ] Encryption layers: ed25519 (1), ML-KEM/ML-DSA (2, 4), AES-256 (3), pluggable ciphers (§9).
- [ ] Decision: Alpine + OpenRC + IPFS meta-package path (§9).
- [ ] Read and add the 5 older articles listed at the top.
