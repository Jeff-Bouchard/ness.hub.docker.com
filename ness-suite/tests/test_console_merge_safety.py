import os
from types import SimpleNamespace
import console


def request(remote="127.0.0.1", host="127.0.0.1:46601", headers=None):
    return SimpleNamespace(remote_addr=remote, host=host, headers=headers or {})


def test_console_controls_default_closed(monkeypatch):
    monkeypatch.delenv("CONSOLE_CONTROL", raising=False)
    assert console._control_allowed(request()) is False


def test_console_control_rejects_forwarded_loopback(monkeypatch):
    monkeypatch.setenv("CONSOLE_CONTROL", "1")
    assert console._control_allowed(request(headers={"X-Forwarded-For": "127.0.0.1"})) is False


def test_console_control_requires_loopback_host(monkeypatch):
    monkeypatch.setenv("CONSOLE_CONTROL", "1")
    assert console._control_allowed(request(host="evil.example:46601")) is False


def test_console_control_requires_loopback_peer(monkeypatch):
    monkeypatch.setenv("CONSOLE_CONTROL", "1")
    assert console._control_allowed(request(remote="192.168.1.2")) is False


def test_local_probe_requires_loopback_host_not_just_loopback_peer():
    # DNS rebinding: the TCP peer is loopback, but the Host is attacker-controlled.
    assert console._is_local_request(request(remote="127.0.0.1", host="rebind.attacker.example:46601")) is False
    assert console._is_local_request(request(remote="127.0.0.1", host="127.0.0.1:46601")) is True


def test_local_probe_accepts_ipv6_loopback_host():
    assert console._is_local_request(request(remote="::1", host="[::1]:46601")) is True


def test_console_control_unknown_value_is_fail_closed(monkeypatch):
    monkeypatch.setenv("CONSOLE_CONTROL", "enabled-ish")
    assert console._control_allowed(request()) is False


def test_console_control_requires_explicit_true_value(monkeypatch):
    monkeypatch.setenv("CONSOLE_CONTROL", "1")
    assert console._control_allowed(request()) is True


def test_smtp_is_not_offered_without_a_domain_of_ones_own(monkeypatch):
    monkeypatch.setattr(console, "MAIL_DOMAIN", "")
    assert console._controls({"smtp_available": True})["tempmail"]["start"] is False


def test_smtp_stop_is_not_advertised_until_lifecycle_exists(monkeypatch):
    monkeypatch.setattr(console, "MAIL_DOMAIN", "mail.ness.cx")
    controls = console._controls({"smtp_available": True})
    assert controls["tempmail"]["start"] is True
    assert controls["tempmail"]["stop"] is False


class _FakeResponse(dict):
    def __init__(self, payload):
        super().__init__(payload)
        self.headers = {}

    @property
    def payload(self):
        return dict(self)


class _FakeApp:
    def __init__(self):
        self.routes = {}
        self.before = None

    def before_request(self, fn):
        self.before = fn
        return fn

    def route(self, path, methods=None):
        def decorator(fn):
            self.routes[path] = fn
            return fn
        return decorator


class _MutableRequest:
    def __init__(self):
        self.remote_addr = "127.0.0.1"
        self.host = "rebind.attacker.example:46601"
        self.headers = {}
        self.args = {}
        self.path = "/api/console/status"

    def get_json(self, silent=False):
        return {}


def test_status_endpoint_does_not_probe_on_dns_rebinding(monkeypatch):
    req = _MutableRequest()
    app = _FakeApp()
    monkeypatch.setattr(console, "_install_tee", lambda: None)
    monkeypatch.setattr(console, "_detect", lambda _deps: (_ for _ in ()).throw(AssertionError("probe executed")))
    console._cache["data"] = None
    console.register(app, {
        "jsonify": _FakeResponse,
        "request": req,
        "_rate_ok": lambda *args, **kwargs: True,
        "_rate_key": lambda name: name,
        "smtp_available": False,
    })

    response = app.routes["/api/console/status"]()
    assert response.payload["probes"] is False
    assert response.payload["components"] == {}
    assert response.headers["Cache-Control"].startswith("no-store")


def _real_gateway():
    with open("/proc/net/route", encoding="ascii") as fh:
        for line in fh.readlines()[1:]:
            f = line.split()
            if f[1] == "00000000" and f[2] != "00000000":
                g = int(f[2], 16)
                return ".".join(str((g >> (8 * i)) & 0xFF) for i in range(4))
    return None


def test_docker_gateway_trusted_only_when_opted_in(monkeypatch):
    import pytest
    gw = _real_gateway() if os.path.exists("/proc/net/route") else None
    if not gw:
        pytest.skip("no default route on this machine")
    console._GATEWAY_CACHE.update(t=0.0, ip=None)
    monkeypatch.delenv("CONSOLE_TRUST_DOCKER_GATEWAY", raising=False)
    assert console._is_local_request(request(remote=gw)) is False
    monkeypatch.setenv("CONSOLE_TRUST_DOCKER_GATEWAY", "1")
    console._GATEWAY_CACHE.update(t=0.0, ip=None)
    assert console._is_local_request(request(remote=gw)) is True
    # still refused: foreign Host (DNS rebinding) or a forwarding header
    assert console._is_local_request(request(remote=gw, host="evil.example:46601")) is False
    assert console._is_local_request(request(remote=gw, headers={"X-Forwarded-For": "1.2.3.4"})) is False
    # any other peer on that network is not the host
    assert console._is_local_request(request(remote="10.255.255.254")) is False
    console._GATEWAY_CACHE.update(t=0.0, ip=None)


def test_lan_console_only_when_configured(monkeypatch):
    lan = "192.168.1.50:46601"
    monkeypatch.delenv("CONSOLE_TRUST_LAN", raising=False)
    monkeypatch.delenv("CONSOLE_LAN_HOSTS", raising=False)
    assert console._is_local_request(request(remote="192.168.1.20", host=lan)) is False


def test_lan_console_rules(monkeypatch):
    monkeypatch.setenv("CONSOLE_TRUST_LAN", "192.168.1.0/24")
    monkeypatch.setenv("CONSOLE_LAN_HOSTS", "192.168.1.50,rpi3b,rpi3b.local")
    ok = lambda **kw: console._is_local_request(request(**kw))
    # a laptop on the same LAN, addressing the Pi by IP or by name
    assert ok(remote="192.168.1.20", host="192.168.1.50:46601") is True
    assert ok(remote="192.168.1.20", host="rpi3b.local:46601") is True
    assert ok(remote="192.168.1.20", host="RPI3B:46601") is True
    # DNS rebinding: a LAN browser on an attacker's page names the attacker's domain
    assert ok(remote="192.168.1.20", host="rebind.attacker.example:46601") is False
    # a peer outside the subnet, even naming the Pi correctly
    assert ok(remote="192.168.2.20", host="192.168.1.50:46601") is False
    assert ok(remote="203.0.113.9", host="192.168.1.50:46601") is False
    # through a proxy: refused whoever it claims to be
    assert ok(remote="192.168.1.20", host="192.168.1.50:46601", headers={"X-Forwarded-For": "192.168.1.20"}) is False
    # the Pi itself still works on loopback, and on its LAN name
    assert ok(remote="127.0.0.1", host="127.0.0.1:46601") is True
    assert ok(remote="127.0.0.1", host="192.168.1.50:46601") is True


def test_lan_trust_refuses_public_or_wide_subnets(monkeypatch):
    monkeypatch.setenv("CONSOLE_LAN_HOSTS", "203.0.113.5")
    for cidr in ("203.0.113.0/24", "0.0.0.0/0", "10.0.0.0/8", "not-a-cidr"):
        monkeypatch.setenv("CONSOLE_TRUST_LAN", cidr)
        assert console._lan_trust() == (None, set()), cidr
        assert console._is_local_request(request(remote="203.0.113.9", host="203.0.113.5:46601")) is False


def test_docker_gateway_never_trusted_with_a_lan_host(monkeypatch):
    import pytest
    gw = _real_gateway() if os.path.exists("/proc/net/route") else None
    if not gw:
        pytest.skip("no default route on this machine")
    monkeypatch.setenv("CONSOLE_TRUST_DOCKER_GATEWAY", "1")
    monkeypatch.setenv("CONSOLE_TRUST_LAN", "192.168.1.0/24")
    monkeypatch.setenv("CONSOLE_LAN_HOSTS", "192.168.1.50,rpi3b,rpi3b.local")
    console._GATEWAY_CACHE.update(t=0.0, ip=None)
    # another container dialing the published LAN address arrives as the gateway
    assert console._is_local_request(request(remote=gw, host="192.168.1.50:46601")) is False
    assert console._is_local_request(request(remote=gw, host="127.0.0.1:46601")) is True
    console._GATEWAY_CACHE.update(t=0.0, ip=None)
