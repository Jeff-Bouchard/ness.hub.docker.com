"""Are the hub's rules for Skywire (skywire/private.jq) in force?  mesh_rules.py stun-emercoin.txt < settings.json"""
import json,sys
c=json.load(sys.stdin); h=c.get("hypervisor") or {}
bad=[]
def ck(n,ok): bad.append(n) if not ok else None
ck("a program starts by itself: %s"%[a["name"] for a in c["launcher"]["apps"] if a.get("auto_start")], not any(a.get("auto_start") for a in c["launcher"]["apps"]))
ck("survey",c.get("survey_whitelist")==[c["pk"]] and not c.get("user_survey_whitelist")); ck("terminal",not (c.get("pty") or {}).get("whitelist") and "dmsgpty" not in c)
ck("autoconnect",c["transport"].get("public_autoconnect") is False); ck("public",not c.get("is_public"))
ck("panel password",h.get("enable_auth") is True); ck("lan server",not (h.get("lan_dmsg_server") or {}).get("enable"))
stun=[l.split() for l in open(sys.argv[1]) if not l.startswith("#")]; ck("stun",c.get("stun_servers") and all(s.rsplit(":",1) in stun for s in c["stun_servers"]))
print("rules: "+("; ".join(bad) or "all in force")+", "+c["version"]); sys.exit(bool(bad))
