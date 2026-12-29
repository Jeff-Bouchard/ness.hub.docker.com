"""One licence's node: it answers the others, asks the others, and says yes or no about each every three hours.

    node.py key               makes this licence's key if there is none, and prints its public half
    node.py take <file> <sky> takes over the signed list, if this licence with this Skywire is on it
    node.py run               asks and answers until it is stopped
    node.py week <n>          the count of a week, from the votes that are here
    node.py mine              what this licence has this week

Its key can answer and vote. It cannot spend: there is no wallet here and no way to one. It keeps the votes of this week
and the last one, and no internet address, no name, no log of who asked. It reaches the others through Skywire's .dmsg
door and never sees Skywire's own controls. Files: $NESS_UPTIME_HOME/{key,founder,list.json,votes.db}."""
import json, os, random, secrets, socket, sqlite3, statistics, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rules

HOME = Path(os.environ.get("NESS_UPTIME_HOME") or Path.home() / ".ness" / "uptime")
MESH = 46608                            # where every licence is asked, over Skywire. The port on this machine may be another one
PORT = int(os.environ.get("NESS_UPTIME_PORT") or MESH)           # on this machine; Skywire leads callers from MESH to here
DOOR = int(os.environ.get("NESS_UPTIME_DOOR") or 4445)           # Skywire's resolving proxy for .dmsg
MOST_BODY, MOST_REPLY, A_MINUTE = 4096, 8 << 20, 120


class Store:
    """The rounds of this cycle and the votes of two weeks. One file, written at once or not at all."""

    def __init__(self, path):
        self.lock, self.db = threading.RLock(), sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.executescript("""PRAGMA journal_mode=TRUNCATE; PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS asked(round INTEGER PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS got(round INTEGER, no TEXT, PRIMARY KEY(round, no));
            CREATE TABLE IF NOT EXISTS voted(cycle INTEGER PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS votes(cycle INTEGER, who TEXT, says TEXT, vote TEXT, PRIMARY KEY(cycle, who, says));""")

    def round(self, r, got):
        with self.lock, self.db:
            self.db.execute("BEGIN"); self.db.execute("INSERT OR IGNORE INTO asked VALUES(?)", (r,))
            self.db.executemany("INSERT OR IGNORE INTO got VALUES(?,?)", [(r, n) for n in got])

    def cycles(self, before):
        with self.lock:
            return [c for c, in self.db.execute("SELECT DISTINCT round / ? FROM asked WHERE round / ? < ? ORDER BY 1", (rules.ROUNDS, rules.ROUNDS, before))]

    def tally(self, cycle):
        a, z = cycle * rules.ROUNDS, (cycle + 1) * rules.ROUNDS
        with self.lock:
            n = self.db.execute("SELECT count(*) FROM asked WHERE round >= ? AND round < ?", (a, z)).fetchone()[0]
            return n, dict(self.db.execute("SELECT no, count(*) FROM got WHERE round >= ? AND round < ? GROUP BY no", (a, z)))

    def close(self, cycle, vote):
        """The vote and the end of its rounds, together. A cycle is voted on once, whatever happens to the power."""
        a, z = cycle * rules.ROUNDS, (cycle + 1) * rules.ROUNDS
        with self.lock, self.db:
            self.db.execute("BEGIN")
            if vote and not self.db.execute("SELECT 1 FROM voted WHERE cycle = ?", (cycle,)).fetchone():
                self.db.execute("INSERT INTO voted VALUES(?)", (cycle,)); self._add(vote)
            self.db.execute("DELETE FROM asked WHERE round >= ? AND round < ?", (a, z)); self.db.execute("DELETE FROM got WHERE round >= ? AND round < ?", (a, z))

    def _add(self, v):
        k = (v["cycle"], v["from"])                       # two different ones prove a double vote; a third adds nothing
        if self.db.execute("SELECT count(*) FROM votes WHERE cycle = ? AND who = ?", k).fetchone()[0] < 2:
            self.db.execute("INSERT OR IGNORE INTO votes VALUES(?,?,?,?)", k + (rules.digest(v["says"]), json.dumps(v, sort_keys=True)))

    def add(self, votes):
        with self.lock, self.db:
            self.db.execute("BEGIN")
            for v in votes:
                self._add(v)

    def votes(self, cycle):
        with self.lock:
            return [json.loads(v) for v, in self.db.execute("SELECT vote FROM votes WHERE cycle = ? ORDER BY who, says", (cycle,))]

    def have(self):
        with self.lock:
            by = {}
            for c, w, s in self.db.execute("SELECT cycle, who, says FROM votes ORDER BY cycle, who, says"):
                by.setdefault(c, []).append([w, s])
        return {c: rules.digest(x) for c, x in by.items()}

    def forget(self, before):
        with self.lock, self.db:
            self.db.execute("BEGIN")
            for t in ("votes", "voted"):
                self.db.execute("DELETE FROM %s WHERE cycle < ?" % t, (before,))


class Node:
    """send(sky, path, body): the other's answer, or None. block(height or None for the newest): (height, hash), or None."""

    def __init__(self, secret, book, store, send, block, clock=time.time, keep=lambda data: None, pool=8):
        self.secret, self.key, self.book, self.store = secret, rules.public(secret), book, store
        self.send, self.block, self.clock, self.keep, self.pool = send, block, clock, keep, pool
        self.off, self.seen, self.calls, self.lock = 0.0, {}, {}, threading.Lock()

    def now(self):
        """This machine's clock, set right by the middle of what the others' clocks say."""
        return self.clock() + self.off

    def cycle(self):
        return int(self.now()) // rules.CYCLE

    def members(self):
        """Whom to talk to: the newest list, whatever this machine's clock says. A machine that starts with the wrong date
        gets the right one from the others, so it has to know them first. Counting goes by the list of that cycle."""
        return self.book.steps[-1][1]

    def me(self, members=None):
        return next((n for n, p in (self.members() if members is None else members).items() if p["key"] == self.key), None)

    # ── the door: only a licence's own Skywire gets an answer ──
    def hear(self, sky, path, body):
        who = next((n for n, p in self.members().items() if p["sky"] == sky), None)
        if not who or not isinstance(body, dict):
            return 403, {}
        with self.lock:
            minute, n = self.calls.get(who, (0, 0)); m = int(time.monotonic() // 60)
            n = n + 1 if minute == m else 1; self.calls[who] = (m, n)
        if n > A_MINUTE:
            return 429, {}
        if path == "/ask":
            h, nonce = body.get("height"), body.get("nonce")
            if not (rules.whole(h) and isinstance(nonce, str) and rules.KEY.match(nonce)):
                return 400, {}
            b = self.block(h)
            return (200, rules.answer(self.secret, self.book.founder, who, h, nonce, b[1], int(self.clock()))) if b else (503, {})
        if path == "/have":
            return 200, {"changes": len(self.book.data["changes"]), "votes": {str(c): d for c, d in self.store.have().items()}}
        if path == "/votes" and rules.whole(body.get("cycle")):
            return 200, {"votes": self.store.votes(body["cycle"])}
        if path == "/list":
            return 200, self.book.data
        return 404, {}

    # ── asking ──
    def ask(self, me, no, sky, tip):
        nonce, t = secrets.token_hex(32), self.clock()
        a = self.send(sky, "/ask", {"height": tip[0], "nonce": nonce})
        members = self.members()
        if no in members and rules.answered(a, members[no]["key"], self.book.founder, me, tip[0], nonce, tip[1]):
            return no, a["now"] - (t + self.clock()) / 2
        return no, None

    def round(self, pause=lambda: None, tries=3):
        """One question to everybody. Whoever does not answer is asked twice more: one lost message is not an absence."""
        members, got = self.members(), {}
        me = self.me(members)
        for i in range(tries):
            tip = self.block(None)
            left = [n for n in members if n != me and n not in got]
            if not (me and tip and left):
                break
            random.shuffle(left)
            with ThreadPoolExecutor(self.pool) as ex:
                got.update((n, o) for n, o in ex.map(lambda n: self.ask(me, n, members[n]["sky"], tip), left) if o is not None)
            if i + 1 < tries and len(got) < len(members) - 1:
                pause()
        if len(got) >= 3:
            o = statistics.median(got.values()); self.off = o if abs(o) > 5 else 0.0
        if got:                                            # nobody at all answered: that is this node's own internet
            self.store.round(int(self.now()) // rules.ROUND, got)
        return len(got)

    # ── yes or no, and handing it on ──
    def close(self):
        c = self.cycle()
        for old in self.store.cycles(c):
            members, (asked, got) = self.book.at(old), self.store.tally(old)
            me = self.me(members)
            says = {n: rules.judge(asked, got.get(n, 0)) for n in members if n != me}
            good = me and says and None not in says.values()
            self.store.close(old, rules.vote(self.secret, self.book.founder, me, old, says) if good else None)
        self.store.forget(self.window(c))

    def window(self, c):
        return self.book.start + max(0, rules.week_of(self.book, c) - 1) * rules.WEEK

    def gossip(self, others=3):
        """Takes over what a few others have and this node does not: votes, and a longer list. Everything is checked here."""
        members, me = self.members(), self.me()
        rest = [n for n in members if n != me]
        for n in random.sample(rest, min(others, len(rest))) if me else []:
            sky = members[n]["sky"]; h = self.send(sky, "/have", {})
            if not (isinstance(h, dict) and isinstance(h.get("votes"), dict) and rules.whole(h.get("changes"))):
                continue
            if h["changes"] > len(self.book.data["changes"]):
                self.newer(self.send(sky, "/list", {}))
            c, mine = self.cycle(), self.store.have()
            for old in range(max(self.book.start, self.window(c)), c):
                theirs = h["votes"].get(str(old))
                if isinstance(theirs, str) and theirs != mine.get(old):
                    v = self.send(sky, "/votes", {"cycle": old}); v = v.get("votes") if isinstance(v, dict) else None
                    if isinstance(v, list) and len(v) <= 2 * len(self.book.at(old)):
                        self.store.add([x for x in v if rules.valid(x, self.book) and x["cycle"] == old])

    def newer(self, data):
        try:
            b = rules.Book(self.book.founder, data)
            if b.follows(self.book):
                self.book = b; self.keep(data); return True
        except (rules.Wrong, TypeError, KeyError, AttributeError, RecursionError):
            pass
        return False

    # ── adding up ──
    def count(self, cycle, digest):
        k = (digest, len(self.book.data["changes"]))
        if self.seen.get(cycle, (None,))[0] != k:
            self.seen[cycle] = (k, rules.count(self.book, cycle, self.store.votes(cycle)))
        return self.seen[cycle][1]

    def mine(self):
        """This licence's week so far. The newest cycle is left out: its votes are still on their way."""
        c, have = self.cycle(), self.store.have(); me, w = self.me(), rules.week_of(self.book, c)
        self.seen = {k: v for k, v in self.seen.items() if k in have}
        if not me or c < self.book.start:
            return {"no": me, "week": None}
        first = self.book.start + w * rules.WEEK
        yes = lambda a, z: sum(self.count(x, have[x]).get(me, False) for x in range(a, z) if x in have)
        return {"no": me, "week": w, "yes": yes(first, c - 1), "of": max(0, c - 1 - first), "last": yes(first - rules.WEEK, first) if w else None}

    def week(self, n):
        a = self.book.start + n * rules.WEEK
        votes = {c: self.store.votes(c) for c in range(a, a + rules.WEEK)}
        return {"week": n, "votes": rules.digest([[v["from"], c, v["sig"]] for c in votes for v in votes[c]]), "cycles": rules.week(self.book, n, votes)}


# ── the real world ──────────────────────────────────────────────────────────
def through_skywire(sky, path, body, seconds=rules.ROUND / 15):
    """POST to <key>.dmsg:MESH through Skywire's door. Only a Skywire key is ever a target. None when there is no good answer."""
    if not rules.SKY.match(sky):
        return None
    host, data = ("%s.dmsg" % sky).encode(), json.dumps(body).encode()
    try:
        with socket.create_connection(("127.0.0.1", DOOR), timeout=seconds) as s:
            f = s.makefile("rb")
            s.sendall(b"\x05\x01\x00")
            if f.read(2) != b"\x05\x00":
                return None
            s.sendall(b"\x05\x01\x00\x03" + bytes([len(host)]) + host + MESH.to_bytes(2, "big"))
            r = f.read(4)
            if len(r) < 4 or r[1]:
                return None
            f.read({1: 4, 4: 16}.get(r[3]) or f.read(1)[0]); f.read(2)
            s.sendall(b"POST %s HTTP/1.0\r\nHost: %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s" % (path.encode(), host, len(data), data))
            end, got = time.monotonic() + seconds, b""
            while len(got) <= MOST_REPLY and time.monotonic() < end:
                x = f.read1(65536)
                if not x:
                    break
                got += x
        head, _, text = got.partition(b"\r\n\r\n")
        return json.loads(text) if head.split(b" ")[1:2] == [b"200"] else None
    except (OSError, ValueError, IndexError, RecursionError):
        return None


def from_emercoin(height):
    """A block of the Emercoin node on this machine, through the hub's chain gate, which can only read here."""
    url = os.environ.get("NESS_UPTIME_CHAIN") or "http://127.0.0.1:6662/"
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def rpc(method, *params):
        q = urllib.request.Request(url, json.dumps({"id": 1, "method": method, "params": params}).encode(), {"Content-Type": "application/json"})
        with op.open(q, timeout=15) as r:
            return json.loads(r.read(65536))["result"]
    try:
        if height is None:
            height = rpc("getblockcount")
        b = rpc("getblockhash", height)
        return (height, b) if rules.whole(height) and isinstance(b, str) and rules.KEY.match(b) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def door(node):
    class Door(BaseHTTPRequestHandler):
        timeout = 30

        def reply(self, status, data):
            b = json.dumps(data).encode()
            self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def do_POST(self):
            # Skywire writes this header itself and takes away any copy the caller sends. Without it nobody is let in.
            sky, n = self.headers.get_all("X-Skywire-Remote-PK") or [], self.headers.get("Content-Length") or ""
            if len(sky) != 1 or not n.isdigit() or int(n) > MOST_BODY:
                return self.reply(403, {})
            try:
                body = json.loads(self.rfile.read(int(n)))
            except (ValueError, RecursionError):
                return self.reply(400, {})
            self.reply(*node.hear(sky[0], self.path, body))

        def do_GET(self):                                   # this computer's own screen; not through Skywire
            if self.path == "/mine" and not self.headers.get("X-Skywire-Remote-PK") and (self.headers.get("Host") or "") == "127.0.0.1:%d" % PORT:
                return self.reply(200, node.mine())
            self.reply(404, {})

        def log_message(self, *a):
            pass

    class Few(ThreadingHTTPServer):                         # many at once can only be somebody who wants to do harm
        daemon_threads, room = True, threading.BoundedSemaphore(32)

        def process_request(self, request, client):
            if self.room.acquire(blocking=False):
                super().process_request(request, client)
            else:
                self.shutdown_request(request)

        def process_request_thread(self, request, client):
            try:
                super().process_request_thread(request, client)
            finally:
                self.room.release()

        def handle_error(self, request, client):
            pass
    return Few(("127.0.0.1", PORT), Door)


def write(path, data, mode=0o600):
    tmp = path.with_name(path.name + ".new")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w") as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def key():
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not (HOME / "key").exists():
        write(HOME / "key", secrets.token_hex(32) + "\n")
    return bytes.fromhex((HOME / "key").read_text().strip())


def load():
    data = json.loads((HOME / "list.json").read_text())
    book = rules.Book((HOME / "founder").read_text().strip(), data)
    return Node(key(), book, Store(HOME / "votes.db"), through_skywire, from_emercoin, keep=lambda d: write(HOME / "list.json", json.dumps(d)))


def take(path, sky):
    """The list as its owner hands it out: {"founder": <key>, "list": <signed list>}. Whose list it is stays as it was the first
    time, and so does everything that was on it."""
    with open(path, encoding="utf-8") as f:
        d = json.loads(f.read(MOST_REPLY))
    rules.exactly(d, "founder", "list"); book, mine = rules.Book(d["founder"], d["list"]), rules.public(key())
    no = next((n for n, p in book.steps[-1][1].items() if p["key"] == mine), None)
    rules.need(no, "this computer's key is not on it"); rules.need(book.steps[-1][1][no]["sky"] == sky, "it has another Skywire key for this computer")
    for old in ("list.json", "list.off"):
        if (HOME / old).exists():
            rules.need((HOME / "founder").read_text().strip() == d["founder"], "it is somebody else's list than the one here")
            was = rules.Book(d["founder"], json.loads((HOME / old).read_text()))
            if was.follows(book):
                book = was
            rules.need(book is was or book.data["first"] == was.data["first"] and (book.follows(was) or len(book.data["changes"]) == len(was.data["changes"])), "it is not the list that is here with more behind it")
    write(HOME / "founder", d["founder"] + "\n"); write(HOME / "list.json", json.dumps(book.data))
    return no


def run(node):
    threading.Thread(target=door(node).serve_forever, daemon=True).start()
    if not node.me():
        print("[uptime] this computer's key is not on the list (yet): it answers nobody and asks nobody", flush=True)
    while True:
        time.sleep(random.uniform(0, rules.ROUND * .15))    # not all at the same second
        node.round(pause=lambda: time.sleep(rules.ROUND * random.uniform(.07, .13)))
        node.close(); node.gossip()
        time.sleep(max(1, rules.ROUND - node.now() % rules.ROUND))


def main(a):
    os.umask(0o077)
    if a == ["key"]:
        print(rules.public(key()))
    elif len(a) == 3 and a[0] == "take":
        print(take(a[1], a[2]))
    elif a == ["run"]:
        run(load())
    elif a == ["mine"]:
        print(json.dumps(load().mine()))
    elif len(a) == 2 and a[0] == "week" and a[1].isdigit():
        print(json.dumps(load().week(int(a[1])), indent=1))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RecursionError) as e:      # rules.Wrong is a ValueError
        sys.exit("[uptime] %s" % e)
