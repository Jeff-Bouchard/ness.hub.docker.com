"""What must never leave a person's device, and what must not stay on the server.

Real app, real SQLite file, real Chromium. No outside host is contacted.
"""
from __future__ import annotations

import base64
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import sqlite3
import socket
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import sealed

OWN = ("app", "config", "burn", "invoice", "storage", "wormhole", "ssh", "voip", "notifications",
       "payment_intents", "payment_security", "console", "nch_xpub", "killswitch")
PASS = "correct horse battery staple 42"


def iso(**ago):
    return (datetime.now(timezone.utc) - timedelta(**ago)).isoformat()


@pytest.fixture(scope="module")
def suite(tmp_path_factory):
    root = tmp_path_factory.mktemp("suite")
    env = {"DB_PATH": str(root / "ness.sqlite"), "BURN_STORAGE_DIR": str(root / "burn"),
           "STORAGE_DIR": str(root / "storage"), "STORAGE_BACKEND": "local"}
    old_env = dict(os.environ)
    for name in list(os.environ):
        if name.startswith("NESS_VOIP_"):
            del os.environ[name]
    os.environ.update(env)
    # a database whose free pages still hold text
    db = sqlite3.connect(env["DB_PATH"])
    db.execute("PRAGMA secure_delete=OFF")
    db.execute("CREATE TABLE before_upgrade(t TEXT)")
    db.executemany("INSERT INTO before_upgrade VALUES (?)", [("OLD-DELETED-TEXT" * 20,)] * 50)
    db.commit()
    db.execute("DELETE FROM before_upgrade")
    db.commit()
    db.close()
    assert b"OLD-DELETED-TEXT" in Path(env["DB_PATH"]).read_bytes()
    saved = {n: sys.modules.pop(n) for n in OWN if n in sys.modules}
    module = importlib.import_module("app")
    module.burn_product.BURN_TIERS["free"]["password"] = True   # a passphrase without a payment
    yield module
    for n in OWN:
        sys.modules.pop(n, None)
    sys.modules.update(saved)
    os.environ.clear()
    os.environ.update(old_env)


def on_disk(suite, text):
    path = Path(suite.DB_PATH)
    return any(text.encode() in p.read_bytes() for p in path.parent.glob(path.name + "*"))


def clean_up(suite, monkeypatch):
    class Stop(Exception):
        pass

    def stop(_seconds):
        raise Stop
    monkeypatch.setattr(suite.time, "sleep", stop)
    with pytest.raises(Stop):
        suite.cleanup_expired()
    monkeypatch.undo()


def rows(suite, sql, *args):
    db = sqlite3.connect(suite.DB_PATH)
    try:
        out = db.execute(sql, args).fetchall()
        db.commit()
        return out
    finally:
        db.close()


# ---------------------------------------------------------------- mail

def test_text_deleted_before_the_upgrade_is_wiped_at_start(suite):
    assert not on_disk(suite, "OLD-DELETED-TEXT")


def test_an_expired_mailbox_takes_its_messages_along(suite, monkeypatch):
    db = suite._open_db()
    ids = {}
    for name, expires in (("gone", iso(minutes=1)), ("live", iso(minutes=-60))):
        ids[name] = db.execute(
            "INSERT INTO mailboxes(public_token,address,plan,created_at,expires_at,max_messages) VALUES(?,?,?,?,?,9)",
            (name, name + "@x", "free", iso(hours=1), expires)).lastrowid
    mail = {name: "nm1." + sealed.b64u(b"\4" + os.urandom(1500)) for name in ("gone", "live", "orphan")}
    put = "INSERT INTO messages(mailbox_id,received_at,sealed_head,sealed) VALUES(?,'',?,?)"
    for name in ids:
        db.execute(put, (ids[name], mail[name], mail[name]))
    db.execute("INSERT INTO subscriptions(mailbox_id,plan,amount_nch,transaction_hash,activated_at,expires_at) "
               "VALUES(?,?,?,?,?,?)", (ids["gone"], "flash", 1, "tx-used-once", iso(), iso()))
    db.commit()
    # a message without a mailbox
    db.execute("PRAGMA foreign_keys=OFF")
    db.execute(put, (999999, mail["orphan"], mail["orphan"]))
    db.commit()
    db.close()
    clean_up(suite, monkeypatch)
    assert rows(suite, "SELECT mailbox_id FROM messages") == [(ids["live"],)]
    assert not on_disk(suite, mail["gone"][:200]) and not on_disk(suite, mail["orphan"][:200])
    assert on_disk(suite, mail["live"][:200])
    # what stops a transaction from paying twice stays: its hash, and nothing else about it
    assert rows(suite, "SELECT * FROM subscriptions") == []
    assert rows(suite, "SELECT product,used_at,amount_nch,intent_id FROM used_transactions "
                       "WHERE tx_hash='tx-used-once'") == [("", "", None, None)]


# ---------------------------------------------------------------- calls

def test_finished_calls_are_forgotten(suite, monkeypatch):
    db = suite._open_db()
    for w in ("caller-wallet", "callee-wallet"):
        db.execute("INSERT INTO voip_identities(wallet_id,public_jwk,fingerprint,created_at,last_seen) VALUES(?,?,?,?,?)",
                   (w, "{}", w, iso(), iso()))

    def call(cid, state, connected, ended):
        db.execute("INSERT INTO voip_calls(call_id,caller_id,callee_id,state,created_at,ringing_until,connected_at,ended_at)"
                   " VALUES(?,?,?,?,?,?,?,?)", (cid, "caller-wallet", "callee-wallet", state, iso(days=3),
                                               iso(minutes=-5), connected, ended))
        db.execute("INSERT INTO voip_call_events(call_id,actor_id,event_type,created_at) VALUES(?,?,?,?)",
                   (cid, "caller-wallet", "x", 1.0))
        db.execute("INSERT INTO voip_push_outbox(event_id,call_id,recipient_id,payload_json,expires_at,next_attempt_at,"
                   "created_at,state) VALUES(?,?,?,?,?,?,?,'sent')", ("ev-" + cid, cid, "callee-wallet", "{}", 1, 1, time.time()))
    call("answered-old", "ended", iso(hours=3), iso(minutes=3))
    call("answered-new", "ended", iso(hours=3), iso(minutes=1))
    call("missed-old", "missed", None, iso(minutes=3))
    call("missed-new", "missed", None, iso(minutes=1))
    call("no-end-time", "failed", None, None)
    call("ringing-now", "ringing", None, None)
    db.commit()
    db.execute("PRAGMA foreign_keys=OFF")     # receipts need a paired device; only the rows matter here
    for cid in ("answered-old", "answered-new"):
        db.execute("INSERT INTO voip_native_receipts(receipt_id,challenge_id,wallet_id,device_id,receipt_type,object_id,"
                   "device_timestamp,received_at,signature_hash) VALUES(?,?,?,?,?,?,?,?,?)",
                   (cid, cid, "callee-wallet", "d", "t", "ev-" + cid, 1, 1, "h"))
    db.commit()
    with pytest.raises(sqlite3.IntegrityError):    # while its call exists, a receipt cannot be removed
        db.execute("DELETE FROM voip_native_receipts WHERE receipt_id='answered-new'")
    db.rollback()
    db.close()
    clean_up(suite, monkeypatch)
    assert {r[0] for r in rows(suite, "SELECT call_id FROM voip_calls")} == {"answered-new", "missed-new", "ringing-now"}
    for table, column in (("voip_call_events", "call_id"), ("voip_push_outbox", "call_id"),
                          ("voip_native_receipts", "receipt_id")):
        assert not rows(suite, f"SELECT 1 FROM {table} WHERE {column} IN ('answered-old','missed-old','no-end-time')"), table
    for cid in ("answered-old", "missed-old", "no-end-time"):
        assert not on_disk(suite, cid), cid


@pytest.mark.parametrize("env,policy,available", [
    ({}, "all", True),                                                   # asked before every call
    ({"NESS_VOIP_ICE_TRANSPORT_POLICY": "relay"}, "relay", False),
    ({"NESS_VOIP_ICE_TRANSPORT_POLICY": "typo"}, "relay", False),
    ({"NESS_VOIP_ICE_TRANSPORT_POLICY": "all"}, "all", True),
    ({"NESS_VOIP_TURN_URLS": "turn:127.0.0.1:1", "NESS_VOIP_TURN_SECRET": "s"}, "relay", True),
])
def test_an_own_relay_is_used_alone_and_direct_calls_get_the_core_list(suite, monkeypatch, env, policy, available):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(suite.voip_product.stun, "urls", lambda: ["stun:from.core.list:3478"])
    config = suite.app.test_client().get("/api/voip/config").get_json()
    assert (config["ice_transport_policy"], config["calls_available"]) == (policy, available)
    urls = [u for s in suite.voip_product._ice_servers("w") for u in s["urls"]]
    assert [u for u in urls if u.startswith("stun")] == (["stun:from.core.list:3478"] if policy == "all" else [])


def test_stun_servers_are_the_core_list_without_google_and_only_ones_that_answer(monkeypatch):
    import stun
    every = stun.servers()
    assert len(every) == len(set(every)) == 569 and not [h for h, _ in every if "google" in h]

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]

    def serve():
        while True:
            try:
                ask, peer = sock.recvfrom(1500)
            except OSError:
                return
            sock.sendto(b"\x01\x01\x00\x00" + ask[4:20], peer)
    threading.Thread(target=serve, daemon=True).start()
    silent = [("127.0.0.1", 1), ("127.0.0.1", 2), ("name.invalid", 3478)]
    monkeypatch.setattr(stun, "servers", lambda: [("127.0.0.1", port), *silent])
    monkeypatch.setattr(stun, "_drawn", (0.0, []))
    assert stun.urls() == [f"stun:127.0.0.1:{port}"]
    monkeypatch.setattr(stun, "servers", lambda: silent)
    assert stun.urls() == [f"stun:127.0.0.1:{port}"]          # kept for an hour
    monkeypatch.setattr(stun, "_drawn", (0.0, []))
    assert len(stun.urls()) == 3                                # none answers here: untested ones
    sock.close()


def test_no_shipped_file_names_a_strangers_stun_server():
    for path in [ROOT / "voip.py", ROOT / ".env.example", ROOT / "static/js/voip.js", ROOT / "docs/NESS_VOICE.md", ROOT / "stun.py",
                 ROOT / "stun-emercoin.txt"]:
        assert not re.search(r"stun[\w.:]*google", path.read_text(encoding="utf-8")), path
    native = next((ROOT / "native/android").rglob("NativeWebRtcCallSession.java")).read_text(encoding="utf-8")
    assert "IceTransportsType.RELAY" in native and "IceTransportsType.ALL" not in native


# ---------------------------------------------------------------- Burn

def test_the_server_refuses_a_raw_passphrase_or_a_weak_wrap_for_a_new_drop(suite):
    def create(password, **wrap):
        meta = {"v": 1, "alg": "AES-GCM-256", "wrap": {"mode": "passphrase", "access": "na1", "salt": "AAAA",
                                                        "iters": 600000, "iv": "AA", "ct": "AA", **wrap}}
        return suite.app.test_client().post("/api/burn/create", data={
            "plan": "free", "files": (io.BytesIO(os.urandom(40)), "f.bin"), "enc_meta": json.dumps(meta),
            "password": password}, environ_overrides={"REMOTE_ADDR": f"198.51.100.{next(ip)}"}).status_code
    ip = iter(range(1, 200))
    value = "na1." + "A" * 43
    assert create(value) == 200
    assert create(PASS) == 400
    assert create("na1.short") == 400
    assert create(value, iters=120000) == 400
    assert create(value, access=None) == 400


@pytest.fixture(scope="module")
def page(suite):
    playwright_api = pytest.importorskip("playwright.sync_api")
    chromium = shutil.which("chromium") or shutil.which("chromium-browser")
    if not chromium:
        pytest.skip("Chromium executable is unavailable")
    from werkzeug.serving import make_server
    sent = []

    def recording(environ, start_response):       # everything the server is given, bodies included
        body = environ["wsgi.input"].read(int(environ.get("CONTENT_LENGTH") or 0))
        sent.append((environ["PATH_INFO"], environ.get("QUERY_STRING", "").encode() + b"|" + body))
        return suite.app.wsgi_app({**environ, "wsgi.input": io.BytesIO(body)}, start_response)
    server = make_server("127.0.0.1", 0, recording, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with playwright_api.sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chromium, args=["--no-sandbox"])
        page = browser.new_page(bypass_csp=True)      # the test itself evaluates strings
        page.base = f"http://127.0.0.1:{server.server_port}"
        page.sent = sent
        yield page
        browser.close()
    server.shutdown()


def fresh_burn(page, path="/burn"):
    page.goto(page.base + path)
    page.wait_for_function("typeof burnE2E_buildEnvelope === 'function' && typeof TIERS === 'object' && !!TIERS.free")
    page.sent.clear()


PUBLISH = """async (pass) => {
  selectedPlanId = 'free'; planLocked = true;
  const env = await burnE2E_buildEnvelope([new File(['the plain content'], 'a.txt', {type: 'text/plain'})], pass);
  const fd = new FormData();
  fd.append('plan', 'free'); env.files.forEach(f => fd.append('files', f));
  fd.append('password', env.access); fd.append('enc_meta', JSON.stringify(env.encMeta));
  const r = await fetch('/api/burn/create', {method: 'POST', body: fd, headers: ajaxHeaders()});
  return {status: r.status, body: await r.json(), access: env.access, meta: env.encMeta};
}"""


def test_the_passphrase_never_leaves_the_browser(suite, page):
    fresh_burn(page)
    made = page.evaluate(PUBLISH, PASS)
    assert made["status"] == 200, made
    token = made["body"]["token"]
    wrap = made["meta"]["wrap"]
    # The value the server gets is not the wrapping key, and differs per drop.
    key = hashlib.pbkdf2_hmac("sha256", PASS.encode(), base64.b64decode(wrap["salt"]), wrap["iters"])
    got = base64.urlsafe_b64decode(made["access"][4:] + "=")
    assert wrap["iters"] >= 600000 and got != key
    assert got == hashlib.pbkdf2_hmac("sha256", PASS.encode(), b"ness-burn-access-v1|" + wrap["salt"].encode(), 600000)

    # A visitor opens the link through the real page: first a wrong passphrase, then the right one.
    page.goto(f"{page.base}/burn/d/{token}")
    page.wait_for_selector("#dl-password", state="visible")
    page.fill("#dl-password", "wrong " + PASS)
    with page.expect_response("**/unlock") as answer:
        page.click("#btn-dl-unlock")
    assert answer.value.status == 403
    page.wait_for_function("!document.querySelector('#btn-dl-unlock').disabled")
    page.fill("#dl-password", PASS)
    with page.expect_response("**/claim-device") as claim:
        with page.expect_response("**/unlock") as answer:
            page.click("#btn-dl-unlock")
    assert answer.value.status == 200 and claim.value.status != 403
    page.wait_for_function("!!__burnContentKey")
    page.wait_for_selector("#dl-files li")
    sent = b"".join(url.encode() + body for url, body in page.sent)
    assert b"/unlock" in sent and b"/api/burn/create" in sent and sent.count(made["access"].encode()) >= 2
    for form in (PASS, PASS.replace(" ", "+"), PASS.replace(" ", "%20"), base64.b64encode(PASS.encode()).decode()):
        assert form.encode() not in sent
    assert base64.b64encode(key).rstrip(b"=") not in sent


def test_the_publish_button_sends_the_derived_value_and_asks_for_a_long_passphrase(suite, page):
    fresh_burn(page)
    page.evaluate("""() => { TIERS.free.password = true; selectedPlanId = 'free'; planLocked = true;
        selectedFiles = [new File(['hello'], 'h.txt', {type: 'text/plain'})]; $('#opt-password').val('short pass'); createFree(); }""")
    page.wait_for_timeout(300)
    assert not [u for u, _ in page.sent if u.endswith("/create")]
    with page.expect_response("**/api/burn/create") as answer:
        page.evaluate("(p) => { $('#opt-password').val(p); createFree(); }", PASS)
    assert answer.value.status == 200
    body = next(b for u, b in page.sent if u.endswith("/create"))
    assert b"na1." in body and PASS.encode() not in body


def test_a_drop_from_before_still_opens(suite, page):
    fresh_burn(page)
    made = page.evaluate(PUBLISH, PASS)
    token = made["body"]["token"]
    # Rewrite it to exactly what the previous version stored: 120,000 rounds, no marker,
    # and a server check made over the passphrase itself.
    old = page.evaluate("""async (pass) => {
      const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
      const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(pass), 'PBKDF2', false, ['deriveKey']);
      const k = await crypto.subtle.deriveKey({name:'PBKDF2', salt, iterations:120000, hash:'SHA-256'}, base, {name:'AES-GCM', length:256}, false, ['encrypt']);
      const ct = await crypto.subtle.encrypt({name:'AES-GCM', iv}, k, crypto.getRandomValues(new Uint8Array(32)));
      return {v:1, alg:'AES-GCM-256', wrap:{mode:'passphrase', salt:burnB64Enc(salt), iters:120000, iv:burnB64Enc(iv), ct:burnB64Enc(ct)}};
    }""", PASS)
    rows(suite, "UPDATE burn_drops SET enc_meta=?, password_hash=? WHERE public_token=?",
         json.dumps(old), suite.burn_product._hash_password(PASS), token)
    page.goto(f"{page.base}/burn/d/{token}")
    page.wait_for_selector("#dl-password", state="visible")
    page.fill("#dl-password", PASS)
    with page.expect_response("**/unlock") as answer:
        page.click("#btn-dl-unlock")
    assert answer.value.status == 200
    page.wait_for_function("!!__burnContentKey")


TONE = """(rate) => { const n = rate, b = new AudioBuffer({length: n, sampleRate: rate, numberOfChannels: 1});
  const d = b.getChannelData(0); for (let i = 0; i < n; i++) d[i] = Math.sin(i / 20) * 0.5; return encodeWavBlob(b); }"""


@pytest.mark.parametrize("breakage", [
    "recChunks = [new Blob(['not audio at all'], {type: 'audio/webm'})]",
    "window.OfflineAudioContext = undefined",
    "anonymizeVoiceBlob = async (b) => undefined",
    "anonymizeVoiceBlob = async (b) => { throw new Error('x'); }",
])
def test_no_mask_no_voice_note(suite, page, breakage):
    fresh_burn(page)
    result = page.evaluate("""async (args) => {
      const tone = eval(args[0])(48000);
      selectedPlanId = 'free'; planLocked = true; selectedFiles = [new File(['x'], 'other.txt')]; recChunks = [tone];
      $('#opt-voice-anon').prop('checked', true);
      (0, eval)(args[1]);
      await finishRecording();
      return {names: selectedFiles.map(f => f.name), pending: pendingAudioBlob === null, chunks: recChunks.length};
    }""", [TONE, breakage])
    assert result == {"names": ["other.txt"], "pending": True, "chunks": 0}


def test_a_working_mask_attaches_only_the_masked_voice(suite, page):
    fresh_burn(page)
    result = page.evaluate("""async (tone) => {
      const raw = eval(tone)(48000), rawBytes = new Uint8Array(await raw.arrayBuffer());
      selectedPlanId = 'free'; planLocked = true; selectedFiles = []; recChunks = [raw];
      $('#opt-voice-anon').prop('checked', true);
      await finishRecording();
      const f = selectedFiles[0], b = new Uint8Array(await f.arrayBuffer());
      return {count: selectedFiles.length, type: f.type, rate: new DataView(b.buffer).getUint32(24, true),
              same: b.length === rawBytes.length, sound: b.slice(44).some(x => x !== 0)};
    }""", TONE)
    assert result == {"count": 1, "type": "audio/wav", "rate": 16000, "same": False, "sound": True}
