# Ageless Linux converter (from Emercoin NVS)

`become-ageless.sh` is the value of the Emercoin NVS name **`ness:agelesslinux`**
(https://explorer.emercoin.com/name/ness%3Aagelesslinux), byte for byte: 10,723 bytes,
SHA-256 `ee54d6220f2ff576475794f4adb6de10aff2c0d1cdfb0db509fc50d6f2a5f1a3`, last changed in tx
`ff3b633b0c6c667bef121d0b735c41be7a5fca5039a33c39dd1550c49ba7f0d8`, expires at block 7104469.
It is Ageless Linux's `become-ageless.sh` 0.0.4, shortened by Privateness.Network to fit the
20 KB NVS limit; credit stays with the Ageless Linux authors (Unlicense).

What it does (root only, after you accept the notice or pass `--accept`):
backs up and rewrites `/etc/os-release` (and `/etc/lsb-release`) as Ageless Linux, writes
`/etc/ageless/`, and sets `birthDate` in `/etc/userdb/<user>.user` for every UID 1000–65533
(`1970-01-01`, or `null` with `--flagrant`). `--persistent` adds a systemd timer that repeats
that every 24 h. Revert: `sudo cp /etc/os-release.pre-ageless /etc/os-release`.

```bash
./from-nvs.sh                         # compare this copy with your own node's value
sudo ./become-ageless.sh              # interactive
sudo ./become-ageless.sh --accept --flagrant
```

Menu item 17 runs both.

## Tested (2026-12-05, Debian 12 container, user uid 1000)
- regular: os-release becomes Ageless Linux, birthDate `1970-01-01`, the API stub answers exit 1.
- second run with `--flagrant`: merges the existing userdb record, birthDate `null`, the
  backup keeps the original Debian os-release.
- no TTY and no `--accept`: refuses with the documented message.

## Known, left as recorded on chain
- A successful run without `--persistent` exits **1**: the last line,
  `((PERSISTENT))&&say ...`, returns false. `curl … | sudo bash` callers see a failure.
  Appending `exit 0` would fix it; that needs an NVS update of the record.
- `--persistent` needs systemd (`systemctl`); without it the script stops after the
  userdb step (exit 127 in a container).
- The byte match above is against the explorer's rendering of the value. `from-nvs.sh`
  checks it against your own node once it is synced.
