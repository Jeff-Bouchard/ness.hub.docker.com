#!/usr/bin/env python3
"""The app store's copy of the hub (privateness-hub/) against the hub itself: same limits, no more rights,
every image named by its fingerprint and downloadable by anyone for Intel and ARM.

  store.py             check
  store.py --offline   check without asking the registry
  store.py --pin SHA   write the fingerprints of the images built from commit SHA into the app
"""
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

import yaml

HUB = Path(__file__).resolve().parents[2]
APP = HUB / "privateness-hub"
IMAGE = re.compile(r"ghcr\.io/jeff-bouchard/ness-([a-z0-9-]+)@sha256:([0-9a-f]{64})")
bad = []


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what)
    if not ok:
        bad.append(what)


def manifest(name, ref):
    token = json.load(urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:jeff-bouchard/ness-{name}:pull", timeout=30))["token"]
    req = urllib.request.Request(f"https://ghcr.io/v2/jeff-bouchard/ness-{name}/manifests/{ref}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.oci.image.index.v1+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.headers["Docker-Content-Digest"], json.load(r)


def pin(sha):
    f = APP / "docker-compose.yml"
    text = f.read_text()
    for name in sorted(set(re.findall(r"jeff-bouchard/ness-([a-z0-9-]+)@", text))):
        digest, _ = manifest(name, sha)
        text = re.sub(rf"(jeff-bouchard/ness-{name}@)sha256:[0-9a-f]+", rf"\g<1>{digest}", text)
        print(name, digest)
    f.write_text(text)


def main():
    if "--pin" in sys.argv:
        return pin(sys.argv[sys.argv.index("--pin") + 1])
    hub = yaml.safe_load((HUB / "docker-compose.yml").read_text())["services"]
    app = yaml.safe_load((APP / "docker-compose.yml").read_text())["services"]
    info = yaml.safe_load((APP / "umbrel-app.yml").read_text())
    store = yaml.safe_load((HUB / "umbrel-app-store.yml").read_text())
    exports = (APP / "exports.sh").read_text()

    check(info["id"] == APP.name and info["id"].startswith(store["id"] + "-"), "the app's name belongs to the store")
    check(info["requiresHttps"] is True and "PROXY_AUTH_ADD" not in json.dumps(app), "opens encrypted, behind the owner's login")
    names = {}
    for s, d in app.items():
        if s == "app_proxy":
            continue
        m = IMAGE.fullmatch(d.get("image", ""))
        check(bool(m), f"{s}: image named by its fingerprint")
        if m:
            check(names.setdefault(m[1], m[2]) == m[2], f"{s}: one fingerprint for {m[1]}")
        check("build" not in d and not d.get("privileged") and "devices" not in d and "pid" not in d
              and d.get("network_mode") in (None, "none", "service:lbrtynet"), f"{s}: no build, no special rights")
        check(d.get("cap_drop") == ["ALL"] and "no-new-privileges:true" in d.get("security_opt", []), f"{s}: starts without rights")
        text = json.dumps(d)
        check("docker.sock" not in text and all(v.startswith("${APP_DATA_DIR}/data") for v in d.get("volumes", [])), f"{s}: touches its own data only")
        for v in set(re.findall(r"\$\{([A-Z_]+)\}", text)) - {"APP_DATA_DIR"}:
            check(f"export {v}=" in exports, f"{s}: {v} is made on the machine")
        if s in hub:
            h = hub[s]
            check(set(d.get("cap_add", [])) <= set(h.get("cap_add", [])), f"{s}: no more rights than in the hub")
            check(d.get("read_only") or not h.get("read_only"), f"{s}: as read-only as in the hub")
        else:
            check(s == "prepare" and d["network_mode"] == "none", f"{s}: known, and without a network")
    ports = sorted(p for d in app.values() for p in d.get("ports", []))
    check(ports == ["26622:2222", "26661:26661", "42424:42424/udp"], "open ports: the hub's three public ones, nothing else")
    check(info["port"] not in range(40000, 50000), "the app's port is not one umbrelOS keeps for its virtual machines")
    for url in [info["icon"], *info["gallery"]]:
        rel = url.split("/master/", 1)[1]
        check((HUB / rel).is_file(), f"picture is in the repository: {rel}")
    out = subprocess.run(["bash", "-c", 'derive_entropy() { printf "%s" "$1" | openssl dgst -sha256 -hmac seed | sed "s/^.* //"; }\n'
                          f'. "{APP / "exports.sh"}"; printf "%s\\n%s\\n%s\\n" "$APP_PRIVATENESS_HUB_EMERCOIN_PASS" "$APP_PRIVATENESS_HUB_EMERCOIN_AUTH" "$APP_PRIVATENESS_HUB_GATE_TOKEN"'],
                         capture_output=True, text=True).stdout.split()
    import hashlib
    import hmac
    user, rest = out[1].split(":")
    salt, h = rest.split("$")
    check(user == "emercoin" and h == hmac.new(salt.encode(), out[0].encode(), hashlib.sha256).hexdigest()
          and len({out[0], salt, out[2]}) == 3, "Emercoin accepts the password made on the machine, and it is shared with nobody else")
    if "--offline" not in sys.argv:
        for n, digest in names.items():
            got, doc = manifest(n, "sha256:" + digest)
            archs = {m["platform"]["architecture"] for m in doc.get("manifests", [])}
            check({"amd64", "arm64"} <= archs, f"{n}: anyone can download it, for Intel and ARM")
    print("store: " + ("not good: " + "; ".join(bad) if bad else "good"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
