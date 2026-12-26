# Standing notes for this repository

## Emercoin explorer

- `https://explorer.emercoin.com/names` replaces both the old `/dpo` and `/nvs`
  endpoints. Those two are deprecated and answer 404: never use or write them.
- List names by prefix: `https://explorer.emercoin.com/names?prefix=dpo:PrivateNESS`
  (the parameter is `prefix`; any other parameter is ignored and lists everything).
- `dpo:PrivateNESS.Network` is the only authority on who PrivateNess is.
