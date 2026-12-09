#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests für J130 (Versenden über den Versanddienst). Gokapi, Spiegel und Archiv-Dienst sind Stellvertreter;
nur erfundene Personen und Dokumente."""
import asyncio
import contextlib
import datetime as dt
import email
import email.policy
import io
import json
import re
import sqlite3
import sys
import types
import unittest
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "quelle")]
EINST = {}
sys.modules.setdefault("appointments", types.SimpleNamespace(settings=lambda: dict(EINST)))
sys.modules.setdefault("reading", types.SimpleNamespace(query=None, analyse=None))   # für wording (J131)
# für johp (J130 (36)): ohne Modell – die Tests ersetzen johp.lesen
sys.modules.setdefault("mail", types.SimpleNamespace(HTTP=types.SimpleNamespace(open=None), API="http://127.0.0.1:11435", MODEL="qwen"))
import versand  # noqa: E402
import stamm  # noqa: E402

JETZT = dt.datetime(2026, 12, 8, 10, 0, 0)
STILL = contextlib.redirect_stdout(io.StringIO())


class Spiegel:
    """pymysql-artige Verbindung über SQLite für die Tabelle `versand` (Zeiten als Text, UTC)."""

    def __init__(self, jetzt=JETZT):
        self.db = sqlite3.connect(":memory:")
        self.jetzt = jetzt
        self.db.create_function("UTC_TIMESTAMP", 0, lambda: self.jetzt.strftime("%Y-%m-%d %H:%M:%S"))
        self.db.execute("CREATE TABLE versand (kennung TEXT PRIMARY KEY, patid_ext TEXT, link TEXT, code TEXT, "
                        "angelegt TEXT, gueltig_bis TEXT)")
        self.commits = 0
        self.zu = False
        self.fehler = None

    def cursor(self):
        spiegel = self

        class C:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def execute(self, sql, args=()):
                if spiegel.fehler:
                    raise spiegel.fehler
                werte = [a.strftime("%Y-%m-%d %H:%M:%S") if isinstance(a, dt.datetime) else a for a in args]
                self.zeilen = spiegel.db.execute(sql.replace("%s", "?"), werte).fetchall()

            def fetchall(self):
                return [tuple(dt.datetime.fromisoformat(v) if isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", v)
                              else v for v in z) for z in self.zeilen]
        return C()

    def commit(self):
        self.commits += 1

    def close(self):
        self.zu = True


class Code(unittest.TestCase):
    def test_laenge_zeichen_und_arten(self):
        for _ in range(200):
            c = versand.code_erzeugen(["ziffern", "klein", "gross"])
            self.assertEqual(len(c), 12)
            self.assertFalse(set(c) & set("0Oo1lIi"), c)
            self.assertTrue(any(x in versand.ZEICHEN["ziffern"] for x in c))
            self.assertTrue(any(x in versand.ZEICHEN["klein"] for x in c))
            self.assertTrue(any(x in versand.ZEICHEN["gross"] for x in c))

    def test_nur_ziffern_und_sonderzeichen(self):
        c = versand.code_erzeugen(["ziffern"])
        self.assertTrue(c.isdigit() and len(c) == 12)
        c = versand.code_erzeugen(["ziffern", "sonder"])
        self.assertTrue(set(c) <= set(versand.ZEICHEN["ziffern"] + versand.ZEICHEN["sonder"]))
        self.assertNotIn("-", versand.ZEICHEN["sonder"])     # Bindestriche zählen bei der Sperre nicht

    def test_jedes_paket_neu(self):
        self.assertEqual(len({versand.code_erzeugen() for _ in range(100)}), 100)


class Regeln(unittest.TestCase):
    def test_vorgabe(self):
        self.assertEqual(versand.regeln({}), {"downloads": 1, "tage": 7, "zeichen": ["ziffern", "klein", "gross"], "laenge": 12, "kopf": []})

    def test_aus_admin(self):
        r = versand.regeln({"versand_regeln": {"downloads": 2, "tage": 14, "zeichen": ["sonder", "ziffern"]}})
        self.assertEqual(r, {"downloads": 2, "tage": 14, "zeichen": ["ziffern", "sonder"], "laenge": 12, "kopf": []})

    def test_ungueltiges_faellt_auf_vorgabe(self):
        r = versand.regeln({"versand_regeln": {"downloads": 0, "tage": "7", "zeichen": ["emoji"]}})
        self.assertEqual(r, versand.VORGABE)

    def test_pruefen_fuer_admin(self):
        self.assertTrue(versand.regeln_pruefen({"downloads": 1, "tage": 30, "zeichen": ["ziffern"]}))
        for falsch in ({"downloads": 11}, {"tage": 0}, {"zeichen": []}, {"zeichen": ["ziffern", "ziffern"]}, []):
            with self.assertRaises(ValueError):
                versand.regeln_pruefen(falsch)

    def test_laenge_aus_admin(self):
        """J130 (30): 8 bis 32, mindestens so lang wie die Zahl der Zeichenarten; sonst die Vorgabe 12."""
        for n, soll in ((8, 8), (32, 32), (20, 20), (7, 12), (33, 12), ("16", 12), (True, 12)):
            self.assertEqual(versand.regeln({"versand_regeln": {"laenge": n}})["laenge"], soll, n)
        for n in (8, 20, 32):
            self.assertEqual(len(versand.code_erzeugen(["ziffern", "klein", "gross", "sonder"], n)), n)

    def test_laenge_pruefen_fuer_admin(self):
        self.assertTrue(versand.regeln_pruefen({"laenge": 8, "zeichen": ["ziffern", "klein", "gross", "sonder"]}))
        for falsch in ({"laenge": 7}, {"laenge": 33}, {"laenge": "12"}):
            with self.assertRaises(ValueError) as f:
                versand.regeln_pruefen(falsch)
            self.assertIn("8 und 32", str(f.exception))

    def test_versand_nimmt_die_eingestellte_laenge(self):
        web = (ROOT / "quelle" / "archiv_web.py").read_text(encoding="utf-8")
        self.assertIn('versand.code_erzeugen(r["zeichen"], r["laenge"])', web)
        js = (ROOT / "quelle" / "admin.js").read_text(encoding="utf-8")
        self.assertIn('zahl("Länge des Codes", "laenge", 8, 32)', js)

    def test_admin_validate_kennt_den_schluessel(self):
        import admin
        self.assertIn("versand_regeln", admin.EDITABLE)


class Paket(unittest.TestCase):
    def test_dateinamen(self):
        namen = versand.dateinamen([("2026-11-03", "Labor", "PDF"), ("2026-11-03", "Labor", "PDF"),
                                    ("2026-10-01", "Brief/Arzt: \"neu\"", "DOCX"), ("", "", "")])
        self.assertEqual(namen, ["2026-11-03 Labor.pdf", "2026-11-03 Labor (2).pdf", "2026-10-01 Brief Arzt neu.docx",
                                 "Dokument.bin"])

    def test_zip_unveraendert_ohne_kompression(self):
        inhalt = [("a.pdf", b"%PDF-1.4 Muster"), ("b.tif", bytes(range(256)) * 10)]
        z = zipfile.ZipFile(io.BytesIO(versand.zip_bauen(inhalt)))
        self.assertEqual([i.filename for i in z.infolist()], ["a.pdf", "b.tif"])
        self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()))
        self.assertEqual(z.read("b.tif"), inhalt[1][1])


class Antwort:
    def __init__(self, status, koerper):
        self.status, self.koerper = status, koerper

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def read(self, n=-1):
        return self.koerper


class Oeffner:
    def __init__(self, antwort=None, fehler=None):
        self.antwort, self.fehler, self.anfragen = antwort, fehler, []

    def open(self, anfrage, timeout=None):
        self.anfragen.append(anfrage)
        if self.fehler:
            raise self.fehler
        return self.antwort


def gokapi_ok(**mehr):
    info = {"Id": "AbCdEfGhIjKlMnOpQrStUvWxYz012345", "UrlDownload": "https://abholung.example.org/d?id=AbCdEfGhIjKlMnOpQrStUvWxYz012345",
            "ExpireAt": 1765792800, "IsPasswordProtected": True, "Name": "Dokumente.zip"}
    info.update(mehr)
    return Antwort(200, json.dumps({"Result": "OK", "FileInfo": info, "IncludeFilename": False}).encode())


CFG = {"adresse": "https://abholung.example.org", "ca_datei": None, "schluessel": "geheimer-schluessel"}


class Hochladen(unittest.TestCase):
    def test_ein_aufruf_mit_feldern(self):
        o = Oeffner(gokapi_ok())
        with STILL:
            r = versand.hochladen(CFG, b"PK-paket", 1, 7, "Ab3dEf7hJk9M", oeffner=o)
        self.assertEqual(len(o.anfragen), 1)
        a = o.anfragen[0]
        self.assertEqual(a.full_url, "https://abholung.example.org/api/files/add")
        self.assertEqual(a.get_method(), "POST")
        self.assertEqual(a.headers.get("Apikey"), "geheimer-schluessel")
        teile = email.message_from_bytes(b"Content-Type: " + a.headers["Content-type"].encode() + b"\r\n\r\n" + a.data,
                                         policy=email.policy.HTTP)
        felder = {t.get_param("name", header="content-disposition"): t for t in teile.iter_parts()}
        self.assertEqual(felder["allowedDownloads"].get_content().strip(), "1")
        self.assertEqual(felder["expiryDays"].get_content().strip(), "7")
        self.assertEqual(felder["password"].get_content().strip(), "Ab3dEf7hJk9M")
        self.assertEqual(felder["file"].get_filename(), "Dokumente.zip")
        self.assertEqual(felder["file"].get_payload(decode=True), b"PK-paket")
        self.assertEqual(r["kennung"], "AbCdEfGhIjKlMnOpQrStUvWxYz012345")
        self.assertTrue(r["link"].startswith("https://"))
        self.assertEqual(r["ablauf"], dt.datetime(2025, 12, 15, 10, 0))

    def test_protokoll_ohne_code_link_schluessel(self):
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            versand.hochladen(CFG, b"PK", 1, 7, "Ab3dEf7hJk9M", oeffner=Oeffner(gokapi_ok()))
        text = aus.getvalue()
        for geheim in ("Ab3dEf7hJk9M", "AbCdEfGh", "geheimer", "https://"):
            self.assertNotIn(geheim, text)

    def test_fehler(self):
        for fehler, code in ((HTTPError("u", 401, "x", {}, None), "VERSAND_SCHLUESSEL"),
                             (HTTPError("u", 400, "x", {}, None), "VERSAND_ABGELEHNT"),
                             (HTTPError("u", 502, "x", {}, None), "HTTP_502"),
                             (URLError("weg"), "VERSAND_NICHT_ERREICHBAR")):
            with STILL, self.assertRaises(versand.Fehler) as f:
                versand.hochladen(CFG, b"PK", 1, 7, "c", oeffner=Oeffner(fehler=fehler))
            self.assertEqual(f.exception.code, code)

    def test_unerwartete_antwort_ohne_passwortschutz(self):
        with STILL, self.assertRaises(versand.Fehler) as f:
            versand.hochladen(CFG, b"PK", 1, 7, "c", oeffner=Oeffner(gokapi_ok(IsPasswordProtected=False)))
        self.assertEqual(f.exception.code, "VERSAND_ANTWORT")


class ImSpiegel(unittest.TestCase):
    def setUp(self):
        self.spiegel = Spiegel()
        alt = (stamm.settings, stamm.connect)
        stamm.settings = lambda: {"host": "db.example.org"}
        stamm.connect = lambda cfg: self.spiegel
        self.addCleanup(lambda: (setattr(stamm, "settings", alt[0]), setattr(stamm, "connect", alt[1])))

    def paket(self, kennung, bis):
        return {"kennung": kennung, "link": "https://abholung.example.org/d?id=" + kennung, "ablauf": bis}

    def test_mehrere_pakete_je_person_und_abgelaufene_nicht(self):
        with STILL:
            versand.vermerken("99001", self.paket("K1aaaaaaaa", JETZT + dt.timedelta(days=7)), "Code1Code1AB")
            versand.vermerken("99001", self.paket("K2aaaaaaaa", JETZT + dt.timedelta(days=3)), "Code2Code2AB")
            versand.vermerken("99001", self.paket("K3aaaaaaaa", JETZT - dt.timedelta(hours=1)), "Code3Code3AB")
            versand.vermerken("99417", self.paket("K4aaaaaaaa", JETZT + dt.timedelta(days=7)), "Code4Code4AB")
            liste = versand.pakete("99001")
            codes = versand.gueltige_codes()
        self.assertEqual(self.spiegel.commits, 4)
        self.assertEqual(sorted(x["code"] for x in liste), ["Code1Code1AB", "Code2Code2AB"])
        self.assertEqual(sorted(codes), ["Code1Code1AB", "Code2Code2AB", "Code4Code4AB"])
        self.assertTrue(all(len(x["griff"]) == 16 and "K1" not in x["griff"] for x in liste))
        self.assertTrue(self.spiegel.zu)

    def test_schreibfehler_wird_klar_gemeldet(self):
        self.spiegel.fehler = Exception(1142, "INSERT command denied")
        with STILL, self.assertRaises(versand.Fehler) as f:
            versand.vermerken("99001", self.paket("K1aaaaaaaa", JETZT), "c")
        self.assertEqual(f.exception.code, "SPIEGEL_SCHREIBEN")


class Sperre(unittest.TestCase):
    CODES = ["Ab3dEf7hJk9M"]

    def test_treffer_unabhaengig_von_schreibweise(self):
        for text in ("Ihr Code: Ab3dEf7hJk9M", "code ab3d ef7h jk9m", "AB3D-EF7H-JK9M", "Ab3dEf7h\nJk9M"):
            with STILL, self.assertRaises(versand.CodeInMail) as f:
                versand.pruefen(["Betreff", text], codes=self.CODES)
            self.assertIn("JA!", f.exception.text)

    def test_im_betreff(self):
        with STILL, self.assertRaises(versand.CodeInMail):
            versand.pruefen(["Code Ab3dEf7hJk9M", "Text"], codes=self.CODES)

    def test_kein_treffer(self):
        versand.pruefen(["Betreff", "Hier ist der Link: https://abholung.example.org/d?id=xyz"], codes=self.CODES)
        versand.pruefen(["Betreff", "Ab3dEf7hJk9"], codes=self.CODES)       # ein Zeichen fehlt

    def test_ja_sendet(self):
        with STILL:
            versand.pruefen(["Ab3dEf7hJk9M"], ja="JA!", codes=self.CODES)
        with STILL, self.assertRaises(versand.CodeInMail):
            versand.pruefen(["Ab3dEf7hJk9M"], ja="ja", codes=self.CODES)

    def test_kartei_nicht_erreichbar_fragt_nach(self):
        alt = (stamm.settings, stamm.connect)
        self.addCleanup(lambda: (setattr(stamm, "settings", alt[0]), setattr(stamm, "connect", alt[1])))
        stamm.settings = lambda: {"host": "db.example.org"}

        def weg(cfg):
            raise OSError("weg")
        stamm.connect = weg
        with STILL, self.assertRaises(versand.CodeInMail) as f:
            versand.pruefen(["Text"])
        self.assertIn("nicht prüfen", f.exception.text)

    def test_ohne_spiegel_keine_pruefung(self):
        alt = stamm.settings
        self.addCleanup(lambda: setattr(stamm, "settings", alt))
        stamm.settings = lambda: None
        versand.pruefen(["irgendwas"])

    def test_outbound_ruft_die_pruefung_vor_dem_senden(self):
        text = (ROOT / "quelle" / "outbound.py").read_text(encoding="utf-8")
        self.assertLess(text.index("check([str(msg[\"Subject\"]"), text.index("appointments.prepare("))
        self.assertLess(text.index("check([subject, note, text])"), text.index("smtplib.SMTP(", text.index("def forward")))
        desk = (ROOT / "quelle" / "desk.py").read_text(encoding="utf-8")
        self.assertIn("versand.CodeInMail", desk)
        self.assertIn('p.get("ja")', desk)


# ---------------------------------------------------------------- Seite: Versenden aus der Sitzung

def archiv_web_laden():
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        web = sys.modules.get("aiohttp", types.SimpleNamespace()).__dict__.get("web") if "aiohttp" in sys.modules else None
        if web is None:
            web = types.SimpleNamespace(HTTPException=Exception, HTTPUnauthorized=Exception)
            sys.modules["aiohttp"] = types.SimpleNamespace(web=web)
        web.json_response = lambda data, status=200: types.SimpleNamespace(data=data, status=status)
    import archiv_web
    return archiv_web


def koerper(antwort):
    return getattr(antwort, "data", None) if hasattr(antwort, "data") else json.loads(antwort.text)


class Anfrage(dict):
    def __init__(self, daten):
        super().__init__(konto="mfa-1")
        self.daten = daten

    async def json(self):
        return self.daten


def pdf_seite(farbe):
    from PIL import Image
    aus = io.BytesIO()
    Image.new("RGB", (60, 80), farbe).save(aus, "PDF")
    return aus.getvalue()


class Versenden(unittest.TestCase):
    """J130 (1)–(9), (20)–(29): je Dokument eine PDF/A, Serien in eine, Unumwandelbares bleibt weg und wird genannt."""

    def setUp(self):
        self.w = archiv_web_laden()
        import archiv
        self.archiv = archiv
        self.w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None})
        self.s = self.w.sitzungen().holen(self.w.sitzungen().neu("mfa-1"), "mfa-1")
        self.s.personen.add("99001")
        doks = [{"datum": "2026-11-03", "datum_text": "03.11.2026", "art": "Labor", "beschreibung": "Blutbild",
                 "dateien": [{"kennung": "A" * 20, "endung": "PDF"}]},
                {"datum": "2026-10-01", "datum_text": "01.10.2026", "art": "Sonographie", "beschreibung": "Serie",
                 "dateien": [{"kennung": "B" * 20, "endung": "PDF"}, {"kennung": "C" * 20, "endung": "PDF"}]},
                {"datum": "2026-09-09", "datum_text": "09.09.2026", "art": "Fax", "beschreibung": "kaputt",
                 "dateien": [{"kennung": "D" * 20, "endung": "TIFF"}]}]
        self.s.listen[("99001", (), "", "")] = {"dokumente": doks}
        self.s.dateien.update({"A" * 20: ("application/pdf", pdf_seite("red")), "B" * 20: ("application/pdf", pdf_seite("green")),
                               "C" * 20: ("application/pdf", pdf_seite("blue")), "D" * 20: ("image/tiff", b"II*\x00kaputt")})
        self.hoch, self.vermerkt, self.pdfa = [], [], []
        alt = (versand.einstellungen, versand.hochladen, versand.vermerken, versand.regeln, versand.pdfa, versand.person)
        self.addCleanup(lambda: (setattr(versand, "einstellungen", alt[0]), setattr(versand, "hochladen", alt[1]),
                                 setattr(versand, "vermerken", alt[2]), setattr(versand, "regeln", alt[3]),
                                 setattr(versand, "pdfa", alt[4]), setattr(versand, "person", alt[5])))
        versand.person = lambda pid: {"name": "Jürgen Groß", "email": ""}
        versand.einstellungen = lambda: CFG
        versand.regeln = lambda cfg=None: {"downloads": 1, "tage": 5, "zeichen": ["ziffern"], "laenge": 14,
                                           "kopf": ["Praxis Muster & Partner", "Musterstraße 1"]}

        def pdfa(pdf):
            self.pdfa.append(pdf)
            return pdf                                  # echte PDF bleibt echt; Ghostscript gibt es im Test nicht
        versand.pdfa = pdfa

        def hochladen(cfg, paket, downloads, tage, code, datei_name="Dokumente.zip", typ="application/zip"):
            self.hoch.append((paket, downloads, tage, code, datei_name, typ))
            k = chr(ord("K") + len(self.hoch) - 1) * 32
            return {"kennung": k, "link": "https://abholung.example.org/d?id=" + k,
                    "ablauf": dt.datetime(2026, 12, 13, 10, 0)}
        versand.hochladen = hochladen
        versand.vermerken = lambda pid, paket, code: self.vermerkt.append((pid, paket["kennung"], code))

    def rufen(self, wie="versenden", **daten):
        daten.setdefault("sitzung", self.s.sid)
        with STILL:
            return asyncio.run(getattr(self.w, wie)(Anfrage(daten)))

    ALLE = ["A" * 20, "B" * 20, "C" * 20, "D" * 20]

    def pdf_text(self, pdf, passwort):
        import subprocess
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(pdf)
            f.flush()
            ohne = subprocess.run(["pdftotext", f.name, "-"], capture_output=True)
            mit = subprocess.run(["pdftotext", "-upw", passwort, f.name, "-"], capture_output=True, text=True)
            info = subprocess.run(["pdfinfo", "-upw", passwort, f.name], capture_output=True, text=True).stdout
        return ohne.returncode, re.sub(r"\s+", " ", mit.stdout), info

    def test_eine_verschluesselte_pdf_mit_wasserzeichen_und_pruefsummen(self):
        """V17, V17a, V17d: eine PDF statt ZIP, AES-256, Wasserzeichen, SHA-256 des Originals je Seite."""
        import hashlib
        with contextlib.redirect_stdout(io.StringIO()) as log:
            r = koerper(asyncio.run(self.w.versenden(Anfrage({"sitzung": self.s.sid, "patient": "99001",
                                                               "dateien": self.ALLE, "gesehen": True}))))
        self.assertEqual(len(self.hoch), 1)
        paket, downloads, tage, code, name, typ = self.hoch[0]
        self.assertEqual((downloads, tage, name, typ), (1, 5, "Dokumente.pdf", "application/pdf"))
        self.assertTrue(code.isdigit() and len(code) == 14)
        self.assertTrue(paket.startswith(b"%PDF-") and b"/Encrypt" in paket)
        pw = r["pdf_passwort"]
        self.assertTrue(pw.isdigit() and len(pw) == 14 and pw != code)
        fehler_ohne, text, info = self.pdf_text(paket, pw)
        self.assertNotEqual(fehler_ohne, 0)                                   # ohne Passwort nicht lesbar
        self.assertIn("AES-256", info)
        self.assertIn("Pages: 3", re.sub(r"\s+", " ", info))                # A + Serie B, C
        self.assertRegex(r["vorgang"], r"^V-[2-9A-Z]{4}-[2-9A-Z]{4}$")
        self.assertIn(r["vorgang"], info)                                     # Eigenschaften
        self.assertIn("Praxis Muster & Partner", info)
        for k in ("A", "B", "C"):
            sha = hashlib.sha256(self.s.dateien[k * 20][1]).hexdigest()
            self.assertIn("OriginalSHA-256:" + sha, text.replace(" ", ""))  # V17d: je Seite das Original (schmal: umbrochen)
        self.assertIn("Dokument 2 von 2, Seite 2 von 2", text)
        self.assertEqual(r["teile"], 1)
        self.assertEqual(r["links"], [r["link"]])
        self.assertEqual(r["dateien"], 2)
        self.assertEqual(r["fehlen"], [{"datum": "09.09.2026", "art": "Fax", "beschreibung": "kaputt"}])
        self.assertEqual(self.vermerkt, [("99001", "K" * 32, code)])
        self.assertEqual(r["code"], code)
        # Vermerk: Vorgang, Prüfsummen; nie Passwort, Code, Link oder Name
        zeilen = [z for z in log.getvalue().splitlines() if z.startswith("Versand: vorgang")]
        self.assertEqual(len(zeilen), 1)
        self.assertIn(hashlib.sha256(paket).hexdigest(), zeilen[0])
        for geheim in (pw, code, r["link"], "Jürgen", "99001"):
            self.assertNotIn(geheim, log.getvalue())

    def test_teile_zu_hoechstens_der_grenze(self):
        """V17c: über der Grenze mehrere Teile mit Nummer, dasselbe Passwort und derselbe Code für alle."""
        alt = versand.TEIL_MAX
        self.addCleanup(setattr, versand, "TEIL_MAX", alt)
        with STILL:
            self.rufen("versand_pruefen", patient="99001", dateien=self.ALLE[:3])
        a, bc = (len(x) for x in self.pdfa)                                   # Dokument A, Serie B+C
        versand.TEIL_MAX = int(bc * 1.05 / versand.TEIL_PLANUNG) + 1          # jedes Dokument passt allein, beide nicht
        self.assertLess(versand.TEIL_MAX * versand.TEIL_PLANUNG, a + bc)
        with STILL:
            r = koerper(self.rufen(patient="99001", dateien=self.ALLE[:3], gesehen=True))
        self.assertEqual(r["teile"], 2)
        self.assertEqual([h[4] for h in self.hoch], ["Dokumente Teil 1 von 2.pdf", "Dokumente Teil 2 von 2.pdf"])
        self.assertEqual(len({h[3] for h in self.hoch}), 1)                   # ein Abrufcode
        self.assertEqual(len(r["links"]), 2)
        for paket, *_ in self.hoch:
            _f, text, info = self.pdf_text(paket, r["pdf_passwort"])          # ein Passwort für alle Teile
            self.assertIn(r["vorgang"], info)
        self.assertIn("Teil 2 von 2", self.pdf_text(self.hoch[1][0], r["pdf_passwort"])[2])
        self.assertEqual(len(self.vermerkt), 2)
        self.assertTrue(all(v == r["links"] for v in self.s.vorgaenge.values()))

    def test_abholschein_nennt_alle_teile(self):
        """V17c: Mail und Abholschein mit den Links aller Teile."""
        alt = (versand.TEIL_MAX, versand.pakete)
        self.addCleanup(lambda: (setattr(versand, "TEIL_MAX", alt[0]), setattr(versand, "pakete", alt[1])))
        with STILL:
            self.rufen("versand_pruefen", patient="99001", dateien=self.ALLE[:3])
        a, bc = (len(x) for x in self.pdfa)
        versand.TEIL_MAX = int(bc * 1.05 / versand.TEIL_PLANUNG) + 1
        with STILL:
            r = koerper(self.rufen(patient="99001", dateien=self.ALLE[:3], gesehen=True))
        erster = {"griff": r["griff"], "link": r["links"][0], "code": r["code"],
                  "bis": dt.datetime(2026, 12, 13, 10, 0), "angelegt": dt.datetime(2026, 12, 9, 3, 0)}
        versand.pakete = lambda pid, verbindung=None: [erster]
        with STILL:
            schein = koerper(self.rufen("abholschein", patient="99001", griff=r["griff"]))
        for link in r["links"]:
            self.assertIn(link, schein["text"])
        self.assertNotIn(r["pdf_passwort"], json.dumps(schein))               # das Passwort steht nie auf dem Schein

    def test_zuordnung_pruefen_nur_im_ram_und_protokoll_ohne_namen(self):
        """J130 (35)–(40): je Dokument die Lesung von johp im RAM-Ordner, Vergleich mit dem Spiegel."""
        import johp
        alt = (johp.lesen, versand.identitaet)
        self.addCleanup(lambda: (setattr(johp, "lesen", alt[0]), setattr(versand, "identitaet", alt[1])))
        versand.identitaet = lambda pid: {"nachname": "Groß", "vorname": "Jürgen", "geburtsdatum": "1970-01-02"}
        orte = []

        def lesen(datei, arbeit, schema="ablage", heute=None):
            orte.append(str(datei))
            self.assertTrue(str(datei).startswith("/dev/shm/"))               # nur im Arbeitsspeicher (E87/E88)
            self.assertTrue(datei.read_bytes().startswith(b"%PDF-"))
            wer = ("Muster", "Erika", "1984-03-12") if len(orte) == 2 else ("Groß", "Jürgen", "1970-01-02")
            return 1, "", "pdf-text", None, None, None, _leser(*wer)
        johp.lesen = lesen
        with contextlib.redirect_stdout(io.StringIO()) as log:
            a = koerper(asyncio.run(self.w.versand_zuordnung(Anfrage({"sitzung": self.s.sid, "patient": "99001", "dateien": ["A" * 20]}))))
            b = koerper(asyncio.run(self.w.versand_zuordnung(Anfrage({"sitzung": self.s.sid, "patient": "99001", "dateien": ["B" * 20, "C" * 20]}))))
            c = koerper(asyncio.run(self.w.versand_zuordnung(Anfrage({"sitzung": self.s.sid, "patient": "99001", "dateien": ["D" * 20]}))))
        self.assertEqual(a["dokumente"][0]["ergebnis"], "passt")
        self.assertEqual(b["dokumente"][0]["ergebnis"], "passt_nicht")
        self.assertEqual(b["dokumente"][0]["gelesen"]["name"], "Muster, Erika")
        self.assertEqual(c["dokumente"][0], {"kennungen": ["D" * 20], "ergebnis": "keine", "stufe": "nicht_umwandelbar"})
        self.assertEqual(len(orte), 2)
        import os
        self.assertFalse(any(os.path.exists(o) for o in orte))                   # RAM-Ordner wieder leer
        self.assertIn("zuordnung geprüft", log.getvalue())
        for name in ("Muster", "Erika", "Groß", "Jürgen", "1984", "1970"):
            self.assertNotIn(name, log.getvalue())                                # Protokoll nur Anzahlen
        self.assertEqual(self.hoch, [])                                           # Prüfen versendet nichts

    def test_lesefehler_ist_keine_person_und_kein_interner_fehler(self):
        """J130 (43), (43a): z. B. DecompressionBombError – ein Dokument „keine Person lesbar“, Stelle im Protokoll."""
        import johp
        alt = (johp.lesen, versand.identitaet)
        self.addCleanup(lambda: (setattr(johp, "lesen", alt[0]), setattr(versand, "identitaet", alt[1])))
        versand.identitaet = lambda pid: {"nachname": "Groß", "vorname": "Jürgen", "geburtsdatum": "1970-01-02"}

        class DecompressionBombError(Exception):
            pass

        def lesen(datei, arbeit, schema="ablage", heute=None):
            raise DecompressionBombError("Image size (500000000 pixels) exceeds limit")
        johp.lesen = lesen
        with contextlib.redirect_stdout(io.StringIO()) as log:
            r = koerper(asyncio.run(self.w.versand_zuordnung(Anfrage({"sitzung": self.s.sid, "patient": "99001", "dateien": ["A" * 20]}))))
        self.assertEqual(r["dokumente"][0], {"kennungen": ["A" * 20], "ergebnis": "keine", "stufe": "lesen_fehlgeschlagen"})
        self.assertRegex(log.getvalue(), r"zuordnung lesen 0 .* DecompressionBombError test_versand\.py:\d+")
        self.assertNotIn("500000000", log.getvalue())                         # nur Art und Stelle, kein Text

    def test_ansehen_aus_dem_dialog(self):
        """J130 (41)."""
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        self.assertIn("gross(d, false, auswahl, true)", js)
        self.assertIn("wahl.hidden = g.nurAnsehen;", js)
        self.assertIn("if (g && !g.nurAnsehen) { umschalten(g.d)", js)
        self.assertIn("gross(nachbar, schritt < 0, g.liste, g.nurAnsehen)", js)

    def test_ueberfahren_im_dialog(self):
        """J130 (44): Vergrößerung über dem Dialog, Esc schließt zuerst nur sie, danach zurück in die Seite."""
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        self.assertIn('lupeAnbinden(li, erste.kennung, $("versand-dlg"))', js)
        self.assertIn("const ebene = rahmen && rahmen.open ? rahmen : document.body;", js)
        self.assertIn('if (e.key === "Escape" && !$("lupe").hidden) { e.preventDefault(); e.stopPropagation(); lupeWeg(); }', js)
        self.assertIn('document.body.append($("lupe"))', js)

    def test_seite_zuordnung_freiwillig(self):
        html = (ROOT / "quelle" / "archiv.html").read_text(encoding="utf-8")
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        self.assertIn('id="vd-zuordnung"', html)
        self.assertIn("freiwillig – Versenden geht auch ohne", html)
        self.assertIn('z.ergebnis !== "passt_nicht" || z.trotzdem', js)       # (38) abgewählt, zurückholbar
        self.assertIn('rufen("versand_zuordnung"', js)
        self.assertNotIn("zuordnungPruefen()", js.split("function versandOeffnen")[1].split("\n}\n")[0])   # nie von selbst

    def test_ohne_qpdf_nichts(self):
        import shutil
        alt = shutil.which
        self.addCleanup(setattr, shutil, "which", alt)
        shutil.which = lambda n, *a, **k: None if n == "qpdf" else alt(n, *a, **k)
        with self.assertRaises(self.archiv.Fehler) as f:
            self.rufen(patient="99001", dateien=self.ALLE, gesehen=True)
        self.assertEqual(f.exception.code, "QPDF_FEHLT")
        self.assertEqual(self.hoch, [])

    def test_pruefen_vorab_und_kein_doppeltes_umwandeln(self):
        r = koerper(self.rufen("versand_pruefen", patient="99001", dateien=self.ALLE))
        self.assertEqual(r, {"dokumente": 2, "fehlen": [{"datum": "09.09.2026", "art": "Fax", "beschreibung": "kaputt"}]})
        self.assertEqual(self.hoch, [])
        self.rufen(patient="99001", dateien=self.ALLE, gesehen=True)
        self.assertEqual(len(self.pdfa), 2)                                  # aus der Sitzung, nicht neu gerechnet

    def test_nichts_umwandelbar_nichts_bereitgestellt(self):
        with self.assertRaises(self.archiv.Fehler) as f:
            self.rufen(patient="99001", dateien=["D" * 20], gesehen=True)
        self.assertEqual(f.exception.code, "NICHTS_UMWANDELBAR")
        self.assertEqual(self.hoch, [])

    def test_ghostscript_scheitert_dokument_fehlt(self):
        versand.pdfa = lambda pdf: None
        with self.assertRaises(self.archiv.Fehler) as f:
            self.rufen(patient="99001", dateien=["A" * 20], gesehen=True)
        self.assertEqual(f.exception.code, "NICHTS_UMWANDELBAR")

    def test_ohne_bestaetigung_nichts(self):
        with self.assertRaises(self.archiv.Fehler) as f:
            self.rufen(patient="99001", dateien=["A" * 20], gesehen=False)
        self.assertEqual(f.exception.code, "NICHT_BESTAETIGT")
        self.assertEqual(self.hoch, [])

    def test_fremde_person_oder_fremde_datei(self):
        with self.assertRaises(self.archiv.Fehler):
            self.rufen(patient="99417", dateien=["A" * 20], gesehen=True)
        with self.assertRaises(self.archiv.Fehler) as f:
            self.rufen(patient="99001", dateien=["Z" * 20], gesehen=True)
        self.assertEqual(f.exception.code, "AUSWAHL_FREMD")
        self.assertEqual(self.hoch, [])

    def test_nicht_eingerichtet(self):
        versand.einstellungen = lambda: None
        with self.assertRaises(self.archiv.Fehler) as f:
            self.rufen(patient="99001", dateien=["A" * 20], gesehen=True)
        self.assertEqual(f.exception.code, "VERSAND_FEHLT")

    def test_ohne_vermerk_kein_code(self):
        def kaputt(pid, paket, code):
            raise versand.Fehler(503, "nicht vermerkt", "SPIEGEL_SCHREIBEN")
        versand.vermerken = kaputt
        with self.assertRaises(versand.Fehler):
            self.rufen(patient="99001", dateien=["A" * 20], gesehen=True)

    def test_routen(self):
        routen = []
        app = types.SimpleNamespace(cleanup_ctx=[], router=types.SimpleNamespace(
            add_get=lambda pfad, h: routen.append(pfad), add_post=lambda pfad, h: routen.append(pfad)))
        self.w.attach(app)
        for pfad in ("/johm/archiv/api/versenden", "/johm/archiv/api/versand_pruefen", "/johm/archiv/api/pakete",
                     "/johm/archiv/api/paket"):
            self.assertIn(pfad, routen)
        self.assertLess(routen.index("/johm/archiv/api/paket"), routen.index("/johm/archiv/{name:.*}"))


def _leser(nachname, vorname, geb, zweiter=True):
    e = {"werte": {"patient": {"nachname": nachname, "vorname": vorname, "geburtsdatum": geb}}}
    return {"nuextract": e, "qwen": e if zweiter else {"werte": {}}}


class ZuordnungBewerten(unittest.TestCase):
    """J130 (37), (39): sicher gelesen und gleich → passt; sicher und anders → passt nicht mit Name; sonst keine."""
    ICH = {"nachname": "von Groß", "vorname": "Jürgen", "geburtsdatum": "1970-01-02"}

    def test_sicher_gleich_auch_ohne_vorsatz_und_mit_deutschem_datum(self):
        r = versand.zuordnung_bewerten({"leser": _leser("Groß", "Jürgen", "02.01.1970")}, self.ICH)
        self.assertEqual(r, {"ergebnis": "passt", "stufe": "sicher"})

    def test_barcode_geht_vor(self):
        car = {"barcode": {"nachname": "von Groß", "vorname": "Jürgen", "geburtsdatum": "1970-01-02"},
               "leser": _leser("Anders", "Anna", "1980-05-05")}
        self.assertEqual(versand.zuordnung_bewerten(car, self.ICH)["ergebnis"], "passt")

    def test_andere_person_mit_name(self):
        r = versand.zuordnung_bewerten({"leser": _leser("Muster", "Erika", "1984-03-12")}, self.ICH)
        self.assertEqual(r["ergebnis"], "passt_nicht")
        self.assertEqual(r["gelesen"], {"name": "Muster, Erika", "geburtsdatum": "12.03.1984"})

    def test_anderes_geburtsdatum_reicht(self):
        self.assertEqual(versand.zuordnung_bewerten({"leser": _leser("Groß", "Jürgen", "1970-01-03")}, self.ICH)["ergebnis"],
                         "passt_nicht")

    def test_nur_ein_modell_widerspruch_keine_person_ohne_spiegel(self):
        self.assertEqual(versand.zuordnung_bewerten({"leser": _leser("Muster", "Erika", "1984-03-12", zweiter=False)}, self.ICH),
                         {"ergebnis": "keine", "stufe": "ein_modell"})
        l = _leser("Muster", "Erika", "1984-03-12")
        l["qwen"] = {"werte": {"patient": {"nachname": "Groß", "vorname": "Jürgen", "geburtsdatum": "1970-01-02"}}}
        self.assertEqual(versand.zuordnung_bewerten({"leser": l}, self.ICH)["stufe"], "widerspruch")
        self.assertEqual(versand.zuordnung_bewerten({"leser": {}}, self.ICH)["ergebnis"], "keine")
        self.assertEqual(versand.zuordnung_bewerten({"leser": _leser("Groß", "Jürgen", "1970-01-02")}, None)["ergebnis"], "keine")
        for x in ("Muster", "Erika"):                                     # bei „keine“ nie etwas Gelesenes
            self.assertNotIn(x, json.dumps(versand.zuordnung_bewerten({"leser": _leser("Muster", "Erika", "1984-03-12", False)}, self.ICH)))

    def test_rufname_aus_mehreren_vornamen(self):
        """J130 (42)."""
        self.assertTrue(versand.vornamen_passen("Maria", "Anna Maria Luise"))
        self.assertTrue(versand.vornamen_passen("Anna-Maria", "Anna Maria"))
        self.assertTrue(versand.vornamen_passen("Anna Maria Luise", "Maria"))          # Dokument nennt mehr
        self.assertTrue(versand.vornamen_passen("JÜRGEN", "Juergen"))
        self.assertFalse(versand.vornamen_passen("Marie", "Anna Maria"))
        self.assertFalse(versand.vornamen_passen("Anna Petra", "Anna Maria"))        # weder Teil noch Obermenge
        self.assertFalse(versand.vornamen_passen("", "Anna"))
        ident = {"nachname": "Groß", "vorname": "Anna Maria Luise", "geburtsdatum": "1970-01-02"}
        self.assertEqual(versand.zuordnung_bewerten({"leser": _leser("Groß", "Maria", "02.01.1970")}, ident)["ergebnis"], "passt")
        self.assertEqual(versand.zuordnung_bewerten({"leser": _leser("Groß", "Maria", "03.01.1970")}, ident)["ergebnis"], "passt_nicht")

    def test_identitaet_aus_dem_spiegel(self):
        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args):
                self.args = args

            def fetchall(self):
                return [("Groß", "von", "Jürgen", dt.date(1970, 1, 2))]

        class Conn:
            def cursor(self):
                return Cursor()
        self.assertEqual(versand.identitaet("99001", Conn()), self.ICH)



class EinePdf(unittest.TestCase):
    """versand V17, V17c: Bausteine der Ausgabe."""

    def test_name_und_vorgang(self):
        self.assertEqual(versand.pdf_name(1, 1), "Dokumente.pdf")
        self.assertEqual(versand.pdf_name(2, 3), "Dokumente Teil 2 von 3.pdf")
        nummern = {versand.vorgangsnummer() for _ in range(50)}
        self.assertEqual(len(nummern), 50)
        self.assertTrue(all(re.fullmatch(r"V-[2-9A-Z]{4}-[2-9A-Z]{4}", x) and not set("01IO") & set(x[2:]) for x in nummern))

    def test_text_fuer_pdf(self):
        self.assertEqual(versand._pdf_text("a(b)c\\"), "a\\(b\\)c\\\\")
        self.assertEqual(versand._pdf_text("Groß"), "Gro\\337")
        self.assertEqual(versand._pdf_text("Ωmega"), "?mega")

    def test_teile_planen(self):
        mb = 1 << 20
        self.assertEqual(versand.teile_planen([(10 * mb, 2), (10 * mb, 3)]), [[(0, 1, 2), (1, 1, 3)]])
        self.assertEqual(versand.teile_planen([(30 * mb, 2), (30 * mb, 3)]), [[(0, 1, 2)], [(1, 1, 3)]])
        # ein Dokument über der Grenze wird über Seiten geteilt, die anderen bleiben ganz
        teile = versand.teile_planen([(5 * mb, 1), (120 * mb, 12), (5 * mb, 1)])
        self.assertEqual(teile[0], [(0, 1, 1)])
        seiten = [x for t in teile[1:-1] for x in t]
        self.assertEqual([(a, b) for _i, a, b in seiten], [(1, 4), (5, 8), (9, 12)])
        self.assertEqual(teile[-1], [(2, 1, 1)])
        self.assertEqual(versand.teile_planen([(60 * mb, 1)]), [[(0, 1, 1)]])   # eine Seite lässt sich nicht teilen

    def test_gedrehte_seite_und_eigenschaften(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            ein = d + "/ein.pdf"
            with open(ein, "wb") as f:
                f.write(pdf_seite("white"))
            subprocess.run(["qpdf", ein, "--rotate=+90:1", "--", d + "/rot.pdf"], check=True)
            with open(d + "/rot.pdf", "rb") as f:
                rot = f.read()
        masse = versand.seiten_masse(rot)
        self.assertEqual(masse[0][2], 90)
        with STILL:
            aus = versand.ausgabe_pdf(rot, "Bereitgestellt von Praxis am 09.12.2026 für Jürgen Groß · Vorgang V-AAAA-BBBB",
                                      ["Original SHA-256: " + "e" * 64 + " · Dokument 1 von 1, Seite 1 von 1"],
                                      {"Title": "Dokumente", "Subject": "Vorgang V-AAAA-BBBB", "Keywords": "für Jürgen Groß"},
                                      "pw-123456789")
        _f, text, info = Versenden.pdf_text(None, aus, "pw-123456789")
        self.assertIn("Page rot: 90", re.sub(r"\s+", " ", info))
        self.assertIn("Keywords: für Jürgen Groß", re.sub(r"\s+", " ", info))
        self.assertIn("e" * 64, text.replace(" ", ""))

    def test_fussseiten_passen_nicht(self):
        with STILL, self.assertRaises(versand.Fehler) as f:
            versand.ausgabe_pdf(pdf_seite("white"), "x", ["a", "b"], {}, "pw")
        self.assertEqual(f.exception.code, "PDF_SEITEN")


class PdfA(unittest.TestCase):
    """J130 (26), (28): Ghostscript nur im RAM-Ordner, mit OutputIntent, Ergebnis muss PDF/A tragen."""

    def setUp(self):
        import shutil
        alt = (shutil.which, versand.icc_profil)
        self.addCleanup(lambda: (setattr(shutil, "which", alt[0]), setattr(versand, "icc_profil", alt[1])))
        shutil.which = lambda n: "/usr/bin/gs" if n == "gs" else alt[0](n)
        versand.icc_profil = lambda: "/usr/share/color/icc/ghostscript/srgb.icc"
        self.aufrufe = []

    def lauf(self, ergebnis, code=0):
        def lauf(befehl, **kw):
            self.aufrufe.append((befehl, kw))
            ziel = next(a for a in befehl if a.startswith("-sOutputFile="))[len("-sOutputFile="):]
            self.ordner = ziel.rsplit("/", 1)[0]
            defs = open(befehl[-2], encoding="ascii").read()
            self.defs = defs
            if ergebnis is not None:
                with open(ziel, "wb") as f:
                    f.write(ergebnis)
            return types.SimpleNamespace(returncode=code)
        return lauf

    def test_befehl_und_ergebnis(self):
        with STILL:
            r = versand.pdfa(b"%PDF-1.4 ein", lauf=self.lauf(b"%PDF-1.7 <pdfaid:part>2</pdfaid:part>"))
        self.assertTrue(r.startswith(b"%PDF-1.7"))
        befehl, kw = self.aufrufe[0]
        self.assertIn("-dPDFA=2", befehl)
        self.assertIn("-dPDFACompatibilityPolicy=1", befehl)
        self.assertIn("--permit-file-read=/usr/share/color/icc/ghostscript/srgb.icc", befehl)
        self.assertTrue(self.ordner.startswith("/dev/shm/johm-archiv-"))
        self.assertEqual(kw["env"]["TMPDIR"], self.ordner)
        self.assertIn("/OutputIntents", self.defs)
        self.assertIn("(/usr/share/color/icc/ghostscript/srgb.icc)", self.defs)
        self.assertFalse(Path(self.ordner).exists())                       # RAM-Ordner wieder weg

    def test_ohne_pdfa_kennung_oder_fehler_none(self):
        with STILL:
            self.assertIsNone(versand.pdfa(b"%PDF-1.4 ein", lauf=self.lauf(b"%PDF-1.7 ohne")))
            self.assertIsNone(versand.pdfa(b"%PDF-1.4 ein", lauf=self.lauf(None, code=1)))
            self.assertIsNone(versand.pdfa(b"kein pdf", lauf=self.lauf(b"%PDF pdfaid:part")))

    def test_ohne_ghostscript_none(self):
        import shutil
        shutil.which = lambda n: None
        with STILL:
            self.assertIsNone(versand.pdfa(b"%PDF-1.4 ein"))

    def test_text_wird_pdf(self):
        import archiv
        if not archiv.soffice():
            self.skipTest("LibreOffice fehlt")
        with STILL:
            pdf = versand.text_pdf("Befund vom 03.11.2026\nÄrztin: Dr. Muster\n".encode("cp1252"))
        self.assertTrue(pdf and pdf.startswith(b"%PDF-"))


class AuswahlNachNeuladen(unittest.TestCase):
    """Anlass 0.10.115: Nach einem Neustart holte die Seite still eine neue Sitzung und eine neue Liste mit neuen
    Kennungen; die Auswahl schickte die alten („Die Auswahl passt nicht zur Liste dieser Person“)."""

    def test_auswahl_bekommt_die_kennungen_der_aktuellen_liste(self):
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        laden = js.index("S.docs = (d.dokumente || []).map(")
        self.assertIn("if (S.sel.has(x.schluessel)) S.sel.set(x.schluessel, x);", js[laden:laden + 600])
        kennungen = js[js.index("function versandKennungen"):]
        self.assertIn("aktuell.get(d.schluessel) || d", kennungen[:kennungen.index("\n}\n")])   # ganzer Rumpf
        self.assertIn("const ks = versandKennungen();", js[js.index("async function versandLos"):][:300])



class AppArmorImInstaller(unittest.TestCase):
    """J130 (31): markierter Block in local/gs – setzen, nicht doppeln, Fremdes behalten, wieder entfernen."""
    BLOCK = ("# johm J130 (31) – Anfang\nowner /dev/shm/johm-archiv-*/ r,\nowner /dev/shm/johm-archiv-*/** rwk,\n"
             "# johm J130 (31) – Ende\n")

    def setUp(self):
        import shutil
        import subprocess
        import tempfile
        self.subprocess = subprocess
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        kopf = (ROOT / "installer" / "kopf.sh").read_text(encoding="utf-8")
        a = kopf.index("apparmor_gs() {")
        self.funktion = kopf[a:kopf.index("\n}\n", a) + 3]
        (self.d / "bin").mkdir()
        parser = self.d / "bin" / "apparmor_parser"
        parser.write_text('#!/bin/sh\necho "$@" >> "%s"\n' % (self.d / "geladen"))
        parser.chmod(0o755)
        (self.d / "gs").write_text("profile gs /usr/bin/gs {\n  include if exists <local/gs>\n}\n")

    def lauf(self, wie):
        skript = (f"set -euo pipefail\naa_gs={self.d}/gs\naa_local={self.d}/local/gs\n"
                  "aa_anfang='# johm J130 (31) – Anfang'\naa_ende='# johm J130 (31) – Ende'\n" + self.funktion + f"apparmor_gs {wie}\n")
        r = self.subprocess.run(["bash", "-c", skript], capture_output=True, text=True,
                                env={"PATH": f"{self.d}/bin:/usr/bin:/bin"})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def lokal(self):
        return (self.d / "local" / "gs").read_text(encoding="utf-8")

    def geladen(self):
        return (self.d / "geladen").read_text().count("-r") if (self.d / "geladen").exists() else 0

    def test_setzen_einmal_und_nicht_doppelt(self):
        self.lauf("ein")
        self.assertEqual(self.lokal(), self.BLOCK)
        self.assertEqual(self.geladen(), 1)
        self.lauf("ein")
        self.assertEqual(self.lokal(), self.BLOCK)
        self.assertEqual(self.geladen(), 1)                     # unverändert: nicht neu geladen

    def test_von_hand_gesetzter_block_wird_erkannt_fremdes_bleibt(self):
        (self.d / "local").mkdir()
        (self.d / "local" / "gs").write_text("# Praxis: eigene Regel\nowner /srv/druck/** r,\n" + self.BLOCK, encoding="utf-8")
        self.lauf("ein")
        self.assertEqual(self.lokal().count("Anfang"), 1)
        self.assertEqual(self.geladen(), 0)
        self.lauf("aus")
        self.assertEqual(self.lokal(), "# Praxis: eigene Regel\nowner /srv/druck/** r,\n")
        self.assertEqual(self.geladen(), 1)

    def test_profil_ohne_local_nur_hinweis(self):
        (self.d / "gs").write_text("profile gs /usr/bin/gs {\n}\n")
        self.assertIn("bindet local/gs nicht ein", self.lauf("ein"))
        self.assertFalse((self.d / "local" / "gs").exists())

    def test_ohne_profil_nichts(self):
        (self.d / "gs").unlink()
        self.assertEqual(self.lauf("ein"), "")
        self.assertFalse((self.d / "local").exists())

    def test_installer_ruft_ein_und_rollback_aus(self):
        kopf = (ROOT / "installer" / "kopf.sh").read_text(encoding="utf-8")
        fuss = (ROOT / "installer" / "fuss.sh").read_text(encoding="utf-8")
        rollback = kopf[kopf.index("if [[ $mode == --rollback ]]"):]
        self.assertIn("apparmor_gs aus", rollback[:rollback.index("exit 0")])
        self.assertLess(fuss.index("apparmor_gs ein"), fuss.index('systemctl restart "$service" && curl'))
        self.assertLess(fuss.index('if [[ $mode == --check ]]'), fuss.index("apparmor_gs ein"))



class AppArmorQpdf(unittest.TestCase):
    """J130 (32): derselbe markierte Block für Ubuntus Profil qpdf."""
    BLOCK = ("# johm versand V17 – Anfang\nowner /dev/shm/johm-archiv-*/ r,\nowner /dev/shm/johm-archiv-*/** rwk,\n"
             "# johm versand V17 – Ende\n")

    def setUp(self):
        import shutil
        import subprocess
        import tempfile
        self.subprocess = subprocess
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        kopf = (ROOT / "installer" / "kopf.sh").read_text(encoding="utf-8")
        a = kopf.index("apparmor_qpdf() {")
        self.funktion = kopf[a:kopf.index("\n}\n", a) + 3]
        (self.d / "bin").mkdir()
        parser = self.d / "bin" / "apparmor_parser"
        parser.write_text('#!/bin/sh\necho "$@" >> "%s"\n' % (self.d / "geladen"))
        parser.chmod(0o755)
        (self.d / "qpdf").write_text("profile qpdf /usr/bin/qpdf {\n  include if exists <local/qpdf>\n}\n")

    def lauf(self, wie):
        skript = (f"set -euo pipefail\naa_qpdf={self.d}/qpdf\naa_qpdf_local={self.d}/local/qpdf\n"
                  "aa_q_anfang='# johm versand V17 – Anfang'\naa_q_ende='# johm versand V17 – Ende'\n"
                  + self.funktion + f"apparmor_qpdf {wie}\n")
        r = self.subprocess.run(["bash", "-c", skript], capture_output=True, text=True,
                                env={"PATH": f"{self.d}/bin:/usr/bin:/bin"})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def geladen(self):
        return (self.d / "geladen").read_text().count("-r") if (self.d / "geladen").exists() else 0

    def test_setzen_von_hand_erkannt_und_rollback(self):
        self.lauf("ein")
        self.assertEqual((self.d / "local" / "qpdf").read_text(encoding="utf-8"), self.BLOCK)
        self.assertEqual(self.geladen(), 1)
        self.lauf("ein")
        self.assertEqual(self.geladen(), 1)
        # von Hand gesetzt wie am 2026-12-09 (printf … >> local/qpdf): erkannt, nicht doppelt
        (self.d / "local" / "qpdf").write_text("# fremd\n" + self.BLOCK, encoding="utf-8")
        self.lauf("ein")
        self.assertEqual((self.d / "local" / "qpdf").read_text(encoding="utf-8").count("Anfang"), 1)
        self.lauf("aus")
        self.assertEqual((self.d / "local" / "qpdf").read_text(encoding="utf-8"), "# fremd\n")

    def test_ohne_local_hinweis_ohne_profil_nichts(self):
        (self.d / "qpdf").write_text("profile qpdf /usr/bin/qpdf {\n}\n")
        self.assertIn("bindet local/qpdf nicht ein", self.lauf("ein"))
        (self.d / "qpdf").unlink()
        self.assertEqual(self.lauf("ein"), "")

    def test_installer_ruft_ein_und_rollback_aus(self):
        kopf = (ROOT / "installer" / "kopf.sh").read_text(encoding="utf-8")
        fuss = (ROOT / "installer" / "fuss.sh").read_text(encoding="utf-8")
        rollback = kopf[kopf.index("if [[ $mode == --rollback ]]"):]
        self.assertIn("apparmor_qpdf aus", rollback[:rollback.index("exit 0")])
        self.assertLess(fuss.index("apparmor_qpdf ein"), fuss.index('systemctl restart "$service" && curl'))
        self.assertLess(fuss.index('if [[ $mode == --check ]]'), fuss.index("apparmor_qpdf ein"))


class QpdfMeldung(unittest.TestCase):
    """J130 (33): Grund im Protokoll, ohne Pfade."""

    def test_meldung_ohne_pfade(self):
        r = types.SimpleNamespace(stderr=b"WARNING: x\nqpdf: open /dev/shm/johm-archiv-2c00145e/ein.pdf: Permission denied\n")
        self.assertEqual(versand.qpdf_meldung(r, "/dev/shm/johm-archiv-2c00145e"), "qpdf: open …/ein.pdf: Permission denied")
        self.assertEqual(versand.qpdf_meldung(types.SimpleNamespace(stderr=b""), "/x"), "")
        lang = types.SimpleNamespace(stderr=("x" * 500).encode())
        self.assertEqual(len(versand.qpdf_meldung(lang, "/x")), 200)

    def test_im_protokoll_bei_fehler(self):
        import subprocess

        def lauf(cmd, **kw):
            if "--overlay" in cmd:
                return types.SimpleNamespace(returncode=2, stderr=b"qpdf: open " + cmd[2].encode() + b": Permission denied\n")
            return subprocess.run(cmd, **kw)
        with contextlib.redirect_stdout(io.StringIO()) as log, self.assertRaises(versand.Fehler):
            versand.ausgabe_pdf(pdf_seite("white"), "x", ["a"], {}, "pw", lauf=lauf)
        self.assertIn("QPDF_OVERLAY_2: qpdf: open …/ein.pdf: Permission denied", log.getvalue())
        self.assertNotIn("/dev/shm", log.getvalue())


class LinkPerMailUndAbholschein(unittest.TestCase):
    """J131: Anrede, ein Text für Mail und Schein, Mail ohne Code aus dem ersten Postfach, Abholschein mit QR-Code."""

    def test_anrede_und_mailadresse_aus_dem_spiegel(self):
        s = Spiegel()
        s.db.execute("CREATE TABLE patient (patid_ext TEXT, titel TEXT, vorname TEXT, namensvorsatz TEXT, nachname TEXT, "
                     "email TEXT, geloescht INTEGER)")
        s.db.execute("INSERT INTO patient VALUES ('99001', 'Dr.', 'Erika', 'von', 'Muster', 'erika@example.org', 0)")
        s.db.execute("INSERT INTO patient VALUES ('99002', '', 'Max', NULL, 'Beispiel', NULL, 1)")
        with STILL:
            self.assertEqual(versand.person("99001", verbindung=s), {"name": "Dr. Erika von Muster", "email": "erika@example.org"})
            self.assertEqual(versand.person("99002", verbindung=s), {"name": "", "email": ""})     # gelöscht

    def test_ein_text_ohne_platzhalter_fuer_den_code(self):
        import wording
        betreff, text = versand.texte("Erika Muster", "https://abholung.example.org/d?id=X", "15.12.2026, 11:00 Uhr", 1)
        self.assertEqual(betreff, "Ihre Dokumente aus der Praxis")
        self.assertTrue(text.startswith("Guten Tag Erika Muster,"))
        self.assertIn("https://abholung.example.org/d?id=X", text)
        self.assertIn("einmal abrufen, längstens bis 15.12.2026, 11:00 Uhr", text)
        self.assertIn("Mit freundlichen Grüßen", text)
        self.assertEqual(wording.text_fields(wording.DEFAULT["vs_text"]), {"name", "link", "bis", "abrufe"})
        self.assertTrue(wording.check_texts({"vs_text": "Hallo {name}: {link} bis {bis}, {abrufe}."}))
        with self.assertRaises(ValueError):
            wording.check_texts({"vs_text": "Ihr Code {code}: {name} {link} {bis} {abrufe}"})
        _b, ohne = versand.texte("", "https://x.example.org/d", "1.1.2027", 3)
        self.assertTrue(ohne.startswith("Guten Tag,"))
        self.assertIn("bis zu 3-mal", ohne)

    def test_ortszeit(self):
        self.assertEqual(versand.ortszeit(dt.datetime(2026, 12, 15, 10, 0)), "15.12.2026, 11:00 Uhr")
        self.assertEqual(versand.ortszeit(dt.datetime(2026, 7, 1, 10, 0)), "01.07.2026, 12:00 Uhr")

    def test_adresse(self):
        self.assertEqual(versand.adresse_pruefen(" erika@example.org "), "erika@example.org")
        for falsch in ("", "erika", "a@b", "a@example.org, b@example.org", "Erika <a@example.org>", "a@exa mple.org"):
            with self.assertRaises(versand.Fehler):
                versand.adresse_pruefen(falsch)

    def test_qr_mit_und_ohne_segno(self):
        alt = sys.modules.get("segno")
        self.addCleanup(lambda: sys.modules.__setitem__("segno", alt) if alt else sys.modules.pop("segno", None))
        sys.modules["segno"] = None                                   # Import scheitert
        self.assertEqual(versand.qr_svg("https://x.example.org/d"), "")
        gesehen = {}

        class QR:
            def save(self, ziel, **kw):
                gesehen.update(kw)
                ziel.write(b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>')
        sys.modules["segno"] = types.SimpleNamespace(make=lambda inhalt, error: gesehen.update(inhalt=inhalt, error=error) or QR())
        svg = versand.qr_svg("https://x.example.org/d?id=1")
        self.assertTrue(svg.startswith("<svg"))
        self.assertEqual((gesehen["inhalt"], gesehen["kind"], gesehen["xmldecl"]), ("https://x.example.org/d?id=1", "svg", False))

    def test_mail_aus_dem_postfach_ohne_code_mit_kopie_in_gesendet(self):
        import smtplib
        gesendet, abgelegt = [], []

        class SMTP:
            def __init__(self, host, port, timeout):
                self.host = host
            def starttls(self, context): pass
            def login(self, u, p): gesendet.append(("login", u, p))
            def sendmail(self, von, an, roh):
                gesendet.append((von, an, roh))
                return {}
            def close(self): pass

        class IMAP:
            def __init__(self, *a, **kw): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def login(self, u, p): pass
            def append(self, ordner, roh, flags): abgelegt.append(ordner)

        box = {"id": "b1", "config": {"sender": "praxis@example.org"}}
        aktiv = []

        @contextlib.contextmanager
        def use(b):
            aktiv.append(b)
            yield
            aktiv.pop()

        def credential(name):
            self.assertEqual(aktiv[-1], box)
            return {"config": json.dumps({"sender": "praxis@example.org", "host": "mail.example.org", "username": "praxis"}),
                    "password": "geheim\n"}[name]
        fakes = {"boxes": types.SimpleNamespace(use=use, credential=credential),
                 "mail": types.SimpleNamespace(IMAPClient=IMAP),
                 "outbound": types.SimpleNamespace(special=lambda c, flag, namen: "Gesendet")}
        alt = {k: sys.modules.get(k) for k in fakes}
        alt_smtp, alt_pruefen = smtplib.SMTP, versand.pruefen
        def zurueck():
            for k, v in alt.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
            smtplib.SMTP, versand.pruefen = alt_smtp, alt_pruefen
        self.addCleanup(zurueck)
        sys.modules.update(fakes)
        smtplib.SMTP = SMTP
        geprueft = []
        versand.pruefen = lambda texte, ja=None, codes=None: geprueft.append(texte)
        with STILL:
            absender, hinweis = versand.mail_senden(box, "erika@example.org", "Ihre Dokumente", "Guten Tag,\n\nLink: https://x/d")
        self.assertEqual((absender, hinweis), ("praxis@example.org", ""))
        self.assertEqual(gesendet[0], ("login", "praxis", "geheim"))
        von, an, roh = gesendet[1]
        self.assertEqual((von, an), ("praxis@example.org", ["erika@example.org"]))
        self.assertIn(b"Subject: Ihre Dokumente", roh)
        self.assertEqual(abgelegt, ["Gesendet"])
        self.assertEqual(len(geprueft), 1)                            # Sperre aus J130 (11) auch hier


class LinkPerMailRouten(unittest.TestCase):
    def setUp(self):
        self.w = archiv_web_laden()
        import archiv
        self.archiv = archiv
        self.w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None})
        self.s = self.w.sitzungen().holen(self.w.sitzungen().neu("mfa-1"), "mfa-1")
        self.s.personen.add("99001")
        namen = ("pakete", "person", "mail_senden", "postfaecher", "regeln", "qr_svg")
        alt = {n: getattr(versand, n) for n in namen}
        self.addCleanup(lambda: [setattr(versand, n, f) for n, f in alt.items()])
        versand.pakete = lambda pid: [{"griff": "g" * 16, "angelegt": JETZT, "bis": dt.datetime(2026, 12, 15, 10, 0),
                                       "link": "https://abholung.example.org/d?id=K", "code": "Ab3dEf7hJk9M"}]
        versand.person = lambda pid: {"name": "Erika Muster", "email": "erika@example.org"}
        versand.postfaecher = lambda user: [{"id": "b1", "config": {"sender": "praxis@example.org"}},
                                            {"id": "b2", "config": {"sender": "zweites@example.org"}}]
        versand.regeln = lambda cfg=None: dict(versand.VORGABE, kopf=["Praxis Dr. Muster", "Telefon 01234 56789"])
        versand.qr_svg = lambda link: "<svg/>"
        self.mails = []
        versand.mail_senden = lambda box, an, betreff, text: self.mails.append((box["id"], an, betreff, text)) or (box["config"]["sender"], "")

    def rufen(self, wie, **daten):
        daten.setdefault("sitzung", self.s.sid)
        anfrage = Anfrage(daten)
        anfrage["user"] = {"id": "mfa-1"}
        with STILL:
            return koerper(asyncio.run(getattr(self.w, wie)(anfrage)))

    def test_vorschlag(self):
        r = self.rufen("versand_mail_vorschlag", patient="99001", griff="g" * 16)
        self.assertEqual(r, {"an": "erika@example.org", "kartei": "erika@example.org", "absender": "praxis@example.org"})

    def test_mail_aus_dem_ersten_postfach_ohne_code(self):
        r = self.rufen("versand_mail", patient="99001", griff="g" * 16, an="erika@example.org")
        self.assertIn("praxis@example.org", r["hinweis"])
        box, an, betreff, text = self.mails[0]
        self.assertEqual((box, an), ("b1", "erika@example.org"))
        self.assertIn("https://abholung.example.org/d?id=K", text)
        self.assertNotIn("Ab3dEf7hJk9M", text + betreff)
        self.assertIn("15.12.2026, 11:00 Uhr", text)

    def test_falsche_adresse_oder_fremdes_paket(self):
        with self.assertRaises(versand.Fehler):
            self.rufen("versand_mail", patient="99001", griff="g" * 16, an="kaputt")
        with self.assertRaises(self.archiv.Fehler) as f:
            self.rufen("versand_mail", patient="99001", griff="x" * 16, an="erika@example.org")
        self.assertEqual(f.exception.code, "PAKET_WEG")
        with self.assertRaises(self.archiv.Fehler):
            self.rufen("abholschein", patient="99417", griff="g" * 16)
        self.assertEqual(self.mails, [])

    def test_ohne_postfach(self):
        versand.postfaecher = lambda user: []
        self.assertEqual(self.rufen("versand_mail_vorschlag", patient="99001", griff="g" * 16)["absender"], "")
        with self.assertRaises(self.archiv.Fehler) as f:
            self.rufen("versand_mail", patient="99001", griff="g" * 16, an="erika@example.org")
        self.assertEqual(f.exception.code, "KEIN_POSTFACH")

    def test_abholschein(self):
        r = self.rufen("abholschein", patient="99001", griff="g" * 16)
        self.assertEqual(r["kopf"], ["Praxis Dr. Muster", "Telefon 01234 56789"])
        self.assertTrue(r["text"].startswith("Guten Tag Erika Muster,"))
        self.assertEqual((r["code"], r["qr"], r["bis"]), ("Ab3dEf7hJk9M", "<svg/>", "15.12.2026, 11:00 Uhr"))

    def test_routen(self):
        routen = []
        app = types.SimpleNamespace(cleanup_ctx=[], router=types.SimpleNamespace(
            add_get=lambda pfad, h: routen.append(pfad), add_post=lambda pfad, h: routen.append(pfad)))
        self.w.attach(app)
        for pfad in ("versand_mail_vorschlag", "versand_mail", "abholschein"):
            self.assertLess(routen.index("/johm/archiv/api/" + pfad), routen.index("/johm/archiv/{name:.*}"))


class KopfInDenRegeln(unittest.TestCase):
    def test_kopf(self):
        r = versand.regeln({"versand_regeln": {"kopf": ["Praxis Dr. Muster ", "", "Telefon 01234 56789"]}})
        self.assertEqual(r["kopf"], ["Praxis Dr. Muster", "Telefon 01234 56789"])
        self.assertEqual(versand.regeln({"versand_regeln": {"kopf": ["x"] * 5}})["kopf"], [])
        self.assertTrue(versand.regeln_pruefen({"kopf": ["a" * 120] * 4}))
        for falsch in ({"kopf": ["a" * 121]}, {"kopf": ["x"] * 5}, {"kopf": "Praxis"}, {"kopf": ["a\nb"]}):
            with self.assertRaises(ValueError):
                versand.regeln_pruefen(falsch)


if __name__ == "__main__":
    unittest.main()
