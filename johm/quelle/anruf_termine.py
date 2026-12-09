# SPDX-License-Identifier: AGPL-3.0-or-later
"""J140: Termine im Anruf-Tab – vorhandene Termine der Person, freie Plätze, Buchen am Telefon, Bestätigung per Mail.

Die Person kommt aus dem Spiegel (E87) über ihre patid_ext; Name, Mailadresse und Telefonnummern werden je Aufruf
gelesen und nicht gehalten. Das Protokoll nennt nur Anzahl, Dauer und Codes."""
import contextlib
import datetime as dt
import json
import re
import secrets
import time

import appointments
import versand
import wording
from caldav_slots import calendar_name, instant

HALBJAHR = 183 * 86400          # J140 (1): sechs Monate
FENSTER = 61 * 86400
TAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def protokoll(was, anzahl=0, beginn=None, code=""):
    dauer = f" · {int((time.monotonic() - beginn) * 1000)} ms" if beginn else ""
    print(f"Anruf-Termine: {was} · {anzahl}{dauer}" + (f" · {code}" if code else ""), flush=True)


def kontakt(pid):
    """Name, Mailadresse und Telefonnummern (nur Ziffern) der Person aus dem Spiegel."""
    conn = versand._verbindung()
    try:
        with conn.cursor() as q:
            q.execute(versand.SQL_PERSON, (pid,))
            zeilen = q.fetchall()
        nummern, anzeige = [], ""
        try:
            with conn.cursor() as q:
                q.execute("SELECT nummer, typ FROM telefon WHERE patid_ext = %s", (pid,))
                reihe = sorted(q.fetchall(), key=lambda z: {"mobil": 0, "festnetz": 1}.get(str(z[1] or "").casefold(), 2))
                nummern = [re.sub(r"\D", "", str(z[0] or "")) for z in reihe]
                # J140 (13): Vorbelegung auf der Archiv-Seite – eine Mobilnummer vor dem Festnetz, nie ein Fax.
                anzeige = next((str(z[0]).strip() for z in reihe if str(z[1] or "").casefold() != "fax"
                                and len(re.sub(r"\D", "", str(z[0] or ""))) >= 6), "")
        except Exception as e:
            protokoll("telefon nicht lesbar", code=type(e).__name__)
    finally:
        conn.close()
    if not zeilen:
        return {"vorname": "", "nachname": "", "email": "", "telefon": [], "anrede": "", "nummer": ""}
    titel, vorname, vorsatz, nachname, mail = (str(x or "").strip() for x in zeilen[0])
    return {"vorname": vorname, "nachname": " ".join(x for x in (vorsatz, nachname) if x), "email": mail,
            "telefon": [n for n in nummern if len(n) >= 6], "nummer": anzeige,
            "anrede": " ".join(x for x in (titel, vorname, vorsatz, nachname) if x)}


def _woerter(text):
    return [w.casefold() for w in re.findall(r"[^\W\d_]{2,}", str(text or ""))]


def _ganz(wort, text):
    return re.search(r"(?<![^\W\d_])" + re.escape(wort) + r"(?![^\W\d_])", text) is not None


def _gleiche_nummer(a, b):
    """Gleiche Nummer, wenn die letzten acht Ziffern übereinstimmen (+49 151… und 0151… sind dieselbe)."""
    return len(a) >= 8 and len(b) >= 8 and a[-8:] == b[-8:]


def treffer(zeile, k):
    """J140 (1): „sicher“ über vollen Namen (Nachname und ein Vorname als ganze Wörter, jede Reihenfolge), die
    Mailadresse oder die Telefonnummer im Eintrag; „vielleicht“ nur über den Nachnamen; sonst ""."""
    titel = str(zeile.get("title") or "").casefold()
    nach, vor = _woerter(k.get("nachname")), _woerter(k.get("vorname"))
    nachname = bool(nach) and all(_ganz(w, titel) for w in nach)
    vorname = bool(vor) and any(_ganz(w, titel) for w in vor)
    mail = str(k.get("email") or "").strip().casefold()
    if mail and str(zeile.get("email") or "").casefold() == mail:
        return "sicher"
    if any(_gleiche_nummer(str(zeile.get("phone") or ""), n) for n in k.get("telefon") or []):
        return "sicher"
    if nachname and vorname:
        return "sicher"
    return "vielleicht" if nachname else ""


def _anzeige(dav, cfg, z):
    a = dt.datetime.fromtimestamp(z["start"], dav.zone)
    b = dt.datetime.fromtimestamp(z["end"], dav.zone)
    raster = z["title"].split(":")[0].strip() + ":" if ":" in z["title"] else ""
    return {"start": z["start"], "ende": z["end"], "tag": f"{TAGE[a.weekday()]} {a:%d.%m.%Y}", "zeit": f"{a:%H:%M}",
            "bis": f"{b:%H:%M}", "raster": raster.rstrip(":"), "kalender": z["calendar"],
            "behandler": appointments.doctor_of(cfg, raster.casefold(), z["calendar"]) or z["calendar"],
            "doppelt": "doppeltermin" in z["title"].casefold(), "link": dav.web_link(z.get("href"), z["start"], z.get("rid"))}


def vorhandene(pid, dav=None, jetzt=None, k=None):
    """J140 (1): gebuchte Termine der Person in den nächsten sechs Monaten, aus allen Kalendern von John."""
    beginn = time.monotonic()
    k = k or kontakt(pid)
    dav = dav or appointments.client()
    cfg = dav.cfg
    jetzt = int(jetzt or time.time())
    zeilen = []
    for schritt in range(3):
        a = jetzt + schritt * FENSTER
        zeilen += dav.agenda(a, min(a + FENSTER, jetzt + HALBJAHR))
    gesehen, sicher, vielleicht = set(), [], []
    for z in sorted(zeilen, key=lambda z: (z["start"], z["calendar"])):
        if not z["raster"] or z["free"] or z["title"].casefold().startswith("reserviert") or z["start"] < jetzt:
            continue
        schluessel = (z.get("path"), z.get("href"), z["start"])
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        art = treffer(z, k)
        if not art:
            continue
        liste = sicher if art == "sicher" else vielleicht
        eintrag = _anzeige(dav, cfg, z)
        # Die beiden Hälften eines Doppeltermins stehen als ein Termin da.
        if liste and eintrag["doppelt"] and liste[-1]["doppelt"] and liste[-1]["kalender"] == eintrag["kalender"] and liste[-1]["ende"] == eintrag["start"]:
            liste[-1].update(ende=eintrag["ende"], bis=eintrag["bis"])
            continue
        liste.append(eintrag)
    protokoll("vorhandene", len(sicher), beginn)
    return {"sicher": sicher, "vielleicht": vielleicht[:8], "monate": 6, "email": k.get("email", ""), "telefon": k.get("nummer", "")}


def arten(cfg):
    """Terminarten für die Suche: Bezeichnung und ihre Raster (wie das Kalender-Werkzeug, J104)."""
    out = []
    for key, v in appointments.kinds(cfg).items():
        raster = sorted({str(x).strip().rstrip(":").casefold() for x in v.get("free_titles", []) if str(x).strip()})
        out.append({"key": key, "label": str(v.get("label") or key), "raster": raster})
    return out


def zeitraum(cfg):
    """J140 (10): Vorgabe und Obergrenze der Suche in Tagen, wie in johm Mail (J77)."""
    hoch = int(cfg.get("max_days_mfa") or 60)
    return min(int(cfg.get("default_days") or 28), hoch), hoch


def plaetze(art, tage, doppelt=False, dav=None, heute=None, arzt=""):
    """J140 (2), (8)–(10): freie Plätze ab heute für so viele Tage (höchstens die Obergrenze aus /admin), nach
    Terminart; Doppeltermin als zwei zusammenhängende Plätze im selben Kalender. Jeder Platz im Format der
    Wochenansicht von johm Mail (J20), mit Farbe (J29) und Raster (J50)."""
    beginn = time.monotonic()
    dav = dav or appointments.client()
    cfg = dav.cfg
    vorgabe, hoch = zeitraum(cfg)
    try:
        tage = vorgabe if tage in (None, "") else int(tage)
    except (TypeError, ValueError):
        raise ValueError("Tage als Zahl angeben.") from None
    if not 1 <= tage <= hoch:
        raise ValueError(f"Tage zwischen 1 und {hoch} (Obergrenze in /admin).")
    erlaubt = None
    for a in arten(cfg):
        if art and (a["key"] == art or a["label"].casefold() == str(art).casefold()):
            erlaubt = set(a["raster"])
    if art and erlaubt is None:
        raise ValueError("Terminart unbekannt.")
    namen = [d["name"] for d in appointments.doctors(cfg)]
    if arzt and arzt not in namen:
        raise ValueError("Behandler unbekannt.")
    erster = heute or dt.datetime.now(dav.zone).date()
    jetzt = time.time()
    frei = [s for s in dav.scan(instant(erster, dav.zone), instant(erster + dt.timedelta(days=tage + 1), dav.zone)) if s["start"] > jetzt]
    behandler = lambda s: appointments.doctor_of(cfg, s["title"], s["label"]) or s["label"]
    passt = lambda s: (erlaubt is None or s["title"].rstrip(":").casefold() in erlaubt) and (not arzt or behandler(s) == arzt)
    nach_beginn = {}
    for s in frei:
        nach_beginn.setdefault((s.get("cal"), s["start"]), []).append(s)
    out = []
    for s in sorted(frei, key=lambda s: (s["start"], s["label"])):
        if not passt(s):
            continue
        zweiter = None
        if doppelt:
            zweiter = next((t for t in nach_beginn.get((s.get("cal"), s["end"]), []) if t["id"] != s["id"]
                            and t["title"] == s["title"] and behandler(t) == behandler(s)), None)
            if not zweiter:
                continue
        a = dt.datetime.fromtimestamp(s["start"], dav.zone)
        ende = (zweiter or s)["end"]
        b = dt.datetime.fromtimestamp(ende, dav.zone)
        woche = a.isocalendar()
        arzt_s = behandler(s)
        raster = appointments.raster_label(cfg, s["title"])
        out.append({"id": s["id"] + ("+" + zweiter["id"] if zweiter else ""), "start": s["start"], "double": bool(zweiter),
                    "label": f"{TAGE[a.weekday()]} {a:%d.%m.%Y %H:%M}" + (f"–{b:%H:%M} · Doppeltermin" if zweiter else "") + f" · {arzt_s}",
                    "minutes": (ende - s["start"]) // 60, "doctor": arzt_s, "raster": raster,
                    "date": a.date().isoformat(), "day": f"{TAGE[a.weekday()]} {a:%d.%m.}", "time": f"{a:%H:%M}",
                    "weekday": a.isoweekday(), "pm": a.hour >= 12, "kw": woche[1], "week": f"{woche[0]}-{woche[1]:02d}",
                    "color": s.get("color", "")})
        if len(out) >= 400:          # wie J20
            break
    protokoll("plaetze", len(out), beginn)
    return {"plaetze": out, "tage": tage}


def buchen(pid, kennung, start, telefon="", email="", grund="", dav=None, jetzt=None):
    """J140 (2): direkt buchen, ohne Reservierung für eine Mail und ohne Angebot; Name nach J137 aus dem Spiegel.
    Nie ein halber Doppeltermin: misslingt die zweite Hälfte, wird die erste wieder frei."""
    beginn = time.monotonic()
    dav = dav or appointments.client()
    cfg = dav.cfg
    if cfg.get("mode") != "live":
        raise ValueError("Vorschau aktiv: Buchen ist ausgeschaltet.")
    telefon = str(telefon or "").strip()
    if telefon and not re.fullmatch(r"\+?[\d /().-]{5,32}", telefon):
        raise ValueError("Telefonnummer ungültig.")
    email = str(email or "").strip()
    if email and not versand.ADRESSE.fullmatch(email):
        raise ValueError("E-Mail-Adresse ungültig.")
    grund = " ".join(str(grund or "").split())[:60]
    k = kontakt(pid)
    if not k["nachname"]:
        raise ValueError("Person nicht im Spiegel.")
    name = calendar_name(k["nachname"] + ", " + k["vorname"])
    ids = str(kennung or "").split("+")
    if not 1 <= len(ids) <= 2:
        raise ValueError("Platz ungültig.")
    start = int(start)
    dav.fresh = True
    um = {x["id"]: x for x in dav.scan(start, start + (len(ids) + 1) * cfg["slot_minutes"] * 60)}
    s = um.get(ids[0])
    zweiter = um.get(ids[1]) if len(ids) == 2 else None
    if not s or s["start"] != start or (len(ids) == 2 and (not zweiter or zweiter.get("cal") != s.get("cal") or zweiter["start"] != s["end"])):
        raise ValueError("Der Platz ist inzwischen nicht mehr frei. Bitte neu suchen.")
    code = secrets.token_hex(5).upper()
    notiz = " · ".join(x for x in (grund, "Doppeltermin 1/2" if zweiter else "") if x)
    try:
        stempel = dav.change(s, code, "hold", name=name, until="sofort", email=email, note=notiz)
    except Exception:
        raise ValueError("Der Kalender hat den Eintrag abgelehnt. Bitte im Kalender prüfen.") from None
    stempel2 = None
    if zweiter:
        try:
            stempel2 = dav.change(zweiter, code, "hold", name=name, until="sofort", email=email, note=" · ".join(x for x in (grund, "Doppeltermin 2/2") if x))
        except Exception:
            with contextlib.suppress(Exception):
                dav.change(s, code, "release", expected=stempel)
            raise ValueError("Doppeltermin: Der zweite Platz ließ sich nicht eintragen. Bitte neu suchen.") from None
    try:
        dav.change(s, code, "book", name=name, phone=telefon, sms="offen", expected=stempel, note=notiz, email=email)
        if zweiter:
            dav.change(zweiter, code, "book", name=name, phone=telefon, sms="offen", expected=stempel2,
                       note=" · ".join(x for x in (grund, "Doppeltermin 2/2") if x), email=email)
    except Exception:
        for platz, st in ((s, stempel), (zweiter, stempel2)):
            if platz:
                with contextlib.suppress(Exception):
                    dav.change(platz, code, "release", expected=st)
        raise ValueError("Eintrag unvollständig. Bitte den Termin im Kalender prüfen.") from None
    jetzt = int(jetzt or time.time())
    arzt = appointments.doctor_of(cfg, s["title"], s["label"]) or s["label"]
    slot = dict(s, doctor=arzt, note=notiz, cal_name=name, fingerprint=stempel, **({"pair": dict(zweiter, fingerprint=stempel2)} if zweiter else {}))
    # J140 (4 a): der Absage-Link findet den Termin über den Code und die Mailadresse ([ABSAGE code]).
    with contextlib.closing(appointments.journal()) as db, db:
        db.execute("INSERT INTO offer VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (code, "anruf", json.dumps(slot), "Anruf – " + str(s["title"]).rstrip(":"), name, email, "", jetzt, jetzt, "booked", stempel or ""))
        db.execute("INSERT OR IGNORE INTO linked VALUES(?,?)", (code, jetzt))
    a = dt.datetime.fromtimestamp(s["start"], dav.zone)
    b = dt.datetime.fromtimestamp((zweiter or s)["end"], dav.zone)
    protokoll("gebucht", 2 if zweiter else 1, beginn)
    return {"code": code, "text": f"{TAGE[a.weekday()]} {a:%d.%m.%Y %H:%M}–{b:%H:%M} · {arzt}" + (" · Doppeltermin" if zweiter else ""),
            "email": email or k["email"], "kartei_email": k["email"]}


def ics(slot, zone, code, ort, domain):
    """J140 (4 b): Kalenderdatei nur mit Tag, Uhrzeit, Ort und „Termin in der Praxis“ – ohne Art und Behandler."""
    fmt = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ende = (slot.get("pair") or slot)["end"]
    esc = lambda v: str(v).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//johm//Terminbestaetigung//DE", "METHOD:PUBLISH", "BEGIN:VEVENT",
              f"UID:{code}@{domain}", f"DTSTAMP:{fmt(time.time())}", f"DTSTART:{fmt(slot['start'])}", f"DTEND:{fmt(ende)}",
              "SUMMARY:Termin in der Praxis"] + ([f"LOCATION:{esc(ort)}"] if ort else []) + ["END:VEVENT", "END:VCALENDAR"]
    return ("\r\n".join(zeilen) + "\r\n").encode()


def bestaetigen(code, an, box):
    """J140 (3), (4): Bestätigung per Mail an genau eine Adresse – Text wie die Buchungsbestätigung, Absage- und
    Verlegungslink (Code im Betreff), Kalenderdatei im Anhang. Danach findet John Antworten über den Code."""
    import boxes
    beginn = time.monotonic()
    an = versand.adresse_pruefen(an)
    with contextlib.closing(appointments.journal()) as db:
        row = db.execute("SELECT * FROM offer WHERE code=? AND source='anruf' AND state='booked'", (code,)).fetchone()
        if not row:
            raise ValueError("Termin nicht gefunden oder nicht mehr gebucht.")
        s = json.loads(row["slot"])
        dav = appointments.client()
        with boxes.use(box):
            cfg = json.loads(boxes.credential("config"))
            kennwort = boxes.credential("password").rstrip("\r\n")
        words = wording.template("de")      # die in /admin geänderten Texte (J114)
        a = dt.datetime.fromtimestamp(s["start"], dav.zone)
        wann = a.strftime("%d.%m.%Y %H:%M") + (dt.datetime.fromtimestamp(s["pair"]["end"], dav.zone).strftime("–%H:%M") if s.get("pair") else "")
        zeile = words["booked"].format(name=row["name"], when=wann, clinic=s.get("doctor", s.get("label", "")))
        zeilen = [zeile, words["change_hint"]]
        links = [(zeile, appointments.change_pairs(cfg, code, s, dav.zone, words))]
        if words.get("greeting"):
            words["hello"] = words["greeting"].format(name=row["name"])
        domain = cfg["sender"].rsplit("@", 1)[-1].strip(">")
        anhang = [(ics(s, dav.zone, code, cfg.get("practice_name") or "", domain), "text", "calendar", "termin.ics")]
        msg = appointments.ack(cfg, kennwort, an, None, zeilen, words, links, anhang)
        db.execute("UPDATE offer SET recipient=? WHERE code=?", (an, code))
        db.execute("INSERT INTO receipt VALUES(?,?,?)", (str(msg.get("Message-ID", "")).strip(), code, int(time.time())))
        db.commit()
    try:
        import mail
        import outbound
        import ssl
        with boxes.use(box), mail.IMAPClient(cfg["host"], port=993, ssl=True, ssl_context=ssl.create_default_context(), timeout=40) as c:
            c.login(cfg["username"], kennwort)
            ziel = outbound.special(c, b"\\sent", {"sent", "gesendet", "sent items", "sent messages"})
            if ziel and ziel != "INBOX":
                c.append(ziel, msg.as_bytes(), flags=[b"\\Seen"])
    except Exception as e:
        protokoll("gesendet-ablage", code=type(e).__name__)
    protokoll("bestaetigung", 1, beginn)
    return {"hinweis": f"Bestätigung an {an} gesendet."}
