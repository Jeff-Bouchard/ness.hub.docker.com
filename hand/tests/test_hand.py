"""The one-line install from the first question to the end: real scripts, a terminal, a browser; docker is a
stand-in (fake-docker) and the machine check finds two things to fix that touch nothing.

    python3 hand/tests/test_hand.py [folder for pictures]      its five parts run side by side"""
import http.client, json, os, pathlib, pty, re, select, shutil, signal, subprocess, sys, tempfile, time

HUB = pathlib.Path(__file__).resolve().parents[2]
SHOTS, PART = sys.argv[1] if len(sys.argv) > 1 else "", os.environ.get("PART", "")
if not PART:
    runs = [subprocess.Popen([sys.executable, *sys.argv], env={**os.environ, "PART": x}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for x in ("well", "stop", "gone", "no", "pw")]
    outs = [x.communicate()[0] for x in runs]
    print("\n".join(outs)); sys.exit(any(x.returncode for x in runs))
bad = 0


def ck(what, good):
    global bad
    bad += not good
    print("  %s %s" % ("ok  " if good else "FAIL", what), flush=True)


class Run:
    def __init__(self, name, answer=b"\n", lang="en_US.UTF-8", desktop=True, start=True, **env):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="hand-%s-" % name))
        self.hub, self.out, b = self.t / "a hub", "", self.t / "bin"      # a space in the path, on purpose
        shutil.copytree(HUB, self.hub, ignore=shutil.ignore_patterns(".git", ".env*"))
        a = self.hub / "assemble.sh"                                      # the chain is asked every 30 s
        a.write_text(a.read_text().replace("sleep 30", "sleep 2").replace("prove panel 180", "prove panel 3"))
        (self.hub / "lib/doctor.sh").write_text('DOC_DESC=(); doctor_scan(){ echo "deep words"; DOC_DESC=("install packages: libxml2-dev" "raise swap to 1 GB" "a new thing without words"); }\n'
                                                'doctor_fix(){ [ "$DOCTOR_YES" = 1 ] && echo fixed > "%s/fixed"; sleep 1; }\n' % self.t)
        (self.hub / "e2e-test.sh").write_text("exit 0\n")
        b.mkdir()
        shutil.copy(HUB / "hand/tests/fake-docker", b / "docker")
        (b / "xdg-open").write_text('#!/bin/sh\necho "$1" >> "%s/opened"\n' % self.t)
        (b / "xdg-open").chmod(0o755)
        e = {k: v for k, v in os.environ.items() if not k.startswith(("SSH_", "NESS_", "DISPLAY", "WAYLAND"))}
        e.update(PATH="%s:%s" % (b, e["PATH"]), HOME=str(self.t), FAKE_DIR=str(self.t), LANG=lang, LC_ALL=lang, SUITE_BIND="loopback", **env)
        if desktop:
            e["DISPLAY"] = ":9"
        self.e, self.answer = e, answer
        if start:
            self.start()

    def start(self):
        self.pid, self.fd = pty.fork()
        if not self.pid:
            os.execvpe("bash", ["bash", str(self.hub / "deploy-ness.sh"), "--hand", "--no-update", "--docker"], self.e)

    def until(self, pattern, secs=60):
        end = time.time() + secs
        while time.time() < end:
            if re.search(pattern, self.out):
                return True
            if select.select([self.fd], [], [], .3)[0]:
                try:
                    self.out += os.read(self.fd, 65536).decode("utf-8", "replace")
                except OSError:
                    return bool(re.search(pattern, self.out))
        return False

    def go(self):
        ok = self.until(r"(n for no|n pour non)[^\n]*:")
        os.write(self.fd, self.answer)
        return ok

    def url(self):
        self.until(r"http://127\.0\.0\.1:\d+/[\w-]+/")
        return re.search(r"http://127\.0\.0\.1:\d+/[\w-]+/", self.out)[0]

    def finish(self):
        self.until(r"\0", 40)
        return os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])

    def clean(self):
        shutil.rmtree(self.t, ignore_errors=True)


def get(url, path="", host=None, method="GET"):
    m = re.match(r"http://([\d.]+):(\d+)(/.*)", url)
    c = http.client.HTTPConnection(m[1], int(m[2]), timeout=5)
    c.request(method, (m[3] + path) if not path.startswith("/") else path, headers={"Host": host or "%s:%s" % (m[1], m[2])})
    r = c.getresponse()
    return r.status, r.read()


from playwright.sync_api import sync_playwright
P = sync_playwright().start() if PART in ("well", "stop", "gone") else None
br = P and P.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)

def page(url, lang="en-US", w=1280, h=800, dark=False):
    c = br.new_context(viewport={"width": w, "height": h}, locale=lang, color_scheme="dark" if dark else "light")
    c.grant_permissions(["clipboard-read", "clipboard-write"], origin=url[:url.index("/", 8)])
    g = c.new_page(); g.errs = []; g.asked = []
    g.on("pageerror", lambda e: g.errs.append(str(e))); g.on("console", lambda m: m.type == "error" and g.errs.append(m.text))
    g.on("request", lambda r: g.asked.append(r.url)); g.goto(url); g.wait_for_selector(".key")
    return g

def hears(g):
    for _ in range(40):
        if g.evaluate("voice.currentTime > .4 && !voice.paused"): return
        g.wait_for_timeout(200)
    raise SystemExit("  FAIL nothing is read aloud")

def shot(g, name):
    if SHOTS: g.wait_for_timeout(500); g.screenshot(path="%s/%s.png" % (SHOTS, name))

if PART == "well":
    print("all goes well")
    r = Run("well", FAKE_SLEEP="1")
    ck("asks one question and lists what it would set up", r.go() and "Small helper" in r.out and "More room" in r.out and "a new thing without words" in r.out and "libxml2" not in r.out and "deep words" not in r.out)
    u = r.url(); g = page(u)
    ck("the browser is sent to the page", (r.t / "opened").read_text().strip() == u)
    ck("wrong name, wrong key, wrong file and every order are refused",
       [get(u, host="evil.example")[0], get(u, "/x/state")[0], get(u, "/")[0], get(u, "log")[0], get(u, "en-..%2fmake.mp3")[0], get(u, method="POST")[0], get(u, method="PUT")[0]] == [404] * 5 + [501] * 2)
    ck("listens on this computer only", "7F000001:" + "%04X" % int(re.search(r":(\d+)", u)[1]) in "".join(open("/proc/net/tcp").read().split()) or
       "0100007F:%04X" % int(re.search(r":(\d+)", u)[1]) in open("/proc/net/tcp").read())
    g.wait_for_selector("#read:not([hidden])", timeout=30000)
    ck("reading the chain shows how far", re.fullmatch(r"\d+ % done", g.text_content("#percent")) is not None); shot(g, "chain")
    g.click(".key >> nth=4"); ck("a key says what it does before it is lit", "Finds addresses" in g.text_content("#about") and "Not started" in g.text_content("#about"))
    g.wait_for_selector("#open:not([hidden])", timeout=30000)
    ck("ends with the way in", g.get_attribute("#open", "href") == "http://127.0.0.1:46601/console" and g.text_content("h1") == "Your NESS is ready")
    ck("six keys lit, tunnel and mesh said to be missing", g.eval_on_selector_all(".key", "k => k.map(x => x.dataset.is).join()") == "ok,ok,skip,later,ok,ok,ok,ok")
    quiet = not [x for x in g.asked if x.endswith(".mp3")]; g.click("#sound"); g.click(".key >> nth=0"); ck("silent until asked, then it reads aloud", quiet and g.get_attribute("#sound", "aria-pressed") == "true")
    hears(g); heard = [x.rsplit("/", 1)[1] for x in g.asked if x.endswith(".mp3")]
    ck("the key pressed is what it reads", heard[-1].startswith("en-0")); shot(g, "done")
    ck("nothing loaded from anywhere else, no errors", all(x.startswith(u) for x in g.asked) and not g.errs)
    ck("ends well, fixed what was agreed", r.finish() == 0 and (r.t / "fixed").exists())
    ck("the terminal stays in plain words", "[ness]" not in r.out and "Your NESS is ready" in r.out and "whole public record" in r.out)
    shutil.rmtree(r.t / ".ness/hand"); time.sleep(2)
    try: get(u); ck("the page ends with the install's folder", False)
    except OSError: ck("the page ends with the install's folder", True)
    r.clean()

if PART == "stop":
    print("something is wrong, in French, on a phone")
    r = Run("stop", b"o\n", "fr_FR.UTF-8", FAKE_BAD="coin"); r.go(); u = r.url(); g = page(u, "fr-CA", 390, 844, True)
    g.wait_for_selector("#lineBox:not([hidden])", timeout=60000)
    ck("stops at trust, nothing above starts", g.eval_on_selector_all(".key", "k => k.map(x => x.dataset.is).join()").endswith("ok,ok,stop,wait"))
    g.click("#sound"); hears(g)
    ck("reads the stop aloud, in French", [x.rsplit("/", 1)[1] for x in g.asked if x.endswith(".mp3")][0] == "fr-stop.mp3")
    g.click("#copy"); line = g.evaluate("navigator.clipboard.readText()")
    ck("gives the line that repairs", subprocess.run(["bash", "-n", "-c", line]).returncode == 0 and subprocess.run(["bash", "-c", "set -- %s; [ -f \"$2\" ]" % line]).returncode == 0)
    ck("no text from the machine becomes part of the page", "<b>" not in g.inner_html("main").replace("<b>Conf", "")); shot(g, "stop")
    ck("fits a phone, the whole piano in sight", g.evaluate("document.documentElement.scrollWidth <= 390 && document.querySelector('.piano').getBoundingClientRect().bottom <= innerHeight + 1"))
    ck("says it failed, keeps the details for this user only", r.finish() == 1 and "Arrêt ici" in r.out and (r.t / ".ness/hand/log").stat().st_mode & 0o77 == 0 and (r.t / ".ness/hand").stat().st_mode & 0o77 == 0)
    shutil.rmtree(r.t / ".ness"); r.clean()

if PART == "gone":
    print("the black window is closed")
    r = Run("gone", FAKE_SLEEP="2"); r.go(); u = r.url(); g = page(u); time.sleep(2)
    os.kill(r.pid, signal.SIGKILL); os.waitpid(r.pid, 0)
    g.wait_for_selector("#lineBox:not([hidden])", timeout=15000)
    ck("the page says so and gives the line", g.text_content("h1") == "This page lost sight of the black window" and not g.errs)
    subprocess.run(["pkill", "-f", str(r.hub)]); shutil.rmtree(r.t / ".ness"); r.clean()

if PART == "no":
    print("no, and no desktop")
    r = Run("no", b"?\n"); r.go()
    ck("? shows the exact list and asks again", r.until(r"libxml2-dev[\s\S]*n for no") and not (r.t / "fixed").exists()); os.write(r.fd, b"n\n")
    said = subprocess.run(["bash", "-c", 'HUB="%s"; . "$HUB/lib/hand.sh"; grep "_d_add " "$HUB/lib/doctor.sh" | sed "s/.*_d_add \\"//; s/\\" .*//" | while read -r l; do hand_plain "$l"; done' % HUB],
                          capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}).stdout.splitlines()
    known = {l.split("=", 1)[1] for l in (HUB / "hand/words.en").read_text().splitlines() if l.startswith("fix.")}
    ck("everything the machine check can propose has plain words", len(said) >= 25 and all(x in known for x in said))
    ck("n changes nothing and leaves nothing", r.finish() == 1 and not (r.t / "fixed").exists() and not (r.t / ".ness/hand").exists() and "Nothing was changed" in r.out); r.clean()
    r = Run("ssh", desktop=False); r.go(); rc = r.finish()
    ck("without a desktop the terminal says it all", rc == 0 and not (r.t / "opened").exists() and r.out.count("♪") == 6 and "To see your NESS, type:" in r.out and "http" not in r.out)
    shutil.rmtree(r.t / ".ness", ignore_errors=True); r.clean()

if PART == "pw":
    print("the password, and a run without --hand")
    for typed, good in ((b"wrong\n", False), (b"Zq7-horse\n", True)):
        r = Run("pw", desktop=False, start=False)
        (r.t / "bin/id").write_text("#!/bin/sh\n[ \"$1\" = -u ] && echo 1000 || echo someone\n")
        (r.t / "bin/sudo").write_text("""#!/bin/bash
f=%s/pw
case "$*" in *-v) printf '%%s' "$2" >/dev/tty; read -rs p </dev/tty; [ "$p" = Zq7-horse ] && touch $f; exit ;; -n*) [ -f $f ] || exit 1; shift; exec "$@" ;; *) exec "$@" ;; esac
""" % r.t)
        for f in ("id", "sudo"): (r.t / "bin" / f).chmod(0o755)
        r.start(); r.until("  > "); os.write(r.fd, typed)
        if good: r.go()
        rc = r.finish()
        ck("the right password goes on, asked once" if good else "a wrong password changes nothing", (rc == 0 and r.out.count("  > ") == 1) if good else
           (rc == 1 and "Nothing was changed" in r.out and not (r.t / "fixed").exists() and not (r.t / ".ness/hand").exists()))
        ck("the password is in no file", not [f for f in r.t.rglob("*") if f.is_file() and f.parent.name != "bin" and "a hub" not in str(f) and typed.strip() in f.read_bytes()])
        r.clean()
    r = Run("plain", desktop=False, start=False)
    o = subprocess.run(["bash", str(r.hub / "assemble.sh")], env=r.e, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=50)
    ck("the plain run is as before", o.returncode == 0 and "Every layer stands on the one beneath it, except layer 2.5" in o.stdout and not re.search(r"/dev/tty|not found|No such|unbound", o.stderr) and not (r.t / ".ness/hand").exists())
    r.clean()

if P:
    br.close(); P.stop()
if PART == "no":
    ck("every sentence has its voice, and none is out of date", subprocess.run([sys.executable, str(HUB / "hand/voice/make.py"), "--check"]).returncode == 0)
print("%s failed" % bad); sys.exit(bool(bad))
