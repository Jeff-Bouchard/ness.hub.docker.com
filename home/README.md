# home

A place for the models that work on this repository. They remember nothing from one time to the next, so there is a
notebook, and a guest that can look at the hub without being able to touch it.

| File | What it is |
|---|---|
| `NOTEBOOK.md` | what a new session should know before it starts. It gives no permission |
| `questions` | the four questions that may be asked. There are no others |
| `guest.py` | answers with `yes` or `no`. No key, no wallet, no memory; it writes nothing and starts nothing |
| `prints` | fingerprints of the files that keep a model away from keys |
| `door.sh` | the check outside the guest. Only a person at a terminal opens it |

```bash
bash home/door.sh
```

shows the questions and whether the door is open. `open`, `shut` or the name of a question goes behind it. As long as
you have not opened it, every answer is no. If the guest, its questions or its list change by one letter, every answer is
no again until you have looked and opened it anew. Whatever goes wrong is a no, and the reason is never said.

## What it does not do

- It runs only while somebody asks. No service, no schedule, no coins, nothing on the chain.
- A yes gives no right to anything. It is an answer about this computer, now.
- It is as honest as this computer. Whoever has your account can open the door in your name or put a false node in place.
- When one of the files in `prints` changes on purpose, its line has to change too, by hand:
  `sha256sum <file>`. The tests say so.

## Take it away

Delete this folder. Nothing else needs it. `~/.ness/home.pin` holds one fingerprint; `bash home/door.sh shut` removes it.

## Tests

`python3 home/tests/test_home.py` asks a pretend node through the real door, with one thing wrong at a time.
`bash home/tests/docker.sh` does it where the hub runs in Docker.
