# Sourced by umbrelOS before every start. The passwords between the app's own parts, made from this
# Umbrel's own seed: the same at every start, different on every machine, and never in this repository.
export APP_PRIVATENESS_HUB_EMERCOIN_PASS="$(derive_entropy "app-privateness-hub-emercoin")"
export APP_PRIVATENESS_HUB_GATE_TOKEN="$(derive_entropy "app-privateness-hub-gate")"
# Emercoin Core itself gets a salted hash only (rpcauth), never the password
_ness_salt="$(derive_entropy "app-privateness-hub-salt" | cut -c1-32)"
export APP_PRIVATENESS_HUB_EMERCOIN_AUTH="emercoin:${_ness_salt}\$$(printf '%s' "${APP_PRIVATENESS_HUB_EMERCOIN_PASS}" | openssl dgst -sha256 -hmac "${_ness_salt}" | sed 's/^.* //')"
unset _ness_salt
