"""The proofs behind ./assemble.sh. Each prints one line and ends with 0 (proven), 1 (not proven) or
3 (not yet: come back). It runs inside the hub's own network, with no secret and no rights."""
import base64, http.client, json, os, re, socket, struct, sys, time, urllib.error, urllib.request

GATE, CORE = os.environ["CHAIN_GATE_PORT"], os.environ["EMERCOIN_PORT_RPC"]
OWNER = "EZPK72zGzbAdzBGuHjx2kyw9oZm8f7us3M"          # holds dpo:PrivateNESS.Network
ROOT = "dpo:PrivateNESS.Network"


def end(code, text):
    print(text)
    sys.exit(code)


def ask(method, *params, port=GATE, login="reader:none"):
    r = urllib.request.Request("http://127.0.0.1:%s/" % port, json.dumps({"id": 1, "method": method, "params": params}).encode(),
                               {"Authorization": "Basic " + base64.b64encode(login.encode()).decode(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=40) as a:
            return 200, json.load(a)["result"]
    except urllib.error.HTTPError as e:
        return e.code, None
    except OSError:
        return 0, None


def root():
    code, r = ask("name_show", ROOT)
    if code != 200:
        end(1, "our own Emercoin node does not know " + ROOT)
    return r


def chain():
    code, c = ask("getblockchaininfo")
    if code != 200:
        end(3, "Emercoin does not answer yet")
    behind = c["headers"] - c["blocks"]
    code, tip = ask("getblock", c["bestblockhash"])
    age = time.time() - tip["time"] if code == 200 else 1e9
    if c.get("initialblockdownload") or behind > 2 or age > 2 * 3600:
        end(3, "Emercoin reads the chain: block %d%s" % (c["blocks"], " of %d" % c["headers"] if behind > 0 else ""))
    end(0, "Emercoin is at block %d, %d minutes old" % (c["blocks"], age / 60))


def anchor():
    r = root()
    if r.get("address") != OWNER:
        end(1, "%s is held by %s, not by the address this hub pins" % (ROOT, r.get("address")))
    if r.get("deleted") or r.get("expired") or r.get("expires_in", 1) <= 0:
        end(1, ROOT + " has run out")
    end(0, "%s, read from our own node, held by its pinned address" % ROOT)


def gate():
    code = ask("getblockcount", port=CORE)[0]
    if code != 401:
        end(1, "Emercoin answers without its password" if code == 200 else "Emercoin does not answer on port " + CORE)
    for m, p in (("getbalance", []), ("dumpprivkey", ["x"]), ("dumpwallet", ["x"]), ("listunspent", []), ("signmessage", ["x", "y"]),
                 ("sendtoaddress", ["x", 1]), ("stop", []), ("name_new", ["dns:x", "x", 1]), ("name_new", ["ssh:x", "x", 1])):
        if ask(m, *p)[0] != 403:
            end(1, "the chain gate lets %s through" % m)
    end(0, "the chain gate reads names, and refuses the wallet and every write")


def radio():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(4)
    s.sendto(b"LBRTY PEERS", ("127.0.0.1", 42424))
    try:
        s.recv(2048)
    except OSError:
        end(1, "LBRTYnet does not answer on udp 42424")
    end(0, "LBRTYnet answers on udp 42424")


def panel():
    try:
        c = http.client.HTTPConnection(os.environ.get("PANEL") or "127.0.0.1:8000", timeout=5)      # 8000: in its container
        c.request("GET", "/api/user")
        code = c.getresponse().status
    except OSError:
        end(3, "Skywire has not joined its network yet")
    end(0 if code in (401, 403) else 1, "Skywire has joined, its panel asks for a password" if code in (401, 403) else "Skywire's panel is open without a password")


def lookup(name):
    q = struct.pack(">HHHHHH", 7, 0x100, 1, 0, 0, 0) + b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0\0\1\0\1"
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(6)
    s.sendto(q, ("127.0.0.1", int(os.environ["DNS_PORT"])))
    try:
        a = s.recv(4096)
    except OSError:
        return None
    n, i, out = struct.unpack(">H", a[6:8])[0], len(q), []
    for _ in range(n):
        while a[i] and a[i] < 192:
            i += a[i] + 1
        i += 2 if a[i] >= 192 else 1
        kind, _, _, size = struct.unpack(">HHIH", a[i:i + 10])
        if kind == 1:
            out.append(socket.inet_ntoa(a[i + 10:i + 14]))
        i += 10 + size
    return out


def names():
    code, conf = ask("name_show", "ness:dns-reverse-proxy-config")
    zones = re.findall(r"-route \.([a-z0-9-]+)=", conf["value"]) if code == 200 else []
    if not zones:
        end(1, "ness:dns-reverse-proxy-config names no zone")
    zones.sort(key=lambda z: z != "ness")               # ours first; most names elsewhere carry no address
    plain = r"A=(\d+\.\d+\.\d+\.\d+)(\|(TXT|TTL)=[^|]*)*"       # one address, nothing that changes the answer
    for f in (f for z in zones for f in ask("name_filter", r"^dns:[a-z0-9-]+\.%s$" % z, 0, 0, 0, "", "")[1] or []):
        if not re.fullmatch(plain, f.get("value", "").strip()) or f.get("expired"):
            continue
        name = f["name"][4:]
        code, r = ask("name_show", f["name"])           # the list may shorten a value: this one is whole
        m = re.fullmatch(plain, r["value"].strip()) if code == 200 and not r.get("expired") and not r.get("deleted") else None
        if not m:
            continue
        got = lookup(name)
        if got is None:
            end(3, "our DNS does not answer yet")
        end(*((0, "%s is %s in Emercoin and in our DNS" % (name, m[1])) if got == [m[1]] else (1, "%s is %s in Emercoin, our DNS says %s" % (name, m[1], got))))
    end(1, "no name with a plain address in .%s to check with" % ", .".join(zones))


def coin():
    """The coin this hub runs is the one the record names."""
    value, mine = root()["value"], dict(re.findall(r'^(genesis_address_str|blockchain_pubkey_str) *= *"([^"]*)"', os.environ["NESS_TOML"], re.M))
    said = {k: (re.search(k + r"\s*=\s*(\w+)", value) or [0, ""])[1] for k in ("GenesisAddressStr", "BlockchainPubkeyStr")}
    if not said["GenesisAddressStr"] or said["GenesisAddressStr"] != mine.get("genesis_address_str") or said["BlockchainPubkeyStr"] != mine.get("blockchain_pubkey_str"):
        end(1, "the record names another coin or another block publisher than this hub's ness.toml")
    end(0, "first address and the one block publisher: the record and this hub say the same")


def node():
    try:
        h = json.load(urllib.request.urlopen("http://127.0.0.1:%s/api/v1/health" % os.environ["PRIVATENESS_PORT_RPC"], timeout=8))
    except OSError:
        end(3, "the NESS node does not answer yet")
    burn, dec = h["user_verify_transaction"]["burn_factor"], h["user_verify_transaction"]["max_decimals"]
    if (burn, dec) != (20, 6):
        end(1, "the NESS node has burn factor %s and %s decimals, not 20 (5 %%) and 6" % (burn, dec))
    end(0, "NESS node at block %d, 5 %% burn, 6 decimals" % h["blockchain"]["head"]["seq"])


def suite():
    try:
        c = json.load(urllib.request.urlopen("http://127.0.0.1:%s/api/console/status" % os.environ["SUITE_HTTP_PORT"], timeout=10))["components"]
    except OSError:
        end(3, "the NESS Suite does not answer yet")
    dark = [k for k in ("emercoin", "entropy") if c.get(k, {}).get("state") != "live"]
    end(3 if dark else 0, "the console does not see %s yet" % ", ".join(dark) if dark else "the NESS Suite answers and sees Emercoin and entropy")


globals()[sys.argv[1]]()
