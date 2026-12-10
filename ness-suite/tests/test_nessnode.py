"""nessnode.allowed: the endpoints a Skywire tab wallet may reach on this box's NESS node."""

import nessnode


def test_wallet_reads_and_inject_pass():
    for method, path in [("GET", "/api/v1/health"), ("GET", "/api/v1/outputs"), ("POST", "/api/v1/outputs"),
                         ("GET", "/api/v1/balance"), ("GET", "/api/v1/csrf"), ("POST", "/api/v1/injectTransaction"),
                         ("POST", "/api/v2/transaction/verify"), ("POST", "/api/v2/address/verify"),
                         ("GET", "/api/v1/pendingTxs"), ("GET", "/api/v1/blockchain/metadata")]:
        assert nessnode.allowed(method, path), (method, path)


def test_wallet_seed_network_storage_never_pass():
    for method, path in [("GET", "/api/v1/wallets"), ("GET", "/api/v1/wallet/seed"), ("POST", "/api/v1/wallet/create"),
                         ("POST", "/api/v1/wallet/transaction"), ("POST", "/api/v1/network/connection/disconnect"),
                         ("GET", "/api/v2/data"), ("POST", "/api/v1/resendUnconfirmedTxns"),
                         ("GET", "/api/v1/injectTransaction"), ("GET", "/api/v1/../v1/wallets"),
                         ("GET", "/api/v3/health"), ("DELETE", "/api/v1/health"), ("GET", "/gui/")]:
        assert not nessnode.allowed(method, path), (method, path)


def test_mode_defaults_to_paired(monkeypatch):
    for value, want in [("", "paired"), ("open", "open"), ("OFF", "off"), ("everyone", "paired")]:
        monkeypatch.setenv("NESS_WALLET_MESH", value)
        assert nessnode.mode() == want
