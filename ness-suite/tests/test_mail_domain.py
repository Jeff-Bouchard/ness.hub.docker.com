"""[hub] No address on a domain that is not the owner's own."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SUITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SUITE))
import config  # noqa: E402

ASK = """
import app, console, json
c = app.app.test_client()
here = {"REMOTE_ADDR": "198.51.100.77"}
print(json.dumps({
    "domain": app.DOMAIN,
    "free": c.post("/api/mailbox", data={"plan": "free"}, environ_overrides=here).get_json().get("error", ""),
    "pay": c.post("/api/payment/intent", data={"product": "mail", "plan": "flash"}, environ_overrides=here).status_code,
    "burn": c.post("/api/payment/intent", data={"product": "burn", "plan": "nothing"}, environ_overrides=here).status_code,
    "made": app._build_address({"custom_address": False})[0] if not app.DOMAIN else "",
    "page": '"DOMAIN": ""' in c.get("/").get_data(as_text=True),
}))
app.start_smtp_server()
"""


@pytest.mark.parametrize("name", [None, "", "ourdomain.com", "mail.example.com", "yourdomain.com", "a@b.com", "localhost",
                                  "x.test", "bad domain.com", "-a.com", "http://a.com", "a.com/x", "1.2.3.4"])
def test_a_domain_that_is_not_ones_own_counts_as_none(name):
    assert config._mail_domain(name) == ""


@pytest.mark.parametrize("name,want", [("ness.cx", "ness.cx"), ("Mail.Ness.CX.", "mail.ness.cx"), ("redteam.local", "redteam.local"),
                                       ("xn--caf-dma.fr", "xn--caf-dma.fr"), ("myourdomain.com", "myourdomain.com")])
def test_ones_own_domain_is_kept(name, want):
    assert config._mail_domain(name) == want


def run(tmp_path, **env):
    import json
    base = {k: v for k, v in os.environ.items() if k != "MAIL_DOMAIN"}
    out = subprocess.run([sys.executable, "-c", ASK], cwd=SUITE, capture_output=True, text=True, timeout=60,
                         env={**base, "DB_PATH": str(tmp_path / "t.db"), "PYTHONDONTWRITEBYTECODE": "1", **env})
    assert out.returncode == 0, out.stderr[-2000:]
    line = next(x for x in out.stdout.splitlines() if x.startswith('{"domain"'))
    return json.loads(line), out.stdout


def test_without_a_domain_no_address_is_made_and_nobody_pays(tmp_path):
    got, log = run(tmp_path)
    assert got["domain"] == "" and "domain name of your own" in got["free"]
    assert got["pay"] == 503 and got["made"] is None and got["page"]
    assert got["burn"] == 400            # the other products go on
    assert "mail is off" in log and "Listening" not in log
