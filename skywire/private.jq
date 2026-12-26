# What the hub sets in Skywire's settings, in its container and directly on a machine alike:
# no program starts by itself (Skywire would start a VPN server and a proxy open to everyone), nobody gets
# this machine's survey or a remote terminal, no transports to strangers by itself, records stay in memory,
# no server for the local network, the panel asks for a password,
# STUN servers come from Emercoin's list.
# Skywire fills an empty survey list again from its own service. So it holds one key, this machine's own, which has every right here anyway: a list of one's own is left as it is.
del(.dmsgpty) | .survey_whitelist = [.pk] | del(.user_survey_whitelist) | .stun_servers = $stun | .is_public = false |
(if .pty then .pty.whitelist = [] else . end) |
.transport.public_autoconnect = false | .transport.log_store.type = "memory" |
.launcher.display_node_ip = false | .launcher.apps |= map(.auto_start = false) |
if .hypervisor then .hypervisor.enable_auth = true | .hypervisor.lan_dmsg_server.enable = false else . end
