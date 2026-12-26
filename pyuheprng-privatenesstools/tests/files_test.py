"""Every file command of privatenesstools against a real service node on this machine.
usage: files_test.py <tools dir> <node's storage dir>   (user, node and backup key are ready, see files-test.sh)"""
import glob, hashlib, json, os, re, shutil, stat, subprocess, sys, tempfile

TOOLS, STORE = map(os.path.abspath, sys.argv[1:3])
KEYS = os.path.expanduser("~/.privateness-keys")
work = tempfile.mkdtemp()
passed = failed = 0
answers = {}


def check(what, ok, more=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print("  ok   " if ok else "  FAIL ", what, "" if ok else "\n" + str(more)[-1500:], flush=True)


def run(command, *args, say=None, home=None):
    env = dict(os.environ, **({"HOME": home} if home else {}))
    p = subprocess.run([sys.executable, "-W", "ignore", command + ".py", *map(str, args)], cwd=TOOLS, input=say, env=env,
                       capture_output=True, text=True, timeout=120)
    out = p.stdout + p.stderr
    if "Traceback" in out:
        check("%s %s ends without a crash" % (command, " ".join(map(str, args))), False, out)
    return p.returncode, out


def on_node():
    return {os.path.basename(f): f for f in glob.glob(STORE + "/**/*", recursive=True) if os.path.isfile(f)}


def write(name, data, mtime=None):
    p = os.path.join(work, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(data)
    return p


def upload(path):
    code, out = run("upload", path)
    m = re.search(r"File shadowname: (\S+)", out)
    return m[1] if code == 0 and m else (_ for _ in ()).throw(SystemExit("upload failed: " + out))


def fetch(name):
    folder = tempfile.mkdtemp(dir=work) + "/"
    code, out = run("download", name, folder)
    got = [open(f, "rb").read() for f in glob.glob(folder + "*")]
    return code, out, got


MiB = 1024 ** 2
secret = b"meeting with Anna at the old mill, 21:00\n" * 50
files = {"plans of Anna.txt": secret, "nothing.bin": b"", "exact.bin": os.urandom(MiB - 16), "one-more.bin": os.urandom(MiB - 15), "big.bin": os.urandom(5 * MiB + 77)}
names = {}

print("Up and down")
for name, data in files.items():
    names[name] = upload(write(name, data))
    code, out, got = fetch(names[name])
    check("%s (%d bytes) comes back the same" % (name, len(data)), code == 0 and got == [data], out)
twin = upload(write("other folder/plans of Anna.txt", b"another file with the same name"))
check("the same name in another folder is another file", twin != names["plans of Anna.txt"] and fetch(twin)[2] == [b"another file with the same name"])
again = upload(os.path.join(work, "plans of Anna.txt"))
check("the same file sent twice gives two files that look unrelated", again != names["plans of Anna.txt"] and
      open(on_node()[again], "rb").read() != open(on_node()[names["plans of Anna.txt"]], "rb").read())
check("nothing readable is left in the working folders", not [f for d in ("_enc", "_dec") for f in os.listdir(os.path.join(TOOLS, d)) if f != "none" and f not in on_node()])

print("What the node sees")
whole = b"".join(open(f, "rb").read() for f in on_node().values())
paths = "\n".join(glob.glob(STORE + "/**/*", recursive=True))
check("no content", not any(w in whole for w in (b"Anna", b"old mill", b"another file")))
check("no file name", not any(w in paths for w in ("Anna", "plans", "big", ".txt", ".bin")))
code, out = run("upload", "pub", os.path.join(work, "plans of Anna.txt"))
check("a readable upload is refused", code == 1 and "never sent readable" in out, out)

print("Folders")
run("mkdir", 0, "letters")
code, out = run("tree")
folder = re.search(r"(\d+): \[letters\]", out)
check("mkdir and tree", bool(folder), out)
folder = folder[1]
check("move", run("move", names["big.bin"], folder)[0] == 0 and "big.bin" in run("tree", "files")[1])
check("cd and ls", run("cd", folder)[0] == 0 and "big.bin" in run("ls")[1] and "nothing.bin" not in run("ls")[1])
check("a folder with something in it is not removed", run("rmdir", folder)[0] == 1)
code, out = run("move", names["big.bin"], 999)
check("a move to nowhere is refused", code == 1 and "does not exist" in out, out)
code, out = run("move", "nofile.ab", folder)
check("a file that is not there can't be moved", code == 1 and "does not exist" in out or "not found" in out, out)
run("cd", 0); run("move", names["big.bin"], 0)
check("the empty folder is removed", run("rmdir", folder)[0] == 0 and "letters" not in run("tree")[1])

print("Information")
check("fileinfo", names["big.bin"] in run("fileinfo", names["big.bin"])[1])
check("raw", names["big.bin"] in run("ls", "raw")[1])
check("quota", "Used" in run("quota")[1])
check("a file that is not there", fetch("nofile.ab")[0] == 1 and run("fileinfo", "nofile.ab")[0] == 1 and run("remove", "nofile.ab")[0] == 1)

print("A node that lies")
stored = on_node()[names["big.bin"]]
good = open(stored, "rb").read()
B = MiB
head = 40
blocks = [good[head + i:head + i + B] for i in range(0, len(good) - head, B)]


def tampered(what, data):
    open(stored, "wb").write(data)
    code, out, got = fetch(names["big.bin"])
    check(what + ": refused, nothing kept", code == 1 and got == [] and "Nothing was kept" in out, out)
    open(stored, "wb").write(good)


tampered("one bit changed", good[:3 * B] + bytes([good[3 * B] ^ 1]) + good[3 * B + 1:])
tampered("two blocks swapped", good[:head] + b"".join([blocks[1], blocks[0], *blocks[2:]]))
tampered("cut at a block", good[:head] + b"".join(blocks[:3]))
tampered("a block added", good + blocks[0])
tampered("another sealed file in its place", open(on_node()[names["exact.bin"]], "rb").read())
tampered("readable text in its place", b"x" * 100)
check("untouched again: comes back", fetch(names["big.bin"])[2] == [files["big.bin"]])

print("Interrupted")
code, out = run("jobs", "ls")
check("jobs", code == 0, out)
part = write("part.bin", os.urandom(3 * MiB))
name = upload(part)
sealed = open(on_node()[name], "rb").read()
open(on_node()[name], "wb").write(sealed[:B])            # the node got one block, then the line broke
open(os.path.join(TOOLS, "_enc", name), "wb").write(sealed)
k = json.load(open(KEYS + "/files.key.json")); [n] = [f for u in k["files"].values() for nn in u.values() for s, f in nn.items() if s == name]
n["status"] = "u"; json.dump(k, open(KEYS + "/files.key.json", "w"))
code, out = run("jobs", "run", name)
check("an upload goes on where it stopped", code == 0 and open(on_node()[name], "rb").read() == sealed, out)
os.makedirs(os.path.join(TOOLS, "_dec"), exist_ok=True)
open(os.path.join(TOOLS, "_dec", name), "wb").write(sealed[:B + 5])
check("a download goes on where it stopped", fetch(name)[2] == [open(part, "rb").read()])
check("pause", run("jobs", "pause", name)[0] == 0)

print("Removal")
check("remove", run("remove", names["one-more.bin"])[0] == 0 and names["one-more.bin"] not in on_node() and names["one-more.bin"] not in run("tree", "files")[1])
check("remove the copy here only", run("remove", "local", names["exact.bin"])[0] == 0 and names["exact.bin"] in on_node() and fetch(names["exact.bin"])[2] == [files["exact.bin"]])

print("A lost machine")
code, out = run("backup", "backup")
link = re.search(r"Backup link: (\S+)", out)
check("backup", code == 0 and link, out)
seed = run("backup", "seed")[1].strip()
if link:
    fresh = tempfile.mkdtemp(dir=work)
    code, out = run("backup", "restore", say="%s\n%s\n" % (link[1], seed), home=fresh)
    check("restore from the link and the seed", code == 0 and "unpacked" in out, out)
    code, out = run("tree", "files", home=fresh)
    check("the new machine sees every name again", code == 0 and "plans of Anna.txt" in out, out)
    d = tempfile.mkdtemp(dir=work) + "/"
    run("download", names["plans of Anna.txt"], d, home=fresh)
    check("and opens the files", [open(f, "rb").read() for f in glob.glob(d + "*")] == [secret])
    code, out = run("backup", "restore", say="%s\n%s\n" % (link[1], seed.replace(seed.split()[3], "wrong")), home=tempfile.mkdtemp(dir=work))
    check("a wrong seed opens nothing", code == 1 and "Decryption error" in out, out)
open_rights = [f for f in glob.glob(KEYS + "/*") if stat.S_IMODE(os.stat(f).st_mode) & 0o077]
check("keys are readable by their owner only", not open_rights, open_rights)

print("The kill switch")
stop = KEYS + "/STOPPED"
probe = ("import sys; sys.path.insert(0,'.')\nfrom framework.Container import Container\n"
         "fm=Container.FileManager(); fm.FilesService.upload(%r,'x1.ab')" % os.path.join(work, "plans of Anna.txt"))
p = subprocess.run([sys.executable, "-W", "ignore", "-c", probe], cwd=TOOLS, capture_output=True, text=True)
check("readable data reaches the sending step: stopped before a byte leaves", os.path.exists(stop) and "x1.ab" not in on_node(), p.stdout + p.stderr)
code, out = run("ls")
check("then nothing is sent any more", code == 1 and "STOPPED" in out, out)
if os.path.exists(stop): os.remove(stop)
check("until a person has deleted the stop file", run("ls")[0] == 0)
env = "from ness import Web\ntry: Web.get('http://192.0.2.1/x')\nexcept Exception as e: print(type(e).__name__, e.error)"
p = subprocess.run([sys.executable, "-c", env], cwd=TOOLS, capture_output=True, text=True)
check("no request in clear over the internet", "asked in clear" in p.stdout, p.stdout + p.stderr)

shutil.rmtree(work)
print("\n%d ok, %d failed" % (passed, failed))
sys.exit(bool(failed))
