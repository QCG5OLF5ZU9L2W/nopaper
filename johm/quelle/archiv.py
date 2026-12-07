# SPDX-License-Identifier: AGPL-3.0-or-later
"""J127: Menüpunkt „Archiv“ – Person im Spiegel suchen, ihre Dokumente über den Archiv-Dienst zeigen.

Nur lesend. Der Spiegel wird mit dem Zugang von johm gelesen (J110, E87), der Archiv-Dienst mit dem eigenen Token von
johm (`archiv/AGENTS.md`). Nichts auf der Platte: Treffer, Listen, Dateien und Vorschauen liegen nur im Arbeitsspeicher
der laufenden Anfrage. Das Protokoll nennt Aktion, Anzahl, Bytes, Dauer und Fehlercode, nie eine Person oder einen Text.
"""
import datetime as dt
import io
import json
import os
import re
import ssl
import subprocess
import time
import urllib.parse
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener

import appointments
import stamm

PID = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
KENNUNG = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ZEIGEN = 8          # J127 (19): höchstens 8 Treffer unter dem Suchfeld
HOLEN = 51          # mehr als 50 heißt „über 50“
DOKUMENTE = 50      # höchstens so viele je Suche (Grenze des Dienstes)
MAX_DATEI = 60 << 20
SPALTEN = ("p.patid_ext, p.nachname, p.vorname, p.namensvorsatz, p.titel, p.geburtsdatum, p.letzter_besuch, "
           "p.behandler, p.stand")
EXTRA = ", p.schein_quartal, p.schein_karte, p.versicherung"   # J121, wenn der Spiegel sie hat
ENDUNG = {"application/pdf": "PDF", "image/tiff": "TIFF", "image/jpeg": "JPEG", "image/png": "PNG", "image/bmp": "BMP",
          "image/gif": "GIF", "text/plain": "TXT", "text/rtf": "RTF", "application/rtf": "RTF",
          "application/msword": "DOC", "application/xml": "XML", "text/xml": "XML"}


class Fehler(Exception):
    """Für die Seite verständlicher Fehler mit HTTP-Status."""

    def __init__(self, status, text, code=""):
        super().__init__(text)
        self.status, self.text, self.code = status, text, code


def protokoll(aktion, anzahl="-", byte="-", beginn=None, code=""):
    ms = int((time.monotonic() - beginn) * 1000) if beginn else 0
    print(f"Archiv: {aktion} {anzahl} · {byte} B · {ms} ms" + (f" · {code}" if code else ""), flush=True)


# ---------------------------------------------------------------- Suche im Spiegel (J127 (16)-(19), (21))

def woerter(text):
    """J127 (18): Wörter an Leerzeichen, Komma und Semikolon; höchstens sechs, je höchstens 40 Zeichen."""
    return [w[:40] for w in re.split(r"[\s,;]+", str(text or "")) if w][:6]


def geb_ziffern(ziffern, heute=None):
    """J127 (16): 120384 → 12031984; zweistelliges Jahr zum nächstliegenden Jahrhundert, nie in der Zukunft."""
    if len(ziffern) == 6:
        jahr = 2000 + int(ziffern[4:])
        if jahr > (heute or dt.date.today()).year:
            jahr -= 100
        return ziffern[:4] + str(jahr)
    return ziffern


def _like(w):
    return w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def sql_personen(ws, spalten, heute=None):
    """Jedes Wort muss auf den Anfang irgendeiner Spalte passen (alle Wörter zusammen). Ziffern (auch mit Punkten):
    Geburtsdatum als TTMMJJJJ, vier Ziffern auch als Jahr, und patid_ext. Sonst: Anfang eines Wortes in Nachname,
    Vorname, Namensvorsatz, Anfang der Mailadresse und der patid_ext; ohne Groß-/Kleinschreibung."""
    teile, args = [], []
    for w in ws:
        ziffern = re.sub(r"\D", "", w)
        if ziffern and re.fullmatch(r"[\d.]+", w):
            oder = ["DATE_FORMAT(p.geburtsdatum, '%%d%%m%%Y') LIKE %s", "p.patid_ext LIKE %s"]
            args += [_like(geb_ziffern(ziffern, heute)) + "%", _like(ziffern) + "%"]
            if len(ziffern) == 4:
                oder.append("YEAR(p.geburtsdatum) = %s")
                args.append(int(ziffern))
        else:
            k = _like(w.lower())
            oder = []
            for spalte in ("p.nachname", "p.vorname", "p.namensvorsatz"):
                oder += [f"LOWER({spalte}) LIKE %s", f"LOWER({spalte}) LIKE %s", f"LOWER({spalte}) LIKE %s"]
                args += [k + "%", "% " + k + "%", "%-" + k + "%"]
            oder += ["LOWER(p.email) LIKE %s", "LOWER(p.patid_ext) LIKE %s"]
            args += [k + "%", k + "%"]
        teile.append("(" + " OR ".join(oder) + ")")
    sql = (f"SELECT {spalten} FROM patient p WHERE p.geloescht = 0 AND " + " AND ".join(teile)
           + f" ORDER BY p.nachname, p.vorname, p.geburtsdatum LIMIT {HOLEN}")
    return sql, args


def versicherung(wert):
    w = str(wert or "").strip()
    return w.upper() if 0 < len(w) <= 4 else w[:1].upper() + w[1:]


def person(zeile):
    """Eine Zeile des Spiegels für die Seite: nur, was J110 auch zeigt, dazu J121 dezent (J127 (21))."""
    pid, nach, vor, vorsatz, titel, geb, besuch, behandler, _stand = zeile[:9]
    out = {"pid": str(pid or ""), "nachname": " ".join(x for x in (str(vorsatz or "").strip(), str(nach or "").strip()) if x),
           "vorname": str(vor or ""), "titel": str(titel or ""), "geb": stamm.day(geb), "besuch": stamm.day(besuch),
           "arzt": stamm.doctor(behandler), "versicherung": "", "schein": ""}
    if len(zeile) >= 12:
        out["versicherung"] = versicherung(zeile[11])
        fall = stamm.schein((None,) * 6 + tuple(zeile[9:12]), False)
        if fall and fall["text"] != "Privat":
            out["schein"] = fall["text"]
    return out


def personen(text, heute=None):
    """Treffer für das Suchfeld. Weniger als zwei Zeichen: keine Abfrage."""
    beginn = time.monotonic()
    ws = woerter(text)
    if len("".join(ws)) < 2:
        return {"treffer": [], "anzahl": 0, "mehr": False, "kurz": True}
    cfg = stamm.settings()
    if not cfg:
        raise Fehler(503, "Spiegel nicht eingerichtet.", "SPIEGEL_FEHLT")
    try:
        conn = stamm.connect(cfg)
    except Exception as e:
        protokoll("spiegel", code=type(e).__name__, beginn=beginn)
        raise Fehler(503, "Kartei nicht erreichbar.", "SPIEGEL_NICHT_ERREICHBAR") from None
    try:
        zeilen = None
        if stamm._extra["off_until"] <= time.monotonic():
            try:
                with conn.cursor() as q:
                    q.execute(*sql_personen(ws, SPALTEN + EXTRA, heute))
                    zeilen = q.fetchall()
            except Exception as e:
                if getattr(e, "args", [None])[0] not in (1054, 1142, 1143):
                    raise
                stamm._extra["off_until"] = time.monotonic() + 600
        if zeilen is None:
            with conn.cursor() as q:
                q.execute(*sql_personen(ws, SPALTEN, heute))
                zeilen = q.fetchall()
        stand = max((z[8] for z in zeilen if z[8]), default=None)
    except Fehler:
        raise
    except Exception as e:
        protokoll("spiegel", code=type(e).__name__, beginn=beginn)
        raise Fehler(503, "Kartei nicht lesbar.", "SPIEGEL_FEHLER") from None
    finally:
        conn.close()
    protokoll("spiegel", len(zeilen), beginn=beginn)
    return {"treffer": [person(z) for z in zeilen[:ZEIGEN]], "anzahl": min(len(zeilen), HOLEN - 1),
            "mehr": len(zeilen) >= HOLEN, "kurz": False,
            "stand": f"{stand:%d.%m.%Y %H:%M}" if isinstance(stand, dt.datetime) else ""}


# ---------------------------------------------------------------- Archiv-Dienst (J127 (4), (5))

def einstellungen():
    """Abschnitt `archiv` in kalender.json: `adresse` (https://…), optional `ca_datei`. Das Token als Credential
    `archiv-johm`. Fehlt eines, ist das Archiv nicht eingerichtet."""
    cfg = appointments.settings().get("archiv")
    if not isinstance(cfg, dict) or not str(cfg.get("adresse") or "").startswith("https://"):
        return None
    try:
        token = (Path(os.environ.get("CREDENTIALS_DIRECTORY", "/nonexistent")) / "archiv-johm").read_text().strip()
    except OSError:
        return None
    if not token:
        return None
    return {"adresse": str(cfg["adresse"]).rstrip("/"), "ca_datei": cfg.get("ca_datei"), "token": token}


def _oeffner(cfg):
    tls = ssl.create_default_context(cafile=cfg["ca_datei"]) if cfg.get("ca_datei") else ssl.create_default_context()
    return build_opener(ProxyHandler({}), HTTPSHandler(context=tls))


def _cfg():
    cfg = einstellungen()
    if not cfg:
        raise Fehler(503, "Archiv nicht eingerichtet.", "ARCHIV_FEHLT")
    return cfg


def oeffnen(pfad, form=None, timeout=60):
    """Anfrage an den Dienst; liefert die offene Antwort. Fehler des Dienstes werden zu Fehler."""
    cfg = _cfg()
    daten = urllib.parse.urlencode(form, doseq=True).encode() if form is not None else None
    kopf = {"Authorization": "Bearer " + cfg["token"], "Accept": "application/json"}
    if daten is not None:
        kopf["Content-Type"] = "application/x-www-form-urlencoded"
    try:
        return _oeffner(cfg).open(Request(cfg["adresse"] + "/v1/" + pfad, data=daten, headers=kopf), timeout=timeout)
    except HTTPError as e:
        try:
            code = json.loads(e.read(4096) or b"{}").get("code", "")
        except Exception:
            code = ""
        code = code or f"HTTP_{e.code}"
        if e.code == 401:
            raise Fehler(502, "Archiv-Dienst lehnt den Zugang von johm ab (Token).", code) from None
        if e.code == 404:
            raise Fehler(404, "Nicht gefunden.", code) from None
        if e.code == 400:
            raise Fehler(400, "Ungültige Anfrage an das Archiv.", code) from None
        raise Fehler(503, "Praxisarchiv nicht erreichbar.", code) from None
    except (URLError, OSError) as e:
        raise Fehler(503, "Archiv-Dienst nicht erreichbar.", type(e).__name__) from None


def _json(antwort):
    with antwort:
        return json.loads(antwort.read(8 << 20))


def arten():
    beginn = time.monotonic()
    liste = _json(oeffnen("types", timeout=20))
    out = [{"code": str(a.get("code", "")), "text": str(a.get("text", ""))} for a in liste if isinstance(a, dict)]
    protokoll("arten", len(out), beginn=beginn)
    return out


def form_dokumente(pid, codes=(), von="", bis=""):
    if not PID.match(str(pid or "")):
        raise Fehler(400, "Person ungültig.", "PERSON_UNGUELTIG")
    form = [("patient", pid), ("_count", str(DOKUMENTE))]
    for c in codes or ():
        if not re.fullmatch(r"\d{1,6}", str(c)):
            raise Fehler(400, "Art ungültig.", "ART_UNGUELTIG")
        form.append(("type", str(c)))
    for vor, wert in (("ge", von), ("le", bis)):
        if wert:
            if not DATUM.match(str(wert)):
                raise Fehler(400, "Datum ungültig.", "DATUM_UNGUELTIG")
            form.append(("date", vor + wert))
    return form


def dokument(r):
    """DocumentReference des Dienstes → Kachel. Die Kennungen der Dateien gelten bis Mitternacht (A20)."""
    dateien = []
    for c in r.get("content") or []:
        a = (c or {}).get("attachment") or {}
        k = str(a.get("url", "")).rsplit("/", 1)[-1]
        if not KENNUNG.match(k):
            continue
        typ = str(a.get("contentType") or "application/octet-stream")
        dateien.append({"kennung": k, "typ": typ, "endung": ENDUNG.get(typ, typ.rsplit("/", 1)[-1].upper()[:6]),
                        "seiten": int(a.get("pages") or 0) or None})
    datum = str(r.get("date") or "")[:10]
    try:
        text = dt.date.fromisoformat(datum).strftime("%d.%m.%Y")
    except ValueError:
        text = ""
    art = r.get("type") or {}
    code = str(((art.get("coding") or [{}])[0] or {}).get("code", ""))
    return {"datum": datum, "datum_text": text, "art_code": code, "art": str(art.get("text") or "") or ("Art " + code),
            "beschreibung": str(r.get("description") or ""), "freitext": str(r.get("freitext") or ""),
            "dateien": dateien, "seiten": sum(d["seiten"] or 0 for d in dateien) or None}


def dokumente(pid, codes=(), von="", bis=""):
    beginn = time.monotonic()
    form = form_dokumente(pid, codes, von, bis)
    try:
        b = _json(oeffnen("DocumentReference/_search", form))
    except Fehler as f:
        if f.status == 404:
            protokoll("dokumente", 0, beginn=beginn, code="NICHT_IM_ARCHIV")
            return {"dokumente": [], "gesamt": 0, "gekuerzt": False, "unbekannt": True}
        protokoll("dokumente", beginn=beginn, code=f.code)
        raise
    docs = [dokument((e or {}).get("resource") or {}) for e in b.get("entry") or []]
    gesamt = int(b.get("total") or len(docs))
    protokoll("dokumente", len(docs), beginn=beginn)
    return {"dokumente": docs, "gesamt": gesamt, "gekuerzt": gesamt > len(docs), "unbekannt": False}


def datei_oeffnen(kennung):
    if not KENNUNG.match(str(kennung or "")):
        raise Fehler(400, "Kennung ungültig.", "KENNUNG_UNGUELTIG")
    try:
        return oeffnen("Binary/" + kennung, timeout=120)
    except Fehler as f:
        if f.status == 404:
            raise Fehler(410, "Die Liste ist abgelaufen (gilt bis Mitternacht). Bitte die Person neu wählen.", f.code) from None
        raise


# ---------------------------------------------------------------- Vorschau nur im Arbeitsspeicher (J127 (12))

def vorschau(daten, typ, groesse=360):
    """PNG der ersten Seite, klein; nichts auf der Platte. PDF über pdftoppm (Eingabe und Ausgabe über Pipes),
    Bilder mit Pillow. None, wenn es keine Vorschau gibt."""
    groesse = max(120, min(int(groesse), 1400))
    if typ == "application/pdf" or daten[:5] == b"%PDF-":
        r = subprocess.run(["pdftoppm", "-png", "-f", "1", "-l", "1", "-singlefile", "-scale-to", str(groesse), "fd://0"],
                           input=daten, capture_output=True, timeout=60)
        if r.returncode == 0 and r.stdout[:8] == b"\x89PNG\r\n\x1a\n":
            return r.stdout
        print(f"Archiv: Vorschau nicht möglich pdftoppm {r.returncode}", flush=True)
        return None
    if typ.startswith("image/"):
        try:
            from PIL import Image
        except ImportError:
            return None
        try:
            with Image.open(io.BytesIO(daten)) as bild:
                bild.seek(0)
                bild = bild.convert("L" if bild.mode in ("1", "L", "I;16", "I") else "RGB")
                bild.thumbnail((groesse, groesse))
                aus = io.BytesIO()
                bild.save(aus, "PNG")
                return aus.getvalue()
        except Exception as e:
            print("Archiv: Vorschau nicht möglich " + type(e).__name__, flush=True)
            return None
    return None


# ---------------------------------------------------------------- Sitzung der Seite (J127 (22)–(27))

def volltext(daten, typ):
    """J127 (24): Text einer PDF mit Textschicht, Ein- und Ausgabe über Pipes; "" für Scans und andere Typen."""
    if not (typ == "application/pdf" or daten[:5] == b"%PDF-"):
        return ""
    try:
        r = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", "fd://0", "-"], input=daten, capture_output=True, timeout=60)
    except Exception as e:
        print("Archiv: Volltext nicht möglich " + type(e).__name__, flush=True)
        return ""
    text = r.stdout[:4 << 20].decode("utf-8", "replace") if r.returncode == 0 else ""
    return " ".join(text.split()).lower()


class Sitzung:
    def __init__(self, sid, konto, tag):
        self.sid, self.konto, self.tag = sid, konto, tag
        self.letzte = time.monotonic()
        self.listen = {}      # (pid, arten, von, bis) -> Antwort von dokumente()
        self.dateien = {}     # kennung -> (typ, bytes)
        self.vorschauen = {}  # (kennung, groesse) -> png
        self.texte = {}       # kennung -> kleingeschriebener Volltext ("" = keine Textschicht)
        self.personen = set()
        self.holen = {}       # pid -> {"gesamt": n, "geholt": n, "fertig": bool}

    def groesse(self):
        return (sum(len(d) for _t, d in self.dateien.values()) + sum(len(b) for b in self.vorschauen.values())
                + sum(len(t) for t in self.texte.values()))


class Sitzungen:
    """J127 (22)–(27): alles einer offenen Seite nur im Arbeitsspeicher; verworfen bei Abmeldung, nach 2 Minuten ohne
    Lebenszeichen, um Mitternacht und beim Neustart. Aufräumen geht vor (E88 (6))."""

    LEBEN = 120

    def __init__(self, je_sitzung=1 << 30, gesamt=3 << 30, heute=None):
        self.je_sitzung, self.gesamt = je_sitzung, gesamt
        self.heute = heute or dt.date.today
        self.s = {}
        self.sperre = __import__("threading").Lock()

    def neu(self, konto):
        import secrets
        sid = secrets.token_urlsafe(18)
        with self.sperre:
            self.s[sid] = Sitzung(sid, str(konto), self.heute())
            n = len(self.s)
        protokoll("sitzung neu", n)
        return sid

    def holen(self, sid, konto):
        with self.sperre:
            s = self.s.get(str(sid or ""))
            if s is None or s.konto != str(konto) or s.tag != self.heute():
                s = None
            else:
                s.letzte = time.monotonic()
        if s is None:
            raise Fehler(410, "Sitzung abgelaufen. Bitte die Seite neu laden.", "SITZUNG_ABGELAUFEN")
        return s

    def lebt(self, s):
        with self.sperre:
            return self.s.get(s.sid) is s

    def ende(self, sid, konto=None, grund="abmeldung"):
        with self.sperre:
            s = self.s.get(str(sid or ""))
            if s is None or (konto is not None and s.konto != str(konto)):
                return False
            del self.s[s.sid]
        self._verworfen(s, grund)
        return True

    def konto_ende(self, konto, grund="konto"):
        with self.sperre:
            weg = [s for s in self.s.values() if s.konto == str(konto)]
            for s in weg:
                del self.s[s.sid]
        for s in weg:
            self._verworfen(s, grund)

    def aufraeumen(self):
        """Zeitgeber: abgelaufene Sitzungen (kein Lebenszeichen, anderer Tag) verwerfen."""
        jetzt, heute = time.monotonic(), self.heute()
        with self.sperre:
            weg = [(s, "frist" if s.tag == heute else "mitternacht") for s in self.s.values()
                   if jetzt - s.letzte > self.LEBEN or s.tag != heute]
            for s, _g in weg:
                del self.s[s.sid]
        for s, g in weg:
            self._verworfen(s, g)
        return len(weg)

    def alle_verwerfen(self, grund="ende"):
        with self.sperre:
            weg = list(self.s.values())
            self.s.clear()
        for s in weg:
            self._verworfen(s, grund)

    def _verworfen(self, s, grund):
        n, b = len(s.dateien), s.groesse()
        p = len(s.personen)
        s.listen.clear(); s.dateien.clear(); s.vorschauen.clear(); s.texte.clear(); s.personen.clear(); s.holen.clear()
        print(f"Archiv: Sitzung verworfen {grund} · {p} Personen · {n} Dateien · {b} B", flush=True)

    def platz(self, s, n):
        """Darf s noch n Bytes aufnehmen? (Obergrenzen je Sitzung und insgesamt)"""
        with self.sperre:
            gesamt = sum(x.groesse() for x in self.s.values())
        return s.groesse() + n <= self.je_sitzung and gesamt + n <= self.gesamt

    def belegt(self):
        with self.sperre:
            return len(self.s), sum(x.groesse() for x in self.s.values())


def treffer_volltext(s, woerter):
    """Je Wort die Kennungen, in deren Volltext es steht."""
    out = {}
    for w in woerter[:8]:
        w = w.lower()[:60]
        out[w] = sorted(k for k, t in list(s.texte.items()) if t and w in t)
    return out
