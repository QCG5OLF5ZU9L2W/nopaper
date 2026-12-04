"""
title: Praxiskalender (Johm)
author: Praxis
version: 3.10
description: Liest den Nextcloud-Praxiskalender über Johm, trägt nach Bestätigung im Dialog Patientinnen und Patienten in freie Plätze ein und gibt Termine wieder frei.
"""
# SPDX-License-Identifier: AGPL-3.0-or-later

import asyncio
import datetime as dt
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

WEEKDAYS = ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag")
SHORT = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
# J104: above this many entries the model gets a summary per day instead of every line (the table still shows all).
FULL_LIST = 60
UNITS = r"(?:monaten|monate|monat|mon|m|wochen|woche|wo|w|tagen|tage|tag|t|d)"
# J104, J109: "30.10.2026 + 6W1T", "13.11.2026 + 3M - 4W": a date and one or more distances, each with a sign.
STEP = re.compile(r"\s*([+-])\s*((?:\d{1,3}\s*" + UNITS + r"\s*)+)")
OFFSET = re.compile(r"(.+?)((?:\s*[+-]\s*(?:\d{1,3}\s*" + UNITS + r"\s*)+)+)$")


def monday(day):
    return day - dt.timedelta(days=day.weekday())


def period(von, bis, today):
    """Turns what the user said into a first and last day. Accepts JJJJ-MM-TT, TT.MM.(JJJJ) and words such as
    heute, morgen, übermorgen, diese/nächste/übernächste Woche, in 3 Wochen, KW 50, nächsten Monat, Wochentage."""

    def one(text, end=False):
        t = str(text or "").casefold()
        for umlaut, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
            t = t.replace(umlaut, plain)
        t = re.sub(r"^(?:ab|am|an|in der|in den|im|die|der|den|zur|fuer die|fuer)\s+", "", " ".join(t.split()))
        t = re.sub(r"(woche|monat)n?\b", r"\1", t).replace("naechsten woche", "naechste woche")
        if not t:
            return None
        m = OFFSET.fullmatch(t)
        if m:
            # J104, J109: the model says what it needs, the code does the arithmetic, step by step from left to right.
            day = base_day(m[1].strip(), today)
            for sign, amounts in STEP.findall(m[2]):
                for n, unit in re.findall(r"(\d{1,3})\s*(" + UNITS[3:-1] + r")", amounts):
                    n = int(n) if sign == "+" else -int(n)
                    if unit.startswith("m"):
                        day = add_months(day, n)
                    else:
                        day += dt.timedelta(days=n * (7 if unit.startswith("w") else 1))
            return day, None
        try:
            return dt.date.fromisoformat(t), None
        except ValueError:
            pass
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", t)
        if m:
            year = int(m[3]) if m[3] else today.year
            year += 2000 if year < 100 else 0
            day = dt.date(year, int(m[2]), int(m[1]))
            if not m[3] and day < today:
                day = day.replace(year=year + 1)
            return day, None
        if t == "heute":
            return today, None
        if t == "morgen":
            return today + dt.timedelta(days=1), None
        if t == "uebermorgen":
            return today + dt.timedelta(days=2), None
        steps = {"diese woche": 0, "dieser woche": 0, "naechste woche": 1, "naechster woche": 1, "kommende woche": 1,
                 "kommenden woche": 1, "uebernaechste woche": 2, "uebernaechster woche": 2, "uebernaechsten woche": 2}
        if t in steps:
            start = monday(today) + dt.timedelta(weeks=steps[t])
            return max(start, today), start + dt.timedelta(days=6)
        m = re.fullmatch(r"in (\d{1,2}) wochen?", t)
        if m:
            start = monday(today) + dt.timedelta(weeks=int(m[1]))
            return start, start + dt.timedelta(days=6)
        m = re.fullmatch(r"(?:kw|kalenderwoche) ?(\d{1,2})(?:[ /](\d{4}))?", t)
        if m:
            year = int(m[2]) if m[2] else today.year
            start = dt.date.fromisocalendar(year, int(m[1]), 1)
            if not m[2] and start + dt.timedelta(days=6) < today:
                start = dt.date.fromisocalendar(year + 1, int(m[1]), 1)
            return start, start + dt.timedelta(days=6)
        if t in ("naechster monat", "naechsten monat", "kommender monat"):
            start = (today.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
            following = (start + dt.timedelta(days=32)).replace(day=1)
            return start, following - dt.timedelta(days=1)
        if t in ("dieser monat", "diesen monat"):
            following = (today.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
            return today, following - dt.timedelta(days=1)
        m = re.fullmatch(r"(?:(naechsten|kommenden) )?(" + "|".join(WEEKDAYS) + r")", t)
        if m:
            ahead = (WEEKDAYS.index(m[2]) - today.weekday()) % 7
            if m[1] and ahead == 0:
                ahead = 7
            day = today + dt.timedelta(days=ahead)
            return day, None
        raise ValueError(f"Zeitangabe nicht verstanden: {text}")

    first = one(von)
    if first is None:
        first = (today, None)
    last = one(bis, end=True) if str(bis or "").strip() else None
    start = first[0]
    end = (last[1] or last[0]) if last else (first[1] or start + dt.timedelta(days=6))
    if end < start:
        raise ValueError("Das Ende liegt vor dem Anfang.")
    if (end - start).days > 31:
        end = start + dt.timedelta(days=31)
    return start, end


def add_months(day, months):
    """J109: calendar months; a day the target month lacks becomes its last day."""
    total = day.month - 1 + months
    year, month = day.year + total // 12, total % 12 + 1
    last = (dt.date(year + month // 12, month % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(year, month, min(day.day, last))


def base_day(text, today):
    """J104: the date an offset counts from. Without a year the occurrence nearest to today (a last period lies behind)."""
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.?", text)
    if m:
        options = []
        for year in (today.year - 1, today.year, today.year + 1):
            try:
                options.append(dt.date(year, int(m[2]), int(m[1])))
            except ValueError:
                pass
        if not options:
            raise ValueError(f"Datum nicht verstanden: {text}")
        return min(options, key=lambda d: abs((d - today).days))
    return period(text, "", today)[0]


def computed(text):
    """J104: whether a time given to the tool is a distance from a date, so the head line can show it."""
    t = " ".join(str(text or "").casefold().split())
    return bool(OFFSET.fullmatch(t))


def kinds_line(kinds):
    """J104: the practice's appointment types with their rasters and rules from /admin, for the model to choose from."""
    parts = []
    for k in kinds or []:
        notes = [("Raster " + ", ".join(k.get("raster") or [])) if k.get("raster") else ""]
        notes.append("Akut" if k.get("akut") else "")
        notes.append(("Praxisregel: " + k["regel"]) if k.get("regel") else "")
        parts.append(str(k.get("bezeichnung", "")) + " (" + "; ".join(n for n in notes if n) + ")")
    return ("Terminarten der Praxis (art= Bezeichnung oder Raster): " + " · ".join(parts)) if parts else ""


def summary_lines(groups, free_only):
    """J104: per day, doctor and raster the number of slots with first and last time; booked entries only counted,
    never with names. Keeps a full week from filling the model's context."""
    if free_only:
        return [f"{day} · {doctor} · {raster} {len(items)} frei, {items[0]['time']}–{items[-1]['time']}"
                for (day, doctor, raster), items in groups.items()]
    count = {}
    for (day, doctor, _), items in groups.items():
        for r in items:
            c = count.setdefault((day, doctor), {"frei": 0, "belegt": 0, "ab": ""})
            c["frei" if r["free"] else "belegt"] += 1
            if r["free"] and not c["ab"]:
                c["ab"] = r["time"]
    return [f"{day} · {doctor}: {c['belegt']} belegt, {c['frei']} frei" + (f" (frei ab {c['ab']})" if c["ab"] else "")
            for (day, doctor), c in count.items()]


def one_day(text, today):
    """A single day for an entry: JJJJ-MM-TT, TT.MM.(JJ)JJ, heute, morgen, Wochentag."""
    t = " ".join(str(text or "").split())
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})", t)
    if m:
        year = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        return dt.date(year, int(m[2]), int(m[1]))
    first, last = period(t, t, today)
    if first != last:
        raise ValueError(f"Bitte einen einzelnen Tag angeben, nicht „{text}“.")
    return first


def linked(text, url):
    """J95: a Markdown link, if johm sent an address of the Nextcloud calendar; otherwise the text."""
    url = safe_url(url)
    return f"[{text}]({url})" if url else text


def safe_url(url):
    """J95: only https addresses of the calendar, nothing that breaks Markdown or HTML attributes."""
    url = str(url or "")
    return url if url.startswith("https://") and not any(ch in url for ch in ' ()[]<>"\'') else ""


def grouped(rows, free_only):
    """J95: free slots by day, doctor and raster; with booked entries one group per entry."""
    groups = {}
    for r in rows:
        key = (r["day"], r["doctor"], r["raster"]) if free_only else (r["day"], r["doctor"], id(r))
        groups.setdefault(key, []).append(r)
    return groups


def plain_lines(groups, free_only):
    if free_only:
        return [f"{day} · {doctor} · {raster} " + ", ".join(r["time"] for r in items) for (day, doctor, raster), items in groups.items()]
    return [f"{day} {r['time']} ({r['minutes']} Min) · {doctor} · {r['title'] or '(ohne Titel)'} · " + ("frei" if r["free"] else "belegt")
            for (day, doctor, _), items in groups.items() for r in items]


def day_link_of(items):
    return next((r.get("day_link") for r in items if r.get("day_link")), "")


def day_links(groups):
    """J100: one link per day to the day view in Nextcloud, for the chat text. Links from inside the table open in
    a window that inherits Open WebUI's sandbox; Nextcloud then gets no session and Firefox hangs on its login page."""
    seen = {}
    for (day, _doctor, _kind), items in groups.items():
        url = safe_url(day_link_of(items))
        if url and day not in seen:
            seen[day] = url
    return "Nextcloud öffnen: " + " · ".join(f"[{day}]({url})" for day, url in seen.items()) if seen else ""


def linked_lines(groups, free_only):
    if free_only:
        return [f"{linked(day, day_link_of(items))} · {doctor} · {raster} " + ", ".join(r["time"] for r in items)
                for (day, doctor, raster), items in groups.items()]
    return [f"{linked(day, r.get('day_link'))} {r['time']} ({r['minutes']} Min) · {doctor} · {r['title'] or '(ohne Titel)'} · "
            + ("frei" if r["free"] else "belegt") for (day, doctor, _), items in groups.items() for r in items]


def table_page(head, groups, free_only):
    """J95: an HTML table for Open WebUI's Rich UI. None without FastAPI (outside Open WebUI). J100: no links in it;
    the links to Nextcloud go into the chat text (day_links).
    J96: every row with free slots has a small form (time, name, phone). "Eintragen" sends a request to the chat
    (postMessage input:prompt:submit); the model calls termin_eintragen, which books only after the confirmation dialog."""
    try:
        from fastapi.responses import HTMLResponse
    except ImportError:
        return None
    e = html.escape

    def a(text, url):
        # J100: no links inside the sandboxed table (see day_links).
        return e(text)

    def form(day, doctor, raster, times):
        if not times:
            return ""
        date = day.split(" ", 1)[-1]
        options = "".join(f"<option>{e(t)}</option>" for t in times)
        # No <form>: Open WebUI's sandbox has no allow-forms, so a form submit is dropped before any event fires.
        return (f'<div class=f data-day="{e(date)}" data-doctor="{e(doctor)}" data-raster="{e(raster.rstrip(":"))}">'
                + (f"<select class=t>{options}</select>" if len(times) > 1 else f'<input type=hidden class=t value="{e(times[0])}">')
                + '<input class=n placeholder="Vor- und Nachname" maxlength=80>'
                  '<input class=p placeholder="Telefon (optional)" maxlength=30 inputmode=tel>'
                  '<select class=s><option value="">SMS-Erinnerung offen</option><option value=ja>SMS ja</option><option value=nein>SMS nein</option></select>'
                  '<input class=e placeholder="E-Mail (optional)" maxlength=120 inputmode=email>'
                  '<button type=button>Eintragen</button><span class=m></span></div>')
    body = []
    for (day, doctor, kind), items in groups.items():
        day_link = day_link_of(items)
        if free_only:
            times = " ".join(a(r["time"], r.get("link")) for r in items)
            body.append(f"<tr><td>{a(day, day_link)}</td><td>{e(doctor)}</td><td>{e(kind)}</td><td class=t>{times}"
                        f"{form(day, doctor, kind, [r['time'] for r in items])}</td></tr>")
        else:
            for r in items:
                body.append(f"<tr><td>{a(day, day_link)}</td><td>{e(doctor)}</td><td>{e(r['title'] or '(ohne Titel)')}</td>"
                            f"<td class=t>{a(r['time'], r.get('link'))} ({r['minutes']} Min) · {'frei' if r['free'] else 'belegt'}"
                            f"{form(day, doctor, r['raster'], [r['time']]) if r['free'] else ''}</td></tr>")
    script = (
        "<script>document.querySelectorAll('div.f').forEach(function(f){var b=f.querySelector('button');"
        "f.querySelectorAll('input').forEach(function(i){i.addEventListener('keydown',function(ev){if(ev.key==='Enter'){ev.preventDefault();b.click();}});});"
        "b.addEventListener('click',function(){"
        "var clean=function(v,re,max){return (v||'').replace(/\\s+/g,' ').trim().replace(re,'').slice(0,max)};"
        "var n=clean(f.querySelector('.n').value,/[^\\p{L}\\p{M} .'-]/gu,80),p=clean(f.querySelector('.p').value,/[^0-9+()\\/ -]/g,30),t=f.querySelector('.t').value,m=f.querySelector('.m'),s=f.querySelector('.s').value,e=clean(f.querySelector('.e').value,/[^A-Za-z0-9._%+@-]/g,120);"
        "if(n.split(' ').filter(Boolean).length<2){m.textContent=' Bitte Vor- und Nachnamen eingeben.';return;}"
        "if(p&&p.replace(/[^0-9]/g,'').length<5){m.textContent=' Die Telefonnummer ist zu kurz.';return;}"
        "if(e&&!/^[^@]+@[^@]+[.][A-Za-z]{2,}$/.test(e)){m.textContent=' Die E-Mail-Adresse stimmt nicht.';return;}"
        "var d=f.dataset,text='Trage '+n+' am '+d.day+' um '+t+' Uhr bei '+d.doctor+' im Raster '+d.raster+' ein, Telefon '+(p||'keine')+', SMS-Erinnerung '+(s||'offen')+', E-Mail '+(e||'keine')+'.';"
        "window.parent.postMessage({type:'input:prompt:submit',text:text},'*');"
        "m.textContent=' Auftrag an den Chat geschickt. Bitte im Chat bestätigen.';b.disabled=true;});});"
        # Without same-origin Open WebUI cannot measure the embed; the page reports its height, also after a message appears.
        "function h(){parent.postMessage({type:'iframe:height',height:document.documentElement.scrollHeight},'*');}"
        "addEventListener('load',h);new ResizeObserver(h).observe(document.body);h();</script>")
    page = ("<!doctype html><html><head><meta charset=utf-8><style>"
            "body{font:14px system-ui,sans-serif;margin:0;padding:4px;color:#222;background:transparent}"
            "p{margin:0 0 6px;color:#555}table{border-collapse:collapse;width:100%}td,th{padding:4px 8px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}"
            "td.t a{display:inline-block;margin:0 6px 2px 0}a{color:#0b5cad}"
            "div.f{margin:4px 0 0;display:flex;flex-wrap:wrap;gap:4px;align-items:center}div.f input,div.f select,div.f button{font:inherit;padding:2px 6px}"
            "div.f input.n{min-width:12em}div.f input.p{width:9em}div.f input.e{width:13em}.m{color:#555}"
            "@media (prefers-color-scheme:dark){body{color:#ddd}td,th{border-color:#444}a{color:#7ab7ff}p,.m{color:#aaa}}"
            f"</style></head><body><p>{e(head)} Links zu Nextcloud stehen unter der Tabelle im Chat. "
            "Eintragen: Uhrzeit wählen, Name angeben, Telefon, SMS-Erinnerung und E-Mail nach Möglichkeit, „Eintragen“; John bucht nach der Bestätigung im Chat.</p><table>"
            + ("<tr><th>Tag</th><th>Behandler</th><th>Raster</th><th>Uhrzeiten</th></tr>" if free_only else
               "<tr><th>Tag</th><th>Behandler</th><th>Eintrag</th><th>Uhrzeit</th></tr>")
            + "".join(body) + "</table>" + script + "</body></html>")
    return HTMLResponse(content=page, headers={"Content-Disposition": "inline"})


def clock(text):
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*(?:uhr)?\s*", str(text or "").casefold())
    if not m or int(m[1]) > 23 or int(m[2] or 0) > 59:
        raise ValueError(f"Uhrzeit nicht verstanden: {text}")
    return f"{int(m[1]):02d}:{int(m[2] or 0):02d}"


class Tools:
    class Valves(BaseModel):
        johm_url: str = Field(
            default="http://127.0.0.1:3301",
            description="Adresse des Johm-Mailarbeitsplatzes auf diesem Rechner.",
        )
        johm_key: str = Field(
            default="",
            description="Inhalt der Datei /etc/nopaper-mail/chat-tool.key.",
        )
        zeitzone: str = Field(default="Europe/Berlin", description="Zeitzone der Praxis.")
        tabelle: bool = Field(
            default=True,
            description="J95: Plätze als Tabelle mit Links direkt im Chat anzeigen (Rich UI). Aus: nur Text mit Links, den das Modell wiedergibt.",
        )

    def __init__(self):
        self.valves = self.Valves()

    async def praxiskalender(
        self,
        von: str = "",
        bis: str = "",
        arzt: str = "",
        art: str = "",
        nur_frei: bool = True,
        __user__: dict = None,
    ) -> str:
        """
        Liest den Terminkalender der Praxis aus Nextcloud. Für jede Frage nach freien oder belegten Praxisterminen
        dieses Werkzeug verwenden und keinen anderen Kalender. Zeitangaben so übergeben, wie sie gesagt wurden,
        das Werkzeug rechnet sie selbst in Daten um, auch Abstände zu einem Datum. Die Antwort nennt die Terminarten
        der Praxis mit ihren Regeln; welche Art und welcher Zeitraum zur Frage passen, entscheidest du.
        :param von: Beginn: so wie gesagt, z. B. "übernächste Woche", "nächste Woche", "KW 3", "morgen", "Montag", "15.01." oder JJJJ-MM-TT; oder ein Abstand zu einem Datum, z. B. "30.10.2026 + 6W1T" (6 Wochen und 1 Tag danach), "13.11.2026 + 3M - 4W" (3 Monate danach, dann 4 Wochen zurück), "+ 43 Tage", "- 2W". Leer bedeutet ab heute.
        :param bis: Ende, nur wenn nötig, sonst leer lassen; auch als Abstand, z. B. "30.10.2026 + 8W" oder "13.11.2026 + 3M". Eine Woche als Beginn umfasst schon die ganze Woche.
        :param arzt: Name der Ärztin oder des Arztes, z. B. "Dr. Beispiel" oder nur der Nachname. Leer für alle.
        :param art: Terminart (Bezeichnung aus der Antwort des Werkzeugs) oder Terminraster, wie es im Kalendertitel vor dem Doppelpunkt steht. Leer lassen für alle Arten.
        :param nur_frei: true zeigt nur freie Plätze. false zeigt auch belegte Termine mit ihren Einträgen.
        """
        if not self.valves.johm_key:
            return "Das Kalender-Werkzeug ist nicht eingerichtet: In den Einstellungen des Werkzeugs fehlt der Schlüssel."
        today = dt.datetime.now(ZoneInfo(self.valves.zeitzone)).date()
        try:
            first, last = period(von, bis, today)
        except ValueError as error:
            return f"{error} Bitte ein Datum (TT.MM.JJJJ) oder z. B. „nächste Woche“ angeben."
        user = __user__ or {}
        query = urllib.parse.urlencode({"von": first.isoformat(), "bis": last.isoformat(), "arzt": arzt, "art": art,
                                        "frei": "1" if nur_frei else "0"})
        request = urllib.request.Request(
            self.valves.johm_url.rstrip("/") + "/intern/kalender?" + query,
            headers={
                "X-Johm-Key": self.valves.johm_key,
                "X-Johm-User-Id": str(user.get("id", "")),
                "X-Johm-User-Email": str(user.get("email", "")),
                "X-Johm-User-Role": str(user.get("role", "")),
            },
        )

        def fetch():
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=60) as response:
                return json.load(response)

        try:
            result = await asyncio.to_thread(fetch)
        except urllib.error.HTTPError as error:
            detail = error.read(300).decode("utf-8", "replace")
            return f"Der Praxiskalender konnte nicht gelesen werden ({error.code}): {detail} Es liegt keine Auskunft über Termine vor."
        except (OSError, ValueError):
            return ("Der Praxiskalender ist nicht erreichbar. Es liegt keine Auskunft über Termine vor. "
                    "Läuft Open WebUI in Docker, erreicht es Johm unter 127.0.0.1 nicht.")
        span = f"{SHORT[first.weekday()]} {first:%d.%m.%Y} bis {SHORT[last.weekday()]} {last:%d.%m.%Y}"
        who = ", ".join(result.get("doctors") or []) if arzt else "alle Ärztinnen und Ärzte"
        origin = ", ".join(f"{name} „{value}“" for name, value in (("von", von), ("bis", bis)) if computed(value))
        head = (f"Heute ist {result.get('today', today.strftime('%d.%m.%Y'))}. Praxiskalender {span}"
                + (f" (berechnet aus {origin})" if origin else "") + f" · {who} · "
                + ("nur freie Plätze" if nur_frei else "freie und belegte Einträge") + (f" · Art {art}" if art else ""))
        kinds = kinds_line(result.get("arten"))
        answer = ("\nBeantworte alle Teile der Frage, auch fachliche; antworte nie leer."
                  " Passt Terminart oder Zeitraum nicht zur Frage, rufe das Werkzeug mit passender Art und passendem Zeitraum erneut auf.")
        rows = result.get("rows") or []
        if not rows:
            return head + ": keine passenden Einträge." + (f"\n{kinds}" if kinds else "") + answer
        note = " Die Liste ist gekürzt, bitte den Zeitraum verkleinern." if result.get("truncated") else ""
        groups = grouped(rows, nur_frei)
        short = len(rows) > FULL_LIST
        lines = summary_lines(groups, nur_frei) if short else None
        about = (f"\nZusammenfassung je Tag (mehr als {FULL_LIST} Einträge); einzelne Uhrzeiten zeigt die Tabelle,"
                 " oder das Werkzeug mit kürzerem Zeitraum erneut aufrufen.") if short else ""
        if self.valves.tabelle:
            page = table_page(f"{head}, {result['count']} Einträge.{note}", groups, nur_frei)
            if page is not None:
                # J95: Open WebUI shows the table itself; the model gets the plain list to answer from.
                # J100: the links to Nextcloud go into the chat text, outside the sandboxed table.
                # J104: a summary above FULL_LIST entries, so the chat does not overflow the model's context.
                links = day_links(groups)
                return page, (f"{head}, {result['count']} Einträge.{note}" + (f"\n{kinds}" if kinds else "") + about + "\n"
                              + "\n".join(lines or plain_lines(groups, nur_frei))
                              + "\nDiese Einträge stehen dem Nutzer schon als Tabelle im Chat. Die Plätze nicht noch einmal"
                                " auflisten und keine eigene Tabelle bauen."
                                " Eintragen geht über das Formular in der Tabelle; reservieren und Angebote per Mail nur im Mailarbeitsplatz."
                              + answer
                              + (f"\nBeginne die Antwort mit genau dieser Zeile, unverändert mit allen Links:\n{links}" if links else ""))
        if short:
            links = day_links(groups)
            return (f"{head}, {result['count']} Einträge.{note}" + (f"\n{kinds}" if kinds else "") + about + "\n"
                    + "\n".join(lines) + (f"\n{links}" if links else "")
                    + "\nDie Zusammenfassung wiedergeben, keine Uhrzeiten erfinden; für einzelne Uhrzeiten den Zeitraum verkleinern."
                    + answer)
        return (f"{head}, {result['count']} Einträge.{note}" + (f"\n{kinds}" if kinds else "") + "\n" + "\n".join(linked_lines(groups, nur_frei))
                + "\nDie Einträge so wiedergeben, keine erfinden. Jedes Datum ist ein Link auf den Tag in Nextcloud:"
                  " die Zeilen mit allen Links unverändert übernehmen, keine Zeiten zu Spannen zusammenfassen."
                  " Reservieren und buchen geht nur im Mailarbeitsplatz; eintragen geht auch direkt in Nextcloud."
                + answer)

    async def termin_eintragen(
        self,
        name: str,
        datum: str,
        uhrzeit: str,
        arzt: str = "",
        art: str = "",
        telefon: str = "",
        sms: str = "",
        email: str = "",
        __user__: dict = None,
        __event_call__=None,
    ) -> str:
        """
        Trägt eine Patientin oder einen Patienten in einen freien Platz des Praxiskalenders ein. Nur verwenden, wenn
        ausdrücklich ein Eintrag gewünscht ist. Vor dem Schreiben erscheint ein Bestätigungsdialog; ohne Bestätigung
        wird nichts eingetragen. Werte so übergeben, wie sie gesagt wurden.
        :param name: Vor- und Nachname der Patientin oder des Patienten.
        :param datum: Tag wie gesagt, z. B. "14.01.2027", "14.01.27", "morgen", "Montag".
        :param uhrzeit: Uhrzeit wie gesagt, z. B. "13:00" oder "13 Uhr".
        :param arzt: Name der Ärztin oder des Arztes, falls genannt.
        :param art: Terminraster, falls genannt (Titel vor dem Doppelpunkt). Sonst leer.
        :param telefon: Telefonnummer, falls genannt; "keine", wenn ausdrücklich keine angegeben wird. Sonst leer.
        :param sms: "ja" oder "nein", wenn eine SMS-Erinnerung gewünscht oder abgelehnt wurde; "offen", wenn ausdrücklich offen. Sonst leer.
        :param email: E-Mail-Adresse, falls genannt; "keine", wenn ausdrücklich keine angegeben wird. Sonst leer.
        """
        if not self.valves.johm_key:
            return "Das Kalender-Werkzeug ist nicht eingerichtet: In den Einstellungen des Werkzeugs fehlt der Schlüssel."
        if __event_call__ is None:
            return "Eintragen ist hier nicht möglich, weil keine Bestätigung angezeigt werden kann. Bitte im Kalender eintragen."
        today = dt.datetime.now(ZoneInfo(self.valves.zeitzone)).date()
        try:
            day = one_day(datum, today)
            at = clock(uhrzeit)
        except ValueError as error:
            return f"{error} Bitte Datum und Uhrzeit genauer angeben."
        # J97: what John asks for in his own bookings is asked here too, in Open WebUI, before anything is checked or written.
        # J99: none of it is required. Every dialog may stay empty, and "keine"/"offen" in the order (the table sends
        # these) counts as answered, so no dialog follows a table entry.
        none = {"keine", "kein", "keine angabe", "ohne", "-", "–", "unbekannt", "nachreichen", "bitte nachreichen", "offen"}
        told = lambda v: str(v or "").strip().casefold() in none
        phone_told, email_told = told(telefon), told(email)
        sms_told = str(sms or "").strip().casefold() in {"offen", "keine angabe", "-", "–", "unbekannt"}
        telefon = "" if phone_told else str(telefon or "").strip()
        email = "" if email_told else str(email or "").strip()
        async def ask(title, message, placeholder):
            answer = await __event_call__({"type": "input", "data": {"title": title, "message": message, "placeholder": placeholder}})
            return answer.strip() if isinstance(answer, str) else None
        if not telefon and not phone_told:
            telefon = await ask("Telefonnummer", f"Telefonnummer von {name} (für Rückfragen und die SMS-Erinnerung). Leer lassen, wenn sie nachgereicht wird.", "z. B. 0151 2345678")
            if telefon is None:
                return "Nichts eingetragen: Abfrage abgebrochen."
        sms = {"ja": "ja", "j": "ja", "yes": "ja", "nein": "nein", "n": "nein", "no": "nein", "keine": "nein", "kein": "nein"}.get(str(sms or "").strip().casefold(), "")
        if not sms and not sms_told:
            answer = await ask("SMS-Erinnerung", f"Möchte {name} eine SMS-Erinnerung? „ja“ oder „nein“, leer lassen = offen.", "ja oder nein")
            if answer is None:
                return "Nichts eingetragen: Abfrage abgebrochen."
            sms = {"ja": "ja", "j": "ja", "nein": "nein", "n": "nein"}.get(answer.casefold(), "")
        if not email and not email_told:
            email = await ask("E-Mail", f"E-Mail-Adresse von {name}, falls bekannt. Sonst leer lassen.", "name@example.org")
            if email is None:
                return "Nichts eingetragen: Abfrage abgebrochen."
        user = __user__ or {}
        body = {"name": name, "datum": day.isoformat(), "uhrzeit": at, "arzt": arzt, "art": art, "telefon": telefon, "sms": sms, "email": email}

        def post(data):
            request = urllib.request.Request(
                self.valves.johm_url.rstrip("/") + "/intern/kalender/eintragen",
                data=json.dumps(data).encode(),
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "X-Johm-Key": self.valves.johm_key,
                    "X-Johm-User-Id": str(user.get("id", "")),
                    "X-Johm-User-Email": str(user.get("email", "")),
                    "X-Johm-User-Role": str(user.get("role", "")),
                },
            )
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=60) as response:
                return json.load(response)

        async def call(data):
            try:
                return await asyncio.to_thread(post, data), None
            except urllib.error.HTTPError as error:
                return None, error.read(400).decode("utf-8", "replace")
            except (OSError, ValueError):
                return None, "Der Praxiskalender ist nicht erreichbar."

        found, problem = await call(dict(body, schritt="pruefen"))
        if problem:
            return f"Nicht eingetragen: {problem}"
        if found["status"] == "mehrdeutig":
            return found["text"] + "\n" + "\n".join(found["optionen"]) + "\nNichts eingetragen."
        if found["status"] == "belegt":
            alternatives = ", ".join(found.get("frei_am_tag") or []) or "keine"
            return found["text"] + f" Freie Plätze an diesem Tag: {alternatives}. Nichts eingetragen."
        if found["status"] != "frei":
            return "Unerwartete Antwort des Praxiskalenders. Nichts eingetragen."
        details = [found["text"], f"Eintrag: {found['titel']}"]
        if telefon:
            details.append(f"Telefon: {telefon}")
        if sms:
            details.append(f"SMS-Erinnerung: {sms}")
        if email:
            details.append(f"E-Mail: {email}")
        confirmed = await __event_call__({
            "type": "confirmation",
            "data": {"title": "Termin eintragen?", "message": "\n".join(details)},
        })
        if confirmed is not True:
            return "Abgebrochen. Es wurde nichts eingetragen."
        done, problem = await call(dict(body, schritt="eintragen", id=found["id"]))
        if problem:
            return f"Nicht eingetragen: {problem}"
        return "Eingetragen: " + done["text"] + ". Der Eintrag steht im Nextcloud-Kalender."

    async def termin_entfernen(
        self,
        name: str,
        datum: str,
        uhrzeit: str = "",
        arzt: str = "",
        __user__: dict = None,
        __event_call__=None,
    ) -> str:
        """
        Entfernt einen eingetragenen Termin aus dem Praxiskalender und macht den Platz wieder frei (Absage, Storno,
        austragen, löschen). Vor dem Schreiben erscheint ein Bestätigungsdialog; ohne Bestätigung wird nichts geändert.
        Die Patientin oder der Patient wird nicht benachrichtigt.
        :param name: Vor- und Nachname, wie im Termin eingetragen.
        :param datum: Tag wie gesagt, z. B. "01.07.27" oder "morgen".
        :param uhrzeit: Uhrzeit, falls genannt, z. B. "10:00". Sonst leer.
        :param arzt: Name der Ärztin oder des Arztes, falls genannt.
        """
        if not self.valves.johm_key:
            return "Das Kalender-Werkzeug ist nicht eingerichtet: In den Einstellungen des Werkzeugs fehlt der Schlüssel."
        if __event_call__ is None:
            return "Entfernen ist hier nicht möglich, weil keine Bestätigung angezeigt werden kann. Bitte im Kalender ändern."
        today = dt.datetime.now(ZoneInfo(self.valves.zeitzone)).date()
        try:
            day = one_day(datum, today)
            at = clock(uhrzeit) if str(uhrzeit or "").strip() else ""
        except ValueError as error:
            return f"{error} Bitte Datum und Uhrzeit genauer angeben."
        user = __user__ or {}
        body = {"name": name, "datum": day.isoformat(), "uhrzeit": at, "arzt": arzt}

        def post(data):
            request = urllib.request.Request(
                self.valves.johm_url.rstrip("/") + "/intern/kalender/entfernen",
                data=json.dumps(data).encode(),
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "X-Johm-Key": self.valves.johm_key,
                    "X-Johm-User-Id": str(user.get("id", "")),
                    "X-Johm-User-Email": str(user.get("email", "")),
                    "X-Johm-User-Role": str(user.get("role", "")),
                },
            )
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=60) as response:
                return json.load(response)

        async def call(data):
            try:
                return await asyncio.to_thread(post, data), None
            except urllib.error.HTTPError as error:
                return None, error.read(400).decode("utf-8", "replace")
            except (OSError, ValueError):
                return None, "Der Praxiskalender ist nicht erreichbar."

        found, problem = await call(dict(body, schritt="pruefen"))
        if problem:
            return f"Nichts geändert: {problem}"
        if found["status"] == "mehrdeutig":
            return found["text"] + "\n" + "\n".join(found["optionen"]) + "\nNichts geändert."
        if found["status"] != "gefunden":
            return found.get("text", "Kein passender Termin gefunden.") + " Nichts geändert."
        confirmed = await __event_call__({
            "type": "confirmation",
            "data": {"title": "Termin entfernen?",
                     "message": found["text"] + f"\nDer Platz wird wieder frei ({found['raster']}). Die Patientin oder der Patient wird nicht benachrichtigt."},
        })
        if confirmed is not True:
            return "Abgebrochen. Es wurde nichts geändert."
        done, problem = await call(dict(body, schritt="entfernen", id=found["id"]))
        if problem:
            return f"Nichts geändert: {problem}"
        return "Entfernt: " + done["text"] + ". Der Platz ist im Nextcloud-Kalender wieder frei."
