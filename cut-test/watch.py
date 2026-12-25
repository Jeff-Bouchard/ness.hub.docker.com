"""The outside, for ./cut-test.sh: the two hubs' DNS server and way out. It lets nothing through.

Every DNS question gets the answer "no such name"; every packet for an address outside the sealed
network ends here. Both are written down, one line each, so that the test can say whom a hub asks for.
"""
import ipaddress
import os
import socket
import threading

NET = ipaddress.ip_network(os.environ["CUT_SUBNET"])
seen = set()


def note(line):
    if line not in seen:
        seen.add(line)
        print(line, flush=True)


def dns():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", 53))
    while True:
        q, who = s.recvfrom(1500)
        labels, at = [], 12
        try:
            while q[at]:
                labels.append(q[at + 1:at + 1 + q[at]].decode("ascii", "replace"))
                at += 1 + q[at]
            end = at + 5
        except IndexError:
            continue
        note(f"{who[0]} name {'.'.join(labels).lower()}")
        s.sendto(q[:2] + b"\x81\x83" + q[4:6] + b"\0\0\0\0\0\0" + q[12:end], who)


threading.Thread(target=dns, daemon=True).start()
raw = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.htons(0x0800))
while True:
    p, meta = raw.recvfrom(2048)
    if meta[2] != socket.PACKET_HOST or len(p) < 24:
        continue
    head = (p[0] & 15) * 4
    src, dst = ipaddress.ip_address(p[12:16]), ipaddress.ip_address(p[16:20])
    if src in NET and dst not in NET:
        kind = {6: "tcp", 17: "udp"}.get(p[9])
        port = int.from_bytes(p[head + 2:head + 4], "big")
        note(f"{src} address {dst}:{port}/{kind}" if kind else f"{src} address {dst}")
