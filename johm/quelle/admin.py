# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings of the calendar extension that admins change in the browser (/johm/admin).

The file /etc/nopaper-mail/kalender.json stays the base: Nextcloud address, user, password file,
host names, fax gateway, model. What admins set here is stored as an overlay in the state directory
of the mail desk (johm-einstellungen.json) and wins over the base for the keys in EDITABLE. Secrets are
never part of it. The extension adds no state directory of its own: a second StateDirectory= turns
STATE_DIRECTORY into a list and the desk no longer finds its databases (0.7.2).
"""
import datetime as dt
import json
import os
import re
import time
from pathlib import Path

EDITABLE = ("mode", "mailboxes", "calendars", "free_titles", "appointment_types", "doctors", "hold_hours",
            "default_days", "max_days_mfa", "extra_holidays", "forward_recipients", "fachgebiet", "freed_color", "late_color", "double_extras", "visitplan_types", "followup_links", "privacy_url", "pregnancy_from", "pregnancy_to", "medical_reply", "pregnancy_info_url", "pregnancy_info_text", "calendar_copy", "background_minutes", "rules_path", "guidelines_path", "guidelines_max", "knowledge_paths", "day_blocks", "chat_thinking", "control_weeks", "mail_texts", "rounds", "round_weeks", "round_restart_days",
            "visitplan_source", "visitplan_links", "visitplan_ignored", "versand_regeln")
RASTER = re.compile(r"[^\s:]{1,15}:")
ADDRESS = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}")


def path():
    return Path(os.environ.get("STATE_DIRECTORY", "/var/lib/nopaper-mail").split(":")[0]) / "johm-einstellungen.json"


def overlay():
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def effective(base):
    """Base configuration with the admin settings laid over it."""
    values = overlay().get("settings", {})
    merged = dict(base)
    for key in EDITABLE:
        if key in values:
            merged[key] = values[key]
    return merged


def sources(base):
    values = overlay().get("settings", {})
    return {key: ("Admin" if key in values else ("Datei" if key in base else "fehlt")) for key in EDITABLE}


def validate(cfg):
    """Structure and limits of the editable part. Raises ValueError with a message for the admin."""
    def fail(text):
        raise ValueError(text)
    if cfg.get("mode") not in ("preview", "live"):
        fail("Modus muss Vorschau oder Live sein.")
    for key, low, high in (("default_days", 1, 1460), ("max_days_mfa", 1, 1460), ("hold_hours", 1, 120)):
        if type(cfg.get(key)) is not int or not low <= cfg[key] <= high:
            fail(f"{key}: Zahl zwischen {low} und {high} erwartet.")
    # J109: how far the window of a check-up reaches back from the last day of its deadline.
    if "control_weeks" in cfg and not (type(cfg["control_weeks"]) is int and 1 <= cfg["control_weeks"] <= 12):
        fail("Kontrollfenster vor Fristende: Zahl zwischen 1 und 12 Wochen erwartet.")
    # J113: rounds of the appointment dialogue by mail.
    for key, low, high, what in (("rounds", 1, 6, "Runden der Terminabstimmung"), ("round_weeks", 1, 26, "Erweiterung ab Runde 2 (Wochen)"),
                                 ("round_restart_days", 1, 365, "Neubeginn der Zählung (Tage)")):
        if key in cfg and not (type(cfg[key]) is int and low <= cfg[key] <= high):
            fail(f"{what}: Zahl zwischen {low} und {high} erwartet.")
    if cfg["default_days"] > cfg["max_days_mfa"]:
        fail("Der Suchzeitraum darf nicht größer sein als die Obergrenze für die MFA.")
    boxes = cfg.get("mailboxes")
    if not isinstance(boxes, list) or not boxes or not all(isinstance(b, str) and ADDRESS.fullmatch(b) for b in boxes):
        fail("Mindestens ein Postfach mit gültiger Adresse angeben.")
    calendars = cfg.get("calendars")
    if not isinstance(calendars, list) or not calendars:
        fail("Mindestens einen Kalender auswählen.")
    paths, labels = set(), set()
    for entry in calendars:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not re.fullmatch(r"[\w.-]{1,100}", entry["path"]) or entry["path"] in (".", ".."):
            fail("Ungültiger Kalenderpfad.")
        label = entry.get("label")
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 20:
            fail(f"Kalender {entry['path']}: Kürzel fehlt oder ist zu lang.")
        if entry["path"] in paths:
            fail(f"Kalender {entry['path']} ist doppelt ausgewählt.")
        if "blocks_only" in entry and type(entry["blocks_only"]) is not bool:
            fail("Ungültige Kalenderart.")
        if "year" in entry and (type(entry["year"]) is not int or not 2000 <= entry["year"] <= 2100):
            fail(f"Kalender {entry['path']}: Jahr bitte vierstellig (2000 bis 2100) oder leer.")
        paths.add(entry["path"])
        labels.add(label.strip())
    if not any(not e.get("blocks_only") for e in calendars):
        fail("Mindestens ein Terminkalender ist nötig, nicht nur Sperrhinweise.")
    titles = cfg.get("free_titles")
    if not isinstance(titles, list) or not titles or not all(isinstance(t, str) and RASTER.fullmatch(t.strip()) for t in titles):
        fail("Freie Raster als Titel mit Doppelpunkt angeben, z. B. „Termin:“.")
    folded = {t.strip().casefold() for t in titles}
    kinds = cfg.get("appointment_types")
    if not isinstance(kinds, dict) or not kinds:
        fail("Mindestens eine Terminart angeben.")
    urgent = pregnant = 0
    for key, kind in kinds.items():
        if not re.fullmatch(r"[a-z0-9_]{1,20}", key) or key in ("allgemein", "manuell"):
            fail(f"Kennung der Terminart „{key}“: nur Kleinbuchstaben, Ziffern und _, nicht „allgemein“ oder „manuell“.")
        if not isinstance(kind, dict) or not isinstance(kind.get("label"), str) or not 1 <= len(kind["label"].strip()) <= 60:
            fail(f"Terminart {key}: Bezeichnung fehlt.")
        rasters = kind.get("free_titles")
        if not isinstance(rasters, list) or not rasters or not all(isinstance(r, str) and r.strip().casefold() in folded for r in rasters):
            fail(f"Terminart {kind['label']}: nur Raster wählen, die als frei markiert sind.")
        # J108: what the type is for, as John reads it; never shown to patients.
        if "description" in kind and not (isinstance(kind["description"], str) and len(kind["description"]) <= 200 and "\n" not in kind["description"]):
            fail(f"Terminart {kind['label']}: „Wofür (für John)“ höchstens 200 Zeichen, eine Zeile.")
        if "urgent" in kind and type(kind["urgent"]) is not bool:
            fail("Ungültige Angabe bei Akut.")
        urgent += kind.get("urgent") is True
        if "pregnancy" in kind and type(kind["pregnancy"]) is not bool:
            fail("Ungültige Angabe bei Schwangerschaft.")
        if kind.get("pregnancy") is True and kind.get("urgent") is True:
            fail(f"Terminart {kind['label']}: Akut und Schwangerschaft schließen sich aus.")
        pregnant += kind.get("pregnancy") is True
        if "hold_hours" in kind and not (type(kind["hold_hours"]) is int and 1 <= kind["hold_hours"] <= cfg["hold_hours"]):
            fail(f"Terminart {kind['label']}: eigene Frist zwischen 1 und {cfg['hold_hours']} Stunden.")
    if urgent > 1:
        fail("Nur eine Terminart darf Akut sein.")
    if pregnant > 1:
        fail("Nur eine Terminart darf für Schwangere sein.")
    # J69: earliest and latest week of the window, as weeks+days.
    weeks = {}
    for key, default in (("pregnancy_from", "6+1"), ("pregnancy_to", "8+0")):
        m = re.fullmatch(r"\s*(\d{1,2})\s*\+\s*([0-6])\s*", str(cfg.get(key, default)))
        if not m or not 4 <= int(m.group(1)) <= 40:
            fail("Schwangerschaft: Woche als Woche+Tag angeben, z. B. 6+1 (Woche 4 bis 40, Tag 0 bis 6).")
        weeks[key] = int(m.group(1)) * 7 + int(m.group(2))
    if weeks["pregnancy_from"] > weeks["pregnancy_to"]:
        fail("Schwangerschaft: „frühestens“ darf nicht nach „spätestens“ liegen.")
    if cfg.get("calendar_copy", "an") not in ("an", "probe", "aus"):
        fail("Kalenderkopie: an, probe oder aus.")
    minutes = cfg.get("background_minutes", 2)
    if type(minutes) is not int or not 1 <= minutes <= 15:
        fail("Hintergrundprüfung: 1 bis 15 Minuten.")
    if not isinstance(cfg.get("chat_thinking", True), bool):
        fail("Denkmodus im Chatfeld: an oder aus.")
    blocks = cfg.get("day_blocks", [])
    if not isinstance(blocks, list) or len(blocks) > 40 or any(not isinstance(w, str) or not w.strip() or len(w) > 50 or any(ord(ch) < 32 for ch in w) for w in blocks):
        fail("Sperrwörter für ganztägige Einträge: höchstens 40, je höchstens 50 Zeichen, eines je Zeile.")
    rules = cfg.get("rules_path", ".Kollektive/Praxis/Praxis-Regelwerk")
    if not isinstance(rules, str) or len(rules) > 200 or any(ord(ch) < 32 for ch in rules) or ".." in rules.split("/"):
        fail("Regelwerk: Ordner in den Dateien des Kontos, z. B. .Kollektive/Praxis/Praxis-Regelwerk, höchstens 200 Zeichen, ohne „..“.")
    guides = cfg.get("guidelines_path", ".Kollektive/Praxis/Richtlinien")
    if not isinstance(guides, str) or len(guides) > 200 or any(ord(ch) < 32 for ch in guides) or ".." in guides.split("/"):
        fail("Richtlinien: Ordner in den Dateien des Kontos, z. B. .Kollektive/Praxis/Richtlinien, höchstens 200 Zeichen, ohne „..“.")
    roots = cfg.get("knowledge_paths", [".Kollektive/Praxis"])
    if not isinstance(roots, list) or len(roots) > 20 or any(
            not isinstance(r, str) or not r.strip() or len(r) > 200 or any(ord(ch) < 32 for ch in r) or ".." in r.split("/")
            for r in roots):
        fail("Wissen der Praxis: höchstens 20 Ordner in den Dateien des Kontos, je höchstens 200 Zeichen, ohne „..“, einer je Zeile.")
    most = cfg.get("guidelines_max", 30000)
    if type(most) is not int or not 2000 <= most <= 60000:
        fail("Richtlinien: höchstens 2.000 bis 60.000 Zeichen je Aufruf.")
    link = cfg.get("pregnancy_info_url", "")
    if not isinstance(link, str) or len(link) > 300 or (link and not re.fullmatch(r"https://[^\s<>\"']+", link)):
        fail("Infolink Schwangerschaft: eine Adresse, die mit https:// beginnt, höchstens 300 Zeichen.")
    info = cfg.get("pregnancy_info_text", "")
    if not isinstance(info, str) or len(info) > 400 or any(ord(ch) < 32 for ch in info) or (info and "{link}" not in info):
        fail("Satz mit Infolink: höchstens 400 Zeichen in einer Zeile, mit {link} an der Stelle der Adresse.")
    sentence = cfg.get("medical_reply", "")
    if not isinstance(sentence, str) or len(sentence) > 300 or any(ord(ch) < 32 for ch in sentence):
        fail("Satz bei medizinischen Fragen: höchstens 300 Zeichen Text in einer Zeile.")
    doctors = cfg.get("doctors", [])
    if not isinstance(doctors, list):
        fail("Behandler ungültig.")
    names = set()
    for d in doctors:
        if not isinstance(d, dict) or not isinstance(d.get("name"), str) or not 1 <= len(d["name"].strip()) <= 60:
            fail("Behandler: Name fehlt.")
        if d["name"].strip() in names:
            fail(f"Behandler {d['name']} ist doppelt.")
        names.add(d["name"].strip())
        for field in ("rasters", "calendars"):
            if not isinstance(d.get(field, []), list) or not all(isinstance(v, str) for v in d.get(field, [])):
                fail(f"Behandler {d['name']}: {field} ungültig.")
        if not all(RASTER.fullmatch(r.strip()) for r in d.get("rasters", [])):
            fail(f"Behandler {d['name']}: Raster mit Doppelpunkt angeben.")
        if not set(v.strip() for v in d.get("calendars", [])) <= labels:
            fail(f"Behandler {d['name']}: nur ausgewählte Kalender zuordnen.")
        # J119: the name of the doctor in the patient file (mirror, E87).
        if "kartei" in d and not (isinstance(d["kartei"], str) and len(d["kartei"]) <= 80 and not any(ord(ch) < 32 for ch in d["kartei"])):
            fail(f"Behandler {d['name']}: Name in der Kartei höchstens 80 Zeichen.")
    taken = {}
    for d in doctors:
        for r in d.get("rasters", []):
            if r.strip().casefold() in taken:
                fail(f"Raster {r} ist {taken[r.strip().casefold()]} und {d['name']} zugeordnet.")
            taken[r.strip().casefold()] = d["name"]
    for day in cfg.get("extra_holidays", []):
        if not isinstance(day, str):
            fail("Freie Tage ungültig.")
        try:
            dt.date.fromisoformat(day if len(day) > 5 else "2028-" + day)
        except ValueError:
            fail(f"Freier Tag „{day}“: als JJJJ-MM-TT oder jährlich als MM-TT angeben.")
    if cfg.get("freed_color", "") and not re.fullmatch(r"#[0-9A-Fa-f]{6}|[a-z]{3,20}", str(cfg["freed_color"])):
        fail("Farbe für frei gewordene Termine: #RRGGBB oder ein Farbname wie lightskyblue.")
    words = cfg.get("double_extras", [])
    if not isinstance(words, list) or len(words) > 20 or not all(isinstance(w, str) and 2 <= len(w.strip()) <= 40 for w in words):
        fail("Doppeltermin bei Zusatz: höchstens 20 Wörter, je 2 bis 40 Zeichen, eines je Zeile.")
    if cfg.get("late_color", "") and not re.fullmatch(r"#[0-9A-Fa-f]{6}|[a-z]{3,20}", str(cfg["late_color"])):
        fail("Farbe für gemeldete Verspätungen: #RRGGBB oder ein Farbname wie orange.")
    url = cfg.get("privacy_url", "")
    if not isinstance(url, str) or len(url) > 200 or (url and not re.fullmatch(r"https://[^\s<>\"']+", url)):
        fail("Datenschutzhinweise: eine Adresse, die mit https:// beginnt, höchstens 200 Zeichen.")
    if not isinstance(cfg.get("followup_links", False), bool):
        fail("Nachtrag mit Absage- und Verlegungslink: ja oder nein.")
    mapping = cfg.get("visitplan_types", {})
    if not isinstance(mapping, dict) or len(mapping) > 50 or not all(
            isinstance(k, str) and isinstance(v, str) and re.fullmatch(r"[\w-]{1,40}", k) and re.fullmatch(r"[^\s:]{1,15}", v) for k, v in mapping.items()):
        fail("Terminarten für VisitPlan: je Zeile „terminart=Kürzel“, z. B. vorsorge=KV.")
    area = cfg.get("fachgebiet", "")
    if not isinstance(area, str) or len(area) > 80 or any(ord(ch) < 32 for ch in area):
        fail("Fachgebiet: höchstens 80 Zeichen Text.")
    # J114: mail templates - only editable texts, every placeholder of the default kept.
    if "mail_texts" in cfg:
        import wording
        wording.check_texts(cfg["mail_texts"])
    # J119: VisitPlan as an additional source.
    if not isinstance(cfg.get("visitplan_source", True), bool):
        fail("VisitPlan als Quelle: an oder aus.")
    links = cfg.get("visitplan_links", {})
    if not isinstance(links, dict) or len(links) > 50 or not all(
            isinstance(k, str) and re.fullmatch(r"[\w-]{1,40}", k) and isinstance(v, str) and len(v) <= 60 for k, v in links.items()):
        fail("Verknüpfung mit VisitPlan ungültig.")
    for k, v in links.items():
        if v and v not in names:
            fail(f"Verknüpfung mit VisitPlan: „{v}“ ist kein Behandler.")
    ignored = cfg.get("visitplan_ignored", [])
    if not isinstance(ignored, list) or len(ignored) > 50 or not all(isinstance(c, str) and re.fullmatch(r"\S{1,16}", c) for c in ignored):
        fail("Ausgeblendete Terminarten aus VisitPlan ungültig.")
    # J130 (2), (3): Downloads, Frist und Zeichenarten des Codes für den Versand.
    if "versand_regeln" in cfg:
        import versand
        versand.regeln_pruefen(cfg["versand_regeln"])
    highlander(cfg)
    for entry in cfg.get("forward_recipients", []):
        if not isinstance(entry, dict) or not isinstance(entry.get("address"), str) or not ADDRESS.fullmatch(entry["address"].strip()):
            fail("Weiterleiten: ungültige Adresse.")
        if not isinstance(entry.get("name", ""), str) or len(entry.get("name", "")) > 60:
            fail("Weiterleiten: Name zu lang.")
    return True


def highlander(cfg):
    """J119 (2): one appointment calendar per doctor and year. Whose a calendar is: VisitPlan's practitioner
    (calendar_owner, after merging), else the doctor it is assigned to, else the calendar's own label. A calendar
    without a year overlaps every year. Calendars with blocking notes only do not count."""
    owners = cfg.get("calendar_owner") or {}
    def owner(entry):
        label = entry["label"].strip()
        if label in owners:
            return owners[label]
        for d in cfg.get("doctors", []):
            if isinstance(d, dict) and label in [str(c).strip() for c in d.get("calendars", [])]:
                return str(d.get("name", "")).strip()
        return "Kalender " + label
    slots = [e for e in cfg.get("calendars", []) if isinstance(e, dict) and not e.get("blocks_only")]
    for i, a in enumerate(slots):
        for b in slots[i + 1:]:
            ya, yb = a.get("year"), b.get("year")
            if owner(a) == owner(b) and (ya is None or yb is None or ya == yb):
                year = ya or yb
                fail = f"{owner(a)}: zwei Terminkalender für {year if year else 'dasselbe Jahr'} – {a['path']} und {b['path']}. " \
                       "Es kann nur einen geben: einen abhaken oder beim alten Kalender das Jahr eintragen."
                raise ValueError(fail)
    for label, name in owners.items():
        for d in cfg.get("doctors", []):
            if isinstance(d, dict) and str(d.get("name", "")).strip() != name and label in [str(c).strip() for c in d.get("calendars", [])]:
                raise ValueError(f"Kürzel {label} gehört zu einem VisitPlan-Kalender von {name}, ist aber auch {d['name']} zugeordnet. Anderes Kürzel wählen.")
    return True


def clean(values):
    """Only the editable keys, with surrounding spaces removed where people type."""
    out = {key: values[key] for key in EDITABLE if key in values}
    if "mail_texts" in out:
        import wording
        out["mail_texts"] = wording.clean_texts(out["mail_texts"])
        if not out["mail_texts"]:
            del out["mail_texts"]
    if isinstance(out.get("fachgebiet"), str):
        out["fachgebiet"] = " ".join(out["fachgebiet"].split())
    if isinstance(out.get("free_titles"), list):
        out["free_titles"] = [t.strip() for t in out["free_titles"] if isinstance(t, str)]
    for entry in out.get("calendars", []) if isinstance(out.get("calendars"), list) else []:
        if isinstance(entry, dict) and isinstance(entry.get("label"), str):
            entry["label"] = entry["label"].strip()
    return out


def save(base, values, rev, who, prepare=None):
    """Validate against the base and write atomically. rev must be the revision the page loaded."""
    current = overlay()
    if rev != current.get("rev", 0):
        raise ValueError("Die Einstellungen wurden inzwischen geändert. Bitte die Seite neu laden.")
    values = clean(values)
    merged = dict(base)
    merged.update(values)
    # J119: prepare lays VisitPlan's planning data over the settings, so that the one-calendar rule sees its owners.
    validate(prepare(merged) if prepare else merged)
    before = current.get("settings", {})
    changed = sorted(k for k in EDITABLE if (k in values) and values.get(k) != before.get(k, base.get(k)))
    history = (current.get("history") or [])[-49:]
    history.append({"at": int(time.time()), "by": str(who)[:80], "keys": changed})
    data = {"rev": current.get("rev", 0) + 1, "settings": values, "history": history}
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = target.with_name(target.name + ".neu")
    fresh.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fresh.chmod(0o600)
    fresh.replace(target)
    return data["rev"], changed


def discover(dav, weeks=8):
    """Every calendar of the Nextcloud account, with colour, write right and the untouched raster titles of
    the next weeks. Read only. Raster titles are counted, never entries with names."""
    from caldav_slots import D, C, ET, tint
    import urllib.parse
    xml = (b'<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" xmlns:a="http://apple.com/ns/ical/">'
           b'<d:prop><d:resourcetype/><d:displayname/><a:calendar-color/><d:current-user-privilege-set/></d:prop></d:propfind>')
    raw, _ = dav.request("PROPFIND", dav.home, xml, {"Depth": "1", "Content-Type": "application/xml"})
    found = []
    for row in ET.fromstring(raw).findall(D + "response"):
        href = row.findtext(D + "href") or ""
        slug = urllib.parse.unquote(href.rstrip("/").rsplit("/", 1)[-1])
        prop = next((ps.find(D + "prop") for ps in row.findall(D + "propstat") if " 200 " in (ps.findtext(D + "status") or "")), None)
        if prop is None or prop.find(D + "resourcetype/" + C + "calendar") is None or not re.fullmatch(r"[\w.-]{1,100}", slug):
            continue
        rights = {el.tag for pr in prop.iter(D + "privilege") for el in pr}
        found.append({"path": slug, "name": prop.findtext(D + "displayname") or slug,
                      "color": tint(prop.findtext("{http://apple.com/ns/ical/}calendar-color")),
                      "writable": bool(rights & {D + "write", D + "write-content", D + "all"}), "rasters": {}})
    if not found:
        return found
    probe = dict(dav.cfg, calendars=[{"path": c["path"], "label": c["path"]} for c in found])
    from caldav_slots import DAV
    reader = DAV.__new__(DAV)
    reader.__dict__.update(dav.__dict__)
    reader.cfg = probe
    reader.calendars = {c["path"]: {"path": c["path"], "label": c["path"]} for c in found}
    now = int(time.time())
    by_path = {c["path"]: c for c in found}
    for step in range(0, weeks, 4):
        start = now + step * 7 * 86400
        for r in reader.agenda(start, start + 4 * 7 * 86400):
            title = r["title"].strip()
            if RASTER.fullmatch(title):
                counts = by_path[r["path"]]["rasters"]
                counts[title] = counts.get(title, 0) + 1
    return found


def check(cfg, password, days=14):
    """Try the settings against Nextcloud before they are saved: every calendar reachable, write right where John
    books, and how many free slots John would see. Returns lines for the admin; raises ValueError on a hard error."""
    from caldav_slots import DAV, D, ET
    validate(cfg)
    dav = DAV(cfg, password)
    lines = []
    for key, entry in dav.calendars.items():
        xml = b'<d:propfind xmlns:d="DAV:"><d:prop><d:current-user-privilege-set/><d:resourcetype/></d:prop></d:propfind>'
        try:
            raw, _ = dav.request("PROPFIND", dav.collection(key), xml, {"Depth": "0", "Content-Type": "application/xml"})
        except OSError:
            raise ValueError(f"Kalender {key} ist nicht erreichbar.") from None
        root = ET.fromstring(raw)
        if root.find(".//{urn:ietf:params:xml:ns:caldav}calendar") is None:
            raise ValueError(f"{key} ist kein Kalender.")
        rights = {el.tag for pr in root.iter(D + "privilege") for el in pr}
        if cfg["mode"] == "live" and not entry.get("blocks_only") and not rights & {D + "write", D + "write-content", D + "all"}:
            raise ValueError(f"Für den Kalender {key} fehlt das Schreibrecht.")
    now = int(time.time())
    slots = dav.scan(now, now + days * 86400)
    # J119: counted per calendar, not per label - two calendars with the same label showed the same sum twice.
    by_cal = {}
    for s in slots:
        by_cal[s.get("cal")] = by_cal.get(s.get("cal"), 0) + 1
    for entry in cfg["calendars"]:
        if entry.get("blocks_only"):
            lines.append(f"{entry['label']} ({entry['path']}): nur Sperrhinweise")
        else:
            lines.append(f"{entry['label']} ({entry['path']}): {by_cal.get(entry['path'], 0)} freie Plätze in {days} Tagen")
    for kind in cfg["appointment_types"].values():
        wanted = {t.strip().casefold() for t in kind["free_titles"]}
        lines.append(f"Terminart {kind['label']}: {sum(1 for s in slots if s['title'] in wanted)} freie Plätze")
    if not slots:
        lines.append("Achtung: John findet keinen einzigen freien Platz. Raster und Kalender prüfen.")
    # J142: jeder Ordner, den John beachten soll, muss erreichbar sein; dazu, was John darin findet (nur Zahlen).
    import richtlinien
    roots = richtlinien.pfade(cfg)
    for root in roots:
        body = b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>'
        try:
            dav.request("PROPFIND", richtlinien._url(dav, root), body, {"Depth": "0", "Content-Type": "application/xml"})
        except Exception:
            lines.append(f"Achtung: Wissen der Praxis – Ordner {root} ist für das Konto von John nicht erreichbar.")
    if roots:
        try:
            richtlinien.nachlesen(dav, roots, frist=0)
            st = richtlinien.status()
            lines.append(f"Wissen der Praxis: {st['seiten']} Seiten, davon {st['praxis']} Praxisseiten · "
                         f"{st['richtlinien']} Richtlinien ({st['freigegeben']} freigegeben) · "
                         f"{st['regeln']} Regeln ({st['regeln_frei']} freigegeben)")
        except Exception as e:
            lines.append(f"Wissen der Praxis: nicht gelesen ({type(e).__name__})")
    else:
        lines.append("Wissen der Praxis: aus (kein Ordner eingetragen)")
    return lines
