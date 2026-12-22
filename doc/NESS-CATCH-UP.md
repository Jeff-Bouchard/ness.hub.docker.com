# NESS on Skycoin develop: map and catch-up strategy

Status: proposal, 2026-12-22. No hub code has been changed yet.

**Recommendation:** stop maintaining a NESS copy of Skycoin. Run unmodified Skycoin at a pinned `develop`
commit, with one NESS configuration file. Catching up then means changing one commit number and passing one
test on the real chain.

## 1. The Privateness universe

The authority is the Emercoin NVS record
[`dpo:PrivateNESS.Network`](https://explorer.emercoin.com/name/dpo%3APrivateNESS.Network). It ends with
`Anything-else-must-be-considered-invalid`. What contradicts it is not NESS.

| Part | What the record says | State on 2026-12-22 |
|---|---|---|
| Chain identity | genesis address, publisher public key, genesis signature | identical to the configuration tested here |
| Code | `github.com/ness-network` | node code is Skycoin of November 2021 plus names and parameters |
| Peers | `nodes.privateness.network/blockchain/peers2.txt` | up, lists 3 peers |
| Wallet nodes | `ness.magnetosphere.net` | up, **already runs Skycoin 0.28.8** |
| | `mobile.privateness.network` | **redirects to the blog, not a node** |
| Explorers | `ness-explorer.magnetosphere.net`, `explorer.privateness.network` | the second redirects to the first |
| DNS | 198.245.62.172, 154.16.118.97, 192.243.100.192; TLDs in `ness:dns-reverse-proxy-config` | not checked |
| Exchange, faucet | `exchange.ness.cx`, `nvs.ness.cx`, `faucet.ness.cx`; XBTS pairs | not checked |

How the parts fit:

```
Emercoin NVS / EmerDNS      who is who: the dpo record, names, keys, DNS
        |
NESS chain                  value: NESS (165,000,000, fixed) and coin hours (NCH)
        |                   P2P 6006, API 6660 (466xx inside the hub)
NESS node API  ------------ used by: NESS Suite, Skywire tab wallets, NessNode, 1-NESS, explorers
        |
Hub (this repository)       deploys all of it: Docker, native, Raspberry Pi image
        |
Skywire, Yggdrasil, I2P, LBRTYnet      transport
```

Only the NESS node changes in this plan. Everything that uses its API stays: develop adds routes and
removes none of those the old node had.

## 2. The gap, measured

- NESS left Skycoin at `9ca7016bd` (2021-11-09). Develop is 927 commits further.
- NESS has 36 commits of its own. They change parameters, names and import paths. **None changes a consensus rule.**
- Develop runs any Skycoin-family coin from a file: `FIBER_TOML=ness.toml skycoin daemon`.
- The node at `ness.magnetosphere.net` already does this, 4 commits behind the develop head, connected to four
  `privateness:0.27.1` peers at the same height.

So there is nothing to port. The gap is a configuration file and a deployment.

### Two wrong lines left from the 0.27.1 catch-up

| File in `ness-network/ness` | Now | Correct | Effect |
|---|---|---|---|
| `src/fiber/config.go` burn factor | 5 (20%) | 20 (5%) | none today: that file is not compiled into the node |
| `fiber.toml` `max_coin_supply` | 330e6 | 165e6 | **live: `/api/v1/coinSupply` announces a maximum of 330,000,000** |

## 3. What was tested

Develop at `ebdcbea74` with the configuration of section 5.

| Check | Result |
|---|---|
| Real NESS chain, blocks 1 to 2566 (2,574 transactions), through develop's validation | all accepted, every block hash equal |
| Genesis block hash and the real publisher signature on it | equal, valid |
| Unspent outputs after the replay, compared with the live node | 2,353 on both, identical, sum 165,000,000.000000 NESS |
| Every real transaction against 5% burn, 6 decimals, no locked address | all comply |
| Tampered copies of a real block | 7 of 7 refused |
| Full develop node on the replayed chain, compared with the live node | same head, same balance and transaction sampled; maximum supply 165M instead of 330M |
| Old node 0.27.1 and develop connected, each as publisher (test chain) | same blocks both ways |
| Develop opening a 0.27.1 data directory (test chain) | works in place |
| Old node opening that directory afterwards | **refuses**; works on a backup made before |
| `ness-suite/tests/nessnode-live-test.sh` against develop | 21 of 21 |
| Build for arm64 and armv7 | pass |

Not tested: a physical Raspberry Pi, the hub's own images and installer with the new node, a direct
connection from the test machine to the public peers (port 6006 was not reachable from it), and the real
publisher. The node API does not return publisher signatures, so the replay did not check them on blocks 1 to 2566.

## 4. Ways to catch up

| | Work now | Work at each Skycoin update | Verdict |
|---|---|---|---|
| **A. Stock Skycoin + one NESS file** | small: hub build and flags | change the pin, run the replay | **recommended** |
| B. Rebase the 36 NESS commits on develop | large: a trial merge gives 492 conflicts, 273 in Go files | conflicts again | rejected: heavy work to keep parameters a file can hold |
| C. Regenerate a NESS repository with `newcoin` | medium | regenerate and review | rejected: still a code base of our own, for no rule of our own |

What A gives up: the program is called `skycoin`, not `privateness`. The hub keeps `privateness` and
`privateness-cli` as the commands people type, and the node still announces itself as `privateness`.

## 5. The one NESS file

`fiber.toml` of `ness-network/ness`, with its 200 distribution addresses unchanged and these lines changed or added
(`peer_list_url` was not part of the tests, which ran without public peers):

```toml
[node]
coin_name = "privateness"          # without it the node announces itself as "skycoin", as the live one does
version_url = "https://privateness.network/blockchain/version.txt"   # the old key "version" is ignored
bip44_coin = 8000
price_ticker_id = "ness-privateness"
price_ticker_source = "coinpaprika"
peer_list_url = "https://nodes.privateness.network/blockchain/peers2.txt"   # was http; https as in the record
data_directory = "$HOME/.privateness"

[params]
max_coin_supply = 165e6            # was 330e6; the total is 165M and never changes
initial_unlocked_count = 200       # was 100; redemption is over, nothing is locked
unlock_address_rate = 0            # was 100
user_burn_factor = 20              # 5%
user_max_decimals = 6
```

## 6. Rollout

Each step can be stopped or undone without touching the next.

1. **Hub.** Add the file above, build Skycoin at the pinned commit in `privateness/Dockerfile` and
   `privateness/ness-node-setup.sh`, and change flags from `-flag` to `--flag`. Remove the old GUI files and the
   `USER_BURN_FACTOR` / `USER_MAX_DECIMALS` variables: the file sets both. Adapt `privateness-cli`,
   `lib/doctor.sh` and the Pi image. Develop needs Go 1.27.4 or newer, so native and Pi installs should get a
   prebuilt binary.
2. **Automatic backup.** The installer copies the chain directory before the new node first opens it. The old
   node refuses a database that develop has opened, so without the copy it must download the chain again.
3. **Replay test in the repository.** It downloads the real chain and replays it on the pinned commit. The pin moves
   only when every hash is equal.
4. **Public followers**, one at a time: back up, upgrade, wait for the same head as the others. The live node
   sees 151.80.37.6, 167.114.97.165, 179.61.232.155 and 198.245.62.172 on 0.27.1. One of them may be the
   publisher: identify it first and leave it for step 5. Start with `ness.magnetosphere.net`, which only needs
   `max_coin_supply` and `coin_name` corrected.
5. **Publisher last.** Stop the old one, back up, start the new one with the same key. Never run two publishers
   at once. Followers of either version keep following.
6. **Clean up.** Restore a node behind `mobile.privateness.network` or remove it from the record, bring
   `peers2.txt` in line with the peers that answer, and mark the old node code in `ness-network/ness` as retired.

After that, a Skycoin update is: change the pin, run steps 1 and 3, release.

## 7. Later, as separate decisions

Develop offers these. None is needed to catch up, and all are off by default.

- **Post-quantum block signatures** (ML-DSA-44, from a chosen block): older nodes keep following. This fits the
  project's stated direction best.
- **Several block signers** instead of one publisher key: removes the single point of failure. Old nodes only
  accept the one publisher key, so every node must be upgraded first.
- **Post-quantum addresses:** a hard fork, so only once no 0.27.1 node is left.
