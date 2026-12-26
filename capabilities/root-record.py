#!/usr/bin/env python3
"""Is dpo:PrivateNESS.Network still up to date? Asks every address it names and says what no longer answers.

  root-record.py                 check
  root-record.py --draft FILE    and write the corrected text to FILE, for you to look at and publish yourself

It never writes to the chain. The record comes from your own Emercoin node: the hub's chain gate, or
EMC_CLI="emercoin-cli ...". Without one it comes from the explorer, and that is said.
"""
import base64, concurrent.futures, html, json, os, re, shlex, socket, struct, subprocess, sys, urllib.error, urllib.request

NAME, OWNER = "dpo:PrivateNESS.Network", "EZPK72zGzbAdzBGuHjx2kyw9oZm8f7us3M"
HERE = os.path.dirname(os.path.abspath(__file__))
# explorer.emercoin.com gave up /nvs and /dpo for /names
MOVED = [(re.compile(r"https://explorer\.emercoin\.com/(?:nvs|dpo)/ness/([\w.-]+)"), r"https://explorer.emercoin.com/names?prefix=ness:\1"),
         (re.compile(r"https://explorer\.emercoin\.com/dpo/([\w.-]+)"), r"https://explorer.emercoin.com/names?prefix=dpo:\1")]


def ask(url, data=None, **head):
    r = urllib.request.Request(url, data, {"User-Agent": "Mozilla/5.0", **head})
    return urllib.request.urlopen(r, timeout=20)


def record():
    if os.getenv("EMC_CLI"):
        out = subprocess.run(shlex.split(os.environ["EMC_CLI"]) + ["name_show", NAME], capture_output=True, text=True, check=True).stdout
        return json.loads(out), "your own node"
    port = os.getenv("CHAIN_GATE_PORT", "46663")
    try:
        q = json.dumps({"id": 1, "method": "name_show", "params": [NAME]}).encode()
        a = ask(f"http://127.0.0.1:{port}/", q, Authorization="Basic " + base64.b64encode(b"reader:none").decode())
        return json.load(a)["result"], "your own node, through the chain gate"
    except (OSError, ValueError, KeyError):
        pass
    t = ask("https://explorer.emercoin.com/name/" + NAME.replace(":", "%3A")).read().decode()
    t = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br ?/?>", "\n", t)))
    v = re.search(r"\nValue\s*\n(.*?)\nHistory\s*\n", t, re.S)
    o = re.search(r"Owner\s*(E\w{33})", t)
    return {"value": v[1].strip().replace("␊", "\n"), "address": o[1]}, "the explorer, not your own node"


def web(url):
    try:
        with ask(url) as a:
            return a.status, "answers"
    except urllib.error.HTTPError as e:
        # these turn every program away: that says nothing about the page
        if e.code == 404 and re.fullmatch(r"https?://[^/]+/?", url):
            try:                                  # a NESS node without a page still answers here
                if "blockchain" in json.load(ask(url.rstrip("/") + "/api/v1/health")):
                    return 200, "answers"
            except (OSError, ValueError):
                pass
        return e.code, "turns programs away, look yourself" if e.code in (400, 401, 403, 405, 429, 999) else f"error {e.code}"
    except (OSError, ValueError) as e:
        return 0, "no answer: " + str(getattr(e, "reason", e))[:80]


def dns(ip, control=True):
    q = struct.pack(">HHHHHH", 7, 0x100, 1, 0, 0, 0) + b"\3www\7example\3com\0" + b"\0\1\0\1"
    try:
        s = socket.create_connection((ip, 53), 6)
        s.sendall(struct.pack(">H", len(q)) + q)
        return (1, "answers") if len(s.recv(512)) > 12 else (0, "no usable answer")
    except OSError as e:
        if control and dns("9.9.9.9", False)[0] == 0:
            return 0, "turns up nothing, but no DNS server is reachable from here"
        return 0, f"no answer ({type(e).__name__})"


def main():
    r, source = record()
    text, bad = r["value"], 0
    print(f"{NAME}, from {source}")
    good = r["address"] == OWNER
    bad += not good
    print("  ok   held by its pinned address" if good else f"  !!   held by {r['address']}, not by {OWNER}")
    toml = open(os.path.join(HERE, "../privateness/ness.toml"), encoding="utf-8").read()
    for there, here in (("GenesisAddressStr", "genesis_address_str"), ("BlockchainPubkeyStr", "blockchain_pubkey_str")):
        same = (re.search(there + r"=(\w+)", text) or [0, None])[1] == (re.search(here + r' *= *"(\w+)"', toml) or [0, ""])[1]
        bad += not same
        print(f"  {'ok  ' if same else '!!  '} {there} {'is' if same else 'is not'} what this hub runs")
    jobs = [(u, web) for u in dict.fromkeys(re.findall(r"https?://[^\s,;]+", text))]
    line = re.search(r"NessDNS[^=]*=(.*)", text)
    jobs += [(ip, dns) for ip in re.findall(r"\d+(?:\.\d+){3}", line[1] if line else "")]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for (what, _), (code, said) in zip(jobs, pool.map(lambda j: j[1](j[0]), jobs)):
            fine = said == "answers"
            unsure = said.startswith("turns")
            bad += not (fine or unsure)
            print(f"  {'ok  ' if fine else '?   ' if unsure else '!!  '} {what}{'' if fine else '  ' + said}")
    new = text
    for old, to in MOVED:
        new = old.sub(to, new)
    if new != text:
        for a, b in zip(text.split("\n"), new.split("\n")):
            if a != b:
                print(f"\n  change  {a}\n  to      {b}")
    if "worm-key=" not in text:
        print("\n  missing  worm-key=...  (./benji-worm.sh root prints your line)")
    if len(sys.argv) == 3 and sys.argv[1] == "--draft":
        with open(sys.argv[2], "x", encoding="utf-8", newline="\n") as f:
            f.write(new)
        print(f"\nCorrected text in {sys.argv[2]}. Addresses that no longer answer are still in it: that is for you to decide.")
    print(f"\n{bad} to look at." if bad else "\nUp to date.")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
