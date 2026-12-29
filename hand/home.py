"""Your NESS in one screen, in a terminal: over SSH, on a Raspberry Pi without a monitor, anywhere (./ness starts it).

    home.py <hub> screen      the screen; one letter does one thing
    home.py <hub> say <word>  one sentence of the screen, for the ./ness script
    home.py <hub> ask         only the question about earning; prints the choice: a public key, "no", or nothing

It shows and asks. It holds no key that can spend, takes none, and changes nothing by itself: what the person
chooses is done by the ./ness script. Python's own library, nothing else."""
import hashlib, json, os, re, select, shutil, subprocess, sys, textwrap, threading, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

HUB = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
STATE = Path(os.environ.get("NESS_HOME") or Path.home() / ".ness") / "hand"
LANG = "fr" if (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").startswith("fr") else "en"
WORDS = dict(l.split("=", 1) for l in (HUB / "hand" / ("home." + LANG)).read_text("utf-8").splitlines() if "=" in l)
NEED = 75                       # percent of a UTC day, Skywire's rule
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ESC = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b.|[\x00-\x08\x0b-\x1f\x7f]")


def w(key, *a):
    return WORDS[key].format(*a) if a else WORDS[key]


# ── the reward key ──────────────────────────────────────────────────────────
def key_kind(text):
    """What was pasted: ok, none, spend, chain, single or typo. Only a public account key is ok."""
    t = ESC.sub("", text).strip().strip("\"'")
    if not t:
        return "none"
    if re.search(r"prv", t[:8], re.I) or len(re.findall(r"[^\W\d_]{3,}", t)) >= 6 and " " in t or re.fullmatch(r"(0x)?[0-9a-fA-F]{64}|[0-9a-fA-F]{128}", t):
        return "spend"
    if re.search(r"\s", t) or any(c not in B58 for c in t):
        return "typo"
    if len(t) < 40:
        return "single" if len(t) >= 30 else "typo"
    n = 0
    for c in t:
        n = n * 58 + B58.index(c)
    try:
        raw = n.to_bytes(82, "big")
    except OverflowError:
        return "typo"
    body, check = raw[:78], raw[78:]
    if hashlib.sha256(hashlib.sha256(body).digest()).digest()[:4] != check:
        return "typo"
    if body[:4] == bytes.fromhex("0488ade4"):
        return "spend"
    if body[:4] != bytes.fromhex("0488b21e") or body[45] not in (2, 3):
        return "typo"
    return "ok" if body[4] == 3 and body[9] & 0x80 else "chain"      # m/44'/coin'/account'


def clean_key(text):
    return ESC.sub("", text).strip().strip("\"'")


def short(k):
    return k if len(k) < 24 else k[:9] + "..." + k[-6:]


# ── the terminal ────────────────────────────────────────────────────────────
class Tty:
    def __init__(self):
        self.r = open("/dev/tty", "rb", buffering=0)
        self.o = open("/dev/tty", "wb", buffering=0)
        import termios
        self.t, self.was = termios, termios.tcgetattr(self.r.fileno())

    def keys(self, on):
        """on: every key counts at once. off: as the terminal was, a line at a time. What was typed meanwhile stays."""
        m = self.t.tcgetattr(self.r.fileno()) if on else self.was
        if on:
            m[3] &= ~(self.t.ICANON | self.t.ECHO); m[6][self.t.VMIN], m[6][self.t.VTIME] = 1, 0
        try:
            self.t.tcsetattr(self.r.fileno(), self.t.TCSANOW, m)
        except (OSError, self.t.error):
            pass

    def put(self, s):
        self.o.write(s.encode("utf-8", "replace"))

    def width(self):
        try:
            return max(30, min(os.get_terminal_size(self.r.fileno()).columns or 80, 78))
        except OSError:
            return 78

    def say(self, text, colour=""):
        for l in textwrap.wrap(text, self.width() - 4):
            self.put("  %s%s%s\n" % (colour, l, "\033[0m" if colour else ""))

    def ask(self, text=""):
        """One line typed by the person; None when the terminal is gone."""
        if text:
            lines = textwrap.wrap(text, self.width() - 4)
            self.put("\n" + "".join("  %s\n" % l for l in lines[:-1]) + "  " + lines[-1] + " ")
        got = b""
        while True:
            try:
                c = os.read(self.r.fileno(), 4096)
            except OSError:
                return None
            if not c:
                return None
            got += c
            if got[-1:] in b"\r\n":
                return got.decode("utf-8", "replace").strip("\r\n")

    def key(self, seconds):
        """One key press without Enter, or "" when the time is up."""
        fd = self.r.fileno()
        try:
            if not select.select([fd], [], [], seconds)[0]:
                return ""
            c = os.read(fd, 64)
            return c.decode("utf-8", "replace").lower() if c else "q"
        except OSError:
            return "q"


def yes(answer):
    return (answer or "").strip().lower() in ("y", "yes", "o", "oui")


def ask_key(t):
    """The public account key, or "" for not now."""
    first = True
    while True:
        if first:
            t.put("\n"); t.say(w("key")); t.say(w("key.never"), "\033[1m"); t.say(w("key.none")); first = False
        t.put("\n  > ")
        got = t.ask()
        kind = "none" if got is None else key_kind(got)
        if kind == "none":
            return ""
        if kind == "spend":
            got = None
            t.put("\033[2J\033[3J\033[H\n"); t.say(w("key.spend"), "\033[1;31m"); first = True
            continue
        if kind != "ok":
            t.put("\n"); t.say(w("key." + kind))
            continue
        k = clean_key(got)
        sure = t.ask(w("key.ok", short(k)))
        if sure is None:
            return ""
        if not sure.strip().lower().startswith("n"):
            return k


def ask_earn(t, before=""):
    """The question. A public key: yes. "no": no. "": not decided, nothing changes."""
    t.put("\n"); t.say(w("earn"), "\033[1;33m")
    for k in ("earn.what", "earn.price"):
        t.say(w(k)); t.put("\n")
    t.say(w("earn.danger"), "\033[1m")
    if before:
        t.put("\n"); t.say(w("earn.kept", short(before)))
        a = t.ask(w("earn.keep"))
        if a is None:
            return ""
        if a.strip().lower().startswith("n"):
            t.put("\n"); t.say(w("earn.no")); return "no"
        return before
    a = t.ask(w("earn.q"))
    if a is None:
        return ""
    if not yes(a):
        t.put("\n"); t.say(w("earn.no")); return "no"
    return ask_key(t)


# ── what is so right now ────────────────────────────────────────────────────
def env_file():
    try:
        return dict(l.split("=", 1) for l in (HUB / ".env").read_text("utf-8").splitlines() if "=" in l and l[:1] != "#")
    except OSError:
        return {}


def sky(*a, seconds=60):
    """What this computer's own Skywire answers, as data; None when it does not."""
    exe = shutil.which("skywire") or "/opt/skywire/bin/skywire"
    e = dict(os.environ, SKYWIRE_RPC="localhost:" + env_file().get("SKYWIRE_CLI_PORT", "46684"))
    try:
        out = subprocess.run([exe, "cli", *a], capture_output=True, text=True, timeout=seconds, env=e, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for m in re.finditer(r"^[\[{]", out, re.M):          # lines of its log may stand before the answer
        try:
            v = json.JSONDecoder().raw_decode(out[m.start():])[0]
        except ValueError:
            continue
        if isinstance(v, dict) or not v or isinstance(v[0], dict):
            return v
    return None if "[" in out or "{" in out else out.strip() or None


def pk():
    m = re.search(r"\b0[23][0-9a-f]{64}\b", json.dumps(sky("visor", "pk", seconds=10) or ""))
    return m[0] if m else ""


def uptime(data, key, day):
    """Percent of the UTC day so far, or None when Skywire has not counted this machine."""
    for v in data if isinstance(data, list) else [data]:
        if isinstance(v, dict) and v.get("pk") == key:
            try:
                return max(0.0, min(100.0, float(str((v.get("daily") or {}).get(day)).rstrip("%"))))
            except ValueError:
                return None
    return None


def paid(data, key):
    for v in data if isinstance(data, list) else [data]:
        if isinstance(v, dict) and v.get("pk") == key and not v.get("error"):
            try:
                return sum(float(h.get("amount") or 0) for h in v.get("history") or [] if h.get("sent"))
            except (TypeError, ValueError, AttributeError):
                return None
    return None


def links(data):
    """Links that count for the reward: to another machine, not through a relay (dmsg)."""
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [])
    return sum(isinstance(x, dict) and str(x.get("type") or x.get("tp_type") or "dmsg").lower() != "dmsg" for x in data or [])


class Now:
    """Asked in the background, so that the screen is never stuck."""
    def __init__(self):
        self.d, self.fresh, self.turn = {}, threading.Event(), threading.Event()
        threading.Thread(target=self.near, daemon=True).start()
        threading.Thread(target=self.far, daemon=True).start()

    def put(self, **kv):
        if any(self.d.get(k, self) != v for k, v in kv.items()):
            self.d.update(kv); self.fresh.set()

    def near(self):
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while True:
            try:
                port = env_file().get("SUITE_HTTP_PORT", "46601")
                ok = op.open("http://127.0.0.1:%d/console" % int(port), timeout=5).status == 200
            except (OSError, ValueError):
                ok = False
            self.put(suite=ok, step=step(), week=week(op))
            time.sleep(5)

    def far(self):
        while True:
            if env_file().get("NESS_EARN", "no") not in ("", "no"):
                k = pk()
                self.put(sky=bool(k))
                if k:
                    self.put(links=links(sky("tp", "ls", "--json", seconds=20)))
                    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                    self.put(up=uptime(sky("ut", "tpd", "--v", "v2", "--visors", k, "--json"), k, day))
                    self.put(paid=paid(sky("reward", "lookup", k, "-n", "7", "--json", seconds=125), k))
            self.turn.wait(300); self.turn.clear()


def week(op):
    """This licence's cycles, from the service on this machine (uptime/node.py). None: this computer has no licence."""
    if not (STATE.parent / "uptime" / "list.json").exists():
        return None
    try:
        with op.open("http://127.0.0.1:%d/mine" % int(env_file().get("NESS_UPTIME_PORT", "46608")), timeout=20) as r:
            d = json.loads(r.read(4096))
        return {k: d[k] if d[k] is None else str(d[k])[:8] for k in ("no", "week", "yes", "of", "last") if k in d}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def step():
    """How far an install is that runs right now, or ""."""
    try:
        os.kill(int((HUB / ".ness-deploy.lock/pid").read_text()), 0)
        last = (STATE / "events").read_text("utf-8", "replace").splitlines()[-1].split("\t")
        return last[2] if last[1] == "wait" and last[2] else w("run.busy")
    except PermissionError:
        return w("run.busy")
    except (OSError, ValueError, IndexError):
        return ""


# ── the screen ──────────────────────────────────────────────────────────────
def bar(p, n=20):
    k = int(p * n / 100)
    return "█" * k + "░" * (n - k)


def draw(t, d, virtual):
    e, W = env_file().get("NESS_EARN", ""), t.width()
    Y, G, D, R, Z = "\033[1;33m", "\033[1;32m", "\033[2m", "\033[1;31m", "\033[0m"
    rows = []
    add = lambda k, v, c="": rows.append("  %-13s %s%s%s" % (w(k), c, v[:W - 17], Z if c else ""))
    if d.get("step"): add("run", d["step"], Y)
    elif "suite" not in d: add("run", w("ask"), D)
    else: add("run", w("run.ok" if d["suite"] else "run.off"), G if d["suite"] else R)
    rows.append("")
    if virtual: add("earning", w("earning.virtual"))
    elif os.environ.get("NESS_ONLY_DOCKER"): add("earning", w("earning.docker"))
    elif e == "": add("earning", w("earning.never"), Y)
    elif e == "no": add("earning", w("earning.off"))
    else:
        add("earning", w("earning.on") + "  " + short(e), G)
        if d.get("sky") is False: add("today", w("today.off"), R)
        elif "up" not in d: add("today", w("ask"), D)
        elif d["up"] is None and d.get("links", 2) < 2: add("today", w("today.links", d["links"]))
        elif d["up"] is None: add("today", w("today.none"))
        else:
            add("today", "%s %d %%" % (bar(d["up"]), d["up"]), G if d["up"] >= NEED else Y)
            rows.append(" " * 16 + w("today.enough" if d["up"] >= NEED else "today.need"))
        if d.get("sky") is not False:
            p = d.get("paid")
            add("paid", w("ask") if "paid" not in d else w("paid.none") if not p else w("paid.days", "%.3f" % p), D if "paid" not in d else "")
    c = d.get("week")
    if c is None: add("coin", w("coin.soon"))
    elif not c: add("coin", w("coin.off"), R)
    elif c.get("no") is None: add("coin", w("coin.not"), Y)
    elif c.get("week") is None: add("coin", w("coin.soon"))
    else:
        add("coin", w("coin.new") if c["of"] == "0" else w("coin.week", c["yes"], c["of"]), G)
        if c.get("last") is not None: rows.append(" " * 16 + w("coin.last", c["last"], 56))
    head = "  %s♪ %s%s" % (Y, w("on", os.uname().nodename.split(".")[0][:30]), Z)
    menu = ["   %s%s%s  %s" % (Y, k, Z, w(k)) for k in "pcerq"]
    t.put("\033[H\033[2J\n" + "\n".join([head, ""] + rows + [""] + menu) + "\n\n  ")


def phone(t):
    e = dict(os.environ, **{k: v for k, v in env_file().items() if k in ("SUITE_MESH_PORT", "SKYWIRE_CLI_PORT")})
    link = ""
    try:
        o = subprocess.run([sys.executable, str(HUB / "ness-suite/mesh.py"), "code", "owner"], capture_output=True, text=True, timeout=30, env=e).stdout
        link = json.loads(o)["links"].get("browser", "")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        pass
    t.put("\033[H\033[2J\n")
    if link.startswith("https://") and shutil.which("qrencode"):
        t.put(subprocess.run(["qrencode", "-t", "ANSIUTF8", "-m", "2"], input=link, capture_output=True, text=True).stdout)
        t.put("\n"); t.say(w("phone"))
    else:
        t.say(w("phone.no"))
    t.ask(w("back"))
    t.put("\033[2J\033[3J\033[H")          # the code does not stay on the screen


def computer(t):
    port = env_file().get("SUITE_HTTP_PORT", "46601")
    c = os.environ.get("SSH_CONNECTION", "").split()
    host, at = (c[2], c[3]) if len(c) == 4 else (os.uname().nodename + ".local", "22")
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
    t.put("\033[H\033[2J\n"); t.say(w("computer"))
    t.put("\n    ssh -L %s:127.0.0.1:%s %s%s@%s\n\n" % (port, port, "" if at == "22" else "-p %s " % at, user, host))
    t.say(w("computer.then")); t.put("\n    http://127.0.0.1:%s/console\n" % port)
    t.ask(w("back"))


def earning(t, virtual):
    t.put("\033[H\033[2J")
    e = env_file().get("NESS_EARN", "")
    if virtual or os.environ.get("NESS_ONLY_DOCKER"):
        t.put("\n"); t.say(w("virtual" if virtual else "earning.docker")); t.ask(w("back")); return
    if e not in ("", "no"):
        a = (t.ask(w("stop.q", short(e))) or "").strip().lower()
        new = "no" if a.startswith("n") else ask_key(t) if a.startswith("k") else ""
    else:
        new = ask_earn(t)
    if not new or new == e:
        return
    t.put("\n"); t.say(w("apply"))
    rc = subprocess.run(["bash", str(HUB / "ness"), "earn"], env=dict(os.environ, NESS_EARN_NEW=new), stderr=subprocess.DEVNULL).returncode
    t.put("\n"); t.say(w("stop.late" if rc == 3 else "apply.no" if rc else "earn.no" if new == "no" else "key.good")); t.ask(w("back"))


def screen():
    t, virtual, now = Tty(), bool(os.environ.get("NESS_VIRTUAL")), Now()
    t.put("\033[2J")
    try:
        while True:
            now.fresh.clear(); t.keys(True); draw(t, dict(now.d), virtual)
            k = ""
            while not k and not now.fresh.is_set():
                k = t.key(1)
            t.keys(False)
            if k[:1] in ("q", "\x1b", "\x03", "\x04"): break
            elif k == "p": phone(t)
            elif k == "c": computer(t)
            elif k == "e": earning(t, virtual); now.d.clear(); now.turn.set()
            elif k == "r":
                t.put("\033[H\033[2J"); os.execvp("bash", ["bash", str(HUB / "deploy-ness.sh"), "--hand"])
    except KeyboardInterrupt:
        pass
    finally:
        t.keys(False)
    t.put("\n")


if __name__ == "__main__":
    if sys.argv[2:] == ["ask"]:
        T = Tty()
        try:
            print(ask_earn(T, os.environ.get("NESS_EARN_BEFORE", "")))
        except KeyboardInterrupt:
            print("")
    elif sys.argv[2:3] == ["say"] and sys.argv[3:]:
        print("\n".join("  " + l for l in textwrap.wrap(w(sys.argv[3], *sys.argv[4:]), 74)))
    elif sys.argv[2:] == ["screen"]:
        screen()
    else:
        sys.exit(__doc__)
