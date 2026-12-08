# SPDX-License-Identifier: AGPL-3.0-or-later
"""J133: die Kartei einer Person aus dem Spiegel für den Chat mit John – nur im Arbeitsspeicher der Sitzung.

johm liest die Tabelle `kartei` des Spiegels (nächtlicher Export, J133 (1)) immer nur für genau eine Person (J133 (3))
und hält sie in der Sitzung der Archiv-Seite (J127 (22)–(27)). Für John wird daraus ein Textblock: die Diagnosen
zusammengefasst (je Diagnose einmal mit erstem und letztem Datum), danach alle übrigen Einträge in zeitlicher Folge mit
Beleg [K<n>]. Passt der Block nicht in den Platz, werden erst die Arten aus `kartei_knapp` je Quartal zusammengefasst,
dann fallen die ältesten Einträge weg (J133 (5)). Protokoll nur Zahlen (J133 (10))."""
import datetime as dt
import re
import time

import archiv
import stamm

SQL = ("SELECT eintrag, datum, art, art_text, arzt, text, stand FROM kartei "
       "WHERE patid_ext = %s ORDER BY datum, eintrag")
ALT_TAGE = 2            # (8): älter als zwei Tage = Hinweis
KNAPP_ZEICHEN = 400     # je Quartal und Art in der knappen Form
MELDUNG = {
    "SPIEGEL_FEHLT": "Spiegel nicht eingerichtet – John sieht nur die Dokumente.",
    "NICHT_ERREICHBAR": "Kartei nicht erreichbar – John sieht nur die Dokumente.",
    "TABELLE_FEHLT": "Die Kartei ist im Spiegel noch nicht eingerichtet – John sieht nur die Dokumente.",
    "KEIN_RECHT": "Kein Leserecht auf die Kartei im Spiegel – John sieht nur die Dokumente.",
    "FEHLER": "Kartei nicht lesbar – John sieht nur die Dokumente.",
    "AUS": "",
}


def einstellung():
    """Abschnitt `archiv`: `kartei` (Vorgabe an), `kartei_diagnosen` (Arten der Diagnosen; Vorgabe: Klartext enthält
    „Diagnos“), `kartei_knapp` (Arten, die bei Platzmangel zuerst zusammengefasst werden)."""
    try:
        cfg = archiv.appointments.settings().get("archiv") or {}
    except Exception:
        cfg = {}

    def liste(name):
        wert = cfg.get(name)
        return tuple(str(x).strip() for x in wert if str(x).strip()) if isinstance(wert, (list, tuple)) else ()
    bereiche = []
    for b in cfg.get("kartei_bereiche") or []:          # J135 (3): [{"name": …, "arten": […]}, …] in dieser Reihenfolge
        if isinstance(b, dict) and str(b.get("name") or "").strip():
            bereiche.append({"name": str(b["name"]).strip()[:60],
                             "arten": tuple(str(x).strip() for x in (b.get("arten") or []) if str(x).strip())})
    return {"an": cfg.get("kartei", True) is not False, "diagnosen": liste("kartei_diagnosen"),
            "knapp": liste("kartei_knapp"), "bereiche": bereiche, "archiv": liste("kartei_archiv")}


def _text(wert):
    if wert is None:
        return ""
    if isinstance(wert, (bytes, bytearray)):
        wert = bytes(wert).decode("utf-8", "replace")
    return str(wert).replace("\r\n", "\n").replace("\r", "\n").strip()


def laden(pid, verbinden=None):
    """{"eintraege": [...], "stand": datetime|None, "fehlt": Code|""} – nur für diese eine Person (J133 (3))."""
    beginn = time.monotonic()
    leer = {"eintraege": [], "stand": None, "fehlt": ""}
    if not archiv.PID.match(str(pid)):
        raise archiv.Fehler(400, "Person ungültig.", "PERSON_UNGUELTIG")
    if not einstellung()["an"]:
        return {**leer, "fehlt": "AUS"}
    cfg = stamm.settings()
    if not cfg:
        return {**leer, "fehlt": "SPIEGEL_FEHLT"}
    try:
        conn = (verbinden or stamm.connect)(cfg)
    except Exception as e:
        protokoll("kartei", code=type(e).__name__, beginn=beginn)
        return {**leer, "fehlt": "NICHT_ERREICHBAR"}
    try:
        with conn.cursor() as q:
            q.execute(SQL, (str(pid),))
            zeilen = q.fetchall()
    except Exception as e:
        nr = (getattr(e, "args", None) or [None])[0]
        code = {1146: "TABELLE_FEHLT", 1142: "KEIN_RECHT", 1143: "KEIN_RECHT"}.get(nr, "FEHLER")
        protokoll("kartei", code=code if code != "FEHLER" else type(e).__name__, beginn=beginn)
        return {**leer, "fehlt": code}
    finally:
        try:
            conn.close()
        except Exception:
            pass
    eintraege, stand = [], None
    for i, (eintrag, datum, art, art_text, arzt, text, st) in enumerate(zeilen, 1):
        eintraege.append({"k": i, "eintrag": eintrag, "datum": datum, "art": _text(art), "art_text": _text(art_text),
                          "arzt": _text(arzt), "text": _text(text)})
        if isinstance(st, dt.datetime) and (stand is None or st > stand):
            stand = st
    protokoll("kartei", len(eintraege), sum(len(e["text"]) for e in eintraege), beginn)
    return {"eintraege": eintraege, "stand": stand, "fehlt": ""}


def groesse(kartei):
    return sum(len(e["text"]) + 64 for e in (kartei or {}).get("eintraege") or [])


def tag(d):
    if isinstance(d, dt.datetime):
        d = d.date()
    return f"{d:%d.%m.%Y}" if isinstance(d, dt.date) else "ohne Datum"


def monat(d):
    if isinstance(d, dt.datetime):
        d = d.date()
    return f"{d:%m.%Y}" if isinstance(d, dt.date) else "?"


def art_name(e):
    a, t = e.get("art") or "", e.get("art_text") or ""
    return f"{t} ({a})" if t and a and t != a else (t or a or "ohne Art")


def titel(e):
    """Kurzangabe für die Seite: Datum und Art (J133 (7))."""
    return f"{tag(e.get('datum'))} · {art_name(e)}"


def ist_diagnose(e, arten=()):
    if arten:
        return (e.get("art") or "") in arten
    return bool(re.search(r"diagnos", e.get("art_text") or "", re.I))


# J138 (4): Diagnosen, wie das Praxisverwaltungssystem sie speichert („Z25.1G{Notwendigkeit …},“), lesbar zeigen:
# „Z25.1 G Notwendigkeit …“; mehrere in einem Eintrag mit „; “ getrennt. Anderer Text bleibt, wie er ist.
_DG = re.compile(r"([A-Z][0-9]{2}(?:\.[0-9]{1,2})?[-!+]?)\s*([GVAZ])?\s*\{([^{}]*)\}\s*,?")


def lesbar(text):
    if "{" not in (text or ""):
        return text or ""
    neu = _DG.sub(lambda m: " ".join(x for x in (m.group(1), m.group(2), " ".join(m.group(3).split())) if x) + "; ", text)
    return neu.strip().rstrip(";, ").strip()


def diagnosen(eintraege):
    """Je Diagnose (eine Zeile des Textes) einmal: erstes und letztes Datum, Anzahl, Beleg des jüngsten Eintrags."""
    out = {}
    for e in eintraege:
        for zeile in e["text"].split("\n"):
            text = lesbar(" ".join(zeile.split()))
            if not text:
                continue
            schluessel = text.casefold()
            d = out.get(schluessel)
            if d is None:
                out[schluessel] = {"text": text, "erst": e["datum"], "zuletzt": e["datum"], "anzahl": 1, "k": e["k"]}
            else:
                d["anzahl"] += 1
                d["zuletzt"], d["k"], d["text"] = e["datum"], e["k"], text
    return sorted(out.values(), key=lambda d: (_ordnung(d["zuletzt"]), d["k"]), reverse=True)


def _ordnung(d):
    if isinstance(d, dt.datetime):
        return d
    if isinstance(d, dt.date):
        return dt.datetime(d.year, d.month, d.day)
    return dt.datetime.min


def diagnose_zeile(d):
    zeit = monat(d["erst"]) if monat(d["erst"]) == monat(d["zuletzt"]) else f"{monat(d['erst'])}–{monat(d['zuletzt'])}"
    return f"- {d['text']} · {zeit}" + (f" ({d['anzahl']}×)" if d["anzahl"] > 1 else "") + f" [K{d['k']}]"


def eintrag_zeile(e):
    kopf = f"[K{e['k']}] {tag(e['datum'])} · {art_name(e)}" + (f" · {e['arzt']}" if e.get("arzt") else "")
    text = " / ".join(z.strip() for z in e["text"].split("\n") if z.strip())
    return f"{kopf}: {text}" if text else kopf


def _quartal(d):
    if isinstance(d, (dt.date, dt.datetime)):
        return f"Q{(d.month - 1) // 3 + 1}/{d.year}"
    return "ohne Datum"


def knapp_zeilen(eintraege):
    """Arten aus `kartei_knapp` je Quartal und Art in einer Zeile, gekürzt; Beleg des jüngsten Eintrags."""
    gruppen = {}
    for e in eintraege:
        gruppen.setdefault((_quartal(e["datum"]), art_name(e)), []).append(e)
    out = []
    for (q, art), es in gruppen.items():
        texte = "; ".join(" ".join(e["text"].split()) for e in es if e["text"].strip())
        if len(texte) > KNAPP_ZEICHEN:
            texte = texte[:KNAPP_ZEICHEN - 1] + "…"
        letzter = es[-1]
        out.append((_ordnung(letzter["datum"]), letzter["k"],
                    f"[K{letzter['k']}] {q} · {art} ({len(es)}×, zusammengefasst)" + (f": {texte}" if texte else "")))
    return out


def kontext(kartei, budget, diagnose_arten=(), knapp=()):
    """(Textblock, Info) für John. Info: eintraege, gezeigt, knapp (bool), ab (ältestes gezeigtes Datum, falls gekürzt)."""
    alle = (kartei or {}).get("eintraege") or []
    info = {"eintraege": len(alle), "gezeigt": 0, "knapp": False, "ab": None}
    if not alle:
        return "", info
    dg = [e for e in alle if ist_diagnose(e, diagnose_arten)]
    rest = [e for e in alle if not ist_diagnose(e, diagnose_arten)]
    dg_zeilen = [diagnose_zeile(d) for d in diagnosen(dg)]
    zeilen = [(_ordnung(e["datum"]), e["k"], eintrag_zeile(e)) for e in rest]

    def laenge(z, d):
        return sum(len(x[2]) + 1 for x in z) + sum(len(x) + 1 for x in d) + 200
    if laenge(zeilen, dg_zeilen) > budget and knapp:
        voll = [e for e in rest if e.get("art") not in knapp]
        zeilen = sorted([(_ordnung(e["datum"]), e["k"], eintrag_zeile(e)) for e in voll]
                        + knapp_zeilen([e for e in rest if e.get("art") in knapp]))
        info["knapp"] = True
    while zeilen and laenge(zeilen, dg_zeilen) > budget:      # die ältesten Einträge zuerst (J133 (5))
        zeilen.pop(0)
        info["ab"] = zeilen[0][0] if zeilen else None
    while dg_zeilen and laenge(zeilen, dg_zeilen) > budget:   # zuletzt die am längsten zurückliegenden Diagnosen
        dg_zeilen.pop()
        info["ab"] = info["ab"] or dt.datetime.max
    info["gezeigt"] = len(zeilen)
    teile = []
    if dg_zeilen:
        teile.append("DIAGNOSEN (je Diagnose einmal; Zeitraum der Einträge, Anzahl):\n" + "\n".join(dg_zeilen))
    if zeilen:
        teile.append("EINTRÄGE (älteste zuerst):\n" + "\n".join(z[2] for z in zeilen))
    return "\n\n".join(teile), info


def stand_text(kartei):
    st = (kartei or {}).get("stand")
    return f"{st:%d.%m.%Y %H:%M}" if isinstance(st, dt.datetime) else ""


def ist_alt(kartei, jetzt=None):
    st = (kartei or {}).get("stand")
    if not isinstance(st, dt.datetime):
        return False
    return (jetzt or dt.datetime.now()) - st > dt.timedelta(days=ALT_TAGE)


def hinweis(kartei, info=None, jetzt=None):
    """Ein Satz für die Seite, falls die Kartei fehlt, alt oder gekürzt ist; sonst leer."""
    kartei = kartei or {}
    if kartei.get("fehlt"):
        return MELDUNG.get(kartei["fehlt"], MELDUNG["FEHLER"])
    teile = []
    if ist_alt(kartei, jetzt):
        teile.append(f"Kartei-Stand {stand_text(kartei)} ist älter als {ALT_TAGE} Tage.")
    if info and info.get("ab"):
        teile.append("Die Kartei ist zu groß: ältere Einträge "
                     + (f"vor dem {tag(info['ab'])} " if info["ab"] != dt.datetime.max else "")
                     + "fehlen John bei dieser Frage.")
    elif info and info.get("knapp"):
        teile.append("Die Kartei ist groß: Verwaltungseinträge sind für John je Quartal zusammengefasst.")
    return " ".join(teile)


def seite(kartei, jetzt=None):
    """Für die Seite beim Öffnen des Chats: Stand, Anzahl, Hinweis und die Kurzangaben der Belege K<n>."""
    kartei = kartei or {}
    es = kartei.get("eintraege") or []
    return {"stand": stand_text(kartei), "alt": ist_alt(kartei, jetzt), "anzahl": len(es),
            "fehlt": MELDUNG.get(kartei.get("fehlt") or "", "") if kartei.get("fehlt") else "",
            "titel": {str(e["k"]): titel(e) for e in es}}


def eintrag(kartei, k):
    for e in (kartei or {}).get("eintraege") or []:
        if e["k"] == k:
            return {"k": k, "datum": tag(e["datum"]), "art": art_name(e), "arzt": e.get("arzt") or "", "text": e["text"]}
    return None


def protokoll(aktion, anzahl="-", zeichen="-", beginn=None, code=""):
    ms = int((time.monotonic() - beginn) * 1000) if beginn else 0
    print(f"Archiv-Chat: {aktion} {anzahl} · {zeichen} Z · {ms} ms" + (f" · {code}" if code else ""), flush=True)


# ---------------------------------------------------------------- J135: Ansicht „Akte“ für die MFA

SONSTIGES = "Sonstiges"
DIAGNOSEN = "Diagnosen"


def _iso(d):
    if isinstance(d, dt.datetime):
        d = d.date()
    return d.isoformat() if isinstance(d, dt.date) else ""


def akte(kartei, wahl=None):
    """Kartei für die Seite (J135): Einträge mit Bereich, Diagnosen zusammengefasst, Reihenfolge der Bereiche.
    Bereiche aus `kartei_bereiche`; ohne Einstellung „Diagnosen“ und „Einträge“. Arten ohne Bereich: „Sonstiges“."""
    wahl = wahl or einstellung()
    kartei = kartei or {}
    es = kartei.get("eintraege") or []
    zu, namen = {}, []
    for b in wahl.get("bereiche") or []:
        namen.append(b["name"])
        for a in b["arten"]:
            zu.setdefault(a, b["name"])
    archiv_arten = set(wahl.get("archiv") or ())
    diag = [e for e in es if ist_diagnose(e, wahl.get("diagnosen") or ())]
    diag_k = {e["k"] for e in diag}

    def bereich(e):
        if e.get("art") in zu:
            return zu[e["art"]]
        if not namen:
            return DIAGNOSEN if e["k"] in diag_k else "Einträge"
        return SONSTIGES
    eintraege = [{"k": e["k"], "datum": _iso(e.get("datum")), "art": e.get("art") or "",
                  "art_text": e.get("art_text") or "", "arzt": e.get("arzt") or "", "text": lesbar(e.get("text") or ""),
                  "bereich": bereich(e), "archiv": (e.get("art") or "") in archiv_arten} for e in es]
    vorhanden = {e["bereich"] for e in eintraege}
    if not namen:
        namen = [n for n in (DIAGNOSEN, "Einträge") if n in vorhanden]
    if SONSTIGES in vorhanden and SONSTIGES not in namen:
        namen.append(SONSTIGES)
    return {"stand": stand_text(kartei), "alt": ist_alt(kartei), "fehlt": MELDUNG.get(kartei.get("fehlt") or "", "")
            if kartei.get("fehlt") else "", "bereiche": namen, "eintraege": eintraege,
            "diagnosen": [{"text": d["text"], "erst": _iso(d["erst"]), "zuletzt": _iso(d["zuletzt"]),
                           "anzahl": d["anzahl"], "k": d["k"]} for d in diagnosen(diag)]}

