"""[hub] mesh.py: Skywire owner/guest rules (the live HTTP checks are tests/mesh-live-test.sh)."""
import importlib
import json
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

A = "02" + "a" * 64
B = "03" + "b" * 64
# Skywire's own published example: this key is aka2cawi....skynet (README of skycoin/skywire)
SKY_PK = "0281a102c82820e811368c8d028cf11b1a985043b726b1bcdb8fce89b27384b2cb"
SKY_NAME = "aka2cawifaqoqejwrsgqfdhrdmnjqucdw4tldpg3r7hitmttqszmw.skynet"


def _mesh(tmp_path, monkeypatch):
    monkeypatch.setenv("MESH_STATE_PATH", str(tmp_path / "mesh_peers.json"))
    monkeypatch.setenv("SUITE_MESH_PORT", "46603")
    import mesh
    return importlib.reload(mesh)


def test_skynet_name_matches_skywire(tmp_path, monkeypatch):
    m = _mesh(tmp_path, monkeypatch)
    assert m.skynet_name(SKY_PK) == SKY_NAME
    assert len(SKY_NAME.split(".")[0]) <= 63            # a valid DNS label; hex (66) is not
    assert m.links(SKY_PK)["browser"] == f"https://skywire.dev/?skynet={SKY_NAME}:46603/mesh&kiosk=1"


def test_owner_code_single_use_and_hashed(tmp_path, monkeypatch):
    m = _mesh(tmp_path, monkeypatch)
    c = m.new_code("owner")["code"]
    raw = (tmp_path / "mesh_peers.json").read_text()
    assert c not in raw                                  # stored as a hash only
    assert stat.S_IMODE(os.stat(tmp_path / "mesh_peers.json").st_mode) == 0o600
    assert m.redeem(c, A) == "owner"
    assert m.redeem(c, B) is None                        # used up
    assert m.role_of(A) == "owner" and m.role_of(B) is None


def test_guest_and_owner_precedence(tmp_path, monkeypatch):
    m = _mesh(tmp_path, monkeypatch)
    assert m.redeem(m.new_code("owner")["code"], A) == "owner"
    assert m.redeem(m.new_code("guest")["code"], A) == "owner"   # an owner stays owner
    assert m.redeem(m.new_code("guest")["code"], B) == "guest"
    assert m.revoke(B) and m.role_of(B) is None


def test_expired_and_malformed(tmp_path, monkeypatch):
    m = _mesh(tmp_path, monkeypatch)
    c = m.new_code("owner")["code"]
    data = json.loads((tmp_path / "mesh_peers.json").read_text())
    for v in data["codes"].values():
        v["exp"] = 1                                     # long expired
    (tmp_path / "mesh_peers.json").write_text(json.dumps(data))
    assert m.redeem(c, A) is None
    assert m.redeem(m.new_code("owner")["code"], "04" + "a" * 64) is None   # not a compressed key
    assert m.redeem("x" * 65, A) is None


def test_listener_refuses_without_key_and_never_looks_loopback(tmp_path, monkeypatch):
    m = _mesh(tmp_path, monkeypatch)
    seen = {}

    def app(environ, start_response):
        seen.update(environ)
        start_response("200 OK", [])
        return [b"ok"]

    status = {}
    def sr(s, h):
        status["s"] = s

    assert m.MeshListener(app)({"REMOTE_ADDR": "127.0.0.1"}, sr) and status["s"].startswith("403")
    env = {"REMOTE_ADDR": "127.0.0.1", "HTTP_X_SKYWIRE_REMOTE_PK": A.upper(), "HTTP_X_FORWARDED_FOR": "127.0.0.1"}
    m.MeshListener(app)(env, sr)
    assert seen["REMOTE_ADDR"] == "100::" and seen["ness.mesh_pk"] == A
    assert "HTTP_X_FORWARDED_FOR" not in seen and "HTTP_X_SKYWIRE_REMOTE_PK" not in seen
    seen.clear()
    m.StripMeshHeader(app)({"REMOTE_ADDR": "127.0.0.1", "HTTP_X_SKYWIRE_REMOTE_PK": A}, sr)
    assert "HTTP_X_SKYWIRE_REMOTE_PK" not in seen and not seen.get("ness.mesh")
