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
SUCHBAR = ("barcode", "sicher", "bild", "ein_modell")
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


def gesucht(car):
    """Die Person, nach der gesucht wird: aus dem Barcode, sonst die übernommene Person eines Lesers (P6).
    Bei Widerspruch oder ohne Person wird nicht gesucht."""
    if not car:
        return None
    b = car.get("barcode") or {}
    if johp.barcode_person(car):
        return {"nachname": b["nachname"], "vorname": b["vorname"], "geburtsdatum": b["geburtsdatum"],
                "vnr": b.get("versichertennummer") if b.get("vnr_gueltig") else None}
    if johp.einigkeit(car) not in SUCHBAR:
        return None
    for e in car.get("leser", {}).values():
        w = e.get("werte") or {}
        p = w.get("patient") if "patient" in w else w
        if johp.person_von(w):
            return {"nachname": p["nachname"], "vorname": p["vorname"], "geburtsdatum": p["geburtsdatum"], "vnr": None}
    return None


def tag(wert):
    return wert.isoformat()[:10] if isinstance(wert, (dt.date, dt.datetime)) else (str(wert)[:10] if wert else None)


def suchen(conn, person):
    """Genau nach Geburtsdatum, dann Kern des Nachnamens und Vorname im Code (wie `namenskern`, keine Unschärfe).
    Rückgabe: (genaue Treffer, Treffer nur über den ersten Vornamen, Stand des Spiegels)."""
    kern_n, kern_v = johp.namenskern(person["nachname"]), johp.namenskern(person["vorname"])
    genau, teil = [], []
    with conn.cursor() as q:
        q.execute(f"SELECT {SPALTEN} FROM patient WHERE geloescht = 0 AND geburtsdatum = %s LIMIT 200", (person["geburtsdatum"],))
        for row in q.fetchall():
            zeile = dict(zip(SPALTEN.split(", "), row))
            if johp.namenskern(" ".join(x for x in (zeile["namensvorsatz"], zeile["nachname"]) if x)) != kern_n \
                    and johp.namenskern(zeile["nachname"] or "") != kern_n:
                continue
            v = johp.namenskern(zeile["vorname"] or "")
            if v == kern_v:
                genau.append(zeile)
            elif v.split()[:1] == kern_v.split()[:1] and kern_v:
                teil.append(zeile)
        q.execute("SELECT MAX(stand) FROM patient")
        stand = (q.fetchone() or [None])[0]
    return genau, teil, stand


def ergebnis(person, genau, teil, stand):
    """Stufe und, bei genau einem Treffer, die Werte aus dem Stamm für die Anzeige (nur Arbeitsspeicher)."""
    treffer = genau or teil
    out = {"treffer": len(treffer), "weg": "name+geburtsdatum",
           "stand": stand.isoformat(timespec="minutes") if isinstance(stand, dt.datetime) else None,
           "gelesen": {k: person[k] for k in ("nachname", "vorname", "geburtsdatum")}}
    if not treffer:
        out["stufe"] = "keiner"
    elif len(treffer) > 1:
        nummern = {str(z["versichertennummer"]).strip().upper() for z in treffer if str(z["versichertennummer"] or "").strip()}
        out["stufe"] = "mehrere"
        out["vnr_verschieden"] = len(nummern) > 1
    else:
        z = treffer[0]
        out["stufe"] = "bestaetigt" if genau else "aehnlich"
        vnr = str(z["versichertennummer"] or "").strip().upper()
        out["person"] = {"patid_ext": z["patid_ext"],
                         "nachname": " ".join(x for x in (z["namensvorsatz"], z["nachname"]) if x),
                         "vorname": z["vorname"], "geburtsdatum": tag(z["geburtsdatum"]),
                         "behandler": z["behandler"], "letzter_besuch": tag(z["letzter_besuch"])}
        out["vnr_gleich"] = (vnr == str(person["vnr"]).strip().upper()) if person.get("vnr") and vnr else None
    return out


def block(erg):
    """Was in den Sidecar darf: keine Werte aus dem Spiegel (E87 Punkt 5)."""
    if not erg or erg.get("stufe") in (None, "aus"):
        return None
    return {k: erg.get(k) for k in ("stufe", "treffer", "weg", "stand")}


def abgleichen(doc_id, car, conn=None):
    """Ergebnis für ein Dokument; wirft nie. Stufen: bestaetigt, aehnlich, mehrere, keiner, keine_person, fehler, aus."""
    cfg = einstellung()
    if not cfg:
        return {"stufe": "aus"}
    person = gesucht(car)
    if not person:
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
            erg = ergebnis(person, *suchen(conn, person))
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
