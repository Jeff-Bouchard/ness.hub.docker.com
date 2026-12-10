"""NESS SUITE shared Web Push and notification outbox.

Push payloads are deliberately metadata-minimal: event identifiers and an
allow-listed event classification only. They are wake-up hints, never proof of
an application event or authorization to read the underlying resource.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlparse

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except Exception:  # fail closed: notifications cannot be registered without encryption
    AESGCM = None

from config import DB_PATH

_DEVICE_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_PUSH_SUFFIXES = (".push.services.mozilla.com", ".fcm.googleapis.com", ".push.apple.com")
_ALLOWED_SERVICES = {"tempmail", "burn", "pay", "ssh", "storage", "wormhole"}
_EVENT_RULES = {
    ("tempmail", "new_message"): {"path": "/", "title": "New message received", "body": "Your NESS TempMail inbox has received a new message."},
    # Burn increments its download quota before the response stream begins. The
    # notification therefore reports an authorized access, not a completed
    # transfer, which may still fail later at the network/client layer.
    ("burn", "drop_accessed"): {"path": "/burn", "title": "Burn share accessed", "body": "A download was authorized for one of your NESS Burn shares."},
    ("pay", "payment_received"): {"path": "/invoice", "title": "Payment confirmed", "body": "A NESS Pay transaction was verified and recorded."},
    ("ssh", "key_activated"): {"path": "/ssh-access", "title": "SSH key activated", "body": "Your SSH public key activation was confirmed."},
    ("ssh", "license_activated"): {"path": "/ssh-access", "title": "SSH access updated", "body": "Your NESS SSH access license is active."},
    ("storage", "object_created"): {"path": "/storage", "title": "NESS Storage object created", "body": "A new private object was created in your NESS Storage workspace."},
    ("wormhole", "license_activated"): {"path": "/wormhole", "title": "NESS Wormhole access activated", "body": "A paid NESS Wormhole tool license was activated or extended."},
    # Internal, user-triggered diagnostics event. It is never a selectable
    # product service and is eligible only for a subscription with >=1 service
    # explicitly enabled.
    ("system", "test"): {"path": "/suite", "title": "NESS SUITE test alert", "body": "A test alert reached the NESS SUITE notification worker on this device."},
}
_PUSH_HTTP_TIMEOUT_SECONDS = 10
# One event is claimed per dispatcher pass. Its at-most-eight endpoints are sent
# concurrently with a 10 s per-request timeout; 60 s leaves scheduler/DB margin.
_PUSH_EVENT_LEASE_SECONDS = 60
_PUSH_MAX_CONCURRENT_ENDPOINTS = 8

_deps: dict = {}
_worker_started = False
_worker_lock = threading.Lock()


def device_id_from_owner_key(owner_key: str | None, namespace: str) -> str:
    """Return a validated bare device ID from a namespaced product owner key.

    Product tables store owner IDs as ``<namespace>:<device-id>`` while the
    outbox intentionally accepts only the bare browser device ID. Requiring
    the exact namespace prevents malformed owner records from being routed to
    an unrelated device.
    """
    value = str(owner_key or "").strip()
    prefix = str(namespace or "").strip().lower() + ":"
    if prefix == ":" or not value.startswith(prefix):
        return ""
    device = value[len(prefix):]
    return device if _DEVICE_RE.fullmatch(device) else ""


def _b64u_decode(value: str) -> bytes:
    value = str(value or "").strip()
    if not value or not _B64URL_RE.fullmatch(value):
        raise ValueError("Invalid base64url value")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _b64u_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _storage_key() -> bytes | None:
    # Keep the established operator key name so existing Voice installations
    # can share one protected key without re-registering their own VAPID keys.
    raw = os.environ.get("NESS_VOIP_PUSH_STORAGE_KEY", "").strip()
    try:
        key = _b64u_decode(raw)
        return key if len(key) == 32 else None
    except Exception:
        return None


def _encrypt_auth_secret(secret: str) -> str:
    key = _storage_key()
    if not key or AESGCM is None:
        raise RuntimeError("Push subscription encryption is unavailable")
    nonce = secrets.token_bytes(12)
    cipher = AESGCM(key).encrypt(nonce, secret.encode("ascii"), b"NESS-SUITE-PUSH-AUTH-v1")
    return _b64u_encode(nonce + cipher)


def _decrypt_auth_secret(value: str) -> str:
    key = _storage_key()
    if not key or AESGCM is None:
        raise RuntimeError("Push subscription encryption is unavailable")
    raw = _b64u_decode(value)
    if len(raw) < 29:
        raise ValueError("Invalid encrypted push secret")
    return AESGCM(key).decrypt(raw[:12], raw[12:], b"NESS-SUITE-PUSH-AUTH-v1").decode("ascii")


def _push_configured() -> bool:
    public_key = os.environ.get("NESS_VOIP_VAPID_PUBLIC_KEY", "").strip()
    private_path = os.environ.get("NESS_VOIP_VAPID_PRIVATE_KEY", "").strip()
    subject = os.environ.get("NESS_VOIP_VAPID_SUBJECT", "").strip()
    try:
        raw = _b64u_decode(public_key)
        public_ok = len(raw) == 65 and raw[0] == 4
    except Exception:
        public_ok = False
    if not (public_ok and private_path and os.path.isfile(private_path)
            and os.access(private_path, os.R_OK)
            and subject.startswith("mailto:") and "@" in subject[7:]
            and not subject.endswith(".invalid") and _storage_key() and AESGCM is not None):
        return False
    # Do not advertise Push as available when the actual sender dependency is
    # absent. Otherwise the browser could register subscriptions that can
    # never be delivered by this deployment.
    try:
        from pywebpush import webpush as _webpush  # noqa: F401
    except Exception:
        return False
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        with open(private_path, "rb") as key_file:
            pem = key_file.read(16384)
        private_key = serialization.load_pem_private_key(pem, password=None)
        if not isinstance(private_key, ec.EllipticCurvePrivateKey):
            return False
        if not isinstance(private_key.curve, ec.SECP256R1):
            return False
        numbers = private_key.public_key().public_numbers()
        expected_public = (b"\x04" + numbers.x.to_bytes(32, "big") + numbers.y.to_bytes(32, "big"))
        return secrets.compare_digest(raw, expected_public)
    except Exception:
        return False


def _endpoint_allowed(endpoint: str) -> bool:
    try:
        parsed = urlparse(endpoint)
        host = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme != "https" or not host or parsed.username or parsed.password:
            return False
        if parsed.port not in (None, 443) or host == "localhost" or host.endswith(".localhost"):
            return False
        try:
            ipaddress.ip_address(host)
            return False
        except ValueError:
            pass
        return any(host == suffix.lstrip(".") or host.endswith(suffix) for suffix in _PUSH_SUFFIXES)
    except Exception:
        return False


def init_schema() -> None:
    conn = sqlite3.connect(DB_PATH, timeout=5)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS ness_push_subscriptions (
            subscription_id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            endpoint TEXT NOT NULL UNIQUE,
            p256dh TEXT NOT NULL,
            auth_secret TEXT NOT NULL,
            services_json TEXT NOT NULL DEFAULT '[\"tempmail\",\"burn\",\"pay\",\"ssh\"]',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            last_success_at REAL,
            revoked_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_ness_push_device ON ness_push_subscriptions(device_id, revoked_at);
        CREATE TABLE IF NOT EXISTS ness_notification_outbox (
            event_id TEXT PRIMARY KEY,
            dedupe_key TEXT NOT NULL UNIQUE,
            device_id TEXT NOT NULL,
            service TEXT NOT NULL,
            event_type TEXT NOT NULL,
            target_subscription_id TEXT,
            expires_at REAL NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','sending','sent','expired','dead')),
            attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt_at REAL NOT NULL,
            lease_until REAL,
            created_at REAL NOT NULL,
            last_error TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_ness_notification_due ON ness_notification_outbox(state,next_attempt_at,expires_at);
        CREATE TABLE IF NOT EXISTS ness_notification_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL,
            subscription_id TEXT NOT NULL,
            attempted_at REAL NOT NULL,
            outcome TEXT NOT NULL,
            http_status INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_ness_notification_attempts_event_sub_outcome
            ON ness_notification_attempts(event_id, subscription_id, outcome);
        """)
        # Additive schema migration: internal test alerts are scoped to the
        # exact subscription that requested them. Business events leave this
        # nullable and fan out to that device's opted-in endpoints.
        columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(ness_notification_outbox)")}
        if "target_subscription_id" not in columns:
            try:
                conn.execute("ALTER TABLE ness_notification_outbox ADD COLUMN target_subscription_id TEXT")
            except sqlite3.OperationalError as exc:
                # Multiple app workers may race this additive migration during
                # a rolling restart. Suppress only the duplicate-column race.
                if "duplicate column name" not in str(exc).lower():
                    raise
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ness_notification_target ON ness_notification_outbox(target_subscription_id,state)")
        conn.commit()
    finally:
        conn.close()


def enqueue_notification(db, device_id: str | None, service: str, event_type: str,
                         dedupe_key: str | None = None, *, ttl_seconds: int = 72 * 3600) -> bool:
    """Insert a minimal notification event in the caller's transaction.

    Call before the business transaction commits so a committed business event
    cannot be separated from its notification outbox record.
    """
    device = str(device_id or "")
    service = str(service or "").lower()
    event_type = str(event_type or "").lower()
    if not _DEVICE_RE.fullmatch(device) or (service, event_type) not in _EVENT_RULES:
        return False
    # Notifications are hints only for devices that explicitly opted into this
    # service. Do not queue historic events for future subscribers, and do not
    # retain business-event metadata when Push is not deployable.
    if not _push_configured():
        return False
    try:
        subscriptions = db.execute(
            "SELECT services_json FROM ness_push_subscriptions WHERE device_id=? AND revoked_at IS NULL",
            (device,),
        ).fetchall()
    except sqlite3.Error:
        return False
    subscribed = False
    for subscription in subscriptions:
        try:
            selected = json.loads(subscription["services_json"] if isinstance(subscription, sqlite3.Row) else subscription[0])
            if isinstance(selected, list) and service in selected:
                subscribed = True
                break
        except Exception:
            continue
    if not subscribed:
        return False
    if dedupe_key is None or not str(dedupe_key).strip():
        dedupe_key = f"{service}:{event_type}:{secrets.token_urlsafe(18)}"
    dedupe = str(dedupe_key).strip()
    if len(dedupe) > 240:
        import hashlib
        dedupe = f"{service}:{event_type}:sha256:{hashlib.sha256(dedupe.encode('utf-8')).hexdigest()}"
    now = time.time()
    event_id = secrets.token_urlsafe(24)
    cur = db.execute(
        """INSERT OR IGNORE INTO ness_notification_outbox
           (event_id,dedupe_key,device_id,service,event_type,expires_at,state,attempts,next_attempt_at,created_at)
           VALUES(?,?,?,?,?,?,'pending',0,?,?)""",
        (event_id, dedupe, device, service, event_type, now + max(60, min(int(ttl_seconds), 7 * 86400)), now, now),
    )
    return cur.rowcount == 1


def _service_preference_allows(selected: object, service: str, event_type: str) -> bool:
    """Apply the subscription's current opt-in at dispatch time as well.

    The internal test event is allowed only when at least one real product
    service is enabled; it can never bypass an all-disabled preference set.
    """
    if not isinstance(selected, list):
        return False
    selected_services = {str(item).lower() for item in selected if str(item).lower() in _ALLOWED_SERVICES}
    if (service, event_type) == ("system", "test"):
        return bool(selected_services)
    return service in selected_services


def enqueue_test_notification(db, device_id: str | None, endpoint: str) -> bool:
    """Queue a metadata-free end-to-end test for this exact browser endpoint."""
    device = str(device_id or "")
    target = str(endpoint or "")
    if not _DEVICE_RE.fullmatch(device) or len(target) > 2048 or not _endpoint_allowed(target):
        return False
    if not _push_configured():
        return False
    row = db.execute(
        """SELECT subscription_id,services_json FROM ness_push_subscriptions
           WHERE device_id=? AND endpoint=? AND revoked_at IS NULL""",
        (device, target),
    ).fetchone()
    if not row:
        return False
    try:
        if isinstance(row, sqlite3.Row):
            subscription_id = str(row["subscription_id"] or "")
            raw = row["services_json"]
        else:
            subscription_id, raw = str(row[0] or ""), row[1]
        selected = json.loads(raw or "[]")
    except Exception:
        return False
    if not _service_preference_allows(selected, "system", "test"):
        return False
    now = time.time()
    event_id = secrets.token_urlsafe(24)
    dedupe = f"system:test:{device}:{secrets.token_urlsafe(18)}"
    cur = db.execute(
        """INSERT OR IGNORE INTO ness_notification_outbox
           (event_id,dedupe_key,device_id,service,event_type,target_subscription_id,expires_at,state,attempts,next_attempt_at,created_at)
           VALUES(?,?,?,'system','test',?,?,'pending',0,?,?)""",
        (event_id, dedupe, device, subscription_id, now + 300, now, now),
    )
    return cur.rowcount == 1


def _dispatch_once() -> None:
    """Claim and dispatch one event with bounded parallel endpoint fan-out.

    A single-event lease avoids the old failure mode where 20 events were
    leased at once but processed serially, allowing later leases to expire
    before their HTTP requests even began. The per-device subscription cap is
    eight, matching the bounded fan-out worker count below.
    """
    if not _push_configured():
        return
    try:
        from pywebpush import webpush
    except Exception:
        return
    private_key = os.environ.get("NESS_VOIP_VAPID_PRIVATE_KEY", "").strip()
    subject = os.environ.get("NESS_VOIP_VAPID_SUBJECT", "").strip()
    conn = sqlite3.connect(DB_PATH, timeout=3)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=3000")
    try:
        now = time.time()
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE ness_notification_outbox SET state='pending',lease_until=NULL "
            "WHERE state='sending' AND lease_until<=?", (now,)
        )
        row = conn.execute(
            "SELECT * FROM ness_notification_outbox "
            "WHERE state='pending' AND next_attempt_at<=? AND expires_at>? "
            "ORDER BY created_at LIMIT 1", (now, now)
        ).fetchone()
        event = None
        if row:
            claimed = conn.execute(
                "UPDATE ness_notification_outbox SET state='sending',attempts=attempts+1,lease_until=? "
                "WHERE event_id=? AND state='pending'",
                (now + _PUSH_EVENT_LEASE_SECONDS, row["event_id"]),
            )
            if claimed.rowcount == 1:
                event = dict(row)
        conn.commit()

        if event:
            target_subscription_id = str(event.get("target_subscription_id") or "")
            if target_subscription_id:
                subs = conn.execute(
                    "SELECT * FROM ness_push_subscriptions WHERE device_id=? AND subscription_id=? AND revoked_at IS NULL",
                    (event["device_id"], target_subscription_id),
                ).fetchall()
            else:
                subs = conn.execute(
                    "SELECT * FROM ness_push_subscriptions WHERE device_id=? AND revoked_at IS NULL",
                    (event["device_id"],),
                ).fetchall()
            sent_rows = conn.execute(
                "SELECT subscription_id FROM ness_notification_attempts "
                "WHERE event_id=? AND outcome='sent'", (event["event_id"],)
            ).fetchall()
            already_sent = {str(item[0]) for item in sent_rows}
            any_sent = bool(already_sent)
            any_failed = False
            eligible = []
            for sub in subs:
                subscription_id = str(sub["subscription_id"])
                if subscription_id in already_sent:
                    continue
                try:
                    selected = json.loads(sub["services_json"] or "[]")
                except Exception:
                    selected = []
                if not _service_preference_allows(selected, event["service"], event["event_type"]):
                    continue
                if not _endpoint_allowed(sub["endpoint"]):
                    eligible.append((subscription_id, sub["endpoint"], "gone", None, True))
                    continue
                eligible.append((subscription_id, sub["endpoint"], None, None, False))

            payload = json.dumps({
                "type": "suite_event",
                "event_id": event["event_id"],
                "service": event["service"],
                "event_type": event["event_type"],
                "expires_at": int(event["expires_at"]),
            }, separators=(",", ":"))

            def send_to_subscription(item):
                subscription_id, endpoint, pre_outcome, pre_status, revoke = item[:5]
                if pre_outcome:
                    return subscription_id, endpoint, pre_outcome, pre_status, revoke
                outcome, status, revoke = "failed", None, False
                try:
                    response = webpush(
                        subscription_info={
                            "endpoint": endpoint,
                            "keys": {
                                "p256dh": item[5]["p256dh"],
                                "auth": _decrypt_auth_secret(item[5]["auth_secret"]),
                            },
                        },
                        data=payload,
                        vapid_private_key=private_key,
                        vapid_claims={"sub": subject},
                        ttl=max(0, min(3600, int(event["expires_at"] - time.time()))),
                        timeout=_PUSH_HTTP_TIMEOUT_SECONDS,
                    )
                    status = getattr(response, "status_code", 201)
                    if isinstance(status, int) and 200 <= status < 300:
                        outcome = "sent"
                    elif status in (404, 410):
                        outcome, revoke = "gone", True
                except Exception as exc:
                    response = getattr(exc, "response", None)
                    status = getattr(response, "status_code", None)
                    if status in (404, 410):
                        outcome, revoke = "gone", True
                return subscription_id, endpoint, outcome, status, revoke

            # At most eight active subscriptions can exist per device. Sending
            # them concurrently keeps one event well inside its 60 s lease,
            # while preventing unbounded thread or request fan-out.
            pending = []
            with ThreadPoolExecutor(max_workers=_PUSH_MAX_CONCURRENT_ENDPOINTS,
                                    thread_name_prefix="ness-push-endpoint") as pool:
                future_map = {}
                for item in eligible:
                    if item[2] is not None:
                        pending.append(send_to_subscription(item + (None,)))
                    else:
                        sub = next(entry for entry in subs if str(entry["subscription_id"]) == item[0])
                        future = pool.submit(send_to_subscription, item + (sub,))
                        future_map[future] = item
                for future in as_completed(future_map):
                    try:
                        pending.append(future.result())
                    except Exception:
                        item = future_map[future]
                        pending.append((item[0], item[1], "failed", None, False))

            # Persist each endpoint outcome before finalizing the outbox record.
            # A crash between provider acceptance and this commit can still
            # cause an at-least-once duplicate; the stable event tag replaces
            # duplicate UI notifications rather than claiming exactly-once.
            for subscription_id, endpoint, outcome, status, revoke in pending:
                stamp = time.time()
                if outcome == "sent":
                    any_sent = True
                    conn.execute(
                        "UPDATE ness_push_subscriptions SET last_success_at=?,updated_at=? "
                        "WHERE subscription_id=?", (stamp, stamp, subscription_id)
                    )
                elif outcome == "failed":
                    any_failed = True
                if revoke:
                    conn.execute(
                        "UPDATE ness_push_subscriptions SET revoked_at=?,updated_at=? "
                        "WHERE subscription_id=?", (stamp, stamp, subscription_id)
                    )
                conn.execute(
                    "INSERT INTO ness_notification_attempts "
                    "(event_id,subscription_id,attempted_at,outcome,http_status) VALUES(?,?,?,?,?)",
                    (event["event_id"], subscription_id, stamp, outcome, status),
                )

            # No registered subscriber or no selected service is a terminal
            # no-op, not a retry loop. This outbox is not a durable inbox.
            if not subs or (not any_sent and not any_failed):
                conn.execute(
                    "UPDATE ness_notification_outbox SET state='sent',lease_until=NULL,last_error=NULL "
                    "WHERE event_id=? AND state='sending'", (event["event_id"],)
                )
            elif any_sent and not any_failed:
                conn.execute(
                    "UPDATE ness_notification_outbox SET state='sent',lease_until=NULL,last_error=NULL "
                    "WHERE event_id=? AND state='sending'", (event["event_id"],)
                )
            else:
                attempts = int(event["attempts"]) + 1
                if attempts >= 4:
                    conn.execute(
                        "UPDATE ness_notification_outbox SET state='dead',lease_until=NULL,last_error='delivery attempts exhausted' "
                        "WHERE event_id=? AND state='sending'", (event["event_id"],)
                    )
                else:
                    conn.execute(
                        "UPDATE ness_notification_outbox SET state='pending',lease_until=NULL,next_attempt_at=?,last_error='delivery failed' "
                        "WHERE event_id=? AND state='sending'",
                        (time.time() + min(60, 2 ** attempts), event["event_id"])
                    )
            conn.commit()

        cleanup = time.time()
        conn.execute(
            "UPDATE ness_notification_outbox SET state='expired',lease_until=NULL "
            "WHERE state IN ('pending','sending') AND expires_at<=?", (cleanup,)
        )
        conn.execute(
            "DELETE FROM ness_notification_outbox WHERE state IN ('sent','expired','dead') AND created_at<?",
            (cleanup - 14 * 86400,)
        )
        conn.execute("DELETE FROM ness_notification_attempts WHERE attempted_at<?", (cleanup - 14 * 86400,))
        conn.execute(
            "DELETE FROM ness_push_subscriptions WHERE revoked_at IS NOT NULL AND revoked_at<?",
            (cleanup - 30 * 86400,)
        )
        conn.commit()
    except Exception as exc:
        try:
            conn.rollback()
        except Exception:
            pass
        print(f"[NESS PUSH] dispatcher error: {type(exc).__name__}")
    finally:
        conn.close()


def _start_dispatcher() -> None:
    global _worker_started
    with _worker_lock:
        if _worker_started:
            return
        _worker_started = True
    def loop():
        while True:
            try:
                _dispatch_once()
            except Exception:
                pass
            time.sleep(2.0)
    threading.Thread(target=loop, name="ness-suite-push", daemon=True).start()


def register(app, deps: dict) -> None:
    global _deps
    _deps = deps
    init_schema()
    _mount_routes(app)
    # No idle thread when Push is not deployable/configured. Environment is
    # process-scoped; configure VAPID and restart workers to enable delivery.
    if _push_configured():
        _start_dispatcher()


def _mount_routes(app) -> None:
    request = _deps["request"]
    jsonify = _deps["jsonify"]

    @app.route("/api/notifications/config", methods=["GET"])
    def notification_config():
        public_key = os.environ.get("NESS_VOIP_VAPID_PUBLIC_KEY", "").strip()
        configured = _push_configured()
        return jsonify({
            "success": True,
            "supported": configured,
            "public_key": public_key if configured else None,
            "transport": "web-push",
            "scope": "browser-pwa",
            "native_service_notifications": False,
            "native_call_alerts": "managed-separately-in-ness-voice",
            "services": [
                {"id": "tempmail", "label": "NESS TempMail", "event": "New message delivered", "description": "When a new email is stored in a mailbox linked to this device."},
                {"id": "burn", "label": "NESS Burn", "event": "Share accessed", "description": "When a recipient claims a download from one of your Burn shares."},
                {"id": "pay", "label": "NESS Pay", "event": "Payment confirmed", "description": "When an invoice payment is verified on-chain and committed as paid."},
                {"id": "ssh", "label": "SSH Access", "event": "Key or license activated", "description": "When an SSH key activation or paid access license is committed."},
                {"id": "storage", "label": "NESS Storage", "event": "Private object created", "description": "When a new private storage object is successfully committed to your workspace."},
                {"id": "wormhole", "label": "NESS Wormhole", "event": "Tool access activated", "description": "When a paid Wormhole tool license is activated or extended."},
            ],
        })

    @app.route("/api/notifications/subscribe", methods=["POST"])
    def notification_subscribe():
        device_id = (request.headers.get("X-Device-Id") or "").strip()
        if not _DEVICE_RE.fullmatch(device_id):
            return jsonify({"success": False, "error": "A valid NESS device identifier is required."}), 400
        if not _push_configured():
            return jsonify({"success": False, "error": "Push notifications are not configured by the operator."}), 503
        body = request.get_json(silent=True) or {}
        sub = body.get("subscription") if isinstance(body, dict) else None
        if not isinstance(sub, dict):
            return jsonify({"success": False, "error": "Invalid browser subscription."}), 400
        endpoint = str(sub.get("endpoint") or "")
        keys = sub.get("keys") if isinstance(sub.get("keys"), dict) else {}
        p256dh = str(keys.get("p256dh") or "")
        auth_secret = str(keys.get("auth") or "")
        if len(endpoint) > 2048 or not _endpoint_allowed(endpoint) or not (32 <= len(p256dh) <= 200) or not (16 <= len(auth_secret) <= 100):
            return jsonify({"success": False, "error": "Unsupported or invalid browser push subscription."}), 400
        try:
            p256dh_bytes = _b64u_decode(p256dh)
            auth_bytes = _b64u_decode(auth_secret)
            if (_b64u_encode(p256dh_bytes) != p256dh or _b64u_encode(auth_bytes) != auth_secret
                    or len(p256dh_bytes) != 65 or p256dh_bytes[0] != 4 or len(auth_bytes) != 16):
                raise ValueError("Invalid or non-canonical Web Push key encoding")
            from cryptography.hazmat.primitives.asymmetric import ec
            ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), p256dh_bytes)
            encrypted_secret = _encrypt_auth_secret(auth_secret)
        except Exception:
            return jsonify({"success": False, "error": "Could not validate or protect the subscription."}), 400
        services = body.get("services", [])
        if not isinstance(services, list) or len(services) > len(_ALLOWED_SERVICES):
            return jsonify({"success": False, "error": "Invalid notification preferences."}), 400
        selected = sorted(set(str(s).lower() for s in services if str(s).lower() in _ALLOWED_SERVICES))
        if len(selected) != len(set(str(s).lower() for s in services)):
            # Reject unknown values rather than silently enabling or changing them.
            return jsonify({"success": False, "error": "Unknown notification service preference."}), 400
        rate_global = _deps.get("_rate_global")
        rate_ok = _deps.get("_rate_ok")
        if rate_global and not rate_global("suite_push_subscribe", limit=120, window=60):
            return jsonify({"success": False, "error": "Notification service is busy."}), 503
        if rate_ok and not rate_ok(f"suite_push_subscribe:{device_id}", limit=8, window=3600):
            return jsonify({"success": False, "error": "Too many notification setting changes. Try later."}), 429
        now = time.time()
        sid = secrets.token_urlsafe(18)
        db = _deps["get_db"]()
        try:
            db.execute("BEGIN IMMEDIATE")
            active = int(db.execute("SELECT COUNT(*) FROM ness_push_subscriptions WHERE device_id=? AND revoked_at IS NULL", (device_id,)).fetchone()[0])
            existing = db.execute("SELECT 1 FROM ness_push_subscriptions WHERE endpoint=? AND device_id=? AND revoked_at IS NULL", (endpoint, device_id)).fetchone()
            if not existing and active >= 8:
                db.rollback()
                return jsonify({"success": False, "error": "This device has reached the eight-subscription limit."}), 409
            db.execute("UPDATE ness_push_subscriptions SET revoked_at=?,updated_at=? WHERE endpoint=? AND device_id<>? AND revoked_at IS NULL", (now, now, endpoint, device_id))
            db.execute("""INSERT INTO ness_push_subscriptions
                (subscription_id,device_id,endpoint,p256dh,auth_secret,services_json,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(endpoint) DO UPDATE SET device_id=excluded.device_id,p256dh=excluded.p256dh,
                auth_secret=excluded.auth_secret,services_json=excluded.services_json,updated_at=excluded.updated_at,revoked_at=NULL""",
                (sid, device_id, endpoint, p256dh, encrypted_secret, json.dumps(selected), now, now))
            db.commit()
        except sqlite3.Error:
            db.rollback()
            return jsonify({"success": False, "error": "Could not register this device."}), 500
        return jsonify({"success": True, "registered": True, "services": selected})

    @app.route("/api/notifications/status", methods=["POST"])
    def notification_status():
        rate_global = _deps.get("_rate_global")
        rate_ok = _deps.get("_rate_ok")
        if rate_global and not rate_global("suite_push_status", limit=300, window=60):
            return jsonify({"success": False, "error": "Notification status service is busy."}), 503
        if rate_ok and not rate_ok("suite_push_status", limit=120, window=60):
            return jsonify({"success": False, "error": "Too many notification status checks."}), 429
        device_id = (request.headers.get("X-Device-Id") or "").strip()
        if not _DEVICE_RE.fullmatch(device_id):
            return jsonify({"success": False, "error": "A valid NESS device identifier is required."}), 400
        body = request.get_json(silent=True) or {}
        endpoint = str(body.get("endpoint") or "")[:2048] if isinstance(body, dict) else ""
        db = _deps["get_db"]()
        rows = db.execute("SELECT endpoint,services_json FROM ness_push_subscriptions WHERE device_id=? AND revoked_at IS NULL", (device_id,)).fetchall()
        current = next((r for r in rows if endpoint and r["endpoint"] == endpoint), None)
        services = []
        if current:
            try:
                services = json.loads(current["services_json"] or "[]")
            except Exception:
                services = []
        return jsonify({"success": True, "registered": bool(rows), "endpoint_registered": bool(current),
                        "services": services, "devices": len(rows), "transport_configured": _push_configured()})

    @app.route("/api/notifications/test", methods=["POST"])
    def notification_test():
        rate_global = _deps.get("_rate_global")
        rate_ok = _deps.get("_rate_ok")
        if rate_global and not rate_global("suite_push_test", limit=60, window=60):
            return jsonify({"success": False, "error": "Notification test service is busy."}), 503
        rate_key = _deps.get("_rate_key")
        if rate_ok and rate_key and not rate_ok(rate_key("suite_push_test"), limit=6, window=3600):
            return jsonify({"success": False, "error": "Too many test notifications from this network."}), 429
        device_id = (request.headers.get("X-Device-Id") or "").strip()
        if not _DEVICE_RE.fullmatch(device_id):
            return jsonify({"success": False, "error": "A valid NESS device identifier is required."}), 400
        if rate_ok and not rate_ok(f"suite_push_test:{device_id}", limit=3, window=3600):
            return jsonify({"success": False, "error": "The test notification limit has been reached for this device."}), 429
        if not _push_configured():
            return jsonify({"success": False, "error": "The operator has not configured the Web Push transport."}), 503
        body = request.get_json(silent=True) or {}
        endpoint = str(body.get("endpoint") or "")[:2048] if isinstance(body, dict) else ""
        if not endpoint or not _endpoint_allowed(endpoint):
            return jsonify({"success": False, "error": "A valid active browser subscription is required."}), 400
        db = _deps["get_db"]()
        try:
            db.execute("BEGIN IMMEDIATE")
            queued = enqueue_test_notification(db, device_id, endpoint)
            if not queued:
                db.rollback()
                return jsonify({"success": False, "error": "Enable at least one service alert on this browser before sending a test."}), 409
            db.commit()
        except sqlite3.Error:
            db.rollback()
            return jsonify({"success": False, "error": "Could not queue the test notification."}), 500
        return jsonify({"success": True, "queued": True, "delivery": "pending", "expires_in_seconds": 300}), 202

    @app.route("/api/notifications/unsubscribe", methods=["POST"])
    def notification_unsubscribe():
        rate_global = _deps.get("_rate_global")
        rate_ok = _deps.get("_rate_ok")
        if rate_global and not rate_global("suite_push_unsubscribe", limit=120, window=60):
            return jsonify({"success": False, "error": "Notification service is busy."}), 503
        if rate_ok and not rate_ok("suite_push_unsubscribe", limit=60, window=3600):
            return jsonify({"success": False, "error": "Too many notification setting changes. Try later."}), 429
        device_id = (request.headers.get("X-Device-Id") or "").strip()
        if not _DEVICE_RE.fullmatch(device_id):
            return jsonify({"success": False, "error": "A valid NESS device identifier is required."}), 400
        body = request.get_json(silent=True) or {}
        endpoint = str(body.get("endpoint") or "")[:2048] if isinstance(body, dict) else ""
        if not endpoint or len(endpoint) > 2048 or not _endpoint_allowed(endpoint):
            return jsonify({"success": False, "error": "Invalid subscription endpoint."}), 400
        db = _deps["get_db"]()
        now = time.time()
        db.execute("UPDATE ness_push_subscriptions SET revoked_at=?,updated_at=? WHERE device_id=? AND endpoint=? AND revoked_at IS NULL",
                   (now, now, device_id, endpoint))
        db.commit()
        return jsonify({"success": True, "revoked": True})
