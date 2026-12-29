# What the hub sets in Skywire's settings, in its container and directly on a machine alike:
# no program starts by itself (Skywire would start a VPN server and a proxy open to everyone), nobody gets
# this machine's survey or a remote terminal, no transports to strangers by itself, records stay in memory,
# no server for the local network, the panel asks for a password,
# STUN servers come from Emercoin's list.
# Skywire fills an empty survey list again from its own service. So it holds one key, this machine's own, which has every right here anyway: a list of one's own is left as it is.
# With a licence for the up-time count (uptime/, private.sh): a door on this machine to .dmsg addresses. Everything else that is
# asked for there ends at a closed port: otherwise Skywire would fetch it from the ordinary internet, in clear.
# Only when the owner said yes to earning (private.sh): the reward service may read the survey, and links to public machines are made, for it pays for nothing less.
($earn != "" and $earn != "no" and ($keys | length) > 0) as $on |
del(.dmsgpty) | .survey_whitelist = (if $on then $keys else [.pk] end) | del(.user_survey_whitelist) |
(if $on then .reward_address = $earn elif $earn == "no" then del(.reward_address) else . end) | .stun_servers = $stun | .is_public = false |
(if .pty then .pty.whitelist = [] else . end) |
(if $door > 0 then .dmsg_web = {enable: true, proxy_port: $door, upstream_socks: "127.0.0.1:9"} elif .dmsg_web.upstream_socks == "127.0.0.1:9" then del(.dmsg_web) else . end) |
.transport.public_autoconnect = $on | .transport.log_store.type = "memory" |
.launcher.display_node_ip = false | .launcher.apps |= map(.auto_start = false) |
if .hypervisor then .hypervisor.enable_auth = true | .hypervisor.lan_dmsg_server.enable = false else . end
