"""poisoner.sh on a real Windows with Git Bash: the page opens in the browser the script finds, the real
folder window of Windows gets the path the page offers, the browser is closed and must come back
protected. The script under test differs in one place only: the browser starts with an empty profile
of its own and a door for this test to look in.
Needs: pywinpty, websocket-client, pywinauto.
"""
import json, os, re, socket, subprocess, sys, tempfile, threading, time, urllib.request
import websocket
from PIL import ImageGrab
from pywinauto import Desktop
from winpty import PtyProcess

BASH = r"C:\Program Files\Git\bin\bash.exe"
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
T = tempfile.mkdtemp(prefix="person-")
with socket.socket() as s:      # a free one each time: an Edge that is still ending may hold the last one
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
bad = 0
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ok(good, what):
    global bad
    bad |= not good
    print(("ok   " if good else "BAD  ") + what, flush=True)


def tabs():
    return json.load(op.open("http://127.0.0.1:%d/json" % PORT, timeout=3))


def call(url, method, params):
    w = websocket.create_connection(url, timeout=20, suppress_origin=True)
    w.send(json.dumps({"id": 1, "method": method, "params": params}))
    while True:
        m = json.loads(w.recv())
        if m.get("id") == 1:
            w.close()
            return m.get("result", m)


def ev(t, js, wait=True):
    return call(t["webSocketDebuggerUrl"], "Runtime.evaluate", {"expression": js, "awaitPromise": wait, "returnByValue": True, "userGesture": True})["result"].get("value")


def until(f, secs):
    end = time.time() + secs
    while time.time() < end:
        try:
            r = f()
            if r:
                return r
        except Exception:
            pass
        time.sleep(.5)


script = open(ROOT + "/poisoner.sh", encoding="utf-8", newline="").read().replace("\r\n", "\n")
door = '*) set -- "$RUN" --no-first-run --no-default-browser-check --remote-debugging-port=%d "--remote-allow-origins=*" "--user-data-dir=%s" "$1" ;;' % (PORT, T.replace("\\", "/") + "/profile")
assert script.count('*) set -- "$RUN" "$1" ;;') == 1
open(T + "/line.sh", "w", encoding="utf-8", newline="\n").write(script.replace('*) set -- "$RUN" "$1" ;;', door))
env = {**os.environ, "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"}
term = PtyProcess.spawn([BASH, "--login", "-c", "cat '%s/line.sh' | bash" % T.replace("\\", "/")], env=env, dimensions=(50, 200))
out = [""]


def read():
    while True:
        try:
            out[0] += term.read(4096)
        except EOFError:
            return


threading.Thread(target=read, daemon=True).start()
said = lambda: re.sub(r"\x1b\[[\d;?]*[A-Za-z]", "", out[0])
page = lambda: next(p for p in tabs() if p["type"] == "page" and re.match(r"http://127.0.0.1:\d+/(again|later)?$", p["url"]))

until(lambda: "Enter for 1" in said() or "opens now" in said(), 90)      # the whole list, not only its first line
found = re.findall(r"^\s+\d  (\w+)\s*$", said(), re.M)
ok(found == ["Edge", "Chrome"], "it finds the browsers of this Windows: %s" % found)
if "In which browser?" in said():
    term.write("\r")
ok(bool(until(page, 60)), "the browser opens with the page")
if not until(page, 1):
    print(said())
    sys.exit(1)
print("     " + json.load(op.open("http://127.0.0.1:%d/json/version" % PORT))["Browser"])
# How long a browser takes to start is its own affair. How long the script let it wait for the page is written down by the browser.
ok(bool(until(lambda: ev(page(), "document.querySelectorAll('li').length") == 4, 40)), "  with the four steps")
waited = ev(page(), "(t => Math.round(t.responseEnd - t.requestStart))(performance.getEntriesByType('navigation')[0])")
ok(waited is not None and waited < 1000, "  and the script answered at once: %s ms (the browser needed %s ms to show it)" % (waited, ev(page(), "Math.round(performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd)")))
ok(ev(page(), "document.body.dataset.is") != "on", "it claims nothing yet")
folder = ev(page(), "[...document.querySelectorAll('#steps code')].pop().textContent")
ok(folder == os.path.join(os.environ["USERPROFILE"], "NESS-Data-Poisoner") and os.path.exists(folder + "\\manifest.json"), "the folder to paste: %s" % folder)
op.open(urllib.request.Request("http://127.0.0.1:%d/json/new?chrome://extensions/" % PORT, method="PUT"))
e = until(lambda: next(p for p in tabs() if "://extensions" in p["url"]), 15)
time.sleep(2)
ev(e, "chrome.developerPrivate.updateProfileConfiguration({inDeveloperMode:true})")
time.sleep(1)
ev(e, "window.r = 'open'; chrome.developerPrivate.loadUnpacked({failQuietly:true}).then(x => r = 'loaded ' + JSON.stringify(x || 0)).catch(x => r = 'refused: ' + x.message); 1", False)
win = until(lambda: next(w for w in Desktop(backend="win32").windows(class_name="#32770") if w.is_visible() and w.descendants(class_name="Edit")), 20)
ok(win is not None, "the folder window of Windows: %s" % (win.window_text() if win else [w.window_text() for w in Desktop(backend="win32").windows()]))
if win:
    edit = [d for d in win.descendants(class_name="Edit") if d.is_visible()][-1]      # the line "Folder:"
    print("     labels:", [d.window_text() for d in win.descendants(class_name="Static") if d.is_visible() and d.window_text()])
    until(lambda: win.is_enabled() and edit.is_enabled(), 10)
    edit.set_edit_text(folder)
    ok(bool(until(lambda: edit.window_text() == folder, 5)), "the folder is in the line")
    time.sleep(1)
    names = [b.window_text() for b in win.descendants(class_name="Button")]
    button = next(b for b in win.descendants(class_name="Button") if "Select Folder" in b.window_text().replace("&", ""))
    print("     buttons:", names)
    for press in range(1, 6):      # a window that is still busy drops a click; a person presses again too
        button.click()
        if until(lambda: not win.is_visible(), 3):
            break
    ok(not win.is_visible(), "the folder window closes (pressed %d times)" % press)
works = bool(until(lambda: ev(page(), "document.body.dataset.is") == "on", 40))
ok(works, "the page turns to: it works")
if not works:      # what a person would see now
    ImageGrab.grab().save("stuck.png")
    try:
        print("     the folder window:", win.is_visible() and [edit.window_text(), [d.window_text() for d in win.descendants(class_name="Button")]])
    except Exception as x:
        print("     the folder window is gone:", type(x).__name__)
    print("     windows:", [w.window_text() for w in Desktop(backend="win32").windows() if w.is_visible() and w.window_text()])
    print("     loading said:", ev(e, "window.r"))
    print("     extensions:", ev(e, "chrome.developerPrivate.getExtensionsInfo().then(l => JSON.stringify(l.map(x => [x.name, x.version, x.state, x.path, x.manifestErrors, x.runtimeErrors])))"))
    print("     the page:", ev(page(), "[document.body.dataset.is, navigator.hardwareConcurrency, new Date().getTimezoneOffset(), document.visibilityState].join()"))
ok(bool(until(lambda: "Data Poisoner is on" in said(), 10)), "the terminal says so too")
try:
    call(json.load(op.open("http://127.0.0.1:%d/json/version" % PORT))["webSocketDebuggerUrl"], "Browser.close", {})
except Exception:
    pass
print("     (the browser is closed)")
ok(bool(until(lambda: page()["url"].endswith("/again"), 60)), "it opens again by itself")
ok(bool(until(lambda: ev(page(), "document.body.dataset.is") == "on", 30)), "the page: still on after closing")
ok(bool(until(lambda: not term.isalive(), 40)) and term.exitstatus == 0 and "Done." in said(), "the terminal says done and ends with 0")
if bad:
    print(said())
try:
    call(json.load(op.open("http://127.0.0.1:%d/json/version" % PORT))["webSocketDebuggerUrl"], "Browser.close", {})
except Exception:
    pass
sys.exit(bad)
