#!/bin/sh
# Who may log in, always as the user "ness":
#   SSH_GATEWAY_NAMES  Emercoin names, with commas: ness:anna:0a1b2c stands for ssh:ness:anna:0a1b2c.
#                      The key in the record counts at every login: change or delete the record, and it is over.
#   SSH_ADMIN_PUBKEY   one key given here, for the first steps
set -eu
umask 022
mkdir -p /run/sshd/names /run/sshd/keys
: > /run/sshd/names/ness
for n in $(printf '%s' "${SSH_GATEWAY_NAMES:-}" | tr ',' ' '); do
  n="${n#ssh:}"
  case "$n" in *[!A-Za-z0-9_.@:-]*) echo "[ssh-gateway] not a name: $n" >&2; exit 1 ;; esac
  echo "@$n" >> /run/sshd/names/ness
done
printf '%s\n' "${SSH_ADMIN_PUBKEY:-}" > /run/sshd/keys/ness

[ -f /etc/ssh/ssh_host_ed25519_key ] || ssh-keygen -q -t ed25519 -f /etc/ssh/ssh_host_ed25519_key -N ""
echo "[ssh-gateway] $(ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key)"
[ -s /run/sshd/names/ness ] || [ -n "${SSH_ADMIN_PUBKEY:-}" ] || echo "[ssh-gateway] nobody may log in yet: set SSH_GATEWAY_NAMES or SSH_ADMIN_PUBKEY in .env"
exec /usr/sbin/sshd -D -e -f /usr/local/etc/sshd_config
