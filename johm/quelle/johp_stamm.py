# SPDX-License-Identifier: AGPL-3.0-or-later
"""Johp P18: Abgleich der gelesenen Person mit dem gemeinsamen Spiegel der Patientenstammdaten (E87).

Nur lesend, nur zur Anzeige auf der Testseite. Werte aus dem Spiegel stehen nie in einer Datei: Der
Sidecar bekommt nur Stufe, Zahl der Treffer, Suchweg und Stand des Spiegels; die Werte selbst hält
dieses Modul zehn Minuten im Arbeitsspeicher. Das Protokoll nennt Kennung, Stufe, Zahl und Dauer."""
import datetime as dt
import json
import os
import ssl
import time
from pathlib import Path
from threading import Lock

import appointments
import johp

SPALTEN = "patid_ext, nachname, vorname, namensvorsatz, geburtsdatum, versichertennummer, behandler, letzter_besuch"
VORSCHLAEGE = 5
HALTBAR_S = 600
_merk = {}
_sperre = Lock()


def einstellung():
    """Abschnitt "spiegel" in kalender.json (wie johm J110); None, wenn er fehlt oder kein Host gesetzt ist."""
    cfg = appointments.settings().get("spiegel")
    if not isinstance(cfg, dict) or not str(cfg.get("host") or "").strip():
        return None
    return cfg


def zugang(cfg):
    """Benutzer und Kennwort. Eigener Benutzer für johp, wenn sein Credential da ist (E87 Punkt 4); sonst der
    Zugang, den johm auf diesem Rechner schon hat (J110) – beide laufen im selben Dienst."""
    ordner = Path(os.environ.get("CREDENTIALS_DIRECTORY", "/nonexistent"))
    if (ordner / "spiegel-johp").exists():
        return str(cfg.get("johp_benutzer", "spiegel_johp")), (ordner / "spiegel-johp").read_text().rstrip("\r\n")
    return str(cfg.get("benutzer", "spiegel_johm")), (ordner / "spiegel-johm").read_text().rstrip("\r\n")


def verbinden(cfg):
    """Nur lesend. TLS wie bei johm: mit ca_datei wird der Server geprüft."""
    import pymysql
    tls = None
    if cfg.get("tls", True) is not False:
        tls = ssl.create_default_context(cafile=cfg["ca_datei"]) if cfg.get("ca_datei") else ssl.create_default_context()
        if not cfg.get("ca_datei") or cfg.get("hostname_pruefen") is False:
            tls.check_hostname = False
        if not cfg.get("ca_datei"):
            tls.verify_mode = ssl.CERT_NONE
    benutzer, kennwort = zugang(cfg)
    return pymysql.connect(host=str(cfg["host"]), port=int(cfg.get("port", 3306)), user=benutzer,
                           password=kennwort, database=str(cfg.get("datenbank", "spiegel")), ssl=tls,
                           connect_timeout=3, read_timeout=5, charset="utf8mb4")


def grund(fehler):
    """Warum der Spiegel nicht gelesen wurde: fehlende Rechte (MariaDB 1142/1143/1044/1045) oder die Verbindung."""
    code = fehler.args[0] if getattr(fehler, "args", None) and isinstance(fehler.args[0], int) else None
    return {1142: "rechte", 1143: "rechte", 1044: "rechte", 1045: "anmeldung"}.get(code, "verbindung")


def lesungen(car):
    """P19: alle Lesungen als Suchbegriff – je Leser und Person, was an Nachname, Vorname und Geburtsdatum gelesen
    wurde, auch verworfen. Der Barcode geht allem vor. Rückgabe: (Lesungen, Versichertennummer aus dem Barcode)."""
    if not car:
        return [], None
    b = car.get("barcode") or {}
    if johp.barcode_person(car):
        return [{k: b[k] for k in ("nachname", "vorname", "geburtsdatum")}], (b.get("versichertennummer") if b.get("vnr_gueltig") else None)
    out, gesehen = [], set()

    def dazu(les):
        les = {k: v for k, v in les.items() if v}
        schluessel = (johp.namenskern(les.get("nachname", "")), johp.namenskern(les.get("vorname", "")), les.get("geburtsdatum"))
        if any(schluessel) and schluessel not in gesehen:
            gesehen.add(schluessel)
            out.append(les)

    for e in car.get("leser", {}).values():
        gruppen = {}
        for f in e.get("felder") or []:
            gruppe, _, feld = str(f.get("pfad") or "").rpartition(".")
            if feld not in ("nachname", "vorname", "geburtsdatum"):
                continue
            wert = f.get("uebernommen") or f.get("gelesen")
            if feld == "geburtsdatum" and wert:
                tag_ = johp.datum(wert)
                wert = tag_.isoformat() if tag_ else None
            if wert:
                gruppen.setdefault(gruppe, {})[feld] = str(wert).strip()
        for les in gruppen.values():
            dazu(les)
        w = e.get("werte") or {}
        p = w.get("patient") if "patient" in w else w
        if isinstance(p, dict):
            dazu({k: p.get(k) for k in ("nachname", "vorname", "geburtsdatum")})
    return out[:8], None


def tag(wert):
    return wert.isoformat()[:10] if isinstance(wert, (dt.date, dt.datetime)) else (str(wert)[:10] if wert else None)


def namensteil(gelesen, stamm):
    """P22: Der gelesene Vorname ist ein ganzer Teil des Vornamens im Stamm oder umgekehrt, gleich an welcher Stelle
    („Lena“ bei „Anna-Lena“); Bruchstücke eines Worts zählen nicht."""
    a, b = set(gelesen.split()), set(stamm.split())
    return bool(a and b) and (a <= b or b <= a)


def passt(zeile, les):
    """Was an einer Person aus dem Stamm mit den Lesungen übereinstimmt; jede Angabe darf aus einer anderen Lesung stammen."""
    kerne = {johp.namenskern(" ".join(x for x in (zeile["namensvorsatz"], zeile["nachname"]) if x)), johp.namenskern(zeile["nachname"] or "")}
    v = johp.namenskern(zeile["vorname"] or "")
    out = {"nachname": "fehlt", "vorname": "fehlt", "geburtsdatum": "fehlt"}
    for r in les:
        if r.get("nachname"):
            out["nachname"] = "ja" if johp.namenskern(r["nachname"]) in kerne or out["nachname"] == "ja" else "nein"
        if r.get("vorname"):
            kern = johp.namenskern(r["vorname"])
            neu = "ja" if kern == v else "teil" if namensteil(kern, v) else "nein"
            out["vorname"] = min(out["vorname"], neu, key=("ja", "teil", "nein", "fehlt").index) if out["vorname"] != "fehlt" else neu
        if r.get("geburtsdatum"):
            out["geburtsdatum"] = "ja" if r["geburtsdatum"] == tag(zeile["geburtsdatum"]) or out["geburtsdatum"] == "ja" else "nein"
    return out


def suchen(conn, les):
    """Kandidaten aus dem Spiegel: nach jedem gelesenen Geburtsdatum; nur wenn darüber niemand passt und ein Leser
    Nachname und Vorname hat, nach dem Nachnamen. Rückgabe: (Liste aus (Zeile, passt), Stand des Spiegels, ob die
    Namenssuche ihre Obergrenze erreicht hat)."""
    spalten = SPALTEN.split(", ")
    funde = {}
    with conn.cursor() as q:
        for geb in list(dict.fromkeys(r["geburtsdatum"] for r in les if r.get("geburtsdatum")))[:4]:
            q.execute(f"SELECT {SPALTEN} FROM patient WHERE geloescht = 0 AND geburtsdatum = %s LIMIT 200", (geb,))
            for row in q.fetchall():
                funde[row[0]] = dict(zip(spalten, row))
        kandidaten = [(z, passt(z, les)) for z in funde.values()]
        kandidaten = [(z, p) for z, p in kandidaten if p["nachname"] == "ja" or p["vorname"] in ("ja", "teil")]
        gekuerzt = False
        if not kandidaten:
            for r in [r for r in les if r.get("nachname") and r.get("vorname")][:2]:
                wort = max(str(r["nachname"]).replace("-", " ").split(), key=len, default="")
                if len(wort) < 3:
                    continue
                for form in schreibweisen(wort):
                    q.execute(f"SELECT {SPALTEN} FROM patient WHERE geloescht = 0 AND nachname LIKE %s LIMIT 200", (f"%{form}%",))
                    zeilen = q.fetchall()
                    gekuerzt = gekuerzt or len(zeilen) >= 200
                    for row in zeilen:
                        z = dict(zip(spalten, row))
                        p = passt(z, les)
                        if p["nachname"] == "ja" and p["vorname"] in ("ja", "teil") and z["patid_ext"] not in {k[0]["patid_ext"] for k in kandidaten}:
                            kandidaten.append((z, p))
        q.execute("SELECT MAX(stand) FROM patient")
        stand = (q.fetchone() or [None])[0]
    return kandidaten, stand, gekuerzt


def schreibweisen(wort):
    """P21: der Nachname, wie gelesen, und in der anderen Umlaut-Schreibweise – höchstens drei Abfragen."""
    lang = wort
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("Ä", "Ae"), ("Ö", "Oe"), ("Ü", "Ue"), ("ß", "ss")):
        lang = lang.replace(a, b)
    kurz = wort
    for a, b in (("ae", "ä"), ("oe", "ö"), ("ue", "ü"), ("Ae", "Ä"), ("Oe", "Ö"), ("Ue", "Ü"), ("ss", "ß")):
        kurz = kurz.replace(a, b)
    return list(dict.fromkeys((wort, lang, kurz)))


def anzeige_person(z, p):
    return {"patid_ext": z["patid_ext"], "nachname": " ".join(x for x in (z["namensvorsatz"], z["nachname"]) if x),
            "vorname": z["vorname"], "geburtsdatum": tag(z["geburtsdatum"]), "behandler": z["behandler"],
            "letzter_besuch": tag(z["letzter_besuch"]), "passt": p}


def ergebnis(les, vnr, kandidaten, stand, gekuerzt=False, einig=None):
    """Stufe (P19) und, was die Seite zeigt. Werte aus dem Stamm bleiben im Arbeitsspeicher."""
    def rang(k):
        p = k[1]
        geb, name, vor = p["geburtsdatum"] == "ja", p["nachname"] == "ja", p["vorname"] in ("ja", "teil")
        return 0 if geb and name and vor else 1 if geb and (name or vor) else 2
    kandidaten = sorted(kandidaten, key=lambda k: (rang(k), k[1]["vorname"] != "ja", str(k[0]["patid_ext"])))
    voll = [k for k in kandidaten if rang(k) == 0]
    teil = [k for k in kandidaten if rang(k) == 1]
    out = {"treffer": len(voll) or len(teil) or len(kandidaten), "weg": "geburtsdatum+name" if voll else "geburtsdatum+namensteil" if teil else "name" if kandidaten else "geburtsdatum",
           "stand": stand.isoformat(timespec="minutes") if isinstance(stand, dt.datetime) else None,
           "hinweis": {"widerspruch": "uneins", "keine": "verworfen"}.get(einig),
           "gelesen": {k: list(dict.fromkeys(r[k] for r in les if r.get(k))) for k in ("nachname", "vorname", "geburtsdatum")}}
    einer = None
    if len(voll) == 1:
        einer, out["stufe"] = voll[0], "bestaetigt" if voll[0][1]["vorname"] == "ja" else "aehnlich"
    elif len(voll) > 1:
        nummern = {str(z["versichertennummer"]).strip().upper() for z, _ in voll if str(z["versichertennummer"] or "").strip()}
        out["stufe"], out["vnr_verschieden"] = "mehrere", len(nummern) > 1
    elif len(teil) == 1 and "nein" not in (teil[0][1]["nachname"], teil[0][1]["vorname"]):
        einer, out["stufe"] = teil[0], "ergaenzt"  # der fehlende Namensteil wurde gar nicht gelesen
    elif (len(kandidaten) == 1 and not gekuerzt and kandidaten[0][1] == {"nachname": "ja", "vorname": "ja", "geburtsdatum": "fehlt"}):
        einer, out["stufe"] = kandidaten[0], "name"  # P21: kein Geburtsdatum gelesen, genau eine Person mit diesem Namen
    elif kandidaten:
        out["stufe"] = "vorschlag"
    else:
        out["stufe"] = "keiner"
    if einer:
        z, p = einer
        out["person"] = anzeige_person(z, p)
        nummer = str(z["versichertennummer"] or "").strip().upper()
        out["vnr_gleich"] = (nummer == str(vnr).strip().upper()) if vnr and nummer else None
    else:
        out["vorschlaege"] = [anzeige_person(z, p) for z, p in kandidaten[:VORSCHLAEGE]]
    return out


def block(erg):
    """Was in den Sidecar darf: keine Werte aus dem Spiegel (E87 Punkt 5)."""
    if not erg or erg.get("stufe") in (None, "aus"):
        return None
    out = {k: erg.get(k) for k in ("stufe", "treffer", "weg", "stand")}
    if erg.get("hinweis"):
        out["hinweis"] = erg["hinweis"]  # „uneins“ oder „verworfen“: sagt etwas über die Lesung, kein Wert aus dem Stamm
    return out


def abgleichen(doc_id, car, conn=None):
    """Ergebnis für ein Dokument; wirft nie. Stufen: bestaetigt, aehnlich, ergaenzt, name, mehrere, vorschlag, keiner, keine_person, fehler, aus."""
    cfg = einstellung()
    if not cfg:
        return {"stufe": "aus"}
    les, vnr = lesungen(car)
    if not any(r.get("geburtsdatum") or (r.get("nachname") and r.get("vorname")) for r in les):
        return {"stufe": "keine_person", "treffer": 0, "weg": None, "stand": None}
    schluessel = (doc_id, (car or {}).get("zeit"))
    with _sperre:
        for k in [k for k, (ende, _) in _merk.items() if ende <= time.monotonic()]:
            del _merk[k]
        if schluessel in _merk:
            return _merk[schluessel][1]
    beginn = time.monotonic()
    try:
        eigene = conn is None
        conn = conn or verbinden(cfg)
        try:
            erg = ergebnis(les, vnr, *suchen(conn, les), einig=johp.einigkeit(car))
        finally:
            if eigene:
                conn.close()
    except Exception as fehler:  # nie „nicht im Stamm“, wenn der Spiegel nicht gelesen werden kann
        warum = grund(fehler)
        print(f"johp: Stamm {doc_id} nicht lesbar ({type(fehler).__name__}, {warum})", flush=True)
        return {"stufe": "fehler", "grund": warum, "treffer": 0, "weg": None, "stand": None}
    print(f"johp: Stamm {doc_id}: Stufe {erg['stufe']} · Treffer {erg['treffer']} · {int((time.monotonic() - beginn) * 1000)} ms", flush=True)
    with _sperre:
        if len(_merk) >= 600:
            del _merk[next(iter(_merk))]
        _merk[schluessel] = (time.monotonic() + HALTBAR_S, erg)
    return erg


def eintragen(doc_id, car, erg):
    """Schreibt den Block `stamm` in den Sidecar, wenn er sich geändert hat. „fehler“ überschreibt nichts."""
    neu = block(erg)
    if not car or neu is None or erg["stufe"] == "fehler" or car.get("stamm") == neu:
        return
    car["stamm"] = neu
    johp.atomar(johp.pfad(doc_id, ".johp.json"), json.dumps(car, ensure_ascii=False, indent=2).encode())


def anzeige(doc_id, car):
    """Für die Detailansicht: Ergebnis mit Werten aus dem Arbeitsspeicher; hält den Block im Sidecar aktuell."""
    if not car or not car.get("leser"):
        return {"stufe": "aus"}
    erg = abgleichen(doc_id, car)
    eintragen(doc_id, car, erg)
    return erg


def alle_abgleichen():
    """Gleicht alle gelesenen Dokumente im Testordner ab (eine Verbindung); gibt die Zahl je Stufe zurück."""
    cfg = einstellung()
    if not cfg:
        raise ValueError("Der Spiegel ist nicht eingerichtet (Abschnitt „spiegel“ in kalender.json).")
    zahl = {}
    try:
        conn = verbinden(cfg)
    except Exception as fehler:
        warum = grund(fehler)
        print(f"johp: Stamm nicht erreichbar ({type(fehler).__name__}, {warum})", flush=True)
        raise ValueError({"anmeldung": "Der Spiegel lehnt die Anmeldung ab (Benutzer oder Kennwort).",
                          "rechte": "Der Benutzer darf die Datenbank spiegel nicht lesen."}.get(warum, "Der Spiegel ist nicht erreichbar.")) from None
    try:
        for meta_path in sorted(johp.ordner().glob("*.meta.json")):
            doc_id = meta_path.name[:-len(".meta.json")]
            car = johp.json_lesen(johp.pfad(doc_id, ".johp.json"))
            if not johp.ID.fullmatch(doc_id) or not car or not car.get("leser"):
                continue
            erg = abgleichen(doc_id, car, conn)
            eintragen(doc_id, car, erg)
            zahl[erg["stufe"]] = zahl.get(erg["stufe"], 0) + 1
    finally:
        conn.close()
    return zahl
