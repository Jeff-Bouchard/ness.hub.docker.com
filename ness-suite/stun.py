"""STUN servers for direct calls: Emercoin Core's own list (stun-emercoin.txt), nothing else.

A STUN server tells a device its own internet address, and so sees it. To spread that thin, every
hour another three are drawn at random from the ones that answer.
"""
import random
import secrets
import socket
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

LIST = Path(__file__).with_name("stun-emercoin.txt")
HAND_OUT, SAMPLE, KEEP_SECONDS, WAIT_SECONDS = 3, 24, 3600, 2.0
_COOKIE = 0x2112A442
_lock = threading.Lock()
_drawn: tuple[float, list[str]] = (0.0, [])


def servers() -> list[tuple[str, int]]:
    lines = (line.split() for line in LIST.read_text("ascii").splitlines() if line and line[0] != "#")
    return [(host, int(port)) for host, port in lines]


def answers(host: str, port: int, timeout: float = 1.0) -> bool:
    """One Binding request (RFC 8489) and a well-formed answer to it."""
    txid = secrets.token_bytes(12)
    try:
        for family, kind, proto, _, address in socket.getaddrinfo(host, port, type=socket.SOCK_DGRAM)[:1]:
            with socket.socket(family, kind, proto) as sock:
                sock.settimeout(timeout)
                sock.connect(address)
                sock.send(struct.pack("!HHI", 0x0001, 0, _COOKIE) + txid)
                reply = sock.recv(1500)
                return len(reply) >= 20 and reply[:2] == b"\x01\x01" and reply[8:20] == txid
    except (OSError, UnicodeError):
        pass
    return False


def urls() -> list[str]:
    """Three that answered within the last hour. If none answers this machine (its own firewall may
    block UDP), three untested ones: the caller's device may still reach them."""
    global _drawn
    with _lock:
        if _drawn[1] and time.monotonic() - _drawn[0] < KEEP_SECONDS:
            return _drawn[1]
        sample = random.SystemRandom().sample(servers(), k=min(SAMPLE, len(servers())))
        pool = ThreadPoolExecutor(SAMPLE)
        jobs = {pool.submit(answers, *s): s for s in sample}
        done, _ = wait(jobs, timeout=WAIT_SECONDS)
        pool.shutdown(wait=False, cancel_futures=True)
        good = [jobs[j] for j in done if j.result()]
        picked = (good or sample)[:HAND_OUT]
        _drawn = (time.monotonic(), [f"stun:{host}:{port}" for host, port in picked])
        return _drawn[1]


if __name__ == "__main__":
    print("\n".join(urls()))
