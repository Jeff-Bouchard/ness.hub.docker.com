// The gate for moving SKYCOIN_COMMIT: does this Skycoin still accept the whole NESS chain?
//
// Downloads the real chain from a public NESS node and runs every block through this Skycoin's own
// validation, with the hub's ness.toml. Every block hash and the final set of unspent outputs must be
// what the live network has. Run: privateness/ness-node-setup.sh replay
//
// The node API does not give the publisher's signatures, so they are checked on the genesis block only.
package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"time"

	"github.com/skycoin/skycoin/src/cipher"
	"github.com/skycoin/skycoin/src/coin"
	"github.com/skycoin/skycoin/src/fiber"
	"github.com/skycoin/skycoin/src/params"
	"github.com/skycoin/skycoin/src/transaction"
	"github.com/skycoin/skycoin/src/util/droplet"
	"github.com/skycoin/skycoin/src/util/logging"
	"github.com/skycoin/skycoin/src/visor"
)

type block struct {
	Header struct {
		Seq       uint64 `json:"seq"`
		Hash      string `json:"block_hash"`
		Prev      string `json:"previous_block_hash"`
		Timestamp uint64 `json:"timestamp"`
		Fee       uint64 `json:"fee"`
		Version   uint32 `json:"version"`
		BodyHash  string `json:"tx_body_hash"`
		UxHash    string `json:"ux_hash"`
	} `json:"header"`
	Body struct {
		Txns []struct {
			Length uint32   `json:"length"`
			Type   uint8    `json:"type"`
			Txid   string   `json:"txid"`
			Inner  string   `json:"inner_hash"`
			Sigs   []string `json:"sigs"`
			In     []string `json:"inputs"`
			Out    []struct {
				Dst   string `json:"dst"`
				Coins string `json:"coins"`
				Hours uint64 `json:"hours"`
			} `json:"outputs"`
		} `json:"txns"`
	} `json:"body"`
}

type outputs struct {
	Head struct {
		Seq uint64 `json:"seq"`
	} `json:"head"`
	List []struct {
		Hash    string `json:"hash"`
		Address string `json:"address"`
		Coins   string `json:"coins"`
		Hours   uint64 `json:"hours"`
	} `json:"head_outputs"`
}

func fail(format string, a ...any) {
	fmt.Printf("FAIL "+format+"\n", a...)
	os.Exit(1)
}

func must(err error) {
	if err != nil {
		fail("%v", err)
	}
}

func get(url string, v any) {
	c := http.Client{Timeout: 60 * time.Second}
	var err error
	for try := 0; try < 3; try++ {
		time.Sleep(time.Duration(try) * 2 * time.Second)
		var r *http.Response
		if r, err = c.Get(url); err != nil {
			continue
		}
		if r.StatusCode != http.StatusOK {
			err = fmt.Errorf("%s: %s", url, r.Status)
		} else {
			err = json.NewDecoder(r.Body).Decode(v)
		}
		r.Body.Close()
		if err == nil {
			return
		}
	}
	fail("%v", err)
}

// download gets the chain and the unspent outputs at the same head
func download(node, pubkey string) ([]block, outputs) {
	for try := 0; try < 3; try++ {
		var h struct {
			Pubkey     string `json:"blockchain_pubkey"`
			Blockchain struct {
				Head struct {
					Seq uint64 `json:"seq"`
				} `json:"head"`
			} `json:"blockchain"`
		}
		get(node+"/api/v1/health", &h)
		if h.Pubkey != "" && h.Pubkey != pubkey {
			fail("%s is not on the NESS chain (public key %s)", node, h.Pubkey)
		}
		head := h.Blockchain.Head.Seq
		var chain []block
		for s := uint64(0); s <= head; s += 100 {
			var p struct {
				Blocks []block `json:"blocks"`
			}
			get(fmt.Sprintf("%s/api/v1/blocks?start=%d&end=%d", node, s, min(s+99, head)), &p)
			chain = append(chain, p.Blocks...)
		}
		var o outputs
		get(node+"/api/v1/outputs", &o)
		if o.Head.Seq == head && uint64(len(chain)) == head+1 {
			return chain, o
		}
	}
	fail("the chain kept moving during the download: run it again")
	return nil, outputs{}
}

func (j block) signed() coin.SignedBlock {
	hash := func(s string) cipher.SHA256 { h, err := cipher.SHA256FromHex(s); must(err); return h }
	var b coin.SignedBlock
	b.Head = coin.BlockHeader{Version: j.Header.Version, Time: j.Header.Timestamp, BkSeq: j.Header.Seq, Fee: j.Header.Fee,
		PrevHash: hash(j.Header.Prev), BodyHash: hash(j.Header.BodyHash), UxHash: hash(j.Header.UxHash)}
	for _, t := range j.Body.Txns {
		x := coin.Transaction{Length: t.Length, Type: t.Type, InnerHash: hash(t.Inner)}
		for _, s := range t.Sigs {
			sig, err := cipher.SigFromHex(s)
			must(err)
			x.Sigs = append(x.Sigs, sig)
		}
		for _, i := range t.In {
			x.In = append(x.In, hash(i))
		}
		for _, o := range t.Out {
			c, err := droplet.FromString(o.Coins)
			must(err)
			a, err := cipher.DecodeBase58Address(o.Dst)
			must(err)
			x.Out = append(x.Out, coin.TransactionOutput{Address: a, Coins: c, Hours: o.Hours})
		}
		b.Body.Transactions = append(b.Body.Transactions, x)
	}
	return b
}

// forged are copies of a real block that must be refused, with their hashes made right again
var forged = map[string]func(*coin.SignedBlock){
	"one more droplet": func(b *coin.SignedBlock) {
		t := &b.Body.Transactions[0]
		t.Out[0].Coins++
		must(t.UpdateHeader())
		b.Head.BodyHash = b.Body.Hash()
	},
	"damaged signature": func(b *coin.SignedBlock) {
		b.Body.Transactions[0].Sigs[0][5] ^= 1
		b.Head.BodyHash = b.Body.Hash()
	},
	"unknown input": func(b *coin.SignedBlock) {
		t := &b.Body.Transactions[0]
		t.In[0][0] ^= 1
		must(t.UpdateHeader())
		b.Head.BodyHash = b.Body.Hash()
	},
	"wrong unspent hash": func(b *coin.SignedBlock) { b.Head.UxHash[0] ^= 1 },
}

func main() {
	if len(os.Args) != 3 {
		fail("usage: nessreplay ness.toml https://node")
	}
	conf, node := os.Args[1], os.Args[2]
	logging.Disable() // Skycoin's own log goes to stdout
	f, err := fiber.NewConfig(filepath.Base(conf), filepath.Dir(conf))
	must(err)

	// ness.toml: a misspelt key is silently a Skycoin default, so the values are checked, not the file
	n, p := f.Node, f.Params
	for what, ok := range map[string]bool{
		"5% burn (factor 20)": n.UnconfirmedBurnFactor == 20 && n.CreateBlockBurnFactor == 20 && p.UserBurnFactor == 20,
		"6 decimals":          n.UnconfirmedMaxDropletPrecision == 6 && n.CreateBlockMaxDropletPrecision == 6 && p.UserMaxDropletPrecision == 6,
		"165,000,000 NESS":    n.GenesisCoinVolume == 165e12 && p.MaxCoinSupply == 165e6,
		"no address locked":   len(p.DistributionAddresses) == 200 && p.InitialUnlockedCount == 200,
		"ports 6006 and 6660": n.Port == 6006 && n.WebInterfacePort == 6660,
		"name privateness":    n.CoinName == "privateness" && n.Ticker == "NESS" && n.CoinHoursTicker == "NCH",
	} {
		if !ok {
			fail("ness.toml: not %s", what)
		}
	}
	fmt.Println("ok   ness.toml: 165,000,000 NESS, 5% burn, 6 decimals, no address locked, ports 6006 and 6660")

	chain, live := download(node, n.BlockchainPubkeyStr)
	last := chain[len(chain)-1].Header

	rules := params.VerifyTxn{BurnFactor: uint32(p.UserBurnFactor), MaxTransactionSize: uint32(p.UserMaxTransactionSize), MaxDropletPrecision: uint8(p.UserMaxDropletPrecision)}
	dist := params.Distribution{MaxCoinSupply: p.MaxCoinSupply, InitialUnlockedCount: p.InitialUnlockedCount, UnlockAddressRate: p.UnlockAddressRate,
		UnlockTimeInterval: p.UnlockTimeInterval, Addresses: p.DistributionAddresses}
	must(dist.Validate())
	c := visor.NewConfig()
	c.BlockchainPubkey, err = cipher.PubKeyFromHex(n.BlockchainPubkeyStr)
	must(err)
	c.GenesisAddress, err = cipher.DecodeBase58Address(n.GenesisAddressStr)
	must(err)
	c.GenesisSignature, err = cipher.SigFromHex(n.GenesisSignatureStr)
	must(err)
	c.GenesisTimestamp, c.GenesisCoinVolume = n.GenesisTimestamp, n.GenesisCoinVolume
	c.UnconfirmedVerifyTxn, c.CreateBlockVerifyTxn, c.Distribution = rules, rules, dist

	dir, err := os.MkdirTemp("", "nessreplay")
	must(err)
	defer os.RemoveAll(dir)
	db, err := visor.OpenDB(filepath.Join(dir, "data.db"), false)
	must(err)
	db.NoSync = true // thrown away at the end
	v, err := visor.New(c, db, nil)
	must(err)
	must(v.Init()) // makes block 0 and checks the publisher's signature on it

	same := func(j block) {
		b, err := v.GetSignedBlockBySeq(j.Header.Seq)
		must(err)
		if b == nil || b.HashHeader().Hex() != j.Header.Hash {
			fail("block %d has another hash here", j.Header.Seq)
		}
	}
	same(chain[0])
	fmt.Println("ok   genesis block: same hash, publisher's signature valid")

	txns, at := 0, uint64(len(chain)/2)
	for i, j := range chain[1:] {
		b := j.signed()
		if j.Header.Seq == at {
			for name, forge := range forged {
				bad := j.signed()
				forge(&bad)
				if v.ExecuteSignedBlockUnsafe(bad) == nil {
					fail("a forged block was accepted: %s", name)
				}
			}
			if v.ExecuteSignedBlock(b) == nil {
				fail("a block without the publisher's signature was accepted")
			}
		}
		for k, t := range b.Body.Transactions {
			txns++
			if t.Hash().Hex() != j.Body.Txns[k].Txid {
				fail("block %d: a transaction has another id here", j.Header.Seq)
			}
			in, err := v.GetUnspentOutputs(t.In)
			must(err)
			if err := transaction.VerifySingleTxnSoftConstraints(t, chain[i].Header.Timestamp, in, dist, rules); err != nil {
				fail("block %d: a real transaction breaks the wallet rules: %v", j.Header.Seq, err)
			}
		}
		if err := v.ExecuteSignedBlockUnsafe(b); err != nil {
			fail("block %d refused: %v", j.Header.Seq, err)
		}
		same(j)
	}
	fmt.Printf("ok   blocks 1 to %d (%d transactions): all accepted, every hash equal\n", last.Seq, txns)
	fmt.Printf("ok   %d forged copies of block %d refused\n", len(forged)+1, at)

	ux, err := v.GetAllUnspentOutputs()
	must(err)
	var here, there []string
	var sum uint64
	for _, u := range ux {
		sum += u.Body.Coins
		s, err := droplet.ToString(u.Body.Coins)
		must(err)
		here = append(here, fmt.Sprint(u.Hash().Hex(), " ", u.Body.Address, " ", s, " ", u.Body.Hours))
	}
	for _, u := range live.List {
		there = append(there, fmt.Sprint(u.Hash, " ", u.Address, " ", u.Coins, " ", u.Hours))
	}
	sort.Strings(here)
	sort.Strings(there)
	if fmt.Sprint(here) != fmt.Sprint(there) {
		fail("unspent outputs differ from the live node (%d here, %d there)", len(here), len(there))
	}
	if sum != n.GenesisCoinVolume {
		fail("the unspent outputs hold %d droplets, not %d", sum, n.GenesisCoinVolume)
	}
	fmt.Printf("ok   %d unspent outputs: the live node's, holding all 165,000,000 NESS\n", len(here))
	fmt.Printf("PASS this Skycoin runs the NESS chain (head %d, %s)\n", last.Seq, last.Hash)
}
