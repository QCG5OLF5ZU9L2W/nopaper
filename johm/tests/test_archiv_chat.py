#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests für J132 (Chat mit John über das Archiv einer Person). Modell und Seite sind Stellvertreter; nur
erfundene Personen und Befunde."""
import asyncio
import contextlib
import io
import json
import subprocess
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "quelle")]
sys.modules.setdefault("appointments", types.SimpleNamespace(settings=lambda: {}))
sys.modules.setdefault("mail", types.SimpleNamespace(MODEL="qwen3.8:27b", API="http://127.0.0.1:11435", HTTP=None))
import archiv  # noqa: E402
import archiv_chat  # noqa: E402

STILL = contextlib.redirect_stdout(io.StringIO())


def sitzung_mit_dokumenten():
    s = archiv.Sitzung("sid", "mfa-1", "2026-12-08")
    s.personen.add("99001")
    doks = [
        {"datum": "2026-11-03", "datum_text": "03.11.2026", "art": "Labor", "beschreibung": "Blutbild", "seiten": 2,
         "dateien": [{"kennung": "A" * 20}]},
        {"datum": "2026-10-01", "datum_text": "01.10.2026", "art": "Sonographie", "beschreibung": "Ultraschall Brust",
         "seiten": 1, "dateien": [{"kennung": "B" * 20}]},
        {"datum": "2025-05-05", "datum_text": "05.05.2025", "art": "Brief", "beschreibung": "Arztbrief", "seiten": 1,
         "dateien": [{"kennung": "C" * 20}, {"kennung": "D" * 20}]},
    ]
    s.listen[("99001", (), "", "")] = {"dokumente": doks}
    s.listen[("99001", ("1",), "", "")] = {"dokumente": [doks[0]]}            # dasselbe Dokument in zweiter Liste
    s.listen[("99417", (), "", "")] = {"dokumente": [{"datum": "2026-01-01", "art": "Labor", "beschreibung": "fremd",
                                                      "dateien": [{"kennung": "X" * 20}]}]}
    s.seiten.update({"A" * 20: ["Kleines Blutbild unauffällig.", "Kalium 4,1 mmol/l (Norm 3,5–5,1)."],
                     "B" * 20: ["Mammasonographie beidseits ohne Befund."],
                     "C" * 20: ["Sehr geehrte Kollegin, Zustand nach Operation."], "D" * 20: ["Seite zwei des Briefes."],
                     "X" * 20: ["Kalium 9,9 – fremde Person"]})
    return s


class Auswahl(unittest.TestCase):
    def test_wortliste_ohne_fuellwoerter(self):
        self.assertEqual(archiv_chat.wortliste("Was steht im Labor vom 3.11. zu Kalium?"), ["labor", "kalium"])

    def test_nur_diese_person_ohne_doppelte_neueste_zuerst(self):
        doks = archiv_chat.dokumente_der_person(sitzung_mit_dokumenten(), "99001")
        self.assertEqual([d["beschreibung"] for d in doks], ["Blutbild", "Ultraschall Brust", "Arztbrief"])

    def test_passende_seiten_mit_dokument_und_seite(self):
        s = sitzung_mit_dokumenten()
        doks, auszuege = archiv_chat.auswahl(s, "99001", "Was steht zu Kalium?")
        self.assertEqual([(a["d"], a["s"]) for a in auszuege][:1], [(1, 2)])
        self.assertTrue(all("fremde Person" not in a["text"] for a in auszuege))
        _d, brief = archiv_chat.auswahl(s, "99001", "Arztbrief Seite zwei")
        self.assertIn((3, 2), [(a["d"], a["s"]) for a in brief])               # Seiten über beide Dateien gezählt

    def test_ohne_treffer_die_neuesten_seiten(self):
        _d, auszuege = archiv_chat.auswahl(sitzung_mit_dokumenten(), "99001", "Wie geht es?")
        self.assertTrue(auszuege)
        self.assertEqual(auszuege[0]["d"], 1)

    def test_grenzen(self):
        s = sitzung_mit_dokumenten()
        s.seiten["A" * 20] = ["Kalium " * 2000, "Kalium " * 2000]
        _d, auszuege = archiv_chat.auswahl(s, "99001", "Kalium", seiten=1)
        self.assertEqual(len(auszuege), 1)
        self.assertLessEqual(len(auszuege[0]["text"]), archiv_chat.ZEICHEN_SEITE)

    def test_nachricht_mit_liste_auszuegen_und_verlauf(self):
        s = sitzung_mit_dokumenten()
        doks, auszuege = archiv_chat.auswahl(s, "99001", "Kalium?")
        b = archiv_chat.nachrichten(s, "99001", "Kalium?", doks, auszuege, [("alt", "antwort")] * 9)
        self.assertEqual(b[0]["role"], "system")
        self.assertIn("[D3 S2]", b[0]["content"])
        self.assertEqual(len(b), 1 + 2 * archiv_chat.VERLAUF + 1)
        self.assertIn("D1 · 03.11.2026 · Labor · Blutbild", b[-1]["content"])
        self.assertIn("[D1 S2]\nKalium 4,1", b[-1]["content"])
        self.assertTrue(b[-1]["content"].endswith("FRAGE DER MFA:\nKalium?"))

    def test_quellen_fuer_die_links(self):
        q = archiv_chat.quellen(sitzung_mit_dokumenten(), archiv_chat.dokumente_der_person(sitzung_mit_dokumenten(), "99001"))
        self.assertEqual(q["3"]["dateien"], ["C" * 20, "D" * 20])
        self.assertEqual(q["1"]["titel"], "03.11.2026 · Labor · Blutbild")


class Modell(unittest.TestCase):
    def test_ohne_denken_auch_ueber_stuecke(self):
        f = archiv_chat.OhneDenken()
        out = "".join(f(x) for x in ["Vor", "<thi", "nk>geheim", "</th", "ink>Antwort ", "[D1 S2]"]) + f.ende()
        self.assertEqual(out, "VorAntwort [D1 S2]")

    def test_strom_mit_festem_kontext(self):
        gesendet = []

        class Antwort:
            def __enter__(self):
                return iter([json.dumps({"message": {"content": "Kalium 4,1 "}}).encode(), b"\n",
                             json.dumps({"message": {"content": "[D1 S2]"}, "done": True}).encode()])

            def __exit__(self, *a):
                pass

        oeffner = types.SimpleNamespace(open=lambda anfrage, timeout: gesendet.append(json.loads(anfrage.data)) or Antwort())
        text = "".join(archiv_chat.strom("http://127.0.0.1:11435/", "qwen3.8:27b", [{"role": "user", "content": "x"}],
                                         oeffner=oeffner))
        self.assertEqual(text, "Kalium 4,1 [D1 S2]")
        self.assertEqual(gesendet[0]["options"]["num_ctx"], 32768)               # J19
        self.assertIs(gesendet[0]["think"], False)
        self.assertTrue(gesendet[0]["stream"])

    def test_fehler_des_modells(self):
        class Antwort:
            def __enter__(self):
                return iter([json.dumps({"error": "kaputt"}).encode()])

            def __exit__(self, *a):
                pass
        with self.assertRaises(RuntimeError):
            list(archiv_chat.strom("http://x", "m", [], oeffner=types.SimpleNamespace(open=lambda a, timeout: Antwort())))


class Seiten(unittest.TestCase):
    def test_pdf_seiten_in_schreibweise_des_dokuments(self):
        try:
            from PIL import Image, ImageDraw  # noqa: F401
        except ImportError:
            self.skipTest("Pillow fehlt")
        if subprocess.run(["which", "pdftotext"], capture_output=True).returncode:
            self.skipTest("pdftotext fehlt")
        pdf = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R 5 0 R]/Count 2>>endobj\n"
               b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Resources<</Font<</F1 7 0 R>>>>/Contents 4 0 R>>endobj\n"
               b"4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (Kalium Hoch) Tj ET\nendstream endobj\n"
               b"5 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Resources<</Font<</F1 7 0 R>>>>/Contents 6 0 R>>endobj\n"
               b"6 0 obj<</Length 43>>stream\nBT /F1 12 Tf 20 100 Td (Seite Zwei) Tj ET\nendstream endobj\n"
               b"7 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF")
        self.assertEqual(archiv.seiten_text(pdf), ["Kalium Hoch", "Seite Zwei"])
        self.assertEqual(archiv.volltext(pdf, "application/pdf"), "kalium hoch seite zwei")   # Suche unverändert
        self.assertEqual(archiv.seiten_text("Grüße aus dem Labor\r\n".encode("cp1252")), ["Grüße aus dem Labor"])
        self.assertEqual(archiv.seiten_text(b"II*\x00bild"), [])

    def test_ocr_roh_und_klein(self):
        alt = archiv.ocr_roh
        self.addCleanup(lambda: setattr(archiv, "ocr_roh", alt))
        archiv.ocr_roh = lambda png: "Kalium 4,1"
        self.assertEqual(archiv.ocr(b"png"), "kalium 4,1")

    def test_verwerfen_leert_seiten_und_chat(self):
        alle = archiv.Sitzungen()
        sid = alle.neu("mfa-1")
        s = alle.holen(sid, "mfa-1")
        s.seiten["A" * 20] = ["Befund"]
        s.chats["99001"] = [("Frage", "Antwort")]
        self.assertGreater(s.groesse(), 0)
        with STILL:
            alle.ende(sid, "mfa-1", "seite verlassen")
        self.assertEqual((s.seiten, s.chats), ({}, {}))


# ---------------------------------------------------------------- Route

class StromAntwort:
    def __init__(self, headers=None):
        self.headers, self.zeilen, self.prepared, self.status = dict(headers or {}), [], False, 200

    async def prepare(self, req):
        self.prepared = True

    async def write(self, b):
        self.zeilen += [json.loads(z) for z in b.decode().splitlines() if z.strip()]

    async def write_eof(self):
        pass


def archiv_web_laden():
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        web = types.SimpleNamespace(HTTPException=Exception, HTTPUnauthorized=Exception)
        sys.modules["aiohttp"] = types.SimpleNamespace(web=web)
        web.json_response = lambda data, status=200: types.SimpleNamespace(data=data, status=status)
    import archiv_web
    archiv_web.web.StreamResponse = StromAntwort
    return archiv_web


class Anfrage(dict):
    def __init__(self, daten):
        super().__init__(konto="mfa-1")
        self.daten = daten

    async def json(self):
        return self.daten


class Route(unittest.TestCase):
    def setUp(self):
        self.w = archiv_web_laden()
        self.w.ZUSTAND.update({"sitzungen": archiv.Sitzungen(), "sperre": None, "chat": None})
        sid = self.w.sitzungen().neu("mfa-1")
        self.s = self.w.sitzungen().holen(sid, "mfa-1")
        vorlage = sitzung_mit_dokumenten()
        self.s.personen, self.s.listen, self.s.seiten = vorlage.personen, vorlage.listen, vorlage.seiten
        self.s.holen["99001"] = {"fertig": True, "seiten": 3, "erkannt": 3}
        self.gesehen = []
        alt = archiv_chat.strom
        self.addCleanup(lambda: setattr(archiv_chat, "strom", alt))

        def strom(api, modell, botschaften):
            self.gesehen.append((modell, botschaften))
            yield "Kalium 4,1 mmol/l "
            yield "[D1 S2]"
        archiv_chat.strom = strom

    def rufen(self, wie="chat", **daten):
        daten.setdefault("sitzung", self.s.sid)
        with STILL:
            return asyncio.run(getattr(self.w, wie)(Anfrage(daten)))

    def test_antwort_als_strom_und_verlauf_in_der_sitzung(self):
        r = self.rufen(patient="99001", frage="  Was steht zu Kalium?  ")
        arten = [z["art"] for z in r.zeilen]
        self.assertEqual(arten, ["start", "text", "text", "ende"])
        self.assertEqual(r.zeilen[0]["quellen"]["1"]["dateien"], ["A" * 20])
        self.assertFalse(r.zeilen[0]["erkennung"])
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(self.gesehen[0][0], "qwen3.8:27b")
        self.assertEqual(self.s.chats["99001"], [("Was steht zu Kalium?", "Kalium 4,1 mmol/l [D1 S2]")])
        self.rufen(patient="99001", frage="Und die Einheit?")
        self.assertIn({"role": "assistant", "content": "Kalium 4,1 mmol/l [D1 S2]"}, self.gesehen[1][1])
        self.rufen("chat_leeren", patient="99001")
        self.assertNotIn("99001", self.s.chats)

    def test_texterkennung_laeuft_noch(self):
        self.s.holen["99001"] = {"fertig": True, "seiten": 5, "erkannt": 2}
        self.assertTrue(self.rufen(patient="99001", frage="Kalium?").zeilen[0]["erkennung"])

    def test_fremde_person_und_leere_frage(self):
        import archiv as a
        with self.assertRaises(a.Fehler):
            self.rufen(patient="99417", frage="Kalium?")
        with self.assertRaises(a.Fehler):
            self.rufen(patient="99001", frage="   ")
        self.assertEqual(self.gesehen, [])

    def test_modell_weg(self):
        def kaputt(api, modell, botschaften):
            raise OSError("weg")
            yield
        archiv_chat.strom = kaputt
        r = self.rufen(patient="99001", frage="Kalium?")
        self.assertEqual([z["art"] for z in r.zeilen], ["start", "fehler", "ende"])
        self.assertNotIn("99001", self.s.chats)

    def test_protokoll_ohne_inhalt(self):
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            asyncio.run(self.w.chat(Anfrage({"sitzung": self.s.sid, "patient": "99001", "frage": "Kalium?"})))
        text = aus.getvalue()
        self.assertIn("Archiv-Chat: frage", text)
        for geheim in ("Kalium", "99001", "Blutbild", "4,1"):
            self.assertNotIn(geheim, text)

    def test_routen(self):
        routen = []
        app = types.SimpleNamespace(cleanup_ctx=[], router=types.SimpleNamespace(
            add_get=lambda pfad, h: routen.append(pfad), add_post=lambda pfad, h: routen.append(pfad)))
        self.w.attach(app)
        for pfad in ("chat", "chat_leeren"):
            self.assertLess(routen.index("/johm/archiv/api/" + pfad), routen.index("/johm/archiv/{name:.*}"))

    def test_nichts_in_open_webui(self):
        """J132 (2): kein Werkzeug, kein Verlauf in Open WebUI – der Chat kennt nur Ollama."""
        import re
        for datei in ("archiv_chat.py", "archiv_web.py"):
            code = (ROOT / "quelle" / datei).read_text(encoding="utf-8")
            self.assertNotIn(":3000", code)                                     # Adresse von Open WebUI
            self.assertNotIn("/api/v1/", code)                                  # Schnittstelle von Open WebUI
        chat = (ROOT / "quelle" / "archiv_chat.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'"/api/[a-z]+"', chat), ['"/api/chat"'])  # nur Ollama


if __name__ == "__main__":
    unittest.main()
