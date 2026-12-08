# SPDX-License-Identifier: AGPL-3.0-or-later
"""J130: Versand der Auswahl über den Versanddienst (Gokapi, `versand/AGENTS.md`).

johm packt die ausgewählten Dokumente als eine ZIP-Datei, erzeugt je Paket einen Code (= SMS-Code, als Passwort in
Gokapi), lädt das Paket mit genau einem Aufruf `POST /api/files/add` hoch und schreibt Kennung, Link, Code und
Fristablauf in die Tabelle `versand` des Spiegels (J130 (9), (13), (17)). Vor jeder Mail prüft johm, ob ein gültiger
Code darin steht (J130 (11), (15)).

Nichts auf der Platte: ZIP und Code liegen nur im Arbeitsspeicher der laufenden Anfrage. Das Protokoll nennt Aktion,
Anzahl, Bytes, Dauer, HTTP-Status und Fehlercode, nie Link, Code, Dateinamen oder Person (J130 (6), (12)).
"""
import datetime as dt
import io
import json
import os
import re
import secrets
import ssl
import time
import uuid
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener

import appointments
import stamm

LAENGE = 12                                     # J130 (2)
# J130 (8): ohne leicht verwechselbare Zeichen (0/O/o, 1/l/I/i)
ZEICHEN = {"ziffern": "23456789", "klein": "abcdefghjkmnpqrstuvwxyz", "gross": "ABCDEFGHJKLMNPQRSTUVWXYZ",
           "sonder": "#+=?!%&*"}
VORGABE = {"downloads": 1, "tage": 7, "zeichen": ["ziffern", "klein", "gross"], "laenge": LAENGE, "kopf": []}
KOPF_ZEILEN, KOPF_ZEICHEN = 4, 120                # J131 (12): Kopf des Abholscheins
LAENGE_MIN, LAENGE_MAX = 8, 32                   # J130 (30): Gokapi MIN_LENGTH_PASSWORD=8, Spiegel code VARCHAR(32)
MAX_PAKET = 500 << 20
ZIP_NAME = "Dokumente.zip"                      # neutraler Name (versand/AGENTS.md Abschnitt 5, V9)
SQL_NEU = ("INSERT INTO versand (kennung, patid_ext, link, code, angelegt, gueltig_bis) "
           "VALUES (%s, %s, %s, %s, UTC_TIMESTAMP(), %s)")
SQL_CODES = "SELECT code FROM versand WHERE gueltig_bis > UTC_TIMESTAMP()"
SQL_PAKETE = ("SELECT kennung, angelegt, gueltig_bis, link, code FROM versand WHERE patid_ext = %s AND gueltig_bis > UTC_TIMESTAMP() "
              "ORDER BY angelegt DESC LIMIT 50")
WARNUNG = ("Diese Mail enthält einen gültigen Abholcode. Der Code darf nicht per Mail verschickt werden.\n"
           "Wer diese Mail liest, kann die Dokumente abholen. Trotzdem senden? Zum Senden JA! eingeben.")
UNGEPRUEFT = ("Ob diese Mail einen gültigen Abholcode enthält, ließ sich nicht prüfen (Kartei nicht erreichbar).\n"
              "Trotzdem senden? Zum Senden JA! eingeben.")


class Fehler(Exception):
    def __init__(self, status, text, code=""):
        super().__init__(text)
        self.status, self.text, self.code = status, text, code


class CodeInMail(Exception):
    """J130 (15): gültiger Code in einer Mail (oder Prüfung nicht möglich); Senden nur nach „JA!“."""

    def __init__(self, text):
        super().__init__(text)
        self.text = text


def protokoll(aktion, anzahl="-", byte="-", beginn=None, code=""):
    ms = int((time.monotonic() - beginn) * 1000) if beginn else 0
    print(f"Versand: {aktion} {anzahl} · {byte} B · {ms} ms" + (f" · {code}" if code else ""), flush=True)


# ---------------------------------------------------------------- Einstellungen

def regeln(cfg=None):
    """J130 (2), (3), (30): Zahl der Downloads, Frist in Tagen, Zeichenarten und Länge des Codes aus /johm/admin
    (`versand_regeln`); Ungültiges fällt auf die Vorgabe."""
    if cfg is None:
        try:
            cfg = appointments.settings()
        except Exception:
            cfg = {}
    r = cfg.get("versand_regeln") if isinstance(cfg.get("versand_regeln"), dict) else {}
    out = dict(VORGABE)
    if type(r.get("downloads")) is int and 1 <= r["downloads"] <= 10:
        out["downloads"] = r["downloads"]
    if type(r.get("tage")) is int and 1 <= r["tage"] <= 90:
        out["tage"] = r["tage"]
    z = r.get("zeichen")
    if isinstance(z, list) and z and all(x in ZEICHEN for x in z):
        out["zeichen"] = [x for x in ZEICHEN if x in z]
    n = r.get("laenge")
    if type(n) is int and max(LAENGE_MIN, len(out["zeichen"])) <= n <= LAENGE_MAX:
        out["laenge"] = n
    k = r.get("kopf")
    if isinstance(k, list) and len(k) <= KOPF_ZEILEN and all(isinstance(x, str) and len(x) <= KOPF_ZEICHEN for x in k):
        out["kopf"] = [x.strip() for x in k if x.strip()]
    return out


def regeln_pruefen(r):
    """Für admin.validate: ValueError mit Satz für die Administration."""
    if not isinstance(r, dict):
        raise ValueError("Versand: Einstellungen ungültig.")
    if type(r.get("downloads", 1)) is not int or not 1 <= r.get("downloads", 1) <= 10:
        raise ValueError("Versand: Zahl der Downloads zwischen 1 und 10.")
    if type(r.get("tage", 7)) is not int or not 1 <= r.get("tage", 7) <= 90:
        raise ValueError("Versand: Frist zwischen 1 und 90 Tagen.")
    z = r.get("zeichen", VORGABE["zeichen"])
    if not isinstance(z, list) or not z or not all(x in ZEICHEN for x in z) or len(set(z)) != len(z):
        raise ValueError("Versand: mindestens eine Zeichenart für den Code wählen.")
    n = r.get("laenge", LAENGE)
    if type(n) is not int or not LAENGE_MIN <= n <= LAENGE_MAX:
        raise ValueError(f"Versand: Länge des Codes zwischen {LAENGE_MIN} und {LAENGE_MAX} Zeichen.")
    if n < len(z):
        raise ValueError("Versand: Der Code muss mindestens so lang sein wie die Zahl der gewählten Zeichenarten.")
    k = r.get("kopf", [])
    if not isinstance(k, list) or len(k) > KOPF_ZEILEN or not all(isinstance(x, str) and len(x) <= KOPF_ZEICHEN and "\n" not in x for x in k):
        raise ValueError(f"Versand: Kopf des Abholscheins höchstens {KOPF_ZEILEN} Zeilen zu je {KOPF_ZEICHEN} Zeichen.")
    return True


def einstellungen():
    """Abschnitt `versand` in kalender.json: `adresse` (https://…), optional `ca_datei`; der API-Schlüssel als
    Credential `versand-johm`. Fehlt eines, ist der Versand nicht eingerichtet."""
    try:
        cfg = appointments.settings().get("versand")
    except Exception:
        cfg = None
    if not isinstance(cfg, dict) or not str(cfg.get("adresse") or "").startswith("https://"):
        return None
    try:
        schluessel = (Path(os.environ.get("CREDENTIALS_DIRECTORY", "/nonexistent")) / "versand-johm").read_text().strip()
    except OSError:
        return None
    if not schluessel:
        return None
    return {"adresse": str(cfg["adresse"]).rstrip("/"), "ca_datei": cfg.get("ca_datei"), "schluessel": schluessel}


# ---------------------------------------------------------------- Code, Dateinamen, ZIP

def code_erzeugen(zeichen=None, laenge=LAENGE):
    """J130 (2): kryptographisch sicherer Zufall; jede gewählte Zeichenart kommt mindestens einmal vor."""
    arten = [ZEICHEN[z] for z in (zeichen or VORGABE["zeichen"])]
    alle = "".join(arten)
    zeichenfolge = [secrets.choice(a) for a in arten] + [secrets.choice(alle) for _ in range(laenge - len(arten))]
    for i in range(len(zeichenfolge) - 1, 0, -1):          # Fisher-Yates mit secrets
        j = secrets.randbelow(i + 1)
        zeichenfolge[i], zeichenfolge[j] = zeichenfolge[j], zeichenfolge[i]
    return "".join(zeichenfolge)


def _sauber(text):
    t = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(text or ""))
    return " ".join(t.split())[:60].strip(" .") or "Dokument"


def dateinamen(dokumente):
    """`JJJJ-MM-TT Art.endung` je Datei (versand/AGENTS.md Abschnitt 4 Punkt 4); gleiche Namen bekommen „ (2)“ …
    dokumente: [(datum, art, endung)] in der Reihenfolge der Dateien."""
    belegt, out = {}, []
    for datum, art, endung in dokumente:
        basis = (str(datum or "")[:10] + " " + _sauber(art)).strip()
        endung = re.sub(r"[^A-Za-z0-9]", "", str(endung or "")).lower()[:8] or "bin"
        name = f"{basis}.{endung}"
        n = belegt.get(name.casefold(), 0) + 1
        belegt[name.casefold()] = n
        out.append(name if n == 1 else f"{basis} ({n}).{endung}")
    return out



# ---------------------------------------------------------------- PDF/A (J130 (20)–(29))

ICC_ORTE = ("/usr/share/color/icc/ghostscript/srgb.icc", "/usr/share/ghostscript/iccprofiles/srgb.icc",
            "/usr/share/ghostscript/*/iccprofiles/srgb.icc", "/usr/share/color/icc/sRGB.icc")
PDFA_DEF = """%!
/ICCProfile ({icc}) def
[/_objdef {{icc_PDFA}} /type /stream /OBJ pdfmark
[{{icc_PDFA}} << /N 3 >> /PUT pdfmark
[{{icc_PDFA}} ICCProfile (r) file /PUT pdfmark
[/_objdef {{OutputIntent_PDFA}} /type /dict /OBJ pdfmark
[{{OutputIntent_PDFA}} << /Type /OutputIntent /S /GTS_PDFA1 /DestOutputProfile {{icc_PDFA}} /OutputConditionIdentifier (sRGB) >> /PUT pdfmark
[{{Catalog}} << /OutputIntents [ {{OutputIntent_PDFA}} ] >> /PUT pdfmark
"""


def icc_profil():
    """sRGB-Profil für den OutputIntent der PDF/A (liegt Ghostscript bei); None, wenn keines gefunden wird."""
    import glob
    for muster in ICC_ORTE:
        for pfad in sorted(glob.glob(muster)):
            if os.path.isfile(pfad) and re.fullmatch(r"[A-Za-z0-9_./+-]+", pfad):
                return pfad
    return None


def pdfa(pdf, lauf=None):
    """J130 (26), (28): eine PDF mit Ghostscript nach PDF/A-2b umschreiben, nur im RAM-Ordner. None, wenn Ghostscript
    oder das Profil fehlt, Ghostscript scheitert oder das Ergebnis keine PDF/A-Kennung trägt."""
    import shutil
    import subprocess
    import archiv
    lauf = lauf or subprocess.run
    prog, icc = shutil.which("gs"), icc_profil()
    beginn = time.monotonic()
    if not pdf or pdf[:5] != b"%PDF-" or not prog or not icc or not os.path.isdir("/dev/shm"):
        protokoll("pdfa", 0, len(pdf or b""), beginn, "GS_FEHLT" if not (prog and icc) else "EINGABE")
        return None
    with archiv.ram_ordner() as ordner:
        ein, aus, defs = (os.path.join(ordner, n) for n in ("ein.pdf", "aus.pdf", "pdfa_def.ps"))
        with open(ein, "wb") as f:
            f.write(pdf)
        with open(defs, "w", encoding="ascii") as f:
            f.write(PDFA_DEF.format(icc=icc))
        try:
            r = lauf([prog, "-q", "-dPDFA=2", "-dBATCH", "-dNOPAUSE", "-dNOOUTERSAVE", "-dPDFACompatibilityPolicy=1",
                      "-sColorConversionStrategy=RGB", "-sDEVICE=pdfwrite", "--permit-file-read=" + icc,
                      "-sOutputFile=" + aus, defs, ein],
                     capture_output=True, timeout=300, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                                                            "HOME": ordner, "TMPDIR": ordner})
        except Exception as e:
            protokoll("pdfa", 0, len(pdf), beginn, type(e).__name__)
            return None
        daten = None
        if getattr(r, "returncode", 1) == 0 and os.path.exists(aus):
            with open(aus, "rb") as f:
                daten = f.read()
    if not daten or daten[:5] != b"%PDF-" or b"pdfaid:part" not in daten:
        protokoll("pdfa", 0, len(pdf), beginn, "GS_" + str(getattr(r, "returncode", "?")) if not daten else "KEIN_PDFA")
        return None
    protokoll("pdfa", 1, len(daten), beginn)
    return daten


def text_pdf(daten, lauf=None):
    """J130 (26): Textdatei (UTF-8 oder Windows-1252, J127 (32)) über LibreOffice in eine PDF; nur im RAM-Ordner."""
    import subprocess
    import archiv
    lauf = lauf or subprocess.run
    prog = archiv.soffice()
    beginn = time.monotonic()
    if not prog or not os.path.isdir("/dev/shm"):
        protokoll("text-pdf", 0, len(daten), beginn, "SOFFICE_FEHLT")
        return None
    with archiv._LO_SPERRE, archiv.ram_ordner() as ordner:
        ein = os.path.join(ordner, "dokument.txt")
        with open(ein, "w", encoding="utf-8", newline="\n") as f:
            f.write(archiv.text_lesen(daten).replace("\r\n", "\n"))
        try:
            lauf([prog, "--headless", "--norestore", "--nolockcheck", "--nodefault",
                  "-env:UserInstallation=file://" + archiv.LO_PROFIL, "--infilter=Text (encoded):UTF8,LF,,de-DE,",
                  "--convert-to", "pdf", "--outdir", ordner, ein],
                 capture_output=True, timeout=60, env={**os.environ, "HOME": ordner, "TMPDIR": ordner})
        except Exception as e:
            protokoll("text-pdf", 0, len(daten), beginn, type(e).__name__)
            return None
        aus = os.path.join(ordner, "dokument.pdf")
        pdf = None
        if os.path.exists(aus):
            with open(aus, "rb") as f:
                pdf = f.read()
    ok = bool(pdf) and pdf[:5] == b"%PDF-"
    protokoll("text-pdf", 1 if ok else 0, len(pdf or b""), beginn)
    return pdf if ok else None

def zip_bauen(dateien):
    """dateien: [(name, bytes)] → ZIP ohne Kompression, Inhalte Byte für Byte (V8)."""
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", compression=zipfile.ZIP_STORED) as z:
        for name, daten in dateien:
            info = zipfile.ZipInfo(name, date_time=time.localtime()[:6])
            info.compress_type = zipfile.ZIP_STORED
            z.writestr(info, daten)
    return puffer.getvalue()


# ---------------------------------------------------------------- Gokapi

def _oeffner(cfg):
    tls = ssl.create_default_context(cafile=cfg["ca_datei"]) if cfg.get("ca_datei") else ssl.create_default_context()
    return build_opener(ProxyHandler({}), HTTPSHandler(context=tls))


def multipart(felder, datei_name, datei):
    grenze = "johm-" + uuid.uuid4().hex
    teile = []
    for k, v in felder:
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="file"; filename="{datei_name}"\r\n'
                 f"Content-Type: application/zip\r\n\r\n".encode() + datei + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode())
    return b"".join(teile), "multipart/form-data; boundary=" + grenze


def hochladen(cfg, paket, downloads, tage, code, oeffner=None):
    """Genau ein Aufruf `POST /api/files/add` (J130 (1)). Liefert {"kennung", "link", "ablauf" (UTC, datetime)}."""
    beginn = time.monotonic()
    koerper, art = multipart([("allowedDownloads", str(downloads)), ("expiryDays", str(tage)), ("password", code)],
                             ZIP_NAME, paket)
    anfrage = Request(cfg["adresse"] + "/api/files/add", data=koerper, method="POST",
                      headers={"apikey": cfg["schluessel"], "Content-Type": art, "Accept": "application/json"})
    try:
        with (oeffner or _oeffner(cfg)).open(anfrage, timeout=300) as antwort:
            status = antwort.status
            daten = json.loads(antwort.read(1 << 20))
    except HTTPError as e:
        protokoll("hochladen", 0, len(paket), beginn, f"HTTP_{e.code}")
        if e.code in (401, 403):
            raise Fehler(502, "Der Versanddienst lehnt den Schlüssel von johm ab.", "VERSAND_SCHLUESSEL") from None
        if e.code == 400:
            raise Fehler(502, "Der Versanddienst hat das Paket abgelehnt (zu groß?).", "VERSAND_ABGELEHNT") from None
        raise Fehler(503, "Versanddienst nicht erreichbar.", f"HTTP_{e.code}") from None
    except (URLError, OSError, ValueError) as e:
        protokoll("hochladen", 0, len(paket), beginn, type(e).__name__)
        raise Fehler(503, "Versanddienst nicht erreichbar.", "VERSAND_NICHT_ERREICHBAR") from None
    info = (daten or {}).get("FileInfo") or {}
    kennung, link, ablauf = str(info.get("Id") or ""), str(info.get("UrlDownload") or ""), info.get("ExpireAt")
    if (daten or {}).get("Result") != "OK" or not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", kennung) \
            or not link.startswith("https://") or type(ablauf) is not int or not info.get("IsPasswordProtected"):
        protokoll("hochladen", 0, len(paket), beginn, "ANTWORT_UNGUELTIG")
        raise Fehler(502, "Der Versanddienst hat unerwartet geantwortet.", "VERSAND_ANTWORT")
    protokoll("hochladen", 1, len(paket), beginn, f"HTTP_{status}")
    return {"kennung": kennung, "link": link,
            "ablauf": dt.datetime.fromtimestamp(ablauf, dt.timezone.utc).replace(tzinfo=None)}


# ---------------------------------------------------------------- Spiegel (J130 (9), (13), (17))

def _verbindung():
    cfg = stamm.settings()
    if not cfg:
        raise Fehler(503, "Spiegel nicht eingerichtet.", "SPIEGEL_FEHLT")
    try:
        return stamm.connect(cfg)
    except Exception as e:
        raise Fehler(503, "Kartei nicht erreichbar.", type(e).__name__) from None


def vermerken(pid, paket, code, verbindung=None):
    beginn = time.monotonic()
    conn = verbindung or _verbindung()
    try:
        with conn.cursor() as q:
            q.execute(SQL_NEU, (paket["kennung"], pid, paket["link"], code, paket["ablauf"]))
        conn.commit()
    except Exception as e:
        protokoll("vermerken", 0, beginn=beginn, code=type(e).__name__)
        raise Fehler(503, "Das Paket konnte nicht in der Kartei vermerkt werden. Bitte erneut versenden.",
                     "SPIEGEL_SCHREIBEN") from None
    finally:
        if verbindung is None:
            conn.close()
    protokoll("vermerken", 1, beginn=beginn)


def _datum(wert):
    if isinstance(wert, str):
        wert = dt.datetime.fromisoformat(wert)
    return wert.replace(tzinfo=dt.timezone.utc) if isinstance(wert, dt.datetime) else None


def pakete(pid, verbindung=None):
    """J130 (18): gültige Pakete einer Person, neueste zuerst."""
    beginn = time.monotonic()
    conn = verbindung or _verbindung()
    try:
        with conn.cursor() as q:
            q.execute(SQL_PAKETE, (pid,))
            zeilen = q.fetchall()
    except Exception as e:
        protokoll("pakete", 0, beginn=beginn, code=type(e).__name__)
        raise Fehler(503, "Kartei nicht lesbar.", "SPIEGEL_FEHLER") from None
    finally:
        if verbindung is None:
            conn.close()
    protokoll("pakete", len(zeilen), beginn=beginn)
    return [{"griff": griff(k), "angelegt": _datum(a), "bis": _datum(b), "link": str(l), "code": str(c)}
            for k, a, b, l, c in zeilen]


def griff(kennung):
    """Kurzer Verweis auf ein Paket für den Browser, ohne die Kennung (Teil des Links) zu zeigen."""
    import hashlib
    return hashlib.sha256(("johm-versand:" + str(kennung)).encode()).hexdigest()[:16]


def gueltige_codes(verbindung=None):
    conn = verbindung or _verbindung()
    try:
        with conn.cursor() as q:
            q.execute(SQL_CODES)
            return [str(z[0]) for z in q.fetchall() if z and z[0]]
    finally:
        if verbindung is None:
            conn.close()


# ---------------------------------------------------------------- Prüfung vor dem Senden (J130 (11), (15))

def _flach(text):
    return re.sub(r"[\s\-‐-―]+", "", str(text or "")).casefold()


def enthaelt_code(texte, codes):
    """Unabhängig von Groß- und Kleinschreibung, Leerzeichen und Bindestrichen."""
    flach = _flach("\n".join(str(t or "") for t in texte))
    return any(len(_flach(c)) >= 8 and _flach(c) in flach for c in codes)


def pruefen(texte, ja=None, codes=None):
    """Vor dem Senden: Steht ein gültiger Code in Betreff oder Text, CodeInMail – außer mit genau „JA!“.
    Ohne eingerichteten Spiegel gibt es keine Codes und nichts zu prüfen."""
    if ja == "JA!":
        protokoll("mail mit code bestätigt")
        return
    if codes is None:
        if not stamm.settings():
            return
        try:
            codes = gueltige_codes()
        except Exception as e:
            protokoll("pruefen", code=type(e).__name__)
            raise CodeInMail(UNGEPRUEFT) from None
    if enthaelt_code(texte, codes):
        protokoll("versand gesperrt")
        raise CodeInMail(WARNUNG)



# ---------------------------------------------------------------- Link per Mail, Abholschein (J131)

SQL_PERSON = ("SELECT titel, vorname, namensvorsatz, nachname, email FROM patient "
              "WHERE patid_ext = %s AND geloescht = 0 LIMIT 1")
ADRESSE = re.compile(r"[^@\s,;<>\"']{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}")


def person(pid, verbindung=None):
    """J131 (5), (9): Name für die Anrede („Titel Vorname Namensvorsatz Nachname“) und Mailadresse aus dem Spiegel."""
    conn = verbindung or _verbindung()
    try:
        with conn.cursor() as q:
            q.execute(SQL_PERSON, (pid,))
            zeilen = q.fetchall()
    except Exception as e:
        protokoll("person", 0, code=type(e).__name__)
        raise Fehler(503, "Kartei nicht lesbar.", "SPIEGEL_FEHLER") from None
    finally:
        if verbindung is None:
            conn.close()
    if not zeilen:
        return {"name": "", "email": ""}
    titel, vorname, vorsatz, nachname, mail = (str(x or "").strip() for x in zeilen[0])
    return {"name": " ".join(x for x in (titel, vorname, vorsatz, nachname) if x), "email": mail}


def ortszeit(utc):
    """Fristablauf (UTC aus dem Spiegel) in deutscher Ortszeit, z. B. „15.12.2026, 11:00 Uhr“."""
    from zoneinfo import ZoneInfo
    if not isinstance(utc, dt.datetime):
        return ""
    return utc.replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y, %H:%M Uhr")


def abrufe(n):
    return "einmal" if n == 1 else f"bis zu {n}-mal"


def texte(name, link, bis, downloads):
    """J131 (10): Betreff und Text aus der Vorlage (/johm/admin → Mailvorlagen) – derselbe Text für Mail und
    Abholschein; ein Platzhalter für den Code existiert nicht."""
    import wording
    wording.refresh()
    werte = {"name": name or "", "link": link, "bis": bis, "abrufe": abrufe(downloads)}
    text = wording.DE["vs_text"].format(**werte)
    if not name:                                     # ohne Namen: „Guten Tag ,“ vermeiden
        text = re.sub(r"Guten Tag\s+,", "Guten Tag,", text)
    return wording.DE["vs_subject"], text


def qr_svg(link):
    """J131 (3), (6): QR-Code als SVG mit python3-segno; "" wenn das Paket fehlt (dann ohne QR-Code)."""
    try:
        import segno
    except ImportError:
        return ""
    puffer = io.BytesIO()
    segno.make(link, error="m").save(puffer, kind="svg", scale=4, border=2, xmldecl=False, svgns=True, nl=False)
    return puffer.getvalue().decode("ascii")


def adresse_pruefen(an):
    an = str(an or "").strip()
    if len(an) > 254 or not ADRESSE.fullmatch(an):
        raise Fehler(400, "Bitte genau eine gültige Mailadresse eingeben.", "ADRESSE_UNGUELTIG")
    return an


def postfaecher(user):
    """J131 (8): die Postfächer, die dieses Konto bearbeiten darf, in der Reihenfolge der Startseite."""
    import boxes
    return [b for b in boxes.catalog().values() if boxes.allowed(user, b)]


def mail_senden(box, an, betreff, text):
    """J131 (1), (8): eine neue Mail aus dem Postfach `box` an genau eine Adresse, Kopie in dessen „Gesendet“.
    Rückgabe der Absender; Fehler als Fehler mit Satz für die MFA."""
    import json as _json
    import smtplib
    from contextlib import closing
    from email import policy
    from email.message import EmailMessage
    from email.utils import formatdate, make_msgid
    import boxes
    import mail
    import outbound
    beginn = time.monotonic()
    pruefen([betreff, text])                          # J130 (11): auch hier keine gültigen Codes
    with boxes.use(box):
        cfg = _json.loads(boxes.credential("config"))
        kennwort = boxes.credential("password").rstrip("\r\n")
    msg = EmailMessage(policy=policy.SMTP)
    msg["From"], msg["To"], msg["Subject"] = cfg["sender"], an, betreff
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=cfg["sender"].rsplit("@", 1)[-1])
    msg.set_content(text + "\n")
    roh = msg.as_bytes()
    try:
        with closing(smtplib.SMTP(cfg.get("smtp_host") or cfg["host"], 587, timeout=60)) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(cfg["username"], kennwort)
            abgelehnt = smtp.sendmail(cfg["sender"], [an], roh)
    except smtplib.SMTPAuthenticationError:
        protokoll("mail", 0, beginn=beginn, code="SMTP_ANMELDUNG")
        raise Fehler(502, "Mailcow hat die SMTP-Anmeldung abgelehnt.", "SMTP_ANMELDUNG") from None
    except smtplib.SMTPRecipientsRefused:
        protokoll("mail", 0, beginn=beginn, code="EMPFAENGER")
        raise Fehler(400, "Mailcow hat die Adresse abgelehnt. Bitte prüfen.", "EMPFAENGER") from None
    except (smtplib.SMTPException, OSError) as e:
        protokoll("mail", 0, beginn=beginn, code=type(e).__name__)
        raise Fehler(502, "Versand unklar: Verbindung zu Mailcow unterbrochen. Bitte „Gesendet“ prüfen.", "SMTP") from None
    if abgelehnt:
        raise Fehler(400, "Mailcow hat die Adresse abgelehnt. Bitte prüfen.", "EMPFAENGER")
    hinweis = ""
    try:
        with boxes.use(box), mail.IMAPClient(cfg["host"], port=993, ssl=True, ssl_context=ssl.create_default_context(),
                                             timeout=40) as c:
            c.login(cfg["username"], kennwort)
            ziel = outbound.special(c, b"\\sent", {"sent", "gesendet", "sent items", "sent messages"})
            if not ziel or ziel == "INBOX":
                raise ValueError
            c.append(ziel, roh, flags=[b"\\Seen"])
    except Exception:
        hinweis = " Ablage in „Gesendet“ bitte in Mailcow prüfen."
    protokoll("link per mail gesendet", 1, len(roh), beginn)
    return cfg["sender"], hinweis
