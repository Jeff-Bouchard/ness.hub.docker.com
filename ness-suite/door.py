"""[hub] The door for an app store's own login: Umbrel shows apps through its gateway, which asks for the
owner's password first and then passes the visit on to SUITE_DOOR_PORT.

Who gets in (decided here, nowhere else)
  - only visits from the machine itself (the address this container's traffic leaves by). Another app on the
    same box, or anyone past the gateway, is refused
  - only visits the gateway received encrypted (X-Forwarded-Proto: https). Umbrel answers without encryption
    too: such a visit gets one page that leads to the encrypted address, and nothing of the suite
  - who gets in has passed Umbrel's login, and is this machine's owner to the console

Without SUITE_DOOR_PORT there is no such door. The main listener stays on loopback in the app.
"""

from __future__ import annotations

import html
import os
import re
import threading

VISITOR = "100::1"            # RFC 6666 discard prefix: never loopback, never a real address
_HOST = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252})|\[[0-9A-Fa-f:]{2,45}\])(?::[0-9]{1,5})?$")

_TEXT = {
    "en": ("This page opens encrypted only",
           "Your browser asked for it without encryption, so others on the same network could have read along. "
           "Nothing of NESS was sent.",
           "Open it encrypted",
           "Your browser may warn you the first time, because your own Umbrel made the certificate. "
           "The address at the top must be your Umbrel's.",
           "NESS does not open over the Tor address. Open it at home, or over Skywire."),
    "fr": ("Cette page ne s'ouvre que chiffrée",
           "Votre navigateur l'a demandée sans chiffrement : d'autres personnes sur le même réseau auraient pu lire. "
           "Rien de NESS n'a été envoyé.",
           "L'ouvrir chiffrée",
           "Votre navigateur peut vous avertir la première fois, car c'est votre propre Umbrel qui a créé le certificat. "
           "L'adresse en haut doit être celle de votre Umbrel.",
           "NESS ne s'ouvre pas par l'adresse Tor. Ouvrez-le à la maison, ou par Skywire."),
}

_PAGE = """<!doctype html><html lang="{lang}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>NESS</title>
<style>body{{margin:0;font:18px/1.55 system-ui,sans-serif;background:#0b0f14;color:#e6edf3}}
main{{max-width:32rem;margin:14vh auto;padding:0 1.25rem}}h1{{font-size:1.7rem;line-height:1.25;margin:0 0 1rem}}
a{{display:inline-block;margin:1rem 0;padding:.8rem 1.4rem;border-radius:8px;background:#3fb950;color:#04130a;
font-weight:600;text-decoration:none}}a:focus-visible{{outline:3px solid #e6edf3;outline-offset:3px}}
small{{display:block;font-size:.9rem;opacity:.8}}</style>
<main><h1>{title}</h1><p>{said}</p>{way}</main></html>"""


def port() -> int:
    raw = (os.environ.get("SUITE_DOOR_PORT") or "").strip()
    return int(raw) if raw.isdigit() and 1024 <= int(raw) <= 65535 else 0


def machine_address(routes: str = "/proc/net/route") -> str:
    """The address the machine itself has on this container's network ("" if unknown: then nobody gets in)."""
    try:
        with open(routes, encoding="ascii") as fh:
            for line in fh.readlines()[1:]:
                f = line.split()
                if len(f) > 2 and f[1] == "00000000" and f[2] != "00000000":
                    g = int(f[2], 16)
                    return ".".join(str((g >> (8 * i)) & 0xFF) for i in range(4))
    except (OSError, ValueError):
        pass
    return ""


def refusal(environ) -> bytes:
    lang = "fr" if (environ.get("HTTP_ACCEPT_LANGUAGE") or "").strip().lower().startswith("fr") else "en"
    title, said, button, note, tor = _TEXT[lang]
    host = (environ.get("HTTP_X_FORWARDED_HOST") or environ.get("HTTP_HOST") or "").strip()
    if not _HOST.match(host):
        way = ""
    elif host.split(":")[0].lower().endswith(".onion"):
        way = f"<p>{html.escape(tor)}</p>"
    else:
        way = f'<a href="https://{html.escape(host, quote=True)}/">{html.escape(button)}</a><small>{html.escape(note)}</small>'
    return _PAGE.format(lang=lang, title=html.escape(title), said=html.escape(said), way=way).encode("utf-8")


class DoorListener:
    def __init__(self, app, address=machine_address):
        self.app, self.address = app, address

    def __call__(self, environ, start_response):
        def answer(status, kind, body):
            start_response(status, [("Content-Type", kind), ("Content-Length", str(len(body))),
                                    ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                                    ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY")])
            return [] if environ.get("REQUEST_METHOD") == "HEAD" else [body]

        here = self.address()
        if not here or environ.get("REMOTE_ADDR") != here:
            return answer("403 Forbidden", "text/plain; charset=utf-8", b"This port is reached through the app store's login only.\n")
        if environ.get("HTTP_X_FORWARDED_PROTO") != "https":
            return answer("403 Forbidden", "text/html; charset=utf-8", refusal(environ))
        # Everything a visitor could have claimed about itself goes; what is known is written here.
        for k in [k for k in environ if k.startswith(("HTTP_X_FORWARDED_", "ness."))] + ["HTTP_FORWARDED", "HTTP_X_REAL_IP", "HTTP_X_SKYWIRE_REMOTE_PK"]:
            environ.pop(k, None)
        environ["ness.door"] = True
        environ["REMOTE_ADDR"] = VISITOR
        environ["wsgi.url_scheme"] = "https"
        return self.app(environ, start_response)


def is_door(request) -> bool:
    return (getattr(request, "environ", None) or {}).get("ness.door") is True


def start_listener(app) -> bool:
    p = port()
    if not p:
        return False
    from werkzeug.serving import make_server
    srv = make_server("0.0.0.0", p, DoorListener(app), threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True, name="ness-door").start()
    print(f"  App store door   : port {p} (after the store's login, encrypted visits only)")
    return True
