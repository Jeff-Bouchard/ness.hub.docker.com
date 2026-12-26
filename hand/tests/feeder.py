"""The entropy feeder, many cycles in a row, while others read its status all the time (as the console and `status` do).
feeder.py <privatenesstools with the hub's patch> [seconds]"""
import http.server, json, os, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = os.path.join(HERE, "..", "..", "pyuheprng-privatenesstools", "entropy-feed.py")
tools, seconds = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 45


class Core(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        a = b'{"result": 828565, "error": null}'
        self.send_response(200); self.send_header("Content-Length", str(len(a))); self.end_headers(); self.wfile.write(a)

    def log_message(self, *a):
        pass


core = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Core)
threading.Thread(target=core.serve_forever, daemon=True).start()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    log = open(os.path.join(d, "log"), "w+", encoding="utf-8", errors="replace")
    p = subprocess.Popen([sys.executable, FEED], stdout=log, stderr=subprocess.STDOUT, env={
        **os.environ, "PRIVATENESSTOOLS_DIR": tools, "ENTROPY_STATUS_DIR": d, "EMERCOIN_HOST": "127.0.0.1", "EMERCOIN_PORT": str(core.server_port),
        "EMERCOIN_RPC_USER": "reader", "EMERCOIN_RPC_PASS": "none", "ENTROPY_SINK": "none" if os.name == "nt" else os.devnull, "ENTROPY_INTERVAL": "0"})
    end, reads, bad, last = time.time() + seconds, 0, [], {}
    while time.time() < end and p.poll() is None:
        try:
            with open(os.path.join(d, "status.json"), encoding="utf-8") as f:
                last = json.load(f)
            reads += 1
            if last.get("error"):
                bad.append(last["error"])
        except (FileNotFoundError, PermissionError):
            pass
        time.sleep(0.002)
    alive = p.poll() is None
    if alive:
        p.terminate(); p.wait(10)
    log.seek(0); text = log.read(); log.close()
ok = alive and not bad and "failed" not in text and last.get("cycle", 0) > 20 and last["verdict"]["level"] == "seed-bound"
print("  %s the entropy feeder: %s cycles, status read %d times, %s" % ("ok  " if ok else "FAIL", last.get("cycle", 0), reads, "still running" if alive else "ended with %s" % p.returncode))
if not ok:
    print(text[-3000:])
sys.exit(not ok)
