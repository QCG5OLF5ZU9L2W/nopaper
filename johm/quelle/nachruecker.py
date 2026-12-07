"""J48: die Nachrückliste von VisitPlan.

Es gibt nur die Listen von VisitPlan (VTODO je Behandler und Jahr, docs/kalendereintrag.md ab 0.5.21); johm hält keine
Kopie, nur Code, Adresse des Eintrags und Zustand im Journal. Jeder Fehler wird mit Ursache und Abhilfe gemeldet,
weil die MFA ihn sonst nicht beheben lassen kann. Protokolle nur mit Fehlerart, nie mit Namen oder Adressen.
"""
import datetime as dt
import json
import re
import secrets
import time
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET

D = "{DAV:}"
C = "{urn:ietf:params:xml:ns:caldav}"
API = "/ocs/v2.php/apps/visitplan/api/v1/planning?format=json"
FIELDS = ("Name", "Vorname", "Telefon", "E-Mail", "Angebot per Mail", "Angebot per SMS", "Anmerkung")
_cache = {}
# J81: entries of each list with the sync-token they were read at: (token, checked, entries).
_lists = {}


class Fehler(ValueError):
    """Eine Meldung für die MFA: was nicht geht, warum, und was zu tun ist. temporary: ein späterer Versuch kann gelingen."""
    temporary = False


def passing(text):
    error = Fehler(text)
    error.temporary = True
    return error


def call(dav, method, url, body=None, headers=None, what="Zugriff auf die Nachrückliste", on=None):
    """dav.request with a qualified message for every failure."""
    user = dav.cfg.get("username", "")
    try:
        result = dav.request(method, url, body, headers)
        # J81: what John changed in a list is read again on the next look.
        if method in ("PUT", "DELETE"):
            for key in [k for k in _lists if url.startswith(k)]:
                _lists.pop(key, None)
        return result
    except urllib.error.HTTPError as error:
        code = error.code
        text = (on or {}).get(code)
        if text:
            raise Fehler(text) from None
        if code == 401:
            raise Fehler(f"{what}: Nextcloud lehnt die Anmeldung von „{user}“ ab (401). App-Passwort des Kontos prüfen.") from None
        if code == 403:
            raise Fehler(f"{what}: Nextcloud verweigert dem Konto „{user}“ den Zugriff (403). Freigabe mit Bearbeitungsrecht prüfen.") from None
        if code == 404:
            raise Fehler(f"{what}: nicht gefunden (404).") from None
        if code == 412:
            raise Fehler(f"{what}: Der Eintrag wurde inzwischen geändert (412). Bitte in VisitPlan prüfen.") from None
        if 300 <= code < 400:
            raise Fehler(f"{what}: Nextcloud leitet um ({code}). Adresse der Nextcloud in der Kalenderkonfiguration prüfen.") from None
        if code >= 500 or code in (408, 429):
            raise passing(f"{what}: Nextcloud meldet vorübergehend Fehler {code}.") from None
        raise Fehler(f"{what}: Nextcloud meldet Fehler {code}.") from None
    except urllib.error.URLError as error:
        raise passing(f"{what}: Nextcloud nicht erreichbar ({type(error.reason).__name__}).") from None
    except (TimeoutError, OSError) as error:
        raise passing(f"{what}: Nextcloud antwortet nicht ({type(error).__name__}).") from None


def planning(dav, fresh=False):
    """VisitPlan's planning data (docs/planungsdaten.md), ten minutes cached (J81; before five)."""
    key = ("plan", dav.base, dav.cfg.get("username"))
    hit = _cache.get(key)
    if hit and not fresh and hit[0] > time.monotonic():
        return hit[1]
    what = "Planungsdaten von VisitPlan"
    raw, _ = call(dav, "GET", dav.base + API, None, {"OCS-APIRequest": "true", "Accept": "application/json"}, what,
                  {404: what + ": nicht gefunden (404). VisitPlan ist auf der Nextcloud nicht installiert, nicht aktiviert oder älter als 0.5.21.",
                   403: what + f": Nextcloud verweigert dem Konto „{dav.cfg.get('username', '')}“ den Zugriff (403). Das Konto braucht eine normale Nextcloud-Anmeldung mit App-Passwort."})
    try:
        data = json.loads(raw)["ocs"]["data"]
    except (ValueError, KeyError, TypeError):
        raise Fehler(what + ": Die Antwort ist kein gültiges JSON. Ist unter der Adresse wirklich VisitPlan erreichbar?") from None
    if not isinstance(data, dict) or data.get("version") != 1:
        raise Fehler(what + f": unbekannte Fassung {data.get('version') if isinstance(data, dict) else '?'}; johm kennt Fassung 1. johm aktualisieren.")
    if not isinstance(data.get("types"), list) or not isinstance(data.get("practitioners"), list):
        raise Fehler(what + ": Terminarten oder Behandler fehlen in der Antwort.")
    _cache[key] = (time.monotonic() + 600, data)
    # J119: the last good planning data for the settings (appointments.settings), which must not ask the network.
    LAST.update(data=data, at=time.monotonic())
    return data


LAST = {"data": None, "at": 0.0}


def last_plan(max_age=3600):
    """J119: the planning data read last, if not older than max_age seconds; None otherwise. Never asks the network."""
    if LAST["data"] is not None and time.monotonic() - LAST["at"] <= max_age:
        return LAST["data"]
    return None


def collections(dav):
    """Paths of every calendar and task list the account sees, ten minutes cached (J81; before five)."""
    key = ("home", dav.base, dav.cfg.get("username"))
    hit = _cache.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    body = b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>'
    raw, _ = call(dav, "PROPFIND", dav.home, body, {"Depth": "1", "Content-Type": "application/xml"}, "Liste der Kalender des Kontos")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise Fehler("Liste der Kalender des Kontos: ungültige Antwort der Nextcloud.") from None
    paths = {urllib.parse.unquote(e.text or "").rstrip("/") + "/" for e in root.iter(D + "href")}
    _cache[key] = (time.monotonic() + 600, paths)
    return paths


def list_url(dav, key, who):
    """The CalDAV address of a waiting list "owner/id" for this account (docs/planungsdaten.md, Kalender eines Behandlers)."""
    user = dav.cfg.get("username", "")
    if not isinstance(key, str) or key.count("/") != 1 or not re.fullmatch(r"[\w.@-]+/[\w.-]+", key):
        raise Fehler(f"Nachrückliste von {who}: unbekannte Form des Schlüssels in den Planungsdaten.")
    owner, ident = key.split("/")
    name = ident if owner == user else ident + "_shared_by_" + owner
    url = dav.home + urllib.parse.quote(name) + "/"
    if urllib.parse.unquote(urllib.parse.urlsplit(url).path) not in collections(dav):
        raise Fehler(f"Die Nachrückliste von {who} ist dem Konto „{user}“ nicht freigegeben. In Nextcloud die Aufgabenliste "
                     f"„{ident}“ von „{owner}“ mit Bearbeitungsrecht für „{user}“ teilen.")
    return url


def practitioner(plan, pid):
    return next((p for p in plan["practitioners"] if isinstance(p, dict) and p.get("id") == pid), None)


ANY = "*"


def practice_lists(dav, plan):
    """J88: the one waiting list from `waitlist` in the planning data: a key "owner/id", or year -> key. Returns
    {year or "": url}; years before the current one are left out. The old lists per practitioner and year
    (`practitioners[].waitlists`) and per year (`waitlists`) are no longer read."""
    raw = plan.get("waitlist")
    user = dav.cfg.get("username", "")
    if not raw:
        raise Fehler("VisitPlan liefert noch keine Nachrückliste `waitlist` in den Planungsdaten. VisitPlan aktualisieren, "
                     f"die Liste anlegen und für „{user}“ mit Bearbeitungsrecht freigeben.")
    if isinstance(raw, str):
        return {"": list_url(dav, raw, "der Praxis")}
    if isinstance(raw, dict):
        now = dt.date.today().year
        out = {str(y): list_url(dav, k, "der Praxis " + str(y)) for y, k in sorted(raw.items()) if str(y).isdigit() and int(y) >= now}
        if out:
            return out
    raise Fehler("Nachrückliste `waitlist` in den Planungsdaten: unbekannte Form oder kein aktuelles Jahr. johm aktualisieren oder VisitPlan prüfen.")


def list_for(dav, plan, year):
    """J88: the list a new entry goes into; with lists per year the one of its latest date."""
    lists = practice_lists(dav, plan)
    if "" in lists:
        return lists[""]
    url = lists.get(str(year))
    if not url:
        raise Fehler(f"In VisitPlan gibt es noch keine Nachrückliste für {year} (vorhanden: {', '.join(sorted(lists))}). "
                     f"Oder hier ein spätestes Datum im vorhandenen Jahr wählen.")
    return url


def who_waits_for(plan, props):
    """J88: the practitioner an entry waits for, read from the entry every time (an entry can change its practitioner)."""
    pid = get(props, "X-VISITPLAN-PRACTITIONER")
    return (practitioner(plan, pid) or {}).get("name", "") if pid else "jeder Behandler"


# ---------------------------------------------------------------- iCalendar, nur was die Liste braucht

def esc(value):
    return str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")


def unesc(value):
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)


def fold(line):
    raw = line.encode()
    if len(raw) <= 75:
        return line
    out, cur = [], b""
    for ch in line:
        b = ch.encode()
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode())
            cur = b""
        cur += b
    out.append(cur.decode())
    return "\r\n ".join(out)


def lines(raw):
    text = raw.decode() if isinstance(raw, bytes) else raw
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def todo_part(raw):
    """(before, properties of the first VTODO as [name, params, value], after). Nested parts (VALARM) stay as raw lines."""
    all_lines = lines(raw)
    try:
        a = all_lines.index("BEGIN:VTODO")
        b = all_lines.index("END:VTODO", a)
    except ValueError:
        raise Fehler("Eintrag der Nachrückliste ist keine Aufgabe (VTODO).") from None
    props = []
    depth = 0
    for line in all_lines[a + 1:b]:
        if line.startswith("BEGIN:"):
            depth += 1
        if depth or line.startswith("END:"):
            props.append([None, None, line])
            if line.startswith("END:"):
                depth -= 1
            continue
        head, _, value = line.partition(":")
        name, _, params = head.partition(";")
        props.append([name.upper(), params, value])
    return all_lines[:a + 1], props, all_lines[b:]


def get(props, name):
    return next((unesc(v) for n, _, v in props if n == name), "")


def put(props, name, value, params=""):
    """Set a property (text values escaped). None removes it."""
    rest = [p for p in props if p[0] != name]
    if value is not None:
        at = next((i for i, p in enumerate(props) if p[0] == name), len(rest))
        rest.insert(min(at, len(rest)), [name, params, value if params.startswith("VALUE=DATE") or name in ("DTSTAMP", "CREATED", "LAST-MODIFIED", "PRIORITY", "STATUS", "SEQUENCE") else esc(value)])
    props[:] = rest


def render(before, props, after):
    out = list(before)
    for name, params, value in props:
        out.append(fold(value if name is None else name + (";" + params if params else "") + ":" + value))
    out += after
    return ("\r\n".join(out) + "\r\n").encode()


def template_get(desc):
    out = {}
    for line in str(desc or "").splitlines():
        label, sep, value = line.partition(":")
        if sep and label.strip().casefold() in {f.casefold() for f in FIELDS} and label.strip() not in out:
            out[next(f for f in FIELDS if f.casefold() == label.strip().casefold())] = value.strip()
    return out


def template_set(desc, values):
    rows = str(desc or "").splitlines()
    done = set()
    for i, line in enumerate(rows):
        label = line.partition(":")[0].strip()
        hit = next((f for f in values if f.casefold() == label.casefold()), None)
        if hit and hit not in done and ":" in line:
            rows[i] = hit + ": " + values[hit]
            done.add(hit)
    rows += [f + ": " + values[f] for f in FIELDS if f in values and f not in done]
    return "\n".join(rows)


def stamp(when=None):
    return (when or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")


def new_entry(code, kind, pid, first, last, urgent, name, vorname, email, phone="", consent=None, extra=None, note=""):
    """A waiting-list entry in VisitPlan's format, with consent for offers by mail and SMS still "nein".
    note: the Anmerkung, one line (J36: "Zusatz: …")."""
    uid = "johm-" + secrets.token_hex(12)
    mail, sms = consent or ("nein", "nein")
    desc = "\n".join(f + ": " + v for f, v in zip(FIELDS, (name, vorname, phone, email, mail, sms, " ".join(str(note or "").split())[:200])))
    now = stamp()
    props = []
    for n, p, v in (("UID", "", uid), ("DTSTAMP", "", now), ("CREATED", "", now), ("SUMMARY", "", kind + ": " + " ".join(x for x in (vorname, name) if x)),
                    ("DTSTART", "VALUE=DATE", first.replace("-", "")), ("DUE", "VALUE=DATE", last.replace("-", "")),
                    ("PRIORITY", "", "1" if urgent else "5"), ("STATUS", "", "NEEDS-ACTION"), ("DESCRIPTION", "", desc),
                    ("X-VISITPLAN-KIND", "", "waiter"), ("X-VISITPLAN-TYPE", "", kind),
                    # J88: a wish for a practitioner as X-VISITPLAN-PRACTITIONER; without a wish the field is left out.
                    *((("X-VISITPLAN-PRACTITIONER", "", pid),) if pid and pid != ANY else ()),
                    ("X-VISITPLAN-BY", "", "johm"), ("X-JOHM-CODE", "", code), *(((k, "", v) for k, v in (extra or {}).items()))):
        put(props, n, v, p)
    return uid, render(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//johm//Nachrueckliste//DE", "BEGIN:VTODO"], props, ["END:VTODO", "END:VCALENDAR"])


# ---------------------------------------------------------------- Lesen und Schreiben

def create(dav, plan, code, kind, pid, first, last, urgent, name, vorname, email, phone="", consent=None, extra=None, note=""):
    """J88: write the entry into the list from `waitlist` (with lists per year: the year of its latest date). pid ""
    or "*": no wish for a practitioner. Returns its address."""
    who = "der Praxis"
    url = list_for(dav, plan, int(last[:4]))
    uid, body = new_entry(code, kind, pid, first, last, urgent, name, vorname, email, phone, consent, extra, note)
    target = url + uid + ".ics"
    call(dav, "PUT", target, body, {"Content-Type": "text/calendar; charset=utf-8", "If-None-Match": "*"}, "Eintrag in die Nachrückliste",
         {403: f"Die Nachrückliste von {who} ist dem Konto „{dav.cfg.get('username', '')}“ nur lesend freigegeben (403). In Nextcloud Bearbeitungsrecht geben.",
          415: f"Die Nachrückliste von {who} nimmt keine Aufgaben an (415). Ist sie in Nextcloud als Aufgabenliste angelegt?"})
    return target


def remove(dav, url):
    call(dav, "DELETE", url, None, None, "Eintrag aus der Nachrückliste entfernen")


def change(dav, url, fields=None, status=None, due=None, extra=None, drop=()):
    """Change an entry the way VisitPlan describes: read, change template, status or latest date, write with If-Match."""
    raw, headers = call(dav, "GET", url, None, None, "Eintrag der Nachrückliste lesen",
                        {404: "Eintrag der Nachrückliste nicht mehr vorhanden (404). In VisitPlan gelöscht?"})
    tag = headers.get("ETag", "")
    if not tag:
        raise Fehler("Eintrag der Nachrückliste: Nextcloud liefert keinen ETag. Bitte später erneut.")
    before, props, after = todo_part(raw)
    if fields:
        put(props, "DESCRIPTION", template_set(get(props, "DESCRIPTION"), fields))
    if status:
        put(props, "STATUS", status)
    if due:
        put(props, "DUE", due.replace("-", ""), "VALUE=DATE")
    for name in drop:
        put(props, name, None)
    for name, value in (extra or {}).items():
        put(props, name, value)
    put(props, "DTSTAMP", stamp())
    put(props, "LAST-MODIFIED", stamp())
    call(dav, "PUT", url, render(before, props, after), {"Content-Type": "text/calendar; charset=utf-8", "If-Match": tag}, "Eintrag der Nachrückliste ändern")
    return {"first": get(props, "DTSTART"), "due": get(props, "DUE"), "status": get(props, "STATUS")}


def entries(dav, url, max_age=0):
    """All entries of one list: [(href, properties)]. J81: read again only when the list's sync-token changed; max_age:
    seconds the last answer may be used without asking (for the display at the desk)."""
    hit = _lists.get(url)
    if hit and max_age and hit[1] > time.monotonic() - max_age:
        return list(hit[2])
    token = dav.token_of(url) if hasattr(dav, "token_of") else None
    if hit and token and hit[0] == token:
        _lists[url] = (token, time.monotonic(), hit[2])
        return list(hit[2])
    out = _entries(dav, url)
    _lists[url] = (token, time.monotonic(), out)
    return list(out)


def _entries(dav, url):
    body = (f'<c:calendar-query xmlns:d="DAV:" xmlns:c="{C[1:-1]}"><d:prop><c:calendar-data/></d:prop>'
            '<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VTODO"/></c:comp-filter></c:filter></c:calendar-query>').encode()
    raw, _ = call(dav, "REPORT", url, body, {"Depth": "1", "Content-Type": "application/xml"}, "Nachrückliste lesen")
    out = []
    for response in ET.fromstring(raw).iter(D + "response"):
        data = response.find(".//" + C + "calendar-data")
        if data is None or not data.text:
            continue
        try:
            out.append((response.findtext(D + "href", ""), todo_part(data.text)[1]))
        except Fehler:
            continue
    return out


def existing(dav, plan, email, max_age=0):
    """Open entries for this address in the waiting list (J88: only `waitlist`). Returns (hits, problems)."""
    hits, problems = [], []
    try:
        lists = practice_lists(dav, plan)
    except Fehler as error:
        return hits, [str(error)]
    for url in lists.values():
        try:
            for _, props in entries(dav, url, **({"max_age": max_age} if max_age else {})):
                if get(props, "STATUS") in ("NEEDS-ACTION", "IN-PROCESS") and template_get(get(props, "DESCRIPTION")).get("E-Mail", "").casefold() == email.casefold():
                    hits.append({"practitioner": who_waits_for(plan, props), "summary": get(props, "SUMMARY"), "from": get(props, "DTSTART"), "to": get(props, "DUE")})
        except Fehler as error:
            problems.append(str(error))
    return hits, problems
