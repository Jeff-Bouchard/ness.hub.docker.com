"""[hub] door.py: the port behind an app store's login. Encrypted visits from the machine itself, nobody else."""
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import door  # noqa: E402

HERE = "172.30.0.1"


def visit(app=None, **env):
    seen, out = {}, {}

    def inner(environ, start_response):
        seen.update(environ)
        start_response("200 OK", [])
        return [b"SUITE"]

    base = {"REQUEST_METHOD": "GET", "PATH_INFO": "/console", "REMOTE_ADDR": HERE, "HTTP_HOST": "umbrel.local:46601",
            "HTTP_X_FORWARDED_PROTO": "https", "wsgi.url_scheme": "http", "wsgi.input": io.BytesIO()}
    base.update(env)
    base = {k: v for k, v in base.items() if v is not None}
    body = b"".join(door.DoorListener(app or inner, address=lambda: HERE)(base, lambda s, h: out.update(status=s, headers=dict(h))))
    return out["status"][:3], body, seen, out.get("headers", {})


def test_encrypted_visit_after_the_login_gets_in():
    status, body, seen, _ = visit()
    assert (status, body) == ("200", b"SUITE")
    assert seen["ness.door"] is True and seen["wsgi.url_scheme"] == "https" and seen["REMOTE_ADDR"] == door.VISITOR


@pytest.mark.parametrize("proto", [None, "", "http", "HTTP", "HTTPS", "https,http", "http,https", " https"])
def test_anything_but_encrypted_gets_nothing_of_the_suite(proto):
    status, body, seen, headers = visit(HTTP_X_FORWARDED_PROTO=proto)
    assert status == "403" and b"SUITE" not in body and seen == {}
    assert b'href="https://umbrel.local:46601/"' in body and headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("peer", ["172.30.0.7", "127.0.0.1", "::1", "", "192.168.1.9"])
def test_only_the_machine_itself(peer):
    status, body, seen, _ = visit(REMOTE_ADDR=peer)
    assert status == "403" and b"SUITE" not in body and seen == {}


def test_unknown_machine_address_lets_nobody_in(tmp_path):
    assert door.machine_address(str(tmp_path / "none")) == ""
    out = []
    list(door.DoorListener(lambda e, s: [b"SUITE"], address=lambda: "")(
        {"REMOTE_ADDR": "", "HTTP_X_FORWARDED_PROTO": "https"}, lambda s, h: out.append(s)))
    assert out[0].startswith("403")


def test_machine_address_is_the_default_route(tmp_path):
    f = tmp_path / "route"
    f.write_text("Iface\tDestination\tGateway\nygg0\t00000002\t00000000\neth0\t00000000\t01001EAC\neth0\t00001EAC\t00000000\n")
    assert door.machine_address(str(f)) == "172.30.0.1"


def test_a_visitor_cannot_claim_anything_about_itself():
    _, _, seen, _ = visit(HTTP_X_SKYWIRE_REMOTE_PK="02" + "a" * 64, HTTP_X_FORWARDED_FOR="127.0.0.1", HTTP_X_REAL_IP="127.0.0.1",
                          HTTP_FORWARDED="for=127.0.0.1", HTTP_X_FORWARDED_HOST="localhost", **{"ness.mesh": True, "ness.mesh_pk": "x"})
    assert not [k for k in seen if k.startswith(("HTTP_X_FORWARDED", "ness.mesh")) or k in ("HTTP_X_REAL_IP", "HTTP_FORWARDED", "HTTP_X_SKYWIRE_REMOTE_PK")]


@pytest.mark.parametrize("host", ['a"><script>x</script>', "evil.example/path", "", "a b", "javascript:1:2"])
def test_a_strange_address_is_never_written_into_the_page(host):
    _, body, _, _ = visit(HTTP_X_FORWARDED_PROTO="http", HTTP_HOST=host)
    assert b"href" not in body and b"<script" not in body


def test_french_and_tor():
    _, body, _, _ = visit(HTTP_X_FORWARDED_PROTO="http", HTTP_ACCEPT_LANGUAGE="fr-CA,fr;q=0.9")
    assert "chiffrée".encode() in body
    _, body, _, _ = visit(HTTP_X_FORWARDED_PROTO="http", HTTP_HOST="abc.onion")
    assert b"href" not in body and b"Tor" in body


def test_the_console_knows_its_owner_by_the_door_only(monkeypatch):
    console = pytest.importorskip("console")
    from types import SimpleNamespace as R
    base = {"remote_addr": door.VISITOR, "headers": {}, "host": "umbrel.local:46601"}
    assert console._is_local_request(R(environ={"ness.door": True}, **base)) is True
    assert console._is_local_request(R(environ={}, **base)) is False
    assert console._is_local_request(R(environ={"ness.door": "true"}, **base)) is False


def test_no_door_unless_asked(monkeypatch):
    monkeypatch.delenv("SUITE_DOOR_PORT", raising=False)
    assert door.port() == 0 and door.start_listener(None) is False
    monkeypatch.setenv("SUITE_DOOR_PORT", "80")
    assert door.port() == 0
