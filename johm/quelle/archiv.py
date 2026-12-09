# SPDX-License-Identifier: AGPL-3.0-or-later
"""J127: Menüpunkt „Archiv“ – Person im Spiegel suchen, ihre Dokumente über den Archiv-Dienst zeigen.

Nur lesend. Der Spiegel wird mit dem Zugang von johm gelesen (J110, E87), der Archiv-Dienst mit dem eigenen Token von
johm (`archiv/AGENTS.md`). Nichts auf der Platte: Treffer, Listen, Dateien und Vorschauen liegen nur im Arbeitsspeicher
der laufenden Anfrage. Das Protokoll nennt Aktion, Anzahl, Bytes, Dauer und Fehlercode, nie eine Person oder einen Text.
"""
import datetime as dt
import http.client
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
DOKUMENTE = 1000    # J127 (29), archiv A22: alle Dokumente einer Person in einer Antwort
MAX_DATEI = 60 << 20
SPALTEN = ("p.patid_ext, p.nachname, p.vorname, p.namensvorsatz, p.titel, p.geburtsdatum, p.letzter_besuch, "
           "p.behandler, p.stand")
EXTRA = ", p.schein_quartal, p.schein_karte, p.versicherung"   # J121, wenn der Spiegel sie hat
ENDUNG = {"application/pdf": "PDF", "image/tiff": "TIFF", "image/jpeg": "JPEG", "image/png": "PNG", "image/bmp": "BMP",
          "image/gif": "GIF", "text/plain": "TXT", "text/rtf": "RTF", "application/rtf": "RTF",
          "application/msword": "DOC", "application/xml": "XML", "text/xml": "XML",
          "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX",
          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "XLSX",
          "application/vnd.ms-excel": "XLS", "application/dicom": "DICOM"}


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


NICHT_ERREICHBAR = "Der Archiv-Dienst auf rds-a ist nicht erreichbar. Läuft er? (siehe Betrieb des Archiv-Dienstes)"
VERBINDEN_S = 5   # J127 (46 a): so lange höchstens auf den Verbindungsaufbau warten


class NichtErreichbar(OSError):
    """J127 (46): keine Verbindung zum Archiv-Dienst zustande gekommen (abgelehnt, keine Antwort, Name, TLS)."""


class _Verbindung(http.client.HTTPSConnection):
    """Verbindungsaufbau mit kurzer Frist, danach die volle Frist der Anfrage für die Antwort (Liste 60 s, Datei 120 s)."""

    def connect(self):
        frist = self.timeout
        self.timeout = VERBINDEN_S if frist is None or frist > VERBINDEN_S else frist
        try:
            super().connect()
        except OSError as e:
            raise NichtErreichbar(type(e).__name__) from None
        finally:
            self.timeout = frist
        self.sock.settimeout(frist)


class _Https(HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Verbindung, req, context=self._context)


def _oeffner(cfg):
    tls = ssl.create_default_context(cafile=cfg["ca_datei"]) if cfg.get("ca_datei") else ssl.create_default_context()
    return build_opener(ProxyHandler({}), _Https(context=tls))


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
        if code == "DATEI_NICHT_LESBAR":
            raise Fehler(422, "Im Praxisarchiv nicht lesbar.", code) from None
        if e.code == 401:
            raise Fehler(502, "Archiv-Dienst lehnt den Zugang von johm ab (Token).", code) from None
        if e.code == 404:
            raise Fehler(404, "Nicht gefunden.", code) from None
        if e.code == 400:
            raise Fehler(400, "Ungültige Anfrage an das Archiv.", code) from None
        raise Fehler(503, "Praxisarchiv nicht erreichbar.", code) from None
    except (URLError, OSError) as e:
        grund = getattr(e, "reason", e)
        if isinstance(grund, NichtErreichbar) or isinstance(e, NichtErreichbar):
            raise Fehler(503, NICHT_ERREICHBAR, "NICHT_ERREICHBAR") from None
        if isinstance(grund, TimeoutError) or isinstance(e, TimeoutError):
            raise Fehler(504, "Der Archiv-Dienst antwortet nicht rechtzeitig.", "ZEITUEBERSCHREITUNG") from None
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


def freitext_lesbar(wert):
    """J127 (38 c): Freitext kommt teils als Text einer Python-Liste („['KV-PAP I (HPV-neg.)']“); lesbar machen."""
    import ast
    if isinstance(wert, (list, tuple)):
        teile = [str(x) for x in wert]
    else:
        t = str(wert or "").strip()
        teile = [t]
        if t.startswith("[") and t.endswith("]"):
            try:
                v = ast.literal_eval(t)
                if isinstance(v, (list, tuple)):
                    teile = [str(x) for x in v]
            except (ValueError, SyntaxError):
                pass
    return "; ".join(x.strip() for x in teile if x and x.strip())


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
            "beschreibung": str(r.get("description") or ""), "freitext": freitext_lesbar(r.get("freitext")),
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
            raise Fehler(410, "Die Liste ist nicht mehr gültig. Bitte die Person neu wählen.", "KENNUNG_ABGELAUFEN") from None
        raise


# ---------------------------------------------------------------- Vorschau nur im Arbeitsspeicher (J127 (12))

# ---------------------------------------------------------------- Bilder (J127 (12), (28))

def art_erkennen(daten):
    """Format am Inhalt, nicht am Typ aus dem Archiv (J127 (28)): DICOM steht dort z. B. als TIFF."""
    if daten[:5] == b"%PDF-":
        return "pdf"
    if daten[128:132] == b"DICM":
        return "dicom"
    if daten[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if daten[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if daten[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if daten[:4] in (b"GIF8",):
        return "gif"
    if daten[:2] == b"BM":
        return "bmp"
    if daten[:4] == b"PK\x03\x04":
        return _zip_art(daten)
    if daten[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "ole"          # altes Word/Excel (.doc, .xls)
    if daten[:5] == b"{\\rtf":
        return "rtf"
    if _ist_text(daten):
        return "text"
    return "anders"


BUERO = ("docx", "xlsx", "odt", "ods", "ole", "rtf")   # J127 (35): Bürodateien
KEIN_BILD = BUERO + ("text", "zip")


def _zip_art(daten):
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            namen = set(z.namelist())
            if "word/document.xml" in namen:
                return "docx"
            if "xl/workbook.xml" in namen:
                return "xlsx"
            if "mimetype" in namen:
                m = z.read("mimetype")[:100]
                if b"opendocument.text" in m:
                    return "odt"
                if b"opendocument.spreadsheet" in m:
                    return "ods"
    except Exception:
        pass
    return "zip"


def _ist_docx(daten):
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            return "word/document.xml" in z.namelist()
    except Exception:
        return False


def _ist_text(daten):
    """Text ohne Nullbytes und fast nur druckbare Zeichen (UTF-8 oder Windows-1252)."""
    probe = daten[:8192]
    if not probe or b"\0" in probe:
        return False
    druckbar = sum(1 for b in probe if b >= 32 or b in (9, 10, 13))
    return druckbar / len(probe) > 0.97


def text_zeichensatz(daten):
    try:
        daten.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "windows-1252"


def text_lesen(daten):
    return daten.decode(text_zeichensatz(daten), "replace")


def docx_text(daten):
    """Text aus word/document.xml, nur gelesen, im Arbeitsspeicher (J127 (32))."""
    import zipfile
    import html
    try:
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            xml = z.read("word/document.xml")[:16 << 20].decode("utf-8", "replace")
    except Exception:
        return ""
    xml = re.sub(r"</w:p>|<w:br/>", "\n", xml).replace("<w:tab/>", " ")
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def kennung_bytes(daten):
    """Für das Protokoll: die ersten 4 Bytes als Formatkennung (kein Inhalt)."""
    return daten[:4].hex()


A4_ZOLL = 297 / 25.4    # längste Kante einer A4-Seite in Zoll


def _pdf_seite(daten, nummer=1, groesse=None, dpi=None, grau=False):
    """Eine Seite einer PDF als PNG, Ein- und Ausgabe über Pipes.
    J127 (30) Nachtrag 2026-12-08: auch mit `dpi` eine feste längste Kante (die einer A4-Seite bei dieser Auflösung) statt
    `-r`; sonst wird eine mit 72 dpi abgelegte Scanseite (Seite mehrere Meter groß) zu einem Bild mit hunderten Millionen
    Pixeln, und pdftoppm rechnet daran eine Minute je Seite."""
    arg = ["pdftoppm", "-png", "-f", str(nummer), "-l", str(nummer), "-singlefile"]
    if grau:
        arg.append("-gray")
    arg += ["-scale-to", str(groesse or round((dpi or 150) * A4_ZOLL))]
    r = subprocess.run(arg + ["fd://0"], input=daten, capture_output=True, timeout=120)
    return r.stdout if r.returncode == 0 and r.stdout[:8] == b"\x89PNG\r\n\x1a\n" else None


def pdf_seiten(daten):
    """Seitenzahl einer PDF (pdfinfo über eine Pipe); 0, wenn unbekannt."""
    try:
        r = subprocess.run(["pdfinfo", "fd://0"], input=daten, capture_output=True, timeout=60)
        m = re.search(rb"^Pages:\s+(\d+)", r.stdout, re.M)
        return int(m.group(1)) if m else 0
    except Exception:
        return 0


# DICOM: nur, was für das Bild gebraucht wird; Name, Datum und Kennungen der Person werden nie gelesen.
_DCM = {(0x0002, 0x0010): "syntax", (0x0028, 0x0002): "kanaele", (0x0028, 0x0004): "farbe", (0x0028, 0x0006): "planar",
        (0x0028, 0x0008): "bilder", (0x0028, 0x0010): "zeilen", (0x0028, 0x0011): "spalten", (0x0028, 0x0100): "bits",
        (0x0028, 0x0103): "vorzeichen"}
_LANG = (b"OB", b"OW", b"OF", b"OD", b"OL", b"SQ", b"UT", b"UN", b"UC", b"UR", b"OV", b"SV", b"UV")


def dicom_kopf(d):
    """Bildangaben und Lage der Pixeldaten einer DICOM-Datei (Little Endian, explizit oder implizit)."""
    import struct
    out, p = {}, 132
    while p + 8 <= len(d):
        g, e = struct.unpack("<HH", d[p:p + 4])
        implizit = g != 2 and out.get("syntax") == "1.2.840.10008.1.2"
        vr = d[p + 4:p + 6]
        if not implizit and len(vr) == 2 and vr.isalpha() and vr.isupper():
            if vr in _LANG:
                n, kopf = struct.unpack("<I", d[p + 8:p + 12])[0], 12
            else:
                n, kopf = struct.unpack("<H", d[p + 6:p + 8])[0], 8
        else:
            vr, n, kopf = b"", struct.unpack("<I", d[p + 4:p + 8])[0], 8
        if (g, e) == (0x7FE0, 0x0010):
            out["pixel"], out["laenge"] = p + kopf, n
            return out
        if n == 0xFFFFFFFF:   # Sequenz mit unbestimmter Länge: bis zu ihrem Ende überspringen
            ende = d.find(b"\xfe\xff\xdd\xe0\x00\x00\x00\x00", p + kopf)
            if ende < 0:
                return out
            p = ende + 8
            continue
        wert = d[p + kopf:p + kopf + n]
        if (g, e) in _DCM:
            name = _DCM[(g, e)]
            if vr in (b"US", b"") and n == 2:
                out[name] = struct.unpack("<H", wert)[0]
            else:
                out[name] = wert.decode("ascii", "replace").strip("\0 ")
        p += kopf + n
    return out


def dicom_bild(d):
    """Erstes Bild einer DICOM-Datei als Pillow-Bild: unkomprimiert (RGB, YBR_FULL, MONOCHROME1/2, 8/16 Bit) oder
    gekapseltes JPEG. None, wenn nicht lesbar."""
    import struct
    from PIL import Image, ImageOps
    k = dicom_kopf(d)
    if "pixel" not in k:
        return None
    try:
        z, s = int(k.get("zeilen") or 0), int(k.get("spalten") or 0)
        kan, bits = int(k.get("kanaele") or 1), int(k.get("bits") or 8)
    except ValueError:
        return None
    farbe = str(k.get("farbe") or "MONOCHROME2").upper()
    if k["laenge"] == 0xFFFFFFFF:   # gekapselt: erstes Fragment nach der Offset-Tabelle
        p, stuecke = k["pixel"], []
        while p + 8 <= len(d) and len(stuecke) < 2:
            g, e, n = struct.unpack("<HHI", d[p:p + 8])
            if (g, e) != (0xFFFE, 0xE000):
                break
            stuecke.append(d[p + 8:p + 8 + n])
            p += 8 + n
        if len(stuecke) < 2:
            return None
        bild = Image.open(io.BytesIO(stuecke[1]))
        bild.load()
        return bild
    if not (z and s):
        return None
    groesse = z * s * kan * (bits // 8)
    roh = d[k["pixel"]:k["pixel"] + groesse]
    if len(roh) < groesse:
        return None
    if kan == 3 and bits == 8:
        if str(k.get("planar")) in ("1",):
            ebene = z * s
            bild = Image.merge("RGB", [Image.frombytes("L", (s, z), roh[i * ebene:(i + 1) * ebene]) for i in range(3)])
        else:
            bild = Image.frombytes("RGB", (s, z), roh)
        if farbe.startswith("YBR_FULL"):
            bild = Image.frombytes("YCbCr", (s, z), bild.tobytes()).convert("RGB")
        return bild
    if kan == 1 and bits == 8:
        bild = Image.frombytes("L", (s, z), roh)
    elif kan == 1 and bits == 16:
        bild = Image.frombytes("I", (s, z), roh, "raw", "I;16S" if str(k.get("vorzeichen")) == "1" else "I;16")
        lo, hi = bild.getextrema()
        bild = bild.point(lambda v, lo=lo, hi=hi: (v - lo) * 255.0 / max(hi - lo, 1)).convert("L")
    else:
        return None
    return ImageOps.invert(bild) if farbe == "MONOCHROME1" else bild


def _g4_pdf(daten):
    """Fax-TIFF (CCITT G3/G4) verlustfrei als PDF; PDF kennt CCITT selbst (Rückfall, wenn Pillow die Datei nicht
    öffnet). Jeder Streifen wird ein eigenes Bild auf der Seite."""
    import struct
    end = "<" if daten[:2] == b"II" else ">"
    groesse = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8}

    def werte(typ, cnt, roh):
        g = groesse.get(typ, 4)
        quelle = roh if g * cnt <= 4 else daten[struct.unpack(end + "I", roh)[0]:][:g * cnt]
        f = {3: "H", 4: "I"}.get(typ)
        return list(struct.unpack(end + f * cnt, quelle[:g * cnt])) if f else []

    seiten, off = [], struct.unpack(end + "I", daten[4:8])[0]
    while off and len(seiten) < 2000:
        n = struct.unpack(end + "H", daten[off:off + 2])[0]
        t = {}
        for i in range(n):
            tag, typ, cnt = struct.unpack(end + "HHI", daten[off + 2 + 12 * i: off + 10 + 12 * i])
            t[tag] = werte(typ, min(cnt, 100000), daten[off + 10 + 12 * i: off + 14 + 12 * i])
        eins = lambda tag, vorgabe=None: (t.get(tag) or [vorgabe])[0]  # noqa: E731
        komp = eins(259)
        if komp not in (3, 4) or not t.get(273) or len(t.get(273)) != len(t.get(279) or []):
            return None
        b, h = eins(256), eins(257)
        rps = min(eins(278, h) or h, h)
        streifen = []
        for i, (o, l) in enumerate(zip(t[273], t[279])):
            zeilen = min(rps, h - i * rps)
            if zeilen > 0:
                streifen.append((zeilen, daten[o:o + l]))
        seiten.append({"b": b, "h": h, "k": -1 if komp == 4 else (1 if eins(292, 0) & 1 else 0),
                       "schwarz1": eins(262, 0) == 1, "streifen": streifen})
        off = struct.unpack(end + "I", daten[off + 2 + 12 * n: off + 6 + 12 * n])[0]
    if not seiten:
        return None
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", None]
    kinder = []
    for s in seiten:
        w, h = s["b"] * 72 / 200, s["h"] * 72 / 200
        namen, inhalt, y = [], b"", s["h"]
        for zeilen, roh in s["streifen"]:
            parm = b"<< /K %d /Columns %d /Rows %d /BlackIs1 %s >>" % (s["k"], s["b"], zeilen, b"true" if s["schwarz1"] else b"false")
            objs.append(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray "
                        b"/BitsPerComponent 1 /Filter /CCITTFaxDecode /DecodeParms %s /Length %d >>\nstream\n"
                        % (s["b"], zeilen, parm, len(roh)) + roh + b"\nendstream")
            name = b"I%d" % len(namen)
            namen.append((name, len(objs)))
            y -= zeilen
            inhalt += b"q %.2f 0 0 %.2f 0 %.2f cm /%s Do Q\n" % (w, zeilen * 72 / 200, y * 72 / 200, name)
        objs.append(b"<< /Length %d >>\nstream\n" % len(inhalt) + inhalt + b"\nendstream")
        inhalt_nr = len(objs)
        res = b" ".join(b"/%s %d 0 R" % (nm, nr) for nm, nr in namen)
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R "
                    b"/Resources << /XObject << %s >> >> >>" % (w, h, inhalt_nr, res))
        kinder.append(len(objs))
    objs[1] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % k for k in kinder) + b"] /Count %d >>" % len(kinder)
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)


def bilder(daten, nur_erste=False):
    """Seiten eines Bildes als Pillow-Bilder (alle Formate außer PDF). Fax-TIFF, die Pillow nicht öffnet, gehen über
    eine PDF im Speicher. Liste, leer, wenn nichts lesbar ist."""
    from PIL import Image, ImageSequence
    art = art_erkennen(daten)
    if art == "dicom":
        b = dicom_bild(daten)
        return [b] if b is not None else []
    if art in KEIN_BILD or art == "pdf":
        return []

    def lesen():
        with Image.open(io.BytesIO(daten)) as bild:
            out = []
            for seite in ImageSequence.Iterator(bild):
                seite.load()
                out.append(seite.copy())
                if nur_erste or len(out) >= 2000:
                    break
            return out
    try:
        return lesen()
    except Exception as fehler:
        if art in ("jpeg", "png") and isinstance(fehler, OSError):
            # J127 (32): abgeschnittenes Bild anzeigen, so weit es reicht (nur Anzeige).
            from PIL import ImageFile
            with _ABGESCHNITTEN:
                ImageFile.LOAD_TRUNCATED_IMAGES = True
                try:
                    return lesen()
                except Exception:
                    pass
                finally:
                    ImageFile.LOAD_TRUNCATED_IMAGES = False
        if art == "tiff":
            pdf = _g4_pdf(daten)
            if pdf:
                n = 1 if nur_erste else max(pdf_seiten(pdf), 1)
                out = []
                for i in range(1, n + 1):
                    png = _pdf_seite(pdf, i, dpi=150)
                    if png:
                        out.append(Image.open(io.BytesIO(png)))
                if out:
                    return out
        print(f"Archiv: Bild nicht lesbar kennung={kennung_bytes(daten)} {type(fehler).__name__}", flush=True)
        return []


_ABGESCHNITTEN = __import__("threading").Lock()


def text_vorschau(daten, groesse):
    """Die ersten Zeilen einer Textdatei als Bild (J127 (32))."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        schrift = ImageFont.load_default(size=22)
    except TypeError:
        schrift = ImageFont.load_default()
    bild = Image.new("L", (800, 1100), 255)
    malen = ImageDraw.Draw(bild)
    y = 30
    for zeile in text_lesen(daten[:20000]).splitlines()[:40]:
        malen.text((30, y), zeile[:70], fill=40, font=schrift)
        y += 26
    bild.thumbnail((groesse, groesse))
    aus = io.BytesIO()
    bild.save(aus, "PNG")
    return aus.getvalue()


def vorschau(daten, typ, groesse=360, seite=1):
    """PNG der Seite `seite` (ab 1), klein; nichts auf der Platte. PDF über pdftoppm (Pipes), Text und Word als Text,
    alles andere über bilder(). None, wenn es keine Vorschau gibt; dann steht die Formatkennung im Protokoll."""
    groesse = max(120, min(int(groesse), 1400))
    seite = max(1, int(seite or 1))
    art = art_erkennen(daten)
    if art == "text":
        return text_vorschau(daten, groesse) if seite == 1 else None
    if art == "docx":
        return text_vorschau(docx_text(daten).replace("  ", "\n").encode("utf-8"), groesse) if seite == 1 else None
    if art in KEIN_BILD:
        return None
    if art == "pdf":
        png = _pdf_seite(daten, seite, groesse=groesse)
        if not png and seite == 1:
            print(f"Archiv: Vorschau nicht möglich kennung={kennung_bytes(daten)} pdftoppm", flush=True)
        return png
    try:
        seiten = bilder(daten, nur_erste=seite == 1)
        if len(seiten) < seite:
            return None
        bild = seiten[seite - 1]
        bild = bild.convert("L" if bild.mode in ("1", "L", "I;16", "I", "LA") else "RGB")
        bild.thumbnail((groesse, groesse))
        aus = io.BytesIO()
        bild.save(aus, "PNG")
        return aus.getvalue()
    except Exception as e:
        print(f"Archiv: Vorschau nicht möglich kennung={kennung_bytes(daten)} {type(e).__name__}", flush=True)
        return None


def anzeige_pdf(daten):
    """J127 (28): „Ansehen“ – PDF bleibt PDF; jedes andere Bild wird im Speicher zu einer PDF aus allen Seiten, die der
    Browser anzeigen kann. Nur Anzeige: Herunterladen liefert weiter das Original (A17). None, wenn nicht lesbar."""
    art = art_erkennen(daten)
    if art == "pdf":
        return daten
    if art in KEIN_BILD:
        return None
    if art == "tiff":
        try:
            from PIL import Image
            with Image.open(io.BytesIO(daten)) as b:
                b.load()
        except Exception:
            pdf = _g4_pdf(daten)
            if pdf:
                return pdf
    seiten = bilder(daten)
    if not seiten:
        return None
    seiten = [s if s.mode == "1" else s.convert("L" if s.mode in ("L", "I;16", "I", "LA") else "RGB") for s in seiten]
    aus = io.BytesIO()
    seiten[0].save(aus, "PDF", save_all=True, append_images=seiten[1:], resolution=200.0)
    return aus.getvalue()


# ---------------------------------------------------------------- Texterkennung (J127 (30))

def ocr_seiten(daten):
    """Seitenbilder (PNG, Graustufen) für die Texterkennung; [] für DICOM und Unlesbares."""
    art = art_erkennen(daten)
    if art in ("dicom", "anders") or art in KEIN_BILD:
        return []
    if art == "pdf":
        return [p for p in (_pdf_seite(daten, i, dpi=300, grau=True) for i in range(1, pdf_seiten(daten) + 1)) if p]
    out = []
    for s in bilder(daten):
        s = s.convert("L")
        aus = io.BytesIO()
        s.save(aus, "PNG")
        out.append(aus.getvalue())
    return out


def ocr_plan(daten):
    """J127 (38 b): je Seite eine Aufgabe (Seitenbild erzeugen und sofort erkennen); [] für DICOM, Büro, Text."""
    import functools
    art = art_erkennen(daten)
    if art in ("dicom", "anders") or art in KEIN_BILD:
        return []
    if art == "pdf":
        return [functools.partial(_ocr_pdf_seite, daten, i) for i in range(1, pdf_seiten(daten) + 1)]
    return [functools.partial(_ocr_bild, b) for b in bilder(daten)]


def _ocr_pdf_seite(daten, i):
    png = _pdf_seite(daten, i, dpi=300, grau=True)
    return ocr_roh(png) if png else ""


def _ocr_bild(bild):
    aus = io.BytesIO()
    bild.convert("L").save(aus, "PNG")
    return ocr_roh(aus.getvalue())


def ocr_roh(png):
    """Text einer Seite mit Tesseract (deu), von stdin nach stdout; ein Thread je Aufruf, die Parallelität kommt von
    außen. "" bei Fehlern. J132: Schreibweise wie erkannt (für den Chat); `ocr` klein für die Suche."""
    try:
        r = subprocess.run(["tesseract", "stdin", "stdout", "-l", "deu", "--psm", "3"], input=png, capture_output=True,
                           timeout=180, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    except Exception as e:
        print("Archiv: Texterkennung nicht möglich " + type(e).__name__, flush=True)
        return ""
    return " ".join(r.stdout.decode("utf-8", "replace").split()) if r.returncode == 0 else ""


def ocr(png):
    return ocr_roh(png).lower()


# ---------------------------------------------------------------- Sitzung der Seite (J127 (22)–(27))

def seiten_text(daten):
    """J132: Text je Seite in der Schreibweise des Dokuments (PDF mit Textschicht: Seiten über den Seitenvorschub von
    pdftotext; Text und Word: eine Seite); [] für Scans und Bilder. Nur im Arbeitsspeicher."""
    art = art_erkennen(daten)
    if art == "text":
        return [" ".join(text_lesen(daten[:4 << 20]).split())]
    if art == "docx":
        return [" ".join(docx_text(daten).split())]
    if art != "pdf":
        return []
    try:
        r = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", "fd://0", "-"], input=daten, capture_output=True, timeout=60)
    except Exception:
        return []
    if r.returncode != 0:
        return []
    seiten = r.stdout[:4 << 20].decode("utf-8", "replace").split("\f")
    if seiten and not seiten[-1].strip():
        seiten = seiten[:-1]
    return [" ".join(s.split()) for s in seiten]


def volltext(daten, typ):
    """J127 (24): Text einer PDF mit Textschicht, Ein- und Ausgabe über Pipes; "" für Scans und andere Typen."""
    art = art_erkennen(daten)
    if art == "text":
        return " ".join(text_lesen(daten[:4 << 20]).split()).lower()
    if art == "docx":
        return " ".join(docx_text(daten).split()).lower()
    if art != "pdf":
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
        self.vorgaenge = {}       # versand V17c: Griff eines Teils -> Links aller Teile, nur im RAM
        self.listen = {}      # (pid, arten, von, bis) -> Antwort von dokumente()
        self.dateien = {}     # kennung -> (typ, bytes)
        self.vorschauen = {}  # (kennung, groesse) -> png
        self.texte = {}       # kennung -> kleingeschriebener Volltext ("" = keine Textschicht)
        self.seiten = {}      # J132: kennung -> [Text je Seite, Schreibweise des Dokuments]
        self.chats = {}       # J132: pid -> [(Frage, Antwort)] des Chats, nur im Arbeitsspeicher
        self.kartei = {}      # J133: pid -> Kartei aus dem Spiegel (archiv_kartei.laden), nur im Arbeitsspeicher
        self.anzeigen = {}    # kennung -> PDF für „Ansehen“ (J127 (28))
        self.unlesbar = set() # kennungen, die kein Leser öffnet (J127 (32)): nicht erneut versuchen
        self.alias = {}       # J127 (34): Kennung der Seite -> aktuell gültige Kennung des Dienstes
        self.generation = {}  # J127 (34): Zahl der Erneuerungen je Liste
        self.archiv_fehler = set()  # J127 (37): im Praxisarchiv nicht lesbar
        self.hashes = {}      # J127 (38 i): kennung -> SHA-256 (Kurzform) zum Erkennen doppelter Ablagen
        self.stempel = 0      # J127 (38 a): Zähler der Änderungen
        self.aenderung = {}   # kennung -> Stempel der letzten Änderung (neue Vorschau, nicht lesbar)
        self._sperre = __import__("threading").Lock()
        self.personen = set()
        self.holen = {}       # pid -> {"gesamt": n, "geholt": n, "fertig": bool}
        self.halten_bis = 0   # J138 (7): Vorrat beim Klingeln – bis dahin auch ohne Lebenszeichen halten

    def merke(self, k):
        """J127 (38 a): für k hat sich etwas geändert, das die Kachel betrifft."""
        with self._sperre:
            self.stempel += 1
            self.aenderung[k] = self.stempel

    def seit(self, stempel):
        with self._sperre:
            return self.stempel, sorted(k for k, v in self.aenderung.items() if v > stempel)

    def groesse(self):
        # Momentaufnahmen: Hintergrund-Threads legen gleichzeitig ab (J127 (31)).
        return (sum(len(d) for _t, d in list(self.dateien.values())) + sum(len(b) for b in list(self.vorschauen.values()))
                + sum(len(t) for t in list(self.texte.values())) + sum(len(a) for a in list(self.anzeigen.values()))
                + sum(len(x) for v in list(self.seiten.values()) for x in v)
                + sum(len(e.get("text") or "") + 64 for k in list(self.kartei.values()) for e in (k.get("eintraege") or [])))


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
                   if (jetzt - s.letzte > self.LEBEN and jetzt > s.halten_bis) or s.tag != heute]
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
        s.listen.clear(); s.dateien.clear(); s.vorschauen.clear(); s.texte.clear(); s.anzeigen.clear(); s.unlesbar.clear(); s.alias.clear(); s.generation.clear(); s.archiv_fehler.clear()
        s.hashes.clear(); s.aenderung.clear(); s.seiten.clear(); s.chats.clear(); s.kartei.clear()
        s.personen.clear(); s.holen.clear(); s.vorgaenge.clear()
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


def vorberechnen(sitzungen, s, k, daten, groessen=(360, 1100), mit_pdf=True):
    """J127 (31), (35): Vorschauen und Ansehen-PDF einer Datei in die Sitzung; läuft in einem Thread des Bild-Pools.
    Bürodateien: zuerst Text, mit mit_pdf LibreOffice-PDF, die Text-Vorschau und Ansicht ersetzt. Merkt Unlesbares
    (32), damit es nicht erneut versucht wird; hält Obergrenzen und Verwerfen ein."""
    art = art_erkennen(daten)
    for g in groessen:
        if not sitzungen.lebt(s) or k in s.unlesbar:
            return
        if (k, g) not in s.vorschauen:
            png = vorschau(daten, "", g)
            if png is None:
                if art not in KEIN_BILD:
                    s.unlesbar.add(k)
                    s.merke(k)
                    return
                continue
            if sitzungen.lebt(s) and sitzungen.platz(s, len(png)):
                s.vorschauen[(k, g)] = png
                if g == 360:
                    s.merke(k)
    if not mit_pdf or k in s.anzeigen or not sitzungen.lebt(s):
        return
    if art in BUERO:
        pdf = buero_pdf(daten)
        if not pdf or not sitzungen.lebt(s) or not sitzungen.platz(s, len(pdf)):
            return
        s.anzeigen[k] = pdf
        for g in (360, 1100):                      # LibreOffice-Seite ersetzt die Text-Vorschau
            png = _pdf_seite(pdf, 1, groesse=g)
            if png and sitzungen.lebt(s):
                s.vorschauen[(k, g)] = png
        s.merke(k)
        if not s.texte.get(k):
            s.texte[k] = volltext(pdf, "application/pdf")
            s.seiten[k] = seiten_text(pdf)
    elif art not in ("pdf",) and art not in KEIN_BILD:
        pdf = anzeige_pdf(daten)
        if pdf is None:
            s.unlesbar.add(k)
        elif sitzungen.lebt(s) and sitzungen.platz(s, len(pdf)):
            s.anzeigen[k] = pdf


def dok_schluessel(d):
    return (d.get("datum"), d.get("art_code"), d.get("beschreibung"), d.get("freitext"), len(d.get("dateien") or []))


def zuordnen(alt, neu):
    """J127 (34): alte -> neue Kennungen zweier Abfragen derselben Liste. Dokumente werden über Datum, Art,
    Beschreibung, Freitext und Zahl der Dateien zugeordnet, bei Gleichstand in ihrer Reihenfolge; Dateien über ihre
    Stelle im Dokument."""
    frei = {}
    for d in neu.get("dokumente") or []:
        frei.setdefault(dok_schluessel(d), []).append(d)
    out = {}
    for d in alt.get("dokumente") or []:
        kandidaten = frei.get(dok_schluessel(d))
        if not kandidaten:
            continue
        n = kandidaten.pop(0)
        for fa, fn in zip(d.get("dateien") or [], n.get("dateien") or []):
            out[fa["kennung"]] = fn["kennung"]
    return out


# ---------------------------------------------------------------- RAM-Ordner, LibreOffice, Zusammenfügen (J127 (35), (36))

import contextlib as _contextlib
import shutil as _shutil
import threading as _threading

_LO_SPERRE = _threading.Lock()     # ein LibreOffice-Profil verträgt nur eine Umwandlung zur Zeit
LO_PROFIL = "/dev/shm/johm-archiv-lo-profil"


@_contextlib.contextmanager
def ram_ordner():
    """Eigener Ordner im Arbeitsspeicher (/dev/shm, nur für den Dienst lesbar); wird immer gelöscht, auch bei Fehler."""
    import secrets
    pfad = os.path.join("/dev/shm", "johm-archiv-" + secrets.token_hex(8))
    os.mkdir(pfad, 0o700)
    try:
        yield pfad
    finally:
        _shutil.rmtree(pfad, ignore_errors=True)


def soffice():
    return _shutil.which("soffice") or _shutil.which("libreoffice")


BUERO_ENDUNG = {"docx": "docx", "xlsx": "xlsx", "odt": "odt", "ods": "ods", "rtf": "rtf"}


def buero_pdf(daten, endung=""):
    """J127 (35): Bürodatei mit LibreOffice in eine PDF; Datei nur kurz in einem RAM-Ordner. None ohne soffice
    oder bei Fehler."""
    prog = soffice()
    art = art_erkennen(daten)
    if not prog or art not in BUERO or not os.path.isdir("/dev/shm"):
        return None
    ext = BUERO_ENDUNG.get(art) or ("xls" if str(endung).upper() == "XLS" else "doc")
    beginn = time.monotonic()
    with _LO_SPERRE, ram_ordner() as ordner:
        ein = os.path.join(ordner, "dokument." + ext)
        with open(ein, "wb") as f:
            f.write(daten)
        try:
            subprocess.run([prog, "--headless", "--norestore", "--nolockcheck", "--nodefault",
                            "-env:UserInstallation=file://" + LO_PROFIL, "--convert-to", "pdf", "--outdir", ordner, ein],
                           capture_output=True, timeout=60, env={**os.environ, "HOME": ordner})
        except Exception as e:
            print("Archiv: LibreOffice " + type(e).__name__, flush=True)
            return None
        aus = os.path.join(ordner, "dokument.pdf")
        pdf = None
        if os.path.exists(aus):
            with open(aus, "rb") as f:
                pdf = f.read()
    protokoll("libreoffice", 1 if pdf else 0, len(pdf or b""), beginn)
    return pdf if pdf and pdf[:5] == b"%PDF-" else None


def pdf_zusammen(pdfs):
    """J127 (36): mehrere PDF zu einer; pdfunite im RAM-Ordner, sonst Seiten als Bilder zusammengesetzt."""
    pdfs = [p for p in pdfs if p]
    if len(pdfs) <= 1:
        return pdfs[0] if pdfs else None
    if _shutil.which("pdfunite") and os.path.isdir("/dev/shm"):
        with ram_ordner() as ordner:
            namen = []
            for i, p in enumerate(pdfs):
                n = os.path.join(ordner, f"{i:04d}.pdf")
                with open(n, "wb") as f:
                    f.write(p)
                namen.append(n)
            ziel = os.path.join(ordner, "alle.pdf")
            r = subprocess.run(["pdfunite", *namen, ziel], capture_output=True, timeout=120)
            if r.returncode == 0 and os.path.exists(ziel):
                with open(ziel, "rb") as f:
                    return f.read()
    from PIL import Image
    seiten = []
    for p in pdfs:
        for i in range(1, max(pdf_seiten(p), 1) + 1):
            png = _pdf_seite(p, i, dpi=150)
            if png:
                seiten.append(Image.open(io.BytesIO(png)).convert("RGB"))
    if not seiten:
        return None
    aus = io.BytesIO()
    seiten[0].save(aus, "PDF", save_all=True, append_images=seiten[1:], resolution=150.0)
    return aus.getvalue()


def zip_originale(dateien):
    """J127 (36): mehrere Originaldateien unverändert in einem ZIP (ohne Kompression); [(typ, daten), …]."""
    import zipfile
    aus = io.BytesIO()
    with zipfile.ZipFile(aus, "w", zipfile.ZIP_STORED) as z:
        for i, (typ, daten) in enumerate(dateien, 1):
            z.writestr(f"dokument-{i}.{ENDUNG.get(typ, 'bin').lower()}", daten)
    return aus.getvalue()
