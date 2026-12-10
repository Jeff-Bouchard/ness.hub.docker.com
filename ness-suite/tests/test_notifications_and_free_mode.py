import sqlite3

import notifications
import voip


def make_outbox_db():
    db = sqlite3.connect(":memory:")
    db.execute("""
        CREATE TABLE ness_push_subscriptions (
            subscription_id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            services_json TEXT NOT NULL,
            revoked_at REAL
        )
    """)
    db.execute("""
        CREATE TABLE ness_notification_outbox (
            event_id TEXT PRIMARY KEY,
            dedupe_key TEXT NOT NULL UNIQUE,
            device_id TEXT NOT NULL,
            service TEXT NOT NULL,
            event_type TEXT NOT NULL,
            expires_at REAL NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt_at REAL NOT NULL,
            lease_until REAL,
            created_at REAL NOT NULL,
            last_error TEXT
        )
    """)
    return db


def test_notification_outbox_rejects_invalid_device_and_event(monkeypatch):
    monkeypatch.setattr(notifications, "_push_configured", lambda: True)
    db = make_outbox_db()
    db.execute("INSERT INTO ness_push_subscriptions VALUES('sub','A' || printf('%031d',0),'[\"tempmail\"]',NULL)")
    assert notifications.enqueue_notification(db, "short", "tempmail", "new_message") is False
    assert notifications.enqueue_notification(db, "A" * 32, "unknown", "new_message") is False
    assert notifications.enqueue_notification(db, "A" * 32, "pay", "payment_pending") is False
    assert db.execute("SELECT COUNT(*) FROM ness_notification_outbox").fetchone()[0] == 0


def test_notification_outbox_is_idempotent_by_business_event(monkeypatch):
    monkeypatch.setattr(notifications, "_push_configured", lambda: True)
    db = make_outbox_db()
    device = "A" * 32
    db.execute("INSERT INTO ness_push_subscriptions VALUES(?,?,?,NULL)", ("sub", device, '["pay"]'))
    assert notifications.enqueue_notification(
        db, device, "pay", "payment_received", dedupe_key="pay:invoice-paid:42:tx"
    ) is True
    assert notifications.enqueue_notification(
        db, device, "pay", "payment_received", dedupe_key="pay:invoice-paid:42:tx"
    ) is False
    row = db.execute(
        "SELECT device_id,service,event_type,state FROM ness_notification_outbox"
    ).fetchone()
    assert row == (device, "pay", "payment_received", "pending")


def test_notification_endpoint_allowlist_rejects_untrusted_targets():
    assert notifications._endpoint_allowed("https://updates.push.services.mozilla.com/x")
    assert notifications._endpoint_allowed("https://fcm.googleapis.com/x")
    assert not notifications._endpoint_allowed("http://fcm.googleapis.com/x")
    assert not notifications._endpoint_allowed("https://127.0.0.1/x")
    assert not notifications._endpoint_allowed("https://attacker.example/x")
    assert not notifications._endpoint_allowed("https://fcm.googleapis.com.evil.example/x")


def test_voice_prepaid_is_off_by_default(monkeypatch):
    monkeypatch.delenv("NESS_VOIP_PREPAID_REQUIRED", raising=False)
    assert voip._voip_prepaid_required() is False


def test_voice_prepaid_switch_is_explicit(monkeypatch):
    for value in ("1", "true", "yes", "on"):
        monkeypatch.setenv("NESS_VOIP_PREPAID_REQUIRED", value)
        assert voip._voip_prepaid_required() is True
    for value in ("0", "false", "no", "off", "unexpected"):
        monkeypatch.setenv("NESS_VOIP_PREPAID_REQUIRED", value)
        assert voip._voip_prepaid_required() is False


def test_free_calling_tick_updates_marker_without_wallet_or_ledger(monkeypatch):
    """Free mode must not require, reserve, or touch any NCH wallet table."""
    monkeypatch.setenv("NESS_VOIP_PREPAID_REQUIRED", "0")
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE voip_calls(call_id TEXT PRIMARY KEY, last_billed_at REAL)")
    db.execute("INSERT INTO voip_calls(call_id,last_billed_at) VALUES('call-free',NULL)")
    voip._tick_billing(db, {"call_id": "call-free"}, 1234.5)
    assert db.execute("SELECT last_billed_at FROM voip_calls WHERE call_id='call-free'").fetchone()[0] == 1234.5
    # No ledger or wallet tables are created or queried in free mode.
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "voip_wallets" not in tables
    assert "voip_ledger" not in tables


def test_notification_outbox_accepts_only_documented_product_events(monkeypatch):
    monkeypatch.setattr(notifications, "_push_configured", lambda: True)
    db = make_outbox_db()
    device = "B" * 32
    db.execute("INSERT INTO ness_push_subscriptions VALUES(?,?,?,NULL)", ("sub", device, '["tempmail","burn","pay","ssh","storage","wormhole"]'))
    cases = [
        ("tempmail", "new_message"),
        ("burn", "drop_accessed"),
        ("pay", "payment_received"),
        ("ssh", "key_activated"),
        ("ssh", "license_activated"),
        ("storage", "object_created"),
        ("wormhole", "license_activated"),
    ]
    for index, (service, event_type) in enumerate(cases):
        assert notifications.enqueue_notification(
            db, device, service, event_type, dedupe_key=f"test:{index}"
        ) is True
    assert db.execute("SELECT COUNT(*) FROM ness_notification_outbox").fetchone()[0] == len(cases)


def test_notification_outbox_skips_devices_without_service_opt_in(monkeypatch):
    monkeypatch.setattr(notifications, "_push_configured", lambda: True)
    db = make_outbox_db()
    device = "C" * 32
    db.execute("INSERT INTO ness_push_subscriptions VALUES(?,?,?,NULL)", ("sub", device, '["burn"]'))
    assert notifications.enqueue_notification(db, device, "tempmail", "new_message") is False
    assert db.execute("SELECT COUNT(*) FROM ness_notification_outbox").fetchone()[0] == 0


def test_suite_notifications_do_not_unsubscribe_shared_browser_transport():
    runtime = (notifications.__file__.rsplit("/", 1)[0] + "/static/js/ness-suite-runtime.js")
    voice = (notifications.__file__.rsplit("/", 1)[0] + "/static/js/voip.js")
    with open(runtime, encoding="utf-8") as handle:
        runtime_source = handle.read()
    with open(voice, encoding="utf-8") as handle:
        voice_source = handle.read()
    # Product-level opt-out must revoke only its server association. The
    # browser PushSubscription is shared by Voice and suite event producers.
    assert "subscription.unsubscribe()" not in runtime_source
    assert "subscription.unsubscribe()" not in voice_source
    assert "never unsubscribe" in voice_source


def test_service_worker_does_not_navigate_unrelated_window_for_suite_event():
    from pathlib import Path
    sw = Path(notifications.__file__).resolve().parent / "static" / "service-worker.js"
    source = sw.read_text(encoding="utf-8")
    assert "Never navigate an unrelated existing app window" in source
    assert "matchesDestination(clientUrl.pathname)" in source
    assert "await self.clients.openWindow(APP_URL)" in source



def test_notification_preference_filter_handles_internal_test_event():
    assert notifications._service_preference_allows(["burn"], "system", "test")
    assert notifications._service_preference_allows(["tempmail", "pay"], "system", "test")
    assert not notifications._service_preference_allows([], "system", "test")
    assert not notifications._service_preference_allows(["burn"], "pay", "payment_received")
    assert notifications._service_preference_allows(["pay"], "pay", "payment_received")


def test_test_notification_requires_exact_active_opted_in_endpoint(monkeypatch):
    monkeypatch.setattr(notifications, "_push_configured", lambda: True)
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE ness_push_subscriptions (
            subscription_id TEXT PRIMARY KEY, device_id TEXT NOT NULL,
            endpoint TEXT NOT NULL, services_json TEXT NOT NULL, revoked_at REAL
        );
        CREATE TABLE ness_notification_outbox (
            event_id TEXT PRIMARY KEY, dedupe_key TEXT NOT NULL UNIQUE,
            device_id TEXT NOT NULL, service TEXT NOT NULL, event_type TEXT NOT NULL,
            target_subscription_id TEXT, expires_at REAL NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at REAL NOT NULL,
            lease_until REAL, created_at REAL NOT NULL, last_error TEXT
        );
    """)
    device = "D" * 32
    endpoint = "https://fcm.googleapis.com/fcm/send/device-token"
    db.execute("INSERT INTO ness_push_subscriptions VALUES(?,?,?,?,NULL)",
               ("sub-1", device, endpoint, '["tempmail","pay"]'))
    assert notifications.enqueue_test_notification(db, device, endpoint) is True
    assert notifications.enqueue_test_notification(db, "bad", endpoint) is False
    assert notifications.enqueue_test_notification(db, device, "https://attacker.example/push") is False
    assert notifications.enqueue_test_notification(db, device, "https://fcm.googleapis.com/fcm/send/not-registered") is False
    row = db.execute("SELECT service,event_type,target_subscription_id,expires_at,state FROM ness_notification_outbox").fetchone()
    assert row[0:2] == ("system", "test")
    assert row[2] == "sub-1"
    assert 0 < row[3] - __import__("time").time() <= 300
    assert row[4] == "pending"
    db.close()


def test_notification_schema_migrates_existing_outbox_for_subscription_scoped_test_events(monkeypatch, tmp_path):
    db_path = tmp_path / "legacy-push.sqlite3"
    monkeypatch.setattr(notifications, "DB_PATH", str(db_path))
    db = sqlite3.connect(str(db_path))
    db.executescript("""
        CREATE TABLE ness_push_subscriptions (
            subscription_id TEXT PRIMARY KEY, device_id TEXT NOT NULL, endpoint TEXT NOT NULL UNIQUE,
            p256dh TEXT NOT NULL, auth_secret TEXT NOT NULL, services_json TEXT NOT NULL,
            created_at REAL NOT NULL, updated_at REAL NOT NULL, last_success_at REAL, revoked_at REAL
        );
        CREATE TABLE ness_notification_outbox (
            event_id TEXT PRIMARY KEY, dedupe_key TEXT NOT NULL UNIQUE, device_id TEXT NOT NULL,
            service TEXT NOT NULL, event_type TEXT NOT NULL, expires_at REAL NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt_at REAL NOT NULL, lease_until REAL, created_at REAL NOT NULL, last_error TEXT
        );
    """)
    db.commit(); db.close()
    notifications.init_schema()
    db = sqlite3.connect(str(db_path))
    columns = {row[1] for row in db.execute("PRAGMA table_info(ness_notification_outbox)")}
    index_names = {row[1] for row in db.execute("PRAGMA index_list(ness_notification_outbox)")}
    assert "target_subscription_id" in columns
    assert "idx_ness_notification_target" in index_names
    db.close()


def test_test_alert_dispatch_is_scoped_to_the_exact_requesting_subscription(monkeypatch, tmp_path):
    import sys
    import types
    from types import SimpleNamespace

    db_path = tmp_path / "push-test-endpoint.sqlite3"
    monkeypatch.setattr(notifications, "DB_PATH", str(db_path))
    monkeypatch.setattr(notifications, "_push_configured", lambda: True)
    monkeypatch.setattr(notifications, "_decrypt_auth_secret", lambda _value: "a" * 22)
    monkeypatch.setenv("NESS_VOIP_VAPID_PRIVATE_KEY", "/unused/test-private.pem")
    monkeypatch.setenv("NESS_VOIP_VAPID_SUBJECT", "mailto:ops@example.org")
    endpoints = [
        "https://fcm.googleapis.com/fcm/send/test-a",
        "https://updates.push.services.mozilla.com/wpush/v2/test-b",
    ]
    calls = []
    def fake_webpush(**kwargs):
        calls.append(kwargs["subscription_info"]["endpoint"])
        return SimpleNamespace(status_code=201)
    monkeypatch.setitem(sys.modules, "pywebpush", types.SimpleNamespace(webpush=fake_webpush))
    notifications.init_schema()
    db = sqlite3.connect(str(db_path)); db.row_factory = sqlite3.Row
    device = "T" * 32; now = __import__("time").time()
    for sid, endpoint in zip(("sub-a", "sub-b"), endpoints):
        db.execute("""INSERT INTO ness_push_subscriptions
            (subscription_id,device_id,endpoint,p256dh,auth_secret,services_json,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?)""",
            (sid, device, endpoint, "p256dh", "encrypted-auth", '["pay"]', now, now))
    assert notifications.enqueue_test_notification(db, device, endpoints[0]) is True
    db.commit(); db.close()
    notifications._dispatch_once()
    assert calls == [endpoints[0]]
    db = sqlite3.connect(str(db_path))
    row = db.execute("SELECT state,target_subscription_id FROM ness_notification_outbox").fetchone()
    assert row == ("sent", "sub-a")
    db.close()


def test_push_dispatch_does_not_resend_to_already_successful_subscription(monkeypatch, tmp_path):
    import os
    import sys
    import types
    from types import SimpleNamespace

    db_path = tmp_path / "push.sqlite3"
    monkeypatch.setattr(notifications, "DB_PATH", str(db_path))
    monkeypatch.setattr(notifications, "_push_configured", lambda: True)
    monkeypatch.setattr(notifications, "_decrypt_auth_secret", lambda _value: "a" * 22)
    monkeypatch.setenv("NESS_VOIP_VAPID_PRIVATE_KEY", "/unused/test-private.pem")
    monkeypatch.setenv("NESS_VOIP_VAPID_SUBJECT", "mailto:ops@example.org")

    calls = []
    endpoint_a = "https://fcm.googleapis.com/fcm/send/device-a"
    endpoint_b = "https://updates.push.services.mozilla.com/wpush/v2/device-b"
    failed_once = {endpoint_b: False}

    def fake_webpush(**kwargs):
        endpoint = kwargs["subscription_info"]["endpoint"]
        assert kwargs["timeout"] == notifications._PUSH_HTTP_TIMEOUT_SECONDS
        calls.append(endpoint)
        if endpoint == endpoint_b and not failed_once[endpoint_b]:
            failed_once[endpoint_b] = True
            raise TimeoutError("simulated provider timeout")
        return SimpleNamespace(status_code=201)

    monkeypatch.setitem(sys.modules, "pywebpush", types.SimpleNamespace(webpush=fake_webpush))
    notifications.init_schema()
    db = sqlite3.connect(str(db_path))
    device = "E" * 32
    now = __import__("time").time()
    for sid, endpoint in (("sub-a", endpoint_a), ("sub-b", endpoint_b)):
        db.execute("""INSERT INTO ness_push_subscriptions
            (subscription_id,device_id,endpoint,p256dh,auth_secret,services_json,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?)""",
            (sid, device, endpoint, "p256dh", "encrypted-auth", '["pay"]', now, now))
    db.execute("""INSERT INTO ness_notification_outbox
        (event_id,dedupe_key,device_id,service,event_type,expires_at,state,attempts,next_attempt_at,created_at)
        VALUES(?,?,?,?,?,?,'pending',0,?,?)""",
        ("event-test-001", "pay:test-retry-once", device, "pay", "payment_received", now + 3600, now, now))
    db.commit()
    db.close()

    notifications._dispatch_once()
    db = sqlite3.connect(str(db_path))
    state = db.execute("SELECT state FROM ness_notification_outbox WHERE event_id='event-test-001'").fetchone()[0]
    assert state == "pending"  # one subscription failed transiently
    db.execute("UPDATE ness_notification_outbox SET next_attempt_at=0 WHERE event_id='event-test-001'")
    db.commit()
    db.close()

    notifications._dispatch_once()
    db = sqlite3.connect(str(db_path))
    state = db.execute("SELECT state FROM ness_notification_outbox WHERE event_id='event-test-001'").fetchone()[0]
    outcomes = db.execute("SELECT subscription_id,outcome FROM ness_notification_attempts ORDER BY id").fetchall()
    db.close()

    assert state == "sent"
    assert calls.count(endpoint_a) == 1  # never duplicate the successful first send
    assert calls.count(endpoint_b) == 2  # retry only the failed endpoint
    assert [row[1] for row in outcomes].count("sent") == 2
    assert [row[1] for row in outcomes].count("failed") == 1


def test_notifications_are_integrated_only_on_documented_business_commit_paths():
    from pathlib import Path
    root = Path(notifications.__file__).resolve().parent
    checks = {
        "app.py": ('"tempmail", "new_message"', "messages"),
        "burn.py": ('"burn", "drop_accessed"', "download_count = download_count + 1"),
        "invoice.py": ('"pay", "payment_received"', "SET status = 'paid'"),
        "ssh.py": ('"ssh", event_type', '"key_activated"'),
    }
    sources = {name: (root / name).read_text(encoding="utf-8") for name in checks}
    assert all(a in sources[name] and b in sources[name] for name, (a, b) in checks.items())
    worker = (root / "static/service-worker.js").read_text(encoding="utf-8")
    for key in ("tempmail:new_message", "burn:drop_accessed", "pay:payment_received", "ssh:key_activated", "ssh:license_activated", "storage:object_created", "wormhole:license_activated", "system:test"):
        assert key in worker
    runtime = (root / "static/js/ness-suite-runtime.js").read_text(encoding="utf-8")
    assert "NativeShellContext" in runtime or "isNativeShellContext" in runtime
    assert "native_service_notifications" in (root / "notifications.py").read_text(encoding="utf-8")


def test_notification_test_api_queues_only_for_registered_selected_endpoint(monkeypatch):
    from types import SimpleNamespace

    class FakeApp:
        def __init__(self):
            self.routes = {}
        def route(self, path, methods=None):
            def register(func):
                self.routes[(path, tuple(methods or ("GET",)))] = func
                return func
            return register

    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE ness_push_subscriptions (
            subscription_id TEXT PRIMARY KEY, device_id TEXT NOT NULL,
            endpoint TEXT NOT NULL UNIQUE, p256dh TEXT NOT NULL,
            auth_secret TEXT NOT NULL, services_json TEXT NOT NULL,
            created_at REAL NOT NULL, updated_at REAL NOT NULL,
            last_success_at REAL, revoked_at REAL
        );
        CREATE TABLE ness_notification_outbox (
            event_id TEXT PRIMARY KEY, dedupe_key TEXT NOT NULL UNIQUE,
            device_id TEXT NOT NULL, service TEXT NOT NULL, event_type TEXT NOT NULL,
            target_subscription_id TEXT, expires_at REAL NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at REAL NOT NULL,
            lease_until REAL, created_at REAL NOT NULL, last_error TEXT
        );
    """)
    device = "F" * 32
    endpoint = "https://fcm.googleapis.com/fcm/send/test-device"
    db.execute("INSERT INTO ness_push_subscriptions VALUES(?,?,?,?,?,?,?,?,NULL,NULL)",
               ("sub-test", device, endpoint, "p256dh", "auth", '["pay"]', 1, 1))
    db.commit()
    app = FakeApp()
    request = SimpleNamespace(
        headers={"X-Device-Id": device},
        get_json=lambda silent=True: {"endpoint": endpoint},
    )
    deps = {
        "request": request,
        "jsonify": lambda value: value,
        "get_db": lambda: db,
        "_rate_ok": lambda *args, **kwargs: True,
        "_rate_global": lambda *args, **kwargs: True,
        "_rate_key": lambda action: action,
    }
    monkeypatch.setattr(notifications, "_deps", deps)
    monkeypatch.setattr(notifications, "_push_configured", lambda: True)
    notifications._mount_routes(app)
    handler = app.routes[("/api/notifications/test", ("POST",))]
    payload, status = handler()
    assert status == 202
    assert payload["success"] is True and payload["queued"] is True
    assert tuple(db.execute("SELECT service,event_type FROM ness_notification_outbox").fetchone()) == ("system", "test")
    db.close()


def test_temp_mail_legacy_notification_binding_is_non_transferring_contract():
    from pathlib import Path
    root = Path(notifications.__file__).resolve().parent
    app_source = (root / "app.py").read_text(encoding="utf-8")
    client_source = (root / "static/js/app.js").read_text(encoding="utf-8")
    assert '@app.route("/api/mailbox/<token>/claim-device", methods=["POST"])' in app_source
    assert "WHERE id=? AND (device_id IS NULL OR device_id='')" in app_source
    assert "notification_binding" in app_source
    assert 'data.notification_binding === "legacy_unbound"' in client_source
    assert "mailbox access remains intact" in client_source


def test_home_device_settings_svg_has_explicit_non_distorted_geometry():
    from pathlib import Path
    root = Path(notifications.__file__).resolve().parent
    home = (root / "templates/suite.html").read_text(encoding="utf-8")
    css = (root / "static/css/suite-home.css").read_text(encoding="utf-8")
    assert 'class="suite-action-icon" viewBox="0 0 24 24"' in home
    assert 'preserveAspectRatio="xMidYMid meet"' in home
    assert "aspect-ratio: 1 / 1" in css
    assert "flex: 0 0 18px" in css


def test_notification_dispatch_uses_single_event_lease_and_bounded_parallel_fanout():
    assert notifications._PUSH_HTTP_TIMEOUT_SECONDS == 10
    assert notifications._PUSH_MAX_CONCURRENT_ENDPOINTS == 8
    assert notifications._PUSH_EVENT_LEASE_SECONDS >= 60
    import inspect
    source = inspect.getsource(notifications._dispatch_once)
    assert "ORDER BY created_at LIMIT 1" in source
    assert "ThreadPoolExecutor(max_workers=_PUSH_MAX_CONCURRENT_ENDPOINTS" in source
    assert "as_completed(future_map)" in source


def test_storage_and_wormhole_notification_producers_are_in_business_commit_paths():
    from pathlib import Path
    root = Path(notifications.__file__).resolve().parent
    storage = (root / "storage.py").read_text(encoding="utf-8")
    wormhole = (root / "wormhole.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")
    store_block = storage[storage.index("def _store("):storage.index('@app.route("/api/storage/create"', storage.index("def _store("))]
    assert '"storage", "object_created"' in store_block
    assert store_block.index('"storage", "object_created"') < store_block.index("db.commit()")
    verify_start = wormhole.index('@app.route("/api/wormhole/verify"')
    verify_block = wormhole[verify_start:wormhole.index('# Page routes', verify_start)]
    assert '"wormhole", "license_activated"' in verify_block
    assert verify_block.index('"wormhole", "license_activated"') < verify_block.index("db.commit()")
    dep_start = app.index("wormhole_product.register")
    dep_end = app.index("ssh_product.register", dep_start)
    assert '"_enqueue_notification": notifications_product.enqueue_notification' in app[dep_start:dep_end]


def test_notification_configuration_advertises_only_the_supported_six_service_sources():
    from pathlib import Path
    root = Path(notifications.__file__).resolve().parent
    source = (root / "notifications.py").read_text(encoding="utf-8")
    runtime = (root / "static/js/ness-suite-runtime.js").read_text(encoding="utf-8")
    for service in ("tempmail", "burn", "pay", "ssh", "storage", "wormhole"):
        assert service in notifications._ALLOWED_SERVICES
        assert f"id: '{service}'" in runtime
        assert f'"id": "{service}"' in source
    assert '"native_service_notifications": False' in source


def test_notification_owner_key_parser_extracts_only_matching_namespaced_device_ids():
    device = "A" * 32
    assert notifications.device_id_from_owner_key("burn:" + device, "burn") == device
    assert notifications.device_id_from_owner_key("inv:" + device, "inv") == device
    assert notifications.device_id_from_owner_key("ssh:" + device, "ssh") == device
    assert notifications.device_id_from_owner_key("stg:" + device, "stg") == device
    assert notifications.device_id_from_owner_key(device, "burn") == ""
    assert notifications.device_id_from_owner_key("invoice:" + device, "inv") == ""
    assert notifications.device_id_from_owner_key("burn:" + device + ":tail", "burn") == ""


def test_all_namespaced_notification_producers_use_the_strict_owner_key_parser():
    from pathlib import Path
    root = Path(notifications.__file__).resolve().parent
    expected = {
        "burn.py": ('"burn"', '"burn", "drop_accessed"'),
        "invoice.py": ('"inv"', '"pay", "payment_received"'),
        "ssh.py": ('"ssh"', '"ssh", event_type'),
        "storage.py": ('"stg"', '"storage", "object_created"'),
    }
    for filename, (namespace_call, event_contract) in expected.items():
        source = (root / filename).read_text(encoding="utf-8")
        assert "device_id_from_owner_key" in source, filename
        assert namespace_call in source, filename
        assert event_contract in source, filename
    # Each outbox insertion remains inside the corresponding business commit.
    burn = (root / "burn.py").read_text(encoding="utf-8")
    event = burn.index('"burn", "drop_accessed"')
    assert event < burn.index("db.commit()", event)
    invoice = (root / "invoice.py").read_text(encoding="utf-8")
    event = invoice.index('"pay", "payment_received"')
    assert event < invoice.index("db.commit()", event)
