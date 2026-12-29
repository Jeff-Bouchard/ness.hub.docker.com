"""The way without a screen: the install over SSH, the question about earning, and the screen "ness".
Real scripts in a real terminal; docker, sudo, systemctl and skywire are stand-ins, and nothing is installed.

    python3 hand/tests/test_home.py      its parts run side by side"""
import importlib.util, json, os, pathlib, pty, random, re, select, shutil, signal, subprocess, sys, tempfile, time

HUB = pathlib.Path(__file__).resolve().parents[2]
PART = os.environ.get("PART", "")
if not PART:
    runs = [subprocess.Popen([sys.executable, *sys.argv], env={**os.environ, "PART": x}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for x in ("keys", "ask", "install", "closed", "rented", "screen", "licence", "rules")]
    outs = [x.communicate()[0] for x in runs]
    print("\n".join(outs)); sys.exit(any(x.returncode for x in runs))
bad = 0

# public test keys from BIP 32, depth 3 and 4 and 1; nobody's
X3 = "xpub6D4BDPcP2GT577Vvch3R8wDkScZWzQzMMUm3PWbmWvVJrZwQY4VUNgqFJPMM3No2dFDFGTsxxpG5uJh7n7epu4trkrX7x7DogT5Uv6fcLW5"
X4 = "xpub6FHa3pjLCk84BayeJxFW2SP4XRrFd1JYnxeLeU8EqN3vDfZmbqBqaGJAyiLjTAwm6ZLRQUMv1ZACTj37sR62cfN7fe5JnJ7dh8zL4fiyLHV"
X1 = "xpub68Gmy5EdvgibQVfPdqkBBCHxA5htiqg55crXYuXoQRKfDBFA1WEjWgP6LHhwBZeNK1VTsfTFUHCdrfp1bgwQ9xv5ski8PX9rL2dZXvgGDnw"
PRV = "xprv9z4pot5VBttmtdRTWfWQmoH1taj2axGVzFqSb8C9xaxKymcFzXBDptWmT7FwuEzG3ryjH4ktypQSAewRiNMjANTtpgP4mLTj34bhnZX7UiM"
SEED = "abandon ability able about above absent absorb abstract absurd abuse access accident"
MINE = "2ZqT7BemNU4oVrhgzwSpwHG1PE9uxsov1w9"
PK = "02" + "ab" * 32


def ck(what, good, seen=""):
    global bad
    bad += not good
    print("  %s %s" % ("ok  " if good else "FAIL", what) + ("" if good or not seen else "\n" + seen[-1500:]), flush=True)


def plain(s):
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", s).replace("\r", "")


def flat(s):
    return re.sub(r"\s+", " ", plain(s))


class Box:
    """A copy of the hub and a home, with stand-ins; what they are told goes to <t>/said."""
    def __init__(self, name, virtual=False, skywire=True, env=""):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="home-%s-" % name)); self.hub, b = self.t / "a hub", self.t / "bin"
        shutil.copytree(HUB, self.hub, ignore=shutil.ignore_patterns(".git", ".env*", "film", "voice"))
        b.mkdir(); (self.t / "sky").mkdir(); (self.t / "etc").mkdir()
        if env: (self.hub / ".env").write_text(env)
        a = self.hub / "assemble.sh"
        a.write_text(a.read_text().replace("sleep 30", "sleep 2").replace("prove panel 180", "prove panel 3"))
        p = self.hub / "lib/ports.sh"                            # this machine is a virtual one itself
        p.write_text(p.read_text() + "\nness_virtual() { %s; }\n" % ("true" if virtual else "false"))
        d = self.hub / "lib/doctor.sh"                           # its places are moved into the test's own folder
        d.write_text(d.read_text().replace("/opt/skywire", str(self.t / "sky")).replace("/etc/systemd/system", str(self.t / "etc")).replace("/usr/local/", str(self.t) + "/local/")
                     + '\ndoctor_scan() { echo "deep words"; DOC_DESC=("install packages: libxml2-dev"); }\ndoctor_fix() { [ "$DOCTOR_YES" = 1 ] && echo fixed > "%s/fixed"; _dfix_cmd; sleep 1; }\n' % self.t)
        h = self.hub / "lib/hand.sh"; h.write_text(h.read_text().replace("/usr/local/", str(self.t) + "/local/"))
        (self.hub / "e2e-test.sh").write_text("exit 0\n"); (self.t / "local/bin").mkdir(parents=True)
        shutil.copy(HUB / "hand/tests/fake-docker", b / "docker")
        say = '#!/bin/bash\necho "%%s $*" >> "%s/said"\n' % self.t
        (b / "sudo").write_text(say % "sudo" + 'while [[ "$1" = -* ]]; do [ "$1" = -p ] && shift; [ "$1" = -v ] && exit 0; shift; done; exec "$@"\n')
        (b / "systemctl").write_text(say % "systemctl" + 'exit 0\n')
        (b / "qrencode").write_text('#!/bin/bash\ncat > "%s/qr"; echo "[QR]"\n' % self.t)
        (b / "pgrep").write_text("#!/bin/bash\nexit 0\n")
        if skywire:
            (b / "skywire").write_text(say % "skywire" + """case "$*" in
  *"visor pk"*) echo %s ;;
  *"skynet port ls"*) grep -o "skynet port [ar][dm][dm]* [0-9]*" "$HOME/said" | tail -1 | grep add ;;
  *"tp ls"*) echo '[{"type":"sudph"},{"type":"stcpr"},{"type":"dmsg"}]' ;;
  *"ut tpd"*) echo "[2026] INFO something"; printf '[{"pk":"%s","on":true,"version":"v1","daily":{"%%s":"%%s"}}]' "$(date -u +%%F)" "$(cat %s/up)" ;;
  *"reward lookup"*) echo '[{"pk":"%s","days":7,"history":[{"date":"a","amount":1.25,"share":1,"sent":true},{"date":"b","amount":2,"share":1,"sent":true},{"date":"c","amount":9,"share":1,"sent":false}]}]' ;;
esac
""" % (PK, PK, self.t, PK))
            (self.t / "sky/skywire.json").write_text("{}")
        (self.t / "up").write_text("81.25")
        for f in b.iterdir(): f.chmod(0o755)
        self.e = {k: v for k, v in os.environ.items() if not k.startswith(("SSH_", "NESS_", "DISPLAY", "WAYLAND", "SUITE_"))}
        self.e.update(PATH="%s:%s" % (b, self.e["PATH"]), HOME=str(self.t), FAKE_DIR=str(self.t), LANG="en_US.UTF-8", LC_ALL="en_US.UTF-8", USER="ann", TERM="xterm",
                      SSH_CONNECTION="203.0.113.9 50000 203.0.113.20 2222")

    def directly(self):
        """The way without containers: ness-native.sh and what it starts are stand-ins, the checks answer as with Docker."""
        (self.hub / "ness-native.sh").write_text('#!/bin/bash\necho "native $*" >> "$HOME/said"\n')
        a = self.hub / "assemble.sh"; s = a.read_text(); was = '[ "${ASSEMBLE_NATIVE:-0}" = 1 ] && R=""\n'; assert was in s
        a.write_text(s.replace(was, '[ "${ASSEMBLE_NATIVE:-0}" != 1 ] || { echo "layers directly" >> "$HOME/said"; R=docker COMPOSE="docker compose"; }\n')); return self

    def start(self, *cmd, **env):
        self.out = ""
        self.pid, self.fd = pty.fork()
        if not self.pid:
            os.chdir(self.t); os.execvpe(cmd[0], cmd, {**self.e, **env})
        return self

    def until(self, pattern, secs=40):
        end = time.time() + secs
        while time.time() < end:
            if re.search(pattern, flat(self.out)): return True
            if select.select([self.fd], [], [], .2)[0]:
                try: self.out += os.read(self.fd, 65536).decode("utf-8", "replace")
                except OSError: return bool(re.search(pattern, flat(self.out)))
        return False

    def type(self, s, wait=None):
        """types it once the question is there; what was said before is put aside"""
        ok = wait is None or self.until(wait)
        if not ok: print("     never asked: %s\n%s" % (wait, plain(self.out)[-1200:]))
        self.before, self.out = self.out, ""; os.write(self.fd, s.encode()); return ok

    def end(self, secs=60):
        self.until(r"\0", secs)
        return os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])

    def env(self, k):
        f = self.hub / ".env"
        return next((l.split("=", 1)[1] for l in f.read_text().splitlines() if l.startswith(k + "=")), None) if f.exists() else None

    def holds(self, text):
        return [str(f) for f in self.t.rglob("*") if f.is_file() and "/hand/tests/" not in str(f) and text.encode() in f.read_bytes()]

    def said(self):
        f = self.t / "said"; return f.read_text() if f.exists() else ""

    def clean(self):
        subprocess.run(["pkill", "-f", str(self.hub)]); shutil.rmtree(self.t, ignore_errors=True)


ASK = lambda b, **e: b.start("bash", "-c", '"%s" -I "%s/hand/home.py" "%s" ask > "%s/choice"' % (sys.executable, b.hub, b.hub, b.t), **e)
CHOICE = lambda b: (b.t / "choice").read_text().strip()

if PART == "keys":
    print("which key is taken")
    spec = importlib.util.spec_from_file_location("home", HUB / "hand/home.py"); sys.argv = ["home.py", str(HUB)]
    home = importlib.util.module_from_spec(spec); spec.loader.exec_module(home); kind = home.key_kind
    ck("the account key, also with blanks around it or pasted as a terminal does", [kind(x) for x in (X3, "  %s \n" % X3, "\x1b[200~%s\x1b[201~" % X3, '"%s"' % X3)] == ["ok"] * 4)
    ck("other keys of the wallet are not", [kind(X4), kind(X1)] == ["chain"] * 2)
    ck("whatever can spend is recognised", [kind(x) for x in (PRV, SEED, SEED + " " + SEED, "ab" * 32, "0x" + "cd" * 32, "abandon, ability, able, about, above, absent")] == ["spend"] * 6)
    ck("a single address, nothing, and nonsense", [kind(MINE), kind(""), kind(" \n"), kind("hello"), kind("y"), kind("https://example.org/"), kind("$(id)")] == ["single", "none", "none", "typo", "typo", "typo", "typo"])
    rnd = random.Random(7); wrong = 0
    for _ in range(4000):
        i = rnd.randrange(4, len(X3)); c = rnd.choice(home.B58.replace(X3[i], "")); wrong += kind(X3[:i] + c + X3[i + 1:]) == "ok"
    ck("4000 keys with one wrong letter: none passes", not wrong); ck("cut short or doubled: no", kind(X3[:-1]) != "ok" and kind(X3 + X3) != "ok")
    day = "2026-12-28"
    ck("up-time and pay read as Skywire gives them", home.uptime([{"pk": PK, "daily": {day: "81.25"}}], PK, day) == 81.25 and home.uptime([{"pk": PK, "daily": {day: "99%"}}], PK, day) == 99
       and home.uptime(None, PK, day) is None and home.uptime([], PK, day) is None and home.uptime([{"pk": PK, "daily": None}], PK, day) is None and home.uptime("text", PK, day) is None
       and home.paid([{"pk": PK, "error": "x"}], PK) is None and home.paid([{"pk": PK, "history": None}], PK) == 0 and home.links(None) == 0 and home.links({"a": [{"type": "sudph"}]}) == 1)
    en, fr = ({l.split("=", 1)[0]: l.split("=", 1)[1] for l in (HUB / ("hand/home." + x)).read_text("utf-8").splitlines()} for x in ("en", "fr"))
    ck("English and French say the same things", list(en) == list(fr) and all(en[k].count("{}") == fr[k].count("{}") for k in en) and all(v.strip() for v in fr.values()))

if PART == "ask":
    print("the question")
    b = Box("ask"); ASK(b); b.type("\n", "Enter for no:"); rc = b.end()
    ck("Enter means no; the price is said before", rc == 0 and CHOICE(b) == "no" and "internet address, every hour" in flat(b.before) and "Is someone looking for you? Then say no" in flat(b.before))
    ASK(b); b.type("y\n", "Enter for no:"); b.type(PRV + "\n", "Never type your secret words"); ck("a key that can spend: screen cleared, said plainly", b.until("can spend your coins") and "\x1b[3J" in b.out)
    b.type(SEED + "\n", "No wallet yet"); ck("the secret words: the same", b.until("can spend your coins") and "\x1b[3J" in b.out)
    b.type(X4 + "\n", "No wallet yet"); b.type(MINE + "\n", "another key of your wallet"); b.type(X3[:-3] + "\n", "single address"); b.type(X3 + "\n", "Something is missing")
    b.type("n\n", r"go to xpub6D4BD\.\.\."); b.type(X3 + "\n", "> "); b.type("\n", "Right"); rc = b.end()
    ck("the account key is taken, once it was seen and confirmed", rc == 0 and CHOICE(b) == X3)
    ck("nothing that can spend is in any file", not b.holds(PRV[:30]) and not b.holds(SEED[:40]))
    ASK(b); b.type("y\n", "Enter for no:"); b.type("\n", "No wallet yet"); ck("no wallet yet: nothing is decided", b.end() == 0 and CHOICE(b) == "")
    ASK(b, NESS_EARN_BEFORE=MINE); b.type("\n", "already has a Skywire reward key: 2ZqT7Bemn?"[:-2]); ck("whoever earns already goes on with one Enter", b.end() == 0 and CHOICE(b) == MINE)
    ASK(b, NESS_EARN_BEFORE=MINE); b.type("n\n", "Go on earning"); ck("or stops", b.end() == 0 and CHOICE(b) == "no")
    ASK(b, LC_ALL="fr_CA.UTF-8"); b.type("o\n", "pour non :"); b.type("\n", "mots secrets"); ck("in French", b.end() == 0 and CHOICE(b) == "")
    b.clean()

GO = ("bash", "-c", 'exec bash "$HOME/a hub/deploy-ness.sh" --hand --no-update')
if PART == "install":
    print("the install over SSH, on a computer of one's own")
    b = Box("install").directly(); b.start(*GO)
    ck("two questions are announced", b.type("\n", "n for no") and "You answer two questions" in flat(b.before))
    b.type("y\n", "Enter for no:"); b.type(X3 + "\n", "> "); b.type("\n", "Right"); rc = b.end()
    s = flat(b.out)
    ck("ends well, in plain words, with the word to type", rc == 0 and "Your NESS is ready" in s and re.search(r"To see your NESS, type: ness\b", s) and "[ness]" not in s and "deep words" not in s, b.out)
    ck("directly on this computer, though Docker is here: only there it can earn", "native install" in b.said() and "layers directly" in b.said() and "disable --now skywire" not in b.said(), b.said())
    ck("says when the window may be closed, after the work that needs the person", s.index("Leave this window open for now") < s.index("You may close this window now") < s.index("Your NESS is ready"))
    ck("no address on the network, no QR of one", "http://" not in s and b.env("SUITE_BIND") == "loopback" and b.env("SUITE_BIND_ADDR") == "127.0.0.1")
    ck("the choice is where Skywire reads it, for root alone", (b.t / "sky/ness-earn").read_text().strip() == X3 and (b.t / "sky/ness-earn").stat().st_mode & 0o77 == 0 and b.env("NESS_EARN") == X3 and (b.hub / ".env").stat().st_mode & 0o77 == 0)
    ck("kept new once a week, and started again with it", (b.t / "etc/ness-skywire-update.timer").exists() and "restart skywire" in b.said() and "enable --now ness-skywire-update.timer" in b.said() or not os.path.isdir("/run/systemd/system") and "restart skywire" in b.said(), b.said())
    b.start(*GO); b.type("\n", "n for no"); rc = b.end()
    ck("the next time it is not asked again", rc == 0 and "can earn" not in flat(b.before + b.out) and "You answer one question" in flat(b.before))
    b.clean()
    b = Box("docker").directly(); (b.t / "skywire.conf").write_text("HVHTTPADDR='127.0.0.1:46680'\n"); b.start(*GO, FAKE_HERE="abc", NESS_SKYWIRE_CONF=str(b.t / "skywire.conf")); b.type("\n", "n for no"); rc = b.end(); s = b.said()
    ck("whoever has NESS in Docker keeps it there: no question about earning, nothing directly", rc == 0 and "can earn" not in flat(b.before + b.out) and "layers directly" not in s and "native install" not in s and not b.env("NESS_EARN"), b.out + s)
    ck("and the same programs do not start with the computer as well", all("systemctl disable --now " + u in s for u in ("ness-start", "ness-node", "lbrtynet", "ness-link", "skywire")), s)
    ck("nor does the weekly renewal bring Skywire back, nor the up-time count", "disable --now ness-skywire-update.timer" in s and "disable --now ness-uptime" in s, s)
    f = flat(b.out); ck("it is told that nothing is earned from Docker, and how to change it, wallets first", "from there a computer cannot earn" in f and "do not move along" in f and "deploy-ness.sh --hand --native" in f, b.out)
    (b.hub / ".env").write_text((b.hub / ".env").read_text() + "NESS_EARN=no\n")
    b.start(*GO, FAKE_HERE="abc", NESS_SKYWIRE_CONF="/dev/null"); (b.t / "said").write_text(""); b.type("\n", "n for no"); rc = b.end()
    ck("somebody's own Skywire on ports of its own is left alone", rc == 0 and "disable --now ness-node" in b.said() and "disable --now skywire" not in b.said() and "disable --now ness-skywire-update" not in b.said(), b.said())
    ck("whoever does not want to earn hears nothing of it", "cannot earn" not in flat(b.out))
    b.start("bash", "-c", GO[2] + " --native", FAKE_HERE="abc"); b.type("\n", "n for no"); rc = b.end(); s = b.said()
    ck("--native: all containers of NESS stop first, then it goes directly on the computer", rc == 0 and -1 < s.find("docker stop abc") < s.find("native install"), b.out + s)
    b.start("bash", "-c", GO[2] + " --native", FAKE_HERE=""); (b.t / "said").write_text(""); b.type("\n", "n for no"); rc = b.end(); ck("and where there are none, none is stopped", rc == 0 and "docker stop" not in b.said(), b.said())
    b.clean()

if PART == "closed":
    print("the window is closed as soon as it may be")
    b = Box("closed", env="NESS_EARN=no\n").directly(); b.start(*GO, FAKE_SLEEP="1"); b.type("\n", "n for no"); ok = b.until("You may close this window now"); os.close(b.fd)
    end = time.time() + 60; ev = b.t / ".ness/hand/events"
    while time.time() < end and "\tdone\t" not in ev.read_text(): time.sleep(.5)
    ck("NESS goes on to the end without it", ok and "\tdone\t" in ev.read_text() and "\tstop\t" not in ev.read_text(), ev.read_text())
    try: os.waitpid(b.pid, 0)
    except OSError: pass
    b.clean()

if PART == "rented":
    print("a rented machine, and one that sent its console over the network before")
    b = Box("rented", virtual=True, env="SUITE_BIND=lan\nSUITE_BIND_ADDR=192.168.1.5\nCONSOLE_TRUST_LAN=192.168.1.0/24\n").directly(); b.start(*GO); b.type("\n", "n for no"); rc = b.end(); s = flat(b.out)
    ck("says that it cannot earn here, and asks nothing", rc == 0 and "Skywire pays nothing for those" in s and "Enter for no" not in s and "You answer one question" in flat(b.before) and not b.env("NESS_EARN"), b.out)
    ck("the console is back on this machine alone", [b.env(k) for k in ("SUITE_BIND", "SUITE_BIND_ADDR", "CONSOLE_TRUST_LAN", "CONSOLE_LAN_HOSTS")] == ["loopback", "127.0.0.1", "", ""])
    b.start("bash", str(b.hub / "ness")); ck("the screen says it too", b.until("not possible on a rented or virtual machine")); b.type("q"); b.end(); b.clean()

if PART == "screen":
    print("the screen")
    b = Box("screen", env="NESS_EARN=%s\n" % X3); b.start("bash", str(b.hub / "ness"))
    ck("up-time, pay, and only what was sent", b.until(r"3\.250 SKY") and b.until(r"81 %") and "enough for today" in flat(b.out) and "xpub6D4BD...6fcLW5" in flat(b.out), b.out)
    ck("NESS pay is said to be not started", "NESS pay has not started yet" in flat(b.out)); ck("the suite does not run: it says so", "not running. Press r" in flat(b.out))
    b.type("c"); ck("my computer: the SSH line, as this login came in", b.until(r"ssh -L 46601:127\.0\.0\.1:46601 -p 2222 ann@203\.0\.113\.20.*http://127\.0\.0\.1:46601/console"), b.out)
    b.type("\n"); b.type("p", "use NESS on my phone"); ck("my phone: a code to scan, once", b.until("It works once"), b.out)
    link = (b.t / "qr").read_text(); ck("it leads to this computer over Skywire", re.fullmatch(r"https://skywire\.dev/\?skynet=[a-z2-7]{53}\.skynet:46603/mesh/pair/[\w-]{16}&kiosk=1", link) is not None and link not in b.out, link)
    b.type("\n"); ck("and is gone from the screen afterwards", b.until("use NESS on my phone") and "\x1b[3J" in b.out)
    b.type("e"); b.type("n\n", "Type n to stop"); ok = b.until("All right, no earning")
    ck("stopping: Skywire is told, the timer goes", ok and (b.t / "sky/ness-earn").read_text() == "no\n" and b.env("NESS_EARN") == "no", b.said())
    b.type("\n"); ck("the screen says no", b.until(r"Earning no\b")); b.type("e"); b.type("y\n", "Enter for no:"); b.type(X3 + "\n", "> "); b.type("\n", "Right")
    ck("and on again", b.until("This computer earns from now on") and (b.t / "sky/ness-earn").read_text().strip() == X3); b.type("\n")
    b.type("q", "close this screen"); ck("q leaves the terminal as it was", b.end() == 0)
    ck("the key is in no command line", X3 not in b.said(), b.said())
    sc, was = b.t / "bin/systemctl", (b.t / "bin/systemctl").read_text(); sc.write_text(was.replace("exit 0", '[ "$1" != restart ]')); earn = b.t / "sky/ness-earn"
    b.start("bash", str(b.hub / "ness")); b.type("e", "close this screen"); b.type("n\n", "Type n to stop"); ok = b.until("Skywire did not start again"); b.type("\n")
    ck("a no holds even if Skywire does not start again; it is stopped then", ok and earn.read_text() == "no\n" and b.env("NESS_EARN") == "no" and "systemctl stop skywire" in b.said() and not (b.t / "etc/ness-skywire-update.timer").exists(), "%s %r %s\n" % (ok, earn.read_text(), b.env("NESS_EARN")) + b.said()[-900:] + b.before[-500:])
    b.type("e", r"Earning no\b"); b.type("y\n", "Enter for no:"); b.type(X3 + "\n", "> "); b.type("\n", "Right"); ok = b.until("Nothing was changed"); b.type("\n")
    ck("a yes that fails is a no, not half a yes", ok and earn.read_text() == "no\n" and b.env("NESS_EARN") == "no" and not (b.t / "etc/ness-skywire-update.timer").exists(), "%s %r %s\n" % (ok, earn.read_text(), b.env("NESS_EARN")) + b.said()[-900:] + b.before[-500:])
    sc.write_text(was); b.type("e", r"Earning no\b"); b.type("y\n", "Enter for no:"); b.type(X3 + "\n", "> "); b.type("\n", "Right"); ok = b.until("earns from now on"); b.type("\n")
    ck("and once Skywire is well again, the yes works", ok and earn.read_text().strip() == X3 and not (b.t / "sky/ness-earn.todo").exists(), b.out); b.type("q", "close this screen"); b.end()
    (b.t / "up").write_text("12"); b.start("bash", str(b.hub / "ness"), LC_ALL="fr_CA.UTF-8"); ck("in French, and not enough yet", b.until("il faut 75 %") and "NESS sur" in flat(b.out)); b.type("q"); b.end()
    (b.t / "bin/sudo").write_text("#!/bin/sh\nexit 1\n"); (b.t / "bin/id").write_text('#!/bin/sh\n[ "$1" = -u ] && echo 1000 || echo ann\n'); (b.t / "bin/id").chmod(0o755)
    b.start("bash", str(b.hub / "ness")); b.type("e", "close this screen"); b.type("n\n", "Type n to stop"); b.until("> ", 5); os.write(b.fd, b"wrong\n")
    ck("without the password nothing changes, and it says so", b.until("Nothing was changed") and b.env("NESS_EARN") == X3 and (b.t / "sky/ness-earn").read_text().strip() == X3, b.out)
    os.kill(b.pid, signal.SIGKILL); b.clean()

if PART == "licence":
    print("a licence for the up-time count")
    import socketserver, threading
    ports = {}
    for k in ("CHAIN_GATE_PORT", "SKYWIRE_DOOR_PORT"):               # somebody is there; what they say is tested in uptime/tests
        s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), socketserver.BaseRequestHandler); threading.Thread(target=s.serve_forever, daemon=True).start(); ports[k] = s.server_address[1]
    s = socketserver.TCPServer(("127.0.0.1", 0), socketserver.BaseRequestHandler); ports["NESS_UPTIME_PORT"] = s.server_address[1]; s.server_close()
    b = Box("licence", env="".join("%s=%s\n" % x for x in ports.items())); ness, UP = str(b.hub / "ness"), b.t / ".ness/uptime"
    v = b.hub / "ness-suite/.venv/bin"; shutil.rmtree(v.parent, ignore_errors=True); v.mkdir(parents=True); unit = b.t / "etc/ness-uptime.service"; mark = b.t / "sky/ness-uptime"
    b.start("bash", ness, "licence"); ck("without NESS on this computer itself: it says why not", b.end() == 1 and "outside Docker" in flat(b.out) and not UP.exists(), b.out)
    (v / "python").write_text('#!/bin/sh\nexec "%s" "$@"\n' % sys.executable); (v / "python").chmod(0o755)
    b.start("bash", ness, "licence"); ck("first the danger, then the question", b.until(r"Is someone looking for you\? Then do not run a paid node.*Type y for yes"), b.out)
    b.type("\n"); ck("Enter is a no, and nothing was made", b.end() == 1 and not (UP / "key").exists())
    b.start("bash", ness, "licence"); b.type("y\n", "Type y for yes"); rc = b.end(); line = re.search(r"^([0-9a-f]{64}) (0[23][0-9a-f]{64})$", plain(b.out), re.M)
    ck("yes: one line to send, with two public keys, and the secret one is not in it", rc == 0 and line and line[2] == PK and (UP / "key").read_text().strip() not in b.out and "cannot spend" in flat(b.out), b.out)
    ck("the key is for this person alone", oct((UP / "key").stat().st_mode & 0o777) == "0o600")
    b.start("bash", ness, "licence"); ck("asked again: the same line, no question", b.end() == 0 and line[0] in plain(b.out) and "Type y" not in b.out)
    own = lambda *a: subprocess.run([sys.executable, "-I", str(HUB / "uptime/owner.py"), *a], env={"NESS_OWNER_HOME": str(b.t / "owner")}, capture_output=True, text=True)
    (b.t / "lines").write_text("0x007 %s\n" % line[0]); day = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400)); o = own("first", str(b.t / "lines"), day, "2"); (b.t / "list.json").write_text(o.stdout)
    (b.t / "wrong.json").write_text(o.stdout.replace(line[1], line[1][::-1]))
    b.start("bash", ness, "licence", str(b.t / "wrong.json")); ck("a list that was changed is not taken over", b.end() == 1 and "not taken over" in flat(b.out) and not unit.exists() and not mark.exists(), b.out)
    b.start("bash", ness, "licence", str(b.t / "list.json")); rc = b.end(); u = unit.read_text() if unit.exists() else ""
    ck("the right one is: it says its number", rc == 0 and "Licence 0x007 answers" in flat(b.out), b.out + b.said())
    ck("Skywire opens the door to Skywire addresses, and leads callers here with their own key", mark.exists() and mark.read_text() == "%d\n" % ports["SKYWIRE_DOOR_PORT"] and "skynet port add 46608 --local-port %d" % ports["NESS_UPTIME_PORT"] in b.said() and "--inject-pk" in b.said())
    ck("the service: as the person, no rights, reaches this machine alone, sees its own folder alone", all(x in u for x in ("User=", "NoNewPrivileges=yes", "CapabilityBoundingSet=\n", "IPAddressDeny=any\nIPAddressAllow=localhost\n", "ProtectSystem=strict", 'ProtectHome=tmpfs', 'BindPaths="%s"' % UP, 'BindReadOnlyPaths="%s/uptime" "%s/ness-suite/.venv"' % (b.hub, b.hub))) and "User=\n" not in u, u)
    if shutil.which("systemd-analyze"):
        r = subprocess.run(["systemd-analyze", "verify", str(unit)], capture_output=True, text=True); ck("systemd has nothing against it", "ness-uptime.service:" not in r.stderr, r.stderr)
    b.start("bash", ness); ck("it does not answer: the screen says so", b.until("NESS pay this licence does not answer. Press r"), b.out); b.type("q"); b.end()
    e = dict(x.split("=", 1) for x in __import__("shlex").split(re.search("^Environment=(.*)$", u, re.M)[1])); cmd = __import__("shlex").split(re.search("^ExecStart=(.*)$", u, re.M)[1])
    n = subprocess.Popen(cmd, env={**b.e, **e}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    b.start("bash", ness); ck("it runs: this week so far, in cycles", b.until(r"NESS pay 0 of (7|8|9|1\d) so far this week"), b.out + ("" if n.poll() is None else n.stdout.read())); b.type("q"); b.end()
    b.start("bash", ness, LC_ALL="fr_CA.UTF-8"); ck("in French", b.until(r"0 sur \d+ jusqu'ici cette semaine"), b.out); b.type("q"); b.end()
    n.terminate(); n.wait()
    b.start("bash", ness, "licence", "stop"); ck("stop: service, door and port are gone, the key stays", b.end() == 0 and not unit.exists() and not mark.exists() and "skynet port rm 46608" in b.said() and (UP / "key").exists() and not (UP / "list.json").exists(), b.out)
    b.start("bash", ness); ck("and the screen is as without a licence", b.until("NESS pay has not started yet")); b.type("q"); b.end()
    b.start("bash", ness, "licence", str(b.t / "list.json")); ck("and on again", b.end() == 0 and unit.exists()); b.clean()

if PART == "rules":
    print("what the scripts promise")
    b = Box("rules")
    sh = lambda s, **e: subprocess.run(["bash", "-c", 'cd "%s"; HUB="$PWD" MODE=auto; . lib/ports.sh; . lib/repair.sh; . lib/hand.sh; . lib/doctor.sh; ness_py; %s' % (b.hub, s)], env={**b.e, **e}, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    ck("without a screen: SSH, or no desktop at all; not under a desktop", [sh("ness_headless").returncode, sh("ness_headless", SSH_CONNECTION="").returncode, sh("ness_headless", DISPLAY=":0").returncode] == [0, 0, 1])
    ck("a public address is still refused, one of a tunnel is not", sh('SUITE_BIND=8.8.8.8 ness_bind_load "$HUB"').returncode == 1 and sh('SUITE_BIND=10.7.0.1 SUITE_LAN_CIDR=10.7.0.0/24 ness_bind_load "$HUB"').returncode == 0)
    ck("only a key or no is ever handed on", [sh("ness_earn_ok '%s'" % x).returncode for x in ("no", X3, MINE, "", "$(id)", "x; id", "a b")] == [0, 0, 0, 1, 1, 1, 1])
    names = []                                               # all of these are read into one shell: a name given twice overwrites the first
    for f in ("lib/ports.sh", "lib/repair.sh", "lib/hand.sh", "lib/doctor.sh", "deploy-ness.sh"):
        for l in (HUB / f).read_text().splitlines():
            names += re.findall(r"^([A-Za-z_]\w*)\(\)", l) + (re.findall(r"(?:^|\s)(_[A-Z]+_[A-Z_]+)=(?=\S)", l) if re.match(r"_[A-Z]+_[A-Z_]+=", l) else [])
    twice = sorted({n for n in names if names.count(n) > 1}); ck("no name is given twice in what runs together", len(names) > 100 and not twice, " ".join(twice) or str(len(names)))
    u = sh("_d_boot_unit").stdout; (b.t / "ness-start.service").write_text(u)
    v = subprocess.run(["systemd-analyze", "verify", str(b.t / "ness-start.service")], capture_output=True, text=True) if shutil.which("systemd-analyze") else None
    ck("the start after a power cut runs as the person, not as root of the machine", "User=" in u and 'ness-native.sh" boot' in u and "ProtectSystem" not in u and (v is None or "ness-start" not in v.stderr.replace("Failed to prepare", "")), v and v.stderr or u)
    real = 'cd "%s"; . "%s/lib/doctor.sh"; engine() { E="docker compose" RT=docker; }; eval "$(sed -n "/^IN_DOCKER=/,/^ness_containers/p" deploy-ness.sh)"; doctor_scan >/dev/null 2>&1; printf "%%s\\n" "${DOC_DESC[@]}"' % (b.hub, HUB)
    floor = lambda t: [w for w in ("Yggdrasil", "Skywire", "NESS node", "LBRTYnet") if w.lower() in t.lower()]
    ck("with a screen and Docker: the containers bring everything, nothing of it is put directly on the computer", floor(sh(real, DISPLAY=":0", SSH_CONNECTION="").stdout) == [], sh(real, DISPLAY=":0", SSH_CONNECTION="").stdout)
    if os.path.isdir("/run/systemd/system"):
        after = lambda t: "start NESS again after a restart, the network first" in t
        ck("in Docker its own keeper is offered, in plain words; directly on the computer it is not", after(sh(real, DISPLAY=":0", SSH_CONNECTION="").stdout) and not after(sh(real).stdout), sh(real, DISPLAY=":0", SSH_CONNECTION="").stdout)
    ck("the keeper has a sentence of its own", "after a power cut" in sh('hand_plain "start NESS again after a restart, the network first (x: root'"'"'s own copy)"').stdout, sh('hand_plain "start NESS again after a restart, the network first"').stdout)
    u = sh("_d_keep_unit").stdout; (b.t / "ness-containers.service").write_text(u)
    v = subprocess.run(["systemd-analyze", "verify", str(b.t / "ness-containers.service")], capture_output=True, text=True) if shutil.which("systemd-analyze") else None
    ck("it runs root's own copy, for this project alone, and has next to no rights", re.search(r"^ExecStart=/bin/sh %s/local/lib/ness/keep\.sh [a-z0-9][a-z0-9_-]*$" % re.escape(str(b.t)), u, re.M) and "CapabilityBoundingSet=CAP_SYS_PTRACE\n" in u and str(b.hub) not in u and (v is None or "ness-containers.service:" not in v.stderr), u + (v.stderr if v else ""))
    ck("without a screen, or without Docker: directly", len(floor(sh(real).stdout)) >= 3 and len(floor(sh(real.replace("engine() {", "engine() { return 1;"), DISPLAY=":0", SSH_CONNECTION="").stdout)) >= 3, sh(real).stdout)
    print("  in Docker or directly")
    sc = b.t / "bin/systemctl"; was = sc.read_text(); (b.t / "enabled").write_text("")
    sc.write_text('#!/bin/bash\n[ "$1" = is-enabled ] && { grep -qx "${@: -1}" "$HOME/enabled" && echo enabled || { echo disabled; exit 1; }; }\nexit 0\n')
    def where(own, screen, here, starts, mode="auto"):
        (b.t / "enabled").write_text(starts)
        r = sh('cd "%s"; . "%s/lib/doctor.sh"; HUB="%s"; MODE=%s; ness_virtual() { %s; }; engine() { E="docker compose" RT=docker; }; eval "$(sed -n "/^IN_DOCKER=/,/^ness_containers/p" deploy-ness.sh)"; in_docker && echo docker || echo directly'
               % (b.hub, HUB, b.hub, mode, "false" if own else "true"), FAKE_HERE=here, DISPLAY=":0" if screen else "", SSH_CONNECTION="" if screen else "x")
        return r.stdout.strip() or r.stderr
    for what, want, args in (("a computer of one's own without a screen: directly, there it can earn", "directly", (True, False, "", "")),
                             ("a rented one cannot earn: in Docker, with all its parts", "docker", (False, False, "", "")),
                             ("with a screen: in Docker", "docker", (True, True, "", "")),
                             ("NESS runs in Docker here: it stays there", "docker", (True, False, "abc", "")),
                             ("NESS is in Docker here, but does not run: it stays there", "docker", (True, False, "off:abc", "")),
                             ("NESS starts directly with this computer: it stays so when Docker is added", "directly", (False, True, "", "ness-start\n")),
                             ("also when an old try in Docker still lies there", "directly", (False, False, "off:abc", "ness-start\n")),
                             ("both were set up, and Docker runs: Docker", "docker", (True, False, "abc", "ness-start\n")),
                             ("whoever says --native gets it", "directly", (False, True, "abc", "", "--native")),
                             ("whoever says --docker gets it", "docker", (True, False, "", "ness-start\n", "--docker"))):
        got = where(*args); ck(what, got == want, got)
    sc.write_text(was)
    n = b.hub / "ness-native.sh"; n.write_text(n.read_text().replace("60 : 600", "1 : 1"))      # tries again after a second here, not a minute
    (b.hub / "assemble.sh").write_text('ls "$HOME/.ness/run" >> "$HOME/runs"; echo x >> "$HOME/tries"; [ "$(wc -l < "$HOME/tries")" = 3 ]\n')
    (b.hub / ".env").unlink(missing_ok=True)
    for d in (".ness/run", ".ness/hand", "a hub/.ness-deploy.lock"): (b.t / d).mkdir(parents=True, exist_ok=True)
    (b.t / ".ness/run/suite.pid").write_text("1"); (b.t / "a hub/.ness-deploy.lock/pid").write_text(str(os.getpid()))
    try: r = subprocess.run(["bash", str(n), "boot"], env=b.e, stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True, timeout=30); o = r.stdout + r.stderr
    except subprocess.TimeoutExpired as x: r, o = None, str(x.stdout)
    ck("after a power cut: old numbers and an old lock mean nothing, and it tries until it works", r is not None and r.returncode == 0 and (b.t / "tries").read_text() == "x\n" * 3 and not (b.t / "runs").read_text().strip()
       and "\tdone\t" in (b.t / ".ness/hand/events").read_text() and not (b.hub / ".ness-deploy.lock").exists(), o)
    r = subprocess.run(["bash", str(b.hub / "ness")], env=b.e, stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True)
    ck("without a terminal it says so", r.returncode == 1 and "needs a terminal" in r.stdout); b.clean()

print("%s failed" % bad); sys.exit(bool(bad))
