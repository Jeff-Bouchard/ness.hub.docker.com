"""The kill switch. Clear text in our own store stops the service.

What it does the moment it finds any: erases it, writes the stop file, answers every request with 503,
takes no mail and no calls. It stays stopped over restarts, until a person on this machine runs

    python killswitch.py reset

Looked at: before the service opens, after that every CLEANUP_INTERVAL seconds, and once more at every
write (guard()). If the look itself fails three times in a row, that counts as clear text too.

What a stranger sends in clear is refused on arrival and never stored, so it cannot stop the service.
The stop file says where and when, never what.
"""
import json
import os
import re
import shutil
import sqlite3
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

import sealed
from config import BURN_STORAGE_DIR, DB_PATH, STORAGE_DIR

STOP_FILE = Path(os.environ.get("NESS_STOP_FILE") or (str(DB_PATH) + ".STOPPED"))
BURN_NAME = re.compile(r"f\d{1,4}")
STORE_NAME = re.compile(r"o\d{1,4}\.ness")
_lock = threading.Lock()
_stopped = False
_failed = 0
_seen: dict = {}


class ClearText(RuntimeError):
    """Raised instead of writing something unsealed."""


def stopped() -> bool:
    return _stopped or STOP_FILE.exists()


def info() -> dict:
    try:
        return json.loads(STOP_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def stop(where) -> None:
    """Stop now. `where` names places, never content."""
    global _stopped
    with _lock:
        _stopped = True
        found = sorted(set(where))
        print("\n  ### STOPPED: clear text found in " + ", ".join(found) +
              ". It has been erased. Nothing is served until: python killswitch.py reset\n", flush=True)
        if STOP_FILE.exists():
            return
        try:
            tmp = STOP_FILE.with_name(STOP_FILE.name + ".tmp")
            tmp.write_text(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                       "where": found}), "utf-8")
            os.replace(tmp, STOP_FILE)
        except OSError as exc:                       # still stopped, as long as this process lives
            print(f"  ### the stop file could not be written: {exc}", flush=True)


def guard(value, where: str, kind: str | None = None):
    """The last thing before a write. Unsealed here means our own code is wrong: stop."""
    if not sealed.is_sealed(value, kind):
        stop([where])
        raise ClearText(where)
    return value


# ── the look ─────────────────────────────────────────────────────────────

def _columns(conn, table):
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _names(files_json, pattern) -> bool:
    try:
        files = json.loads(files_json or "[]")
        return all(pattern.fullmatch(str(f.get("filename"))) and not f.get("content_type") for f in files)
    except (ValueError, AttributeError, TypeError):
        return False


def _names_sealed(enc_meta) -> bool:
    try:
        names = json.loads(enc_meta or "{}").get("names")
        return names is None or sealed.is_sealed(names, "ns1")
    except (ValueError, AttributeError):
        return False


def signal_ok(kind, payload) -> bool:
    """A call signal: the end notice, a one-time public key with its signature, or sealed."""
    if not isinstance(payload, dict):
        return False
    if kind == "ended":
        return set(payload) <= {"state", "reason"}
    if kind == "key":
        msg = payload.get("message")
        return (set(payload) == {"message", "signature"} and isinstance(msg, dict)
                and set(msg) == {"v", "call_id", "from", "to", "type", "data"} and isinstance(msg["data"], dict)
                and set(msg["data"]) == {"key"} and sealed.mail_key_ok(msg["data"]["key"]))
    return set(payload) == {"sealed"} and sealed.is_sealed(payload["sealed"], "ns1")


def _signal_row_ok(kind, payload_json) -> bool:
    try:
        return signal_ok(kind, json.loads(payload_json))
    except ValueError:
        return False


def look(conn, *, erase: bool = True) -> list:
    """Every place that holds something a person wrote. Returns where clear text is, and erases it."""
    found = []
    old = "COALESCE({0},'')<>''"

    def rows(table, wrong, where):
        ids = [r[0] for r in wrong]
        if ids:
            found.append(where)
            if erase:
                conn.executemany(f"DELETE FROM {table} WHERE rowid=?", [(i,) for i in ids])

    cols = _columns(conn, "messages")
    if cols:
        clear = " OR ".join(old.format(c) for c in ("sender", "recipient", "subject", "body", "body_html", "raw_email")
                            if c in cols)
        rows("messages", conn.execute(
            f"SELECT rowid FROM messages WHERE {clear} OR COALESCE(attachments_json,'[]')<>'[]'").fetchall(), "mail")
        if "sealed" in cols:
            rows("messages", [r for r in conn.execute("SELECT rowid,sealed FROM messages")
                              if not sealed.is_sealed(r[1], "nm1")], "mail")
    if _columns(conn, "invoices"):
        rows("invoices", [r for r in conn.execute("SELECT rowid,title,description FROM invoices")
                          if r[2] or (r[1] and not sealed.is_sealed(r[1], "ns1"))], "payment notes")
    cols = _columns(conn, "burn_drops")
    if "enc_meta" in cols:
        wrong = [r for r in conn.execute("SELECT rowid,public_token,files_json,enc_meta FROM burn_drops")
                 if not _names(r[2], BURN_NAME) or not _names_sealed(r[3])]
        rows("burn_drops", wrong, "drop names")
        for r in wrong if erase else ():
            shutil.rmtree(Path(BURN_STORAGE_DIR) / os.path.basename(str(r[1])), ignore_errors=True)
    if _columns(conn, "storage_objects"):
        wrong = [r for r in conn.execute("SELECT rowid,public_token,files_json,label FROM storage_objects")
                 if not _names(r[2], STORE_NAME) or (r[3] and not sealed.is_sealed(r[3], "ns1"))]
        rows("storage_objects", wrong, "storage names")
        for r in wrong if erase else ():
            shutil.rmtree(Path(STORAGE_DIR) / os.path.basename(str(r[1])), ignore_errors=True)
    if _columns(conn, "voip_signals"):
        rows("voip_signals", [r for r in conn.execute("SELECT rowid,signal_type,payload_json FROM voip_signals")
                              if not _signal_row_ok(r[1], r[2])], "call setup")
    if erase:
        conn.commit()

    here = {}
    for base, where in ((BURN_STORAGE_DIR, "drop files"), (STORAGE_DIR, "storage files")):
        for path in Path(base).glob("*/*"):
            try:
                st = path.stat()
                key = (st.st_ino, st.st_size, st.st_mtime_ns)
                ok = _seen.get(str(path)) == key or not path.is_file() or sealed.file_is_sealed(path)
            except FileNotFoundError:                # burned while we looked
                continue
            if ok:
                here[str(path)] = key
                continue
            found.append(where)
            if erase:
                with open(path, "r+b") as fh:        # overwrite, then unlink
                    fh.write(os.urandom(min(st.st_size, 1 << 26)))
                    os.fsync(fh.fileno())
                path.unlink()
    _seen.clear()
    _seen.update(here)
    return found


def _self_test() -> bool:
    """A detector that can't see is worse than none."""
    return (sealed.looks_clear(b"This is clear text, and it has to be seen as such.")
            and not sealed.looks_clear(bytes.fromhex(
                "9b1f8ee04c7dd3a26a05f1c8b7e2903d5efc41a80276bd9917d4e36fca8b50e1"
                "7c29f4b3860da5de92f7016be8c35ab4"))
            and not sealed.is_sealed("ns1." + sealed.b64u(b"clear text dressed up as if it had been sealed")))


def check() -> bool:
    """One full look. Returns True when the service may go on."""
    global _failed
    conn = None
    try:
        if not _self_test():
            raise RuntimeError("the detector failed its own test")
        conn = sqlite3.connect(DB_PATH, timeout=10)
        conn.execute("PRAGMA secure_delete=ON")
        found = look(conn)
        _failed = 0
    except Exception as exc:
        _failed += 1
        print(f"[KILL SWITCH] could not look ({_failed} of 3): {exc}", flush=True)
        found = ["a check that failed three times"] if _failed >= 3 else []
    finally:
        if conn is not None:
            conn.close()
    if found:
        stop(found)
    return not stopped()


# ── once, at the update that brought sealing ─────────────────────────────

def seal_upgrade() -> None:
    """Older versions kept some things in clear. They go, once, before the first look:
    mail that was stored readable is deleted; files stay, their readable names do not."""
    conn = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    try:
        conn.execute("PRAGMA secure_delete=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0] >= 2:
            return
        conn.execute("BEGIN IMMEDIATE")
        cols = _columns(conn, "messages")
        if "sealed" in cols:
            conn.execute("DELETE FROM messages WHERE COALESCE(sealed,'')=''")
        if _columns(conn, "invoices"):
            conn.execute("UPDATE invoices SET title='',description='' WHERE title NOT LIKE 'ns1.%'")
        if "enc_meta" in _columns(conn, "burn_drops"):
            for rowid, token, files_json, enc_meta in conn.execute(
                    "SELECT rowid,public_token,files_json,enc_meta FROM burn_drops").fetchall():
                folder = Path(BURN_STORAGE_DIR) / os.path.basename(str(token))
                if not enc_meta:                     # from before drops were encrypted at all
                    shutil.rmtree(folder, ignore_errors=True)
                    conn.execute("DELETE FROM burn_drops WHERE rowid=?", (rowid,))
                    continue
                conn.execute("UPDATE burn_drops SET files_json=? WHERE rowid=?",
                             (_rename(folder, files_json, "f{}"), rowid))
        if _columns(conn, "storage_objects"):
            for rowid, token, files_json, backend in conn.execute(
                    "SELECT rowid,public_token,files_json,backend FROM storage_objects").fetchall():
                folder = Path(STORAGE_DIR) / os.path.basename(str(token))
                conn.execute("UPDATE storage_objects SET files_json=?,label=NULL WHERE rowid=?",
                             (_rename(folder, files_json, "o{}.ness", unwrap=(backend or "local") == "local"), rowid))
        if _columns(conn, "voip_signals"):
            conn.execute("DELETE FROM voip_signals")
        conn.execute("COMMIT")
        conn.execute("VACUUM")
        conn.execute("PRAGMA user_version=2")
    finally:
        conn.close()


def _rename(folder: Path, files_json, pattern: str, unwrap: bool = False) -> str:
    out = []
    for i, f in enumerate(json.loads(files_json or "[]")):
        old, name = str(f.get("ref") or f.get("filename") or ""), pattern.format(i)
        src, size = folder / os.path.basename(old), f.get("size")
        if src.is_file():
            if unwrap:
                size = _unwrap(src) or size
            if src.name != name:
                os.replace(src, folder / name)
        ref = old if f.get("cid") else name          # a file in IPFS keeps its address
        out.append({"filename": name, "size": size, **({"ref": ref, "cid": f.get("cid")} if unwrap or f.get("cid") else {})})
    return json.dumps(out)


def _unwrap(path: Path):
    """An old storage file is JSON with the name in clear around the ciphertext: keep the ciphertext."""
    import base64
    try:
        enc = json.loads(path.read_bytes())["enc"]
        data = base64.b64decode(enc["iv"]) + base64.b64decode(enc["ct"])
    except (ValueError, KeyError, TypeError):
        return None
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return len(data)


def _cli(argv) -> int:
    what = argv[1] if len(argv) > 1 else "status"
    if what == "status":
        print(json.dumps({"stopped": stopped(), **info()}, indent=1))
        return 1 if stopped() else 0
    if what in ("check", "reset"):
        conn = sqlite3.connect(DB_PATH, timeout=10)
        try:
            conn.execute("PRAGMA secure_delete=ON")
            found = look(conn, erase=what == "reset")
        finally:
            conn.close()
        print("clear text in: " + ", ".join(sorted(set(found))) if found else "no clear text found")
        if what == "check":
            return 1 if found else 0
        STOP_FILE.unlink(missing_ok=True)
        print("the stop is lifted. Restart the service to open it again")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv))
