# SmartHoldem and XBTS in the NESS stack: strategy

Status, 2026-12-25: **steps 1 and 2 of section 6 are built** ([NESS-LINK.md](NESS-LINK.md)); no public relay runs yet.
Everything else is a proposal.

**Highest rule:** full-stack independence as operational property.

**Recommendation:** take the open parts, run our own copy of each, and depend on none of their servers. Start
with the NAT traversal: it is the part NESS gains most from, and it is proven below on the NESS chain.

## 1. The rule as a test

"Operational" means it is measured, not claimed. A part may join the stack only if every answer is yes:

| # | Question | How it is checked |
|---|---|---|
| 1 | May we run it, change it and offer it to others? | its licence, read in full |
| 2 | Can we build it ourselves from a pinned source? | build with the network off after the download |
| 3 | Does it work when every host we do not run is unreachable? | the cut test: two hubs in a sealed network |
| 4 | Do we hold all the keys it needs? | no account, no key or token issued by someone else |
| 5 | Does NESS keep working when the part is removed? | stop it, run the hub's checks |
| 6 | Can we take our data out? | export, then import in a fresh copy |

A part that fails can still be linked to or used by choice. It cannot be something the hub needs.

## 2. What they have, and what to do with it

| Their part | What it is | Licence | Verdict |
|---|---|---|---|
| **Native NAT** | [iroh](https://github.com/n0-computer/iroh), an open library by n0-computer: direct connections where possible, a relay otherwise | MIT / Apache-2.0 | **take it from its source, with our own relays** |
| **Chain node** [sth-core-pq](https://github.com/smartholdem/sth-core-pq) | Rust, 21 delegates, 8-second blocks, tokens and a market in the chain | Apache-2.0 | **optional module**, off by default |
| **Own chain in one command** (`sth-core init newnet`) | a separate network with its own keys | Apache-2.0 | a laboratory for tokens and markets; never the home of NESS |
| **web4** ([NETFORY](https://github.com/smartholdem/netfory)) | hosting, messages, storage, dVPN | BSL 1.1 until 2030-08-10 | **fails question 1 for a hub.** The licence excludes offering others a competing hosting, messaging, storage or peer-to-peer transport service, and the hub offers all four. Needs a written grant |
| **XBTS listing** | exchange pages on the BitShares chain; pairs are named in `dpo:PrivateNESS.Network` | BitShares node: open source | **keep, for trading only** (section 5) |
| **Post-quantum second signature** | ML-DSA-44 beside the normal key | Apache-2.0 | nothing to import: Skycoin develop has ML-DSA-44 for block signatures |

## 3. What was tested

Each test ran in a sealed container with no network card to the outside. The homes were separate network spaces
behind their own NAT routers, and neither could open a connection to the other.

| Check | Result |
|---|---|
| Build `sth-core` 0.31.0 with the network off | passes, 633 s on 3 cores, 31 MB program |
| `sth-core init newnet` with no network | makes blocks on its own, 88 MB of memory |
| Two SmartHoldem nodes at two homes, our own `iroh-relay`, our own first contact | same blocks on both |
| … then the first-contact node is stopped | both go on, through our relay |
| … then our relay is stopped too | the follower stops: the relay was the only link |
| **Two NESS nodes at two homes, joined only by our own relay** | **all 2,566 blocks arrive within 15 s, same head hash** |
| A NESS chain copy without valid publisher signatures, sent the same way | refused at block 1 |

For the NESS test the tunnel was n0-computer's `dumbpipe`, changed in one place so that it uses our relay instead
of theirs. The real blocks were re-signed with a throwaway key, because the public API does not return the
publisher's signatures.

Not tested: a direct connection between the homes (all traffic used the relay, which had no TLS certificate and so no
address discovery), real home routers, load, phones, and SmartHoldem's main network from a node of our own.

One finding: when relays are on, `sth-core` always keeps two of its makers' relays in its list, next to ours.
It works without them, but no setting removes them.

## 4. Ways to do it

| | What NESS gets | Against the rule | Verdict |
|---|---|---|---|
| A. Join their network as it is | everything at once | their relays, seed nodes, snapshots and trackers become ours; web4 licence | rejected |
| **B. Open parts, our own copies** | NAT traversal now; their chain and market as an option | passes; each part can be removed | **recommended** |
| C. Copy everything into a NESS code base | full control on paper | we would maintain a fast-moving code base alone, the trap the NESS node has just left | rejected |

## 5. Trading without depending on it

- **XBTSX.NESS is not NESS.** It is a token on BitShares that a gateway promises to exchange for NESS. Whoever holds
  it trusts the gateway. The wallet must say so, and the hub must never hold funds in it on its own.
- **Read the market ourselves.** Prices and orders come from the BitShares chain, so our own BitShares node can serve
  them. Any public node works in the meantime.
- **The way out is a swap without a custodian,** first NESS to EMC. Half of it is shown: with Skycoin's own code, coins
  on an address made from two people's half keys cannot be spent with one half, and can with both. Emercoin enforces the
  time locks the other side needs. The part that reveals one half exactly when the EMC is taken (adaptor
  signatures) is not built and needs review by a cryptographer before any real coin is used.

## 6. Order of work

Each step stands alone and can be undone.

1. **Cut test in the hub.** *(built: `./cut-test.sh`)* Two hubs, every outside host blocked, one line per part: works or does not. It turns the
   rule into something a release can fail.
2. **NESS relays and a NESS link.** *(built: `ness-link/`; the relays and the lines in Emercoin are still to come)* Our own `iroh-relay`, on at least two servers with different operators, and a small
   program in each hub that carries the NESS peer port through it. Node ids and relay addresses are published
   under NESS names in Emercoin, so no outside DNS is needed. Skywire stays; this is a second road beside it.
3. **Repair what fails in the hub today** (section 7).
4. **SmartHoldem node as an optional module:** pinned commit, light mode, our relays, n0 DNS off.
5. **Market view from our own BitShares node,** then the NESS to EMC swap on test chains.
6. **web4,** only after a written grant.

## 7. Where our own hub breaks the rule today

| Part | Depends on | Repair |
|---|---|---|
| Skywire | without another setting, `skywire-cli config gen` joins Skycoin's hosted discovery and routing services | make our own deployment the default; `skywire/testnet/` already describes one |
| NESS peers | one web address for the list, five fixed addresses | the NESS link finds hubs in Emercoin; the rest once the record names some |
| Emercoin | asks about 120 STUN servers of strangers for its own address at every start; DNS seeds | set or switch off; peers from our own list |
| NESS Suite | two fixed explorer addresses | read them from this hub's own NESS node |
| Skywire, I2P in Docker | need others outside: [the cut test's result](NESS-LINK.md#result-2026-12-26-11-of-13-parts-work) | our own Skywire directory; Yggdrasil peers of our own |
| Call and message alerts on phones | Google's push service, when it is configured | keep it optional; the app must work without it |

The first version of this list came from reading the configuration. The cut test added the last three rows.

## 8. What to ask SmartHoldem and XBTS

1. A written NETFORY grant for the NESS hub and those who run it.
2. A setting that removes the built-in relays from `sth-core`. The change is small and we can offer it to them.
3. For XBTSX.NESS: publish the NESS addresses that back it, and let several signers control the issuing account.
