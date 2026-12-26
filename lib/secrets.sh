#!/usr/bin/env bash
# lib/secrets.sh — the hub's container secrets, generated once, never in git.
# Sourced by ./menu and ./deploy-ness.sh before any `compose` call. Bash (Git Bash OK).
#
#   ness_secrets_load <hub-dir>
#
# File: <hub>/.env (mode 0600, listed in .gitignore), which Docker Compose reads by itself.
# A value already set in the environment wins. Generated once from /dev/urandom.
#   EMERCOIN_RPC_USER / EMERCOIN_RPC_PASS   Emercoin's login; it opens the wallet, so only chain-gate gets it
#   CHAIN_GATE_TOKEN                        lets the suite write ssh: names through chain-gate, nothing else
#   EMERCOIN_RPC_AUTH                       the salted HMAC-SHA256 (Bitcoin `rpcauth` format)
#                                           emercoind gets — never the password itself

_ns_rand() { head -c "${1:-24}" /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n'; }

_ns_rpcauth() {  # user pass -> user:salt$hmac   (same as share/rpcauth/rpcauth.py)
  local u="$1" p="$2" salt
  salt="$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  local h=""
  for py in python3 python py; do
    if command -v "$py" >/dev/null 2>&1; then
      h="$("$py" -c 'import hmac,hashlib,sys; print(hmac.new(sys.argv[1].encode(), sys.argv[2].encode(), hashlib.sha256).hexdigest())' "$salt" "$p" 2>/dev/null)" && break
    fi
  done
  if [ -z "$h" ] && command -v openssl >/dev/null 2>&1; then
    h="$(printf '%s' "$p" | openssl dgst -sha256 -hmac "$salt" | sed 's/^.*= *//')"
  fi
  [ -n "$h" ] || return 1
  printf '%s:%s$%s' "$u" "$salt" "$h"
}

_ns_env_get() { grep -E "^$2=" "$1/.env" 2>/dev/null | tail -1 | cut -d= -f2- | sed "s/^'//; s/'\$//"; }

ness_secrets_load() {
  local hub="${1:-.}"
  type ness_env_set >/dev/null 2>&1 || . "$hub/lib/ports.sh"
  # earlier hub versions kept them in .ness-secrets.env: move them into .env once
  if [ -s "$hub/.ness-secrets.env" ] && [ -z "$(_ns_env_get "$hub" EMERCOIN_RPC_AUTH)" ]; then
    local k v line
    while IFS= read -r line; do
      case "$line" in EMERCOIN_RPC_USER=*|EMERCOIN_RPC_PASS=*|EMERCOIN_RPC_AUTH=*) k="${line%%=*}"; v="${line#*=}"; ness_env_set "$hub" "$k" "$v" ;; esac
    done < "$hub/.ness-secrets.env"
    rm -f "$hub/.ness-secrets.env"
    echo "[ness] moved the RPC secrets from .ness-secrets.env into .env (mode 600)" >&2
  fi
  if [ -z "$(_ns_env_get "$hub" EMERCOIN_RPC_AUTH)" ]; then
    local user pass auth
    user="${EMERCOIN_RPC_USER:-$(_ns_env_get "$hub" EMERCOIN_RPC_USER)}"; user="${user:-emercoin}"
    pass="${EMERCOIN_RPC_PASS:-$(_ns_env_get "$hub" EMERCOIN_RPC_PASS)}"
    case "$pass" in ''|changeme) pass="$(_ns_rand 24)" ;; esac
    auth="$(_ns_rpcauth "$user" "$pass")" || { echo "[ness] cannot compute rpcauth (needs python3 or openssl)" >&2; return 1; }
    ness_env_set "$hub" EMERCOIN_RPC_USER "$user"
    ness_env_set "$hub" EMERCOIN_RPC_PASS "$pass"
    ness_env_set "$hub" EMERCOIN_RPC_AUTH "'$auth'"      # single quotes: Compose keeps the '$' literal
    echo "[ness] generated the Emercoin RPC secrets into $hub/.env (mode 600, not in git)" >&2
  fi
  [ -n "$(_ns_env_get "$hub" CHAIN_GATE_TOKEN)" ] || ness_env_set "$hub" CHAIN_GATE_TOKEN "$(_ns_rand 32)"
  local k
  for k in EMERCOIN_RPC_USER EMERCOIN_RPC_PASS EMERCOIN_RPC_AUTH CHAIN_GATE_TOKEN; do
    [ -n "${!k:-}" ] || export "$k=$(_ns_env_get "$hub" "$k")"
  done
}
