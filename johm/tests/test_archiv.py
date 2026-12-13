#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests für J127 (Seite „Archiv“). Spiegel und Archiv-Dienst sind Stellvertreter; nur erfundene Personen."""
import contextlib
import datetime as dt
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "quelle")]
EINST = {}
sys.modules.setdefault("appointments", types.SimpleNamespace(settings=lambda: dict(EINST)))
import archiv  # noqa: E402
import stamm  # noqa: E402

HEUTE = dt.date(2026, 12, 7)
PERSONEN = [  # patid, nachname, vorname, vorsatz, titel, geb, besuch, behandler, email, geloescht, quartal, karte, vers
    ("99001", "Muster", "Erika", "", "", "1984-03-12", "2026-12-02", "Beispiel, Anna", "erika@example.org", 0, "2026Q4", 1, "gkv"),
    ("99417", "Muster", "Erika", "", "", "1984-03-21", "2025-05-14", "Muster, Max", "", 0, "", 0, "pkv"),
    ("98832", "Muster", "Eva", "", "", "1979-11-05", "2026-09-30", "Beispiel, Anna", "", 0, "2026Q3", 1, "gkv"),
    ("97710", "Mustermann", "Erika", "", "", "1990-03-12", "2026-11-11", "Muster, Max", "", 0, "2026Q4", 0, "gkv"),
    ("95550", "Musterfrau", "Edith", "", "Dr.", "1962-06-30", "2024-02-03", "Beispiel, Anna", "", 0, "", 0, "gkv"),
    ("96001", "Beispiel", "Anna-Lena", "", "", "1970-01-01", None, "", "", 0, "", 0, "gkv"),
    ("96002", "Weg", "Erika", "", "", "1984-03-12", None, "", "", 1, "", 0, "gkv"),          # gelöscht
    ("96003", "Hof", "Erika", "von", "", "2005-07-01", None, "", "", 0, "", 0, "gkv"),
]


class Spiegel:
    """pymysql-artige Verbindung über SQLite: %s → ?, %% → %, DATE_FORMAT und YEAR nachgebaut."""

    def __init__(self, mit_extra=True):
        self.db = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        self.db.create_function("DATE_FORMAT", 2, lambda d, f: None if d is None else
                                dt.date.fromisoformat(str(d)[:10]).strftime(f.replace("%%", "%")))
        self.db.create_function("YEAR", 1, lambda d: None if d is None else int(str(d)[:4]))
        self.db.execute("PRAGMA case_sensitive_like = OFF")
        extra = ", schein_quartal TEXT, schein_karte INT, versicherung TEXT" if mit_extra else ""
        self.db.execute("CREATE TABLE patient (patid_ext TEXT, nachname TEXT, vorname TEXT, namensvorsatz TEXT, titel TEXT, "
                        "geburtsdatum DATE, letzter_besuch DATE, behandler TEXT, email TEXT, geloescht INT, stand TIMESTAMP" + extra + ")")
        for p in PERSONEN:
            werte = list(p[:9]) + [p[9], dt.datetime(2026, 12, 7, 5, 0)] + (list(p[10:]) if mit_extra else [])
            self.db.execute("INSERT INTO patient VALUES (" + ",".join("?" * len(werte)) + ")", werte)
        self.abfragen = []
        self.zu = False

    def cursor(self):
        spiegel = self

        class C:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def execute(self, sql, args=()):
                spiegel.abfragen.append((sql, list(args)))
                if "schein_quartal" in sql and not spiegel.hat_extra():
                    raise Exception(1054, "Unknown column")
                q = sql.replace("%%", "\0").replace("%s", "?").replace("\0", "%")
                q = re.sub(r"LIKE \?", r"LIKE ? ESCAPE '\\'", q)
                self.zeilen = [tuple(dt.date.fromisoformat(v) if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else v
                                     for v in z) for z in spiegel.db.execute(q, args).fetchall()]

            def fetchall(self):
                return self.zeilen
        return C()

    def hat_extra(self):
        return any(r[1] == "versicherung" for r in self.db.execute("PRAGMA table_info(patient)"))

    def close(self):
        self.zu = True


def namen(ergebnis):
    return [(t["nachname"], t["vorname"]) for t in ergebnis["treffer"]]


class SucheImSpiegel(unittest.TestCase):
    def setUp(self):
        self.spiegel = Spiegel()
        self.alt = (stamm.settings, stamm.connect)
        stamm.settings = lambda: {"host": "db.example.org"}
        stamm.connect = lambda cfg: self.spiegel
        stamm._extra["off_until"] = 0.0
        self.addCleanup(lambda: (setattr(stamm, "settings", self.alt[0]), setattr(stamm, "connect", self.alt[1])))
        self.addCleanup(lambda: self.spiegel.db.close())

    def suche(self, text):
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            e = archiv.personen(text, HEUTE)
        self.protokoll = aus.getvalue()
        return e

    def test_beispiel_mus_e(self):
        """J127 (18): „mus, e“ findet Muster/Mustermann/Musterfrau mit Vornamen auf E, nicht Gelöschte."""
        self.assertEqual(namen(self.suche("mus, e")), [("Muster", "Erika"), ("Muster", "Erika"), ("Muster", "Eva"),
                                                       ("Musterfrau", "Edith"), ("Mustermann", "Erika")])

    def test_geburtsdatum_als_ziffern(self):
        """J127 (16): 1203 grenzt ein, 120384 ist genau eine Person, 12.03.1984 ebenso."""
        self.assertEqual(len(self.suche("mus e 1203")["treffer"]), 2)
        for t in ("mus e 120384", "mus e 12031984", "mus 12.03.1984"):
            self.assertEqual([x["pid"] for x in self.suche(t)["treffer"]], ["99001"], t)

    def test_zweistelliges_jahr_nie_in_der_zukunft(self):
        self.assertEqual(archiv.geb_ziffern("120384", HEUTE), "12031984")
        self.assertEqual(archiv.geb_ziffern("010705", HEUTE), "01072005")
        self.assertEqual(archiv.geb_ziffern("010727", HEUTE), "01071927")   # 2027 läge in der Zukunft
        self.assertEqual([x["pid"] for x in self.suche("hof 010705")["treffer"]], ["96003"])

    def test_jahr_und_patid(self):
        self.assertEqual([x["pid"] for x in self.suche("muster 1979")["treffer"]], ["98832"])
        self.assertEqual([x["pid"] for x in self.suche("99417")["treffer"]], ["99417"])

    def test_wortanfang_im_namen_und_vorsatz(self):
        """Anfang eines Wortes zählt („lena“ in Anna-Lena), der Namensvorsatz steht vor dem Nachnamen."""
        self.assertEqual(namen(self.suche("lena")), [("Beispiel", "Anna-Lena")])
        self.assertEqual(namen(self.suche("von erika")), [("von Hof", "Erika")])
        self.assertEqual(namen(self.suche("ster")), [])                      # kein Teilwort mitten im Namen

    def test_mailadresse(self):
        self.assertEqual([x["pid"] for x in self.suche("erika@ex")["treffer"]], ["99001"])

    def test_geloeschte_nie(self):
        self.assertEqual(self.suche("weg")["treffer"], [])

    def test_zu_kurz_fragt_nicht(self):
        e = self.suche("m")
        self.assertTrue(e["kurz"])
        self.assertEqual(self.spiegel.abfragen, [])

    def test_like_zeichen_werden_maskiert(self):
        """% und _ in der Eingabe sind keine Platzhalter."""
        self.assertEqual(self.suche("%%")["treffer"], [])
        self.assertEqual(self.suche("_u")["treffer"], [])

    def test_stammdaten_dezent(self):
        """J127 (21): Versicherung, letzter Besuch, Schein im Quartal; Privat ohne Scheintext."""
        t = {x["pid"]: x for x in self.suche("mus e")["treffer"]}
        self.assertEqual((t["99001"]["versicherung"], t["99001"]["besuch"], t["99001"]["schein"]), ("GKV", "02.12.2026", "Schein Q4/2026"))
        self.assertEqual((t["99417"]["versicherung"], t["99417"]["schein"]), ("PKV", ""))
        self.assertTrue(t["98832"]["schein"].startswith("Kein Schein in Q4/2026"))
        self.assertIn("Karte nicht gelesen", t["97710"]["schein"])
        self.assertEqual(t["99001"]["arzt"], "Anna Beispiel")

    def test_ohne_spalten_fuer_den_schein(self):
        """Fehlen die Spalten aus J121, gibt es Treffer ohne Versicherung und Schein, nie einen Fehler."""
        self.spiegel.db.close()
        self.spiegel = Spiegel(mit_extra=False)
        e = self.suche("mus, e")
        self.assertEqual(len(e["treffer"]), 5)
        self.assertEqual({x["versicherung"] for x in e["treffer"]}, {""})

    def test_hoechstens_acht_und_mehr(self):
        for i in range(60):
            self.spiegel.db.execute("INSERT INTO patient (patid_ext, nachname, vorname, geburtsdatum, geloescht, stand) "
                                    "VALUES (?, 'Viel', 'Vera', '1980-01-01', 0, ?)", (f"9{i:04d}", dt.datetime(2026, 12, 7)))
        e = self.suche("viel")
        self.assertEqual(len(e["treffer"]), 8)
        self.assertTrue(e["mehr"])

    def test_protokoll_ohne_werte(self):
        self.suche("muster erika 120384")
        self.assertNotIn("Muster", self.protokoll)
        self.assertNotIn("99001", self.protokoll)
        self.assertNotIn("1984", self.protokoll)
        self.assertTrue(self.spiegel.zu)

    def test_nicht_eingerichtet(self):
        stamm.settings = lambda: None
        with self.assertRaises(archiv.Fehler) as f:
            self.suche("muster")
        self.assertEqual(f.exception.code, "SPIEGEL_FEHLT")


class Antwort(io.BytesIO):
    def __init__(self, daten, typ="application/json"):
        super().__init__(daten)
        self.headers = {"Content-Type": typ, "Content-Length": str(len(daten))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Dienst:
    """Stellvertreter des Archiv-Dienstes: merkt sich Anfragen, antwortet nach Pfad."""

    def __init__(self):
        self.anfragen = []
        self.antworten = {}

    def open(self, req, timeout=0):
        self.anfragen.append(req)
        pfad = req.full_url.split("/v1/", 1)[1]
        a = self.antworten.get(pfad)
        if isinstance(a, int):
            raise HTTPError(req.full_url, a, "x", {}, io.BytesIO(json.dumps({"code": "X_" + str(a)}).encode()))
        if a is None:
            raise HTTPError(req.full_url, 404, "x", {}, io.BytesIO(b"{}"))
        return a() if callable(a) else a


BUNDLE = {"resourceType": "Bundle", "type": "searchset", "total": 2, "entry": [
    {"resource": {"resourceType": "DocumentReference", "id": "a", "date": "2026-09-04",
                  "type": {"coding": [{"code": "11"}], "text": "Autoimport"}, "description": "KV PAP I", "freitext": "Zyto",
                  "content": [{"attachment": {"contentType": "application/pdf", "url": "Binary/AbCdEfGhIjKlMnOp", "pages": 1}}]}},
    {"resource": {"resourceType": "DocumentReference", "id": "b", "date": "2026-08-20",
                  "type": {"coding": [{"code": "8"}], "text": "Labor"},
                  "content": [{"attachment": {"contentType": "image/tiff", "url": "Binary/QrStUvWxYz012345", "pages": 2}},
                              {"attachment": {"contentType": "image/tiff", "url": "Binary/../../böse", "pages": 1}}]}}]}


class ArchivDienst(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="archiv-test-"))
        (self.tmp / "archiv-johm").write_text("geheim-token\n")
        os.environ["CREDENTIALS_DIRECTORY"] = str(self.tmp)
        EINST.clear()
        EINST["archiv"] = {"adresse": "https://archiv.example.org/"}
        self.dienst = Dienst()
        self.alt = archiv._oeffner
        archiv._oeffner = lambda cfg: self.dienst
        self.addCleanup(lambda: setattr(archiv, "_oeffner", self.alt))

    def leise(self, f, *a):
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            r = f(*a)
        self.protokoll = aus.getvalue()
        return r

    def test_nicht_eingerichtet_ohne_adresse_oder_token(self):
        EINST["archiv"] = {"adresse": "http://unsicher.example.org"}
        self.assertIsNone(archiv.einstellungen())
        EINST["archiv"] = {"adresse": "https://archiv.example.org"}
        (self.tmp / "archiv-johm").write_text("")
        self.assertIsNone(archiv.einstellungen())
        with self.assertRaises(archiv.Fehler) as f:
            archiv.arten()
        self.assertEqual(f.exception.code, "ARCHIV_FEHLT")

    def test_suche_im_koerper_mit_token(self):
        """J127 (4): patid_ext nur im Körper, Token nur im Kopf; Arten und Zeitraum als Formular."""
        self.dienst.antworten["DocumentReference/_search"] = lambda: Antwort(json.dumps(BUNDLE).encode())
        e = self.leise(archiv.dokumente, "99001", ["11", "8"], "2026-06-01", "2026-10-31")
        req = self.dienst.anfragen[0]
        self.assertEqual(req.full_url, "https://archiv.example.org/v1/DocumentReference/_search")
        self.assertNotIn("99001", req.full_url)
        self.assertEqual(req.get_header("Authorization"), "Bearer geheim-token")
        self.assertEqual(req.data.decode(), "patient=99001&_count=1000&type=11&type=8&date=ge2026-06-01&date=le2026-10-31")
        self.assertEqual(e["gesamt"], 2)
        a, b = e["dokumente"]
        self.assertEqual((a["datum_text"], a["art"], a["beschreibung"], a["freitext"], a["seiten"]), ("04.09.2026", "Autoimport", "KV PAP I", "Zyto", 1))
        self.assertEqual(a["dateien"][0], {"kennung": "AbCdEfGhIjKlMnOp", "typ": "application/pdf", "endung": "PDF", "seiten": 1})
        self.assertEqual([f["kennung"] for f in b["dateien"]], ["QrStUvWxYz012345"])   # ungültige Kennung fällt weg
        for wert in ("99001", "PAP", "Zyto", "geheim"):
            self.assertNotIn(wert, self.protokoll)

    def test_eingaben_geprueft(self):
        for args in (("99 001",), ("99001", ["x"]), ("99001", [], "1.6.2026")):
            with self.assertRaises(archiv.Fehler):
                archiv.form_dokumente(*args)
        self.assertEqual(self.dienst.anfragen, [])

    def test_person_nicht_im_archiv(self):
        self.dienst.antworten["DocumentReference/_search"] = 404
        e = self.leise(archiv.dokumente, "99001")
        self.assertTrue(e["unbekannt"])
        self.assertEqual(e["dokumente"], [])

    def test_fehler_des_dienstes(self):
        self.dienst.antworten["types"] = 401
        with self.assertRaises(archiv.Fehler) as f:
            self.leise(archiv.arten)
        self.assertEqual((f.exception.status, f.exception.code), (502, "X_401"))
        self.dienst.antworten["types"] = 503
        with self.assertRaises(archiv.Fehler) as f:
            self.leise(archiv.arten)
        self.assertEqual(f.exception.status, 503)

    def test_abgelaufene_kennung(self):
        with self.assertRaises(archiv.Fehler) as f:
            archiv.datei_oeffnen("AbCdEfGhIjKlMnOp")
        self.assertEqual(f.exception.status, 410)
        with self.assertRaises(archiv.Fehler):
            archiv.datei_oeffnen("../etc/passwd")

    def test_datei_unveraendert(self):
        inhalt = b"%PDF-1.4 erfunden"
        self.dienst.antworten["Binary/AbCdEfGhIjKlMnOp"] = lambda: Antwort(inhalt, "application/pdf")
        with archiv.datei_oeffnen("AbCdEfGhIjKlMnOp") as a:
            self.assertEqual(a.read(), inhalt)


class Vorschau(unittest.TestCase):
    def test_bilder_und_pdf_nur_im_speicher(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow fehlt")
        vorher = set(Path(tempfile.gettempdir()).iterdir())
        for fmt, typ in (("TIFF", "image/tiff"), ("JPEG", "image/jpeg"), ("PDF", "application/pdf")):
            puffer = io.BytesIO()
            Image.new("RGB", (1200, 1700), "white").save(puffer, fmt)
            png = archiv.vorschau(puffer.getvalue(), typ, 360)
            if fmt == "PDF" and png is None and not __import__("shutil").which("pdftoppm"):
                continue
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n", fmt)
            with Image.open(io.BytesIO(png)) as b:
                self.assertLessEqual(max(b.size), 360)
        self.assertEqual(set(Path(tempfile.gettempdir()).iterdir()) - vorher, set())

    def test_ohne_vorschau(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(archiv.vorschau(b"\x00\x01\x02irgendwas", "application/octet-stream"))
            self.assertIsNone(archiv.vorschau(b"\x00\x00kein bild", "image/tiff"))



class SitzungImSpeicher(unittest.TestCase):
    """J127 (22)–(27): alles nur im Arbeitsspeicher, solange die Seite lebt; danach nichts mehr gehalten."""

    def setUp(self):
        self.tag = [HEUTE]
        self.S = archiv.Sitzungen(je_sitzung=100, gesamt=150, heute=lambda: self.tag[0])

    def leise(self, f, *a):
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            r = f(*a)
        self.protokoll = aus.getvalue()
        return r

    def fuellen(self, s):
        s.listen[("99001", (), "", "")] = {"dokumente": [{"beschreibung": "KV PAP I"}]}
        s.dateien["AbCdEfGhIjKlMnOp"] = ("application/pdf", b"%PDF-1" + b"x" * 20)
        s.vorschauen[("AbCdEfGhIjKlMnOp", 360)] = b"\x89PNG" + b"y" * 10
        s.texte["AbCdEfGhIjKlMnOp"] = "pap i hpv negativ"
        s.personen.add("99001")

    def leer(self, s):
        return not (s.listen or s.dateien or s.vorschauen or s.texte or s.personen or s.holen)

    def test_konto_gebunden(self):
        sid = self.leise(self.S.neu, "konto-a")
        self.assertIs(self.S.holen(sid, "konto-a").sid, sid)
        for falsch in (("konto-b",), ("",)):
            with self.assertRaises(archiv.Fehler) as f:
                self.S.holen(sid, *falsch)
            self.assertEqual(f.exception.status, 410)
        with self.assertRaises(archiv.Fehler):
            self.S.holen("erfunden", "konto-a")

    def test_abmeldung_verwirft_alles(self):
        sid = self.leise(self.S.neu, "konto-a")
        s = self.S.holen(sid, "konto-a")
        self.fuellen(s)
        self.assertFalse(self.leise(self.S.ende, sid, "konto-b"))       # fremdes Konto meldet nicht ab
        self.assertTrue(self.leise(self.S.ende, sid, "konto-a", "seite verlassen"))
        self.assertTrue(self.leer(s))                                     # auch wer noch einen Verweis hält, sieht nichts
        self.assertEqual(self.S.belegt(), (0, 0))
        self.assertIn("Sitzung verworfen seite verlassen · 1 Personen · 1 Dateien", self.protokoll)
        for wert in ("99001", "PAP", "AbCdEf", "konto-a"):
            self.assertNotIn(wert, self.protokoll)
        with self.assertRaises(archiv.Fehler):
            self.S.holen(sid, "konto-a")

    def test_frist_ohne_lebenszeichen(self):
        sid = self.leise(self.S.neu, "konto-a")
        s = self.S.holen(sid, "konto-a")
        self.fuellen(s)
        self.assertEqual(self.leise(self.S.aufraeumen), 0)                # lebt noch
        s.letzte -= archiv.Sitzungen.LEBEN + 1
        self.assertEqual(self.leise(self.S.aufraeumen), 1)
        self.assertIn("frist", self.protokoll)
        self.assertTrue(self.leer(s))
        self.assertFalse(self.S.lebt(s))

    def test_lebenszeichen_verlaengert(self):
        sid = self.leise(self.S.neu, "konto-a")
        s = self.S.holen(sid, "konto-a")
        s.letzte -= archiv.Sitzungen.LEBEN - 5
        self.S.holen(sid, "konto-a")                                       # Lebenszeichen
        self.assertEqual(self.leise(self.S.aufraeumen), 0)

    def test_mitternacht(self):
        sid = self.leise(self.S.neu, "konto-a")
        s = self.S.holen(sid, "konto-a")
        self.fuellen(s)
        self.tag[0] = HEUTE + dt.timedelta(days=1)
        with self.assertRaises(archiv.Fehler):
            self.S.holen(sid, "konto-a")
        self.assertEqual(self.leise(self.S.aufraeumen), 1)
        self.assertIn("mitternacht", self.protokoll)
        self.assertTrue(self.leer(s))

    def test_konto_und_dienstende(self):
        a = self.S.holen(self.leise(self.S.neu, "konto-a"), "konto-a")
        b = self.S.holen(self.leise(self.S.neu, "konto-b"), "konto-b")
        self.fuellen(a), self.fuellen(b)
        self.leise(self.S.konto_ende, "konto-a")
        self.assertTrue(self.leer(a))
        self.assertFalse(self.leer(b))
        self.leise(self.S.alle_verwerfen, "dienst beendet")
        self.assertTrue(self.leer(b))
        self.assertEqual(self.S.belegt(), (0, 0))

    def test_obergrenzen(self):
        a = self.S.holen(self.leise(self.S.neu, "konto-a"), "konto-a")
        b = self.S.holen(self.leise(self.S.neu, "konto-b"), "konto-b")
        self.assertTrue(self.S.platz(a, 100))
        self.assertFalse(self.S.platz(a, 101))                           # je Sitzung
        a.dateien["k"] = ("application/pdf", b"x" * 90)
        self.assertFalse(self.S.platz(b, 70))                            # insgesamt 150
        self.assertTrue(self.S.platz(b, 60))

    def test_volltext_treffer(self):
        s = self.S.holen(self.leise(self.S.neu, "konto-a"), "konto-a")
        s.texte.update({"k1": "pap i hpv negativ", "k2": "", "k3": "hpv positiv"})
        self.assertEqual(archiv.treffer_volltext(s, ["HPV", "negativ"]), {"hpv": ["k1", "k3"], "negativ": ["k1"]})

    def test_volltext_aus_pdf_ueber_pipes(self):
        import shutil
        if not shutil.which("pdftotext"):
            self.skipTest("pdftotext fehlt")
        inhalt = b"BT /F1 24 Tf 72 720 Td (Pap I HPV negativ) Tj ET"
        objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
                b"<< /Length %d >>\nstream\n" % len(inhalt) + inhalt + b"\nendstream",
                b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
        pdf, offs = b"%PDF-1.4\n", []
        for i, o in enumerate(objs, 1):
            offs.append(len(pdf))
            pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
        x = len(pdf)
        pdf += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offs)
        pdf += b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % x
        vorher = set(Path(tempfile.gettempdir()).iterdir())
        self.assertEqual(archiv.volltext(pdf, "application/pdf"), "pap i hpv negativ")
        self.assertEqual(archiv.volltext(b"II*\x00", "image/tiff"), "")
        self.assertEqual(set(Path(tempfile.gettempdir()).iterdir()) - vorher, set())


def dicom_datei(spalten=40, zeilen=30, kanaele=3, farbe=b"RGB ", bits=8, pixel=None, explizit=False, name=b"Muster^Erika"):
    """Erfundene DICOM-Datei; der Name steht drin, damit der Test zeigt, dass er nie gelesen wird."""
    import struct

    def el(g, e, v, vr=b"US"):
        if explizit and g != 2:
            if vr in (b"OB", b"OW", b"SQ"):
                return struct.pack("<HH", g, e) + vr + b"\0\0" + struct.pack("<I", len(v)) + v
            return struct.pack("<HH", g, e) + vr + struct.pack("<H", len(v)) + v
        return struct.pack("<HHI", g, e, len(v)) + v
    syntax = b"1.2.840.10008.1.2.1\0" if explizit else b"1.2.840.10008.1.2\0"
    meta = b"\0" * 128 + b"DICM" + struct.pack("<HH", 2, 0x10) + b"UI" + struct.pack("<H", len(syntax)) + syntax
    if pixel is None:
        pixel = bytes([200, 10, 10]) * (spalten * zeilen) if kanaele == 3 else bytes(range(256)) * (spalten * zeilen * bits // 8 // 256 + 1)
        pixel = pixel[:spalten * zeilen * kanaele * bits // 8]
    k = el(0x0010, 0x0010, name, b"PN")
    if not explizit:
        k += struct.pack("<HHI", 0x0008, 0x1111, 0xFFFFFFFF) + struct.pack("<HHI", 0xFFFE, 0xE000, 0) + b"\xfe\xff\xdd\xe0\0\0\0\0"
    k += el(0x28, 2, struct.pack("<H", kanaele)) + el(0x28, 4, farbe, b"CS") + el(0x28, 6, struct.pack("<H", 0))
    k += el(0x28, 0x10, struct.pack("<H", zeilen)) + el(0x28, 0x11, struct.pack("<H", spalten)) + el(0x28, 0x100, struct.pack("<H", bits))
    k += el(0x7FE0, 0x10, pixel, b"OW" if bits == 16 else b"OB")
    return meta + k


def fax_tiff(photometrie=0, streifen=None, text=None):
    """Erfundenes Fax (CCITT G4) wie im Archiv: Verzeichnis bei Byte 8, Photometrie 0, ein oder mehrere Streifen."""
    from PIL import Image, ImageDraw
    import struct
    b, h = 1728, 1100
    im = Image.new("1", (b, h), 1)
    d = ImageDraw.Draw(im)
    d.rectangle((100, 500, 1600, 509), fill=0)
    if text:
        from PIL import ImageFont
        try:
            f = ImageFont.truetype("DejaVuSans.ttf", 70)
        except Exception:
            f = ImageFont.load_default(size=70)
        d.text((150, 200), text, fill=0, font=f)
    puffer = io.BytesIO()
    im.save(puffer, "TIFF", compression="group4", **({"strip_size": streifen} if streifen else {}))
    if photometrie != 0:
        return puffer.getvalue()
    # Photometrie 0 (0 = weiß): Bild vorher umkehren, damit das Fax gleich aussieht
    from PIL import ImageOps
    inv = ImageOps.invert(im.convert("L")).convert("1")
    p2 = io.BytesIO()
    inv.save(p2, "TIFF", compression="group4", strip_size=1 << 26)
    roh = p2.getvalue()
    with Image.open(io.BytesIO(roh)) as x:
        offs, laengen = list(x.tag_v2[273]), list(x.tag_v2[279])
    daten = b"".join(roh[o:o + l] for o, l in zip(offs, laengen))
    if len(offs) != 1:
        return None
    tags = [(256, 3, b), (257, 3, h), (258, 3, 1), (259, 3, 4), (262, 3, 0), (266, 3, 1), (273, 4, None), (277, 3, 1),
            (278, 4, h), (279, 4, len(daten)), (284, 3, 1), (293, 4, 0)]
    start = 8 + 2 + 12 * len(tags) + 4
    out = b"II*\x00" + struct.pack("<I", 8) + struct.pack("<H", len(tags))
    for tag, typ, wert in tags:
        wert = start if wert is None else wert
        out += struct.pack("<HHI", tag, typ, 1) + (struct.pack("<HH", wert, 0) if typ == 3 else struct.pack("<I", wert))
    return out + b"\0\0\0\0" + daten


class Bildformate(unittest.TestCase):
    """J127 (28): Format am Inhalt, DICOM, Fax, Ansehen als PDF; nichts auf der Platte, keine Inhalte im Protokoll."""

    def setUp(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow fehlt")
        self.vorher = set(Path(tempfile.gettempdir()).iterdir())

    def tearDown(self):
        self.assertEqual(set(Path(tempfile.gettempdir()).iterdir()) - self.vorher, set())

    def test_format_am_inhalt(self):
        self.assertEqual(archiv.art_erkennen(dicom_datei()), "dicom")
        self.assertEqual(archiv.art_erkennen(fax_tiff(1)), "tiff")
        self.assertEqual(archiv.art_erkennen(b"%PDF-1.7 ..."), "pdf")
        self.assertEqual(archiv.art_erkennen(b"\xff\xd8\xff\xe0"), "jpeg")
        self.assertEqual(archiv.art_erkennen(b"\0\0\0\0irgendwas"), "anders")

    def test_dicom_varianten(self):
        b = archiv.dicom_bild(dicom_datei())
        self.assertEqual((b.mode, b.size, b.getpixel((5, 5))), ("RGB", (40, 30), (200, 10, 10)))
        b = archiv.dicom_bild(dicom_datei(explizit=True))
        self.assertEqual(b.getpixel((5, 5)), (200, 10, 10))
        grau = archiv.dicom_bild(dicom_datei(kanaele=1, farbe=b"MONOCHROME2", pixel=bytes([30]) * 1200))
        self.assertEqual((grau.mode, grau.getpixel((1, 1))), ("L", 30))
        inv = archiv.dicom_bild(dicom_datei(kanaele=1, farbe=b"MONOCHROME1", pixel=bytes([30]) * 1200))
        self.assertEqual(inv.getpixel((1, 1)), 225)
        import struct
        b16 = archiv.dicom_bild(dicom_datei(kanaele=1, farbe=b"MONOCHROME2", bits=16,
                                            pixel=b"".join(struct.pack("<H", i * 50) for i in range(1200))))
        self.assertEqual((b16.mode, b16.getpixel((0, 0)), b16.getpixel((39, 29))), ("L", 0, 255))

    def test_dicom_name_wird_nie_gelesen(self):
        k = archiv.dicom_kopf(dicom_datei())
        self.assertNotIn("Muster", json.dumps(k))
        self.assertEqual(set(k) - {"syntax", "kanaele", "farbe", "planar", "zeilen", "spalten", "bits", "pixel", "laenge"}, set())

    def test_dicom_vorschau_und_ansehen(self):
        d = dicom_datei()
        self.assertEqual(archiv.vorschau(d, "image/tiff")[:8], b"\x89PNG\r\n\x1a\n")   # im Archiv als TIFF geführt
        self.assertEqual(archiv.anzeige_pdf(d)[:5], b"%PDF-")
        self.assertEqual(archiv.ocr_seiten(d), [])                                        # Ultraschall: keine Texterkennung

    def test_fax_als_pdf_photometrie_0(self):
        import shutil
        if not shutil.which("pdftoppm"):
            self.skipTest("pdftoppm fehlt")
        from PIL import Image
        t = fax_tiff(0)
        pdf = archiv._g4_pdf(t)
        self.assertEqual(archiv.pdf_seiten(pdf), 1)
        bild = Image.open(io.BytesIO(archiv._pdf_seite(pdf, 1, dpi=100))).convert("L")
        w, h = bild.size
        self.assertLess(bild.getpixel((w // 2, int(505 / 1100 * h))), 64)      # Linie schwarz
        self.assertGreater(bild.getpixel((5, 5)), 192)                          # Rand weiß

    def test_fax_mehrere_streifen(self):
        import shutil
        if not shutil.which("pdftoppm"):
            self.skipTest("pdftoppm fehlt")
        from PIL import Image
        t = fax_tiff(1, streifen=8192)
        with Image.open(io.BytesIO(t)) as x:
            self.assertGreater(len(x.tag_v2[273]), 1)
        bild = Image.open(io.BytesIO(archiv._pdf_seite(archiv._g4_pdf(t), 1, dpi=100))).convert("L")
        w, h = bild.size
        self.assertLess(bild.getpixel((w // 2, int(505 / 1100 * h))), 64)
        self.assertGreater(bild.getpixel((5, 5)), 192)

    def test_ansehen(self):
        self.assertEqual(archiv.anzeige_pdf(fax_tiff(0))[:5], b"%PDF-")
        pdf = b"%PDF-1.4 erfunden"
        self.assertIs(archiv.anzeige_pdf(pdf), pdf)                              # PDF bleibt, wie es ist

    def test_unlesbar_nur_kennung_im_protokoll(self):
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            self.assertIsNone(archiv.vorschau(b"\x00\x01\x02\x03 geheimer text", "image/tiff"))
            self.assertIsNone(archiv.anzeige_pdf(b"\x00\x01\x02\x03 geheimer text"))
        self.assertIn("kennung=00010203", aus.getvalue())
        self.assertNotIn("geheim", aus.getvalue())


class Texterkennung(unittest.TestCase):
    """J127 (30): Seiten ohne Textschicht mit Tesseract über Pipes."""

    def setUp(self):
        import shutil
        import subprocess
        if not shutil.which("tesseract") or "deu" not in subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True).stdout:
            self.skipTest("tesseract mit deu fehlt")

    def test_fax_wird_gelesen(self):
        vorher = set(Path(tempfile.gettempdir()).iterdir())
        t = fax_tiff(0, text="Zytologie PAP I")
        seiten = archiv.ocr_seiten(t)
        self.assertEqual(len(seiten), 1)
        text = archiv.ocr(seiten[0])
        self.assertIn("zytologie", text)
        self.assertEqual(set(Path(tempfile.gettempdir()).iterdir()) - vorher, set())

    def test_gescannte_pdf_wird_gelesen(self):
        pdf = archiv._g4_pdf(fax_tiff(1, text="Labor HPV negativ"))
        self.assertEqual(archiv.volltext(pdf, "application/pdf"), "")          # keine Textschicht
        self.assertIn("negativ", " ".join(archiv.ocr(p) for p in archiv.ocr_seiten(pdf)))


class LetzteFormateUndHintergrund(unittest.TestCase):
    """J127 (31), (32)."""

    def setUp(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow fehlt")

    def test_text_erkannt_und_gezeigt(self):
        roh = "\r\n\r\nBeste Grüsse\r\nPraxis Beispiel\r\n".encode("cp1252")
        self.assertEqual(archiv.art_erkennen(roh), "text")
        self.assertEqual(archiv.text_zeichensatz(roh), "windows-1252")
        self.assertEqual(archiv.text_zeichensatz("Grüße".encode("utf-8")), "utf-8")
        self.assertIn("grüsse", archiv.volltext(roh, "text/plain"))
        self.assertEqual(archiv.vorschau(roh, "text/plain")[:8], b"\x89PNG\r\n\x1a\n")
        self.assertIsNone(archiv.anzeige_pdf(roh))                         # Text geht als Text, nicht als PDF
        self.assertEqual(archiv.ocr_seiten(roh), [])

    def test_word(self):
        import zipfile
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Befund &amp; Bericht</w:t></w:r></w:p>"
                                            "<w:p><w:r><w:t>HPV negativ</w:t></w:r></w:p></w:body></w:document>")
        d = puffer.getvalue()
        self.assertEqual(archiv.art_erkennen(d), "docx")
        self.assertEqual(archiv.volltext(d, "application/octet-stream"), "befund & bericht hpv negativ")
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            self.assertEqual(archiv.vorschau(d, "")[:8], b"\x89PNG\r\n\x1a\n")   # (35): Text als Vorschau
            self.assertIsNone(archiv.anzeige_pdf(d))                         # PDF nur über LibreOffice
        self.assertEqual(aus.getvalue(), "")                                # kein „nicht lesbar“ für Word

    def test_abgeschnittene_jpeg(self):
        from PIL import Image, ImageFile
        bild = Image.new("RGB", (400, 300), (200, 30, 30))
        puffer = io.BytesIO()
        bild.save(puffer, "JPEG", quality=90)
        kaputt = puffer.getvalue()[:len(puffer.getvalue()) * 2 // 3]
        self.assertEqual(archiv.vorschau(kaputt, "image/jpeg")[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(archiv.anzeige_pdf(kaputt)[:5], b"%PDF-")
        self.assertFalse(ImageFile.LOAD_TRUNCATED_IMAGES)                  # danach wieder streng

    def test_vorberechnen_und_unlesbar(self):
        S = archiv.Sitzungen(je_sitzung=50 << 20, gesamt=50 << 20)
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
            d = dicom_datei()
            archiv.vorberechnen(S, s, "AbCdEfGhIjKlMnOp", d)
            self.assertEqual({g for (_k, g) in s.vorschauen}, {360, 1100})
            self.assertEqual(s.anzeigen["AbCdEfGhIjKlMnOp"][:5], b"%PDF-")
            archiv.vorberechnen(S, s, "QrStUvWxYz012345", b"\x00\x01\x02\x03 kein bild")
            self.assertIn("QrStUvWxYz012345", s.unlesbar)
            vorher = dict(s.vorschauen)
            archiv.vorberechnen(S, s, "QrStUvWxYz012345", b"\x00\x01\x02\x03 kein bild")   # kein zweiter Versuch
            self.assertEqual(s.vorschauen, vorher)
            S.ende(s.sid, "konto")
        self.assertEqual((s.vorschauen, s.anzeigen, s.unlesbar), ({}, {}, set()))

    def test_vorberechnen_nach_ende_legt_nichts_ab(self):
        S = archiv.Sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
            S.ende(s.sid, "konto")
            archiv.vorberechnen(S, s, "AbCdEfGhIjKlMnOp", dicom_datei())
        self.assertEqual((s.vorschauen, s.anzeigen), ({}, {}))

    def test_groesse_waehrend_ablage(self):
        import threading
        S = archiv.Sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
        stop = threading.Event()

        def ablegen():
            i = 0
            while not stop.is_set():
                s.vorschauen[(str(i % 500), 360)] = b"x"
                s.vorschauen.pop((str((i + 250) % 500), 360), None)
                i += 1
        t = threading.Thread(target=ablegen)
        t.start()
        try:
            for _ in range(300):
                s.groesse()
        finally:
            stop.set()
            t.join()


class ReihenfolgeVorschauVorText(unittest.TestCase):
    """J127 (33): erst alle Kachel-Vorschauen, dann große Vorschauen und Ansehen-PDF, dann die Texterkennung."""

    def test_reihenfolge(self):
        import asyncio
        archiv_web = archiv_web_laden()
        ablauf = []
        alt = (archiv_web._ganz_holen, archiv.vorberechnen, archiv.ocr_plan, archiv.ocr, archiv.volltext)

        def holen(k):
            return "image/tiff", b"II*\x00" + k.encode()

        def vorberechnen(_S, _s, k, _d, groessen=(360, 1100), mit_pdf=True):
            ablauf.append(("vorschau", groessen[0], k))

        def plan(d):
            # (38 b): je Seite eine Aufgabe; die Aufgabe selbst läuft nach den Vorschauen
            return [lambda: ablauf.append(("ocr", d[4:].decode())) or "text"]

        archiv_web._ganz_holen, archiv.vorberechnen = holen, vorberechnen
        archiv.ocr_plan, archiv.ocr, archiv.volltext = plan, (lambda p: "text"), (lambda d, t: "")
        self.addCleanup(lambda: (setattr(archiv_web, "_ganz_holen", alt[0]), setattr(archiv, "vorberechnen", alt[1]),
                                 setattr(archiv, "ocr_plan", alt[2]), setattr(archiv, "ocr", alt[3]),
                                 setattr(archiv, "volltext", alt[4])))
        archiv_web.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None, "ocr": None, "bild": None})
        archiv_web.ocr_einstellung = lambda: (True, 2)
        S = archiv_web.sitzungen()
        liste = {"dokumente": [{"dateien": [{"kennung": f"k{i}"}]} for i in range(5)]}

        async def lauf():
            with contextlib.redirect_stdout(io.StringIO()):
                s = S.holen(S.neu("konto"), "konto")
                await archiv_web.vorab_holen(s, "99001", liste)
                return s
        s = asyncio.run(lauf())
        arten = [a[0] + (str(a[1]) if a[0] == "vorschau" else "") for a in ablauf]
        letzte_klein = max(i for i, a in enumerate(arten) if a == "vorschau360")
        erste_gross = min(i for i, a in enumerate(arten) if a == "vorschau1100")
        erste_ocr = min(i for i, a in enumerate(arten) if a == "ocr")
        letzte_gross = max(i for i, a in enumerate(arten) if a == "vorschau1100")
        self.assertLess(letzte_klein, erste_gross)
        self.assertLess(letzte_gross, erste_ocr)
        self.assertEqual(arten.count("ocr"), 5)
        self.assertTrue(s.holen["99001"]["fertig"])
        self.assertEqual(archiv_web.ZUSTAND["vorschau_aktiv"], 0)
        for pool in ("ocr", "bild"):
            if archiv_web.ZUSTAND[pool]:
                archiv_web.ZUSTAND[pool].shutdown()


def archiv_web_laden():
    """archiv_web ohne aiohttp laden (Platzhalter nur für den Import)."""
    if "aiohttp" not in sys.modules:
        try:
            import aiohttp  # noqa: F401
        except ImportError:
            sys.modules["aiohttp"] = types.SimpleNamespace(web=types.SimpleNamespace(HTTPException=Exception,
                                                                                   HTTPUnauthorized=Exception))
    import archiv_web
    return archiv_web


class WebModulVollstaendig(unittest.TestCase):
    """Anlass 0.10.105: Wächter und Seitenauslieferung fehlten nach einem Umbau; johm wäre nicht gestartet."""

    def test_attach_und_waechter(self):
        w = archiv_web_laden()
        for name in ("mine", "guard", "attach", "heim", "seite", "konto", "_koerper", "_sitzung", "holen", "erneuern"):
            self.assertTrue(callable(getattr(w, name, None)), name)
        routen = []
        app = types.SimpleNamespace(cleanup_ctx=[], router=types.SimpleNamespace(
            add_get=lambda pfad, h: routen.append(("GET", pfad, h)), add_post=lambda pfad, h: routen.append(("POST", pfad, h))))
        w.attach(app)
        self.assertIn(("GET", "/johm/archiv", w.heim), routen)
        self.assertTrue(all(callable(h) for _m, _p, h in routen))
        desk = (ROOT / "quelle" / "desk.py").read_text(encoding="utf-8")
        for name in re.findall(r"archiv_web\.(\w+)", desk):
            self.assertTrue(hasattr(w, name), name)


class KennungErneuern(unittest.TestCase):
    """J127 (34): unbekannte Kennung -> Liste einmal neu abfragen, gleiche Datei mit neuer Kennung."""

    def test_erneuern_einmal_fuer_alle(self):
        import asyncio
        w = archiv_web_laden()
        w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "erneuern": {}})
        S = w.sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")

        def liste(prefix):
            return {"dokumente": [{"datum": "2026-0%d-01" % i, "art_code": "11", "beschreibung": "B%d" % i, "freitext": "",
                                   "dateien": [{"kennung": "%s%015d" % (prefix, i)}]} for i in range(1, 6)]}
        alt, neu = liste("a"), liste("n")
        neu["dokumente"].reverse()                                   # andere Reihenfolge, Zuordnung über Inhalt
        s.listen[("99001", (), "", "")] = alt
        abfragen = []
        orig = (w._ganz_holen, archiv.dokumente)

        def holen(k):
            if k.startswith("a"):
                raise archiv.Fehler(410, "x", "KENNUNG_ABGELAUFEN")
            return "application/pdf", b"%PDF-" + k.encode()

        def dokumente(*schluessel):
            abfragen.append(schluessel)
            return neu
        w._ganz_holen, archiv.dokumente = holen, dokumente
        self.addCleanup(lambda: (setattr(w, "_ganz_holen", orig[0]), setattr(archiv, "dokumente", orig[1])))

        async def lauf():
            with contextlib.redirect_stdout(io.StringIO()):
                return await asyncio.gather(*(w.holen(s, f["kennung"]) for d in alt["dokumente"] for f in d["dateien"]))
        ergebnisse = asyncio.run(lauf())
        self.assertEqual(len(abfragen), 1)                           # nur eine Neuabfrage für fünf Abrufe
        for (typ, daten), d in zip(ergebnisse, alt["dokumente"]):
            i = int(d["dateien"][0]["kennung"][1:])
            self.assertEqual(daten, b"%PDF-" + ("n%015d" % i).encode())  # richtiges Dokument trotz anderer Reihenfolge
        self.assertIn(alt["dokumente"][0]["dateien"][0]["kennung"], s.dateien)   # Seite behält ihre Kennung

    def test_zuordnen(self):
        a = {"dokumente": [{"datum": "1", "art_code": "8", "beschreibung": "x", "freitext": "", "dateien": [{"kennung": "A1"}, {"kennung": "A2"}]},
                           {"datum": "1", "art_code": "8", "beschreibung": "x", "freitext": "", "dateien": [{"kennung": "A3"}, {"kennung": "A4"}]}]}
        n = {"dokumente": [{"datum": "1", "art_code": "8", "beschreibung": "x", "freitext": "", "dateien": [{"kennung": "N1"}, {"kennung": "N2"}]},
                           {"datum": "1", "art_code": "8", "beschreibung": "x", "freitext": "", "dateien": [{"kennung": "N3"}, {"kennung": "N4"}]}]}
        self.assertEqual(archiv.zuordnen(a, n), {"A1": "N1", "A2": "N2", "A3": "N3", "A4": "N4"})
        self.assertEqual(archiv.zuordnen(a, {"dokumente": []}), {})


class ZaehlerVorabHolen(unittest.TestCase):
    """Fehler bis 0.10.107: Holte ein Klick eine Datei vor dem Vorab-Holen, oder scheiterte sie, blieb der Zähler
    stehen („9/93“) und die Datei bekam weder Volltext noch Hintergrund-Vorschau."""

    def test_jede_datei_einmal(self):
        import asyncio
        w = archiv_web_laden()
        verarbeitet = []
        alt = (w._ganz_holen, archiv.vorberechnen, archiv.volltext)

        def holen(k):
            if k == "k3":
                raise archiv.Fehler(503, "x", "DATEI_NICHT_LESBAR")
            if k == "k0":
                s.dateien["k1"] = ("application/pdf", b"%PDF-k1")       # „Klick“ holt k1 währenddessen
            return "application/pdf", b"%PDF-" + k.encode()

        w._ganz_holen = holen
        archiv.vorberechnen = lambda _S, _s, k, _d, g=(360, 1100), p=True: verarbeitet.append((k, g[0]))
        archiv.volltext = lambda d, t: "text " + d[5:].decode()
        self.addCleanup(lambda: (setattr(w, "_ganz_holen", alt[0]), setattr(archiv, "vorberechnen", alt[1]),
                                 setattr(archiv, "volltext", alt[2])))
        w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None, "ocr": None, "bild": None})
        w.ocr_einstellung = lambda: (False, 1)
        S = w.sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
        liste = {"dokumente": [{"dateien": [{"kennung": f"k{i}"}]} for i in range(5)]}

        async def lauf():
            w.ZUSTAND["sperre"] = asyncio.Semaphore(1)
            with contextlib.redirect_stdout(io.StringIO()):
                await w.vorab_holen(s, "99001", liste)
        asyncio.run(lauf())
        st = s.holen["99001"]
        self.assertEqual((st["geholt"], st["gesamt"], st["fertig"]), (5, 5, True))
        self.assertEqual(s.texte.get("k1"), "text k1")                  # vom Klick geholt, trotzdem Volltext
        self.assertIn(("k1", 360), verarbeitet)
        self.assertNotIn("k3", s.dateien)
        for pool in ("ocr", "bild"):
            if w.ZUSTAND[pool]:
                w.ZUSTAND[pool].shutdown()


def minimal_docx(text="CTG unauffällig, Basalfrequenz normal"):
    import zipfile
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   f'<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p><w:p><w:r><w:t>Zweite Zeile</w:t></w:r></w:p></w:body></w:document>')
    return puffer.getvalue()


class BueroUndMehrereDateien(unittest.TestCase):
    """J127 (35)–(37)."""

    def setUp(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow fehlt")

    def ram_reste(self):
        return sorted(n for n in os.listdir("/dev/shm") if n.startswith("johm-archiv-") and n != "johm-archiv-lo-profil")

    def test_formate(self):
        import zipfile
        self.assertEqual(archiv.art_erkennen(minimal_docx()), "docx")
        p = io.BytesIO()
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("xl/workbook.xml", "<workbook/>")
        self.assertEqual(archiv.art_erkennen(p.getvalue()), "xlsx")
        self.assertEqual(archiv.art_erkennen(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100), "ole")
        self.assertEqual(archiv.art_erkennen(b"{\\rtf1\\ansi Befund}"), "rtf")

    def test_word_sofort_als_text(self):
        d = minimal_docx()
        self.assertEqual(archiv.vorschau(d, "")[:8], b"\x89PNG\r\n\x1a\n")
        self.assertIn("ctg unauffällig", archiv.volltext(d, ""))
        self.assertEqual(archiv.docx_text(d).splitlines()[:2], ["CTG unauffällig, Basalfrequenz normal", "Zweite Zeile"])

    def test_word_mit_libreoffice_nur_im_ram(self):
        if not archiv.soffice():
            self.skipTest("LibreOffice fehlt")
        vorher = set(Path(tempfile.gettempdir()).iterdir())
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            pdf = archiv.buero_pdf(minimal_docx())
        self.assertEqual(pdf[:5], b"%PDF-")
        self.assertIn("ctg unauffällig", archiv.volltext(pdf, "application/pdf"))
        self.assertEqual(self.ram_reste(), [])                               # RAM-Ordner gelöscht
        self.assertEqual(set(Path(tempfile.gettempdir()).iterdir()) - vorher, set())
        self.assertNotIn("CTG", aus.getvalue())

    def test_vorberechnen_word_ersetzt_text_durch_pdf(self):
        if not archiv.soffice():
            self.skipTest("LibreOffice fehlt")
        S = archiv.Sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
            archiv.vorberechnen(S, s, "k", minimal_docx(), (360,), False)
            text_vorschau = s.vorschauen[("k", 360)]
            archiv.vorberechnen(S, s, "k", minimal_docx(), (1100,), True)
        self.assertEqual(s.anzeigen["k"][:5], b"%PDF-")
        self.assertNotEqual(s.vorschauen[("k", 360)], text_vorschau)          # ersetzt durch die PDF-Seite
        self.assertNotIn("k", s.unlesbar)

    def test_ram_ordner_auch_bei_fehler_weg(self):
        with self.assertRaises(RuntimeError):
            with archiv.ram_ordner() as o:
                open(os.path.join(o, "x"), "wb").write(b"geheim")
                raise RuntimeError
        self.assertEqual(self.ram_reste(), [])

    def test_mehrere_dateien_eine_pdf_und_zip(self):
        import zipfile
        a = archiv._g4_pdf(fax_tiff(1))
        b = archiv.anzeige_pdf(dicom_datei())
        alle = archiv.pdf_zusammen([a, b])
        self.assertEqual(archiv.pdf_seiten(alle), 2)
        self.assertEqual(self.ram_reste(), [])
        originale = [("image/tiff", fax_tiff(1)), ("image/tiff", dicom_datei()), ("application/pdf", a)]
        paket = archiv.zip_originale(originale)
        with zipfile.ZipFile(io.BytesIO(paket)) as z:
            self.assertEqual(z.namelist(), ["dokument-1.tiff", "dokument-2.tiff", "dokument-3.pdf"])
            for (typ, daten), name in zip(originale, z.namelist()):
                self.assertEqual(z.read(name), daten)                      # Byte für Byte unverändert

    def test_vorschau_seite_n(self):
        from PIL import Image
        seiten = [Image.new("L", (300, 400), v) for v in (30, 120, 220)]
        p = io.BytesIO()
        seiten[0].save(p, "TIFF", save_all=True, append_images=seiten[1:])
        d = p.getvalue()
        for n, v in ((1, 30), (2, 120), (3, 220)):
            with Image.open(io.BytesIO(archiv.vorschau(d, "image/tiff", 200, n))) as b:
                self.assertEqual(b.getpixel((5, 5)), v)
        self.assertIsNone(archiv.vorschau(d, "image/tiff", 200, 4))

    def test_archiv_fehler_einmal(self):
        import asyncio
        w = archiv_web_laden()
        w.ZUSTAND.update({"sitzungen": archiv.Sitzungen()})
        S = w.sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
        aufrufe = []

        def holen(k):
            aufrufe.append(k)
            raise archiv.Fehler(422, "Im Praxisarchiv nicht lesbar.", "DATEI_NICHT_LESBAR")
        alt = w._ganz_holen
        w._ganz_holen = holen
        self.addCleanup(lambda: setattr(w, "_ganz_holen", alt))
        for _ in range(3):
            with self.assertRaises(archiv.Fehler) as f:
                asyncio.run(w.holen(s, "AbCdEfGhIjKlMnOp"))
            self.assertEqual(f.exception.text, "Im Praxisarchiv nicht lesbar.")
        self.assertEqual(len(aufrufe), 1)
        self.assertIn("AbCdEfGhIjKlMnOp", s.archiv_fehler)

    def test_dienstmeldung_nicht_lesbar(self):
        EINST.clear()
        EINST["archiv"] = {"adresse": "https://archiv.example.org"}
        tmp = Path(tempfile.mkdtemp(prefix="archiv-test-"))
        (tmp / "archiv-johm").write_text("t")
        os.environ["CREDENTIALS_DIRECTORY"] = str(tmp)

        class Oeffner:
            def open(self, req, timeout=0):
                raise HTTPError(req.full_url, 502, "x", {}, io.BytesIO(b'{"code": "DATEI_NICHT_LESBAR"}'))
        alt = archiv._oeffner
        archiv._oeffner = lambda cfg: Oeffner()
        self.addCleanup(lambda: setattr(archiv, "_oeffner", alt))
        with self.assertRaises(archiv.Fehler) as f:
            archiv.datei_oeffnen("AbCdEfGhIjKlMnOp")
        self.assertEqual((f.exception.status, f.exception.code, f.exception.text), (422, "DATEI_NICHT_LESBAR", "Im Praxisarchiv nicht lesbar."))

class BedienungUndRuhe(unittest.TestCase):
    """J127 (38)."""

    def test_freitext_lesbar(self):
        f = archiv.freitext_lesbar
        self.assertEqual(f("['KV-PAP I (HPV-neg.)']"), "KV-PAP I (HPV-neg.)")
        self.assertEqual(f("['a', ' b ']"), "a; b")
        self.assertEqual(f("[kaputt"), "[kaputt")
        self.assertEqual(f("[1+1]"), "[1+1]")                 # kein Literal: unverändert, nichts ausgewertet
        self.assertEqual(f(None), "")
        self.assertEqual(f(["x", "y"]), "x; y")

    def test_aenderungen_seit(self):
        s = archiv.Sitzung("sid", "konto", "2026-12-08")
        self.assertEqual(s.seit(0), (0, []))
        s.merke("k1"); s.merke("k2")
        st, ks = s.seit(0)
        self.assertEqual((st, ks), (2, ["k1", "k2"]))
        s.merke("k1")
        self.assertEqual(s.seit(2), (3, ["k1"]))
        self.assertEqual(s.seit(3), (3, []))
        self.assertEqual((s.personen, s.holen), (set(), {}))

    def test_verwerfen_leert_hashes_und_aenderungen(self):
        S = archiv.Sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
            s.hashes["k"] = "abc"; s.merke("k")
            S._verworfen(s, "test")
        self.assertEqual((s.hashes, s.aenderung), ({}, {}))

    def test_ocr_plan_je_seite(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow fehlt")
        import functools
        self.assertEqual(archiv.ocr_plan(dicom_datei()), [])
        self.assertEqual(archiv.ocr_plan(b"nur ein bisschen Text\r\n"), [])
        plan = archiv.ocr_plan(fax_tiff(0))
        self.assertEqual(len(plan), 1)
        self.assertTrue(all(isinstance(a, functools.partial) for a in plan))
        pdf = archiv._g4_pdf(fax_tiff(1))
        if archiv.pdf_seiten(pdf):
            plan = archiv.ocr_plan(pdf)
            self.assertEqual([a.args[1] for a in plan], list(range(1, archiv.pdf_seiten(pdf) + 1)))

    def test_texterkennung_seiten_parallel(self):
        import asyncio
        import functools
        import threading
        import time
        w = archiv_web_laden()
        alt = (archiv.ocr_plan,)
        self.addCleanup(lambda: setattr(archiv, "ocr_plan", alt[0]))
        gleichzeitig, hoechst, sp = [0], [0], threading.Lock()

        def seite(n):
            with sp:
                gleichzeitig[0] += 1; hoechst[0] = max(hoechst[0], gleichzeitig[0])
            time.sleep(0.05)
            with sp:
                gleichzeitig[0] -= 1
            return f"seite{n}"
        archiv.ocr_plan = lambda d: [functools.partial(seite, n) for n in range(4)]
        w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None, "ocr": None, "bild": None, "vorschau_aktiv": 0})
        w.ocr_einstellung = lambda: (True, 4)
        S = w.sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
        stand = {"seiten": 0, "erkannt": 0}

        async def lauf():
            with contextlib.redirect_stdout(io.StringIO()):
                await w.texterkennung(s, "k1", b"%PDF-", stand)
        asyncio.run(lauf())
        self.assertEqual(s.texte["k1"], "seite0 seite1 seite2 seite3")     # Reihenfolge der Seiten bleibt
        self.assertEqual((stand["seiten"], stand["erkannt"]), (4, 4))
        self.assertGreater(hoechst[0], 1)                                    # Seiten liefen gleichzeitig
        for pool in ("ocr", "bild"):
            if w.ZUSTAND[pool]:
                w.ZUSTAND[pool].shutdown()

    def test_seite_kennt_die_bedienelemente(self):
        html = (ROOT / "quelle" / "archiv.html").read_text(encoding="utf-8")
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        for i in ("personen", "chips", "zone-links", "zone-rechts", "gross-rahmen", "gross-titel", "gross-seite", "gross-wahl", "gross-voll"):
            self.assertIn(f'id="{i}"', html, i)
            self.assertIn(f'"{i}"', js, i)
        for i in re.findall(r'\$\("([\w-]+)"\)', js):
            self.assertIn(f'id="{i}"', html, i)
        self.assertNotIn("innerHTML", js)                                   # nur textContent/el()
        self.assertIn("seit: S.stempel", js)

    def test_jede_aufgerufene_funktion_ist_definiert(self):
        """Anlass 0.10.110 vor dem Merge: blaettern() und aktuelleSeite() waren beim Umbau entfallen; die Liste wäre
        leer geblieben, ohne dass ein Python-Test es merkt."""
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        ohne = re.sub(r'"(?:[^"\\]|\\.)*"|`[^`]*`|//[^\n]*', " ", js)
        aufrufe = set(re.findall(r"(?<![\w.$])([A-Za-z_]\w*)\s*\(", ohne))
        definiert = set(re.findall(r"function\s+(\w+)", ohne)) | set(re.findall(r"(?:const|let|var)\s+(\w+)\s*=", ohne))
        bekannt = {"Error", "DOMParser", "TextDecoder", "EventSource", "URLSearchParams", "RegExp", "IntersectionObserver", "Map", "Set", "String", "catch", "clearTimeout", "encodeURIComponent",
                   "fetch", "for", "if", "while", "switch", "return", "requestAnimationFrame", "setInterval", "setTimeout",
                   "Math", "Object", "JSON", "Number", "Array", "Date", "Promise"}
        self.assertEqual(aufrufe - definiert - bekannt, set())

    def test_zeitachse_und_sprungleiste(self):
        """J127 (39)–(41)."""
        html = (ROOT / "quelle" / "archiv.html").read_text(encoding="utf-8")
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        css = (ROOT / "quelle" / "archiv.css").read_text(encoding="utf-8")
        for a in ("kacheln", "liste", "zeit"):
            self.assertIn(f'data-ansicht="{a}"', html)
        self.assertIn('id="sprung"', html)
        for f in ("zeitGruppen", "zeigeSprung", "springen", "sprungMarkieren", "ansichtSetzen", "jahrMonat"):
            self.assertIn("function " + f + "(", js)
        self.assertIn('"m-" + j + "-" + m', js)                               # Monatszeilen als Sprungziel
        self.assertIn("Math.floor(i / JE_SEITE)", js)                         # Sprung auch auf andere Hunderterseiten
        self.assertIn("[hidden]{display:none!important}", css)               # hidden schlägt display:flex
        self.assertIn(".kacheln.zeit-an", css)

    def test_kacheln_ohne_zwischenzeilen(self):
        """J127 (42): Zwischenzeilen nur in Liste und Zeitachse; in den Kacheln springt die Leiste zur ersten Kachel."""
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        self.assertIn('const zeilen = nachDatum && S.ansicht !== "kacheln";', js)
        self.assertNotIn("if (nachDatum && j !== jahr)", js)
        self.assertIn("(k && k.el)", js)
        self.assertIn('"data-jahr": dj', js)

    def test_chips_wie_paperless(self):
        """J127 (43): mehrere Art-Filter, einzeln entfernbar, „Filter zurücksetzen“ leert sie und zeigt, ob etwas wirkt."""
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        css = (ROOT / "quelle" / "archiv.css").read_text(encoding="utf-8")
        self.assertNotIn("chipArt ", js.replace("chipArten", ""))
        self.assertIn("S.chipArten.has(d.art_code)", js)
        rueck = js[js.index('$("freset").addEventListener'):]
        self.assertIn("S.chipArten.clear()", rueck[:rueck.index("\n  });")])
        self.assertIn("artFilter(d.art_code, true)", js)                    # Etikett setzt den Filter
        self.assertIn("#freset.aktiv", css)

    def test_auswahl_oben_leeren_und_leiste_neben_liste(self):
        """J127 (44), (45)."""
        html = (ROOT / "quelle" / "archiv.html").read_text(encoding="utf-8")
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        css = (ROOT / "quelle" / "archiv.css").read_text(encoding="utf-8")
        kopf = html[html.index("Auswahl zum Versand ("):]
        self.assertLess(kopf.index('id="selleeren"'), kopf.index("</div>"))       # im Kopf des Kastens
        self.assertIn('$("selleeren").hidden = !S.sel.size;', js)
        rahmen = html[html.index('class="liste-rahmen"'):]
        self.assertLess(rahmen.index('id="docs"'), rahmen.index('id="sprung"'))   # Leiste rechts neben der Liste
        sprung = css[css.index(".sprung{"):]
        self.assertNotIn("position:fixed", sprung[:sprung.index("}")])            # die Leiste nicht am Fensterrand
        self.assertIn(".sprung{position:sticky", css)


class DienstNichtErreichbar(unittest.TestCase):
    """J127 (46): Verbindungsaufbau höchstens VERBINDEN_S, danach die volle Frist für die Antwort; klare Fehlerarten."""

    @classmethod
    def setUpClass(cls):
        import shutil
        import subprocess
        if not shutil.which("openssl"):
            raise unittest.SkipTest("openssl fehlt")
        cls.d = tempfile.mkdtemp()
        cls.crt, cls.key = os.path.join(cls.d, "c.pem"), os.path.join(cls.d, "k.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1",
                        "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", cls.key, "-out", cls.crt],
                       check=True, capture_output=True)

    def setUp(self):
        self.alt = (archiv.einstellungen, archiv.VERBINDEN_S)
        self.addCleanup(lambda: (setattr(archiv, "einstellungen", self.alt[0]), setattr(archiv, "VERBINDEN_S", self.alt[1])))
        archiv.VERBINDEN_S = 0.3

    def dienst(self, adresse):
        archiv.einstellungen = lambda: {"adresse": adresse, "token": "t", "ca_datei": self.crt}

    def lauscher(self, tls):
        """Server, der annimmt (mit TLS-Handshake oder ohne) und dann schweigt."""
        import socket
        import ssl
        roh = socket.socket()
        roh.bind(("127.0.0.1", 0))
        roh.listen(8)
        port = roh.getsockname()[1]
        offen = []
        halt = threading.Event()

        def lauf():
            ctx = None
            if tls:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.load_cert_chain(self.crt, self.key)
            roh.settimeout(0.1)
            while not halt.is_set():
                try:
                    c, _ = roh.accept()
                except OSError:
                    continue
                if ctx:
                    try:
                        c = ctx.wrap_socket(c, server_side=True)
                    except OSError:
                        pass
                offen.append(c)                 # nichts senden
        t = threading.Thread(target=lauf, daemon=True)
        t.start()

        def ende():
            halt.set()
            t.join(2)
            for c in offen:
                c.close()
            roh.close()
        self.addCleanup(ende)
        return port

    def test_niemand_lauscht(self):
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()                                   # Port frei, niemand lauscht
        self.dienst(f"https://127.0.0.1:{port}")
        with self.assertRaises(archiv.Fehler) as cm:
            archiv.oeffnen("status", timeout=60)
        self.assertEqual((cm.exception.status, cm.exception.code), (503, "NICHT_ERREICHBAR"))
        self.assertIn("nicht erreichbar", cm.exception.text)

    def test_keine_antwort_beim_aufbau_kurze_frist(self):
        port = self.lauscher(tls=False)            # TCP ja, TLS-Handshake nie
        self.dienst(f"https://127.0.0.1:{port}")
        beginn = time.monotonic()
        with self.assertRaises(archiv.Fehler) as cm:
            archiv.oeffnen("status", timeout=60)
        self.assertLess(time.monotonic() - beginn, 3)   # nicht 60 s
        self.assertEqual(cm.exception.code, "NICHT_ERREICHBAR")

    def test_antwort_bleibt_aus_volle_frist(self):
        port = self.lauscher(tls=True)             # Verbindung steht, Antwort kommt nie
        self.dienst(f"https://127.0.0.1:{port}")
        beginn = time.monotonic()
        with self.assertRaises(archiv.Fehler) as cm:
            archiv.oeffnen("status", timeout=1.0)
        dauer = time.monotonic() - beginn
        self.assertEqual((cm.exception.status, cm.exception.code), (504, "ZEITUEBERSCHREITUNG"))
        self.assertGreaterEqual(dauer, 0.9)                 # die Frist der Antwort, nicht VERBINDEN_S
        self.assertLess(dauer, 5)

    def test_vorab_holen_haelt_an(self):
        import asyncio
        w = archiv_web_laden()
        aufrufe = []
        alt = (w._ganz_holen, archiv.vorberechnen, archiv.volltext)

        def holen(k):
            aufrufe.append(k)
            time.sleep(0.05)
            raise archiv.Fehler(503, archiv.NICHT_ERREICHBAR, "NICHT_ERREICHBAR")
        w._ganz_holen = holen
        archiv.vorberechnen = lambda *a, **k: None
        archiv.volltext = lambda d, t: ""
        self.addCleanup(lambda: (setattr(w, "_ganz_holen", alt[0]), setattr(archiv, "vorberechnen", alt[1]),
                                 setattr(archiv, "volltext", alt[2])))
        w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None, "ocr": None, "bild": None, "vorschau_aktiv": 0})
        w.ocr_einstellung = lambda: (False, 1)
        S = w.sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("konto"), "konto")
        liste = {"dokumente": [{"dateien": [{"kennung": f"k{i}"}]} for i in range(40)]}

        async def lauf():
            w.ZUSTAND["sperre"] = asyncio.Semaphore(w.PARALLEL)
            with contextlib.redirect_stdout(io.StringIO()):
                await w.vorab_holen(s, "99001", liste)
        asyncio.run(lauf())
        st = s.holen["99001"]
        self.assertTrue(st["dienst_weg"] and st["fertig"])
        self.assertEqual(st["geholt"], 40)                       # jede Datei gezählt, der Zähler bleibt nicht stehen
        self.assertLessEqual(len(aufrufe), w.PARALLEL + 1)        # nicht 40 einzelne Versuche
        for pool in ("ocr", "bild"):
            if w.ZUSTAND[pool]:
                w.ZUSTAND[pool].shutdown()

    def test_seite_bietet_erneut_versuchen(self):
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        self.assertIn('"Erneut versuchen"', js)
        self.assertIn("e.code = (d && d.code)", js)
        self.assertIn("fehlerZeigen(e.message, e.code)", js)
        self.assertEqual(js.count(archiv.NICHT_ERREICHBAR), 1)       # derselbe Satz wie im Dienst


class VergroesserungBeimUeberfahren(unittest.TestCase):
    """J127 (47)."""

    def test_nur_maus_verzoegert_ohne_klicks(self):
        html = (ROOT / "quelle" / "archiv.html").read_text(encoding="utf-8")
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        css = (ROOT / "quelle" / "archiv.css").read_text(encoding="utf-8")
        self.assertIn('id="lupe" class="schwebelupe"', html)
        self.assertIn('e.pointerType !== "mouse"', js)                       # nicht auf Touch
        self.assertIn("setTimeout(() => lupeZeigen(img, k, rahmen), 500)", js)   # J130 (44): mit Rahmen
        self.assertIn('window.addEventListener("scroll", lupeWeg', js)
        self.assertIn('e.key === "Escape") lupeWeg()', js)
        self.assertIn("pointer-events:none", css[css.index(".schwebelupe{"):])
        lupe = css[css.index(".lupe{"):]
        self.assertNotIn("position:fixed", lupe[:lupe.index("}")])               # Suchfeld-Symbol „lupe“ bleibt unberührt


class Seite(unittest.TestCase):
    def test_keine_inline_stile_oder_skripte(self):
        """Die Sicherheitsregel der Seite (default-src 'self') verbietet Inline-Stile und -Skripte."""
        html = (ROOT / "quelle" / "archiv.html").read_text(encoding="utf-8")
        self.assertNotRegex(html, r"\sstyle=|<style|<script>|\son\w+=")
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        self.assertNotIn("localStorage", js)
        self.assertNotIn("innerHTML", js)

    def test_kopfzeile_hat_archiv(self):
        self.assertIn('href="/johm/archiv/"', (ROOT / "quelle" / "index.html").read_text(encoding="utf-8"))

    def test_installer_kennt_alle_dateien(self):
        dateien = set((ROOT / "installer" / "dateien.txt").read_text(encoding="utf-8").split())
        fuss = (ROOT / "installer" / "fuss.sh").read_text(encoding="utf-8")
        for name in ("archiv.py", "archiv_web.py", "archiv.html", "archiv.js", "archiv.css"):
            self.assertIn(name, dateien)
            self.assertIn(" " + name + " ", fuss)
            self.assertIn('"' + name + '"', fuss)
        self.assertIn("LoadCredential=archiv-johm:", fuss)

class HochladenVomPc(unittest.TestCase):
    """J144 (19): eine Datei vom PC landet als Dokument „Vom PC“ in der Sitzung und ist damit für den Versand wählbar."""

    def test_datei_in_der_sitzung_und_auswaehlbar(self):
        import asyncio
        import base64
        w = archiv_web_laden()
        alt_web = w.web
        w.web = types.SimpleNamespace(json_response=lambda d, **k: d)
        self.addCleanup(lambda: setattr(w, "web", alt_web))
        w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None})
        sid = w.sitzungen().neu("konto-1")
        s = w.sitzungen().holen(sid, "konto-1")

        class Req(dict):
            def __init__(self, body):
                super().__init__(konto="konto-1")
                self.body = body

            async def json(self):
                return self.body
        body = {"sitzung": sid, "patient": "99001", "name": "Brief <Test>.pdf", "daten": base64.b64encode(b"%PDF-1.4 erfunden").decode()}
        with self.assertRaises(archiv.Fehler):              # Person noch nicht in der Sitzung
            asyncio.run(w.hochladen(Req(body)))
        s.personen.add("99001")
        k = asyncio.run(w.hochladen(Req(body)))["kennung"]
        self.assertTrue(archiv.KENNUNG.match(k))
        self.assertEqual(s.dateien[k][1], b"%PDF-1.4 erfunden")
        d, f = w._datei_der_person(s, "99001", k)
        self.assertEqual((d["art"], d["beschreibung"]), ("Vom PC", "Brief _Test_.pdf"))
        self.assertEqual(len(w._auswahl(s, "99001", {"dateien": [k]})), 1)
        self.assertIsNone(w._datei_der_person(s, "99002", k))   # gehört nur zu dieser Person
        with self.assertRaises(archiv.Fehler):
            asyncio.run(w.hochladen(Req(dict(body, daten="kein base64!"))))


if __name__ == "__main__":
    unittest.main()


class VorratBeimKlingeln(unittest.TestCase):
    """J138 (7): beim Klingeln Dateien und Kachel-Vorschauen in einen Vorrat; die Seite übernimmt ihn."""

    def setUp(self):
        w = self.w = archiv_web_laden()
        self.ablauf = []
        alt = (w._ganz_holen, archiv.vorberechnen, archiv.volltext, archiv.dokumente, archiv.einstellungen, w.ocr_einstellung)
        self.addCleanup(lambda: (setattr(w, "_ganz_holen", alt[0]), setattr(archiv, "vorberechnen", alt[1]),
                                 setattr(archiv, "volltext", alt[2]), setattr(archiv, "dokumente", alt[3]),
                                 setattr(archiv, "einstellungen", alt[4]), setattr(w, "ocr_einstellung", alt[5])))
        w._ganz_holen = lambda k: ("application/pdf", b"%PDF-" + k.encode())

        def vorberechnen(_S, s, k, _d, groessen=(360, 1100), mit_pdf=True):
            for g in groessen:
                self.ablauf.append((g, k))
                s.vorschauen.setdefault((k, g), b"png")
        archiv.vorberechnen = vorberechnen
        archiv.volltext = lambda d, t: ""
        archiv.einstellungen = lambda: {"url": "https://archiv.test"}
        self.liste = {"dokumente": [{"dateien": [{"kennung": f"k{i}"}]} for i in range(3)]}
        self.gefragt = []
        archiv.dokumente = lambda *a: self.gefragt.append(a) or self.liste
        w.ocr_einstellung = lambda: (False, 1)
        w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None, "ocr": None, "bild": None, "vorschau_aktiv": 0})
        w.VORRAT.clear()
        self.addCleanup(w.VORRAT.clear)
        self.addCleanup(lambda: [w.ZUSTAND[p].shutdown() for p in ("ocr", "bild") if w.ZUSTAND[p]])

    def lauf(self, coro):
        import asyncio

        async def mit_sperre():
            self.w.ZUSTAND["sperre"] = asyncio.Semaphore(self.w.PARALLEL)
            with contextlib.redirect_stdout(io.StringIO()) as aus:
                r = await coro()
                await asyncio.sleep(0.2)                     # angestoßene Aufgaben auslaufen lassen
            self.aus = aus.getvalue()
            return r
        return asyncio.run(mit_sperre())

    def test_vorrat_nur_kacheln_dann_uebernommen(self):
        w, S = self.w, None

        async def schritte():
            await w.vorrat_doks("99001")
            S = w.sitzungen()
            v = S.holen(w.VORRAT["99001"], w.VORRAT_KONTO)
            self.assertEqual(sorted(v.dateien), ["k0", "k1", "k2"])
            self.assertEqual(sorted(g for g, _k in self.ablauf), [360, 360, 360])   # nur Kachel-Vorschauen
            await w.vorrat_doks("99001")                                         # kein zweiter Vorrat
            self.assertEqual(len(self.gefragt), 1)
            s = S.holen(S.neu("konto"), "konto")
            self.assertTrue(w.vorrat_uebernehmen(s, "99001"))
            self.assertFalse(S.lebt(v))
            self.assertEqual(w.VORRAT, {})
            self.assertEqual(sorted(s.dateien), ["k0", "k1", "k2"])
            self.assertIn(("99001", (), "", ""), s.listen)
            return s
        s = self.lauf(schritte)
        self.assertEqual(self.gefragt, [("99001", (), "", "")])                # die Liste nur einmal geholt
        self.assertEqual(sorted(k for g, k in self.ablauf if g == 1100), ["k0", "k1", "k2"])   # die Seite macht den Rest
        self.assertEqual(s.holen["99001"]["geholt"], 3)
        self.assertIn("vorrat übernommen 3", self.aus)
        self.assertNotIn("Muster", self.aus)

    def test_ohne_vorrat_nichts(self):
        w = self.w

        async def schritte():
            S = w.sitzungen()
            s = S.holen(S.neu("konto"), "konto")
            return w.vorrat_uebernehmen(s, "99001")
        self.assertFalse(self.lauf(schritte))

    def test_ohne_archiv_kein_vorrat(self):
        archiv.einstellungen = lambda: {}
        self.lauf(lambda: self.w.vorrat_doks("99001"))
        self.assertEqual((self.gefragt, self.w.VORRAT), ([], {}))

    def test_aufraeumen_haelt_vorrat_bis_zur_frist(self):
        S = archiv.Sitzungen()
        with contextlib.redirect_stdout(io.StringIO()):
            s = S.holen(S.neu("anruf-vorrat"), "anruf-vorrat")
            s.letzte = time.monotonic() - 150                     # länger als LEBEN ohne Lebenszeichen
            s.halten_bis = time.monotonic() + 30
            self.assertEqual(S.aufraeumen(), 0)
            s.halten_bis = time.monotonic() - 1
            self.assertEqual(S.aufraeumen(), 1)


class SeitenbildGroesse(unittest.TestCase):
    """J127 (30) Nachtrag 2026-12-08: feste längste Kante statt dpi – übergroße Scanseiten werden nicht riesig."""

    def test_dpi_wird_zur_laengsten_kante(self):
        gerufen = []
        alt = archiv.subprocess.run
        self.addCleanup(lambda: setattr(archiv.subprocess, "run", alt))
        archiv.subprocess.run = lambda arg, **k: gerufen.append(arg) or types.SimpleNamespace(returncode=1, stdout=b"")
        archiv._pdf_seite(b"%PDF", 2, dpi=300, grau=True)
        archiv._pdf_seite(b"%PDF", 1, dpi=150)
        archiv._pdf_seite(b"%PDF", 1, groesse=360)
        self.assertEqual([a[a.index("-scale-to") + 1] for a in gerufen], ["3508", "1754", "360"])
        self.assertTrue(all("-r" not in a for a in gerufen))
        self.assertIn("-gray", gerufen[0])


class ZeitleisteAusMemories(unittest.TestCase):
    """J138 Nachtrag 20:11: Zeitleiste übertragen aus Nextcloud Memories – Herkunft, Lizenz, Einbindung."""

    def test_herkunft_lizenz_und_einbindung(self):
        zl = (ROOT / "quelle" / "zeitleiste.js").read_text(encoding="utf-8")
        self.assertTrue(zl.startswith("// SPDX-License-Identifier: AGPL-3.0-only"))
        for teil in ("github.com/pulsejet/memories", "ScrollerManager.vue", "Varun Patil", "6d8da89"):
            self.assertIn(teil, zl)
        self.assertNotIn("innerHTML", zl)
        self.assertNotIn("localStorage", zl)
        html = (ROOT / "quelle" / "archiv.html").read_text(encoding="utf-8")
        self.assertLess(html.index('src="zeitleiste.js'), html.index('src="archiv.js'))
        self.assertIn("zeitleiste.js", (ROOT / "installer" / "dateien.txt").read_text(encoding="utf-8").split())
        fuss = (ROOT / "installer" / "fuss.sh").read_text(encoding="utf-8")
        self.assertIn(" zeitleiste.js ", fuss)
        self.assertIn('"zeitleiste.js"', fuss)
        self.assertIn("pulsejet/memories", (ROOT / "README.md").read_text(encoding="utf-8"))
        w = archiv_web_laden()
        self.assertEqual(w.SEITEN["zeitleiste.js"], ("zeitleiste.js", "application/javascript"))
