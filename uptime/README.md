# Was the node on?

Holders of a licence say for each other, every three hours, whether a node was on. No server decides, and nobody's internet
address is written down. **This part cannot pay anyone:** it has no wallet and no way to one. It is off on every computer
whose owner has not put a signed list there.

```
every 10 minutes    every node asks every other one for the hash of the newest Emercoin block
                    "I am here" = the right answer, signed with the licence's key
every 3 hours       each node signs one yes or no about each other licence (15 of 18 answers = yes)
                    more yes than no, from at least 3 = this cycle counts
every week          anybody with a licence adds up the votes and gets the same result
two weeks later     the votes are gone
```

| File | What it is |
|---|---|
| `rules.py` | the rules alone: list, answers, votes, adding up. No network, no clock, no file |
| `node.py` | a licence's node. Its key answers and votes, and cannot spend |
| `owner.py` | for whoever keeps the list: signs the first one, once |
| `pay.py` | a week's count and the owner's own table make a list that a person may pay by hand |
| `check.py` | the second look at that list, by itself, with limits of its own. It answers yes or no |

## With a licence

On Linux with NESS and Skywire directly on the computer, outside Docker:

```bash
./ness licence
```

prints one line with two public keys for whoever keeps the list. When the signed list is there:

```bash
./ness licence list.json
```

`./ness licence stop` ends it. The screen `ness` shows how the week is going.

**Is someone looking for you? Then do not run a paid node.** The other holders see a number and a Skywire key, not a name,
but they can tell when that number is off, and somebody patient could compare that with power cuts in a town.

## The list only grows

The first list is signed once. Every change after it carries what allows it, and every node checks all of them from the first line:

- **a new licence:** more than half of all licences said yes, each with its own signature, and never more in a year than the
  first list says. The keeper of the list alone cannot add one
- **another key or another Skywire:** signed with the old key, or by more than half when it is lost
- **a licence stops:** signed by itself. Nobody can take one away

The program for voting on a change does not exist yet; the rule that refuses changes without votes does.

## What a node may do

The service runs as your user without rights. The system lets it reach this computer only, and it sees only its own folder and its
program: your wallet, the hub's settings and the rest of your home are not there for it. It asks
through a door of Skywire's that leads to Skywire addresses and nowhere else, and it is asked through a port that gets the caller's
key from Skywire itself. Whoever is not on the list gets no answer.

## What it cannot see

- Whether the software is unchanged: it proves that the licence's key answered.
- Whether two licences share one computer: that would mean collecting internet addresses.
- With few nodes on, a few liars are enough. More than half of those who vote must be honest.

## Tests

`tests/test_uptime.py`: 26 pretend nodes with lies, lost messages, wrong clocks, copied answers, two votes from one key and a power
cut. `tests/test_check.py`: everything the second look must refuse. `tests/five.sh`: five real Debian machines over Skywire's real
network; one loses its internet, one is switched off and comes back (`.github/workflows/uptime.yml`).
