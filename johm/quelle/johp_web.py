# SPDX-License-Identifier: AGPL-3.0-or-later
"""Testseite /johp im Mailarbeitsplatz (johp/AGENTS.md P3, P4).

Anmeldung wie /johm/admin (J35): Open-WebUI-Konto, Administratoren und alle, die ein Postfach mit
Kalender bearbeiten. Schreibzugriffe nur mit Ursprungsprüfung. Ein Hintergrunddienst liest ein
Dokument nach dem anderen."""
import asyncio
import json
import urllib.parse
from pathlib import Path

from aiohttp import web

import johp
import johp_stamm

ROOT = Path(__file__).parent
PREFIX = "/johp"
SEITEN = {"": ("johp.html", "text/html"), "johp.js": ("johp.js", "application/javascript"),
          "johp.css": ("johp.css", "text/css"), "style.css": ("style.css", "text/css")}
WECKER = {"event": None}


def mine(path):
    return path == PREFIX or path.startswith(PREFIX + "/")


async def guard(req, handler, identity, allowed, hosts):
    """Eigene Prüfung für /johp; wird vom Wächter in desk.py vor allem anderen aufgerufen."""
    try:
        if req.method == "POST":
            erwartet = "application/pdf" if req.path == PREFIX + "/api/hochladen" else "application/json"
            if req.headers.get("Origin") not in {"https://" + h for h in hosts} or req.content_type != erwartet:
                raise web.HTTPForbidden(text="Ungültiger Ursprung.")
        if req.path != PREFIX:
            user = await asyncio.to_thread(identity, req.cookies.get("token", ""))
            if not allowed(user):
                raise web.HTTPForbidden(text="Dieses Konto darf die Testseite Johp nicht öffnen.")
            req["user"] = user
        res = await handler(req)
    except web.HTTPException as e:
        res = web.Response(status=e.status, text=e.text)
    except ValueError as e:
        res = web.Response(status=400, text=str(e) if type(e) is ValueError else "Ungültige Daten.")
    except Exception as e:
        print("johp: " + type(e).__name__, flush=True)
        res = web.Response(status=502, text="Speicher oder Anmeldung nicht erreichbar. Bitte erneut versuchen.")
    res.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"})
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


def wecken():
    if WECKER["event"]:
        WECKER["event"].set()


async def api(req):
    action = req.match_info["action"]
    doc_id = req.match_info.get("id", "")
    if action == "liste" and req.method == "GET":
        return web.json_response(await asyncio.to_thread(johp.liste))
    if action == "dokument" and req.method == "GET":
        return web.json_response(await asyncio.to_thread(johp.dokument, doc_id))
    if action == "sidecar" and req.method == "GET":
        car = await asyncio.to_thread(johp.json_lesen, johp.pfad(doc_id, ".johp.json"))
        if car is None:
            raise web.HTTPNotFound(text="Noch kein Sidecar.")
        return web.Response(body=json.dumps(car, ensure_ascii=False, indent=2).encode(), content_type="application/json",
                            headers={"Content-Disposition": f'attachment; filename="{doc_id}.johp.json"'})
    if action == "bild" and req.method == "GET":
        try:
            nummer = int(req.query.get("seite", "1"))
        except ValueError:
            raise ValueError("Seite ungültig.") from None
        return web.Response(body=await asyncio.to_thread(johp.seitenbild, doc_id, nummer), content_type="image/png")
    if action == "hochladen" and req.method == "POST":
        name = urllib.parse.unquote(req.headers.get("X-Dateiname", ""))[:200]
        schema = req.headers.get("X-Schema", "ablage")
        daten = bytearray()
        async for chunk in req.content.iter_chunked(1 << 16):
            daten += chunk
            if len(daten) > johp.MAX_BYTES:
                raise ValueError("Die Datei ist größer als 25 MB.")
        doc_id = await asyncio.to_thread(johp.ablegen, name, bytes(daten), schema)
        wecken()
        return web.json_response({"id": doc_id})
    if req.method == "POST":
        p = await req.json()
        if not isinstance(p, dict):
            raise ValueError("Ungültige Anfrage.")
        if action == "neu":
            await asyncio.to_thread(johp.neu_lesen, doc_id, p.get("schema"))
            wecken()
            return web.json_response({"ok": True})
        if action == "bewerten":
            return web.json_response(await asyncio.to_thread(johp.bewerten, doc_id, p.get("urteil"), p.get("leser")))
        if action == "loeschen":
            await asyncio.to_thread(johp.entfernen, doc_id)
            return web.json_response({"ok": True})
        if action == "alle_neu":
            n = await asyncio.to_thread(johp.alle_neu_lesen)
            wecken()
            return web.json_response({"neu": n})
        if action == "stamm_alle":
            return web.json_response({"stufen": await asyncio.to_thread(johp_stamm.alle_abgleichen)})
        if action == "leeren":
            return web.json_response({"geloescht": await asyncio.to_thread(johp.leeren)})
    raise web.HTTPNotFound()


async def worker(app):
    """Liest wartende Dokumente nacheinander; räumt nach 72 Stunden auf (P4)."""
    WECKER["event"] = asyncio.Event()

    async def loop():
        while True:
            try:
                erledigt = await asyncio.to_thread(johp.schritt)
            except Exception as e:
                print("johp: Hintergrund " + type(e).__name__, flush=True)
                erledigt = None
            if erledigt:
                continue
            WECKER["event"].clear()
            try:
                await asyncio.wait_for(WECKER["event"].wait(), timeout=30)
            except asyncio.TimeoutError:
                pass
    task = asyncio.create_task(loop())
    yield
    task.cancel()
    with __import__("contextlib").suppress(asyncio.CancelledError):
        await task


def attach(app):
    app.cleanup_ctx.append(worker)
    app.router.add_get(PREFIX, heim)
    app.router.add_route("*", PREFIX + "/api/{action}", api)
    app.router.add_route("*", PREFIX + "/api/{action}/{id}", api)
    app.router.add_get(PREFIX + "/{name:.*}", seite)
