#!/usr/bin/env bash
# The app on a real umbrelOS: add the store, install, open, restart, update, remove. For a machine made for it
# (GitHub's), with Docker. The store is this checkout, handed out by a small git server.
#   umbrel.sh container   umbrelOS's own published system, in a container (Intel and ARM)
#   umbrel.sh vm          its published disk image, booted as a computer of its own (Intel, needs /dev/kvm)
#   umbrel.sh old         umbrelOS 1.7.4, which has no encryption at home: the app must refuse to install
set -uo pipefail
HUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MODE="${1:-container}"
W="${WORK:-$(mktemp -d)}"; mkdir -p "$W/shots"
APP=privateness-hub
PASS="only-for-this-test-1"
OS211=ghcr.io/getumbrel/umbrelos:2.1.1@sha256:c517d38ca41b1b6e54248091f4817008039ae3ecd736eafc4198e2dca1808b91
OS174=ghcr.io/getumbrel/umbrelos:1.7.4@sha256:99e2e1c4493a53ddc471909e4d0f54c12a3ec80af644f6f9f8f6f050d032b95a
IMG=https://download.umbrel.com/release/2.1.1/umbrelos-amd64.img.xz
bad=0
ok()   { echo "  ok    $*"; }
fail() { echo "  FAIL  $*"; bad=$((bad+1)); }
is()   { if [ "$2" = "$3" ]; then ok "$1"; else fail "$1: expected '$3', got '$2'"; fi; }
note() { echo; echo "== $* ($(date -u +%H:%M:%S))"; }

# U: run a script (stdin) as root on the Umbrel
if [ "$MODE" = vm ]; then
  U() { { echo "$SUDO"; cat; } | ssh -q -i "$W/key" -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 umbrel@127.0.0.1 "sudo -S -p '' bash -s" 2>&1; }
  SUDO=umbrel; ADDR=127.0.0.1; STORE_HOST=10.0.2.2
else
  U() { docker exec -i umbrel bash -s 2>&1; }
fi
C() { local q="$1"; shift; U <<< "o=\$(mktemp); timeout ${T:-60} umbreld client $q $* > \$o 2>&1; cat \$o; rm -f \$o"; }     # one of umbrelOS's own commands (its answer is cut off at 64 KB in a pipe)
until_() { local end=$((SECONDS+$1)) what="$2"; shift 2; while [ "$SECONDS" -lt "$end" ]; do "$@" && return 0; sleep 5; done; fail "$what: not in time"; return 1; }

report() {
  note "what the Umbrel says"
  U <<< "journalctl -u umbrel --no-pager -n 60 -o cat | cut -c1-300; docker ps -a --format '{{.Names}}\t{{.Status}}'"
  for c in $(U <<< "docker ps -a --format '{{.Names}}' | grep ^${APP}_"); do
    echo "--- $c"; U <<< "docker inspect -f '{{.State.Status}} exit={{.State.ExitCode}} restarts={{.RestartCount}} {{if .State.Health}}{{.State.Health.Status}} {{range .State.Health.Log}}{{.Output}}{{end}}{{end}}' $c | cut -c1-500; docker logs --tail 8 $c 2>&1 | cut -c1-250"
  done
}

note "the store: this checkout"
mkdir -p "$W/store" "$W/git"
git -C "$HUB" archive HEAD | tar -x -C "$W/store"
G() { git -C "$W/store" -c user.name=test -c user.email=test@localhost "$@"; }
G init -q -b master; G add -A; G commit -q -m store
git clone -q --bare "$W/store" "$W/git/hub.git"; git -C "$W/git/hub.git" config http.receivepack false
cat > "$W/serve.py" <<'P'
import os, subprocess, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
class H(BaseHTTPRequestHandler):
    def do(self):
        path, _, q = self.path.partition("?")
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        env = {**os.environ, "GIT_PROJECT_ROOT": sys.argv[1], "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": path, "QUERY_STRING": q,
               "REQUEST_METHOD": self.command, "CONTENT_TYPE": self.headers.get("Content-Type") or "", "CONTENT_LENGTH": str(len(body)),
               "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding") or ""}
        out = subprocess.run(["git", "http-backend"], input=body, env=env, capture_output=True).stdout
        head, _, data = out.partition(b"\r\n\r\n")
        heads = [l.split(": ", 1) for l in head.decode().split("\r\n") if ": " in l]
        self.send_response(int(next((v for k, v in heads if k == "Status"), "200").split()[0]))
        for k, v in heads:
            if k != "Status": self.send_header(k, v)
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    do_GET = do_POST = do
    def log_message(self, *a): pass
ThreadingHTTPServer(("0.0.0.0", 8099), H).serve_forever()
P
python3 "$W/serve.py" "$W/git" & SERVE=$!
trap 'kill $SERVE 2>/dev/null; [ -n "${VM:-}" ] && sudo kill "$VM" 2>/dev/null; true' EXIT

note "umbrelOS ($MODE)"
boot_vm() {
  sudo qemu-system-x86_64 -enable-kvm -machine q35 -cpu host -smp 4 -m 8192 -display none -serial "file:$W/serial.log" \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive "if=pflash,format=raw,file=$W/vars.fd" \
    -drive "file=$W/disk.qcow2,format=qcow2,if=none,id=d,discard=unmap" -device nvme,drive=d,serial=umbrel-boot-nvme,bootindex=0 \
    -smbios "type=1,manufacturer=Umbrel,, Inc.,product=Umbrel Home,sku=U130122,family=NAS" \
    -smbios "type=11,value=io.systemd.credential:umbrel.ssh-authorized-key=$(cat "$W/key.pub")" \
    -netdev "user,id=n,hostfwd=tcp:127.0.0.1:2222-:22,hostfwd=tcp:127.0.0.1:80-:80,hostfwd=tcp:127.0.0.1:443-:443,hostfwd=tcp:127.0.0.1:2000-:2000,hostfwd=tcp:127.0.0.1:26601-:26601" \
    -device virtio-net-pci,netdev=n > "$W/qemu.log" 2>&1 & VM=$!
}
if [ "$MODE" = vm ]; then
  ssh-keygen -q -t ed25519 -N "" -C test -f "$W/key"
  curl -fsSL --retry 3 "$IMG" -o "$W/os.img.xz" && echo "7167020837cacef12c8c99b549f6c29b3165b65ca5f5c1600c3085aa159aaeec  $W/os.img.xz" | sha256sum -c && xz -d -T0 "$W/os.img.xz" || { fail "no umbrelOS image"; exit 1; }
  qemu-img create -q -f qcow2 -b "$W/os.img" -F raw "$W/disk.qcow2" 64G; cp /usr/share/OVMF/OVMF_VARS_4M.fd "$W/vars.fd"
  boot_vm
else
  os="$OS211"; [ "$MODE" = old ] && os="$OS174"
  for i in 1 2 3; do docker pull -q "$os" && break; sleep 5; done
  docker run -d -t --privileged --name umbrel --hostname umbrel -v umbrel-data:/data "$os" /sbin/init >/dev/null || { fail "umbrelOS does not start"; exit 1; }
  ADDR="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' umbrel)"
  STORE_HOST="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}' umbrel)"
fi
STORE="http://$STORE_HOST:8099/hub.git"
web() { curl -s -m 5 -o /dev/null "http://$ADDR/"; }
until_ 300 "umbrelOS answers" web || { [ -f "$W/serial.log" ] && tail -c 3000 "$W/serial.log"; docker logs --tail 40 umbrel 2>/dev/null; exit 1; }
C user.register.mutate --name Test --password "$PASS" | tail -2
[ "$MODE" = vm ] && { sleep 5; [ "$(U <<< 'id -u')" = 0 ] || SUDO="$PASS"; }
is "root on the test machine" "$(U <<< 'id -u' | tail -1)" 0
C system.version.query | tr -d '\n '; echo
C appStore.addRepository.mutate --url "$STORE" | tail -2
listed() { C appStore.registry.query > "$W/registry.json"; grep -q "\"$APP\"" "$W/registry.json"; }
until_ 60 "the store shows NESS" listed && ok "the store shows NESS"
compatible="$(python3 - "$W/registry.json" "$APP" <<'P'
import json, sys
t = open(sys.argv[1]).read(); d = json.loads(t[t.index("["):])
print(next((a.get("compatible") for s in d for a in s["apps"] if a["id"] == sys.argv[2]), None))
P
)"
if [ "$MODE" = old ]; then
  is "an Umbrel without encryption refuses the app and says why" "$(C apps.install.mutate --appId "$APP" | grep -om1 'manifest version not supported')" "manifest version not supported"
  sleep 3
  is "nothing is installed" "$(U <<< "docker ps -aq --filter name=^${APP}_ | wc -l" | tail -1)" 0
  echo; [ "$bad" = 0 ] && echo "umbrel ($MODE): good" || echo "umbrel ($MODE): $bad not good"; exit "$((bad>0))"
fi
is "this umbrelOS fits" "$compatible" True

state() { C apps.state.query --appId "$APP" | grep -oE '"state": "[^"]*"' | cut -d'"' -f4; }
ready() { [ "$(state)" = ready ]; }
PARTS="lbrtynet emercoin-core chain-gate ness-suite skywire ssh-gateway privateness pyuheprng-privatenesstools dns-reverse-proxy"
healthy() {   # every part runs, is well where it says how it is, and has not fallen over
  local s; s="$(U <<< "for c in $PARTS; do docker inspect -f '{{.Name}} {{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}healthy{{end}} {{.RestartCount}}' ${APP}_\${c}_1; done")"
  [ "$(grep -c ' running healthy 0$' <<< "$s")" = 9 ] || { WHY="$(grep -v ' running healthy 0$' <<< "$s" | tr '\n' ';')"; return 1; }
}
keys() { U <<< "cd /home/umbrel/umbrel/app-data/$APP/data && { sha256sum ssh-gateway/ssh_host_ed25519_key; grep -oE '\"sk\": *\"[0-9a-f]+\"' skywire/skywire-config.json | sha256sum; sha256sum suite/*.sqlite >/dev/null && echo suite; ls emercoin/wallet.dat; } 2>&1"; }

note "install"
T=1500 C apps.install.mutate --appId "$APP" > "$W/install.log" 2>&1 &
inst=$!
over() { ready || ! kill -0 $inst 2>/dev/null; }
until_ 900 "installing" over; sleep 5
if ready; then ok "installed"; else fail "not installed"; tail -c 3000 "$W/install.log"; report; echo; echo "umbrel ($MODE): not good"; exit 1; fi
until_ 300 "all nine parts are well" healthy && ok "all nine parts are well" || { echo "        $WHY"; report; }
keys > "$W/keys.1"; cat "$W/keys.1"
is "each part made its own keys and data" "$(grep -cE '^[0-9a-f]{64}|^suite$|wallet.dat$' "$W/keys.1")" 4

note "who gets in"
door() { curl -sk -m 10 --resolve "umbrel.local:26601:$ADDR" "$@"; }
is "without the owner's login: sent to the login" "$(door -o /dev/null -w '%{http_code} %{redirect_url}' https://umbrel.local:26601/console | grep -c '^302 .*app-auth')" 1
U > "$W/inside" <<X
ip=\$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' ${APP}_lbrtynet_1)
img=\$(docker inspect -f '{{.Image}}' ${APP}_chain-gate_1)
docker run --rm -i --network umbrel_main_network --entrypoint python "\$img" -I - "\$ip" <<'P'
import socket, sys
for p in (46601, 46607, 46602, 46660, 46662, 46663, 8000, 46653):
    s = socket.socket(); s.settimeout(2)
    print("OPEN" if s.connect_ex((sys.argv[1], p)) == 0 else "shut", p)
P
X
is "another app on this Umbrel reaches none of it" "$(grep -c '^shut' "$W/inside") $(grep -c '^OPEN' "$W/inside")" "8 0"
is "ports open to the network" "$(U <<< "docker ps --filter name=^${APP}_ --format '{{.Ports}}' | grep -oE '0\.0\.0\.0:[0-9]+' | sort -u | cut -d: -f2 | tr '\n' ' '" | tail -1)" "26622 26661 42424 "
is "Emercoin Core holds no password" "$(U <<< "p=\$(docker inspect ${APP}_chain-gate_1 | grep -oE 'EMERCOIN_RPC_PASS=[0-9a-f]+' | cut -d= -f2); [ \${#p} = 64 ] && docker inspect ${APP}_emercoin-core_1 ${APP}_skywire_1 ${APP}_ness-suite_1 ${APP}_ssh-gateway_1 | grep -c \"\$p\"" | tail -1)" 0

cat > "$W/browse.py" <<'P'
import os, sys
from playwright.sync_api import sync_playwright
addr, password, shots = sys.argv[1:4]
def login(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if ":2000/" in page.url or page.locator("input[type=password]").count() or "app-auth" in page.url:
        box = page.locator("input[type=password]").first
        box.wait_for(timeout=60000); box.fill(password); box.press("Enter")
        page.wait_for_url(lambda u: ":26601/" in u, timeout=60000)
    page.wait_for_load_state("load")
bad = 0
def check(ok, what, extra=""):
    global bad
    print(("  ok    " if ok else "  FAIL  ") + what + ("" if ok else " " + extra)); bad += not ok
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None, args=[f"--host-resolver-rules=MAP umbrel.local {addr}", "--disable-features=HttpsUpgrades,HttpsFirstBalancedModeAutoEnable"])
    c = b.new_context(ignore_https_errors=True, viewport={"width": 1440, "height": 900})
    page = c.new_page()
    try:
        login(page, "https://umbrel.local:26601/console")
        page.wait_for_timeout(4000)
        text = page.inner_text("body")
        check(page.url.startswith("https://umbrel.local:26601/console") and "Emercoin" in text and "Skywire" in text, "after the login, encrypted: the console opens", page.url + " " + text[:200])
        st = page.evaluate("fetch('/api/console/status').then(r => r.status)")
        check(st == 200, "and it knows its owner", str(st))
        page.screenshot(path=f"{shots}/console.png")
        r = page.goto("https://umbrel.local:26601/", wait_until="load"); page.wait_for_timeout(2500)
        check(page.is_visible("#no-domain-card") and not page.is_visible("#btn-create"), "no mail address without a domain of the owner's own")
        check(r.status == 200, "the Suite opens", str(r.status)); page.screenshot(path=f"{shots}/suite.png")
        check("strict-transport-security" not in r.headers, "no rule is set for the owner's other apps")
        page.goto("https://umbrel.local:26601/suite", wait_until="load"); page.wait_for_timeout(2500); page.screenshot(path=f"{shots}/all.png")
        r = page.goto("https://umbrel.local:26601/burn", wait_until="load"); page.wait_for_timeout(1500); page.screenshot(path=f"{shots}/burn.png")
    except Exception as e:
        page.screenshot(path=f"{shots}/broken.png"); check(False, "encrypted visit", f"{page.url} {e}")
    c = b.new_context(viewport={"width": 1440, "height": 900}); page = c.new_page()
    try:
        login(page, "http://umbrel.local:26601/console")
        text = page.inner_text("body"); link = page.locator("a").first.get_attribute("href")
        check("opens encrypted only" in text and "Emercoin" not in text and link == "https://umbrel.local:26601/", "after the login, not encrypted: one page that leads to the encrypted one, nothing else", page.url + " " + text[:200])
        st = page.evaluate("fetch('/api/console/status').then(r => r.status)")
        check(st == 403, "and no answer to anything else", str(st)); page.screenshot(path=f"{shots}/not-encrypted.png")
    except Exception as e:
        page.screenshot(path=f"{shots}/broken-http.png"); check(False, "visit without encryption", f"{page.url} {e}")
    b.close()
sys.exit(bad)
P
python3 "$W/browse.py" "$ADDR" "$PASS" "$W/shots" || bad=$((bad+$?))

note "restart the app"
T=1500 C apps.restart.mutate --appId "$APP" | tail -1
until_ 420 "well again after a restart" healthy && ok "well again after a restart" || echo "        $WHY"
keys > "$W/keys.2"; is "same keys and data" "$(grep -v suite "$W/keys.2")" "$(grep -v suite "$W/keys.1")"

note "restart the machine"
if [ "$MODE" = vm ]; then U <<< "systemctl reboot" ; sleep 25; else docker exec umbrel systemctl poweroff >/dev/null 2>&1; docker stop -t 90 umbrel >/dev/null; docker start umbrel >/dev/null
  ADDR="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' umbrel)"; fi
until_ 300 "umbrelOS is back" web
well_after_boot() { ready && healthy; }
until_ 600 "well again after the machine restarted" well_after_boot && ok "well again by itself after the machine restarted" || echo "        ${WHY:-}"
keys > "$W/keys.3"; is "same keys and data" "$(grep -v suite "$W/keys.3")" "$(grep -v suite "$W/keys.1")"

note "update"
sed -i -E 's/^version: .*/version: "99.0.0"/' "$W/store/$APP/umbrel-app.yml"; G commit -q -am newer; git -C "$W/store" push -q "$W/git/hub.git" master
newer() { listed && grep -q '"99.0.0"' "$W/registry.json"; }
U <<< "systemctl restart umbrel"; sleep 5; until_ 120 "umbrelOS is back" web
until_ 420 "the store shows the update" newer && ok "the store shows the update"
until_ 300 "ready to update" ready
T=1500 C apps.update.mutate --appId "$APP" | tail -1
until_ 420 "well after the update" well_after_boot && ok "well after the update" || echo "        ${WHY:-}"
is "the new version is installed" "$(U <<< "yq .version /home/umbrel/umbrel/app-data/$APP/umbrel-app.yml" | tail -1 | tr -d '"')" 99.0.0
keys > "$W/keys.4"; is "same keys and data" "$(grep -v suite "$W/keys.4")" "$(grep -v suite "$W/keys.1")"
python3 "$W/browse.py" "$ADDR" "$PASS" "$W/shots" || bad=$((bad+$?))
[ "$bad" = 0 ] || report

note "remove"
T=1500 C apps.uninstall.mutate --appId "$APP" | tail -1
gone() { [ "$(U <<< "docker ps -aq --filter name=^${APP}_ | wc -l" | tail -1)" = 0 ]; }
until_ 180 "removed" gone
is "nothing of it is left" "$(U <<< "ls -d /home/umbrel/umbrel/app-data/$APP 2>/dev/null; docker volume ls -q | grep $APP; docker network ls --format '{{.Name}}' | grep $APP; echo end" | tr '\n' ' ')" "end "
echo; [ "$bad" = 0 ] && echo "umbrel ($MODE): good" || echo "umbrel ($MODE): $bad not good"
exit "$((bad>0))"
