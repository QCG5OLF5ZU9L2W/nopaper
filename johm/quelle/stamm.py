"""J110: last visit and treating doctor from the shared mirror of patient master data (E87). J111: the name also from
greeting or signature (J83), "Nicht im Stamm gefunden" instead of "Neupatient", the fields one by one for a card.
J118: exactly one person by the last name alone or the first name alone; green when no read name speaks against her,
yellow when the other read name does not fit (a nickname, for example).

Only reads, only for display to staff. Nothing goes to the language model, into drafts, mails, calendar or journal.
Results stay in memory for ten minutes per mail; nothing is written to disk. The log names every stage with its number
of hits or why it did not run, and the duration, never a value.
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


def name_sources(ctx, info):
    """J111: the names to look for, in this order and each once: display name of the sender, the name from greeting or
    signature (J83), the name the model read with the appointment wish if it stands in her own text (only from memory,
    never a new reading). Only names with first and last name count."""
    out, seen = [], set()
    display = parseaddr(str(ctx.get("sender", "")))[0]
    try:
        signed = appointments.signature_name(ctx.get("original", ""))
    except Exception:
        signed = ""
    try:
        read = appointments.remembered_name(ctx, info)
    except Exception:
        read = ""
    for source, value in (("anzeigename", display), ("signatur", signed), ("modell", read)):
        parts = sender_name(value)
        if parts and (parts[1].casefold(), parts[2].casefold()) not in seen:
            seen.add((parts[1].casefold(), parts[2].casefold()))
            out.append((source, parts))
    return out


def single_name(value):
    """J118: a display name, greeting or signature of one word only ("Muster"), as a name to look for on its own. Letters
    and a hyphen only, at least two letters, no title, no address."""
    words = [w for w in " ".join(str(value or "").replace('"', " ").split()).split() if w.casefold() not in TITEL]
    if len(words) != 1 or "@" in words[0] or not re.fullmatch(r"[^\W\d_]{2,}(?:-[^\W\d_]{2,})*", words[0]):
        return ""
    return words[0]


def single_sources(ctx, info):
    """J118: one-word names from the same sources as name_sources, each once; only used when no source gives first and
    last name, so that no read name speaks against the hit."""
    out, seen = [], set()
    display = parseaddr(str(ctx.get("sender", "")))[0]
    try:
        signed = appointments.signature_name(ctx.get("original", ""))
    except Exception:
        signed = ""
    try:
        read = appointments.remembered_name(ctx, info)
    except Exception:
        read = ""
    for source, value in (("anzeigename", display), ("signatur", signed), ("modell", read)):
        word = single_name(value)
        if word and word.casefold() not in seen:
            seen.add(word.casefold())
            out.append((source, word))
    return out


def plain(value):
    """A name part for LIKE, without wildcard characters."""
    return re.sub(r"[%_\\]", "", str(value or ""))


LAST_ONLY = ("SELECT {cols} FROM patient p WHERE p.geloescht = 0 /* einzeln nachname */ "
             "AND (p.nachname = %s OR p.nachname LIKE %s OR p.nachname LIKE %s OR %s LIKE CONCAT(p.nachname, '-%%') OR %s LIKE CONCAT('%%-', p.nachname)) LIMIT 2")
FIRST_ONLY = ("SELECT {cols} FROM patient p WHERE p.geloescht = 0 /* einzeln vorname */ "
              "AND (p.vorname = %s OR p.vorname LIKE %s OR p.vorname LIKE %s) LIMIT 2")


def _search(conn, address, names, number, singles=(), COLS=None):
    """(a) address, (b) each name exactly, then each name wider (first given name, part of a double name), J118: then
    the last name alone and the first name alone of each name, and of each one-word name (singles) as last and as first
    name; (c) one phone number. The first stage with hits counts, later ones do not run; a J118 stage counts only with
    exactly one person (more are no hit, so that a common name never lists strangers). Deleted never. Returns (via,
    rows, log) with log entries (stage, hits or "-" when there was nothing to look for)."""
    stages, log = [], []
    if address:
        stages.append(("adresse", f"SELECT {COLS} FROM patient p WHERE p.geloescht = 0 AND LOWER(p.email) = LOWER(%s) LIMIT 10", (address,)))
    else:
        stages.append(("adresse", None, None))
    if not names:
        stages.append(("name", None, None))
    for source, (full, first, last) in names:
        stages.append((source, f"SELECT {COLS} FROM patient p WHERE p.geloescht = 0 AND p.nachname = %s AND (p.vorname = %s OR p.vorname = %s) LIMIT 10",
                       (last, full, first)))
    for source, (full, first, last) in names:
        f, l = plain(first), plain(last)
        stages.append((source + "-weit",
                       f"SELECT {COLS} FROM patient p WHERE p.geloescht = 0 "
                       "AND (p.nachname = %s OR p.nachname LIKE %s OR p.nachname LIKE %s OR %s LIKE CONCAT(p.nachname, '-%%') OR %s LIKE CONCAT('%%-', p.nachname)) "
                       "AND (p.vorname = %s OR p.vorname LIKE %s OR p.vorname LIKE %s OR %s LIKE CONCAT(p.vorname, ' %%')) LIMIT 10",
                       (l, l + "-%", "%-" + l, l, l, f, f + " %", f + "-%", plain(full))))
    # J118: one name on its own. Suffix "-nachname"/"-vorname": the other part was read as well (yellow when only this
    # one fits); with "-allein" no other part was read (green).
    for source, (full, first, last) in names:
        f, l = plain(first), plain(last)
        stages.append((source + "-nachname", LAST_ONLY.format(cols=COLS), (l, l + "-%", "%-" + l, l, l)))
        stages.append((source + "-vorname", FIRST_ONLY.format(cols=COLS), (f, f + " %", f + "-%")))
    for source, word in singles:
        w = plain(word)
        stages.append((source + "-nachname-allein", LAST_ONLY.format(cols=COLS), (w, w + "-%", "%-" + w, w, w)))
        stages.append((source + "-vorname-allein", FIRST_ONLY.format(cols=COLS), (w, w + " %", w + "-%")))
    stages.append(("telefon", None, None))
    if number:
        stages[-1] = ("telefon", f"SELECT DISTINCT {COLS} FROM telefon t JOIN patient p ON p.patid_ext = t.patid_ext "
                                  "WHERE t.nummer = %s AND p.geloescht = 0 LIMIT 10", (number,))
    with conn.cursor() as q:
        for via, sql, args in stages:
            if sql is None:
                log.append((via, "-"))
                continue
            q.execute(sql, args)
            rows = q.fetchall()
            single = "/* einzeln " in sql
            log.append((via, ">1" if single and len(rows) > 1 else len(rows)))
            if rows and (not single or len(rows) == 1):
                return via, rows, log
        q.execute("SELECT MAX(stand) FROM patient")
        latest = q.fetchone()
    return "", [(None, None, None, None, None, latest[0] if latest else None)], log


HOW = {"adresse": "Mailadresse", "anzeigename": "Name im Absender", "signatur": "Name in Gruß oder Signatur",
       "modell": "Name aus dem Terminwunsch", "telefon": "Telefonnummer"}
WHERE = {"anzeigename": "im Absender", "signatur": "in Gruß oder Signatur", "modell": "aus dem Terminwunsch"}



# J121: Kassenschein im Quartal und Versicherungsart, wenn der Spiegel sie schon hat und johm sie lesen darf.
EXTRA = ", p.schein_quartal, p.schein_karte, p.versicherung"
_extra = {"off_until": 0.0}


def search(conn, address, names, number, singles=()):
    """J121: with the three columns of the quarter's case where the mirror has them; without them (column missing or
    not granted yet) as before, and the columns are not tried again for ten minutes. Never "not found" because of this."""
    if _extra["off_until"] <= time.monotonic():
        try:
            return _search(conn, address, names, number, singles, COLUMNS + EXTRA)
        except Exception as error:
            code = getattr(error, "args", [None])[0]
            if code not in (1054, 1142, 1143):
                raise
            _extra["off_until"] = time.monotonic() + 600
            print("Stamm: Spalten für den Schein noch nicht im Spiegel oder nicht freigegeben", flush=True)
    return _search(conn, address, names, number, singles, COLUMNS)

def how_found(via):
    """Text for "gefunden über …", and whether the hit is by one name only with the other part read (yellow)."""
    for part, word in (("-nachname", "Nachname"), ("-vorname", "Vorname")):
        for tail, against in (("-allein", False), ("", True)):
            if via.endswith(part + tail):
                return f"{word} {WHERE.get(via[:-len(part + tail)], '')}".strip(), against, word
    wide = via.endswith("-weit")
    how = HOW.get(via.removesuffix("-weit"), "")
    return (how + ", ähnliche Schreibweise" if how and wide else how), wide, ""


# J121: a wish for a prescription, a referral or a medicine in the writer's own text (fixed words, no model).
REZEPT = re.compile(r"(?i)rezept|verordnung|\bverordne|überweisung|ueberweisung|medikament|medikation"
                    r"|prescri|\brefill|\breferral|\bmedication|\bmedicine")


def quarter(day_):
    """2026Q4 for a day in October to December 2026."""
    return f"{day_.year}Q{(day_.month - 1) // 3 + 1}"


def quarter_label(q):
    """Q4/2026 for 2026Q4; the value as it is when it is not of that form."""
    m = re.fullmatch(r"(\d{4})Q([1-4])", str(q or ""))
    return f"Q{m.group(2)}/{m.group(1)}" if m else str(q or "")


def schein(row, rezept, today=None):
    """J121: the quarter's case of one person from the mirror - None when the mirror has no such columns yet.
    Private patients need no case. "warn" only for a wish for a prescription without a case this quarter."""
    if len(row) < 9:
        return None
    q, card_read, insurance = (str(row[6] or "").strip(), row[7], str(row[8] or "").strip())
    now = quarter(today or dt.date.today())
    if insurance == "pkv":
        text, missing = "Privat", False
    elif q == now:
        text, missing = "Schein " + quarter_label(now) + ("" if card_read in (1, "1", True) else ", Karte nicht gelesen"), False
    else:
        text, missing = "Kein Schein in " + quarter_label(now) + (f" (zuletzt {quarter_label(q)})" if q else ""), True
    warn = bool(rezept and missing)
    return {"text": text, "missing": missing, "rezept": bool(rezept), "warn": warn,
            "hint": "Ohne Schein in diesem Quartal kein Kassenrezept: Karte einlesen lassen." if warn else ""}


def card(via, rows, relation, other, names=(), rezept=False):
    """J111: the fields for the display, and the same as one line of text (J110). J112: a traffic light - green
    (`found`) for one person by address, phone number or full name, yellow (`check`) for one person by a similar
    spelling only, yellow (`several`) for more than one person, red (`none`) for no one although the mail concerns a
    patient. Staff read "Kartei", never "Stamm"."""
    hits = [r for r in rows if r[0] is not None]
    stand = max((r[5] for r in rows if r[5]), default=None)
    stand_text = f"{stand:%d.%m.%Y %H:%M}" if isinstance(stand, dt.datetime) else ""
    note = f" · Stand der Kartei {stand_text}" if stand_text else ""
    how, wide, alone = how_found(via)
    base = {"stand": stand_text, "via": how, "other": bool(other)}
    if len(hits) == 1:
        first, last, born, treating, visit, _ = hits[0][:6]
        state = "check" if wide else "found"
        seen = day(visit) or ""
        compare = ""
        if alone and wide:
            # J118 (3): the read first (or last) name does not fit; staff see the first name of the file next to it.
            source = via.rsplit("-", 1)[0]
            read = next((parts for s, parts in names if s == source), None)
            if alone == "Nachname" and read:
                base.update(kartei_first=str(first or ""), read_first=read[1])
                compare = f"; Vorname in der Kartei {first or '?'}, gelesen {read[1]}"
            elif read:
                base.update(read_last=read[2])
                compare = f"; gelesener Nachname {read[2]} passt nicht"
        case = schein(hits[0], rezept)
        if case:
            base["schein"] = case
        quarter_text = (case["text"] + (" – " + case["hint"] if case["hint"] else "")) if case else ""
        text = ("Kartei: " + (quarter_text + " · " if case and rezept else "")
                + (f"zuletzt da am {seen}" if seen else "noch kein Besuch erfasst")
                + f" · Arzt beim letzten Besuch {doctor(treating) or 'nicht hinterlegt'}"
                + (f" (über {how} – bitte prüfen{compare})" if state == "check" else f" (über {how})" if via != "adresse" else "")
                + (" · " + quarter_text if case and not rezept else "") + note)
        return dict(base, state=state, line=text, title="In der Kartei" if state == "found" else "Bitte prüfen",
                    visit=seen, doctor=doctor(treating))
    if hits:
        people = [{"first": first or "?", "year": born.year if isinstance(born, (dt.date, dt.datetime)) else "",
                   "doctor": doctor(treating), "visit": day(visit)} for first, last, born, treating, visit, _ in (h[:6] for h in hits)]
        text = (f"Kartei: {len(hits)} Personen über {how}: "
                + "; ".join(p["first"] + (f", *{p['year']}" if p["year"] else "") + (f", Arzt {p['doctor']}" if p["doctor"] else "")
                            + (f", zuletzt da am {p['visit']}" if p["visit"] else ", noch kein Besuch erfasst") for p in people) + note)
        return dict(base, state="several", line=text, title=f"{len(hits)} Personen in der Kartei", people=people)
    if relation:
        return dict(base, state="none", line="Nicht in der Kartei gefunden" + note, title="Nicht in der Kartei gefunden")
    return {"state": "", "line": ""}


_names = {}


def sure_person(sender, text=""):
    """J120/J115: the one person the file finds for this sender by mail address, by first and last name exactly, or by
    phone number - never by one name only or a wider spelling (J118, J111 (2)). {"names": [first, last], "phone": bool};
    {} when the mirror is not set up, cannot be read or is not sure. "phone" says only whether the file has a number for
    her, never which. Only in memory, ten minutes; never logged."""
    cfg = settings()
    if not cfg:
        return {}
    key = hashlib.sha256((str(sender) + "\0" + str(text)).encode()).hexdigest()
    with _lock:
        for k in [k for k, (end, _) in _names.items() if end <= time.monotonic()]:
            del _names[k]
        if key in _names:
            return dict(_names[key][1])
    ctx = {"sender": sender, "original": text, "subject": ""}
    address = parseaddr(str(sender))[1]
    address = address.strip() if "@" in address else ""
    out = {}
    try:
        names = name_sources(ctx, {})
        conn = connect(cfg)
        try:
            via, rows, _log = _search(conn, address, names, e164(appointments.mail_phone(text)), (), COLUMNS + ", p.patid_ext")
            sure = via == "adresse" or via == "telefon" or via in {s for s, _ in names}
            if sure and len(rows) == 1 and rows[0][0] and rows[0][1]:
                # J113 (1): the treating doctor as the file names him, to find the doctor for round 1.
                out = {"names": [str(rows[0][0]), str(rows[0][1])], "phone": False, "doctor": str(rows[0][3] or "")}
                # J115: a failed phone question never costs the names (J120).
                try:
                    with conn.cursor() as cur:
                        cur.execute("SELECT 1 FROM telefon WHERE patid_ext = %s LIMIT 1", (rows[0][6],))
                        out["phone"] = bool(cur.fetchall())
                except Exception as error:
                    print(f"Stamm: Telefon nicht lesbar: {type(error).__name__}", flush=True)
                # J137: the name prefix ("von") belongs to the last name in the calendar; without the column, none.
                try:
                    with conn.cursor() as cur:
                        cur.execute("SELECT namensvorsatz FROM patient WHERE patid_ext = %s LIMIT 1", (rows[0][6],))
                        got = cur.fetchall()
                        out["prefix"] = str((got[0][0] if got else "") or "").strip()
                except Exception as error:
                    print(f"Stamm: Namensvorsatz nicht lesbar: {type(error).__name__}", flush=True)
        finally:
            conn.close()
    except Exception as error:
        print(f"Stamm nicht erreichbar: {type(error).__name__}", flush=True)
        return {}
    with _lock:
        if len(_names) >= 200:
            del _names[next(iter(_names))]
        _names[key] = (time.monotonic() + 600, out)
    return dict(out)


def names_for(sender, text=""):
    """J120: first and last name of the sure person (sure_person), to look for her appointment in the calendar."""
    return list(sure_person(sender, text).get("names") or [])


def calendar_name(sender, text=""):
    """J137 (2): "Nachname, Vorname" of the person the file is sure about, with the name prefix in front of the last
    name; "" when the mirror is not set up, cannot be read or is not sure. Never logged."""
    person = sure_person(sender, text)
    names = person.get("names") or []
    if len(names) != 2 or not names[1]:
        return ""
    last = " ".join(x for x in (person.get("prefix", ""), names[1]) if x)
    return last + (", " + names[0] if names[0] else "")


def phone_on_file(sender, text=""):
    """J115 (1)-(3): whether the file has a phone number for the sure person of this mail. The mirror is the leading
    source (instruction of 2026-12-07: "der spiegel ist aber die DIE QUELLE!"). False when unsure or unreadable."""
    return bool(sure_person(sender, text).get("phone"))


def lookup(ctx, info):
    """What the header shows for this mail; {} when the mirror is not set up. Never raises."""
    cfg = settings()
    if not cfg:
        return {}
    patient = (info or {}).get("patient")
    relation = patient in RELATION or (info or {}).get("appointment") in ASKING
    if not relation:
        # J112 (1): without a patient reference there is no light, also not for a hit; the file is not asked at all.
        # Found on 2026-12-06 after J118: a mail without patient reference showed a person found by first name alone.
        return {"state": "", "line": ""}
    key = hashlib.sha256((str(ctx.get("sender", "")) + "\0" + str(ctx.get("original", ""))).encode()).hexdigest()
    with _lock:
        for k in [k for k, (end, _) in _memo.items() if end <= time.monotonic()]:
            del _memo[k]
        if key in _memo:
            return _memo[key][1]
    began = time.monotonic()
    address = parseaddr(str(ctx.get("sender", "")))[1]
    address = address.strip() if "@" in address else ""
    number = e164(appointments.mail_phone(ctx.get("original", "")))
    try:
        names = name_sources(ctx, info)
        singles = [] if names else single_sources(ctx, info)
        conn = connect(cfg)
        try:
            via, rows, log = search(conn, address, names, number, singles)
        finally:
            conn.close()
        # J121: a prescription wish puts the quarter's case first.
        # 0.10.93: also in John's German translation - a mail in another language named the e-prescription only there.
        rezept = bool(REZEPT.search(appointments.own_text(str(ctx.get("subject", "")) + "\n" + str(ctx.get("original", ""))))
                      or REZEPT.search(appointments.own_text(str((info or {}).get("translation") or ""))))
        result = card(via, rows, relation, patient == "andere", names, rezept)
        # J111: every stage with its hits, "-" when there was nothing to look for; never a value.
        print("Stamm: " + " · ".join(f"{s} {n}" for s, n in log) + f" · {int((time.monotonic()-began)*1000)} ms", flush=True)
    except Exception as error:
        # Never "not found" when the mirror cannot be read.
        print(f"Stamm nicht erreichbar: {type(error).__name__}", flush=True)
        return {"state": "error", "line": "Kartei nicht erreichbar", "title": "Kartei nicht erreichbar"}
    with _lock:
        if len(_memo) >= 400:
            del _memo[next(iter(_memo))]
        _memo[key] = (time.monotonic() + 600, result)
    return result


def licht(address="", pid=""):
    """J144 (27): der Punkt aus dem Posteingang (J112) für die neue Mail – zur gewählten Person (patid_ext) oder, ohne
    Person, zur Adresse in „An“ wie bei einer eingehenden Mail. Nie ein Wert im Protokoll; {} ohne Spiegel."""
    cfg = settings()
    if not cfg or not (address or pid):
        return {}
    began = time.monotonic()
    try:
        conn = connect(cfg)
        try:
            if pid:
                rows = []
                for cols in ((COLUMNS + EXTRA, COLUMNS) if _extra["off_until"] <= time.monotonic() else (COLUMNS,)):
                    try:
                        with conn.cursor() as q:
                            q.execute(f"SELECT {cols} FROM patient p WHERE p.geloescht = 0 AND p.patid_ext = %s LIMIT 2", (str(pid),))
                            rows = q.fetchall()
                        break
                    except Exception as error:
                        if getattr(error, "args", [None])[0] not in (1054, 1142, 1143) or cols == COLUMNS:
                            raise
                        _extra["off_until"] = time.monotonic() + 600
                via, log = "adresse", [("auswahl", len(rows))]
            else:
                via, rows, log = search(conn, address, [], None, [])
        finally:
            conn.close()
        result = card(via, rows, True, False)
        if pid and result.get("state"):
            result["via"] = "Auswahl in der neuen Mail"
        print("Stamm (neue Mail): " + " · ".join(f"{s} {n}" for s, n in log) + f" · {int((time.monotonic()-began)*1000)} ms", flush=True)
        return result
    except Exception as error:
        print(f"Stamm nicht erreichbar: {type(error).__name__}", flush=True)
        return {"state": "error", "line": "Kartei nicht erreichbar", "title": "Kartei nicht erreichbar"}
