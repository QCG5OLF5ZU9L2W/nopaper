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
import math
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


# ---------------------------------------------------------------- Eine verschlüsselte PDF (versand V17, V17a–d)

TEIL_MAX = 50 << 20                              # V17c: Teile zu höchstens 50 MB
TEIL_PLANUNG = 0.9                               # Platz für Wasserzeichen, Fußzeile und Verschlüsselung
ZEICHENBREITE = 0.6                              # Helvetica: Ziffern und a–e 0,556 em; mit Reserve, damit nichts abgeschnitten wird
VORGANG_ZEICHEN = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def vorgangsnummer():
    """V17 (4): z. B. „V-7K3F-Q9XZ“ – kennzeichnet die Ausgabe, nicht die Person."""
    z = "".join(secrets.choice(VORGANG_ZEICHEN) for _ in range(8))
    return f"V-{z[:4]}-{z[4:]}"


def pdf_name(i, n):
    """V17c: „Dokumente.pdf“ oder „Dokumente Teil 2 von 3.pdf“."""
    return "Dokumente.pdf" if n == 1 else f"Dokumente Teil {i} von {n}.pdf"


def _pdf_text(s):
    """Text für ein PDF-Literal mit Helvetica/WinAnsi: Klammern und Backslash maskiert, außerhalb cp1252 „?“."""
    roh = str(s).encode("cp1252", "replace")
    out = []
    for b in roh:
        c = chr(b)
        if c in "()\\":
            out.append("\\" + c)
        elif b < 32 or b > 126:
            out.append("\\%03o" % b)
        else:
            out.append(c)
    return "".join(out)


def _pdf_info_text(s):
    """Text für das Info-Verzeichnis als UTF-16BE mit BOM (Umlaute, beliebige Namen)."""
    return "<FEFF" + str(s).encode("utf-16-be").hex().upper() + ">"


def _umbrechen(text, breite):
    """Fußzeile für schmale Seiten in Zeilen zu höchstens `breite` Zeichen – zuerst an „ · “, lange Stücke
    (die Prüfsumme) hart. Breite Seiten: eine Zeile."""
    if len(text) <= breite:
        return [text]
    zeilen = []
    for stueck in text.split(" · "):
        while len(stueck) > breite:
            zeilen.append(stueck[:breite])
            stueck = stueck[breite:]
        if zeilen and len(zeilen[-1]) + 3 + len(stueck) <= breite and stueck:
            zeilen[-1] += " · " + stueck
        elif stueck:
            zeilen.append(stueck)
    return zeilen


def seiten_masse(pdf, lauf=None):
    """[(breite, hoehe, drehung)] je Seite in Punkten, mit pdfinfo; None bei Fehler."""
    import shutil
    import subprocess
    import archiv
    lauf = lauf or subprocess.run
    prog = shutil.which("pdfinfo")
    n = archiv.pdf_seiten(pdf)
    if not prog or not n:
        return None
    with archiv.ram_ordner() as ordner:
        ein = os.path.join(ordner, "ein.pdf")
        with open(ein, "wb") as f:
            f.write(pdf)
        r = lauf([prog, "-f", "1", "-l", str(n), ein], capture_output=True, timeout=60)
    text = (getattr(r, "stdout", b"") or b"").decode("latin-1")
    groesse = {int(m.group(1)): (float(m.group(2)), float(m.group(3)))
               for m in re.finditer(r"^Page\s+(\d+)\s+size:\s+([\d.]+)\s+x\s+([\d.]+)", text, re.M)}
    drehung = {int(m.group(1)): int(float(m.group(2))) % 360 for m in re.finditer(r"^Page\s+(\d+)\s+rot:\s+([-\d.]+)", text, re.M)}
    if sorted(groesse) != list(range(1, n + 1)):
        return None
    return [(groesse[i][0], groesse[i][1], drehung.get(i, 0)) for i in range(1, n + 1)]


def stempel_pdf(masse, diagonal, fuesse):
    """V17 (4), V17d: eine PDF mit je einer Seite pro Zielseite – diagonal ganz leicht das Wasserzeichen, unten klein die
    Fußzeile der Seite. Helvetica (eine der 14 Standardschriften, nicht eingebettet), Deckkraft 12 % mit „Multiply“,
    damit nichts vom Inhalt verdeckt wird. Die Seite wird so gebaut, wie man sie sieht (Drehung berücksichtigt)."""
    objekte = {1: "<< /Type /Catalog /Pages 2 0 R >>",
               3: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               4: "<< /Type /ExtGState /ca 0.12 /CA 0.12 /BM /Multiply >>",
               5: "<< /Type /ExtGState /ca 0.75 /CA 0.75 >>"}
    kinder = []
    nr = 6
    for (b, h, dreh), fuss in zip(masse, fuesse):
        # sichtbare Größe; für 90/270 vertauscht. Gezeichnet wird im Seitensystem, gedreht wie die Anzeige.
        sb, sh = (h, b) if dreh in (90, 270) else (b, h)
        diag_len = math.hypot(sb, sh)
        groesse_d = max(8.0, min(34.0, 0.8 * diag_len / (0.52 * max(len(diagonal), 1))))
        breite_d = 0.52 * groesse_d * len(diagonal)
        winkel = math.atan2(sh, sb)
        cx, cy = sb / 2, sh / 2
        cos, sin = math.cos(winkel), math.sin(winkel)
        x0 = cx - cos * breite_d / 2 + sin * groesse_d / 3
        y0 = cy - sin * breite_d / 2 - cos * groesse_d / 3
        groesse_f = max(3.5, min(6.0, 0.94 * sb / (ZEICHENBREITE * max(len(fuss), 1))))
        zeilen = _umbrechen(fuss, max(8, int(0.94 * sb / (ZEICHENBREITE * groesse_f))))
        # Abbildung sichtbares System -> Seitensystem
        abb = {0: "1 0 0 1 0 0", 90: f"0 1 -1 0 {b} 0", 180: f"-1 0 0 -1 {b} {h}", 270: f"0 -1 1 0 0 {h}"}[dreh]
        inhalt = (f"q {abb} cm "
                  f"q /G1 gs 0.25 g BT /F1 {groesse_d:.2f} Tf {cos:.5f} {sin:.5f} {-sin:.5f} {cos:.5f} {x0:.2f} {y0:.2f} Tm "
                  f"({_pdf_text(diagonal)}) Tj ET Q "
                  + "".join(f"q /G2 gs 0.35 g BT /F1 {groesse_f:.2f} Tf "
                            f"{max(1.0, (sb - ZEICHENBREITE * groesse_f * len(z)) / 2):.2f} "
                            f"{max(2.0, groesse_f * 0.6) + (len(zeilen) - 1 - n) * groesse_f * 1.15:.2f} Td "
                            f"({_pdf_text(z)}) Tj ET Q " for n, z in enumerate(zeilen))
                  + "Q").encode("latin-1")
        objekte[nr] = (f"<< /Length {len(inhalt)} >>\nstream\n".encode("latin-1") + inhalt + b"\nendstream")
        objekte[nr + 1] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {b:.2f} {h:.2f}] /Rotate {dreh} "
                           f"/Resources << /Font << /F1 3 0 R >> /ExtGState << /G1 4 0 R /G2 5 0 R >> >> /Contents {nr} 0 R >>")
        kinder.append(f"{nr + 1} 0 R")
        nr += 2
    objekte[2] = f"<< /Type /Pages /Kids [{' '.join(kinder)}] /Count {len(kinder)} >>"
    aus = io.BytesIO()
    aus.write(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    lage = {}
    for i in sorted(objekte):
        lage[i] = aus.tell()
        o = objekte[i]
        aus.write(f"{i} 0 obj\n".encode() + (o if isinstance(o, bytes) else o.encode("latin-1")) + b"\nendobj\n")
    xref = aus.tell()
    groesste = max(objekte)
    aus.write(f"xref\n0 {groesste + 1}\n0000000000 65535 f \n".encode())
    for i in range(1, groesste + 1):
        aus.write((f"{lage[i]:010d} 00000 n \n" if i in lage else "0000000000 65535 f \n").encode())
    aus.write(f"trailer\n<< /Size {groesste + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return aus.getvalue()


def info_anhaengen(pdf, info):
    """V17 (4): Titel, Autor, Betreff, Stichwörter als Nachtrag (inkrementelle Aktualisierung) an eine PDF mit
    klassischer Querverweistabelle (so schreibt qpdf mit --object-streams=disable)."""
    start = pdf.rfind(b"startxref")
    m_alt = re.search(rb"startxref\s+(\d+)", pdf[start:])
    t = pdf.rfind(b"trailer", 0, start)
    if start < 0 or not m_alt or t < 0:
        raise ValueError("keine klassische Querverweistabelle")
    trailer = pdf[t:start]
    groesse = int(re.search(rb"/Size\s+(\d+)", trailer).group(1))
    wurzel = re.search(rb"/Root\s+(\d+\s+\d+\s+R)", trailer).group(1)
    kennung = re.search(rb"/ID\s*(\[[^\]]*\])", trailer)
    werte = " ".join(f"/{k} {_pdf_info_text(v)}" for k, v in info.items())
    basis = pdf if pdf.endswith(b"\n") else pdf + b"\n"
    obj = f"{groesse} 0 obj\n<< {werte} /Producer (johm) >>\nendobj\n".encode("latin-1")
    lage = len(basis)
    xref = lage + len(obj)
    nachtrag = (obj + f"xref\n0 1\n0000000000 65535 f \n{groesse} 1\n{lage:010d} 00000 n \n".encode()
                + b"trailer\n<< /Size " + str(groesse + 1).encode() + b" /Root " + wurzel + b" /Info "
                + f"{groesse} 0 R".encode() + b" /Prev " + m_alt.group(1)
                + ((b" /ID " + kennung.group(1)) if kennung else b"") + b" >>\nstartxref\n" + str(xref).encode() + b"\n%%EOF\n")
    return basis + nachtrag


def qpdf_meldung(r, ordner):
    """J130 (33): letzte nicht leere Zeile der Meldung von qpdf, Pfade des RAM-Ordners durch „…“ ersetzt, höchstens
    200 Zeichen – für das Protokoll, ohne Inhalte."""
    roh = getattr(r, "stderr", b"") or b""
    text = roh.decode("utf-8", "replace") if isinstance(roh, bytes) else str(roh)
    zeilen = [z.strip() for z in text.splitlines() if z.strip()]
    if not zeilen:
        return ""
    z = zeilen[-1].replace(ordner, "…")
    z = re.sub(r"/dev/shm/[^\s:/]+", "…", z)
    return z[:200]


def ausgabe_pdf(pdf, diagonal, fuesse, info, passwort, lauf=None):
    """V17: Wasserzeichen und Fußzeilen über jede Seite legen (qpdf --overlay), Eigenschaften setzen, mit AES-256
    verschlüsseln (Passwort zum Öffnen, ohne Einschränkungen; das zweite Passwort ist zufällig und wird verworfen).
    Nur im RAM-Ordner. Fehler: Fehler mit Code für die MFA."""
    import shutil
    import subprocess
    import archiv
    lauf = lauf or subprocess.run
    prog = shutil.which("qpdf")
    beginn = time.monotonic()
    if not prog:
        protokoll("pdf", 0, len(pdf), beginn, "QPDF_FEHLT")
        raise Fehler(503, "Die PDF kann nicht verschlüsselt werden: das Programm qpdf fehlt auf dem Server "
                          "(apt install qpdf). Es wurde nichts bereitgestellt.", "QPDF_FEHLT")
    masse = seiten_masse(pdf)
    if not masse or len(masse) != len(fuesse):
        protokoll("pdf", 0, len(pdf), beginn, "SEITEN")
        raise Fehler(500, "Die Seiten der PDF ließen sich nicht lesen; es wurde nichts bereitgestellt.", "PDF_SEITEN")
    umgebung = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    with archiv.ram_ordner() as ordner:
        ein, stempel, mitte, info_pdf, aus = (os.path.join(ordner, n) for n in
                                              ("ein.pdf", "stempel.pdf", "mitte.pdf", "info.pdf", "aus.pdf"))
        with open(ein, "wb") as f:
            f.write(pdf)
        with open(stempel, "wb") as f:
            f.write(stempel_pdf(masse, diagonal, fuesse))
        r = lauf([prog, "--object-streams=disable", ein, "--overlay", stempel, "--to=1-z", "--from=1-z", "--", mitte],
                 capture_output=True, timeout=300, env={**umgebung, "TMPDIR": ordner})
        if getattr(r, "returncode", 1) not in (0, 3) or not os.path.exists(mitte):
            meldung = qpdf_meldung(r, ordner)
            protokoll("pdf", 0, len(pdf), beginn, "QPDF_OVERLAY_" + str(getattr(r, "returncode", "?"))
                      + (": " + meldung if meldung else ""))
            raise Fehler(500, "Das Wasserzeichen ließ sich nicht setzen; es wurde nichts bereitgestellt.", "PDF_STEMPEL")
        with open(mitte, "rb") as f:
            zwischen = f.read()
        with open(info_pdf, "wb") as f:
            f.write(info_anhaengen(zwischen, info))
        eigner = secrets.token_urlsafe(24)
        r = lauf([prog, "--encrypt", passwort, eigner, "256", "--", info_pdf, aus],
                 capture_output=True, timeout=300, env={**umgebung, "TMPDIR": ordner})
        daten = None
        if getattr(r, "returncode", 1) in (0, 3) and os.path.exists(aus):
            with open(aus, "rb") as f:
                daten = f.read()
        meldung = qpdf_meldung(r, ordner)
    if not daten or daten[:5] != b"%PDF-" or b"/Encrypt" not in daten:
        protokoll("pdf", 0, len(pdf), beginn, "QPDF_VERSCHLUESSELN" + (": " + meldung if meldung else ""))
        raise Fehler(500, "Die PDF ließ sich nicht verschlüsseln; es wurde nichts bereitgestellt.", "PDF_VERSCHLUESSELN")
    protokoll("pdf verschlüsselt", len(fuesse), len(daten), beginn)
    return daten


def teile_planen(einheiten, grenze=None):
    """V17c: einheiten = [(größe in Byte, seiten)] je Dokument in Reihenfolge. Ergebnis: Teile als Listen von
    (index, erste_seite, letzte_seite) – an Dokumentgrenzen; ein Dokument wird nur über Seiten geteilt, wenn es allein
    größer ist als die Grenze (geschätzt über die mittlere Größe je Seite)."""
    ziel = (grenze or TEIL_MAX) * TEIL_PLANUNG
    teile, aktuell, summe = [], [], 0
    for i, (groesse, seiten) in enumerate(einheiten):
        if groesse > ziel and seiten > 1:
            if aktuell:
                teile.append(aktuell)
                aktuell, summe = [], 0
            je = max(1, int(ziel // max(1, groesse / seiten)))
            for a in range(1, seiten + 1, je):
                teile.append([(i, a, min(seiten, a + je - 1))])
            continue
        if aktuell and summe + groesse > ziel:
            teile.append(aktuell)
            aktuell, summe = [], 0
        aktuell.append((i, 1, seiten))
        summe += groesse
    if aktuell:
        teile.append(aktuell)
    return teile


def seiten_auswaehlen(pdf, erste, letzte, lauf=None):
    """Seiten erste..letzte einer PDF als neue PDF (qpdf --pages), für Dokumente über der Grenze."""
    import shutil
    import subprocess
    import archiv
    lauf = lauf or subprocess.run
    prog = shutil.which("qpdf")
    with archiv.ram_ordner() as ordner:
        ein, aus = os.path.join(ordner, "ein.pdf"), os.path.join(ordner, "aus.pdf")
        with open(ein, "wb") as f:
            f.write(pdf)
        r = lauf([prog, "--empty", "--pages", ein, f"{erste}-{letzte}", "--", aus], capture_output=True, timeout=300,
                 env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TMPDIR": ordner})
        if getattr(r, "returncode", 1) not in (0, 3) or not os.path.exists(aus):
            meldung = qpdf_meldung(r, ordner)
            protokoll("pdf teilen", 0, len(pdf), None, "QPDF_" + str(getattr(r, "returncode", "?")) + (": " + meldung if meldung else ""))
            raise Fehler(500, "Ein großes Dokument ließ sich nicht teilen; es wurde nichts bereitgestellt.", "PDF_TEILEN")
        with open(aus, "rb") as f:
            return f.read()


def vermerk_vorgang(vorgang, teil, n, kennung, sha_teil, originale):
    """V17 (5), V17c, V17d: was zur Ausgabe gehört – Vorgang, Teil, Paket, SHA-256 des Teils und der Originale; ohne
    Person, Link, Code oder Passwort (die Person ergibt sich über das Paket im Spiegel)."""
    print(f"Versand: vorgang {vorgang} teil {teil}/{n} · paket {kennung} · sha256 {sha_teil} · originale "
          + ",".join(originale), flush=True)


# ---------------------------------------------------------------- Gokapi

def _oeffner(cfg):
    tls = ssl.create_default_context(cafile=cfg["ca_datei"]) if cfg.get("ca_datei") else ssl.create_default_context()
    return build_opener(ProxyHandler({}), HTTPSHandler(context=tls))


def multipart(felder, datei_name, datei, typ="application/zip"):
    grenze = "johm-" + uuid.uuid4().hex
    teile = []
    for k, v in felder:
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="file"; filename="{datei_name}"\r\n'
                 f"Content-Type: {typ}\r\n\r\n".encode() + datei + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode())
    return b"".join(teile), "multipart/form-data; boundary=" + grenze


def hochladen(cfg, paket, downloads, tage, code, oeffner=None, datei_name=ZIP_NAME, typ="application/zip"):
    """Genau ein Aufruf `POST /api/files/add` (J130 (1)). Liefert {"kennung", "link", "ablauf" (UTC, datetime)}."""
    beginn = time.monotonic()
    koerper, art = multipart([("allowedDownloads", str(downloads)), ("expiryDays", str(tage)), ("password", code)],
                             datei_name, paket, typ)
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


SQL_IDENT = ("SELECT nachname, namensvorsatz, vorname, geburtsdatum FROM patient "
             "WHERE patid_ext = %s AND geloescht = 0 LIMIT 1")


def identitaet(pid, verbindung=None):
    """J130 (37): Nachname (mit Vorsatz), Vorname, Geburtsdatum der Person im Spiegel; None, wenn nicht gefunden."""
    conn = verbindung or _verbindung()
    try:
        with conn.cursor() as q:
            q.execute(SQL_IDENT, (pid,))
            zeilen = q.fetchall()
    except Exception as e:
        protokoll("identität", 0, code=type(e).__name__)
        raise Fehler(503, "Kartei nicht lesbar.", "SPIEGEL_FEHLER") from None
    finally:
        if verbindung is None:
            conn.close()
    if not zeilen:
        return None
    nachname, vorsatz, vorname, geb = zeilen[0]
    geb = geb.isoformat()[:10] if hasattr(geb, "isoformat") else (str(geb)[:10] if geb else "")
    return {"nachname": " ".join(str(x).strip() for x in (vorsatz, nachname) if x and str(x).strip()),
            "vorname": str(vorname or "").strip(), "geburtsdatum": geb}


def vornamen_passen(gelesen, spiegel):
    """J130 (42): Rufname aus mehreren Vornamen – passt, wenn alle gelesenen Vornamen unter denen im Spiegel sind
    oder umgekehrt (Bindestrich wie Leerzeichen, Schreibweise wie johp.woerter)."""
    import johp
    a, b = set(johp.woerter(gelesen).split()), set(johp.woerter(spiegel).split())
    return bool(a and b) and (a <= b or b <= a)


def zuordnung_bewerten(car, ident):
    """J130 (37): „passt“, „passt_nicht“ oder „keine“ – sicher heißt Barcode oder beide Modelle gleich (johp
    `einigkeit` barcode, sicher, bild). Bei „passt_nicht“ die gelesene Person (39), sonst nichts Gelesenes."""
    import johp
    stufe = johp.einigkeit(car)
    if stufe not in ("barcode", "sicher", "bild") or not ident:
        return {"ergebnis": "keine", "stufe": stufe}
    if stufe == "barcode":
        b = car.get("barcode") or {}
        gelesen = {"nachname": b.get("nachname", ""), "vorname": b.get("vorname", ""), "geburtsdatum": b.get("geburtsdatum", "")}
    else:
        w = next((e.get("werte") for e in car.get("leser", {}).values() if johp.person_von(e.get("werte"))), {}) or {}
        p = w.get("patient") if "patient" in w else w
        gelesen = {"nachname": p.get("nachname", ""), "vorname": p.get("vorname", ""), "geburtsdatum": p.get("geburtsdatum", "")}
    tag = lambda x: (johp.datum(x).isoformat() if johp.datum(x) else str(x or "")[:10])
    gleich = (johp.namenskern(gelesen["nachname"]) == johp.namenskern(ident["nachname"])
              and vornamen_passen(gelesen["vorname"], ident["vorname"])
              and tag(gelesen["geburtsdatum"]) == tag(ident["geburtsdatum"]))
    if gleich:
        return {"ergebnis": "passt", "stufe": stufe}
    d = johp.datum(gelesen["geburtsdatum"])
    return {"ergebnis": "passt_nicht", "stufe": stufe,
            "gelesen": {"name": f"{gelesen['nachname']}, {gelesen['vorname']}".strip(", "),
                        "geburtsdatum": d.strftime("%d.%m.%Y") if d else str(gelesen["geburtsdatum"] or "")}}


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
