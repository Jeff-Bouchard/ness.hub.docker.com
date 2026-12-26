"""python3 -m unittest chain-gate/tests/test_gate.py: the gate before a stand-in for Emercoin Core."""
import base64, http.client, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gate.py")
seen = []


class Core(BaseHTTPRequestHandler):
    def do_POST(self):
        call = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append((call["method"], call["params"], self.headers["Authorization"]))
        r = {"getinfo": {"blocks": 5, "balance": 12.5, "stake": 1}}.get(call["method"], "ok")
        body = json.dumps({"result": r, "error": None, "id": 1}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a): pass


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


class GateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = HTTPServer(("127.0.0.1", 0), Core)
        threading.Thread(target=cls.core.serve_forever, daemon=True).start()
        cls.port, cls.dir = free(), tempfile.mkdtemp(); cls.sock = os.path.join(cls.dir, "gate.sock")
        cls.gate = subprocess.Popen([sys.executable, "-I", GATE], stdout=subprocess.PIPE, env=dict(
            EMERCOIN_PORT_RPC=str(cls.core.server_port), EMERCOIN_RPC_USER="emercoin", EMERCOIN_RPC_PASS="the-wallet-login",
            CHAIN_GATE_PORT=str(cls.port), CHAIN_GATE_TOKEN="t0ken", CHAIN_GATE_WRITES_PER_DAY="3", CHAIN_GATE_SOCKET=cls.sock))
        for _ in range(50):
            try: socket.create_connection(("127.0.0.1", cls.port), 1).close(); break
            except OSError: time.sleep(.1)

    @classmethod
    def tearDownClass(cls):
        cls.gate.terminate(); cls.gate.communicate(); cls.core.shutdown(); cls.core.server_close(); shutil.rmtree(cls.dir)

    def ask(self, method, params=(), token=None, raw=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        if token: headers["Authorization"] = "Basic " + base64.b64encode(("writer:" + token).encode()).decode()
        c.request("POST", "/", raw if raw is not None else json.dumps({"id": 7, "method": method, "params": list(params)}), headers)
        r = c.getresponse(); body = json.loads(r.read()); c.close()
        return r.status, body

    def refused(self, *a, **k):
        before = len(seen)
        status, body = self.ask(*a, **k)
        self.assertIn(status, (400, 403), body); self.assertEqual(len(seen), before, "it reached Core")

    def test_reading(self):
        self.assertEqual(self.ask("name_show", ["dpo:PrivateNESS.Network"])[1], {"result": "ok", "error": None, "id": 7})
        self.assertEqual(self.ask("name_filter", ["^dpo:", 0, 0, 0, "", ""])[0], 200)
        self.assertEqual([self.ask(m)[0] for m in ("name_mempool", "getconnectioncount")], [200, 200])
        self.assertIn(b"the-wallet-login", base64.b64decode(seen[-1][2][6:]))

    def test_the_file_reads_and_never_writes(self):
        def ask(call, token):
            with socket.socket(socket.AF_UNIX) as s:
                s.connect(self.sock); body = json.dumps(call)
                s.sendall(("POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Basic %s\r\nContent-Length: %d\r\n\r\n%s" % (
                    base64.b64encode(("writer:" + token).encode()).decode(), len(body), body)).encode())
                return s.makefile().readline().split()[1]
        self.assertEqual(ask({"method": "name_show", "params": ["ssh:anna"]}, "t0ken"), "200")
        self.assertEqual(ask({"method": "name_new", "params": ["ssh:anna", "x", 1]}, "t0ken"), "403")

    def test_no_balance(self):
        self.assertEqual(self.ask("getinfo")[1]["result"], {"blocks": 5})

    def test_wallet_is_shut_even_with_the_token(self):
        for m in ("dumpprivkey", "dumpwallet", "sendtoaddress", "getbalance", "listunspent", "signmessage", "getnewaddress",
                  "sendrawtransaction", "importprivkey", "walletpassphrase", "stop", "name_updatemany", "randpay_mktx", "help", "", None, 5):
            self.refused(m); self.refused(m, token="t0ken")

    def test_writing(self):
        self.refused("name_new", ["ssh:anna", "ssh-ed25519 AAAA", 365])
        self.refused("name_new", ["ssh:anna", "ssh-ed25519 AAAA", 365], token="wrong")
        for bad in (["dpo:PrivateNESS.Network", "x", 1], ["dns:ness", "x", 1], ["ssh:", "x", 1], ["ssh:a\n", "x", 1], ["ssh:a b", "x", 1],
                    ["ssh:a", "x" * 2049, 1], ["ssh:a", "x", 0], ["ssh:a", "x", 99999], ["ssh:a", "x", True],
                    ["ssh:a", "x", 1, "EVILADDRESS"], ["ssh:a", "x"], [{"ssh:a": 1}, "x", 1]):
            self.refused("name_new", bad, token="t0ken")
        for _ in range(3):
            self.assertEqual(self.ask("name_new", ["ssh:anna", "ssh-ed25519 AAAA", 365], token="t0ken")[0], 200)
        self.refused("name_new", ["ssh:anna", "ssh-ed25519 AAAA", 365], token="t0ken")

    def test_not_from_a_page_and_no_nonsense(self):
        self.refused("getblockcount", Origin="http://evil.example")
        self.refused("getblockcount", Host="evil.example")
        self.refused(None, raw="[]"); self.refused(None, raw="nonsense"); self.refused(None, raw='[{"method":"stop"}]')
        self.refused(None, raw='{"method":["name_show"],"params":[]}')
        self.refused("name_show", [["x"]]); self.refused("getblockcount", [1]); self.refused("name_mempool", [1])


if __name__ == "__main__":
    unittest.main()
