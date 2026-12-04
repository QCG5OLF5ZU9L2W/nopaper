"""J110: last visit and treating doctor from the shared mirror of patient master data (E87), otherwise "Neupatient".

Only reads, only for display to staff. Nothing goes to the language model, into drafts, mails, calendar or journal.
Results stay in memory for ten minutes per mail; nothing is written to disk. The log names stage, number of hits and
duration, never a value.
"""
import datetime as dt
import hashlib
import os
import re
import ssl
import time
from email.utils import parseaddr
from pathlib import Path
from threading import Lock

import appointments

RELATION = ("eigen", "andere")
ASKING = ("new", "change", "cancel")
VORSATZ = {"von", "vom", "zu", "zum", "zur", "van", "de", "den", "der", "di", "da", "du", "del", "della", "le", "la", "ten", "ter"}
TITEL = {"dr", "dr.", "prof", "prof.", "med", "med.", "dipl", "dipl.", "frau", "herr"}
COLUMNS = "p.vorname, p.nachname, p.geburtsdatum, p.behandler, p.letzter_besuch, p.stand"
_memo = {}
_lock = Lock()


def settings():
    """The "spiegel" section of kalender.json; None when it is missing or has no host (then J110 shows nothing)."""
    cfg = appointments.settings().get("spiegel")
    if not isinstance(cfg, dict) or not str(cfg.get("host") or "").strip():
        return None
    return cfg


def password():
    return (Path(os.environ.get("CREDENTIALS_DIRECTORY", "/nonexistent")) / "spiegel-johm").read_text().rstrip("\r\n")


def connect(cfg):
    """Read-only user of johm (E87). TLS by default: with ca_datei the server is verified, without it the connection is
    only encrypted (MariaDB 12 makes its own certificate at every start)."""
    import pymysql
    tls = None
    if cfg.get("tls", True) is not False:
        tls = ssl.create_default_context(cafile=cfg["ca_datei"]) if cfg.get("ca_datei") else ssl.create_default_context()
        if not cfg.get("ca_datei") or cfg.get("hostname_pruefen") is False:
            tls.check_hostname = False
        if not cfg.get("ca_datei"):
            tls.verify_mode = ssl.CERT_NONE
    return pymysql.connect(host=str(cfg["host"]), port=int(cfg.get("port", 3306)), user=str(cfg.get("benutzer", "spiegel_johm")),
                           password=password(), database=str(cfg.get("datenbank", "spiegel")), ssl=tls,
                           connect_timeout=3, read_timeout=5, charset="utf8mb4")


def sender_name(name):
    """First and last name from a display name: "Erika Muster", "Muster, Erika", "Dr. Erika von Muster". Without both
    parts there is no search by name."""
    name = " ".join(str(name or "").replace('"', " ").split())
    if "," in name:
        last, first = [x.strip() for x in name.split(",", 1)]
        name = first + " " + last
    words = [w for w in name.split() if w.casefold() not in TITEL]
    if len(words) < 2 or any("@" in w for w in words):
        return None
    last = words[-1]
    rest = words[:-1]
    while len(rest) > 1 and rest[-1].casefold() in VORSATZ:
        rest = rest[:-1]
    return " ".join(rest), rest[0], last


def e164(number):
    """German writing to E.164 like the mirror (+49…); "0049…" and a leading 0 become +49."""
    digits = re.sub(r"\D", "", str(number or ""))
    if str(number or "").strip().startswith("+"):
        return "+" + digits
    if digits.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith("0"):
        return "+49" + digits[1:]
    return ""


def doctor(value):
    """M1 gives "Nachname, Vorname"; staff read "Vorname Nachname"."""
    v = " ".join(str(value or "").split())
    if "," in v:
        last, first = [x.strip() for x in v.split(",", 1)]
        v = (first + " " + last).strip()
    return v


def day(value):
    return value.strftime("%d.%m.%Y") if isinstance(value, (dt.date, dt.datetime)) else ""


def search(conn, address, name, number):
    """(a) address, (b) first and last name, (c) one phone number; the first stage with hits counts. Deleted never."""
    stages = []
    if address:
        stages.append(("adresse", f"SELECT {COLUMNS} FROM patient p WHERE p.geloescht = 0 AND LOWER(p.email) = LOWER(%s) LIMIT 10", (address,)))
    if name:
        full, first, last = name
        stages.append(("name", f"SELECT {COLUMNS} FROM patient p WHERE p.geloescht = 0 AND p.nachname = %s AND (p.vorname = %s OR p.vorname = %s) LIMIT 10",
                       (last, full, first)))
    if number:
        stages.append(("telefon", f"SELECT DISTINCT {COLUMNS} FROM telefon t JOIN patient p ON p.patid_ext = t.patid_ext "
                                  "WHERE t.nummer = %s AND p.geloescht = 0 LIMIT 10", (number,)))
    with conn.cursor() as q:
        for via, sql, args in stages:
            q.execute(sql, args)
            rows = q.fetchall()
            if rows:
                return via, rows
        q.execute("SELECT MAX(stand) FROM patient")
        latest = q.fetchone()
    return "", [(None, None, None, None, None, latest[0] if latest else None)]


def line(via, rows, relation, other):
    """The one line in the header for staff."""
    hits = [r for r in rows if r[0] is not None]
    stand = max((r[5] for r in rows if r[5]), default=None)
    note = f" · Stand des Spiegels {stand:%d.%m.%Y %H:%M}" if isinstance(stand, dt.datetime) else ""
    how = {"adresse": "", "name": " (über den Namen – bitte prüfen)", "telefon": " (über die Telefonnummer)"}.get(via, "")
    if len(hits) == 1:
        first, last, born, treating, visit, _ = hits[0]
        seen = f"zuletzt da am {day(visit)}" if visit else "noch kein Besuch erfasst"
        return "found", "Stamm: " + seen + (f" · Behandler {doctor(treating)}" if treating else "") + how + note
    if hits:
        people = "; ".join(f"{first or '?'}" + (f", *{born.year}" if isinstance(born, (dt.date, dt.datetime)) else "")
                           + (f", Behandler {doctor(treating)}" if treating else "")
                           + (f", zuletzt da am {day(visit)}" if visit else ", noch kein Besuch erfasst")
                           for first, last, born, treating, visit, _ in hits)
        where = {"adresse": "zu dieser Adresse", "name": "mit diesem Namen", "telefon": "mit dieser Telefonnummer"}[via]
        return "several", f"Stamm: {len(hits)} Personen {where}" + how + ": " + people + note
    if relation:
        return "new", "Neupatient" + (" (Mail für eine andere Person)" if other else "") + note
    return "none", ""


def lookup(ctx, info):
    """What the header shows for this mail; {} when the mirror is not set up. Never raises."""
    cfg = settings()
    if not cfg:
        return {}
    patient = (info or {}).get("patient")
    relation = patient in RELATION or (info or {}).get("appointment") in ASKING
    key = hashlib.sha256((str(ctx.get("sender", "")) + "\0" + str(ctx.get("original", ""))).encode()).hexdigest()
    with _lock:
        for k in [k for k, (end, _) in _memo.items() if end <= time.monotonic()]:
            del _memo[k]
        if key in _memo:
            return _memo[key][1]
    began = time.monotonic()
    name, address = parseaddr(str(ctx.get("sender", "")))
    address = address.strip() if "@" in address else ""
    number = e164(appointments.mail_phone(ctx.get("original", "")))
    try:
        conn = connect(cfg)
        try:
            via, rows = search(conn, address, sender_name(name), number)
        finally:
            conn.close()
        state, text = line(via, rows, relation, patient == "andere")
        hits = sum(1 for r in rows if r[0] is not None)
        result = {"state": state, "line": text}
        print(f"Stamm: Stufe {via or '-'} · Treffer {hits} · {int((time.monotonic()-began)*1000)} ms", flush=True)
    except Exception as error:
        # Never "Neupatient" when the mirror cannot be read.
        print(f"Stamm nicht erreichbar: {type(error).__name__}", flush=True)
        return {"state": "error", "line": "Stamm nicht erreichbar"}
    with _lock:
        if len(_memo) >= 400:
            del _memo[next(iter(_memo))]
        _memo[key] = (time.monotonic() + 600, result)
    return result
