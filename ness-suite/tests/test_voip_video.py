"""NESS Voice video calling: camera with audio-only fallback, remote/local video, camera toggle, LAN HTTPS."""
import os
import ssl

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(HERE, rel), encoding="utf-8") as handle:
        return handle.read()


def test_client_requests_camera_and_falls_back_to_audio_only():
    js = _read("static/js/voip.js")
    assert "video: { width: { ideal: 1280 }" in js
    assert "video: false" in js                     # audio-only fallback stays
    assert "offerToReceiveVideo: true" in js
    assert 'addTransceiver("video", { direction: "recvonly" })' in js


def test_call_panel_has_video_stage_and_camera_toggle():
    html = _read("templates/voip.html")
    for element_id in ("call-video-stage", "remote-video", "local-video", "camera-toggle", "remote-audio"):
        assert f'id="{element_id}"' in html
    assert '<video id="remote-video" autoplay playsinline muted' in html   # sound only via #remote-audio


def test_https_listener_makes_a_self_signed_cert(tmp_path, monkeypatch):
    import tls_listener
    monkeypatch.setattr(tls_listener, "TLS_DIR", tmp_path)
    monkeypatch.delenv("HTTPS_CERT", raising=False)
    monkeypatch.delenv("HTTPS_KEY", raising=False)
    cert, key = tls_listener.cert_paths()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(cert), str(key))
    monkeypatch.setenv("HTTPS_PORT", "0")
    assert tls_listener.start(object()) == 0      # off unless HTTPS_PORT is set


def test_https_listener_lists_overlay_addresses_and_brackets_ipv6(tmp_path, monkeypatch):
    import tls_listener
    assert tls_listener.url_host("200:1234::1") == "[200:1234::1]"
    assert tls_listener.url_host("10.0.0.5") == "10.0.0.5"
    assert not tls_listener._usable("fe80::1")          # link-local: useless to another machine
    assert tls_listener._usable("200:abcd::1")          # Yggdrasil
    monkeypatch.setattr(tls_listener, "TLS_DIR", tmp_path)
    monkeypatch.delenv("HTTPS_CERT", raising=False)
    monkeypatch.delenv("HTTPS_KEY", raising=False)
    monkeypatch.setattr(tls_listener, "lan_addresses", lambda: ["127.0.0.1"])
    cert, _ = tls_listener.cert_paths()
    first = cert.read_bytes()
    assert tls_listener.cert_paths()[0].read_bytes() == first          # same addresses: kept
    monkeypatch.setattr(tls_listener, "lan_addresses", lambda: ["127.0.0.1", "200:abcd::1"])
    assert tls_listener.cert_paths()[0].read_bytes() != first          # new overlay address: remade
