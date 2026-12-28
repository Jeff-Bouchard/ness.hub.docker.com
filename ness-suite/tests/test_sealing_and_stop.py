"""Nothing a person writes reaches this server readable, and clear text stops it.

Real app, real pages in Chromium, real SQLite file and folders. No outside host is contacted.
"""
import asyncio
import io
import json
import os
import random
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import sealed  # noqa: E402
from test_exposure_and_retention import clean_up, page, rows, suite  # noqa: E402,F401  (fixtures)

SECRET = "Meet Amina at the north gate at 9"
NAME = "amina-route.txt"


def everything(suite):
    """Every byte this server keeps: database, journal, drop and storage folders."""
    root = Path(suite.DB_PATH).parent
    return b"\0".join(str(p).encode() + p.read_bytes() for p in root.rglob("*") if p.is_file())


def nothing_readable(suite, page, *more):
    kept, sent = everything(suite), b"".join(u.encode() + b for u, b in page.sent)
    for text in (SECRET, NAME, *more):
        for form in (text, text.replace(" ", "+"), text.replace(" ", "%20")):
            assert form.encode() not in kept, ("kept", form)
            assert form.encode() not in sent, ("sent", form)


def deliver(suite, to, subject, body, attachment=None):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = "sender@example.org", to, subject
    msg.set_content(body)
    if attachment:
        msg.add_attachment(attachment, maintype="text", subtype="plain", filename=NAME)
    envelope = SimpleNamespace(mail_from="sender@example.org", rcpt_tos=[to], content=msg.as_bytes())
    # its own thread: Playwright already runs a loop in this one
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, suite.CatchAllHandler().handle_DATA(None, None, envelope)).result()


@pytest.fixture
def own_domain(suite, monkeypatch):
    monkeypatch.setattr(suite, "DOMAIN", "mail.ness.cx")


def test_without_a_domain_the_mail_page_offers_no_address(suite, page):
    page.goto(page.base + "/")
    page.wait_for_function("document.querySelector('#smtp-label').textContent === 'Mail is off'")
    assert page.is_visible("#no-domain-card") and not page.is_visible("#plans-card") and not page.is_visible("#btn-create")


def test_mail_is_sealed_on_arrival_and_only_its_browser_opens_it(suite, own_domain, page):
    page.goto(page.base + "/")
    page.sent.clear()
    page.evaluate("selectedPlanId='free'; createMailbox()")
    page.wait_for_function("currentMailboxToken && mailPair")
    address = page.inner_text("#email-address")
    assert deliver(suite, address, SECRET, "Body: " + SECRET).startswith("250")
    page.evaluate("fetchInbox(1)")
    page.wait_for_selector(".msg")
    assert SECRET in page.inner_text(".msg-subj") and "sender@example.org" in page.inner_text(".msg-from")
    page.click(".msg")
    page.wait_for_selector("#reader-body .reader-content")
    assert "Body: " + SECRET in page.inner_text("#reader-body")
    nothing_readable(suite, page, "sender@example.org")

    # The key comes back after a reload, from this browser's vault.
    page.wait_for_function("!!localStorage.getItem('ness-tempmail-session')")
    page.reload()
    page.wait_for_selector(".msg")
    assert SECRET in page.inner_text(".msg-subj")
    # Without that key there is nothing to read, and the page says so.
    page.evaluate("NessSeal.newPair().then(p=>{mailPair=p; fetchInbox(1)})")
    page.wait_for_function("document.querySelector('.msg-subj').textContent.includes(\"can't be opened\")")
    # The key of a mailbox is set once: nobody with the address of the page can replace it.
    token, other = page.evaluate("NessSeal.newPair().then(p=>[currentMailboxToken,p.publicKey])")
    assert suite.app.test_client().post(f"/api/mailbox/{token}/key", data={"mail_key": other}).status_code == 409


def test_a_mailbox_without_a_key_takes_no_mail(suite, own_domain):
    client = suite.app.test_client()
    assert client.post("/api/mailbox", data={"plan": "free"},
                       environ_overrides={"REMOTE_ADDR": "198.51.100.201"}).status_code == 400
    before = rows(suite, "SELECT COUNT(*) FROM messages")
    db = suite._open_db()
    db.execute("INSERT INTO mailboxes(public_token,address,plan,created_at,expires_at,max_messages) "
               "VALUES('old','old@x','free','2026','2999',9)")
    db.commit()
    db.close()
    assert deliver(suite, "old@x", SECRET, SECRET).startswith("250")
    assert rows(suite, "SELECT COUNT(*) FROM messages") == before


def test_a_drop_keeps_its_names_to_itself(suite, page):
    page.goto(page.base + "/burn")
    page.wait_for_function("typeof TIERS === 'object' && !!TIERS.free")
    page.sent.clear()
    with page.expect_response("**/api/burn/create") as made:
        page.evaluate("""([n,s]) => { selectedPlanId='free'; planLocked=true;
            selectedFiles=[new File([s], n, {type:'text/plain'})]; createFree(); }""", [NAME, SECRET])
    assert made.value.status == 200
    page.wait_for_function("document.querySelector('#active-link').textContent.includes('#k=')")
    assert NAME in page.inner_text("#active-files")
    link = page.inner_text("#active-link")
    page.goto(link)
    page.wait_for_selector("#dl-files li")
    assert NAME in page.inner_text("#dl-files")
    with page.expect_download() as got:
        page.click("#dl-files button.dl")
    assert got.value.suggested_filename == NAME and Path(got.value.path()).read_text() == SECRET
    nothing_readable(suite, page)
    assert link.split("#k=")[1].encode() not in everything(suite)


def test_storage_works_and_shows_the_server_neither_name_nor_label(suite, page):
    page.goto(page.base + "/storage")
    page.sent.clear()
    page.set_input_files("input[type=file]", {"name": NAME, "mimeType": "text/plain", "buffer": SECRET.encode()})
    page.evaluate("document.querySelector('#obj-label').value = 'Route for Amina'")
    with page.expect_response("**/api/storage/create") as made:
        page.evaluate("document.querySelector('#btn-publish').click()")
    assert made.value.status == 200, made.value.text()
    page.wait_for_selector("#library-list .lib-dl")
    assert "Route for Amina" in page.inner_text("#library-list")
    with page.expect_download() as got:
        page.click("#library-list .lib-dl")
    assert got.value.suggested_filename == NAME and Path(got.value.path()).read_text() == SECRET
    nothing_readable(suite, page, "Route for Amina")


def test_what_a_payment_is_for_is_only_in_the_link(suite, page):
    page.goto(page.base + "/invoice")
    page.sent.clear()
    page.evaluate("""([t,d]) => { const v=(i,x)=>{document.getElementById(i).value=x};
        v('inv-title',t); v('inv-desc',d); v('inv-amount','5');
        v('inv-address','2jBbGxZRGoQG1mqhPBnXnLTxK6oxsTf8os6'); document.getElementById('btn-create').click(); }""",
                  [SECRET, "Paid by Amina"])
    page.wait_for_function("(document.querySelector('#created-link').value||'').includes('#k=')")
    link = page.input_value("#created-link")
    page.goto(link)
    page.wait_for_function("document.querySelector('#pay-title').textContent !== 'Loading…'")
    assert page.inner_text("#pay-title") == SECRET and page.inner_text("#pay-desc") == "Paid by Amina"
    page.goto("about:blank")
    page.goto(link.split("#")[0])
    page.wait_for_function("document.querySelector('#pay-desc').textContent.includes('incomplete')")
    nothing_readable(suite, page, "Paid by Amina")


# ---------------------------------------------------------------- the door, and the kill switch

def test_what_the_door_lets_in_never_trips_the_switch(suite):
    """Otherwise a stranger could stop the service. Same test at both, at every size and mix."""
    rnd = random.Random(20260101)
    folder = Path(suite.DB_PATH).parent / "burn" / "fuzz"
    folder.mkdir(parents=True, exist_ok=True)
    passed = 0
    for n in range(1500):
        size = rnd.choice((0, 1, 27, 28, 29, 255, 256, 257, 4000, 65535, 65536, 65537, 90000))
        share = rnd.random()
        text = bytes(rnd.choices(range(32, 127), k=int(size * share)))
        blob = rnd.choice((lambda: text + rnd.randbytes(size - len(text)),
                           lambda: rnd.randbytes(size - len(text)) + text))()
        if sealed.looks_clear(blob):
            continue
        passed += 1
        (folder / "f0").write_bytes(blob)
        assert sealed.file_is_sealed(folder / "f0"), (size, share)
    assert passed > 300
    (folder / "f0").unlink()
    folder.rmdir()


def test_clear_text_from_a_stranger_is_refused_and_the_service_goes_on(suite):
    client, meta = suite.app.test_client(), {"v": 1, "alg": "AES-GCM-256", "wrap": {"mode": "link", "iv": "AA", "ct": "AA"}}
    here = {"REMOTE_ADDR": "198.51.100.202"}

    def drop(data, **more):
        return client.post("/api/burn/create", data={"plan": "free", "files": (io.BytesIO(data), "x"),
                                                     "enc_meta": json.dumps({**meta, **more})}, environ_overrides=here)
    assert drop(SECRET.encode() * 9).status_code == 400
    assert drop(os.urandom(90), names=NAME).status_code == 400
    note = client.post("/api/invoice/create", data={"title": SECRET, "note": SECRET, "amount_nch": 5,
                       "pay_to_address": "2jBbGxZRGoQG1mqhPBnXnLTxK6oxsTf8os6"}, environ_overrides=here)
    assert note.status_code == 400
    assert SECRET.encode() not in everything(suite)
    assert suite.killswitch.check() and client.get("/").status_code == 200


@pytest.mark.parametrize("plant,where", [
    ("mail", "mail"), ("file", "drop files"), ("label", "storage names"), ("signal", "call setup"), ("note", "payment notes")])
def test_clear_text_in_the_store_stops_everything_until_a_person_resets_it(suite, plant, where):
    kill, client = suite.killswitch, suite.app.test_client()
    assert client.get("/").status_code == 200
    db = sqlite3.connect(suite.DB_PATH)
    if plant == "mail":
        db.execute("INSERT INTO messages(mailbox_id,received_at,subject,body) VALUES(1,'',?,?)", (SECRET, SECRET))
    elif plant == "label":
        db.execute("INSERT INTO storage_objects(public_token,plan,created_at,expires_at,total_bytes,files_json,label,status,backend,creator_key)"
                   " VALUES('t','free','2026','2999',1,'[]',?,'active','local','k')", (SECRET,))
    elif plant == "signal":
        db.execute("INSERT INTO voip_signals(call_id,sender_id,recipient_id,signal_type,payload_json,created_at,expires_at) "
                   "VALUES('c','a','b','ice',?,1,9e9)", (json.dumps({"candidate": SECRET}),))
    elif plant == "note":
        db.execute("INSERT INTO invoices(public_token,manage_token,title,amount_nch,pay_to_address,created_at,expires_at) "
                   "VALUES('i','m',?,1,'a','2026','2999')", (SECRET,))
    db.commit()
    db.close()
    if plant == "file":
        folder = Path(suite.DB_PATH).parent / "burn" / "leak"
        folder.mkdir()
        (folder / "f0").write_text(SECRET * 20)
    try:
        assert kill.check() is False
        assert SECRET.encode() not in everything(suite)             # gone at once
        for path in ("/", "/burn", "/voip", "/api/tiers"):
            assert client.get(path).status_code == 503, path
        assert deliver(suite, "old@x", SECRET, SECRET).startswith("421")
        told = client.get("/api/killswitch").get_json()
        assert told["stopped"] and told["where"] == [where]
        # A restart doesn't lift it, and neither does clearing the flag in memory.
        kill._stopped = False
        assert kill.stopped() and kill.check() is False
    finally:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        reset = subprocess.run([sys.executable, str(ROOT / "killswitch.py"), "reset"], env=env, capture_output=True, text=True)
        kill._stopped = False
    assert reset.returncode == 0, reset.stderr
    assert client.get("/").status_code == 200 and kill.check()


def test_the_console_says_so_in_red(suite, page):
    kill = suite.killswitch
    page.goto(page.base + "/console")
    page.wait_for_function("document.querySelector('#suite-meta').textContent !== 'checking…'")
    assert not page.is_visible("#kill-banner")
    try:
        kill.stop(["mail"])
        page.reload()
        page.wait_for_selector("#kill-banner", state="visible")
        assert page.inner_text("#kill-banner").startswith("STOPPED since ") and "found in: mail" in page.inner_text("#kill-banner")
    finally:
        kill.STOP_FILE.unlink()
        kill._stopped = False


def test_a_look_that_keeps_failing_stops_the_service_too(suite, monkeypatch):
    kill = suite.killswitch
    monkeypatch.setattr(kill.sealed, "looks_clear", lambda *a, **k: False)     # a blind detector
    try:
        assert kill.check() and kill.check()
        assert kill.check() is False
    finally:
        monkeypatch.undo()
        kill.STOP_FILE.unlink(missing_ok=True)
        kill._stopped, kill._failed = False, 0


def test_prepaid_time_keeps_the_totals_and_forgets_the_calls(suite):
    db = suite._open_db()
    db.execute("INSERT INTO voip_identities(wallet_id,public_jwk,fingerprint,created_at,last_seen) VALUES('w','{}','w','','')")
    db.execute("INSERT INTO voip_wallets(wallet_id,balance_seconds,reserved_seconds,created_at,updated_at) VALUES('w',540,0,'','')")
    put = ("INSERT INTO voip_ledger(wallet_id,event_type,seconds,elapsed_millis,delta_available,delta_reserved,call_id,"
           "intent_id,tx_hash,idempotency_key,created_at) VALUES('w',?,?,?,?,?,?,?,?,?,'2026-12-01T10:00')")
    db.execute(put, ("PURCHASE", 600, 0, 600, 0, None, "gone-intent", "a-tx", "p"))
    for n in range(3):
        db.execute(put, ("RESERVE", 30, 0, -30, 30, f"call-{n}", None, None, f"r{n}"))
        db.execute(put, ("CONSUMPTION", 20, 20000, 0, -20, f"call-{n}", None, None, f"c{n}"))
        db.execute(put, ("RELEASE", 10, 0, 10, -10, f"call-{n}", None, None, f"l{n}"))
    db.commit()
    sums = "SELECT SUM(delta_available),SUM(delta_reserved),SUM(elapsed_millis),SUM(CASE event_type WHEN 'CONSUMPTION' THEN seconds END) FROM voip_ledger"
    before = rows(suite, sums)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM voip_ledger WHERE idempotency_key='p'")
    db.rollback()
    suite.voip_product._fold_ledger(db)
    suite.voip_product._fold_ledger(db)
    db.commit()
    assert rows(suite, sums) == before == [(540, 0, 60000, 60)]
    assert rows(suite, "SELECT COUNT(*),MAX(created_at),COUNT(call_id),COUNT(tx_hash),COUNT(intent_id) FROM voip_ledger") == [(4, "", 0, 0, 0)]
    db.close()


def test_a_licence_that_ran_out_leaves_only_its_transaction_hash(suite, monkeypatch):
    db = suite._open_db()
    db.execute("INSERT INTO ssh_licenses(creator_key,plan,tx_hash,amount_nch,max_keys,created_at,expires_at) "
               "VALUES('k','month','ssh-tx',5,3,'2026-01-01','2026-02-01')")
    db.execute("INSERT INTO wormhole_licenses(tool,device_id,tx_hash,amount_nch,created_at,expires_at) "
               "VALUES('burner','d','wh-tx',5,'2026-01-01','2026-02-01')")
    db.execute("INSERT INTO ssh_keys(creator_key,username,public_key,fingerprint,status,created_at,revoked_at) "
               "VALUES('k','amina','AAAA','SHA256:x','revoked','2026-01-01','2026-01-02')")
    db.commit()
    db.close()
    clean_up(suite, monkeypatch)
    for table in ("ssh_licenses", "wormhole_licenses", "ssh_keys"):
        assert rows(suite, f"SELECT * FROM {table}") == [], table
    assert rows(suite, "SELECT product,used_at,amount_nch,ref_id FROM used_transactions WHERE tx_hash IN ('ssh-tx','wh-tx')") \
        == [("", "", None, None)] * 2
