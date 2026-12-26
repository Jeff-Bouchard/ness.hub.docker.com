"""Makes the film that shows and says how to install NESS: hand/film/install-<language>.mp4 and a still.
The black window's text comes from lib/hand.sh in a real terminal, the page is the real one (hand/hand.py,
hand/page.html) fed with the steps of an install; the waits are cut. Offline voice, see hand/voice/make.py.
Needs ffmpeg, playwright and pyte here, and the voice's own Python.

    python3 hand/film/film.py <language> <voice folder> <voice python> [work folder]"""
import json, os, pathlib, pty, re, select, subprocess, sys, tempfile, time, html
import pyte
from playwright.sync_api import sync_playwright

LANG, VOICE, VPY = sys.argv[1], sys.argv[2], sys.argv[3]
HERE = pathlib.Path(__file__).resolve().parent; HUB = HERE.parents[1]
W = pathlib.Path(sys.argv[4] if len(sys.argv) > 4 else tempfile.mkdtemp(prefix="film-")); W.mkdir(parents=True, exist_ok=True)
say = dict(l.split("=", 1) for l in (HERE / ("words." + LANG)).read_text("utf-8").splitlines() if "=" in l)
page_words = dict(l.split("=", 1) for l in (HUB / "hand" / ("words." + LANG)).read_text("utf-8").splitlines() if "=" in l)
LINE = re.search(r"curl -fsSL \S+/master/get\.sh \| bash", (HUB / "README.md").read_text("utf-8"))[0]
FPS, SIZE = 25, (1280, 800)
STILL = """import sys, base64, os
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None); g = b.new_page(viewport={"width": 960, "height": 600})
    g.set_content('<body style="margin:0"><img style="width:960px" src="data:image/png;base64,%s"><svg style="position:absolute;left:400px;top:318px;width:160px" viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" fill="#ffc933" stroke="#0d2747" stroke-width="5"/><path d="M38 28v44l36-22z" fill="#0d2747"/></svg>' % base64.b64encode(open(sys.argv[1], "rb").read()).decode())
    g.screenshot(path=sys.argv[2]); b.close()
"""

# ── the voice ──
(W / "say.py").write_text("""import sys, json, pathlib
sys.argv = ["make.py", %r]; sys.path.insert(0, %r)
import make
for k, t in json.loads(pathlib.Path(%r).read_text()).items(): make.speak(%r, t, pathlib.Path(%r) / (k + ".mp3"))
""" % (VOICE, str(HERE.parent / "voice"), str(W / "say.json"), LANG, str(W)))
spoken = json.dumps({k: v for k, v in say.items() if k.isdigit()})
same = (W / "said.json").exists() and (W / "said.json").read_text() == spoken + '2'      # said before in this work folder
(W / "say.json").write_text(spoken)
if not same:
    subprocess.run([VPY, str(W / "say.py")], check=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    (W / "said.json").write_text(spoken + "2")
length = {k: float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(W / (k + ".mp3"))])) for k in say if k.isdigit()}

# ── the black window: what lib/hand.sh really prints ──
home = pathlib.Path(tempfile.mkdtemp(prefix="film-home-")); (home / "bin").mkdir()
(home / "bin/sudo").write_text('#!/bin/bash\ncase "$*" in *-v) printf "%s" "$2" >/dev/tty; read -rs p </dev/tty; echo >/dev/tty; exit 0;; -n*) exit 1;; esac\n')
(home / "bin/id").write_text("#!/bin/sh\necho 1000\n"); (home / "bin/xdg-open").write_text("#!/bin/sh\n")
for f in (home / "bin").iterdir(): f.chmod(0o755)
script = r'''HUB=%s; ness_windows() { return 1; }; . "$HUB/lib/ports.sh"; . "$HUB/lib/hand.sh"; ness_windows() { return 1; }
hand_hello; hand_password
hand_ask "install packages: git" "Yggdrasil" "NESS node" "LBRTYnet" "Skywire" || exit 1
hand_page; echo READY; read -r x; hand setup now; read -r x''' % HUB
pid, fd = pty.fork()
if not pid:
    os.execvpe("bash", ["bash", "-c", script], {"PATH": "%s/bin:%s" % (home, os.environ["PATH"]), "HOME": str(home), "LANG": "fr_FR.UTF-8" if LANG == "fr" else "en_US.UTF-8", "DISPLAY": ":0", "TERM": "xterm-256color"})
screen = pyte.Screen(96, 27); stream = pyte.ByteStream(screen); PROMPT = "~ $ "
stream.feed(PROMPT.encode()); raw = b""


def until(pat, secs=20):
    global raw
    end = time.time() + secs
    while time.time() < end and not re.search(pat, raw.decode("utf-8", "replace")):
        if select.select([fd], [], [], .3)[0]:
            b = os.read(fd, 65536); raw += b; stream.feed(b.replace(b"READY\r\n", b""))
    time.sleep(.2)
    assert re.search(pat, raw.decode("utf-8", "replace")), (pat, raw)


COLORS = {"brown": "#ffc933", "yellow": "#ffc933", "green": "#7ee08a", "red": "#ff8f7a"}


def term():
    out = []
    for y in range(screen.lines):
        row = screen.buffer[y]
        out.append("".join('<span style="color:%s">%s</span>' % (COLORS[c.fg], html.escape(c.data)) if c.fg in COLORS else html.escape(c.data) for c in (row[x] for x in range(screen.columns))).rstrip())
    cy, cx = screen.cursor.y, screen.cursor.x
    plain = "".join(screen.buffer[cy][x].data for x in range(cx)); out[cy] = html.escape(plain) + "<i class=cur></i>"
    while out and not out[-1]: out.pop()
    return "\n".join(out)


# ── the set ──
SET = """<!doctype html><meta charset=utf-8><style>
@font-face { font-family: Fredoka; src: url(data:font/woff2;base64,%s) format("woff2"); font-weight: 300 700 }
* { box-sizing: border-box } body { margin: 0; width: 1280px; height: 800px; overflow: hidden; background: #bfdcf7; font: 500 30px/1.35 Fredoka; color: #0d2747 }
#stage { position: absolute; inset: 0 0 132px 0 } #cap { position: absolute; left: 0; right: 0; bottom: 0; height: 132px; background: #0d2747; color: #fff; display: grid; place-items: center; text-align: center; padding: 0 70px; font-size: 32px; text-wrap: balance }
.win { position: absolute; left: 60px; top: 34px; width: 1160px; height: 600px; border-radius: 16px; background: #0b1524; color: #e9f0f8; box-shadow: 0 18px 50px #0d274766; overflow: hidden }
.win header { height: 42px; background: #22344d; font: 500 20px/42px Fredoka; padding: 0 20px } .win pre { margin: 0; padding: 16px 20px; font: 500 18.5px/1.42 "JetBrains Mono", monospace; white-space: pre-wrap; overflow-wrap: anywhere }
.cur { display: inline-block; width: .6em; height: 1.1em; background: #ffc933; vertical-align: -.2em }
h1 { font-size: 120px; font-weight: 600; margin: 0; line-height: 1 } .mid { position: absolute; inset: 0; display: grid; place-content: center; justify-items: center; gap: 34px; text-align: center }
.two { display: flex; gap: 50px } .icon { width: 430px; background: #fff; border-radius: 26px; padding: 30px; box-shadow: 0 7px 0 #8db8e2 } .icon b { display: grid; place-items: center; width: 130px; height: 96px; margin: 0 auto 18px; border-radius: 14px; background: #0b1524; color: #ffc933; font: 700 46px "JetBrains Mono" }
code { font: 500 21px/1.5 "JetBrains Mono"; background: #fff; border-radius: 16px; padding: 20px 26px; box-shadow: 0 7px 0 #8db8e2; max-width: 1130px } code.on { background: #ffc933 }
.key { position: absolute; right: 100px; bottom: 60px; background: #fff; color: #0d2747; border-radius: 18px; padding: 18px 44px; font-size: 40px; font-weight: 600; box-shadow: 0 9px 0 #8db8e2 } .key.down { background: #ffc933; transform: translateY(7px); box-shadow: 0 2px 0 #d69d00 }
.menu { position: absolute; left: 430px; top: 190px; background: #fff; color: #0d2747; border-radius: 12px; padding: 10px; width: 300px; box-shadow: 0 12px 34px #0009; font-size: 27px } .menu p { margin: 0; padding: 8px 18px; border-radius: 8px } .menu .on { background: #ffc933 }
.mouse { position: absolute; width: 40px; filter: drop-shadow(0 2px 3px #0008) } .ring { position: absolute; border: 7px solid #ff5a3c; border-radius: 40px } img.page { position: absolute; inset: 0; width: 1280px; height: 668px }
</style><div id=stage></div><div id=cap></div>""" % __import__("base64").b64encode((HUB / "hand/fredoka.woff2").read_bytes()).decode()
MOUSE = '<svg class=mouse style="left:%dpx;top:%dpx" viewBox="0 0 24 32"><path d="M2 1v25l6-6 4 10 5-2-4-10h9z" fill="#fff" stroke="#0d2747" stroke-width="2"/></svg>'
window = lambda extra="", body=None: '<div class=win><header>%s</header><pre>%s</pre></div>%s' % (say["black"], term() if body is None else body, extra)
key = lambda down=False: '<div class="key%s">%s</div>' % (" down" if down else "", say["enter"])

P = sync_playwright().start(); br = P.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
cam = br.new_page(viewport={"width": SIZE[0], "height": SIZE[1]}); cam.set_content(SET); cam.evaluate("document.fonts.ready")
frames, notes, clock, shot = [], [], 0.0, 0          # (picture, seconds)


def show(stage, secs, cap=None):
    global clock, shot
    if cap is not None: cam.evaluate("t => { const c = document.getElementById('cap'); c.textContent = t; c.style.fontSize = t.length > 130 ? '27px' : ''; }", say[cap])
    cam.evaluate("h => document.getElementById('stage').innerHTML = h", stage)
    if "<img" in stage: cam.evaluate("Promise.all([...document.images].map(i => i.decode()))")
    f = W / ("%04d.png" % shot); shot += 1; cam.screenshot(path=str(f)); frames.append((f, secs)); clock += secs


starts = {}
def scene(k): starts[k] = clock
def rest(k, stage, extra=.55): show(stage, max(.2, starts[k] + length[k] + extra - clock))

# 1-3: what, where, the line
scene("1"); show('<div class=mid><h1>NESS</h1></div>', 1.4, "1"); rest("1", '<div class=mid><h1>NESS</h1><code>%s</code></div>' % html.escape(LINE))
two = lambda a, b: '<div class=mid><div class=two><div class=icon style="%s"><b>$_</b>%s</div><div class=icon style="%s"><b>&gt;_</b>%s</div></div></div>' % ("background:#ffc933" if a else "", say["where.win"], "background:#ffc933" if b else "", say["where.lin"])
scene("2"); L = length["2"]; show(two(0, 0), L * .22, "2"); show(two(1, 0), L * .3); rest("2", two(0, 1))
scene("3"); L = length["3"]; code = '<div class=mid><code class="%s">%s</code></div>'
show(code % ("", html.escape(LINE)) + MOUSE % (900, 420), L * .12, "3"); show(code % ("on", html.escape(LINE)) + MOUSE % (700, 350), L * .16)
menu = '<div class=menu><p>Copy</p><p class="%s">%s</p></div>'.replace("Copy", "Copier" if LANG == "fr" else "Copy")
show(window(MOUSE % (425, 185)), L * .2); show(window(menu % ("", say["paste"]) + MOUSE % (425, 185)), L * .15); show(window(menu % ("on", say["paste"]) + MOUSE % (560, 262)), L * .12)
stream.feed(LINE.encode()); show(window(), .5); show(window(key()), .7); show(window(key(True)), .35); stream.feed(b"\r\n")
until("  > "); rest("3", window())
scene("4"); show(window(), length["4"] + .3, "4"); show(window(key()), .4); show(window(key(True)), .35); os.write(fd, b"x\n")
until(r"(n for no|n pour non)[^\n]*:"); scene("5"); show(window(), length["5"] - .6, "5"); show(window(key()), .7); show(window(key(True)), .35); os.write(fd, b"\n")
until("READY"); rest("5", window(), .3)

# the page itself, at its own address
url = (home / ".ness/hand/url").read_text(); ev = home / ".ness/hand/events"
ctx = br.new_context(viewport={"width": 1280, "height": 668}, locale="fr-FR" if LANG == "fr" else "en-US", device_scale_factor=1); g = ctx.new_page(); g.goto(url); g.wait_for_selector(".key")
def event(*e):
    with open(ev, "a", encoding="utf-8") as f: f.write("\t".join(e + ("",) * (3 - len(e))) + "\n")
    g.wait_for_timeout(1150)
def look(extra=""):
    n = W / ("p%04d.png" % shot); g.screenshot(path=str(n)); return '<img class=page src="data:image/png;base64,%s">%s' % (__import__("base64").b64encode(n.read_bytes()).decode(), extra)
def spot(sel, pad=12):
    b = g.locator(sel).bounding_box(); return ('<div class=ring style="left:%dpx;top:%dpx;width:%dpx;height:%dpx"></div>' % (b["x"] - pad, b["y"] - pad, b["width"] + 2 * pad, b["height"] + 2 * pad)) + MOUSE % (b["x"] + b["width"] * .6, b["y"] + b["height"] * .6)
event("setup", "now"); scene("6"); show(look(), length["6"] * .55, "6")
event("0", "now"); event("0", "ok", "x"); notes.append((clock, 0)); show(look(), length["6"] * .2); event("1", "now"); event("1", "ok", "x"); notes.append((clock, 1)); rest("6", look())
scene("7"); show(look(spot("#sound")), length["7"] * .35, "7"); g.click("#sound"); g.wait_for_timeout(300); rest("7", look()); g.click("#sound")
# hours, told as hours: the first key alone, reading the chain
ev.write_text(""); event("0", "now"); event("0", "wait", "Emercoin reads the chain: block 204000 of 850000"); scene("8"); a = look(); show(a, length["8"] * .4, "8")
event("0", "wait", "Emercoin reads the chain: block 612000 of 850000"); rest("8", look())
scene("9"); screen.reset(); stream.feed((PROMPT).encode()); show(window(), 1.6, "9"); stream.feed(LINE.encode()); show(window(key()), 1.2); show(window(key(True)), .35); rest("9", look())
event("0", "ok", "x"); scene("10"); L = length["10"]
for i, k in enumerate(("1", "3", "4", "5", "7")):
    event(k, "now"); event(k, "ok", "x")
    if k == "1": event("2", "skip"); event("2.5", "now"); event("2.5", "ok", "x")
    notes.append((clock, i + 2)); show(look(), .42, "10")
event("all", "done", "http://127.0.0.1:46601/console"); notes.append((clock, 7)); show(look(), max(.4, L * .55 - 5 * .42)); rest("10", look(spot(".open")), .9)
ev.write_text(""); event("0", "now"); event("0", "ok", "x"); event("1", "ok", "x"); event("3", "ok", "x"); event("4", "ok", "x"); event("5", "now"); event("all", "stop"); g.reload(); g.wait_for_selector(".key"); g.wait_for_timeout(700); scene("11"); L = length["11"]
# the red key, with the path a person has, not this machine's
g.evaluate("document.querySelectorAll('code').forEach(c => c.textContent = c.textContent.replace(/\\S*\\/deploy-ness\\.sh/, '~/ness.hub.docker.com/deploy-ness.sh').replace(/\\S*\\/hand\\/log/, '~/.ness/hand/log'))")
show(look(), L * .32, "11"); show(look(spot("#copy")), L * .2)
screen.reset(); stream.feed((PROMPT + "bash ~/ness.hub.docker.com/deploy-ness.sh --hand").encode()); show(window(), L * .16); show(window(key(True)), L * .12); rest("11", window(), .3)
show('<div class=mid><h1>NESS</h1><code>%s</code></div>' % html.escape(LINE), 2.2)
os.kill(pid, 9); br.close(); P.stop()
subprocess.run(["rm", "-rf", str(home)])

# ── picture and sound together ──
(W / "list").write_text("".join("file '%s'\nduration %.3f\n" % f for f in frames) + "file '%s'\n" % frames[-1][0])
ins, mix, n = [], [], 1
for k, t in starts.items():
    ins += ["-i", str(W / (k + ".mp3"))]; mix.append("[%d:a]aresample=44100,adelay=%d|%d[a%d]" % (n, t * 1000 + 150, t * 1000 + 150, n)); n += 1
C = [261.63, 293.66, 329.63, 349.23, 392.0, 440.0, 493.88, 523.25]
for t, i in notes:
    ins += ["-f", "lavfi", "-i", "aevalsrc=0.10*sin(2*PI*%.2f*t)*exp(-4*t):s=44100:d=1.2" % C[i]]; mix.append("[%d:a]adelay=%d|%d[a%d]" % (n, t * 1000, t * 1000, n)); n += 1
flt = ";".join(mix) + ";" + "".join("[a%d]" % i for i in range(1, n)) + "amix=inputs=%d:normalize=0,apad[out]" % (n - 1)
out = HERE / ("install-%s.mp4" % LANG)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(W / "list"), *ins, "-filter_complex", flt, "-map", "0:v", "-map", "[out]", "-t", "%.2f" % clock,
                "-r", str(FPS), "-c:v", "libx264", "-preset", "slow", "-tune", "stillimage", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "80k", "-ac", "1", "-movflags", "+faststart", "-map_metadata", "-1", str(out)], check=True)
subprocess.run([sys.executable, "-c", STILL, str(W / "0000.png"), str(HERE / ("install-%s.png" % LANG))], check=True)
# subtitles, for players that show their own
stamp = lambda s: "%02d:%02d:%06.3f" % (s // 3600, s % 3600 // 60, s % 60)
(HERE / ("install-%s.vtt" % LANG)).write_text("WEBVTT\n" + "".join("\n%s --> %s\n%s\n" % (stamp(t), stamp(t + length[k] + .3), say[k]) for k, t in starts.items()), encoding="utf-8")
print("%s: %.0f seconds, %d KB" % (out.name, clock, out.stat().st_size // 1024))
