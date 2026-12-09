#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests der Johp-Testseite (johp/AGENTS.md P3, P4). Modelle sind Stellvertreter.
Es werden ausschließlich erfundene Personen und Daten verwendet."""
import ast
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="johp-test-"))
os.environ["STATE_DIRECTORY"] = str(TMP)
ANTWORTEN = {}


class Antwort:
    def __init__(self, inhalt):
        self.inhalt = inhalt

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self, *args):
        return json.dumps({"done": True, "message": {"content": json.dumps(self.inhalt)}}).encode()


def modell(request, timeout=0):
    payload = json.loads(request.data)
    if payload["model"] in ANTWORTEN.get("fehlt", ()):
        raise OSError("nicht erreichbar")
    ANTWORTEN.setdefault("payloads", []).append(payload)
    return Antwort(ANTWORTEN[payload["model"]])


sys.path[:0] = [str(ROOT / "quelle")]
sys.modules["mail"] = types.SimpleNamespace(HTTP=types.SimpleNamespace(open=modell), API="http://127.0.0.1:11435",
                                            MODEL="qwen-test", SITE={"johp_nuextract": "nuextract-test"})
STAMM_CFG = {}  # leer = Spiegel nicht eingerichtet (P18)
sys.modules["appointments"] = types.SimpleNamespace(settings=lambda: {"spiegel": dict(STAMM_CFG)} if STAMM_CFG else {})
import johp  # noqa: E402
import johp_stamm  # noqa: E402

HEUTE = dt.date(2026, 12, 3)
TEXT = """Labor Beispielstadt GmbH                       Datum: 01.12.2026
Laborbefund
Patientin: Musterfrau, Erika        geb. 12.04.1980
Versichertennummer: A123456780
Ergebnis siehe Anlage."""


def pdf_mit_text(zeilen):
    """Kleinste PDF mit Textebene, ohne fremde Bibliothek."""
    inhalt = "BT /F1 11 Tf 50 780 Td 14 TL " + " ".join(
        "(" + z.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") '" for z in zeilen) + " ET"
    objekte = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               f"<< /Length {len(inhalt.encode('latin-1'))} >>\nstream\n{inhalt}\nendstream"]
    out = b"%PDF-1.4\n"
    stellen = []
    for i, o in enumerate(objekte, 1):
        stellen.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objekte) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{s:010d} 00000 n \n" for s in stellen).encode()
    out += f"trailer\n<< /Size {len(objekte) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def leeren():
    shutil.rmtree(TMP / "johp", ignore_errors=True)
    ANTWORTEN.clear()


class Pruefung(unittest.TestCase):
    def test_woerter_ganz_und_umlaute(self):
        self.assertTrue(johp.im_text("Müller", "Patient: MUELLER, Hans"))
        self.assertTrue(johp.im_text("Erika", TEXT))
        self.assertFalse(johp.im_text("Anna", "Patientin: Hanna Beispiel"))
        self.assertFalse(johp.im_text("", TEXT))

    def test_versichertennummer(self):
        self.assertTrue(johp.vnr_gueltig("A123456780"))
        self.assertFalse(johp.vnr_gueltig("A123456781"))
        self.assertFalse(johp.vnr_gueltig("123456780"))
        self.assertEqual(johp.pruefe_feld("vnr", "A123456781", TEXT, HEUTE)[2], "VERSICHERTENNUMMER_FORMAT")

    def test_daten(self):
        self.assertEqual(johp.pruefe_feld("geburtsdatum", "1980-04-12", TEXT, HEUTE)[:2], ("1980-04-12", "belegt"))
        self.assertEqual(johp.pruefe_feld("geburtsdatum", "12.04.1980", TEXT, HEUTE)[:2], ("1980-04-12", "belegt"))
        self.assertEqual(johp.pruefe_feld("geburtsdatum", "1981-04-12", TEXT, HEUTE)[2], "DATUM_NICHT_IM_TEXT")
        self.assertEqual(johp.pruefe_feld("geburtsdatum", "2027-01-01", TEXT, HEUTE)[2], "GEBURTSDATUM_UNPLAUSIBEL")
        # Das Datum des Schreibens ist kein Geburtsdatum (3.4).
        self.assertEqual(johp.pruefe_feld("geburtsdatum", "2026-12-01", TEXT, HEUTE)[2], "GEBURTSDATUM_IST_DOKUMENTDATUM")
        self.assertEqual(johp.pruefe_feld("geburtsdatum", "12.04.80", "geb. 12.04.80", HEUTE)[1], "belegt")
        # Nur ganze Wörter: ein Name auf „-den“ vor dem Geburtsdatum ist kein „den“ (Befund bf712d, 2026-12-03).
        self.assertEqual(johp.pruefe_feld("geburtsdatum", "12.04.1980", "Musterfrau Linden 12.04.1980", HEUTE)[1], "belegt")
        self.assertEqual(johp.pruefe_feld("geburtsdatum", "12.04.1980", "Beispielstadt, den 12.04.1980", HEUTE)[2], "GEBURTSDATUM_IST_DOKUMENTDATUM")
        self.assertEqual(johp.pruefe_feld("termin", "2027-08-09", "ET: 09.08.2027", HEUTE)[1], "belegt")

    def test_auswahl_und_frei_sind_nur_modellangabe(self):
        self.assertEqual(johp.pruefe_feld(("auswahl", ["ja", "nein"]), "ja", "", HEUTE)[1], "modellangabe")
        self.assertEqual(johp.pruefe_feld(("auswahl", ["ja", "nein"]), "vielleicht", "", HEUTE)[1], "ungueltig")
        self.assertEqual(johp.pruefe_feld("frei", "Pollen", "", HEUTE)[1], "modellangabe")

    def test_telefon_plz_email(self):
        text = "Tel. 0151 / 234 567 89\n12345 Beispielstadt\nerika@example.org"
        self.assertEqual(johp.pruefe_feld("telefon", "015123456789", text, HEUTE)[1], "belegt")
        self.assertEqual(johp.pruefe_feld("telefon", "0151 2345 6780", text, HEUTE)[1], "nicht_belegt")
        self.assertEqual(johp.pruefe_feld("plz", "12345", text, HEUTE)[1], "belegt")
        self.assertEqual(johp.pruefe_feld("email", "Erika@example.org", text, HEUTE)[1], "belegt")

    def test_ablage_eine_person(self):
        roh = {"dokumentart": "laborbefund", "dokumentdatum": "2026-12-01", "absender": "Labor Beispielstadt GmbH",
               "patienten": [{"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12",
                              "versichertennummer": "A123456780", "patientennummer": None}]}
        felder, werte, codes = johp.auswerten("ablage", roh, TEXT, HEUTE)
        self.assertEqual(werte["patient"]["nachname"], "Musterfrau")
        self.assertEqual(werte["patient"]["versichertennummer"], "A123456780")
        self.assertEqual(codes, [])
        self.assertIn("patient1.geburtsdatum", [f["pfad"] for f in felder])

    def test_ablage_erfundener_name_und_mehrere(self):
        roh = {"patienten": [{"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12"},
                             {"nachname": "Beispiel", "vorname": "Max", "geburtsdatum": "1975-01-01"}]}
        _, werte, codes = johp.auswerten("ablage", roh, TEXT, HEUTE)
        self.assertEqual(werte["patient"]["vorname"], "Erika")  # die zweite Person steht nicht im Text
        text2 = TEXT + "\nPatient: Beispiel, Max geb. 01.01.1975"
        _, werte, codes = johp.auswerten("ablage", roh, text2, HEUTE)
        self.assertIsNone(werte["patient"])
        self.assertIn("MEHRERE_PATIENTEN", codes)
        _, werte, codes = johp.auswerten("ablage", {"patienten": []}, TEXT, HEUTE)
        self.assertIn("KEIN_PATIENT", codes)

    def test_aufnahme_pflicht(self):
        _, werte, codes = johp.auswerten("aufnahme", {"vorname": "Erika", "nachname": "Musterfrau"}, TEXT, HEUTE)
        self.assertIn("PFLICHTANGABE_FEHLT_GEBURTSDATUM", codes)

    def test_modell_api(self):
        self.assertEqual(johp.modell_api(), "http://127.0.0.1:11435")
        johp.mail.SITE["johp_api"] = "http://127.0.0.1:11434/"
        try:
            self.assertEqual(johp.modell_api(), "http://127.0.0.1:11434")
            johp.mail.SITE["johp_api"] = "https://fremd.example.org"
            with self.assertRaisesRegex(ValueError, "JOHP_API_UNGUELTIG"):
                johp.modell_api()
        finally:
            del johp.mail.SITE["johp_api"]

    def test_schemata(self):
        t = johp.nuextract_template("aufnahme")
        self.assertEqual(t["geburtsdatum"], "date")
        self.assertEqual(t["schwanger"], ["ja", "nein"])
        self.assertEqual(t["allergien"], "string")
        self.assertEqual(t["nachname"], "verbatim-string")
        s = johp.qwen_schema("ablage")
        self.assertEqual(s["properties"]["absender"]["type"], ["string", "null"])
        self.assertIn(None, s["properties"]["dokumentart"]["enum"])
        self.assertEqual(s["properties"]["patienten"]["items"]["required"][0], "nachname")


class Vergleich(unittest.TestCase):
    def test_abweichungen_und_zaehlung(self):
        f = lambda p, g, st: {"pfad": p, "label": p, "gelesen": g, "uebernommen": g, "status": st, "code": ""}
        car = {"leser": {"nuextract": {"felder": [f("absender", "Labor A", "belegt"), f("dokumentdatum", "2026-12-01", "belegt"),
                                                  f("patient1.nachname", "Müller", "belegt"), f("x", None, "leer")]},
                         "qwen": {"felder": [f("absender", "Labor B", "nicht_belegt"), f("dokumentdatum", "01.12.2026", "belegt"),
                                             f("patient1.nachname", "MUELLER", "belegt"), f("x", "y", "modellangabe")]}}}
        # gleiches Datum in anderer Schreibweise und Umlaut-Schreibweise zählen nicht als Abweichung
        self.assertEqual(johp.abweichungen(car), ["absender"])
        z = johp.zaehlung(car)
        self.assertEqual(z["nuextract"], {"belegt": 3, "bildlesung": 0, "leer": 1, "verworfen": 0, "modellangabe": 0, "fehler": 0})
        self.assertEqual(z["qwen"]["verworfen"], 1)
        self.assertEqual(johp.abweichungen({"leser": {"qwen": car["leser"]["qwen"]}}), [])

    def test_einigkeit(self):
        p = lambda n, v, g: {"werte": {"patient": {"nachname": n, "vorname": v, "geburtsdatum": g}}}
        leer = {"werte": {"patient": None}}
        a, b = p("Müller", "Erika", "1980-04-12"), p("MUELLER", "erika", "1980-04-12")
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": a, "qwen": b}}), "sicher")
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": a, "qwen": leer}}), "ein_modell")
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": a, "qwen": p("Müller", "Erika", "1980-04-13")}}), "widerspruch")
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": leer, "qwen": leer}}), "keine")
        # Aufnahmebogen: Werte direkt, nicht unter "patient"
        auf = {"werte": {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12"}}
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": auf, "qwen": auf}}), "sicher")
        # Ein Leser mit Fehler (keine Werte) macht aus „beide“ höchstens „ein Modell“
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": a, "qwen": {"werte": None, "fehler": "X"}}}), "ein_modell")


class Handschrift(unittest.TestCase):
    """P9: Werte, die nicht im Text stehen, zählen nur, wenn zwei Bildlesungen übereinstimmen."""
    TEXT = "Aufnahmebogen\nName: ________  Vorname: ________  geb.: ________\nPraxis Beispiel"
    ROH = {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12"}

    def test_ohne_gegenprobe_verworfen(self):
        felder, werte, codes = johp.auswerten("aufnahme", self.ROH, self.TEXT, HEUTE)
        self.assertIsNone(werte["nachname"])
        self.assertIn("NICHT_IM_TEXT", codes)

    def test_zwei_bildlesungen(self):
        andere = {"nachname": "MUSTERFRAU", "vorname": "Erika", "geburtsdatum": "12.04.1980"}
        felder, werte, codes = johp.auswerten("aufnahme", self.ROH, self.TEXT, HEUTE, bild=andere)
        self.assertEqual((werte["nachname"], werte["geburtsdatum"]), ("Musterfrau", "1980-04-12"))
        self.assertTrue(werte["aus_bild"])
        self.assertEqual({f["pfad"]: f["status"] for f in felder}["vorname"], "bildlesung")
        self.assertIn("ZWEI_BILDLESUNGEN", codes)
        self.assertNotIn("PFLICHTANGABE_FEHLT_NACHNAME", codes)

    def test_bildlesungen_verschieden(self):
        andere = {"nachname": "Musterfran", "vorname": "Erika", "geburtsdatum": "1980-04-17"}
        _, werte, _ = johp.auswerten("aufnahme", self.ROH, self.TEXT, HEUTE, bild=andere)
        self.assertIsNone(werte["nachname"])
        self.assertIsNone(werte["geburtsdatum"])
        self.assertEqual(werte["vorname"], "Erika")

    def test_pruefungen_gelten_weiter(self):
        roh = dict(self.ROH, geburtsdatum="2030-01-01")
        _, werte, codes = johp.auswerten("aufnahme", roh, self.TEXT, HEUTE, bild={"geburtsdatum": "2030-01-01"})
        self.assertIsNone(werte["geburtsdatum"])
        self.assertIn("GEBURTSDATUM_UNPLAUSIBEL", codes)

    def test_nie_sicher(self):
        a = {"werte": {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12", "aus_bild": True}}
        b = {"werte": {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12"}}
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": a, "qwen": b}}), "bild")
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": b, "qwen": b}}), "sicher")


class Statistik(unittest.TestCase):
    def test_clopper_pearson(self):
        u, o = johp.vertrauensbereich(14, 15)
        self.assertAlmostEqual(u, 0.6805, places=3)
        self.assertAlmostEqual(o, 0.9983, places=3)
        u, o = johp.vertrauensbereich(15, 15)
        self.assertAlmostEqual(u, 0.025 ** (1 / 15), places=4)
        self.assertEqual(o, 1.0)
        self.assertEqual(johp.vertrauensbereich(0, 0), (None, None))


class Ordner(unittest.TestCase):
    def setUp(self):
        leeren()

    def test_ablegen_liste_loeschen(self):
        with self.assertRaisesRegex(ValueError, "kein PDF"):
            johp.ablegen("x.pdf", b"hallo", "ablage")
        with self.assertRaisesRegex(ValueError, "Schema"):
            johp.ablegen("x.pdf", b"%PDF-1.4", "fremd")
        doc = johp.ablegen("Befund Ärztin.pdf", b"%PDF-1.4 erfunden", "aufnahme")
        liste = johp.liste()["dokumente"]
        self.assertEqual([(d["id"], d["name"], d["schema"], d["status"]) for d in liste],
                         [(doc, "Befund Aerztin.pdf", "aufnahme", "wartet")])
        self.assertEqual(oct((TMP / "johp").stat().st_mode & 0o777), "0o700")
        johp.entfernen(doc)
        self.assertEqual(johp.liste()["dokumente"], [])
        with self.assertRaises(ValueError):
            johp.pfad("../../etc/passwd", ".pdf")

    def test_alle_neu_lesen(self):
        a = johp.ablegen("a.pdf", pdf_mit_text(["Erstes Dokument"]), "ablage")
        b = johp.ablegen("b.pdf", pdf_mit_text(["Zweites Dokument"]), "aufnahme")
        for doc in (a, b):
            johp.atomar(johp.pfad(doc, ".johp.json"), b"{}")
        self.assertEqual(johp.alle_neu_lesen(), 2)
        self.assertFalse(johp.pfad(a, ".johp.json").exists())
        self.assertEqual(johp.json_lesen(johp.pfad(b, ".meta.json"))["schema"], "aufnahme")  # Schema bleibt
        self.assertEqual({r["status"] for r in johp.liste()["dokumente"]}, {"wartet"})

    def test_72_stunden(self):
        alt = johp.ablegen("alt.pdf", b"%PDF-1.4 a", "ablage", jetzt=time.time() - 73 * 3600)
        neu = johp.ablegen("neu.pdf", b"%PDF-1.4 b", "ablage")
        self.assertEqual(johp.aufraeumen(), 1)
        self.assertEqual([d["id"] for d in johp.liste()["dokumente"]], [neu])
        self.assertFalse(johp.pfad(alt, ".pdf").exists())
        self.assertEqual(johp.leeren(), 1)

    def test_direkt_in_den_ordner(self):
        (johp.ordner() / "scan 1.pdf").write_bytes(b"%PDF-1.4 x")
        (johp.ordner() / "notiz.txt").write_text("x")
        self.assertEqual(johp.uebernehmen(), 0)  # P24: gerade erst geschrieben, vielleicht noch nicht vollständig
        self.assertTrue((johp.ordner() / "scan 1.pdf").exists())
        self.assertEqual(johp.uebernehmen(jetzt=time.time() + johp.RUHE_S + 1), 1)
        liste = johp.liste()["dokumente"]
        self.assertEqual([d["name"] for d in liste], ["scan 1.pdf"])
        self.assertFalse((johp.ordner() / "scan 1.pdf").exists())

    def test_p24_eingang_haelt_nichts_auf(self):
        """Eine unlesbare und eine falsche Datei bleiben liegen; die gute wird trotzdem übernommen."""
        o = johp.ordner()
        (o / "a kaputt.pdf").write_text("kein PDF")
        (o / "b gesperrt.pdf").write_bytes(b"%PDF-1.4 y")
        (o / "c gut.pdf").write_bytes(b"%PDF-1.4 z")
        echt = Path.read_bytes
        def lesen(self_):
            if self_.name == "b gesperrt.pdf":
                raise PermissionError(13, "nicht lesbar")
            return echt(self_)
        Path.read_bytes = lesen
        try:
            spaeter = time.time() + johp.RUHE_S + 1
            self.assertEqual(johp.uebernehmen(jetzt=spaeter), 1)
            self.assertEqual(johp.uebernehmen(jetzt=spaeter), 0)
        finally:
            Path.read_bytes = echt
        self.assertEqual([d["name"] for d in johp.liste()["dokumente"]], ["c gut.pdf"])
        self.assertEqual(sorted(f.name for f in o.glob("*.pdf") if not johp.ID.fullmatch(f.stem)), ["a kaputt.pdf", "b gesperrt.pdf"])
        self.assertEqual(johp.aufraeumen(), 0)  # jünger als 72 Stunden: bleibt
        self.assertTrue((o / "a kaputt.pdf").exists())
        johp.aufraeumen(jetzt=time.time() + johp.FRIST_S + 60)
        self.assertEqual([f.name for f in o.glob("*") if "kaputt" in f.name or "gesperrt" in f.name], [])

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext fehlt")
    def test_lesen_mit_beiden_modellen(self):
        ANTWORTEN["nuextract-test"] = {"dokumentart": "laborbefund", "dokumentdatum": "2026-12-01", "absender": "Labor Beispielstadt GmbH",
                                       "patienten": [{"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12",
                                                      "versichertennummer": "A123456780", "patientennummer": None}]}
        ANTWORTEN["qwen-test"] = {"dokumentart": "befund", "dokumentdatum": "01.12.2026", "absender": None,
                                  "patienten": [{"nachname": "Mustermann", "vorname": "Erika", "geburtsdatum": "12.04.1980",
                                                 "versichertennummer": None, "patientennummer": None}]}
        doc = johp.ablegen("labor.pdf", pdf_mit_text(TEXT.splitlines()), "ablage")
        self.assertEqual(johp.schritt(), doc)
        car = johp.dokument(doc)["sidecar"]
        self.assertEqual(car["kennung"], "johp-sidecar/1")
        self.assertEqual(car["textquelle"], "pdf-text")
        self.assertEqual(car["leser"]["nuextract"]["werte"]["patient"]["nachname"], "Musterfrau")
        self.assertIsNone(car["leser"]["qwen"]["werte"]["patient"])  # erfundener Nachname fällt durch
        self.assertIn("KEIN_PATIENT", car["leser"]["qwen"]["codes"])
        zeile = johp.liste()["dokumente"][0]
        self.assertEqual(zeile["status"], "fertig")
        self.assertEqual(set(zeile["zaehlung"]), {"nuextract", "qwen"})
        self.assertIn("patient1.nachname", johp.dokument(doc)["abweichungen"])
        nu = [p for p in ANTWORTEN["payloads"] if p["model"] == "nuextract-test"][0]
        self.assertEqual([m["role"] for m in nu["messages"]], ["template", "instructions", "user"])
        qw = [p for p in ANTWORTEN["payloads"] if p["model"] == "qwen-test"][0]
        self.assertEqual(qw["format"]["type"], "object")
        # Neu lesen als Aufnahmebogen: Sidecar verworfen, Dokument wartet wieder.
        johp.neu_lesen(doc, "aufnahme")
        self.assertEqual(johp.liste()["dokumente"][0]["status"], "wartet")

    @unittest.skipUnless(shutil.which("pdftotext") and shutil.which("pdftoppm"), "poppler fehlt")
    def test_handschrift_mit_qwen_am_bild(self):
        johp.mail.SITE["johp_qwen_bild"] = "qwen-test"
        try:
            ANTWORTEN["nuextract-test"] = {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12"}
            ANTWORTEN["qwen-test"] = {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "12.04.1980"}
            doc = johp.ablegen("bogen.pdf", pdf_mit_text(Handschrift.TEXT.splitlines()), "aufnahme")
            johp.schritt()
            car = johp.dokument(doc)["sidecar"]
            self.assertEqual(car["leser"]["qwen"]["lesart"], "bild+text")
            self.assertEqual(car["leser"]["nuextract"]["werte"]["nachname"], "Musterfrau")
            self.assertEqual(johp.einigkeit(car), "bild")
            qw = [p for p in ANTWORTEN["payloads"] if p["model"] == "qwen-test"][0]
            self.assertTrue(qw["messages"][-1]["images"])
            self.assertIn("Texterkennung", qw["messages"][-1]["content"])
        finally:
            del johp.mail.SITE["johp_qwen_bild"]

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext fehlt")
    def test_bewerten_und_statistik(self):
        person = {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12",
                  "versichertennummer": None, "patientennummer": None}
        ANTWORTEN["nuextract-test"] = {"patienten": [person]}
        ANTWORTEN["qwen-test"] = {"patienten": [dict(person, geburtsdatum="12.04.1980")]}
        doc = johp.ablegen("labor.pdf", pdf_mit_text(TEXT.splitlines()), "ablage")
        johp.schritt()
        self.assertEqual(johp.liste()["dokumente"][0]["person"], "sicher")
        st = johp.bewerten(doc, "richtig")
        self.assertEqual(st["sicher"], {**st["sicher"], "geprueft": 1, "richtig": 1, "quote": 1.0})
        self.assertEqual(johp.liste()["dokumente"][0]["urteil"], "richtig")
        gespeichert = json.loads((johp.ordner() / "bewertungen.json").read_text())
        self.assertEqual(set(next(iter(gespeichert.values()))), {"stufe", "schema", "urteil", "leser", "zeit"})  # keine Inhalte
        self.assertNotIn("Musterfrau", json.dumps(gespeichert))
        johp.leeren()
        self.assertEqual(johp.statistik()["sicher"]["geprueft"], 1)  # bleibt nach dem Löschen
        with self.assertRaisesRegex(ValueError, "Urteil"):
            johp.bewerten(doc, "vielleicht")

    def test_bewerten_je_modell_auch_bei_fehlern(self):
        # P10a: je Modell bewerten, auch ohne übernommene Person (Widerspruch, keine Person).
        person = {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12",
                  "versichertennummer": None, "patientennummer": None}
        ANTWORTEN["nuextract-test"] = {"patienten": []}
        ANTWORTEN["qwen-test"] = {"patienten": [person]}
        doc = johp.ablegen("labor.pdf", pdf_mit_text(TEXT.splitlines()), "ablage")
        johp.schritt()
        self.assertEqual(johp.liste()["dokumente"][0]["person"], "ein_modell")
        johp.bewerten(doc, "falsch", "nuextract")   # hat die Person übersehen
        self.assertIsNone(johp.liste()["dokumente"][0]["urteil"])  # Zuordnung kommt von Qwen, noch unbewertet
        johp.bewerten(doc, "richtig", "qwen")
        zeile = johp.liste()["dokumente"][0]
        self.assertEqual((zeile["urteil"], zeile["urteile"]), ("richtig", {"nuextract": "falsch", "qwen": "richtig"}))
        st = johp.statistik_leser()
        self.assertEqual((st["nuextract"]["richtig"], st["nuextract"]["geprueft"], st["qwen"]["richtig"]), (0, 1, 1))
        self.assertEqual(johp.statistik()["ein_modell"]["richtig"], 1)
        johp.bewerten(doc, None, "qwen")
        self.assertEqual(johp.liste()["dokumente"][0]["urteile"], {"nuextract": "falsch"})
        with self.assertRaisesRegex(ValueError, "Leser"):
            johp.bewerten(doc, "richtig", "gpt")

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext fehlt")
    def test_modell_fehlt(self):
        ANTWORTEN["fehlt"] = ("qwen-test",)
        ANTWORTEN["nuextract-test"] = {"patienten": []}
        doc = johp.ablegen("x.pdf", pdf_mit_text(["Nur ein Satz ohne Person, aber lang genug fuer die Textebene hier."]), "ablage")
        johp.schritt()
        car = johp.dokument(doc)["sidecar"]
        self.assertEqual(car["leser"]["qwen"]["fehler"], "MODELL_NICHT_ERREICHBAR")
        self.assertIn("KEIN_PATIENT", car["leser"]["nuextract"]["codes"])


class Barcode(unittest.TestCase):
    """P11 Barcode der Blankoformularbedruckung, P12 Ausschnitt des Personalienfelds. Erfundene Daten."""
    INHALT = "\t".join(["06", "a", "05", "Musterfrau", "Erika", "19800412", "", "101575519", "A123456780",
                         "1", "00", "00", "123456789", "987654321", "20261201", "Zusatz"])

    def setUp(self):
        leeren()

    def test_zerlegen(self):
        b = johp.barcode_zerlegen(self.INHALT, HEUTE)
        self.assertEqual((b["muster"], b["nachname"], b["vorname"], b["geburtsdatum"]), ("06a", "Musterfrau", "Erika", "1980-04-12"))
        self.assertTrue(b["vnr_gueltig"])
        self.assertEqual(b["ausstellungsdatum"], "2026-12-01")
        teil = self.INHALT.replace("19800412", "19800000")
        self.assertIsNone(johp.barcode_zerlegen(teil, HEUTE)["geburtsdatum"])  # Teilangabe: keine sichere Person
        self.assertIsNone(johp.barcode_zerlegen("06\ta\t05\t101575519\tA123456780", HEUTE))  # gekürzt, ohne Namen
        self.assertIsNone(johp.barcode_zerlegen("irgendein Text", HEUTE))
        # Muster 6: Anforderungs-Ident vor dem Namen, Kostenträgername und WOP nach der Kennung (Handbuch BFB 3.4.1).
        m6 = "\t".join(["06", "", "05", "", "Musterfrau", "Erika", "19800412", "", "101575519", "Beispielkasse", "38",
                        "A123456780", "1", "00", "00", "123456789", "987654321", "20261201", "W"] + [""] * 22)
        b = johp.barcode_zerlegen(m6, HEUTE)
        self.assertEqual((b["muster"], b["nachname"], b["vorname"], b["geburtsdatum"]), ("06", "Musterfrau", "Erika", "1980-04-12"))
        self.assertEqual((b["versichertennummer"], b["kostentraegerkennung"], b["ausstellungsdatum"]), ("A123456780", "101575519", "2026-12-01"))
        self.assertTrue(b["vnr_gueltig"])

    def test_namensvorsatz(self):
        # Befund 2026-12-03: NuExtract ohne „von“, Qwen mit „von“ – dieselbe Person, kein Widerspruch.
        p = {"werte": {"patient": {"nachname": "Muster", "vorname": "Erika", "geburtsdatum": "1980-04-12"}}}
        q = {"werte": {"patient": {"nachname": "von Muster", "vorname": "Erika", "geburtsdatum": "1980-04-12"}}}
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": p, "qwen": q}}), "sicher")
        r = {"werte": {"patient": {"nachname": "von Muster", "vorname": "Erik", "geburtsdatum": "1980-04-12"}}}
        self.assertEqual(johp.einigkeit({"leser": {"nuextract": p, "qwen": r}}), "widerspruch")
        self.assertEqual(johp.namenskern("Dr. von der Muster"), "muster")
        self.assertEqual(johp.namenskern("von"), "von")  # nie leer
        m6 = ["06", "", "05", "", "Muster", "Erika", "19800412", "", "101575519", "Kasse", "38", "A123456780",
              "1", "00", "00", "123456789", "987654321", "20261201", "W", "", "", "von"] + [""] * 19
        self.assertEqual(johp.barcode_zerlegen("\t".join(m6), HEUTE)["nachname"], "von Muster")

    def test_stufe_barcode_geht_vor(self):
        p = {"werte": {"patient": {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12"}}}
        q = {"werte": {"patient": {"nachname": "Mustermann", "vorname": "Erika", "geburtsdatum": "1980-04-12"}}}
        car = {"barcode": johp.barcode_zerlegen(self.INHALT, HEUTE), "leser": {"nuextract": p, "qwen": q}}
        self.assertEqual(johp.einigkeit(car), "barcode")
        self.assertEqual(johp.barcode_abgleich(car), {"nuextract": True, "qwen": False})
        self.assertIn("barcode", johp.statistik())

    @unittest.skipUnless(shutil.which("pdftotext") and shutil.which("pdftoppm") and shutil.which("pdfinfo"), "poppler fehlt")
    def test_ablauf_mit_barcode_und_ausschnitt(self):
        inhalt = self.INHALT.encode("iso8859_15")

        class Treffer:
            bytes = inhalt
            text = ""

        zx = types.SimpleNamespace(BarcodeFormat=types.SimpleNamespace(PDF417="PDF417"),
                                   read_barcodes=lambda bild, formats=None, **kw: [Treffer()])
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow fehlt")
        alt = johp.barcode_modul
        johp.barcode_modul = lambda: (zx, Image)
        johp.mail.SITE["johp_qwen_bild"] = "qwen-test"
        try:
            ANTWORTEN["nuextract-test"] = {"patienten": []}
            ANTWORTEN["qwen-test"] = {"patienten": []}
            doc = johp.ablegen("muster6.pdf", pdf_mit_text(TEXT.splitlines()), "ablage")
            johp.schritt()
            d = johp.dokument(doc)
            self.assertEqual(d["person"], "barcode")
            self.assertEqual(d["sidecar"]["barcode"]["seite"], 1)
            self.assertTrue(d["sidecar"]["ausschnitt"])
            qw = [x for x in ANTWORTEN["payloads"] if x["model"] == "qwen-test"][0]
            self.assertEqual(len(qw["messages"][-1]["images"]), 2)  # Seite 1 und Ausschnitt
            self.assertIn("Personalienfeld", qw["messages"][-1]["content"])
            nu = [x for x in ANTWORTEN["payloads"] if x["model"] == "nuextract-test"][0]
            self.assertEqual(len(nu["messages"][-1]["images"]), 2)
            self.assertIn("Personalienfeld", nu["messages"][1]["content"])
        finally:
            johp.barcode_modul = alt
            del johp.mail.SITE["johp_qwen_bild"]

    def test_stufen_bis_600_dpi(self):
        # Befund 2026-12-03: manche Codes erst mit 600 dpi bzw. globaler Binarisierung lesbar.
        if not shutil.which("pdftoppm"):
            self.skipTest("pdftoppm fehlt")
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow fehlt")
        versuche = []

        class Treffer:
            bytes = self.INHALT.encode("iso8859_15")

        def lesen(bild, formats=None, binarizer=None):
            versuche.append((bild.size[0], binarizer))
            return [Treffer()] if len(versuche) == 6 else []
        zx = types.SimpleNamespace(BarcodeFormat=types.SimpleNamespace(PDF417="PDF417"),
                                   Binarizer=types.SimpleNamespace(LocalAverage="lokal", GlobalHistogram="global"),
                                   read_barcodes=lesen)
        alt = johp.barcode_modul
        johp.barcode_modul = lambda: (zx, Image)
        try:
            pdf = TMP / "stufen.pdf"
            pdf.write_bytes(pdf_mit_text(["Seite eins"]))
            b, hinweis = johp.barcode_lesen(pdf, TMP, 1, HEUTE)
        finally:
            johp.barcode_modul = alt
        self.assertEqual((b["dpi"], hinweis), (600, None))
        self.assertEqual([v[1] for v in versuche], ["lokal", "global"] * 3)

    def test_ohne_zxing(self):
        alt = johp.barcode_modul
        johp.barcode_modul = lambda: None
        try:
            self.assertEqual(johp.barcode_lesen(Path("x.pdf"), TMP, 1), (None, "BARCODE_NICHT_PRUEFBAR"))
        finally:
            johp.barcode_modul = alt


class Spiegel:
    """Stellvertreter für die Verbindung zum Spiegel: erfundene Zeilen, zählt die Abfragen."""
    def __init__(self, zeilen, stand=dt.datetime(2026, 12, 4, 14, 44)):
        self.zeilen, self.stand, self.abfragen, self.letzte = zeilen, stand, 0, None

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def execute(self, sql, args=()):
        self.abfragen += 1
        self.letzte = "stand" if "MAX(stand)" in sql else "zusatz" if " IN (" in sql else "alle"
        self.args = tuple(args)
        self.sqls = getattr(self, "sqls", []) + [sql]
        assert "geloescht = 0" in sql or self.letzte in ("stand", "zusatz")
        assert "LIKE" not in sql and "geburtsdatum =" not in sql  # P23/E88: gezählt wird in der Kopie

    def fetchall(self):
        if self.letzte == "zusatz":
            return [(z[0], z[6], z[7]) for z in self.zeilen if z[0] in self.args]
        return [z[:6] for z in self.zeilen]

    def fetchone(self):
        return (self.stand,)

    def close(self):
        pass


def stammzeile(patid, nachname, vorname, geb, vorsatz=None, vnr="A123456780", behandler="Beispiel, Anna", besuch=dt.date(2026, 11, 13)):
    return (patid, nachname, vorname, vorsatz, dt.date.fromisoformat(geb), vnr, behandler, besuch)


def gelesen(nachname="Musterfrau", vorname="Erika", geb="1980-04-12", zweiter=True, zeit="2026-12-04T10:00:00+01:00"):
    p = {"nachname": nachname, "vorname": vorname, "geburtsdatum": geb}
    leser = {"nuextract": {"werte": {"patient": dict(p)}, "felder": [], "codes": []}}
    leser["qwen"] = {"werte": {"patient": dict(p) if zweiter else None}, "felder": [], "codes": []}
    return {"kennung": johp.SIDECAR, "schema": "ablage", "zeit": zeit, "leser": leser}


def feld(pfad, wert, status="belegt"):
    return {"pfad": pfad, "label": pfad, "gelesen": wert, "uebernommen": wert if status == "belegt" else None, "status": status, "code": None}


class Stammabgleich(unittest.TestCase):
    """P18: Abgleich mit dem Spiegel. Nur erfundene Personen."""
    def setUp(self):
        STAMM_CFG.clear()
        STAMM_CFG.update(host="spiegel.invalid")
        johp_stamm._merk.clear()
        self.alt = johp_stamm.verbinden
        shutil.rmtree(johp.ordner(), ignore_errors=True)

    def tearDown(self):
        johp_stamm.verbinden = self.alt
        STAMM_CFG.clear()

    def mit(self, zeilen):
        self.conn = Spiegel(zeilen)
        johp_stamm.verbinden = lambda cfg: self.conn

    def test_genau_ein_treffer_ist_bestaetigt(self):
        self.mit([stammzeile("4711", "Musterfrau", "Erika", "1980-04-12"), stammzeile("4712", "Anders", "Erika", "1980-04-12")])
        erg = johp_stamm.abgleichen("a" * 32, gelesen())
        self.assertEqual(erg["stufe"], "bestaetigt")
        self.assertEqual(erg["person"]["patid_ext"], "4711")
        self.assertEqual(erg["person"]["letzter_besuch"], "2026-11-13")
        self.assertEqual(erg["stand"], "2026-12-04T14:44")

    def test_namensvorsatz_und_umlaut(self):
        self.mit([stammzeile("1", "Müller", "Erika", "1980-04-12", vorsatz="von")])
        self.assertEqual(johp_stamm.abgleichen("b" * 32, gelesen("Mueller"))["stufe"], "bestaetigt")
        johp_stamm._merk.clear()
        erg = johp_stamm.abgleichen("b" * 32, gelesen("von Müller"))
        self.assertEqual(erg["person"]["nachname"], "von Müller")

    def test_nur_erster_vorname_ist_aehnlich(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika Maria", "1980-04-12")])
        self.assertEqual(johp_stamm.abgleichen("c" * 32, gelesen())["stufe"], "aehnlich")

    def test_niemand_passt_ist_kein_treffer(self):
        self.mit([stammzeile("1", "Anders", "Paul", "1980-04-13")])
        erg = johp_stamm.abgleichen("d" * 32, gelesen())
        self.assertEqual((erg["stufe"], erg["treffer"]), ("keiner", 0))
        self.assertNotIn("person", erg)
        self.assertEqual(erg["vorschlaege"], [])

    def test_mehrere_treffer_ohne_werte(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12", vnr="A123456780"),
                  stammzeile("2", "Musterfrau", "Erika", "1980-04-12", vnr="B987654321")])
        erg = johp_stamm.abgleichen("e" * 32, gelesen())
        self.assertEqual((erg["stufe"], erg["treffer"], erg["vnr_verschieden"]), ("mehrere", 2, True))
        self.assertNotIn("person", erg)
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12"), stammzeile("2", "Musterfrau", "Erika", "1980-04-12", vnr=None)])
        johp_stamm._merk.clear()
        self.assertFalse(johp_stamm.abgleichen("e" * 32, gelesen())["vnr_verschieden"])

    def test_ohne_geburtsdatum_und_ohne_namen_wird_nicht_gesucht(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12")])
        car = gelesen()
        for e in car["leser"].values():
            e["werte"] = {"patient": None}
            e["felder"] = [feld("patient1.nachname", "Musterfrau")]
        self.assertEqual(johp_stamm.abgleichen("f" * 32, car)["stufe"], "einzeln")  # P23: beide Leser, genau eine Person
        johp_stamm._merk.clear()
        for e in car["leser"].values():
            e["felder"] = []
        self.assertEqual(johp_stamm.abgleichen("f" * 32, car)["stufe"], "keine_person")

    def test_widerspruch_entscheidet_der_stamm(self):
        """P19: Die Modelle lesen verschiedene Nachnamen; genau eine Person im Stamm passt zu einer der Lesungen."""
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12"), stammzeile("2", "Anders", "Paul", "1980-04-12")])
        car = gelesen()
        car["leser"]["qwen"]["werte"]["patient"]["nachname"] = "Musterfrav"
        self.assertEqual(johp.einigkeit(car), "widerspruch")
        erg = johp_stamm.abgleichen("f" * 32, car)
        self.assertEqual((erg["stufe"], erg["hinweis"], erg["person"]["patid_ext"]), ("bestaetigt", "uneins", "1"))
        self.assertEqual(erg["gelesen"]["nachname"], ["Musterfrau", "Musterfrav"])
        self.assertEqual(johp_stamm.block(erg)["hinweis"], "uneins")

    def test_vorsatz_am_ende_ist_kein_widerspruch(self):
        car = gelesen()
        car["leser"]["qwen"]["werte"]["patient"]["vorname"] = "Erika von"
        self.assertEqual(johp.einigkeit(car), "sicher")
        self.assertEqual(johp.namenskern("von Musterfrau zu"), "musterfrau")
        self.assertEqual(johp.namenskern("von"), "von")

    def test_teilangabe_wird_aus_dem_stamm_ergaenzt(self):
        """P19: nur Vorname und Geburtsdatum gelesen, auch verworfen; genau eine Person passt."""
        self.mit([stammzeile("7", "Musterfrau", "Erika", "1980-04-12"), stammzeile("8", "Anders", "Paul", "1980-04-12")])
        car = gelesen()
        for e in car["leser"].values():
            e["werte"] = {"patient": None}
            e["felder"] = [feld("patient1.vorname", "Erika", status="nicht_belegt"), feld("patient1.geburtsdatum", "12.04.1980", status="nicht_belegt")]
        erg = johp_stamm.abgleichen("1" * 32, car)
        self.assertEqual((erg["stufe"], erg["hinweis"], erg["weg"]), ("ergaenzt", "verworfen", "vorname+geburtsdatum"))
        self.assertEqual(erg["person"]["passt"], {"nachname": "fehlt", "vorname": "ja", "geburtsdatum": "ja"})
        self.assertEqual(erg["person"]["nachname"], "Musterfrau")

    def test_abweichender_nachname_genau_eine_person_ist_sicher(self):
        """P23: Vorname und Geburtsdatum passen, der gelesene Nachname weicht ab; genau eine Person ⇒ sicher."""
        self.mit([stammzeile("7", "Musterfrau", "Erika", "1980-04-12")])
        erg = johp_stamm.abgleichen("2" * 32, gelesen("Neuname"))
        self.assertEqual((erg["stufe"], erg["weg"], erg["weicht"]), ("abweichend", "vorname+geburtsdatum-nachname", "nachname"))
        self.assertEqual((erg["person"]["patid_ext"], erg["person"]["passt"]["nachname"]), ("7", "nein"))
        self.mit([stammzeile("7", "Musterfrau", "Erika", "1980-04-12"), stammzeile("8", "Anders", "Erika", "1980-04-12")])
        johp_stamm._merk.clear()
        erg = johp_stamm.abgleichen("2" * 32, gelesen("Neuname"))
        self.assertEqual((erg["stufe"], len(erg["vorschlaege"])), ("vorschlag", 2))

    def test_mehrere_teiltreffer_sind_vorschlaege(self):
        self.mit([stammzeile(str(i), f"Name{i}", "Erika", "1980-04-12") for i in range(7)])
        car = gelesen()
        for e in car["leser"].values():
            e["werte"] = {"patient": None}
            e["felder"] = [feld("patient1.vorname", "Erika"), feld("patient1.geburtsdatum", "1980-04-12")]
        erg = johp_stamm.abgleichen("3" * 32, car)
        self.assertEqual((erg["stufe"], erg["treffer"], len(erg["vorschlaege"])), ("mehrere", 7, 5))

    def ohne_geb(self, nachname="Musterfrau", vornamen=("Erika", "Erika")):
        car = gelesen()
        for e, v in zip(car["leser"].values(), vornamen):
            e["werte"] = {"patient": None}
            e["felder"] = [feld("patient1.nachname", nachname, status="bildlesung"), feld("patient1.vorname", v, status="nicht_belegt")]
        return car

    def test_name_ohne_geburtsdatum_genau_eine_person(self):
        """P21: kein Geburtsdatum gelesen, Vorname verworfen und von den Modellen verschieden gelesen; eine Lesung passt."""
        self.mit([stammzeile("9", "Musterfrau", "Erika", "1980-04-21"), stammzeile("10", "Musterfrau", "Paula", "1975-01-01")])
        erg = johp_stamm.abgleichen("a1" * 16, self.ohne_geb(vornamen=("Erika", "Erica")))
        self.assertEqual((erg["stufe"], erg["weg"], erg["person"]["patid_ext"]), ("name", "nachname+vorname", "9"))
        self.assertEqual(erg["person"]["passt"], {"nachname": "ja", "vorname": "ja", "geburtsdatum": "fehlt"})

    def test_name_ohne_geburtsdatum_zwei_namensgleiche(self):
        self.mit([stammzeile("9", "Musterfrau", "Erika", "1980-04-21"), stammzeile("11", "Musterfrau", "Erika", "1991-02-03")])
        erg = johp_stamm.abgleichen("a2" * 16, self.ohne_geb())
        self.assertEqual((erg["stufe"], len(erg["vorschlaege"])), ("mehrere", 2))

    def test_name_ohne_geburtsdatum_nur_erster_vorname_ist_sicher(self):
        self.mit([stammzeile("9", "Musterfrau", "Erika Maria", "1980-04-21")])
        erg = johp_stamm.abgleichen("a3" * 16, self.ohne_geb())
        self.assertEqual((erg["stufe"], erg["person"]["passt"]["vorname"]), ("name", "teil"))

    def test_namenssuche_findet_andere_umlautschreibweise(self):
        self.mit([stammzeile("12", "Müller", "Erika", "1980-04-21")])
        self.assertEqual(johp_stamm.abgleichen("a4" * 16, self.ohne_geb("Mueller"))["stufe"], "name")
        self.mit([stammzeile("12", "Müller", "Erika", "1980-04-21"), stammzeile("13", "Mueller", "Erika", "1970-01-01")])
        johp_stamm._merk.clear()
        self.assertEqual(johp_stamm.abgleichen("a4" * 16, self.ohne_geb("Müller"))["stufe"], "mehrere")

    def test_haeufiger_nachname_ohne_obergrenze(self):
        """E88: gezählt wird im ganzen Stamm; 200 Personen mit dem Nachnamen, genau eine mit dem Vornamen."""
        zeilen = [stammzeile("9", "Musterfrau", "Erika", "1980-04-21")] + [stammzeile(str(100 + i), "Musterfrau", f"Vorname{chr(65 + i % 26)}{i}", "1970-01-01") for i in range(199)]
        self.mit(zeilen)
        self.assertEqual(johp_stamm.abgleichen("a5" * 16, self.ohne_geb())["stufe"], "name")

    def test_doppelvorname_zweiter_teil_auf_dem_formular(self):
        """P22: Im Stamm „Anna-Lena“, auf dem Formular nur „Lena“; die Modelle streiten beim Vornamen."""
        self.mit([stammzeile("20", "Musterfrau", "Anna-Lena", "1980-04-12"), stammzeile("21", "Anders", "Lena", "1980-04-12")])
        car = gelesen(vorname="Lena")
        car["leser"]["qwen"]["werte"]["patient"]["vorname"] = "Lene"
        erg = johp_stamm.abgleichen("b1" * 16, car)
        self.assertEqual((erg["stufe"], erg["person"]["patid_ext"], erg["person"]["passt"]["vorname"]), ("aehnlich", "20", "teil"))
        self.assertTrue(johp_stamm.namensteil("lena", "anna lena"))
        self.assertTrue(johp_stamm.namensteil("anna lena maria", "lena"))
        self.assertFalse(johp_stamm.namensteil("len", "anna lena"))
        self.assertFalse(johp_stamm.namensteil("anna paula", "anna lena"))

    def test_doppelvorname_ohne_geburtsdatum_ist_sicher(self):
        self.mit([stammzeile("20", "Musterfrau", "Anna-Lena", "1980-04-12")])
        erg = johp_stamm.abgleichen("b2" * 16, self.ohne_geb(vornamen=("Lena", "Lena")))
        self.assertEqual((erg["stufe"], erg["person"]["passt"]["vorname"]), ("name", "teil"))

    def test_name_passt_geburtsdatum_weicht_ab(self):
        """P23: Niemand mit dem gelesenen Geburtsdatum, genau eine Person mit Nachname und Vorname ⇒ sicher, eigene Stufe."""
        self.mit([stammzeile("9", "Musterfrau", "Erika", "1980-04-21"), stammzeile("10", "Musterfrau", "Paula", "1975-01-01")])
        erg = johp_stamm.abgleichen("4" * 32, gelesen())
        self.assertEqual((erg["stufe"], erg["weg"]), ("abweichend", "nachname+vorname-geburtsdatum"))
        self.assertEqual((erg["person"]["patid_ext"], erg["person"]["passt"]["geburtsdatum"]), ("9", "nein"))

    def nur(self, **felder_):
        """Beide Leser lesen genau diese Felder; Werte als (nuextract, qwen) oder einer für beide."""
        car = gelesen()
        for i, e in enumerate(car["leser"].values()):
            e["werte"] = {"patient": None}
            e["felder"] = [feld(f"patient1.{k}", v[i] if isinstance(v, tuple) else v) for k, v in felder_.items() if (v[i] if isinstance(v, tuple) else v)]
        return car

    def test_p23_nur_geburtsdatum_von_beiden_lesern(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12"), stammzeile("2", "Anders", "Paul", "1975-01-01")])
        erg = johp_stamm.abgleichen("c1" * 16, self.nur(geburtsdatum="12.04.1980"))
        self.assertEqual((erg["stufe"], erg["weg"], erg["person"]["patid_ext"]), ("einzeln", "geburtsdatum", "1"))
        johp_stamm._merk.clear()  # nur ein Leser hat es gelesen: Vorschlag
        erg = johp_stamm.abgleichen("c1" * 16, self.nur(geburtsdatum=("12.04.1980", None)))
        self.assertEqual((erg["stufe"], [v["patid_ext"] for v in erg["vorschlaege"]]), ("vorschlag", ["1"]))
        johp_stamm._merk.clear()  # die Leser lesen verschiedene Tage, nur einer davon kommt im Stamm vor: Vorschlag
        erg = johp_stamm.abgleichen("c1" * 16, self.nur(geburtsdatum=("12.04.1980", "13.04.1980")))
        self.assertEqual(erg["stufe"], "vorschlag")
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12"), stammzeile("3", "Dritte", "Dora", "1980-04-12")])
        johp_stamm._merk.clear()
        self.assertEqual(johp_stamm.abgleichen("c1" * 16, self.nur(geburtsdatum="12.04.1980"))["stufe"], "mehrere")

    def test_p23_nachname_richtig_vorname_falsch_gelesen(self):
        """Befund 2026-12-05: kein Geburtsdatum, Nachname stimmt, Vorname falsch gelesen."""
        self.mit([stammzeile("1", "Musterfrau", "Katharina", "1980-04-12"), stammzeile("2", "Anders", "Paula", "1975-01-01")])
        erg = johp_stamm.abgleichen("c2" * 16, self.nur(nachname="Musterfrau", vorname="Katharlna"))
        self.assertEqual((erg["stufe"], erg["person"]["passt"]["vorname"]), ("name", "aehnlich"))  # Schreibweise
        johp_stamm._merk.clear()
        erg = johp_stamm.abgleichen("c2" * 16, self.nur(nachname="Musterfrau", vorname="Brunhilde"))
        self.assertEqual((erg["stufe"], erg["weg"], erg["weicht"]), ("einzeln_abweichend", "nachname-vorname", "vorname"))
        self.mit([stammzeile("1", "Musterfrau", "Katharina", "1980-04-12"), stammzeile("2", "Musterfrau", "Paula", "1975-01-01")])
        johp_stamm._merk.clear()
        self.assertEqual(johp_stamm.abgleichen("c2" * 16, self.nur(nachname="Musterfrau", vorname="Brunhilde"))["stufe"], "vorschlag")

    def test_p23_weiter_wird_nicht_gelockert(self):
        """Drei Merkmale gelesen, nur eines passt: nicht im Stamm, auch wenn genau eine Person den Nachnamen trägt."""
        self.mit([stammzeile("1", "Musterfrau", "Paula", "1975-01-01")])
        erg = johp_stamm.abgleichen("c3" * 16, gelesen())
        self.assertEqual((erg["stufe"], erg["treffer"], erg["vorschlaege"]), ("keiner", 0, []))

    def test_p23_aehnliche_schreibweise(self):
        self.assertTrue(johp_stamm.aehnlich("musterfrau", "musterfrav"))
        self.assertTrue(johp_stamm.aehnlich("kathrin", "katrin"))
        self.assertTrue(johp_stamm.aehnlich("meier", "maier"))
        self.assertFalse(johp_stamm.aehnlich("meier", "mayr"))   # zwei Unterschiede bei einem kurzen Namen
        self.assertFalse(johp_stamm.aehnlich("lea", "lia"))      # unter vier Zeichen nie
        self.assertFalse(johp_stamm.aehnlich("erika", "paula"))
        self.assertEqual(johp_stamm.name_passt("muster", {"muster beispiel"}), "teil")
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12")])
        erg = johp_stamm.abgleichen("c4" * 16, gelesen("Mustertrau"))
        self.assertEqual((erg["stufe"], erg["person"]["passt"]["nachname"]), ("aehnlich", "aehnlich"))

    def test_e88_kopie_nur_fuer_den_abgleich(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12", behandler="Beispiel, Anna"), stammzeile("2", "Anders", "Paul", "1975-01-01", behandler="Fremd, Fritz")])
        self.assertEqual(johp_stamm.abgleichen("d1" * 16, gelesen())["person"]["behandler"], "Beispiel, Anna")
        self.assertIsNone(johp_stamm._kopie)  # nach dem Abgleich verworfen
        self.assertIsNone(johp_stamm._uhr)
        laden = [q for q in self.conn.sqls if "FROM patient WHERE geloescht = 0" in q]
        self.assertEqual(len(laden), 1)
        for spalte in ("behandler", "letzter_besuch", "email", "telefon", "*"):
            self.assertNotIn(spalte, laden[0])
        self.assertEqual(self.conn.args, ("1",))  # Behandler und Besuch nur für die angezeigte Person nachgelesen

    def test_e88_verworfen_nach_fehler_und_frist(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12")])
        alt = johp_stamm.ergebnis
        johp_stamm.ergebnis = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("kaputt"))
        try:
            self.assertEqual(johp_stamm.abgleichen("d2" * 16, gelesen())["stufe"], "fehler")
        finally:
            johp_stamm.ergebnis = alt
        self.assertIsNone(johp_stamm._kopie)
        frist, johp_stamm.HALTBAR_S = johp_stamm.HALTBAR_S, 0.05
        try:
            kopie = johp_stamm.laden(self.conn)
            self.assertEqual(len(kopie.zeilen), 1)
            time.sleep(0.4)  # der Zeitgeber verwirft unabhängig vom Abgleich
            self.assertIsNone(johp_stamm._kopie)
            self.assertEqual((kopie.zeilen, kopie.nach_geb, kopie.nach_n, kopie.nach_v), ([], {}, {}, {}))
            with self.assertRaises(RuntimeError):  # aus einer geleerten Kopie wird nie „nicht im Stamm“
                kopie.kandidaten([{"nachname": "Musterfrau"}])
        finally:
            johp_stamm.HALTBAR_S = frist
            johp_stamm.verwerfen("test")

    def test_e88_alle_abgleichen_laedt_einmal(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12")])
        for i in range(3):
            doc_id = johp.ablegen(f"e{i}.pdf", pdf_mit_text([f"Dokument {i}"]), "ablage")
            johp.atomar(johp.pfad(doc_id, ".johp.json"), json.dumps(gelesen()).encode())
        self.assertEqual(johp_stamm.alle_abgleichen(), {"bestaetigt": 3})
        self.assertEqual(len([q for q in self.conn.sqls if "FROM patient WHERE geloescht = 0" in q]), 1)
        self.assertIsNone(johp_stamm._kopie)

    def test_barcode_geht_vor_und_vergleicht_versichertennummer(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12", vnr="A123456780")])
        car = gelesen("Falsch", "Gelesen", "1970-01-01")
        car["barcode"] = {"nachname": "Musterfrau", "vorname": "Erika", "geburtsdatum": "1980-04-12",
                          "versichertennummer": "A123456780", "vnr_gueltig": True}
        erg = johp_stamm.abgleichen("9" * 32, car)
        self.assertEqual((erg["stufe"], erg["vnr_gleich"]), ("bestaetigt", True))

    def test_nicht_erreichbar_ist_nie_kein_treffer(self):
        def kaputt(cfg):
            raise OSError("zu")
        johp_stamm.verbinden = kaputt
        self.assertEqual(johp_stamm.abgleichen("8" * 32, gelesen())["stufe"], "fehler")

    def test_zugang_eigener_benutzer_sonst_der_von_johm(self):
        ordner = Path(tempfile.mkdtemp(prefix="cred-", dir=TMP))
        alt = os.environ.get("CREDENTIALS_DIRECTORY")
        os.environ["CREDENTIALS_DIRECTORY"] = str(ordner)
        try:
            (ordner / "spiegel-johm").write_text("mail-geheim\n")
            self.assertEqual(johp_stamm.zugang({}), ("spiegel_johm", "mail-geheim"))
            self.assertEqual(johp_stamm.zugang({"benutzer": "leser"}), ("leser", "mail-geheim"))
            (ordner / "spiegel-johp").write_text("papier-geheim\n")
            self.assertEqual(johp_stamm.zugang({}), ("spiegel_johp", "papier-geheim"))
        finally:
            os.environ.pop("CREDENTIALS_DIRECTORY") if alt is None else os.environ.update(CREDENTIALS_DIRECTORY=alt)

    def test_fehlende_rechte_werden_benannt(self):
        class Abgelehnt(Exception):
            pass

        def kaputt(cfg):
            raise Abgelehnt(1143, "SELECT command denied")
        johp_stamm.verbinden = kaputt
        erg = johp_stamm.abgleichen("5" * 32, gelesen())
        self.assertEqual((erg["stufe"], erg["grund"]), ("fehler", "rechte"))
        self.assertEqual(johp_stamm.grund(OSError("zu")), "verbindung")
        self.assertEqual(johp_stamm.grund(Abgelehnt(1045, "Access denied")), "anmeldung")

    def test_ohne_einstellung_aus(self):
        STAMM_CFG.clear()
        self.assertEqual(johp_stamm.abgleichen("7" * 32, gelesen()), {"stufe": "aus"})
        self.assertIsNone(johp_stamm.block({"stufe": "aus"}))

    def test_ergebnis_wird_gemerkt(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12")])
        johp_stamm.abgleichen("6" * 32, gelesen())
        n = self.conn.abfragen
        johp_stamm.abgleichen("6" * 32, gelesen())
        self.assertEqual(self.conn.abfragen, n)

    def test_sidecar_ohne_werte_aus_dem_spiegel(self):
        self.mit([stammzeile("4711", "Musterfrau", "Erika", "1980-04-12", behandler="Beispiel, Anna")])
        doc_id = johp.ablegen("befund.pdf", pdf_mit_text(["Befund"]), "ablage")
        car = gelesen()
        johp.atomar(johp.pfad(doc_id, ".johp.json"), json.dumps(car).encode())
        d = johp.dokument(doc_id)
        self.assertEqual(d["stamm"]["person"]["patid_ext"], "4711")
        roh = johp.pfad(doc_id, ".johp.json").read_text(encoding="utf-8")
        auf_platte = json.loads(roh)
        self.assertEqual(auf_platte["stamm"], {"stufe": "bestaetigt", "treffer": 1, "weg": "nachname+vorname+geburtsdatum", "stand": "2026-12-04T14:44"})
        for wert in ("4711", "Beispiel, Anna", "2026-11-13"):
            self.assertNotIn(wert, roh)
        zeile = [r for r in johp.liste()["dokumente"] if r["id"] == doc_id][0]
        self.assertEqual(zeile["stamm"], "bestaetigt")

    def test_alle_abgleichen_zaehlt_je_stufe(self):
        self.mit([stammzeile("1", "Musterfrau", "Erika", "1980-04-12")])
        for i, car in enumerate((gelesen(), gelesen("Niemand", "Nora", "1990-01-01"))):
            doc_id = johp.ablegen(f"d{i}.pdf", pdf_mit_text([f"Dokument {i}"]), "ablage")
            johp.atomar(johp.pfad(doc_id, ".johp.json"), json.dumps(car).encode())
        self.assertEqual(johp_stamm.alle_abgleichen(), {"bestaetigt": 1, "keiner": 1})


class Einbindung(unittest.TestCase):
    def test_desk_bindet_johp_ein(self):
        quelle = (ROOT / "quelle" / "desk.py").read_text(encoding="utf-8")
        ast.parse(quelle)
        self.assertIn("import johp_web", quelle)
        self.assertIn("johp_web.attach(app)", quelle)
        self.assertIn("if johp_web.mine(req.path):return await johp_web.guard(req,handler,identity,calendar_staff,HOSTS)", quelle)
        ast.parse((ROOT / "quelle" / "johp_web.py").read_text(encoding="utf-8"))

    def test_installer_liefert_dateien(self):
        dateien = (ROOT / "installer" / "dateien.txt").read_text().split()
        fuss = (ROOT / "installer" / "fuss.sh").read_text()
        for name in ("johp.py", "johp_web.py", "johp_stamm.py", "johp.html", "johp.js", "johp.css"):
            self.assertIn(name, dateien)
            self.assertEqual(fuss.count(name), 2, name)  # kopieren und vor dem Umschalten prüfen
        self.assertIn("LoadCredential=spiegel-johp:", fuss)

    def test_kein_wert_im_protokoll(self):
        quelle = (ROOT / "quelle" / "johp.py").read_text(encoding="utf-8")
        for zeile in [z for z in quelle.splitlines() if "print(" in z]:
            self.assertNotIn("werte", zeile)
            self.assertNotIn("text", zeile.replace("johp:", ""))
        stamm = (ROOT / "quelle" / "johp_stamm.py").read_text(encoding="utf-8")
        for zeile in [z for z in stamm.splitlines() if "print(" in z]:
            for wort in ("person", "zeile", "nachname", "patid", "gelesen"):
                self.assertNotIn(wort, zeile)




class BarcodeOhneAbbruch(unittest.TestCase):
    """J130 (43a): zu große Seiten bei hoher Auflösung auslassen; jeder Barcode-Fehler nur „kein Barcode“."""

    def test_stufen_ueber_der_grenze_ausgelassen(self):
        alt = (johp.barcode_modul, johp.seiten_groesse, johp.programm, johp.subprocess.run)
        self.addCleanup(lambda: (setattr(johp, "barcode_modul", alt[0]), setattr(johp, "seiten_groesse", alt[1]),
                                 setattr(johp, "programm", alt[2]), setattr(johp.subprocess, "run", alt[3])))
        bild = types.SimpleNamespace(MAX_IMAGE_PIXELS=150_000_000)
        johp.barcode_modul = lambda: (types.SimpleNamespace(BarcodeFormat=types.SimpleNamespace(PDF417=1)), bild)
        johp.programm = lambda n: "/usr/bin/" + n
        johp.seiten_groesse = lambda pdf, n: (2384.0, 3370.0)                 # A0: 300 dpi 139 Mio. Pixel (unter 150), 400 dpi 248 Mio. (darüber)
        aufrufe = []
        johp.subprocess.run = lambda *a, **k: aufrufe.append(a[0]) or (_ for _ in ()).throw(OSError("gerendert"))
        with self.assertRaises(OSError):
            johp.barcode_lesen(Path("/x.pdf"), Path("/tmp"), 1)                # 300 dpi liegt knapp darunter und wird versucht
        self.assertEqual([c[c.index("-r") + 1] for c in aufrufe], ["300"])
        aufrufe.clear()
        johp.seiten_groesse = lambda pdf, n: (5000.0, 5000.0)                 # über der Grenze schon bei 300 dpi
        self.assertEqual(johp.barcode_lesen(Path("/x.pdf"), Path("/tmp"), 1), (None, None))
        self.assertEqual(aufrufe, [])

    def test_fehler_beim_barcode_haelt_lesen_nicht_an(self):
        alt = (johp.barcode_lesen, johp.LESER, johp.text_lesen, johp.bilder_lesen, johp.ausschnitt_lesen, johp.seitenzahl)
        self.addCleanup(lambda: [setattr(johp, n, v) for n, v in zip(
            ("barcode_lesen", "LESER", "text_lesen", "bilder_lesen", "ausschnitt_lesen", "seitenzahl"), alt)])

        class DecompressionBombError(Exception):
            pass

        def bombe(*a, **k):
            raise DecompressionBombError("zu groß")
        johp.barcode_lesen = bombe
        johp.text_lesen = lambda pdf, arbeit: ("", "pdf-text")
        johp.bilder_lesen = lambda pdf, arbeit, seiten: []
        johp.ausschnitt_lesen = lambda pdf, arbeit: None
        johp.seitenzahl = lambda pdf: 1
        johp.LESER = {}
        _s, _t, _q, _a, barcode, hinweis, leser = johp.lesen(Path("/x.pdf"), Path("/tmp"))
        self.assertEqual((barcode, hinweis, leser), (None, "BARCODE_FEHLER", {}))

if __name__ == "__main__":
    unittest.main()
