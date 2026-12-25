# The NESS link, our own relays, and the cut test

Steps 1 and 2 of [SMARTHOLDEM-XBTS.md](SMARTHOLDEM-XBTS.md), built 2026-12-25.
**The code is in the hub. No public relay runs yet, and the Emercoin record does not name one yet.**

## What the link does

Two hubs behind home routers cannot reach each other's NESS node. `ness-link` (`ness-link/`) joins their NESS peer
ports: directly when the routers allow it, over one of our relays when they do not. It is a second road beside
Skywire. NESS works without it.

- **Nobody else is involved.** It uses the open library [iroh](https://github.com/n0-computer/iroh) 1.7.0 with all of
  its makers' servers left out. It contacts only the relays and hubs named in Emercoin or in your `.env`, by
  address: no DNS, no account.
- **A relay cannot read or change anything.** Traffic is encrypted from hub to hub. A relay does see which hub ids
  talk, from which addresses and how much. Each relay is known by the checksum of its own certificate, so nobody can
  stand in for it.
- **Another hub gets your NESS peer port and nothing else.** The program runs as a user of its own, without rights.
  A separate process reads the record from Emercoin, because Emercoin's password also opens the wallet.

## The two lines in the record

Hubs find relays and each other in `dpo:PrivateNESS.Network`, read from their own Emercoin node:

    NESS-link-relays=<ip>:46670/<checksum>, <ip>:46670/<checksum>
    NESS-link-nodes=<link id>@<ip>:46671, <link id>

An id without an address is a hub behind a home router. A wrong entry is left out and reported; the others still
work. The record is not used while Emercoin is catching up, or after the name has expired.

## Be a relay

You need a public address, with port 46670 open for TCP and UDP. Use at least two relays, run by different people
at different providers: when one is lost, the links move to the other (45 s in the test).

1. In `.env`: `NESS_RELAY=on`
2. Without Docker: `./deploy-ness.sh`, accept the build. With Docker: `./menu`, start `ness-relay` and `ness-link`.
3. Print this machine's lines for the record. Without Docker:

   ```bash
   ./ness-link/ness-link-setup.sh lines
   ```

   With Docker, the checksum and the link id:

   ```bash
   docker exec -u 1000 ness-relay ness-link relay-id
   ```

   ```bash
   docker exec -u 1000 ness-link ness-link id
   ```

A relay takes up to 500 hubs and passes at most 512 KB/s for each.

## Use the link

Once the record names a relay or a hub, `./deploy-ness.sh` offers to build the link (3 minutes on a PC; expect half an
hour or more on a Raspberry Pi) and `./menu` shows it. To link two hubs without the record, put the other hub's id
into `NESS_LINK_NODES` and a relay into `NESS_LINK_RELAYS` in `.env`.

```bash
./ness-link/ness-link-setup.sh status
```

`NESS_LINK=off` keeps it off. `./ness-link/ness-link-setup.sh remove` takes it off the machine; its keys stay.

## The cut test

```bash
./cut-test.sh
```

It starts two hubs from `docker-compose.yml` in a sealed network, where they reach each other and nothing else, and
prints one line per part: works, or does not and why. The exit code is the number of parts that do not work, so a
release can fail on it (`.github/workflows/cut-test.yml` runs it for every `v*` tag). Your own hub is not touched.

### Result, 2026-12-25: 7 of 12 parts work

| Part | | What was checked, or what is wrong |
|---|---|---|
| LBRTYnet | works | the hubs find each other, on one local network |
| Emercoin | works | hub B reads a name that hub A registered (test chain) |
| Entropy | works | the feeder is seeded and bound to its own Emercoin node |
| NESS Suite | works | the console answers and loads nothing from outside |
| NESS link | works | the hubs meet over hub A's relay, found in the record |
| NESS node | works | a payment made at hub B is in a block on both hubs |
| DOOM | works | the lobby answers and loads nothing from outside |
| DNS | **does not** | logs in to Emercoin with a fixed default password; Emercoin's own DNS (5335) is not switched on |
| SSH gateway | **does not** | the image cannot be built: the C headers (`libc6-dev`) are missing |
| Skywire | **does not** | starts `skywire-cli`, which the installed release no longer contains |
| Yggdrasil | **does not** | looks for its configuration in the wrong place; has no network device and no peers |
| I2P | **does not** | the image cannot be built: Debian 11's security packages have left the server it uses |

These five are broken in Docker with the internet on as well: the cut found them, it did not cause them.

The hubs also asked for these outside hosts, in vain: the five fixed NESS peers on port 6006,
`nodes.privateness.network`, `explorer.privateness.network`, `ness-explorer.magnetosphere.net`, and about 120 STUN
servers of strangers, which Emercoin asks for its own address at every start.

### What the cut test does not cover

The install without Docker, installing and updating with no outside hosts, phones, login at the SSH gateway, and
Emercoin's main network (the test uses a private chain, so Emercoin's DNS seeds do not show up).

## Tests of the link

Two homes in separate networks, each behind its own NAT router, sealed from the internet:

| Check | Result |
|---|---|
| Ordinary routers | direct link; 2,566 blocks within 16 s; still up after the relay is stopped |
| Routers that prevent a direct link | link over the relay |
| … then that relay is stopped | back over the second relay in about 45 s |
| A hub's NESS node stops for 18 s and starts again | it has its peer again after 12 s |
| Wrong relay checksum in the record | refused, no link |
| Anyone else contacted | nobody |
| Build with the network off, 900 MB of memory, no swap | works, 9 minutes |

Not tested: real home routers, a relay on the real internet, many hubs at once, a real Raspberry Pi, the ARM builds,
a rebuilt Pi image, and the GitHub workflow.
