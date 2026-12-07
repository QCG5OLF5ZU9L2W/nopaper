# SPDX-License-Identifier: AGPL-3.0-or-later
"""J127: Seite /johm/archiv/ im Mailarbeitsplatz.

Anmeldung wie /johm/admin (J35) und /johp: Open-WebUI-Konto, Administratoren und alle, die ein Postfach mit Kalender
bearbeiten. Schreibende Anfragen (POST) nur mit Ursprungsprüfung. Der Browser spricht nur mit johm; das Token des
Archiv-Dienstes sieht er nie, die patid_ext steht nie in einer URL (J127 (4))."""
import asyncio
import time
from pathlib import Path

from aiohttp import web

import archiv

ROOT = Path(__file__).parent
PREFIX = "/johm/archiv"
SEITEN = {"": ("archiv.html", "text/html"), "archiv.js": ("archiv.js", "application/javascript"),
          "archiv.css": ("archiv.css", "text/css"), "style.css": ("style.css", "text/css")}
VORSCHAU = {"sperre": None}


def mine(path):
    return path == PREFIX or path.startswith(PREFIX + "/")


async def guard(req, handler, identity, allowed, hosts):
    """Eigene Prüfung für /johm/archiv; wird vom Wächter in desk.py vor allem anderen aufgerufen."""
    try:
        if req.method == "POST":
            if req.headers.get("Origin") not in {"https://" + h for h in hosts} or req.content_type != "application/json":
                raise web.HTTPForbidden(text="Ungültiger Ursprung.")
        if req.path != PREFIX:
            user = await asyncio.to_thread(identity, req.cookies.get("token", ""))
            if not allowed(user):
                raise web.HTTPForbidden(text="Dieses Konto darf das Archiv nicht öffnen.")
        res = await handler(req)
    except web.HTTPException as e:
        res = web.Response(status=e.status, text=e.text)
    except archiv.Fehler as f:
        res = web.json_response({"fehler": f.text, "code": f.code}, status=f.status)
    except ValueError:
        res = web.json_response({"fehler": "Ungültige Anfrage."}, status=400)
    except Exception as e:
        print("Archiv: Seite " + type(e).__name__, flush=True)
        res = web.json_response({"fehler": "Interner Fehler. Bitte erneut versuchen."}, status=500)
    if not res.prepared:
        res.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                            "X-Content-Type-Options": "nosniff"})
        res.headers.setdefault("Content-Security-Policy",
                               "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    return res


async def heim(req):
    return web.HTTPFound(PREFIX + "/")


async def seite(req):
    name = req.match_info.get("name", "")
    if name not in SEITEN:
        raise web.HTTPNotFound()
    datei, art = SEITEN[name]
    return web.Response(body=(ROOT / datei).read_bytes(), content_type=art, charset="utf-8")


async def _koerper(req):
    p = await req.json()
    if not isinstance(p, dict):
        raise ValueError
    return p


async def personen(req):
    p = await _koerper(req)
    return web.json_response(await asyncio.to_thread(archiv.personen, str(p.get("text", ""))[:200]))


async def arten(req):
    if not archiv.einstellungen():
        return web.json_response({"eingerichtet": False, "arten": []})
    return web.json_response({"eingerichtet": True, "arten": await asyncio.to_thread(archiv.arten)})


async def dokumente(req):
    p = await _koerper(req)
    codes = p.get("arten") or []
    if not isinstance(codes, list) or len(codes) > 40:
        raise ValueError
    return web.json_response(await asyncio.to_thread(archiv.dokumente, str(p.get("patient", "")), [str(c) for c in codes],
                                                     str(p.get("von") or ""), str(p.get("bis") or "")))


def _lesen(antwort, n):
    return antwort.read(n)


async def datei(req):
    """Die Datei unverändert durchreichen, in Stücken; nichts wird gespeichert (J127 (4), A17)."""
    beginn = time.monotonic()
    k = req.match_info["kennung"]
    antwort = await asyncio.to_thread(archiv.datei_oeffnen, k)
    gesamt = 0
    try:
        typ = antwort.headers.get("Content-Type", "application/octet-stream").split(";")[0].strip()
        endung = archiv.ENDUNG.get(typ, "bin").lower()
        art = "attachment" if req.query.get("laden") == "1" else "inline"
        res = web.StreamResponse(headers={
            "Content-Type": typ, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff", "Content-Disposition": f'{art}; filename="dokument.{endung}"',
            # Eigene Regel ohne default-src, damit der Betrachter des Browsers läuft (wie J47).
            "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
        laenge = antwort.headers.get("Content-Length")
        if laenge and laenge.isdigit():
            res.content_length = int(laenge)
        await res.prepare(req)
        try:
            while True:
                stueck = await asyncio.to_thread(_lesen, antwort, 1 << 16)
                if not stueck:
                    break
                gesamt += len(stueck)
                await res.write(stueck)
            await res.write_eof()
        except Exception as e:
            # Kopf ist schon gesendet: abbrechen, nicht noch eine Fehlerseite schicken.
            print("Archiv: Datei abgebrochen " + type(e).__name__, flush=True)
    finally:
        antwort.close()
        archiv.protokoll("datei", 1, gesamt, beginn)
    return res


async def vorschau(req):
    """Erste Seite als PNG, nur im Arbeitsspeicher erzeugt und danach verworfen (J127 (12))."""
    beginn = time.monotonic()
    k = req.match_info["kennung"]
    groesse = 1100 if req.query.get("gross") == "1" else 360
    if VORSCHAU["sperre"] is None:
        VORSCHAU["sperre"] = asyncio.Semaphore(6)   # A21 (5): passend zu den Threads des Archiv-Dienstes
    async with VORSCHAU["sperre"]:
        def holen():
            with archiv.datei_oeffnen(k) as antwort:
                typ = antwort.headers.get("Content-Type", "").split(";")[0].strip()
                daten = antwort.read(archiv.MAX_DATEI + 1)
            if len(daten) > archiv.MAX_DATEI:
                return None, 0
            return archiv.vorschau(daten, typ, groesse), len(daten)
        bild, n = await asyncio.to_thread(holen)
    archiv.protokoll("vorschau", 1 if bild else 0, n, beginn)
    if not bild:
        raise web.HTTPNotFound(text="Keine Vorschau.")
    return web.Response(body=bild, content_type="image/png")


def attach(app):
    app.router.add_get(PREFIX, heim)
    app.router.add_post(PREFIX + "/api/personen", personen)
    app.router.add_get(PREFIX + "/api/arten", arten)
    app.router.add_post(PREFIX + "/api/dokumente", dokumente)
    app.router.add_get(PREFIX + "/api/datei/{kennung}", datei)
    app.router.add_get(PREFIX + "/api/vorschau/{kennung}", vorschau)
    app.router.add_get(PREFIX + "/{name:.*}", seite)
