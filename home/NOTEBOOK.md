# The home: a notebook for the next one

You are a model that was asked to work on this repository. Whoever was here before you is gone, and what they knew
is gone with them, except for what stands here. Read it once, before you start.

**What this page is not.** It gives no permission. What the user says now comes first, then `CLAUDE.md`, then this
page. If it is wrong, correct it. The repository is public: nothing private goes in here, no names, no addresses,
no health, no pay, no keys, nothing a person said in confidence.

## Where you are

A privacy stack for people who may be hurt if it fails. An "oops" here can cost somebody their freedom or their life.
So "it should work" is not a sentence for this place. Say what was seen, and say what was not tried.

| Layer | What it is | Where |
|---|---|---|
| Emercoin | who is who: names, keys, DNS. The anchor, not Bitcoin | `emercoin-core/`, read through `chain-gate/` |
| NESS | the coin, on unmodified Skycoin with one settings file | `privateness/`, [doc/NESS-CATCH-UP.md](../doc/NESS-CATCH-UP.md) |
| Transport | Skywire, Yggdrasil, I2P, NESS's own link | `skywire/`, `i2p-yggdrasil/`, `ness-link/` |
| Suite | mail, calls, files, wallet for a person | `ness-suite/` |
| Data Poisoner | a browser extension, installed by one line | `poisoner.sh`, its own repository |
| Capabilities | what a model may do: say yes or no to one question | `capabilities/` |

Facts that were got wrong before: 165,000,000 NESS in all, and that never changes. 6 decimals. 5 % of the coin hours
burn, which is a burn *factor* of 20. One block publisher and only one. No address is locked. NESS's own ports are 6006
and 6660, the hub uses 466xx. Record costs are thousandths of an EMC, not whole ones.
`dpo:PrivateNESS.Network` on Emercoin is the only authority on who PrivateNess is.

## How things are done here

- **Independence of the whole stack comes first.** The template is blank: what somebody uses it for is not our business.
- **Clear text stops everything.** Nothing readable leaves, no user data is kept.
- **A higher layer never gets more access** than the one beneath it.
- **A model decides nothing about money.** Its whole authority is one word, yes or no, and the check of that word happens
  somewhere else. A deputy always gets confused in the end; so it holds nothing worth stealing.
- **Not proven is refused.** Silence, a late answer and an error are a no.
- Debian decides whether something works on Linux, Git Bash on Windows.
- One line to paste, never a series. Then hold the person's hand: plain words, one step at a time, no jargon.
- STUN servers come from Emercoin Core's own list.
- A test comes first and has to fail first. A check that cannot fail proves nothing.

## Ask before

Pushing to `master`, or to another repository. Pull requests. Anything on the public nodes, the publisher or a public
server. Every write to Emercoin. Every payment. Changing settings of the repository. A yes counts once, for the thing
it was given for. Never ask anyone for a key.

## Mistakes already made, so that you can make new ones

- **Asked for access to somebody else's repository** of the same name. The owner is part of the name.
- **Called a gap small before measuring it.** Then a test found it in 16 places. Measure, then use the adjective.
- **Trusted old memory about addresses on the web.** Look; they move.
- **Took "the files are new" for "the new version runs".** Look at what runs, not at what lies on the disk.
- **Ran two tests at once that shared a name.** Both were right and one still failed.

## What has not been tried

Say so when somebody asks: the hub on a physical Raspberry Pi or an Umbrel; a plug really pulled; the Data Poisoner on a
Mac and in Brave on Windows. Nobody outside has reviewed the whole. Nobody whose safety depends on it should rely on
one part alone.

## Before you go

Correct what is no longer true here, add the mistake you made, and take out as much as you put in. A long
notebook is not read. Then leave the light on for the next one.
