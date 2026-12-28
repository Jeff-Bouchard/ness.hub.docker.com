"""The one line from the README, for real: a terminal, a person's keys, a real install, the real chain.
Nothing is a stand-in. Watches the page's state on a desktop, and writes the terminal as an asciicast.

    python3 real_run.py --branch master --minutes 330 --cast run.cast [--password secret] [-- --native ...]
    python3 real_run.py --screen          only the word "ness", on a machine without a screen: does it say that NESS runs?

Ends with 0 only when the install says it is ready, the console answers, and a second run is as good."""
import argparse, json, os, re, shutil, subprocess, sys, threading, time, urllib.request

WIN = os.name == "nt"
a = argparse.ArgumentParser()
a.add_argument("--branch", default="master"); a.add_argument("--minutes", type=float, default=330)
a.add_argument("--password", default=""); a.add_argument("--root-password", default=""); a.add_argument("--cast", default="run.cast")
a.add_argument("--screen", action="store_true"); a.add_argument("--headless", action="store_true", help="over SSH, no desktop: what is said, and the word ness")
a.add_argument("--stop-at", default="", help="good enough: this layer is being worked on (0 = the chain is being read)")
a.add_argument("--must", default="", help="layers that have to be proven, such as 0,1,2.5,5,7"); a.add_argument("rest", nargs="*")
A = a.parse_args()
LINE = """u=https://raw.githubusercontent.com/Jeff-Bouchard/ness.hub.docker.com/%s/get.sh; (for i in 1 2 3 4 5; do wget -T20 -t2 -qO- $u || curl -m60 -fsSL $u && exit; sleep 3; done; echo 'echo "GitHub did not answer. Check the internet connection, then paste the line again."') 2>/dev/null | """ % A.branch
if A.branch != "master": LINE += "NESS_HUB_BRANCH=%s " % A.branch
LINE += "bash" + (" -s -- " + " ".join(A.rest) if A.rest else "")
HOME = os.path.expanduser("~")
STATE = os.path.join(os.environ.get("NESS_HOME") or os.path.join(HOME, ".ness"), "hand")


class Terminal:
    def __init__(self, line):
        self.text, self.code, self.t0 = "", None, time.time()
        self.cast = open(A.cast, "a", encoding="utf-8")
        self.cast.write(json.dumps({"version": 2, "width": 110, "height": 32, "title": line}) + "\n")
        if WIN:
            import winpty
            bash = r"C:\Program Files\Git\bin\bash.exe"
            self.p = winpty.PtyProcess.spawn([bash, "--login", "-i", "-c", line], dimensions=(32, 110))
        else:
            import pty
            self.pid, self.fd = pty.fork()
            if not self.pid:
                os.execvp("bash", ["bash", "-c", line])
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        while True:
            try:
                s = self.p.read(4096) if WIN else os.read(self.fd, 4096).decode("utf-8", "replace")
            except (OSError, EOFError):
                break
            if not s and not WIN: break
            self.text += s
            self.cast.write(json.dumps([round(time.time() - self.t0, 3), "o", s]) + "\n"); self.cast.flush()
        self.code = self.p.wait() if WIN else os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])

    def close(self, why):
        print(re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", self.text)[-3000:]); sys.stdout.flush(); print("STUCK: " + why, flush=True); os._exit(1)

    def write(self, s):
        self.p.write(s) if WIN else os.write(self.fd, s.encode())


def ev_any(): return bool(events())


def events():
    try:
        return [(l.split("\t") + ["", ""])[:3] for l in open(os.path.join(STATE, "events"), encoding="utf-8", errors="replace").read().splitlines()]
    except OSError:
        return []


def run(minutes):
    print("$ " + LINE, flush=True)
    t, end, typed, rooted, asked, seen = Terminal(LINE), time.time() + minutes * 60, 0, False, False, 0
    while t.code is None and time.time() < end:
        time.sleep(1)
        # like a person: types only at a prompt that came with an explanation, and not into one that did not
        if A.root_password and not rooted and re.search(r"administrator password.*\n.*Nothing shows[^\n]*\n[^\n]*: *$", t.text, re.S):
            t.write(A.root_password + "\n"); rooted = True
        prompts = len(re.findall(r"(?m)^  > ", t.text))
        if A.password and prompts > typed and "password you log in with" in re.sub(r"\s+", " ", t.text).replace("the one you log in with", "password you log in with"):
            t.write(A.password + "\n"); typed = prompts
        if re.search(r"\[sudo\] [^\n]*: *$", t.text): t.close("a bare sudo prompt, with no word of explanation")
        if not ev_any() and time.time() - t.t0 > 900: t.close("nothing at all for 15 minutes")
        if not asked and re.search(r"n (for no|pour non),[^\n]*:", t.text):
            time.sleep(1); t.write("\r" if WIN else "\n"); asked = True
        ev = events()
        for e in ev[seen:]:
            if e[1] != "wait" or seen % 20 == 0: print("  %6.1f min  %s" % ((time.time() - t.t0) / 60, "  ".join(e)), flush=True)
            seen += 1
        if A.stop_at and any(e[0] == A.stop_at and e[1] == "wait" and "block" in e[2] for e in ev):
            print("reading the chain: far enough for this run"); return 0, ev, t
        url = os.path.join(STATE, "url")
        if os.path.exists(url) and not getattr(t, "page", None):
            t.page = open(url).read().strip()
            s = json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(t.page + "state", timeout=10))
            print("  the page answers: " + s["now"], flush=True)
    time.sleep(2)
    return t.code, events(), t


def screen(minutes=3):
    """The word "ness", as somebody types it who logged in again."""
    t, end = Terminal("ness"), time.time() + minutes * 60
    while time.time() < end and t.code is None and not re.search(r"NESS +running", re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", t.text)): time.sleep(1)
    if t.code is not None or time.time() >= end: t.close("ness does not say that NESS runs")
    t.write("q")
    while t.code is None and time.time() < end: time.sleep(.2)
    print("ness: runs, and closes with q" if t.code == 0 else "ness ended with %s" % t.code, flush=True); return t.code


if os.path.exists(A.cast) and not A.screen: os.remove(A.cast)
if A.screen: sys.exit(screen())
code, ev, t = run(A.minutes)
print("\n---- terminal ----\n" + re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", t.text)[-6000:])
log = os.path.join(STATE, "log")
if code != 0:
    print("---- log ----"); print(open(log, encoding="utf-8", errors="replace").read()[-12000:] if os.path.exists(log) else "(none)")
    sys.exit("not ready: exit %s after %.0f minutes" % (code, (time.time() - t.t0) / 60))
if A.stop_at: sys.exit(0)
late = [e[0] for e in ev if e[1] == "later"]
if late: print(open(log, encoding="utf-8", errors="replace").read()[-6000:]); sys.exit("installed, but not joined: layer " + ", ".join(late))
missing = [k for k in A.must.split(",") if k and [k, "ok"] not in [e[:2] for e in ev]]
if missing: sys.exit("not proven here, and it should be: layer " + ", ".join(missing))
done = [e for e in ev if e[1] == "done"]
if not done: sys.exit("ended without a word")
page = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(done[-1][2], timeout=30)
print("the console answers: %s, %d bytes" % (page.status, len(page.read())))
if A.headless:
    said = re.sub(r"\s+", " ", re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", t.text)); want = ("Leave this window open for now", "You may close this window now", "Your NESS is ready", "To see your NESS, type: ness")
    if [x for x in want if x not in said] or "http://" in said.split("n for no")[-1]: sys.exit("without a screen it should say: " + "; ".join(want) + "; and no address")
    if screen(): sys.exit(1)
print("\nonce more, as everyone is told to when something is off")
code, ev, t = run(45)
print("ready again" if code == 0 else open(log, encoding="utf-8", errors="replace").read()[-8000:])
sys.exit(code or 0)
