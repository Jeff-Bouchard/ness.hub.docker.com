#!/usr/bin/env python3
"""poisoner.sh as a person lives it, on a Debian desktop with a real browser (Chromium or Brave).

The line is pasted into a real terminal, the real page opens, the real buttons are pressed with the
mouse (Home, the folder, Open), the browser is closed and must come back protected.
  person.py                   all of that; the script must end well
  person.py --older           the control: version 0.23.0 still runs, so the page must ask for the reload arrow. After the arrow it
                              is on. Then the old files come back, whose protection ends with a restart: it must say OFF.
                              The script must notice it and say OFF
  person.py --mess            a wrong download, a strange folder, no screen: nothing may break
Needs: a normal user, Xvfb around it, openbox, xdotool, python3-websocket. --shots DIR keeps pictures.
"""
import json, os, pty, re, shutil, signal, subprocess, sys, tempfile, threading, time, urllib.request
import websocket

SH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "poisoner.sh")
arg = sys.argv[1:]
shots = arg[arg.index("--shots") + 1] if "--shots" in arg else None
keep = tempfile.TemporaryDirectory(prefix="person-", ignore_cleanup_errors=True)
home = keep.name
folder = home + "/NESS-Data-Poisoner"
bad = 0
exe, name = next((p, n) for p, n in (("/opt/brave.com/brave/brave", "brave-browser"), ("/usr/lib/chromium/chromium", "chromium")) if os.path.exists(p))
LANG = os.environ.get("WORDS", "C.UTF-8")
PORT = 9000 + os.getpid() % 900
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ok(good, what):
    global bad
    bad |= not good
    print(("ok   " if good else "BAD  ") + what, flush=True)


def picture(n):
    if shots:
        subprocess.run(["import", "-window", "root", "%s/%s.png" % (shots, n)])


def x(*a):
    return subprocess.run(["xdotool", *a], capture_output=True, text=True).stdout.strip()


def tabs():
    return json.load(op.open("http://127.0.0.1:%d/json" % PORT, timeout=3))


def ev(t, js, wait=True):
    w = websocket.create_connection(t["webSocketDebuggerUrl"], timeout=15, http_no_proxy=["127.0.0.1"])
    w.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": js, "awaitPromise": wait, "returnByValue": True, "userGesture": True}}))
    while True:
        m = json.loads(w.recv())
        if m.get("id") == 1:
            w.close()
            return m["result"]["result"].get("value")


def until(f, secs):
    end = time.time() + secs
    while time.time() < end:
        try:
            r = f()
            if r:
                return r
        except Exception:
            pass
        time.sleep(.4)


class Terminal:
    """a real terminal with the script in the pipe, as the line does it"""
    def __init__(self, env, args="", sh=SH):
        self.out = ""
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execve("/bin/bash", ["bash", "-c", "cat %s | bash -s -- %s" % (sh, args)], env)
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        while True:
            try:
                b = os.read(self.fd, 4096)
            except OSError:
                break
            if not b:
                break
            self.out += b.decode("utf-8", "replace")

    def end(self, secs):
        t = time.time() + secs
        while time.time() < t:
            p, st = os.waitpid(self.pid, os.WNOHANG)
            if p:
                time.sleep(.3)
                return os.waitstatus_to_exitcode(st)
            time.sleep(.2)
        os.kill(self.pid, signal.SIGTERM)


env = {**os.environ, "HOME": home, "LANG": LANG, "LC_ALL": LANG, "TERM": "xterm", "PATH": home + "/.bin:" + os.environ["PATH"]}
os.makedirs(home + "/.bin")
with open(home + "/.bin/" + name, "w") as f:      # the real browser, with a door for this test to look in
    f.write('#!/bin/sh\necho $$ > %s/.pid\nexec %s --no-first-run --no-default-browser-check --password-store=basic --user-data-dir=%s/.browser '
            '--remote-debugging-port=%d "--remote-allow-origins=*" "$@"\n' % (home, exe, home, PORT))
os.chmod(home + "/.bin/" + name, 0o755)
pid = lambda: int(open(home + "/.pid").read())


def mess():
    def run(what, want, rc, more={}, **e):
        t = Terminal({**env, **more}, **e)
        got = t.end(60)
        good = got == rc and want in t.out
        ok(good, what)
        if not good:
            print(got, t.out)
    txt = open(SH).read()
    other = home + "/other.sh"
    open(other, "w").write(re.sub(r"^PRINT=\w+", "PRINT=" + "0" * 64, txt, flags=re.M))
    run("files that are not the checked ones are not installed", "Nothing was installed", 1, sh=other)
    ok(not os.path.exists(folder), "  and no folder is left behind")
    os.makedirs(folder)
    open(folder + "/mine.txt", "w").write("mine")
    run("a folder of the person's own is not touched", "already something else", 1)
    ok(os.listdir(folder) == ["mine.txt"], "  and holds what it held")
    os.rename(folder, home + "/mine")
    open(other, "w").write(txt[:len(txt) * 2 // 3])
    t = Terminal(env, sh=other)
    t.end(20)
    ok(not os.path.exists(folder) and "Data Poisoner:" not in t.out, "half a download does nothing")
    run("without a screen it says so", "no screen", 1, {"DISPLAY": "", "WAYLAND_DISPLAY": ""})
    broken = open(home + "/.bin/" + name).read()
    open(home + "/.bin/" + name, "w").write("#!/bin/sh\nexit 1\n")      # a browser that does not start
    t = Terminal(env)
    until(lambda: "Enter for 1" in t.out, 10) and os.write(t.fd, b"\r")
    at = until(lambda: re.search(r"type this at the top.*?(http://127.0.0.1:\d+/)", t.out, re.S), 60)
    ok(bool(at) and b"Four clicks" in op.open(at.group(1), timeout=5).read(), "a browser that does not start: it gives the address to type")
    ok("No such file" not in t.out and "line " not in t.out, "  and no program talk")
    if bad:
        print(t.out)
    os.kill(t.pid, signal.SIGINT)
    open(home + "/.bin/" + name, "w").write(broken)
    open(folder + "/page.js", "a").write("//x")
    run("a changed file is put right", "every file checked", 0, args="--files")
    dead = "http://127.0.0.1:9"
    run("run again: nothing to fetch", "here already", 0, {"https_proxy": dead, "HTTPS_PROXY": dead}, args="--files")


def live():
    older = "--older" in arg
    t = Terminal(env)
    page = lambda: next(p for p in tabs() if p["type"] == "page" and re.match(r"http://127.0.0.1:\d+/(again|later)?$", p["url"]))
    if until(lambda: "In which browser?" in t.out or "Dans quel" in t.out or page(), 40) is True:
        os.write(t.fd, b"\r")                       # more than one browser here: Enter takes the first
    ok(bool(until(page, 60)), "the browser opens with the page")
    if not until(page, 1):
        return print(t.out)
    # How long a browser takes to start is its own affair. How long the script let it wait for the page is written down by the browser.
    ok(bool(until(lambda: ev(page(), "document.querySelectorAll('li').length") == 4, 40)), "  with the four steps")
    waited = ev(page(), "(t => Math.round(t.responseEnd - t.requestStart))(performance.getEntriesByType('navigation')[0])")
    ok(waited is not None and waited < 1000, "  and the script answered at once: %s ms (the browser needed %s ms to show it)" % (waited, ev(page(), "Math.round(performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd)")))
    time.sleep(2)
    picture("1-steps")
    ok(ev(page(), "document.documentElement.scrollHeight <= innerHeight"), "  the four steps fit on the screen without scrolling (%s)" % ev(page(), "innerWidth + ' x ' + innerHeight"))
    h = ev(page(), "document.querySelector('h1').textContent")
    ok(ev(page(), "document.body.dataset.is") != "on", "it claims nothing yet: " + h)
    if older:
        new = {f: open(folder + "/" + f, "rb").read() for f in ("page.js", "content.js")}

        def before():
            for f in new:
                shutil.copy(os.environ["POISONER_REPO"] + "/" + f, folder + "/" + f)
        before()
    ext = ev(page(), "document.querySelector('code').textContent")
    ok(ext in ("chrome://extensions", "brave://extensions"), "the address to copy: %s" % ext)
    op.open(urllib.request.Request("http://127.0.0.1:%d/json/new?chrome://extensions/" % PORT, method="PUT"))
    e = until(lambda: next(p for p in tabs() if "://extensions" in p["url"]), 10)
    time.sleep(1.5)
    bar = "document.querySelector('extensions-manager').shadowRoot.querySelector('extensions-toolbar').shadowRoot"

    def press(what, where=bar):      # with the mouse, where the button really is on the screen (Brave has a bar on the right)
        at = ev(e, "(r=>[screenX+Math.min((outerWidth-innerWidth)/2,4)+r.x+r.width/2,screenY+outerHeight-innerHeight+r.y+r.height/2].join())(%s.querySelector('%s').getBoundingClientRect())" % (where, what))
        x("mousemove", *[str(int(float(v))) for v in at.split(",")])
        time.sleep(.3)
        x("click", "1")
    press("#devMode")
    time.sleep(1.5)
    picture("2-developer")
    press("#loadUnpacked")
    w = until(lambda: x("search", "--onlyvisible", "--name", "xtension director|pertoire de l").split(), 10)[-1]
    x("windowactivate", "--sync", w)
    time.sleep(.6)
    g = dict(l.split("=") for l in x("getwindowgeometry", "--shell", w).splitlines() if "=" in l)

    def click(px, py):
        x("mousemove", "--window", w, str(px), str(py))
        time.sleep(.2)
        x("click", "1")
        time.sleep(.9)
    click(60, 59)
    click(260, 84)
    picture("3-folder")
    click(int(g["WIDTH"]) - 50, int(g["HEIGHT"]) - 24)
    if older:
        ok(bool(until(lambda: ev(page(), "!document.querySelector('#arrow').hidden"), 25)), "an older version runs: the page asks for one more click: " + str(ev(page(), "document.querySelector('h1').textContent")))
        ok(ev(page(), "document.body.dataset.is") != "on" and until(lambda: "round arrow" in t.out, 10) is True and "is on" not in t.out, "  and neither the page nor the terminal says it is on")
        for f in new:
            open(folder + "/" + f, "wb").write(new[f])
        op.open("http://127.0.0.1:%d/json/activate/%s" % (PORT, page()["id"]))
        time.sleep(1.5)
        picture("3-arrow")
        op.open("http://127.0.0.1:%d/json/activate/%s" % (PORT, e["id"]))
        time.sleep(1.5)
        picture("3-reload")
        press("#dev-reload-button", "document.querySelector('extensions-manager').shadowRoot.querySelector('extensions-item-list').shadowRoot.querySelector('extensions-item').shadowRoot")
    ok(bool(until(lambda: ev(page(), "document.body.dataset.is") == "on", 25)), "the page turns to: it works")
    ok(ev(page(), "document.title").startswith("\u266a "), "  and the name of its tab too, for who still looks at the other one: " + ev(page(), "document.title"))
    rows = ev(page(), "[...document.querySelectorAll('#proof tr')].slice(1).map(r => [...r.children].map(c => c.textContent).join(' | ')).join('; ')")
    ok("|" in rows, "  what is real and what pages see: " + rows)
    op.open("http://127.0.0.1:%d/json/activate/%s" % (PORT, page()["id"]))
    time.sleep(1.5)
    picture("4-works")
    ok("Data Poisoner is on" in t.out or "est actif" in t.out, "the terminal says so too")
    if older:
        before()
    old = pid()
    os.kill(old, signal.SIGTERM)
    print("     (the browser is closed)")
    ok(bool(until(lambda: pid() != old and page(), 40)), "it opens again by itself")
    if older:
        ok(bool(until(lambda: ev(page(), "document.body.dataset.is") == "off", 40)), "control: the page notices that nothing is protected any more")
    else:
        ok(bool(until(lambda: ev(page(), "document.body.dataset.is") == "on", 30)), "the page: still on after closing")
    picture("5-again")
    rc = t.end(40)
    said = re.sub(r"\x1b\[[\d;]*m", "", t.out)
    if older:
        ok(rc == 1 and "It is OFF" in said and "Done." not in said, "control: the terminal says OFF and ends with 1")
    else:
        ok(rc == 0 and ("Done." in said or "C'est fait." in said), "the terminal says done and ends with 0")
    if shots:
        open(shots + "/terminal.txt", "w").write(said)
    if bad:
        print(rc, said)


wm = subprocess.Popen(["openbox"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
try:
    mess() if "--mess" in arg else live()
finally:
    try:
        os.kill(pid(), signal.SIGTERM)
        time.sleep(2)
    except Exception:
        pass
    wm.kill()
sys.exit(bad)
