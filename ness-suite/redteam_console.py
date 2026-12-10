"""
NESS Console — Red Team tab backend.

Runs the suite's own red-team engine (redteam/engine/run.py) from the console,
as a plain Python subprocess of this suite. No Docker, no bash, no curl, so it
works the same under start.sh or a service.

POST /api/console/redteam/run     {"mode": "scratch"|"live", "aggressive": bool}
POST /api/console/redteam/stop
GET  /api/console/redteam/status  ?since=N  -> state, new output lines, summary
GET  /console/redteam/report      ?t=TOKEN  -> the engine's full HTML report

Modes
  scratch  boots a second, real copy of this suite (app.py) on a free loopback
           port with a throwaway database and data dirs, attacks it, kills it.
           Your real database and files are never touched. Default.
  live     attacks THIS running suite. The DoS and rate-limit probes will spend
           this machine's own rate-limit budget for a few minutes.

Same gate as Start/Stop: loopback client, loopback Host, same Origin and the
page token. CONSOLE_REDTEAM=0 hides the tab's controls.
"""
from __future__ import annotations

import collections
import hmac
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from config import BASE_DIR

ENGINE = BASE_DIR / "redteam" / "engine" / "run.py"
OUT_DIR = Path(os.environ.get("REDTEAM_OUT_DIR") or str(BASE_DIR / "redteam" / "out"))
_WIN = sys.platform.startswith("win")
_NOWIN = 0x08000000 if _WIN else 0

_lock = threading.Lock()
_lines = collections.deque(maxlen=2000)
_seq = [0]
_run = {"state": "idle", "mode": None, "aggressive": False, "started": None,
        "ended": None, "rc": None, "error": None, "procs": [], "cancel": False}


def available():
    return ENGINE.is_file()


def enabled():
    v = (os.environ.get("CONSOLE_REDTEAM") or "1").strip().lower()
    return v not in ("0", "false", "no", "off")


def _say(text):
    with _lock:
        for line in str(text).rstrip("\n").split("\n"):
            _seq[0] += 1
            _lines.append((_seq[0], time.time(), line))


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _alive(url, timeout=1.5):
    try:
        with urllib.request.urlopen(url + "/api/status", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _kill(p):
    if p is None or p.poll() is not None:
        return
    try:
        p.terminate()
        p.wait(timeout=5)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


def _summary():
    try:
        data = json.loads((OUT_DIR / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4, "pass": 5}
    findings = sorted(data.get("findings", []), key=lambda f: order.get(f.get("severity"), 9))
    return {"score": data.get("score"), "grade": data.get("grade"), "counts": data.get("counts", {}),
            "generated": data.get("generated"), "duration_sec": data.get("duration_sec"),
            "target": data.get("target"), "aggressive": (data.get("meta") or {}).get("aggressive"),
            "findings": [{k: f.get(k) for k in ("probe", "ident", "title", "severity", "detail", "evidence", "remediation", "cwe", "owasp")}
                         for f in findings]}


def _worker(mode, aggressive, live_port):
    scratch, server, log = None, None, None
    try:
        if mode == "scratch":
            scratch = tempfile.mkdtemp(prefix="ness_rt_")
            for d in ("burn", "storage"):
                os.makedirs(os.path.join(scratch, d), exist_ok=True)
            port = _free_port()
            env = dict(os.environ)
            env.update({
                "DB_PATH": os.path.join(scratch, "rt.db"),
                "BURN_STORAGE_DIR": os.path.join(scratch, "burn"),
                "STORAGE_DIR": os.path.join(scratch, "storage"),
                "CONSOLE_STATE_PATH": os.path.join(scratch, "console_state.json"),
                "HTTP_HOST": "127.0.0.1", "HTTP_PORT": str(port),
                "SMTP_HOST": "127.0.0.1", "SMTP_PORT": str(_free_port()),
                "SMTP_FALLBACK_PORT": str(_free_port()),
                "MAIL_DOMAIN": "redteam.local",
                "NCH_XPUB_ENABLED": "1", "NCH_XPUB_WALLET_ID": "redteam-scratch",
                "NCH_ACCOUNT_XPUB": "", "EMERCOIN_RPC_PASS": "",
                "CONSOLE_CONTROL": "0", "CONSOLE_PUBLIC_PROBES": "0", "CONSOLE_REDTEAM": "0",
                "FLASK_DEBUG": "0", "PYTHONUNBUFFERED": "1",
            })
            target = f"http://127.0.0.1:{port}"
            _say(f"[redteam] booting a clean copy of this suite on {target} (throwaway DB in {scratch})")
            log = open(os.path.join(scratch, "server.log"), "wb")
            server = subprocess.Popen([sys.executable, "app.py"], cwd=str(BASE_DIR), env=env,
                                      stdout=log, stderr=subprocess.STDOUT, creationflags=_NOWIN)
            _run["procs"].append(server)
            for _ in range(80):
                if _run["cancel"] or server.poll() is not None or _alive(target, 0.5):
                    break
                time.sleep(0.25)
            if _run["cancel"]:
                raise RuntimeError("stopped")
            if not _alive(target):
                log.flush()
                try:
                    tail = Path(scratch, "server.log").read_text(errors="replace").splitlines()[-15:]
                except OSError:
                    tail = []
                _say("[redteam] the scratch suite did not come up — last server lines:")
                for line in tail:
                    _say("  " + line)
                raise RuntimeError("scratch suite did not start")
        else:
            target = f"http://127.0.0.1:{live_port}"
            _say(f"[redteam] attacking THIS suite at {target} — rate limits on 127.0.0.1 will be spent")

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        for name in ("report.json", "report.html"):
            try:
                (OUT_DIR / name).unlink()
            except OSError:
                pass
        cmd = [sys.executable, "-u", str(ENGINE), "--target", target, "--out", str(OUT_DIR), "--no-color"]
        if aggressive:
            cmd.append("--aggressive")
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        eng = subprocess.Popen(cmd, cwd=str(ENGINE.parent), env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, creationflags=_NOWIN)
        _run["procs"].append(eng)
        for raw in eng.stdout:
            _say(raw.decode("utf-8", "replace"))
        eng.wait()
        _run["rc"] = eng.returncode
        if _run["cancel"]:
            raise RuntimeError("stopped")
        # run.py: 0 clean, 1 critical/high present, 2 target not live
        _run["state"] = "done" if eng.returncode in (0, 1) else "failed"
        if eng.returncode == 2:
            _run["error"] = "target did not answer"
    except Exception as exc:
        _run["state"] = "stopped" if _run["cancel"] else "failed"
        _run["error"] = str(exc)
        _say(f"[redteam] {_run['state']}: {exc}")
    finally:
        for p in _run["procs"]:
            _kill(p)
        _run["procs"] = []
        if log:
            log.close()
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)
            _say("[redteam] scratch suite stopped and its data removed")
        _run["ended"] = time.time()


def register(app, deps, gate, token):
    """gate(request, write) -> None if allowed, else a (response, status) tuple."""
    jsonify, request = deps["jsonify"], deps["request"]
    rate_ok, rate_key = deps["_rate_ok"], deps["_rate_key"]

    def _nostore(resp):
        resp.headers["Cache-Control"] = "no-store, private, max-age=0"
        return resp

    @app.route("/api/console/redteam/run", methods=["POST"])
    def redteam_run():
        bad = gate(request, True)
        if bad:
            return bad
        if not available():
            return jsonify({"ok": False, "message": "redteam/engine/run.py — not found"}), 404
        if not rate_ok(rate_key("console_redteam"), limit=6, window=60):
            return jsonify({"error": "rate_limited"}), 429
        body = request.get_json(silent=True) or {}
        mode = "live" if body.get("mode") == "live" else "scratch"
        aggressive = bool(body.get("aggressive"))
        with _lock:
            if _run["state"] == "running":
                return jsonify({"ok": False, "message": "a run is already in progress"}), 409
            _lines.clear()
            _run.update(state="running", mode=mode, aggressive=aggressive, started=time.time(),
                        ended=None, rc=None, error=None, procs=[], cancel=False)
        threading.Thread(target=_worker, args=(mode, aggressive, deps.get("http_port") or 46601),
                         daemon=True).start()
        return _nostore(jsonify({"ok": True, "mode": mode, "aggressive": aggressive}))

    @app.route("/api/console/redteam/stop", methods=["POST"])
    def redteam_stop():
        bad = gate(request, True)
        if bad:
            return bad
        if _run["state"] != "running":
            return jsonify({"ok": False, "message": "nothing running"}), 409
        _run["cancel"] = True
        for p in list(_run["procs"]):
            _kill(p)
        return _nostore(jsonify({"ok": True}))

    @app.route("/api/console/redteam/status", methods=["GET"])
    def redteam_status():
        bad = gate(request, False)
        if bad:
            return bad
        try:
            since = int(request.args.get("since", "0"))
        except ValueError:
            since = 0
        with _lock:
            lines = [{"n": n, "t": int(t), "s": s} for n, t, s in _lines if n > since]
            last = _seq[0]
        st = {k: _run[k] for k in ("state", "mode", "aggressive", "started", "ended", "rc", "error")}
        st["now"] = time.time()
        return _nostore(jsonify({"available": available(), "run": st, "lines": lines, "last": last,
                                 "summary": None if st["state"] == "running" else _summary()}))

    @app.route("/console/redteam/report", methods=["GET"])
    def redteam_report():
        bad = gate(request, False, token_from_query=True)
        if bad:
            return bad
        path = OUT_DIR / "report.html"
        if not path.is_file():
            return ("<!doctype html><meta charset=utf-8><p style='font-family:sans-serif'>"
                    "No red-team report yet — run one from the console.</p>", 404)
        return path.read_text(encoding="utf-8"), 200, {
            "Content-Type": "text/html; charset=utf-8",
            "Cache-Control": "no-store, private, max-age=0"}
