# SPDX-License-Identifier: AGPL-3.0-or-later
"""J127: Seite /johm/archiv/ im Mailarbeitsplatz.

Anmeldung wie /johm/admin (J35) und /johp: Open-WebUI-Konto, Administratoren und alle, die ein Postfach mit Kalender
bearbeiten. Schreibende Anfragen (POST) nur mit Ursprungsprüfung. Der Browser spricht nur mit johm; das Token des
Archiv-Dienstes sieht er nie, die patid_ext steht nie in einer URL (J127 (4)).

J127 (22)–(27): Jede offene Seite hat eine Sitzung. Solange sie lebt, liegen Listen, Dateien, Vorschauen und Volltext
der gewählten Personen im Arbeitsspeicher dieses Dienstes; beim Verlassen der Seite wird alles verworfen."""
import asyncio
import concurrent.futures
import os
import time
from pathlib import Path

from aiohttp import web

import archiv

ROOT = Path(__file__).parent
PREFIX = "/johm/archiv"
SEITEN = {"": ("archiv.html", "text/html"), "archiv.js": ("archiv.js", "application/javascript"),
          "archiv.css": ("archiv.css", "text/css"), "style.css": ("style.css", "text/css")}
ZUSTAND = {"sperre": None, "sitzungen": None, "ocr": None}
PARALLEL = 6   # archiv A21 (5): so viele Dateien holt johm gleichzeitig


def mine(path):
    return path == PREFIX or path.startswith(PREFIX + "/")


def sitzungen():
    if ZUSTAND["sitzungen"] is None:
        try:
            cfg = archiv.appointments.settings().get("archiv") or {}
        except Exception:
            cfg = {}

        def mb(k, v):
            try:
                return max(64, min(int(cfg.get(k) or v), 65536)) << 20
            except (TypeError, ValueError):
                return v << 20
        ZUSTAND["sitzungen"] = archiv.Sitzungen(mb("speicher_sitzung_mb", 1024), mb("speicher_gesamt_mb", 3072))
    return ZUSTAND["sitzungen"]


def sperre():
    if ZUSTAND["sperre"] is None:
        ZUSTAND["sperre"] = asyncio.Semaphore(PARALLEL)
    return ZUSTAND["sperre"]


def ocr_einstellung():
    """J127 (30): Texterkennung an/aus und wie viele Seiten gleichzeitig (Vorgabe: alle Kerne)."""
    try:
        cfg = archiv.appointments.settings().get("archiv") or {}
    except Exception:
        cfg = {}
    an = cfg.get("texterkennung", True) is not False
    try:
        n = int(cfg.get("texterkennung_parallel") or os.cpu_count() or 2)
    except (TypeError, ValueError):
        n = os.cpu_count() or 2
    return an, max(1, min(n, 256))


def ocr_pool():
    """Eigene Threads für die Texterkennung, damit Liste, Vorschau und Ansehen nie dahinter warten."""
    if ZUSTAND["ocr"] is None:
        n = ocr_einstellung()[1]
        ZUSTAND["ocr"] = concurrent.futures.ThreadPoolExecutor(max_workers=n, thread_name_prefix="archiv-ocr")
    return ZUSTAND["ocr"]


async def im_ocr_pool(fn, *args):
    return await asyncio.get_running_loop().run_in_executor(ocr_pool(), fn, *args)


def konto(user):
    return str((user or {}).get("id") or (user or {}).get("email") or "")


async def guard(req, handler, identity, allowed, hosts):
    """Eigene Prüfung für /johm/archiv; wird vom Wächter in desk.py vor allem anderen aufgerufen."""
    try:
        if req.method == "POST":
            if req.headers.get("Origin") not in {"https://" + h for h in hosts} or req.content_type != "application/json":
                raise web.HTTPForbidden(text="Ungültiger Ursprung.")
        if req.path != PREFIX:
            try:
                user = await asyncio.to_thread(identity, req.cookies.get("token", ""))
            except web.HTTPUnauthorized:
                # J127 (25): abgemeldet – die Sitzung dieser Seite ist sofort weg.
                sid = req.query.get("s") or req.headers.get("X-Archiv-Sitzung", "")
                if sid:
                    sitzungen().ende(sid, None, "konto abgemeldet")
                raise
            if not allowed(user):
                raise web.HTTPForbidden(text="Dieses Konto darf das Archiv nicht öffnen.")
            req["konto"] = konto(user)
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


def _sitzung(req, p=None):
    sid = p.get("sitzung") if p is not None else (req.query.get("s") or req.headers.get("X-Archiv-Sitzung", ""))
    return sitzungen().holen(sid, req["konto"])


# ---------------------------------------------------------------- Sitzung

async def sitzung_neu(req):
    await _koerper(req)
    return web.json_response({"sitzung": sitzungen().neu(req["konto"]), "leben": 30})


async def leben(req):
    s = _sitzung(req, await _koerper(req))
    return web.json_response({"ok": True, "holen": s.holen})


async def ende(req):
    p = await _koerper(req)
    sitzungen().ende(p.get("sitzung"), req["konto"], "seite verlassen")
    return web.json_response({"ok": True})


# ---------------------------------------------------------------- Suche, Liste

async def personen(req):
    p = await _koerper(req)
    return web.json_response(await asyncio.to_thread(archiv.personen, str(p.get("text", ""))[:200]))


async def arten(req):
    if not archiv.einstellungen():
        return web.json_response({"eingerichtet": False, "arten": []})
    return web.json_response({"eingerichtet": True, "arten": await asyncio.to_thread(archiv.arten)})


async def dokumente(req):
    p = await _koerper(req)
    s = _sitzung(req, p)
    codes = p.get("arten") or []
    if not isinstance(codes, list) or len(codes) > 40:
        raise ValueError
    pid, codes = str(p.get("patient", "")), sorted(str(c) for c in codes)
    von, bis = str(p.get("von") or ""), str(p.get("bis") or "")
    schluessel = (pid, tuple(codes), von, bis)
    liste = s.listen.get(schluessel)
    if liste is None:
        liste = await asyncio.to_thread(archiv.dokumente, pid, codes, von, bis)
        if not sitzungen().lebt(s):
            raise archiv.Fehler(410, "Sitzung abgelaufen. Bitte die Seite neu laden.", "SITZUNG_ABGELAUFEN")
        s.listen[schluessel] = liste
        s.personen.add(pid)
        asyncio.get_running_loop().create_task(vorab_holen(s, pid, liste))
    return web.json_response(liste)


async def vorab_holen(s, pid, liste):
    """J127 (23): alle Dateien der Liste parallel in den Arbeitsspeicher der Sitzung, dazu der Volltext (24)."""
    beginn = time.monotonic()
    kennungen = [f["kennung"] for d in liste.get("dokumente") or [] for f in d["dateien"] if f["kennung"] not in s.dateien]
    stand = s.holen.setdefault(pid, {"gesamt": 0, "geholt": 0, "fertig": False, "seiten": 0, "erkannt": 0})
    stand["gesamt"] += len(kennungen)
    stand["fertig"] = False
    gesamt = [0, 0]
    erkennen = []

    async def eine(k):
        async with sperre():
            if not sitzungen().lebt(s) or k in s.dateien:
                return
            try:
                typ, daten = await asyncio.to_thread(_ganz_holen, k)
            except Exception:
                return
            if not sitzungen().lebt(s) or not sitzungen().platz(s, len(daten)):
                return
            s.dateien[k] = (typ, daten)
            text = await asyncio.to_thread(archiv.volltext, daten, typ)
            if sitzungen().lebt(s):
                s.texte[k] = text
            stand["geholt"] += 1
            gesamt[0] += 1
            gesamt[1] += len(daten)
            # J127 (30): ohne brauchbare Textschicht Texterkennung, nachdem die Datei da ist (eigene Warteschlange).
            if len(text) < 40 and ocr_einstellung()[0] and archiv.art_erkennen(daten) != "dicom":
                erkennen.append(asyncio.get_running_loop().create_task(texterkennung(s, k, daten, stand)))

    try:
        await asyncio.gather(*(eine(k) for k in kennungen))
        await asyncio.gather(*erkennen, return_exceptions=True)
    finally:
        stand["fertig"] = True
        archiv.protokoll("vorab", gesamt[0], gesamt[1], beginn)


async def texterkennung(s, k, daten, stand):
    """Alle Seiten einer Datei mit Tesseract, so viele gleichzeitig wie eingestellt; Text nur in der Sitzung."""
    beginn = time.monotonic()
    if not sitzungen().lebt(s):
        return
    seiten = await im_ocr_pool(archiv.ocr_seiten, daten)
    stand["seiten"] += len(seiten)

    def eine_seite(png):
        return archiv.ocr(png) if sitzungen().lebt(s) else ""

    async def eine(png):
        t = await im_ocr_pool(eine_seite, png)
        stand["erkannt"] += 1
        return t

    texte = await asyncio.gather(*(eine(p) for p in seiten))
    if sitzungen().lebt(s):
        s.texte[k] = " ".join(t for t in texte if t)
    archiv.protokoll("texterkennung", len(seiten), sum(len(p) for p in seiten), beginn)


def _ganz_holen(k):
    with archiv.datei_oeffnen(k) as antwort:
        typ = antwort.headers.get("Content-Type", "application/octet-stream").split(";")[0].strip()
        daten = antwort.read(archiv.MAX_DATEI + 1)
    if len(daten) > archiv.MAX_DATEI:
        raise ValueError("zu groß")
    return typ, daten


async def volltext(req):
    p = await _koerper(req)
    s = _sitzung(req, p)
    woerter = archiv.woerter(str(p.get("text", ""))[:200])
    pid = str(p.get("patient", ""))
    return web.json_response({"treffer": archiv.treffer_volltext(s, woerter), "holen": s.holen.get(pid) or {},
                              "mit_text": sum(1 for t in s.texte.values() if t)})


# ---------------------------------------------------------------- Datei, Vorschau

async def datei(req):
    """Aus dem Speicher der Sitzung, sonst vom Archiv-Dienst in Stücken durchgereicht (J127 (4), (23), A17)."""
    beginn = time.monotonic()
    k = req.match_info["kennung"]
    s = _sitzung(req)
    art = "attachment" if req.query.get("laden") == "1" else "inline"

    def kopf(typ):
        return {"Content-Type": typ, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": f'{art}; filename="dokument.{archiv.ENDUNG.get(typ, "bin").lower()}"',
                # Eigene Regel ohne default-src, damit der Betrachter des Browsers läuft (wie J47).
                "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}

    if req.query.get("anzeige") == "1":
        # J127 (28): zum Ansehen jedes Bild als PDF aus dem Speicher; Herunterladen bleibt das Original.
        pdf = s.anzeigen.get(k)
        if pdf is None:
            if k in s.dateien:
                _typ, daten = s.dateien[k]
            else:
                _typ, daten = await asyncio.to_thread(_ganz_holen, k)
                if sitzungen().lebt(s) and sitzungen().platz(s, len(daten)):
                    s.dateien[k] = (_typ, daten)
            pdf = await asyncio.to_thread(archiv.anzeige_pdf, daten)
            if pdf is None:
                archiv.protokoll("ansehen", 0, len(daten), beginn, "FORMAT")
                # Der Browser öffnet „Ansehen“ in einem eigenen Tab: dort eine lesbare Zeile statt JSON.
                return web.Response(status=415, text="Format nicht lesbar – „Herunterladen“ liefert das Original.",
                                    content_type="text/plain", charset="utf-8")
            if pdf is not daten and sitzungen().lebt(s) and sitzungen().platz(s, len(pdf)):
                s.anzeigen[k] = pdf
        archiv.protokoll("ansehen", 1, len(pdf), beginn)
        return web.Response(body=pdf, headers=kopf("application/pdf"))
    if k in s.dateien:
        typ, daten = s.dateien[k]
        archiv.protokoll("datei aus sitzung", 1, len(daten), beginn)
        return web.Response(body=daten, headers=kopf(typ))
    antwort = await asyncio.to_thread(archiv.datei_oeffnen, k)
    gesamt = 0
    try:
        typ = antwort.headers.get("Content-Type", "application/octet-stream").split(";")[0].strip()
        res = web.StreamResponse(headers=kopf(typ))
        laenge = antwort.headers.get("Content-Length")
        if laenge and laenge.isdigit():
            res.content_length = int(laenge)
        await res.prepare(req)
        try:
            while True:
                stueck = await asyncio.to_thread(antwort.read, 1 << 16)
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
    """Erste Seite als PNG; aus dem Speicher der Sitzung, sonst geholt und dort abgelegt (J127 (12), (23))."""
    beginn = time.monotonic()
    k = req.match_info["kennung"]
    s = _sitzung(req)
    groesse = 1100 if req.query.get("gross") == "1" else 360
    bild = s.vorschauen.get((k, groesse))
    n = 0
    if bild is None:
        async with sperre():
            if k in s.dateien:
                typ, daten = s.dateien[k]
            else:
                try:
                    typ, daten = await asyncio.to_thread(_ganz_holen, k)
                except ValueError:
                    raise web.HTTPNotFound(text="Keine Vorschau.") from None
                if sitzungen().lebt(s) and sitzungen().platz(s, len(daten)):
                    s.dateien[k] = (typ, daten)
            n = len(daten)
            bild = await asyncio.to_thread(archiv.vorschau, daten, typ, groesse)
        if bild and sitzungen().lebt(s):
            s.vorschauen[(k, groesse)] = bild
    archiv.protokoll("vorschau", 1 if bild else 0, n, beginn)
    if not bild:
        raise web.HTTPNotFound(text="Keine Vorschau.")
    return web.Response(body=bild, content_type="image/png")


# ---------------------------------------------------------------- Zeitgeber

async def zeitgeber(app):
    """J127 (25), (26): unabhängig von Anfragen alle 15 s abgelaufene Sitzungen verwerfen; beim Beenden alle."""
    async def lauf():
        while True:
            await asyncio.sleep(15)
            try:
                sitzungen().aufraeumen()
            except Exception as e:
                print("Archiv: Zeitgeber " + type(e).__name__, flush=True)
    task = asyncio.create_task(lauf())
    try:
        yield
    finally:
        task.cancel()
        sitzungen().alle_verwerfen("dienst beendet")
        if ZUSTAND["ocr"] is not None:
            ZUSTAND["ocr"].shutdown(wait=False, cancel_futures=True)


def attach(app):
    app.cleanup_ctx.append(zeitgeber)
    app.router.add_get(PREFIX, heim)
    app.router.add_post(PREFIX + "/api/sitzung", sitzung_neu)
    app.router.add_post(PREFIX + "/api/leben", leben)
    app.router.add_post(PREFIX + "/api/ende", ende)
    app.router.add_post(PREFIX + "/api/personen", personen)
    app.router.add_get(PREFIX + "/api/arten", arten)
    app.router.add_post(PREFIX + "/api/dokumente", dokumente)
    app.router.add_post(PREFIX + "/api/volltext", volltext)
    app.router.add_get(PREFIX + "/api/datei/{kennung}", datei)
    app.router.add_get(PREFIX + "/api/vorschau/{kennung}", vorschau)
    app.router.add_get(PREFIX + "/{name:.*}", seite)
