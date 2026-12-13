# SPDX-License-Identifier: AGPL-3.0-or-later
"""J127: Seite /johm/archiv/ im Mailarbeitsplatz.

Anmeldung wie /johm/admin (J35) und /johp: Open-WebUI-Konto, Administratoren und alle, die ein Postfach mit Kalender
bearbeiten. Schreibende Anfragen (POST) nur mit Ursprungsprüfung. Der Browser spricht nur mit johm; das Token des
Archiv-Dienstes sieht er nie, die patid_ext steht nie in einer URL (J127 (4)).

J127 (22)–(27): Jede offene Seite hat eine Sitzung. Solange sie lebt, liegen Listen, Dateien, Vorschauen und Volltext
der gewählten Personen im Arbeitsspeicher dieses Dienstes; beim Verlassen der Seite wird alles verworfen."""
import asyncio
import json
import concurrent.futures
import os
import time
from pathlib import Path

from aiohttp import web

import archiv
import archiv_chat
import archiv_kartei
import richtlinien
import anruf
import versand

ROOT = Path(__file__).parent
PREFIX = "/johm/archiv"
SEITEN = {"": ("archiv.html", "text/html"), "archiv.js": ("archiv.js", "application/javascript"),
          "zeitleiste.js": ("zeitleiste.js", "application/javascript"),
          "wochen.js": ("wochen.js", "application/javascript"),     # J140 (12): Wochenansicht wie in johm Mail
          "archiv.css": ("archiv.css", "text/css"), "style.css": ("style.css", "text/css")}
ZUSTAND = {"sperre": None, "sitzungen": None, "ocr": None, "bild": None}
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


def bild_pool():
    """J127 (31): eigene Threads für Vorschauen und Ansehen-PDF im Hintergrund (halb so viele wie Kerne)."""
    if ZUSTAND["bild"] is None:
        n = max(2, (os.cpu_count() or 4) // 2)
        ZUSTAND["bild"] = concurrent.futures.ThreadPoolExecutor(max_workers=n, thread_name_prefix="archiv-bild")
    return ZUSTAND["bild"]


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
            req["user"] = user                         # J131 (8): Postfächer dieses Kontos
        res = await handler(req)
    except web.HTTPException as e:
        res = web.Response(status=e.status, text=e.text)
    except versand.Fehler as f:
        res = web.json_response({"fehler": f.text, "code": f.code}, status=f.status)
    except archiv.Fehler as f:
        if req.method == "GET" and ("/api/datei/" in req.path or "/api/vorschau/" in req.path):
            # J127 (34): in einem eigenen Tab ein Satz statt JSON
            res = web.Response(status=f.status, text=f.text, content_type="text/plain", charset="utf-8")
        else:
            res = web.json_response({"fehler": f.text, "code": f.code}, status=f.status)
    except ValueError:
        res = web.json_response({"fehler": "Ungültige Anfrage."}, status=400)
    except Exception as e:
        print("Archiv: Seite " + type(e).__name__ + " " + _stelle(e), flush=True)   # J130 (43): Datei und Zeile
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
    if not codes and not von and not bis and schluessel not in s.listen:
        vorrat_uebernehmen(s, pid)                       # J138 (7): beim Klingeln vorbereitet
    liste = s.listen.get(schluessel)
    stand = s.holen.get(pid) or {}
    if liste is not None and stand.get("dienst_weg") and stand.get("fertig"):
        # J127 (46 b): „Erneut versuchen“ nach einem Ausfall – die fehlenden Dateien noch einmal holen
        stand["dienst_weg"] = False
        asyncio.get_running_loop().create_task(vorab_holen(s, pid, liste))
    if liste is None:
        liste = await asyncio.to_thread(archiv.dokumente, pid, codes, von, bis)
        if not sitzungen().lebt(s):
            raise archiv.Fehler(410, "Sitzung abgelaufen. Bitte die Seite neu laden.", "SITZUNG_ABGELAUFEN")
        s.listen[schluessel] = liste
        s.personen.add(pid)
        asyncio.get_running_loop().create_task(vorab_holen(s, pid, liste))
    return web.json_response(liste)


# ---------------------------------------------------------------- J138 (7): beim Klingeln vorbereiten

VORRAT_KONTO = "anruf-vorrat"
VORRAT = {}     # pid -> sid der Vorrats-Sitzung (nur Arbeitsspeicher)


def _vorrat_sitzung(pid):
    sid = VORRAT.get(pid)
    if not sid:
        return None
    try:
        return sitzungen().holen(sid, VORRAT_KONTO)
    except archiv.Fehler:
        VORRAT.pop(pid, None)
        return None


async def vorrat_doks(pid):
    """Liste, Dateien und Vorschauen der Person in eine eigene Sitzung, die eine Seite danach übernimmt (J138 (7)).
    Wird sie nicht übernommen, verwirft das Aufräumen sie nach anruf.VORBEREITET_S Sekunden."""
    pid = str(pid)
    if not archiv.einstellungen() or _vorrat_sitzung(pid) is not None:
        return
    beginn = time.monotonic()
    s = sitzungen().holen(sitzungen().neu(VORRAT_KONTO), VORRAT_KONTO)
    s.halten_bis = time.monotonic() + anruf.VORBEREITET_S
    VORRAT[pid] = s.sid
    liste = await asyncio.to_thread(archiv.dokumente, pid, (), "", "")
    if not sitzungen().lebt(s):
        return
    s.listen[(pid, (), "", "")] = liste
    s.personen.add(pid)
    await vorab_holen(s, pid, liste, nur_kacheln=True)
    archiv.protokoll("vorrat", len(s.dateien), s.groesse(), beginn)


def vorrat_uebernehmen(s, pid):
    """Die Seite wählt die Person: Vorrat in ihre Sitzung, Vorrats-Sitzung verwerfen. True, wenn es einen gab."""
    v = _vorrat_sitzung(str(pid))
    VORRAT.pop(str(pid), None)
    if v is None or v is s:
        return False
    for name in ("listen", "dateien", "vorschauen", "texte", "seiten", "anzeigen", "alias", "generation", "hashes"):
        quelle = getattr(v, name)
        getattr(s, name).update({k: w for k, w in list(quelle.items()) if k not in getattr(s, name)})
    s.unlesbar |= v.unlesbar
    s.archiv_fehler |= v.archiv_fehler
    n = len(v.dateien)
    sitzungen().ende(v.sid, VORRAT_KONTO, grund="übernommen")
    archiv.protokoll("vorrat übernommen", n, s.groesse())
    liste = s.listen.get((str(pid), (), "", ""))
    if liste is not None:
        s.personen.add(str(pid))
        # alle Dateien noch einmal durch: Vorhandenes geht sofort, Fehlendes wird geholt, dann große Vorschauen und Texterkennung
        asyncio.get_running_loop().create_task(vorab_holen(s, str(pid), liste, alle=True))
    return True


async def vorab_holen(s, pid, liste, nur_kacheln=False, alle=False):
    """J127 (23), (33): alle Dateien der Liste parallel in die Sitzung; zuerst Kachel-Vorschauen, dann große Vorschauen
    und Ansehen-PDF, erst danach die Texterkennung. J138 (7): Für den Vorrat beim Klingeln nur Dateien und Kachel-
    Vorschauen – das Übrige macht die Seite, die ihn übernimmt."""
    beginn = time.monotonic()
    kennungen = [f["kennung"] for d in liste.get("dokumente") or [] for f in d["dateien"] if alle or f["kennung"] not in s.dateien]
    stand = s.holen.setdefault(pid, {"gesamt": 0, "geholt": 0, "fertig": False, "seiten": 0, "erkannt": 0,
                                     "bilder": 0, "bilder_fertig": 0})
    stand["gesamt"] += len(kennungen)
    stand["fertig"] = False
    gesamt = [0, 0]
    klein, geholt = [], []
    ZUSTAND["vorschau_aktiv"] = ZUSTAND.get("vorschau_aktiv", 0) + 1   # (33): Texterkennung wartet, solange > 0
    loop = asyncio.get_running_loop()

    async def eine(k):
        # Jede Datei der Liste wird genau einmal gezählt und weiterverarbeitet, auch wenn ein Klick (Vorschau,
        # Ansehen) sie schon geholt hat oder das Holen scheitert (Fehler 0.10.103–0.10.107: Zähler blieb stehen).
        try:
            if k in s.dateien:
                typ, daten = s.dateien[k]
            else:
                async with sperre():
                    if not sitzungen().lebt(s):
                        return
                    if k in s.dateien:
                        typ, daten = s.dateien[k]
                    else:
                        if stand.get("dienst_weg"):
                            return              # J127 (46 c): Dienst weg – nicht jede Datei einzeln warten lassen
                        try:
                            typ, daten = await holen(s, k)
                        except archiv.Fehler as f:
                            if f.code == "NICHT_ERREICHBAR":
                                stand["dienst_weg"] = True
                            return
                        except Exception:
                            return
            if not sitzungen().lebt(s):
                return
            text = s.texte.get(k)
            if text is None:
                text = await asyncio.to_thread(archiv.volltext, daten, typ)
                seiten = await asyncio.to_thread(archiv.seiten_text, daten) if len(text) >= 40 else []
                if sitzungen().lebt(s):
                    s.texte[k] = text
                    s.seiten[k] = seiten                       # J132
            gesamt[0] += 1
            gesamt[1] += len(daten)
            geholt.append((k, daten, text))
            # (33) Schritt 1: Kachel-Vorschau sofort, in der Reihenfolge der Liste.
            stand["bilder"] += 1
            klein.append(loop.create_task(vorschau_im_hintergrund(s, k, daten, stand, (360,), False)))
        finally:
            stand["geholt"] += 1

    try:
        await asyncio.gather(*(eine(k) for k in kennungen))
        await asyncio.gather(*klein, return_exceptions=True)
        if nur_kacheln:
            return
        # (33) Schritt 2: große Vorschauen und Ansehen-PDF.
        await asyncio.gather(*(vorschau_im_hintergrund(s, k, d, None, (1100,), True) for k, d, _t in geholt),
                             return_exceptions=True)
    finally:
        ZUSTAND["vorschau_aktiv"] -= 1
    try:
        # (33) Schritt 3: erst jetzt die Texterkennung (30).
        if ocr_einstellung()[0]:
            await asyncio.gather(*(texterkennung(s, k, d, stand) for k, d, t in geholt
                                   if len(t) < 40 and archiv.art_erkennen(d) not in ("dicom", "text", "docx", "zip")),
                                 return_exceptions=True)
    finally:
        stand["fertig"] = True
        archiv.protokoll("vorab", gesamt[0], gesamt[1], beginn)


async def vorschau_im_hintergrund(s, k, daten, stand, groessen, mit_pdf):
    try:
        await asyncio.get_running_loop().run_in_executor(bild_pool(), archiv.vorberechnen, sitzungen(), s, k, daten,
                                                         groessen, mit_pdf)
    except Exception as e:
        print("Archiv: Vorschau im Hintergrund " + type(e).__name__, flush=True)
    finally:
        if stand is not None:
            stand["bilder_fertig"] += 1


async def texterkennung(s, k, daten, stand):
    """J127 (30), (38 b): jede Seite eine eigene Aufgabe im Pool der Texterkennung; Text nur in der Sitzung."""
    beginn = time.monotonic()
    while ZUSTAND.get("vorschau_aktiv", 0) > 0 and sitzungen().lebt(s):   # (33)
        await asyncio.sleep(0.2)
    if not sitzungen().lebt(s):
        return
    plan = await im_ocr_pool(archiv.ocr_plan, daten)
    stand["seiten"] += len(plan)

    def eine_seite(aufgabe):
        return aufgabe() if sitzungen().lebt(s) else ""

    async def eine(aufgabe):
        # (33): Vorschauen einer anderen Person gehen vor.
        while ZUSTAND.get("vorschau_aktiv", 0) > 0 and sitzungen().lebt(s):
            await asyncio.sleep(0.2)
        t = await im_ocr_pool(eine_seite, aufgabe)
        stand["erkannt"] += 1
        return t

    texte = await asyncio.gather(*(eine(a) for a in plan))
    if sitzungen().lebt(s):
        s.texte[k] = " ".join(t for t in texte if t).lower()
        s.seiten[k] = [t or "" for t in texte]                  # J132: Seiten wie erkannt
    archiv.protokoll("texterkennung", len(plan), len(daten), beginn)


async def erneuern(s, k, gesehen):
    """J127 (34): die Liste, in der k steht, einmal neu abfragen und alle ihre Kennungen neu zuordnen. Warten mehrere
    Abrufe derselben Liste, fragt nur der erste; die übrigen nehmen dessen Zuordnung."""
    for schluessel, liste in list(s.listen.items()):
        if not any(f["kennung"] == k for d in liste.get("dokumente") or [] for f in d["dateien"]):
            continue
        sp = ZUSTAND.setdefault("erneuern", {}).setdefault((s.sid, schluessel), asyncio.Lock())
        async with sp:
            if s.generation.get(schluessel, 0) != gesehen.get(schluessel, 0):
                return s.alias.get(k)          # inzwischen von einem anderen Abruf erneuert
            neu = await asyncio.to_thread(archiv.dokumente, *schluessel)
            zuordnung = archiv.zuordnen(liste, neu)
            if sitzungen().lebt(s):
                s.alias.update(zuordnung)
                s.generation[schluessel] = s.generation.get(schluessel, 0) + 1
            archiv.protokoll("erneuert", len(zuordnung))
            return zuordnung.get(k)
    return None


async def holen(s, k):
    """Datei aus der Sitzung, sonst vom Dienst; eine unbekannte Kennung wird einmal erneuert (J127 (34))."""
    if k in s.dateien:
        return s.dateien[k]
    if k in s.archiv_fehler:
        raise archiv.Fehler(422, "Im Praxisarchiv nicht lesbar.", "DATEI_NICHT_LESBAR")
    gesehen = dict(s.generation)
    try:
        typ, daten = await asyncio.to_thread(_ganz_holen, s.alias.get(k, k))
    except archiv.Fehler as f:
        if f.code == "DATEI_NICHT_LESBAR":          # J127 (37): nicht erneut anfragen
            s.archiv_fehler.add(k)
            s.merke(k)
            raise
        if f.code != "KENNUNG_ABGELAUFEN":
            raise
        neu = await erneuern(s, k, gesehen)
        if not neu:
            raise
        typ, daten = await asyncio.to_thread(_ganz_holen, neu)
    if sitzungen().lebt(s) and sitzungen().platz(s, len(daten)):
        s.dateien[k] = (typ, daten)
        s.hashes[k] = __import__("hashlib").sha256(daten).hexdigest()   # (38 i), vollständig für V17d
    return typ, daten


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
    try:
        seit = int(p.get("seit") or 0)
    except (TypeError, ValueError):
        seit = 0
    stempel, geaendert = s.seit(seit)
    return web.json_response({"treffer": archiv.treffer_volltext(s, woerter), "holen": s.holen.get(pid) or {},
                              "mit_text": sum(1 for t in s.texte.values() if t),
                              "archiv_fehler": sorted(s.archiv_fehler), "unlesbar": sorted(s.unlesbar),
                              "stempel": stempel, "geaendert": geaendert, "hashes": dict(s.hashes)})


# ---------------------------------------------------------------- Datei, Vorschau

def _alle(req, k):
    """J127 (36): Kennungen aller Dateien eines Dokuments (erste aus dem Pfad, weitere aus `alle`)."""
    weitere = [x for x in str(req.query.get("alle") or "").split(",") if x][:50]
    if not all(archiv.KENNUNG.match(x) for x in [k, *weitere]):
        raise archiv.Fehler(400, "Kennung ungültig.", "KENNUNG_UNGUELTIG")
    return [k, *weitere]


async def _anzeige_einer(s, k):
    """PDF zum Ansehen einer Datei aus der Sitzung oder neu erzeugt; ("text", bytes) für Text und Word ohne PDF."""
    pdf = s.anzeigen.get(k)
    if pdf is not None:
        return "pdf", pdf
    _typ, daten = await holen(s, k)
    art = archiv.art_erkennen(daten)
    if art == "pdf":
        return "pdf", daten
    if art in archiv.BUERO:
        pdf = await asyncio.to_thread(archiv.buero_pdf, daten)
        if pdf:
            if sitzungen().lebt(s) and sitzungen().platz(s, len(pdf)):
                s.anzeigen[k] = pdf
            return "pdf", pdf
        if art == "docx":
            return "text", archiv.docx_text(daten).encode("utf-8")
        return None, None
    if art == "text":
        return "text", daten
    if art == "zip" or k in s.unlesbar:
        return None, None
    pdf = await asyncio.to_thread(archiv.anzeige_pdf, daten)
    if pdf is None:
        s.unlesbar.add(k)
        return None, None
    if sitzungen().lebt(s) and sitzungen().platz(s, len(pdf)):
        s.anzeigen[k] = pdf
    return "pdf", pdf


async def datei(req):
    """Ansehen (eine PDF aus allen Dateien des Dokuments) oder Herunterladen (Original; bei mehreren Dateien ein ZIP
    der Originale). Alles aus der Sitzung bzw. über holen() (J127 (23), (28), (34)–(37))."""
    beginn = time.monotonic()
    k = req.match_info["kennung"]
    s = _sitzung(req)
    ks = _alle(req, k)
    art = "attachment" if req.query.get("laden") == "1" else "inline"

    def kopf(typ, endung=None):
        endung = endung or archiv.ENDUNG.get(typ, "bin").lower()
        return {"Content-Type": typ, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": f'{art}; filename="dokument.{endung}"',
                # Eigene Regel ohne default-src, damit der Betrachter des Browsers läuft (wie J47).
                "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}

    def satz(status, text):
        return web.Response(status=status, text=text, content_type="text/plain", charset="utf-8")

    if req.query.get("anzeige") == "1":
        schluessel = "+".join(ks)
        if len(ks) > 1 and schluessel in s.anzeigen:
            pdf = s.anzeigen[schluessel]
        else:
            teile = [await _anzeige_einer(s, x) for x in ks]
            if len(ks) == 1 and teile[0][0] == "text":
                # J127 (32), (35): Text unverändert, Word als Text, mit Zeichensatz im Kopf
                h = kopf("text/plain")
                h["Content-Type"] = "text/plain; charset=" + archiv.text_zeichensatz(teile[0][1])
                archiv.protokoll("ansehen text", 1, len(teile[0][1]), beginn)
                return web.Response(body=teile[0][1], headers=h)
            pdfs = [b for t, b in teile if t == "pdf"]
            if not pdfs:
                archiv.protokoll("ansehen", 0, 0, beginn, "FORMAT")
                return satz(415, "Format nicht lesbar – „Herunterladen“ liefert das Original.")
            pdf = pdfs[0] if len(pdfs) == 1 else await asyncio.to_thread(archiv.pdf_zusammen, pdfs)
            if len(ks) > 1 and pdf and sitzungen().lebt(s) and sitzungen().platz(s, len(pdf)):
                s.anzeigen[schluessel] = pdf
        archiv.protokoll("ansehen", len(ks), len(pdf), beginn)
        return web.Response(body=pdf, headers=kopf("application/pdf"))
    # Herunterladen
    dateien = [await holen(s, x) for x in ks]
    if len(dateien) == 1:
        typ, daten = dateien[0]
        archiv.protokoll("datei", 1, len(daten), beginn)
        return web.Response(body=daten, headers=kopf(typ))
    paket = await asyncio.to_thread(archiv.zip_originale, dateien)
    archiv.protokoll("datei zip", len(dateien), len(paket), beginn)
    return web.Response(body=paket, headers=kopf("application/zip", "zip"))


async def vorschau(req):
    """Erste Seite als PNG; aus dem Speicher der Sitzung, sonst geholt und dort abgelegt (J127 (12), (23))."""
    beginn = time.monotonic()
    k = req.match_info["kennung"]
    s = _sitzung(req)
    groesse = 1100 if req.query.get("gross") == "1" else 360
    try:
        seite = max(1, min(int(req.query.get("seite") or 1), 2000))
    except ValueError:
        seite = 1
    schluessel = (k, groesse) if seite == 1 else (k, groesse, seite)
    bild = s.vorschauen.get(schluessel)
    n = 0
    if bild is None and k in s.unlesbar:
        raise web.HTTPNotFound(text="Keine Vorschau.")
    if bild is None:
        # Ein Klick wartet nie auf das Vorab-Holen: liegt die Datei schon in der Sitzung, sofort erzeugen.
        try:
            typ, daten = await holen(s, k)
        except ValueError:
            raise web.HTTPNotFound(text="Keine Vorschau.") from None
        n = len(daten)
        bild = await asyncio.to_thread(archiv.vorschau, daten, typ, groesse, seite)
        if bild and sitzungen().lebt(s):
            s.vorschauen[schluessel] = bild
        elif not bild and seite == 1 and archiv.art_erkennen(daten) not in archiv.KEIN_BILD:
            s.unlesbar.add(k)
            s.merke(k)
    archiv.protokoll("vorschau", 1 if bild else 0, n, beginn)
    if not bild:
        raise web.HTTPNotFound(text="Keine Vorschau.")
    return web.Response(body=bild, content_type="image/png")


# ---------------------------------------------------------------- Zeitgeber

# ---------------------------------------------------------------- Versand (J130)

def _datei_der_person(s, pid, k):
    """(Dokument, Datei) zur Kennung k aus den Listen dieser Person in der Sitzung, sonst None."""
    for schluessel, liste in list(s.listen.items()):
        if schluessel[0] != pid:
            continue
        for d in liste.get("dokumente") or []:
            for f in d.get("dateien") or []:
                if f.get("kennung") == k:
                    return d, f
    return None


async def _versand_pdf(s, k):
    """J130 (26): eine Datei als PDF – dieselbe wie für „Ansehen“ (Bilder, DICOM, Fax, Bürodateien), Text über
    LibreOffice; None, wenn sie sich nicht umwandeln lässt."""
    try:
        art, daten = await _anzeige_einer(s, k)
        if art == "pdf":
            return daten
        if art == "text":
            _typ, roh = await holen(s, k)
            if archiv.art_erkennen(roh) == "text":
                return await asyncio.to_thread(versand.text_pdf, roh)
    except archiv.Fehler:
        raise                                   # Archiv-Dienst weg, Liste abgelaufen: das muss die MFA sehen
    except Exception as e:
        versand.protokoll("pdf", 0, beginn=None, code=type(e).__name__)   # (27): nur dieses Dokument fehlt
    return None


def _auswahl(s, pid, p):
    """Person, Auswahl und Zugehörigkeit prüfen; [(Dokument, [Kennungen])] in der Reihenfolge der Auswahl."""
    if pid not in s.personen or not archiv.PID.match(pid):
        raise archiv.Fehler(400, "Person ungültig. Bitte die Seite neu laden.", "PERSON_UNGUELTIG")
    ks = p.get("dateien")
    if not isinstance(ks, list) or not 1 <= len(ks) <= 200 or not all(isinstance(k, str) and archiv.KENNUNG.match(k) for k in ks) \
            or len(set(ks)) != len(ks):
        raise archiv.Fehler(400, "Auswahl ungültig.", "AUSWAHL_UNGUELTIG")
    gruppen = {}
    for k in ks:
        gefunden = _datei_der_person(s, pid, k)
        if not gefunden:
            raise archiv.Fehler(400, "Die Auswahl stammt aus einer älteren Liste (etwa vor einem Neustart oder Mitternacht). Bitte „Auswahl leeren“ und die Dokumente neu wählen.",
                                "AUSWAHL_FREMD")
        gruppen.setdefault(id(gefunden[0]), (gefunden[0], []))[1].append(k)
    return list(gruppen.values())


async def _als_pdfa(s, gruppen):
    """J130 (25)–(27): je Dokument eine PDF/A (Serien in eine); b"" für ein Dokument, das sich nicht umwandeln lässt.
    Das Ergebnis bleibt in der Sitzung (`pdfa:` + Kennungen), damit Prüfen und Versenden nicht doppelt rechnen."""
    out = []
    for d, ks in gruppen:
        schluessel = "pdfa:" + "+".join(ks)
        pdf = s.anzeigen.get(schluessel)
        if pdf is None:
            teile = []
            for k in ks:
                async with sperre():
                    teile.append(await _versand_pdf(s, k))
            pdf = b""
            if teile and all(teile):
                ganz = teile[0] if len(teile) == 1 else await asyncio.to_thread(archiv.pdf_zusammen, teile)
                pdf = (await asyncio.to_thread(versand.pdfa, ganz) if ganz else None) or b""
            if sitzungen().lebt(s) and sitzungen().platz(s, len(pdf)):
                s.anzeigen[schluessel] = pdf
        out.append((d, pdf))
    return out


def _fehlen(ergebnis):
    return [{"datum": d.get("datum_text") or d.get("datum") or "", "art": d.get("art") or "",
             "beschreibung": d.get("beschreibung") or ""} for d, pdf in ergebnis if not pdf]


async def versand_pruefen(req):
    """J130 (23), (27): vor dem Bereitstellen alle Dokumente in PDF/A umwandeln und sagen, welche nicht gehen."""
    beginn = time.monotonic()
    p = await _koerper(req)
    s = _sitzung(req, p)
    ergebnis = await _als_pdfa(s, _auswahl(s, str(p.get("patient", "")), p))
    fehlen = _fehlen(ergebnis)
    versand.protokoll("pdfa geprüft", len(ergebnis) - len(fehlen), sum(len(x) for _d, x in ergebnis), beginn,
                      f"{len(fehlen)} nicht umwandelbar" if fehlen else "")
    return web.json_response({"dokumente": len(ergebnis) - len(fehlen), "fehlen": fehlen})


async def _fusszeilen(s, gruppen_fertig):
    """V17d: je Dokument die Fußzeilen seiner Seiten – SHA-256 der Originaldatei, aus der die Seite stammt."""
    import hashlib
    m = len(gruppen_fertig)
    alle, originale = [], []
    for j, (_d, pdf, ks) in enumerate(gruppen_fertig, 1):
        zeilen, eigene = [], []
        for k in ks:
            _typ, roh = await holen(s, k)
            sha = hashlib.sha256(roh).hexdigest()
            eigene.append(sha)
            einzel = await _versand_pdf(s, k)
            zeilen += [sha] * max(1, archiv.pdf_seiten(einzel) if einzel else 1)
        n = archiv.pdf_seiten(pdf) or len(zeilen)
        zeilen = (zeilen + [zeilen[-1]] * n)[:n]
        alle.append([f"Original SHA-256: {zeilen[i]} · Dokument {j} von {m}, Seite {i + 1} von {n}" for i in range(n)])
        originale.append(eigene)
    return alle, originale


def _heute():
    from zoneinfo import ZoneInfo
    return __import__("datetime").datetime.now(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y")


async def versenden(req):
    """J130, versand V17, V17a–d: die Auswahl als eine PDF (ab 50 MB in Teilen) – diagonal ganz leicht das
    Wasserzeichen (Praxis, Datum, Person, Vorgangsnummer), unten je Seite die SHA-256 des Originals, Eigenschaften
    gesetzt, AES-256 mit einem eigenen Passwort je Sendung (nur in dieser Antwort, nirgends gespeichert). Abrufcode wie
    bisher von johm, Zeile im Spiegel je Teil. Erst werden alle Teile gebaut, dann hochgeladen."""
    import hashlib
    import shutil
    beginn = time.monotonic()
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = str(p.get("patient", ""))
    gruppen = _auswahl(s, pid, p)
    if p.get("gesehen") is not True:
        raise archiv.Fehler(400, "Bitte bestätigen, dass alle Dokumente angesehen wurden (J126 (8)).", "NICHT_BESTAETIGT")
    cfg = versand.einstellungen()
    if not cfg:
        raise archiv.Fehler(503, "Versand nicht eingerichtet (Adresse des Versanddienstes oder Schlüssel fehlt).", "VERSAND_FEHLT")
    if not shutil.which("qpdf"):
        raise archiv.Fehler(503, "Die PDF kann nicht verschlüsselt werden: das Programm qpdf fehlt auf dem Server "
                                 "(apt install qpdf). Es wurde nichts bereitgestellt.", "QPDF_FEHLT")
    ergebnis = await _als_pdfa(s, gruppen)
    fertig = [(d, pdf, ks) for (d, pdf), (_d2, ks) in zip(ergebnis, gruppen) if pdf]
    if not fertig:
        raise archiv.Fehler(422, "Keines der Dokumente ließ sich in eine PDF umwandeln; es wurde nichts bereitgestellt.",
                            "NICHTS_UMWANDELBAR")
    groesse = sum(len(pdf) for _d, pdf, _k in fertig)
    if groesse > versand.MAX_PAKET:
        raise archiv.Fehler(413, "Die Auswahl ist zu groß für einen Versand.", "PAKET_ZU_GROSS")
    fuesse, originale = await _fusszeilen(s, fertig)
    info_person = await asyncio.to_thread(versand.person, pid)
    r = versand.regeln()
    praxis = (r.get("kopf") or ["der Praxis"])[0]
    name = info_person.get("name") or "die Patientin / den Patienten"
    datum, vorgang = _heute(), versand.vorgangsnummer()
    plan = versand.teile_planen([(len(pdf), len(fuesse[i])) for i, (_d, pdf, _k) in enumerate(fertig)])
    n = len(plan)
    passwort = versand.code_erzeugen(r["zeichen"], r["laenge"])          # V17a: Passwort der PDF, je Sendung
    gebaut = []
    for i, teil in enumerate(plan, 1):
        stuecke, zeilen, shas = [], [], []
        for idx, a, b in teil:
            pdf = fertig[idx][1]
            ganz_dok = (a, b) == (1, len(fuesse[idx]))
            stuecke.append(pdf if ganz_dok else await asyncio.to_thread(versand.seiten_auswaehlen, pdf, a, b))
            zeilen += fuesse[idx][a - 1:b]
            shas += [x for x in originale[idx] if x not in shas]
        ganz = stuecke[0] if len(stuecke) == 1 else await asyncio.to_thread(archiv.pdf_zusammen, stuecke)
        if not ganz:
            raise archiv.Fehler(500, "Die PDF ließ sich nicht zusammenfügen; es wurde nichts bereitgestellt.", "PDF_ZUSAMMEN")
        teil_text = f" · Teil {i} von {n}" if n > 1 else ""
        diagonal = f"Bereitgestellt von {praxis} am {datum} für {name} · Vorgang {vorgang}{teil_text}"
        info = {"Title": versand.pdf_name(i, n)[:-4], "Author": praxis, "Subject": f"Vorgang {vorgang}{teil_text}",
                "Keywords": f"Bereitgestellt am {datum} für {name}"}
        try:
            aus = await asyncio.to_thread(versand.ausgabe_pdf, ganz, diagonal, zeilen, info, passwort)
        except versand.Fehler as f:
            raise archiv.Fehler(f.status, f.text, f.code) from None
        gebaut.append((aus, shas))
    code = versand.code_erzeugen(r["zeichen"], r["laenge"])
    teile = []
    for i, (aus, shas) in enumerate(gebaut, 1):
        hoch = await asyncio.to_thread(versand.hochladen, cfg, aus, r["downloads"], r["tage"], code,
                                       datei_name=versand.pdf_name(i, n), typ="application/pdf")
        await asyncio.to_thread(versand.vermerken, pid, hoch, code)
        versand.vermerk_vorgang(vorgang, i, n, hoch["kennung"], hashlib.sha256(aus).hexdigest(), shas)
        teile.append({"teil": i, "link": hoch["link"], "griff": versand.griff(hoch["kennung"]),
                      "bis": hoch["ablauf"].replace(tzinfo=__import__("datetime").timezone.utc).isoformat(),
                      "groesse": len(aus)})
    links = [t["link"] for t in teile]
    for t in teile:
        s.vorgaenge[t["griff"]] = links                                # Mail und Abholschein nennen alle Teile
    versand.protokoll("versendet", len(fertig), sum(len(a) for a, _s in gebaut), beginn, f"{n} Teil" + ("e" if n > 1 else ""))
    return web.json_response({"link": links[0], "links": links, "code": code, "pdf_passwort": passwort,
                              "vorgang": vorgang, "teile": n, "dateien": len(fertig), "fehlen": _fehlen(ergebnis),
                              "griff": teile[0]["griff"], "bis": teile[0]["bis"]})


VOM_PC = "vom-pc"


async def hochladen(req):
    """J144 (19): eine Datei vom PC in die Sitzung, als Dokument „Vom PC“ der gewählten Person – damit sie mit dem
    Versand (J130) im selben Paket über Gokapi geht wie die Archiv-Dokumente. Nur im Arbeitsspeicher der Sitzung;
    die Datei gehört nur zu dieser Sitzung und erscheint nicht in der Dokumentliste der Archiv-Seite."""
    import base64
    import hashlib
    import mimetypes
    import re
    import secrets
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = str(p.get("patient", ""))
    if pid not in s.personen or not archiv.PID.match(pid):
        raise archiv.Fehler(400, "Person ungültig. Bitte die Person neu wählen.", "PERSON_UNGUELTIG")
    try:
        daten = base64.b64decode(str(p.get("daten", "")), validate=True)
    except ValueError:
        raise archiv.Fehler(400, "Datei ungültig.", "DATEI_UNGUELTIG") from None
    name = re.sub(r"[^\w .,()+-]", "_", " ".join(str(p.get("name") or "").split()))[:120].strip(" .") or "Datei"
    if not daten:
        raise archiv.Fehler(400, "Leere Datei: " + name, "DATEI_LEER")
    if len(daten) > versand.MAX_PAKET or len(daten) > archiv.MAX_DATEI:
        raise archiv.Fehler(413, "Die Datei ist zu groß für einen Versand: " + name, "DATEI_ZU_GROSS")
    if not sitzungen().platz(s, len(daten)):
        raise archiv.Fehler(413, "Zu viele Dateien auf einmal. Bitte weniger anhängen.", "KEIN_PLATZ")
    k = "pc" + secrets.token_urlsafe(18)
    typ = mimetypes.guess_type(name)[0] or "application/octet-stream"
    endung = name.rsplit(".", 1)[-1].upper()[:6] if "." in name else archiv.ENDUNG.get(typ, "")
    s.dateien[k] = (typ, daten)
    s.hashes[k] = hashlib.sha256(daten).hexdigest()
    heute = _heute()
    doc = {"datum": "", "datum_text": heute, "art_code": "", "art": "Vom PC", "beschreibung": name, "freitext": "",
           "dateien": [{"kennung": k, "typ": typ, "endung": endung, "seiten": None}], "seiten": None}
    s.listen.setdefault((pid, (VOM_PC,), "", ""), {"dokumente": [], "gesamt": 0, "gekuerzt": False, "unbekannt": False})["dokumente"].append(doc)
    versand.protokoll("datei vom pc", 1, len(daten))
    return web.json_response({"kennung": k})


def _stelle(e):
    """Datei und Zeile, an der eine Ausnahme entstand (letzter Rahmen mit eigenem Code), ohne Inhalte."""
    import os
    import traceback
    rahmen = traceback.extract_tb(e.__traceback__)
    eigene = [r for r in rahmen if "/johm" in r.filename or "quelle" in r.filename] or rahmen
    if not eigene:
        return ""
    r = eigene[-1]
    return f"{os.path.basename(r.filename)}:{r.lineno}"


async def versand_zuordnung(req):
    """J130 (35)–(40): auf Wunsch die Person in den Dokumenten lesen (wie johp, nur im RAM) und mit dem Spiegel
    vergleichen; je Aufruf die Dokumente der übergebenen Kennungen (die Seite schickt eines nach dem anderen)."""
    from pathlib import Path
    import johp
    beginn = time.monotonic()
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = str(p.get("patient", ""))
    gruppen = _auswahl(s, pid, p)
    ident = await asyncio.to_thread(versand.identitaet, pid)
    ergebnis = await _als_pdfa(s, gruppen)
    out = []
    for (d, pdf), (_d, ks) in zip(ergebnis, gruppen):
        if not pdf:
            out.append({"kennungen": ks, "ergebnis": "keine", "stufe": "nicht_umwandelbar"})
            continue
        async with chat_sperre():
            while ZUSTAND.get("vorschau_aktiv", 0) > 0 and sitzungen().lebt(s):   # Vorschauen gehen vor (J127 (33))
                await asyncio.sleep(0.2)
            if not sitzungen().lebt(s):
                raise archiv.Fehler(410, "Die Sitzung ist abgelaufen.", "SITZUNG_ABGELAUFEN")

            def lesen(pdf=pdf):
                with archiv.ram_ordner() as ordner:
                    datei = Path(ordner) / "dokument.pdf"
                    datei.write_bytes(pdf)
                    _n, _t, _q, _a, barcode, _h, leser = johp.lesen(datei, Path(ordner), "ablage")
                return {"barcode": barcode, "leser": leser}
            try:
                car = await asyncio.to_thread(lesen)
            except Exception as e:                       # J130 (43): ein Dokument, kein interner Fehler
                versand.protokoll("zuordnung lesen", 0, beginn=None, code=type(e).__name__ + " " + _stelle(e))
                out.append({"kennungen": ks, "ergebnis": "keine", "stufe": "lesen_fehlgeschlagen"})
                continue
        bewertung = versand.zuordnung_bewerten(car, ident)
        del car
        out.append({"kennungen": ks, **bewertung})
    zahl = {k: sum(1 for x in out if x["ergebnis"] == k) for k in ("passt", "passt_nicht", "keine")}
    versand.protokoll("zuordnung geprüft", len(out), beginn=beginn,
                      code=f"passt {zahl['passt']}, passt nicht {zahl['passt_nicht']}, keine {zahl['keine']}")
    return web.json_response({"dokumente": out, "spiegel": bool(ident)})


def _iso(t):
    return t.isoformat() if t else ""


async def pakete(req):
    """J130 (18): gültige Pakete der Person – ohne Link und Code; die zeigt erst „anzeigen“."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = str(p.get("patient", ""))
    if pid not in s.personen or not archiv.PID.match(pid):
        raise archiv.Fehler(400, "Person ungültig.", "PERSON_UNGUELTIG")
    if not versand.einstellungen():
        return web.json_response({"eingerichtet": False, "pakete": []})
    liste = await asyncio.to_thread(versand.pakete, pid)
    return web.json_response({"eingerichtet": True,
                              "pakete": [{"griff": x["griff"], "angelegt": _iso(x["angelegt"]), "bis": _iso(x["bis"])} for x in liste]})


async def paket_zeigen(req):
    """J130 (18): Link und Code eines gültigen Pakets erneut anzeigen; Protokoll „Code erneut angezeigt“."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = str(p.get("patient", ""))
    if pid not in s.personen or not archiv.PID.match(pid):
        raise archiv.Fehler(400, "Person ungültig.", "PERSON_UNGUELTIG")
    liste = await asyncio.to_thread(versand.pakete, pid)
    treffer = [x for x in liste if x["griff"] == str(p.get("griff", ""))]
    if len(treffer) != 1:
        raise archiv.Fehler(404, "Dieses Paket ist nicht mehr gültig.", "PAKET_WEG")
    versand.protokoll("code erneut angezeigt")
    x = treffer[0]
    return web.json_response({"link": x["link"], "code": x["code"], "bis": _iso(x["bis"])})


async def _gueltiges_paket(s, p):
    """Person der Sitzung und ein gültiges Paket dieser Person über den Griff (J130 (18))."""
    pid = str(p.get("patient", ""))
    if pid not in s.personen or not archiv.PID.match(pid):
        raise archiv.Fehler(400, "Person ungültig.", "PERSON_UNGUELTIG")
    liste = await asyncio.to_thread(versand.pakete, pid)
    treffer = [x for x in liste if x["griff"] == str(p.get("griff", ""))]
    if len(treffer) != 1:
        raise archiv.Fehler(404, "Dieses Paket ist nicht mehr gültig.", "PAKET_WEG")
    return pid, treffer[0]


def _erstes_postfach(req):
    boxen = versand.postfaecher(req.get("user") or {})
    if not boxen:
        raise archiv.Fehler(403, "Für dieses Konto ist kein Postfach freigegeben; der Link kann nicht per Mail gehen.",
                            "KEIN_POSTFACH")
    return boxen[0]


async def versand_mail_vorschlag(req):
    """J131 (8), (9): Absender (erstes Postfach) und Mailadresse aus dem Spiegel als Vorschlag."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid, _x = await _gueltiges_paket(s, p)
    info = await asyncio.to_thread(versand.person, pid)
    try:
        absender = _erstes_postfach(req)["config"]["sender"]
    except archiv.Fehler:
        absender = ""
    return web.json_response({"an": info["email"], "kartei": info["email"], "absender": absender})


async def versand_mail(req):
    """J131 (1), (8), (10): Link per Mail an die eingegebene Adresse, aus dem ersten Postfach, ohne Code."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid, x = await _gueltiges_paket(s, p)
    an = versand.adresse_pruefen(p.get("an"))
    box = _erstes_postfach(req)
    info = await asyncio.to_thread(versand.person, pid)
    links = s.vorgaenge.get(x["griff"]) or [x["link"]]                 # V17c: alle Teile in einer Mail
    betreff, text = versand.texte(info["name"], "\n".join(links), versand.ortszeit(x["bis"]), versand.regeln()["downloads"])
    try:
        absender, hinweis = await asyncio.to_thread(versand.mail_senden, box, an, betreff, text)
    except versand.CodeInMail:
        raise archiv.Fehler(409, "Die Vorlage enthält einen gültigen Abholcode; nicht gesendet. Bitte die Vorlage prüfen.",
                            "CODE_IN_VORLAGE") from None
    return web.json_response({"hinweis": f"Link an {an} gesendet (von {absender}).{hinweis}"})


async def abholschein(req):
    """J131 (3), (5), (10)–(12): Abholschein zum Drucken – Kopf, Text der Vorlage, Link, QR-Code und Code; nur in
    dieser Antwort, nichts gespeichert."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid, x = await _gueltiges_paket(s, p)
    info = await asyncio.to_thread(versand.person, pid)
    r = versand.regeln()
    bis = versand.ortszeit(x["bis"])
    links = s.vorgaenge.get(x["griff"]) or [x["link"]]                 # V17c: alle Teile auf einem Schein
    _betreff, text = versand.texte(info["name"], "\n".join(links), bis, r["downloads"])
    qr = await asyncio.to_thread(versand.qr_svg, x["link"])
    versand.protokoll("abholschein erzeugt", 1 if qr else 0)
    return web.json_response({"kopf": r["kopf"], "text": text, "link": x["link"], "code": x["code"], "bis": bis,
                              "qr": qr})


# ---------------------------------------------------------------- J132: Chat über das Archiv einer Person

def chat_einstellung():
    """Modell und Seiten je Frage aus dem Abschnitt `archiv` (Vorgaben: Modell von johm, 12). Der Kontext ist fest
    32768 (J19), damit Ollama das Modell nicht neu lädt."""
    try:
        cfg = archiv.appointments.settings().get("archiv") or {}
    except Exception:
        cfg = {}
    import mail
    modell = str(cfg.get("chat_modell") or getattr(mail, "MODEL", "qwen3.8:27b"))
    try:
        seiten = max(1, min(int(cfg.get("chat_seiten") or archiv_chat.SEITEN), 40))
    except (TypeError, ValueError):
        seiten = archiv_chat.SEITEN
    return getattr(mail, "API", "http://127.0.0.1:11435"), modell, seiten


def chat_sperre():
    """Eine Frage nach der anderen am Modell (die Grafikkarte teilt sich John mit Mail und Texterkennung)."""
    if ZUSTAND.get("chat") is None:
        ZUSTAND["chat"] = asyncio.Semaphore(1)
    return ZUSTAND["chat"]


def _chat_person(s, p):
    pid = str(p.get("patient", ""))
    if pid not in s.personen or not archiv.PID.match(pid):
        raise archiv.Fehler(400, "Person ungültig. Bitte die Seite neu laden.", "PERSON_UNGUELTIG")
    return pid


async def _kartei_holen(s, pid):
    """J133: Kartei der Person aus dem Spiegel in die Sitzung, einmal je Sitzung und Person (nur Arbeitsspeicher)."""
    k = s.kartei.get(pid)
    if k is None or k.get("fehlt") in ("NICHT_ERREICHBAR", "FEHLER"):
        k = anruf.zentrale().vorrat_holen(pid)              # J136 (4): beim Klingeln schon vorbereitet
        if k is None:
            k = await asyncio.get_running_loop().run_in_executor(None, archiv_kartei.laden, pid)
        if sitzungen().lebt(s):
            s.kartei[pid] = k
    return k


async def kartei(req):
    """J133 (8): Stand, Anzahl und Kurzangaben der Belege für die Seite beim Öffnen des Chats."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = _chat_person(s, p)
    return web.json_response(archiv_kartei.seite(await _kartei_holen(s, pid)),
                             headers={"Cache-Control": "no-store"})


async def kartei_eintrag(req):
    """J133 (7): ein Kartei-Eintrag dieser Person aus der Sitzung, für das kleine Fenster beim Klick auf [K<n>]."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = _chat_person(s, p)
    try:
        k = int(p.get("k"))
    except (TypeError, ValueError):
        raise archiv.Fehler(400, "Eintrag ungültig.", "EINTRAG_UNGUELTIG") from None
    e = archiv_kartei.eintrag(await _kartei_holen(s, pid), k)
    if e is None:
        raise archiv.Fehler(404, "Diesen Kartei-Eintrag gibt es nicht.", "EINTRAG_FEHLT")
    return web.json_response(e, headers={"Cache-Control": "no-store"})


async def anruf_einstellung(req):
    """J136 (2): Nebenstellen für die Auswahl im Tab und ob die Anlage verbunden ist (keine Zugangsdaten)."""
    cfg = anruf.einstellung()
    return web.json_response({"eingerichtet": bool(cfg["host"] and cfg["benutzer"]), "verbunden": anruf.zentrale().verbunden,
                              "nebenstellen": cfg["nebenstellen"]})


async def anruf_strom(req):
    """J136: Ereignisstrom (text/event-stream) für den Tab einer Nebenstelle – Zustand sofort, dann jede Änderung."""
    n = req.query.get("n", "")
    if not anruf.NEBENSTELLE.match(n):
        raise archiv.Fehler(400, "Nebenstelle ungültig.", "NEBENSTELLE_UNGUELTIG")
    z = anruf.zentrale()
    res = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store",
                                      "X-Content-Type-Options": "nosniff", "X-Accel-Buffering": "no"})
    await res.prepare(req)
    q = z.abonnieren(n)
    try:
        while True:
            try:
                d = await asyncio.wait_for(q.get(), anruf.TAKT_S)
                await res.write(("data: " + json.dumps(d, ensure_ascii=False) + "\n\n").encode())
            except asyncio.TimeoutError:
                await res.write(b": takt\n\n")
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        z.abbestellen(n, q)
    return res


# ---------------------------------------------------------------- J140: Termine im Anruf-Tab

def _termine():
    import anruf_termine      # erst beim Aufruf: zieht Mail- und Kalenderteil von johm nach
    return anruf_termine

def _fehler_als_satz(e, schritt=""):
    if isinstance(e, archiv.Fehler):
        raise e
    if isinstance(e, ValueError):
        raise archiv.Fehler(400, str(e), "TERMINE")
    # Nur Art und Ort des Fehlers ins Protokoll, nie Werte (Abschnitt 9).
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    ort = f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}" if tb else "?"
    print(f"Anruf-Termine: Fehler {schritt} · {type(e).__name__} · {ort}", flush=True)
    if isinstance(e, ImportError):
        raise archiv.Fehler(500, "Termine nicht verfügbar: Modul fehlt in der Installation (bitte neu installieren).", "TERMINE_MODUL")
    raise archiv.Fehler(502, "Kalender nicht erreichbar.", "TERMINE")


async def termine_vorhandene(req):
    """J140 (1): Termine der gewählten Person in den nächsten sechs Monaten."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = _chat_person(s, p)
    try:
        return web.json_response(await asyncio.to_thread(_termine().vorhandene, pid), headers={"Cache-Control": "no-store"})
    except Exception as e:
        _fehler_als_satz(e, "termine")


async def termine_auswahl(req):
    """J140 (2): Terminarten und Behandler für die Suche."""
    await _koerper(req)
    try:
        cfg = archiv.appointments.settings()
        vorgabe, hoch = _termine().zeitraum(cfg)
        return web.json_response({"arten": [{"key": a["key"], "label": a["label"]} for a in _termine().arten(cfg)],
                                  "behandler": [d["name"] for d in archiv.appointments.doctors(cfg)],
                                  "tage": vorgabe, "tage_max": hoch})
    except Exception as e:
        _fehler_als_satz(e, "auswahl")


async def termine_plaetze(req):
    """J140 (2): freie Plätze im Zeitraum."""
    p = await _koerper(req)
    _sitzung(req, p)
    try:
        return web.json_response(await asyncio.to_thread(_termine().plaetze, str(p.get("art", "")), p.get("tage"),
                                                         bool(p.get("doppelt"))), headers={"Cache-Control": "no-store"})
    except Exception as e:
        _fehler_als_satz(e, "termine")


async def termine_buchen(req):
    """J140 (2): direkt buchen; Name aus dem Spiegel, Telefon des Anrufs."""
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = _chat_person(s, p)
    try:
        return web.json_response(await asyncio.to_thread(_termine().buchen, pid, str(p.get("id", "")), int(p.get("start") or 0),
                                                         str(p.get("telefon", "")), str(p.get("email", "")), str(p.get("grund", ""))))
    except Exception as e:
        _fehler_als_satz(e, "buchen")


async def termine_bestaetigen(req):
    """J140 (3), (4): Bestätigung per Mail aus dem ersten Postfach, mit Absage-Link und Kalenderdatei."""
    p = await _koerper(req)
    _sitzung(req, p)
    box = _erstes_postfach(req)
    try:
        return web.json_response(await asyncio.to_thread(_termine().bestaetigen, str(p.get("code", "")), p.get("an"), box))
    except Exception as e:
        _fehler_als_satz(e, "termine")


async def akte(req):
    """J135: Kartei der gewählten Person für die Ansicht „Akte“ – nur aus der Sitzung, nur diese eine Person."""
    beginn = time.monotonic()
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = _chat_person(s, p)
    d = archiv_kartei.akte(await _kartei_holen(s, pid))
    archiv_kartei.protokoll("akte", len(d["eintraege"]), sum(len(e["text"]) for e in d["eintraege"]), beginn)
    return web.json_response(d, headers={"Cache-Control": "no-store"})


def platz(frage, verlauf, liste):
    """J133: Zeichen für Kartei und Auszüge, damit alles mit Anweisung und Antwort in den festen Kontext passt."""
    belegt = len(frage) + sum(len(f) + len(a) for f, a in archiv_chat.verlauf_kuerzen(verlauf)) + len(liste)
    kartei_ = max(0, min(archiv_chat.KARTEI_MAX, archiv_chat.GESAMT - belegt - archiv_chat.DOKS_MIN))
    return kartei_, belegt


async def chat(req):
    """J132: Frage zur gewählten Person; Antwort als Strom (eine JSON-Zeile je Stück), Verlauf nur in der Sitzung.
    J133: mit der Kartei der Person aus dem Spiegel."""
    beginn = time.monotonic()
    p = await _koerper(req)
    s = _sitzung(req, p)
    pid = _chat_person(s, p)
    frage = " ".join(str(p.get("frage") or "").split())[:archiv_chat.FRAGE_MAX]
    if not frage:
        raise archiv.Fehler(400, "Bitte eine Frage eingeben.", "FRAGE_LEER")
    api, modell, seiten = chat_einstellung()
    verlauf = list(s.chats.get(pid) or [])
    kartei_ = await _kartei_holen(s, pid)
    wahl = archiv_kartei.einstellung()
    liste = archiv_chat.dokument_liste(s, archiv_chat.dokumente_der_person(s, pid))
    kartei_platz, belegt = platz(frage, verlauf, liste)
    # J141: Regelwerk und Richtlinien. Passt eine Richtlinie, bekommt sie mindestens MIN_ARCHIV Zeichen (vorab von den
    # Auszügen abgezogen, nie von der Kartei); passt kein Dokument zur Frage, haben die Richtlinien Vorrang.
    regeln = await asyncio.to_thread(archiv_chat.regeln_fuer, frage)
    belegt += len(regeln)
    rl = await asyncio.to_thread(archiv_chat.richtlinien_fuer, frage)
    reserve = min(richtlinien.MIN_ARCHIV, sum(len(x["text"]) + len(x["marke"]) + 40 for x in rl)) if rl else 0
    vorrang = bool(rl) and not archiv_chat.wort_treffer(s, pid, frage)
    kartei_platz = max(0, min(kartei_platz, archiv_chat.GESAMT - belegt - archiv_chat.DOKS_MIN - reserve))
    kartei_text, info = archiv_kartei.kontext(kartei_, kartei_platz, wahl["diagnosen"], wahl["knapp"])
    if rl:
        rl = await asyncio.to_thread(archiv_chat.richtlinien_fuer, frage, kartei_text[:richtlinien.KARTEI_WOERTER])
    doks_zeichen = archiv_chat.DOKS_MIN if vorrang else max(
        archiv_chat.DOKS_MIN, min(archiv_chat.ZEICHEN_GESAMT, archiv_chat.GESAMT - belegt - len(kartei_text) - reserve))
    doks, auszuege = archiv_chat.auswahl(s, pid, frage, seiten=seiten, zeichen=doks_zeichen)
    rl = richtlinien.kuerzen(rl, max(reserve, archiv_chat.GESAMT - belegt - len(kartei_text)
                                     - sum(len(a["text"]) for a in auszuege)))
    if rl:
        richtlinien.melden(rl)
    # J143 (1): nichts gefunden -> ausdrücklich sagen, statt den Block wegzulassen.
    botschaften = archiv_chat.nachrichten(s, pid, frage, doks, auszuege, verlauf, kartei_text,
                                          archiv_kartei.stand_text(kartei_), regeln,
                                          richtlinien.block(rl) if rl else richtlinien.NICHTS)
    ids = richtlinien.regel_ids(regeln)
    belege = richtlinien.links(rl, ids)
    stand = s.holen.get(pid) or {}
    erkennung = not stand.get("fertig") or stand.get("erkannt", 0) < stand.get("seiten", 0)
    res = web.StreamResponse(headers={"Content-Type": "application/x-ndjson; charset=utf-8", "Cache-Control": "no-store",
                                      "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})
    await res.prepare(req)

    async def zeile(obj):
        await res.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))

    await zeile({"art": "start", "quellen": archiv_chat.quellen(s, doks), "erkennung": erkennung,
                 "seiten": len(auszuege), "hinweis": archiv_chat.HINWEIS, "wissen": belege,
                 "kartei": {"stand": archiv_kartei.stand_text(kartei_), "eintraege": info["eintraege"],
                            "hinweis": archiv_kartei.hinweis(kartei_, info)}})
    loop = asyncio.get_running_loop()
    schlange = asyncio.Queue()
    ENDE = object()

    def arbeiten():
        try:
            for stueck in archiv_chat.strom(api, modell, botschaften):
                if not sitzungen().lebt(s):
                    break
                loop.call_soon_threadsafe(schlange.put_nowait, stueck)
        except Exception as e:
            loop.call_soon_threadsafe(schlange.put_nowait, e)
        finally:
            loop.call_soon_threadsafe(schlange.put_nowait, ENDE)

    antwort, fehler = [], None
    async with chat_sperre():
        archiv_chat.LETZTE.clear()
        loop.run_in_executor(None, arbeiten)
        while True:
            x = await schlange.get()
            if x is ENDE:
                break
            if isinstance(x, Exception):
                fehler = type(x).__name__
                continue
            antwort.append(x)
            try:
                await zeile({"art": "text", "t": x})
            except (ConnectionResetError, RuntimeError):
                fehler = "ABGEBROCHEN"
    text = "".join(antwort).strip()
    # J143 (10): abgeschnitten, weil der Kontext voll war -> sagen statt still enden; Zahlen ins Protokoll.
    letzte = dict(archiv_chat.LETZTE)
    if letzte:
        print(f"Archiv: chat token eingabe={letzte.get('eingabe')} ausgabe={letzte.get('ausgabe')} "
              f"grund={letzte.get('grund') or '-'} zeichen={sum(len(b['content']) for b in botschaften)}", flush=True)
    if text and not fehler and letzte.get("grund") == "length":
        try:
            await zeile({"art": "text", "t": "\n\n⚠ Antwort abgeschnitten: Im Modell war kein Platz mehr für die Antwort "
                                              "(zu viel Akte und Unterlagen auf einmal). Bitte die Frage enger stellen oder "
                                              "die Ansicht „Akte“ nutzen."})
        except (ConnectionResetError, RuntimeError):
            pass
    # J143 (2), (3): Prüfung im Code – unbelegte Fachaussagen und nicht gelieferte Belege bekommen einen Hinweis.
    if text and not fehler:
        warnung = richtlinien.warnung(*richtlinien.pruefen(text, list(richtlinien.formen(rl)), ids))
        if warnung:
            try:
                await zeile({"art": "text", "t": warnung})
            except (ConnectionResetError, RuntimeError):
                pass
    if fehler and fehler != "ABGEBROCHEN":
        try:
            await zeile({"art": "fehler", "text": "John ist gerade nicht erreichbar (Modell). Bitte gleich noch einmal fragen."})
        except (ConnectionResetError, RuntimeError):
            pass
    if text and sitzungen().lebt(s):
        gemerkt = s.chats.setdefault(pid, [])
        gemerkt.append((frage, text))
        del gemerkt[:-20]
    archiv_chat.protokoll("frage", f"{len(auszuege)}+K{info['gezeigt']}", sum(len(a["text"]) for a in auszuege)
                          + len(kartei_text), beginn, fehler or "")
    try:
        await zeile({"art": "ende"})
        await res.write_eof()
    except (ConnectionResetError, RuntimeError):
        pass
    return res


async def chat_leeren(req):
    p = await _koerper(req)
    s = _sitzung(req, p)
    s.chats.pop(_chat_person(s, p), None)
    return web.json_response({"ok": True})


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
        for name in ("ocr", "bild"):
            if ZUSTAND[name] is not None:
                ZUSTAND[name].shutdown(wait=False, cancel_futures=True)


def attach(app):
    app.cleanup_ctx.append(zeitgeber)
    app.cleanup_ctx.append(anruf.lauschen)      # J136
    anruf.zentrale().doks_vorbereiten = vorrat_doks   # J138 (7)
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
    app.router.add_post(PREFIX + "/api/versenden", versenden)
    app.router.add_post(PREFIX + "/api/hochladen", hochladen)                    # J144 (19)
    app.router.add_post(PREFIX + "/api/versand_pruefen", versand_pruefen)
    app.router.add_post(PREFIX + "/api/versand_zuordnung", versand_zuordnung)    # J130 (35)
    app.router.add_post(PREFIX + "/api/pakete", pakete)
    app.router.add_post(PREFIX + "/api/paket", paket_zeigen)
    app.router.add_post(PREFIX + "/api/versand_mail_vorschlag", versand_mail_vorschlag)
    app.router.add_post(PREFIX + "/api/versand_mail", versand_mail)
    app.router.add_post(PREFIX + "/api/abholschein", abholschein)
    app.router.add_post(PREFIX + "/api/chat", chat)
    app.router.add_post(PREFIX + "/api/chat_leeren", chat_leeren)
    app.router.add_post(PREFIX + "/api/kartei", kartei)
    app.router.add_post(PREFIX + "/api/kartei_eintrag", kartei_eintrag)
    app.router.add_post(PREFIX + "/api/akte", akte)
    app.router.add_post(PREFIX + "/api/anruf_einstellung", anruf_einstellung)
    app.router.add_post(PREFIX + "/api/termine_vorhandene", termine_vorhandene)     # J140
    app.router.add_post(PREFIX + "/api/termine_auswahl", termine_auswahl)
    app.router.add_post(PREFIX + "/api/termine_plaetze", termine_plaetze)
    app.router.add_post(PREFIX + "/api/termine_buchen", termine_buchen)
    app.router.add_post(PREFIX + "/api/termine_bestaetigen", termine_bestaetigen)
    app.router.add_get(PREFIX + "/api/anruf_strom", anruf_strom)
    app.router.add_get(PREFIX + "/{name:.*}", seite)
