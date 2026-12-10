# Privateness (NESS) in Skywire's wallet — the change for Skycoin

`privateness-coin.bundle` is a git branch for github.com/skycoin/skywire: one commit, `874eac02`, on
top of `develop` at `d5e264f0` (2026-12-09). It is the whole branch, ready to push and open as a pull
request; nothing to copy by hand.

```bash
git clone https://github.com/skycoin/skywire.git && cd skywire        # or your fork
git fetch /path/to/ness.hub.docker.com/upstream/skywire/privateness-coin.bundle privateness-coin:privateness-coin
git checkout privateness-coin
go test ./pkg/wallet/coins && go test ./pkg/visor -run Wallet
GOOS=js GOARCH=wasm go build -mod=vendor -tags "withoutsystray withoutgotop" -o /dev/null .   # the tab's wasm visor
```

## What it changes (4 files, +159 / -13)

- `pkg/wallet/coins/coins.go` — **Privateness** joins the registry as coin 2: symbol NESS, coin hours
  **NCH**, coinType `skycoin` (Skycoin's address, transaction and cipher formats: the browser signs it
  with the same skycoin-lite), browser-held keys (`serverWallets: false`), price from coinpaprika
  `ness-privateness`, explorer `https://explorer.privateness.network` (the node's own `fiber.toml`).
  New field `NodeBackend` (not sent to the browser): a coin's default node. New `OwnChain()`.
- `pkg/visor/hypervisor_handlers_wallet.go` — the node a skycoin-style coin's API goes to is chosen
  **per coin** (`walletCoinBackend`): `X-Skywire-Coin-Node-<id>`, then `X-Skywire-Coin-Node`, then the
  coin's `NodeBackend`, then, for Skycoin only, the deployment's Skycoin node. A coin on its own chain
  never falls back to the Skycoin node and ignores the Skycoin node named as the generic override (it
  would answer about another chain); with no node it answers **503 naming the coin**. The same handler
  runs in the tab's wasm hypervisor, so native and wasm behave the same.
- Tests: `TestPrivateness`, `TestNodeBackendNotServed`, `TestWalletCoinBackend` (7 cases + the 503
  through the handler); the registry tests now expect 3 coins.

Verified on this branch (2026-12-09): `go test ./pkg/wallet/coins` and `go test ./pkg/visor -run Wallet`
pass (11 wallet tests), `go vet ./pkg/wallet/coins` clean, the js/wasm build above succeeds.

## What it does not do yet

- `NodeBackend` for Privateness is empty: there is no public NESS node on the mesh yet. Any NESS hub
  offers one (`<its visor key>:46604`, read + inject only, `ness-suite/nessnode.py`); once a public
  one runs with `NESS_WALLET_MESH=open`, its address goes in that field.
- The wallet's Settings → Nodes must send the chosen node for the coin. The dashboard's wallet
  interceptor (not in this repository's Go code) sets `X-Skywire-Coin-Node`; per coin it can set
  `X-Skywire-Coin-Node-2`.
- Not run end to end in a browser: the wallet UI, a NESS balance read through the mesh, and an inject.
  The hub side was tested against a real NESS node (`ness-suite/tests/nessnode-live-test.sh`, 21 checks).

Found while doing this, for the NESS node itself (github.com/ness-network/ness at 9dd55e9): its API and
daemon import Skycoin's vendored `params` package, so without `USER_BURN_FACTOR=20 USER_MAX_DECIMALS=6`
in its environment `/api/v1/health` tells wallets Skycoin's values (burn factor 10, 3 decimals) instead of
Privateness's (20, 6). The hub sets both for its node (native unit and container).
