#!/usr/bin/env python3
"""
ness_proof.py: is this record really ours? Refuses unless proven.

Shared by ns74-identity.py, ns74-worm.py and benji.py. Plain finite data in,
one of three answers out. Nothing here runs anything found in a record.

    PROVEN    every link checked on chain just now             exit 0
    INVALID   something is wrong or forged                     exit 1
    UNPROVEN  could not be checked, so it is refused as well   exit 3

THE CHAIN OF PROOF
    dpo:PrivateNESS.Network    the only authority. Its owner address is pinned
        |                      below. Its value names one signing key:
        |                          worm-key=<ed25519 verify key>.<SLH-DSA key>
        v
    every signed WORM object   signed by that key, for that exact name, until
                               a stated block, and held by the root's owner

Why the owner address is not enough: name_new lets anybody register a free
name and send it TO our address. The address then reads as ours although we
never wrote the value. Only the signature shows who wrote it.

TWO SIGNATURES, BOTH MUST PASS
    ed25519               the standard PrivatenessTools key
    SLH-DSA-SHA2-128s     post-quantum (FIPS 205), made by OpenSSL 3.5 or newer.
                          Rests on hash functions alone: Rompel's floor
A break of one alone forges nothing. Both keys are seeded from the ness entropy
suite: UHE-PRNG with its 1536 bits of state and RC4OK, mixed over os.urandom.
A key is always written as the pair, two base64 parts joined by a dot.

PIN THE KEY
Whoever steals the wallet key of the root address can name a signing key of
their own there. A machine that has the real pair pinned (NESS_WORM_KEY) wants
both to agree, so that theft stops things but permits nothing.
"""
import base64, binascii, hashlib, hmac, http.client, json, os, re, shlex, socket, subprocess, sys, tempfile, time, urllib.parse
import xml.etree.ElementTree as ET

import nacl.exceptions
import nacl.signing

ROOT_NAME = "dpo:PrivateNESS.Network"
ROOT_OWNER = "EZPK72zGzbAdzBGuHjx2kyw9oZm8f7us3M"
VALUE_MAX = 20480
NAME_MAX = 512
BLOCKS_PER_DAY = 175
TIP_MAX_AGE = 2 * 3600        # Emercoin makes a block about every 8 minutes
MIN_PEERS = 3
RPC_TIMEOUT = 20
RPC_MAX_BYTES = 32 * 1024 * 1024
LOOPBACK = ("127.0.0.1", "::1", "localhost")

EXIT_PROVEN, EXIT_INVALID, EXIT_UNPROVEN = 0, 1, 3


class Refused(Exception):
    word, code = "INVALID", EXIT_INVALID


class Invalid(Refused):
    """Something is wrong or forged."""


class Unproven(Refused):
    """It could not be checked. Refused all the same."""
    word, code = "UNPROVEN", EXIT_UNPROVEN


# ------------------------------------------------------------- strict values
def b64(text, size, what):
    """Exactly `size` bytes in canonical base64, or refused."""
    try:
        raw = base64.b64decode(text or "", validate=True)
    except (binascii.Error, ValueError):
        raise Invalid(f"{what} is not base64")
    if len(raw) != size or base64.b64encode(raw).decode() != text:
        raise Invalid(f"{what} is not {size} bytes of base64")
    return raw


def uint(text, what, top=2**53):
    if not isinstance(text, str) or not re.fullmatch(r"0|[1-9][0-9]{0,15}", text):
        raise Invalid(f"{what} is not a whole number")
    n = int(text)
    if n > top:
        raise Invalid(f"{what} is above {top}")
    return n


_ATTR = re.compile(r"[ !#-%'-;=?-~]*")          # printable ASCII without " & < >


def _emit(el, skip_sig):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", el.tag if isinstance(el.tag, str) else ""):
        raise Invalid("element name not allowed")
    out = "<" + el.tag
    for k in sorted(el.attrib):
        v = el.attrib[k]
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", k):
            raise Invalid("attribute name not allowed")
        if not _ATTR.fullmatch(v):
            raise Invalid(f"attribute {k} holds a character that is not allowed")
        if skip_sig and k == "sig":
            continue
        out += f' {k}="{v}"'
    text = el.text or ""
    if el.tag == "schema":
        if len(el) or el.attrib or not re.fullmatch(r"[a-z0-9:.]{1,64}", text):
            raise Invalid("schema line not allowed")
        return out + ">" + text + "</schema>"
    if text:
        raise Invalid(f"free text in <{el.tag}>")
    if not len(el):
        return out + "/>"
    out += ">"
    for child in el:
        if child.tail:
            raise Invalid("free text between elements")
        out += _emit(child, False)
    return out + f"</{el.tag}>"


def render(schema, body, skip_sig=False):
    return "<worm><schema>" + schema + "</schema>" + _emit(body, skip_sig) + "</worm>"


def parse(value):
    """(schema, body) of a WORM object. One spelling only: a value that is not
    written exactly the way render() writes it is refused."""
    if not isinstance(value, str) or not value or len(value) > VALUE_MAX:
        raise Invalid("value is empty or above 20 KB")
    if not value.isascii() or "<!" in value or "<?" in value or "&" in value:
        raise Invalid("value holds something a WORM object never holds")
    try:
        root = ET.fromstring(value)
    except ET.ParseError:
        raise Invalid("value is not well-formed XML")
    if root.tag != "worm" or root.attrib or root.text or len(root) != 2 \
            or root[0].tag != "schema" or root[0].tail or root[1].tail:
        raise Invalid("value is not a WORM object")
    schema, body = root[0].text or "", root[1]
    if render(schema, body) != value:
        raise Invalid("value is not in canonical form")
    return schema, body


def message(name, schema, body):
    return b"ness-worm-2\n" + name.encode() + b"\n" + render(schema, body, True).encode()


# ------------------------------------------------------------- the two signatures
PQ = "SLH-DSA-SHA2-128s"
PQ_KEY, PQ_SIG = 32, 7856
# DER wrapping of a raw SLH-DSA-SHA2-128s public key (OID 2.16.840.1.101.3.4.3.20)
PQ_DER = bytes.fromhex("3030300b0609608648016503040314032100")


def _openssl(files, *args, env=None):
    """Runs openssl in a private folder holding `files`, returns that folder's
    output file 'out'. No openssl, or one without SLH-DSA, is Unproven."""
    with tempfile.TemporaryDirectory(prefix="ness-pq-") as d:       # 0700
        for n, data in files.items():
            with open(os.path.join(d, n), "wb") as f:
                f.write(data)
        try:
            r = subprocess.run([os.getenv("NESS_OPENSSL") or "openssl", *args], cwd=d, capture_output=True,
                               timeout=120, env=dict(os.environ, **(env or {})), stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Unproven(f"openssl did not run ({type(e).__name__})")
        out = b""
        if os.path.exists(os.path.join(d, "out")):
            with open(os.path.join(d, "out"), "rb") as f:
                out = f.read()
        return r.returncode, out, (r.stdout + r.stderr).decode("utf-8", "replace")


_pq_ok = None


def need_pq():
    """SLH-DSA has to be there, or a failed check would look like a forgery."""
    global _pq_ok
    if _pq_ok is None:
        _pq_ok = PQ in _openssl({}, "list", "-signature-algorithms")[2]
    if not _pq_ok:
        raise Unproven("this openssl has no SLH-DSA. Version 3.5 or newer is needed (or set NESS_OPENSSL)")


def _pem(kind, der):
    return f"-----BEGIN {kind}-----\n{base64.encodebytes(der).decode()}-----END {kind}-----\n".encode()


def split_key(text, what="verify key"):
    parts = (text or "").split(".")
    if len(parts) != 2:
        raise Invalid(f"{what} is not a pair of keys")
    return b64(parts[0], 32, what), b64(parts[1], PQ_KEY, f"post-quantum {what}")


class PairKey:
    """The signing pair. The post-quantum half stays encrypted by openssl."""

    def __init__(self, seed, pq_pem, password):
        self.ed, self.pq_pem, self.password = nacl.signing.SigningKey(seed), pq_pem, password
        code, der, err = _openssl({"k": pq_pem}, "pkey", "-in", "k", "-passin", "env:NESS_PQ_PASS",
                                  "-pubout", "-outform", "DER", "-out", "out", env={"NESS_PQ_PASS": password})
        if code or not der.startswith(PQ_DER) or len(der) != len(PQ_DER) + PQ_KEY:
            raise Unproven("the post-quantum key cannot be read: wrong passphrase, or damaged")
        self.verify = ".".join(base64.b64encode(x).decode()
                               for x in (bytes(self.ed.verify_key), der[len(PQ_DER):]))

    @classmethod
    def generate(cls, password, seed=None):
        """A new pair, or with `seed` the post-quantum half for a key you have."""
        need_pq()
        seed, rand = seed or fresh_seed(32), fresh_seed(192)
        # -rand is mixed into openssl's own generator, it does not replace it
        code, pem, err = _openssl({"r": rand}, "genpkey", "-rand", "r", "-algorithm", PQ, "-aes-256-cbc",
                                  "-pass", "env:NESS_PQ_PASS", "-out", "out", env={"NESS_PQ_PASS": password})
        if code or not pem:
            raise Unproven(f"openssl made no key: {err[:200]}")
        return cls(seed, pem, password)

    def sign(self, msg):
        code, pq, err = _openssl({"k": self.pq_pem, "m": msg}, "pkeyutl", "-sign", "-rawin", "-inkey", "k",
                                 "-passin", "env:NESS_PQ_PASS", "-in", "m", "-out", "out",
                                 env={"NESS_PQ_PASS": self.password})
        if code or len(pq) != PQ_SIG:
            raise Unproven(f"openssl did not sign: {err[:200]}")
        return ".".join(base64.b64encode(x).decode() for x in (self.ed.sign(msg).signature, pq))


def tools_seed(path):
    """The ed25519 seed out of a PrivatenessTools user, users or node key file."""
    try:
        with open(path) as f:
            d = json.load(f)
        if d.get("filedata", {}).get("vendor") != "Privateness":
            raise ValueError
        k = d["keys"] if "keys" in d else d["users"][d["current"]] if "users" in d else d
        seed = base64.b64decode(k["private"], validate=True)
        if base64.b64encode(bytes(nacl.signing.SigningKey(seed).verify_key)).decode() != k["verify"]:
            raise ValueError
        return seed
    except (OSError, ValueError, KeyError, TypeError, AttributeError, nacl.exceptions.CryptoError):
        raise Unproven(f"{path} is not a readable PrivatenessTools user or node key")


def fresh_seed(n):
    """From the ness entropy suite, and only if it proves it used both parts."""
    try:
        import nessentropy
    except ImportError:
        here = os.path.dirname(os.path.abspath(__file__))
        sys.path.append(os.path.join(os.path.dirname(here), "pyuheprng-privatenesstools"))
        try:
            import nessentropy
        except ImportError:
            raise Unproven("the nessentropy package is missing. Put it beside this file")
    seed, receipt, witness = nessentropy.generate_seed(n, rounds=8)
    v = nessentropy.verify(receipt, witness, seed)["verdict"]
    if not (v["ok"] and v["suite_used"] and v["level"] == "seed-bound"):
        raise Unproven(f"the entropy suite failed its own check: {v['failed']}")
    return seed


def sign(key, name, schema, body):
    """Adds both signatures and returns the finished value."""
    if not name.isascii() or not name.isprintable() or len(name) > NAME_MAX:
        raise Invalid("name not allowed")
    body.attrib.pop("sig", None)
    body.set("sig", key.sign(message(name, schema, body)))
    value = render(schema, body)
    if len(value) > VALUE_MAX:
        raise Invalid(f"{name}: {len(value)} bytes, above 20 KB. Shorten its lists")
    return value


def check_sig(verify, name, schema, body):
    ed_key, pq_key = split_key(verify)
    parts = (body.get("sig") or "").split(".")
    if len(parts) != 2:
        raise Invalid(f"{name}: needs both signatures")
    ed, pq = b64(parts[0], 64, "signature"), b64(parts[1], PQ_SIG, "post-quantum signature")
    msg = message(name, schema, body)
    try:
        nacl.signing.VerifyKey(ed_key).verify(msg, ed)
    except nacl.exceptions.BadSignatureError:
        raise Invalid(f"{name}: signature does not verify")
    need_pq()
    code, _, out = _openssl({"k": _pem("PUBLIC KEY", PQ_DER + pq_key), "m": msg, "s": pq}, "pkeyutl", "-verify",
                            "-rawin", "-pubin", "-inkey", "k", "-in", "m", "-sigfile", "s")
    if code or "Signature Verified Successfully" not in out:
        raise Invalid(f"{name}: post-quantum signature does not verify")


def attrs(el, *names):
    """The element carries exactly these attributes, no more and no fewer."""
    if set(el.attrib) != set(names):
        odd = sorted(set(el.attrib) ^ set(names))
        raise Invalid(f"<{el.tag}>: attributes missing or not allowed: {', '.join(odd)}")


# ------------------------------------------------------------------ the chain
class Chain:
    """Read-only view of our own emercoind. Any doubt about it is UNPROVEN."""

    def __init__(self, url, user="", password="", test_chain=False,
                 root_owner=None, trusted_host=""):
        self.pin = os.getenv("NESS_WORM_KEY", "").strip()
        self.cli = shlex.split(url[4:]) if (url or "").startswith("cli:") else None
        u = urllib.parse.urlsplit("" if self.cli else url or "")
        if self.cli:
            pass                        # emercoin-cli with its own settings
        elif u.scheme not in ("http", "https") or not u.hostname:
            raise Unproven("no Emercoin node address given")
        elif u.scheme == "http" and u.hostname not in LOOPBACK + ((trusted_host,) if trusted_host else ()):
            raise Unproven(f"{u.hostname} is not this machine, and plain http can be altered on the way. "
                           "Use your own node, or name that host in NS74_RPC_TRUSTED_HOST")
        self.u, self.auth, self.test = u, None, test_chain
        if user:
            self.auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
        if root_owner and root_owner != ROOT_OWNER and not test_chain:
            raise Unproven("another root owner is only accepted on a test chain")
        self.owner = root_owner or ROOT_OWNER
        self.tip = self._healthy()
        self._pending = None

    def _by_cli(self, method, params):
        # Arguments go in on stdin: nothing in the process list, and Git Bash
        # cannot rewrite the slashes in them.
        lines = [str(p) for p in params]
        if any("\n" in l or "\r" in l for l in lines):
            raise Unproven("emercoin-cli cannot take a value with line breaks here")
        try:
            r = subprocess.run(self.cli + ["-stdin", method], input="".join(l + "\n" for l in lines).encode(),
                               capture_output=True, timeout=RPC_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Unproven(f"emercoin-cli did not answer ({type(e).__name__})")
        out, err = r.stdout.decode("utf-8", "replace").strip(), r.stderr.decode("utf-8", "replace").strip()
        if r.returncode:
            m = re.search(r"error message:\s*(.*)", err, re.S)
            if m:
                raise LookupError(m.group(1).strip())
            raise Unproven(f"no usable answer from emercoin-cli: {err[:120]}")
        try:
            return json.loads(out)
        except ValueError:
            return out

    def rpc(self, method, *params):
        if self.cli:
            return self._by_cli(method, params)
        # http.client: no proxy, no redirect, so the password goes nowhere else
        kind = http.client.HTTPSConnection if self.u.scheme == "https" else http.client.HTTPConnection
        c = kind(self.u.hostname, self.u.port or (443 if self.u.scheme == "https" else 6662),
                 timeout=RPC_TIMEOUT)
        head = {"Content-Type": "application/json"}
        if self.auth:
            head["Authorization"] = self.auth
        try:
            c.request("POST", self.u.path or "/", json.dumps(
                {"jsonrpc": "1.0", "id": "ness", "method": method, "params": list(params)}), head)
            r = c.getresponse()
            raw = r.read(RPC_MAX_BYTES + 1)
            if r.status in (401, 403):
                raise Unproven("the Emercoin node refused our login")
            if len(raw) > RPC_MAX_BYTES:
                raise Unproven("the Emercoin node's answer is too large")
            out = json.loads(raw)
        except (OSError, http.client.HTTPException, ValueError, socket.timeout) as e:
            raise Unproven(f"no usable answer from the Emercoin node ({type(e).__name__})")
        finally:
            c.close()
        if not isinstance(out, dict) or "result" not in out:
            raise Unproven("the Emercoin node's answer makes no sense")
        if out.get("error"):
            err = out["error"]
            raise LookupError(str(err.get("message", err) if isinstance(err, dict) else err))
        return out["result"]

    def _ask(self, method, *params):
        try:
            return self.rpc(method, *params)
        except LookupError as e:
            raise Unproven(f"the Emercoin node cannot answer {method}: {e}")

    def _healthy(self):
        info = self._ask("getblockchaininfo")
        want = "regtest" if self.test else "main"
        if not isinstance(info, dict) or info.get("chain") != want:
            raise Unproven(f"the node is on chain {info.get('chain') if isinstance(info, dict) else '?'}, not {want}")
        if info.get("initialblockdownload") is not False or info.get("blocks") != info.get("headers"):
            raise Unproven("the node is still catching up")
        if not self.test:
            tip = self._ask("getblockheader", info["bestblockhash"])
            age = time.time() - tip["time"]
            if not -TIP_MAX_AGE < age < TIP_MAX_AGE:
                raise Unproven(f"the newest block is {int(age // 60)} minutes old. The node may be cut off")
            if self._ask("getconnectioncount") < MIN_PEERS:
                raise Unproven(f"the node has fewer than {MIN_PEERS} peers. It may be cut off")
        return info["blocks"]

    def settled(self, name):
        """The record in the newest block, or refused."""
        try:
            r = self.rpc("name_show", name)
        except LookupError as e:
            if re.search(r"failed to read from name DB|no result returned", str(e)):
                raise Invalid(f"{name}: no such record on chain")
            raise Unproven(f"{name}: {e}")
        if not isinstance(r, dict) or r.get("name") != name or not isinstance(r.get("value"), str):
            raise Unproven(f"{name}: the node's answer makes no sense")
        if r.get("deleted"):
            raise Invalid(f"{name}: deleted by its owner")
        if r.get("expired") or not isinstance(r.get("expires_in"), int) or r["expires_in"] <= 0:
            raise Invalid(f"{name}: expired")
        return r

    def pending_all(self):
        if self._pending is None:
            got = self._ask("name_mempool")
            if not isinstance(got, list):
                raise Unproven("the node cannot list pending names")
            self._pending = [p for p in got if isinstance(p, dict)]
        return self._pending

    def pending(self, name):
        """Changes to this name announced but not yet in a block."""
        return [p for p in self.pending_all() if p.get("name") == name]

    def values(self, name, owner=None):
        """Every value that has to agree: the settled one, and each announced
        change. So a withdrawal works the moment it is announced, while a new
        permission only works once it is in a block."""
        owner = owner or self.owner
        self.pending(name)              # first: a block in between then shows the new value
        rec = self.settled(name)
        if rec.get("address") != owner:
            raise Invalid(f"{name}: held by {rec.get('address')}, not by {owner}")
        out = [rec["value"]]
        for p in self.pending(name):
            if p.get("operation") == "name_delete" or "value" not in p:
                raise Invalid(f"{name}: its owner is deleting it")
            if p.get("address") != owner:
                raise Invalid(f"{name}: it is being moved to another address")
            out.append(p["value"])
        return out

    def root_key(self):
        """The one signing key named in the root record."""
        keys = set()
        for value in self.values(ROOT_NAME):
            lines = [l.strip() for l in value.splitlines()]
            found = [l[len("worm-key="):].strip() for l in lines if l.startswith("worm-key=")]
            if len(found) != 1:
                raise Unproven(f"{ROOT_NAME} names {len(found)} signing keys (worm-key=). It must name exactly one")
            split_key(found[0], "worm-key in the root record")
            keys.add(found[0])
        if len(keys) != 1:
            raise Unproven("the signing key in the root record is being changed. Wait for the block")
        key = keys.pop()
        if self.pin and key != self.pin:
            raise Invalid(f"{ROOT_NAME} names another signing key than the one pinned on this machine")
        return key

    def signed(self, name, schema):
        """[body, ...] for a name, each signed by the root key, still in its
        time, of exactly this schema. Newest last."""
        key, out = self.root_key(), []
        for value in self.values(name):
            got, body = parse(value)
            if got != schema:
                raise Invalid(f"{name}: is {got}, not {schema}")
            check_sig(key, name, got, body)
            self.in_time(name, body)
            out.append(body)
        return out

    def in_time(self, name, body):
        until = uint(body.get("until"), "until")
        if self.tip >= until:
            raise Invalid(f"{name}: its signature ran out at block {until}, now {self.tip}")
        return until


def chain_from_env(a):
    return Chain(a.emc_rpc, a.emc_user, a.emc_pass, a.test_chain,
                 getattr(a, "root_owner", None) or None, os.getenv("NS74_RPC_TRUSTED_HOST", ""))


def chain_args(p):
    p.add_argument("--emc-rpc", default=os.getenv("EMC_RPC") or "http://127.0.0.1:6662")
    p.add_argument("--emc-user", default=os.getenv("NS74_EMC_USER", ""))
    p.add_argument("--emc-pass", default=os.getenv("NS74_EMC_PASS", ""),
                   help="better: set NS74_EMC_PASS, so it does not show in the process list")
    p.add_argument("--test-chain", action="store_true", help="regtest only. Never proves anything real")
    p.add_argument("--root-owner", default="", help="test chain only")


def write_private(path, text):
    """New file only the user can read. Never overwrites."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", newline="\n") as f:
        f.write(text)


# ------------------------------------------------------------ the signing key
def passphrase(confirm=False):
    p = os.getenv("NESS_KEY_PASS")
    if p is None:
        import getpass
        p = getpass.getpass("passphrase for the signing key: ")
        if confirm and p != getpass.getpass("once more: "):
            raise Unproven("the two passphrases differ")
    if len(p) < 12:
        raise Unproven("the passphrase needs at least 12 characters")
    return p.encode()


def _stretch(password, salt):
    """(box for the ed25519 half, password for openssl's half). openssl's own
    stretching is fast to guess against, so it gets a derived 256-bit one."""
    import nacl.pwhash, nacl.secret
    k = nacl.pwhash.argon2id.kdf(32, password, salt, opslimit=nacl.pwhash.argon2id.OPSLIMIT_MODERATE,
                                 memlimit=nacl.pwhash.argon2id.MEMLIMIT_MODERATE)
    part = lambda label: hmac.new(k, label, hashlib.sha256)
    return nacl.secret.SecretBox(part(b"ness ed25519").digest()), part(b"ness slh-dsa").hexdigest()


def new_authority(path, tools_key=None):
    """The signing pair the root record names. Stored encrypted, never printed."""
    if os.path.exists(path):
        raise Unproven(f"{path} exists. A signing key is never overwritten")
    password = passphrase(confirm=True)
    salt = os.urandom(16)
    box, pq_password = _stretch(password, salt)
    key = PairKey.generate(pq_password, tools_seed(tools_key) if tools_key else None)
    write_private(path, json.dumps({
        "type": "ness-authority", "verify": key.verify, "salt": base64.b64encode(salt).decode(),
        "sealed": base64.b64encode(box.encrypt(bytes(key.ed))).decode(),
        "sealed-pq": key.pq_pem.decode()}, indent=2) + "\n")
    return key.verify


def load_authority(path):
    try:
        with open(path) as f:
            d = json.load(f)
        if d.get("type") != "ness-authority":
            raise ValueError
        box, pq_password = _stretch(passphrase(), base64.b64decode(d["salt"]))
        key = PairKey(box.decrypt(base64.b64decode(d["sealed"])), d["sealed-pq"].encode(), pq_password)
    except nacl.exceptions.CryptoError:
        raise Unproven("wrong passphrase, or the key file is damaged")
    except (OSError, ValueError, KeyError, AttributeError):
        raise Unproven(f"no usable signing key at {path}")
    if key.verify != d.get("verify"):
        raise Unproven("the key file is damaged")
    return key


# ----------------------------------------------------------------- publishing
def publish(chain, name, value, days, owner=None):
    """name_new, name_update, or nothing when it already says this. The owner
    address is always sent along: without one Emercoin moves the record to a
    fresh address on every update, and later checks would refuse it.
    owner=None keeps the present owner, or takes a new address of this wallet."""
    if not 1 <= int(days) <= 36600:
        raise Unproven("days must be between 1 and 36600")
    ours = lambda a: chain._ask("getaddressinfo", a).get("ismine") is True
    if owner and not ours(owner):
        raise Unproven(f"this wallet does not hold {owner}. Sending the record there would lock you out of it")
    if chain.pending(name):
        raise Unproven(f"{name}: a change is already waiting for a block")
    try:
        rec = chain.settled(name)
    except Invalid as e:
        if not re.search(r"no such record|deleted|expired", str(e)):
            raise
        rec = None
    if rec and not ours(rec["address"]):
        raise Invalid(f"{name}: already taken by {rec['address']}")
    owner = owner or (rec["address"] if rec else chain._ask("getnewaddress"))
    if rec and rec["value"] == value and rec["address"] == owner:
        return "same", None
    op = "name_update" if rec else "name_new"
    try:
        return op, chain.rpc(op, name, value, int(days), owner)
    except LookupError as e:
        raise Unproven(f"{name}: the node refused it: {e}")
