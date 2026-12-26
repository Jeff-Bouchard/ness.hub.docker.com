"""Shows how far the install is. It shows, and that is all: one page on this computer only, reading a
file that deploy-ness.sh writes. It takes no orders, asks for nothing, and answers only to the address
it made up itself. Ends when the install's folder is gone, or ten minutes after the end.

    python3 -I hand.py <folder> <port> <process id of the install, 0 = not known>"""
import http.server, json, os, pathlib, re, secrets, shutil, sys, threading, time

DIR, PORT, PID = pathlib.Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
HERE = pathlib.Path(__file__).resolve().parent
KEY, HOST = secrets.token_urlsafe(18), ""
STEPS = ("0", "1", "2", "2.5", "3", "4", "5", "7")


def words(lang):
    return dict(l.split("=", 1) for l in (HERE / ("words." + lang)).read_text("utf-8").splitlines() if "=" in l)


def alive():
    if not PID:
        return True
    try:
        os.kill(PID, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def state():
    s = {"now": "setup", "keys": {k: {"is": "wait", "proof": []} for k in STEPS}, "end": "", "text": "", "part": None, "chain": False, "less": False}
    try:
        lines = (DIR / "events").read_text("utf-8", "replace").splitlines()
    except OSError:
        lines = []
    for line in lines:
        step, what, text = (line.split("\t") + ["", ""])[:3]
        k = s["keys"].get(step)
        if what == "now":
            s.update(now=step, part=None, chain=False)
            if k:
                k["is"] = "now"
        elif what in ("ok", "skip", "later") and k:
            k["is"] = what
        elif what == "proof" and k:
            k["proof"].append(text)
        elif what == "part":
            s["less"] = True
        elif what == "wait":
            m = re.search(r"block (\d+)(?: of (\d+))?", text)
            s["chain"] = bool(m)
            s["part"] = min(99, int(m[1]) * 100 // int(m[2])) if m and m[2] and int(m[2]) else None
        elif what in ("stop", "done"):
            s["end"], s["text"] = what, text
            if what == "stop" and s["now"] in s["keys"]:
                s["keys"][s["now"]]["is"] = "stop"
    if not s["end"] and not alive():
        s["end"] = "lost"
    s["log"] = str(DIR / "log")
    s["line"] = os.environ.get("HAND_LINE", "")
    return s


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("/")
        if self.headers.get("Host") != HOST or len(path) != 3 or not secrets.compare_digest(path[1].encode(), KEY.encode()):
            return self.send_error(404)
        if path[2] == "":
            page = (HERE / "page.html").read_text("utf-8")
            page = page.replace("/*WORDS*/", json.dumps({l: words(l) for l in ("en", "fr")}).replace("<", "\\u003c"))
            return self.give("text/html; charset=utf-8", page.encode())
        if path[2] == "state":
            return self.give("application/json", json.dumps(state()).encode())
        if path[2] == "fredoka.woff2":
            return self.give("font/woff2", (HERE / "fredoka.woff2").read_bytes())
        m = re.fullmatch(r"(en|fr)-([a-z0-9.]+)\.mp3", path[2])        # one spoken sentence
        if m and m[2] in words(m[1]) and (HERE / "voice" / m[1] / (m[2] + ".mp3")).is_file():
            return self.give("audio/mpeg", (HERE / "voice" / m[1] / (m[2] + ".mp3")).read_bytes())
        self.send_error(404)

    def give(self, kind, body):
        self.send_response(200)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                     ("X-Content-Type-Options", "nosniff"), ("Cross-Origin-Resource-Policy", "same-origin"),
                     ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; font-src 'self'; "
                      "connect-src 'self'; media-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def watch(server):
    end = 0
    while DIR.is_dir() and (DIR / "events").exists():
        s = state()["end"]
        end = end or (time.time() + 600 if s else 0)
        if end and time.time() > end:
            if s == "done":
                shutil.rmtree(DIR, ignore_errors=True)
            break
        time.sleep(0.5)
    server.shutdown()


if __name__ == "__main__":
    http.server.ThreadingHTTPServer.allow_reuse_address = os.name != "nt"
    try:
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    except OSError:          # held by something else: any free one, for these few minutes
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    HOST = "127.0.0.1:%d" % srv.server_port
    (DIR / "url.new").write_text("http://%s/%s/" % (HOST, KEY))
    os.replace(DIR / "url.new", DIR / "url")
    threading.Thread(target=watch, args=(srv,), daemon=True).start()
    srv.serve_forever(0.3)
