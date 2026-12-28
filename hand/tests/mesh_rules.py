"""Are the hub's rules for Skywire (skywire/private.jq) in force?  mesh_rules.py stun-emercoin.txt [reward key] < settings.json
With a reward key: the owner chose to earn, so the reward service may read the survey and links are made. All else holds."""
import json,sys
c=json.load(sys.stdin); h=c.get("hypervisor") or {}
bad=[]; earn=sys.argv[2] if len(sys.argv)>2 else ""; who=c.get("survey_whitelist") or []
def ck(n,ok): bad.append(n) if not ok else None
ck("a program starts by itself: %s"%[a["name"] for a in c["launcher"]["apps"] if a.get("auto_start")], not any(a.get("auto_start") for a in c["launcher"]["apps"]))
ck("survey",(len(who)>1 and c["pk"] not in who if earn else who==[c["pk"]]) and not c.get("user_survey_whitelist")); ck("reward key",(c.get("reward_address") or "")==earn); ck("terminal",not (c.get("pty") or {}).get("whitelist") and "dmsgpty" not in c)
ck("autoconnect",c["transport"].get("public_autoconnect") is bool(earn)); ck("public",not c.get("is_public"))
ck("panel password",h.get("enable_auth") is True); ck("lan server",not (h.get("lan_dmsg_server") or {}).get("enable"))
stun=[l.split() for l in open(sys.argv[1]) if not l.startswith("#")]; ck("stun",c.get("stun_servers") and all(s.rsplit(":",1) in stun for s in c["stun_servers"]))
print("rules: "+("; ".join(bad) or "all in force")+", "+c["version"]); sys.exit(bool(bad))
