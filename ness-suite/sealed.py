"""What may be stored: sealed data only.

ns1.<base64url>   sealed by the sender's browser. AES-256-GCM: 12-byte nonce, then ciphertext and tag.
nm1.<base64url>   mail, sealed here to the mailbox's own public key on arrival. Only the browser that
                  made the mailbox can open it: this server never has the private key.

looks_clear() is one test used in three places: on arrival (refuse), and by killswitch.py on what is
stored. What passes on arrival passes later, so nobody can stop the service by sending something.
"""
import base64
import json
import os
import re

SAMPLE = 65536
_TEXT = bytes(range(32, 127)) + b"\n\r\t"
_MAGIC = (
    b"%PDF", b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"PK\x03\x04", b"PK\x05\x06", b"RIFF", b"OggS",
    b"\x1aE\xdf\xa3", b"ID3", b"fLaC", b"\x1f\x8b\x08", b"7z\xbc\xaf", b"Rar!", b"\x7fELF", b"MZ\x90",
    b"BZh", b"\xfd7zXZ", b"\x28\xb5\x2f\xfd", b"\xd0\xcf\x11\xe0", b"SQLite", b"-----BEGIN", b"<?xml",
    b"wOF2", b"wOFF", b"{\\rtf", b"\x00\x00\x01\x00", b"II*\x00", b"MM\x00*",
)
_TOKEN = re.compile(r"(ns1|nm1)\.([A-Za-z0-9_-]{38,})")
_MAIL_INFO = b"ness-mail-v1"


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def unb64u(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def looks_clear(data: bytes, *, size: int | None = None) -> bool:
    """True when the bytes are not what a cipher puts out. `data` may be the first SAMPLE bytes."""
    n = len(data)
    if (n if size is None else size) < 28:                      # nonce and tag alone are 28
        return True
    data = data[:SAMPLE]
    if data.startswith(_MAGIC) or data[4:8] == b"ftyp":
        return True
    n = len(data)
    if n - len(data.translate(None, _TEXT)) > 0.8 * n:          # cipher output: 38 % by chance
        return True
    if n >= 256 and len(set(data)) < 100:                       # cipher output: about 160 of 256
        return True
    if n >= 4096:
        # chi-square over the 256 byte values: about 255 for cipher output, 600 never happens
        want = n / 256
        counts = [0] * 256
        for b in data:
            counts[b] += 1
        if sum((c - want) ** 2 for c in counts) / want > 600:
            return True
    return False


def is_sealed(value, kind: str | None = None) -> bool:
    m = _TOKEN.fullmatch(value) if isinstance(value, str) else None
    if not m or (kind and m[1] != kind):
        return False
    try:
        raw = unb64u(m[2])
    except ValueError:
        return False
    if m[1] == "nm1":
        return raw[:1] == b"\x04" and len(raw) >= 93 and not looks_clear(raw[65:])
    return not looks_clear(raw)


def file_is_sealed(path) -> bool:
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        return not looks_clear(fh.read(SAMPLE), size=size)


def mail_key_ok(text) -> bool:
    """A mailbox's public key: an uncompressed P-256 point, base64url."""
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        raw = unb64u(text)
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
        return len(raw) == 65 and b64u(raw) == text
    except Exception:
        return False


def seal_mail(public_key: str, message: dict) -> str:
    """Seal one message to a mailbox. The key made here is used once and forgotten."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    to = unb64u(public_key)
    once = ec.generate_private_key(ec.SECP256R1())
    point = once.public_key().public_bytes(serialization.Encoding.X962,
                                           serialization.PublicFormat.UncompressedPoint)
    shared = once.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), to))
    key = HKDF(hashes.SHA256(), 32, point + to, _MAIL_INFO).derive(shared)
    nonce = os.urandom(12)
    text = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
    return "nm1." + b64u(point + nonce + AESGCM(key).encrypt(nonce, text, _MAIL_INFO))
