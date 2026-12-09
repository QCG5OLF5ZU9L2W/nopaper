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
        self.assertEqual(archiv_chat.LETZTE, {"eingabe": None, "ausgabe": None, "grund": ""})

    def test_strom_merkt_zahlen_und_grund(self):
        """J143 (10): Token der Eingabe und Ausgabe und der Grund des Endes stehen nach dem Strom in LETZTE."""
        class Antwort:
            def __enter__(self):
                return iter([json.dumps({"message": {"content": "Es sind die Empfehlungen der"}, "done": True,
                                         "done_reason": "length", "prompt_eval_count": 32000, "eval_count": 768}).encode()])

            def __exit__(self, *a):
                pass
        oeffner = types.SimpleNamespace(open=lambda anfrage, timeout: Antwort())
        "".join(archiv_chat.strom("http://x", "m", [], oeffner=oeffner))
        self.assertEqual(archiv_chat.LETZTE, {"eingabe": 32000, "ausgabe": 768, "grund": "length"})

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
        web.json_response = lambda data, status=200, **kw: types.SimpleNamespace(data=data, status=status, **kw)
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

    def test_regelwerk_und_richtlinien_im_chat(self):
        """J141: Regeln und Richtlinien gehen mit; passt ein Dokument, bekommen die Auszüge Platz, sonst haben die
        Richtlinien Vorrang; alles zusammen bleibt unter GESAMT; Abschnitte immer ganz."""
        stueck = lambda n, laenge: {"marke": f"MU-RL § {n}", "fassung": "01.01.2026", "text": "R" * laenge}
        rl = [stueck(2, 9000), stueck(3, 9000), stueck(4, 9000)]
        gefragt = []
        alt = (archiv_chat.richtlinien_fuer, archiv_chat.regeln_fuer)
        self.addCleanup(lambda: (setattr(archiv_chat, "richtlinien_fuer", alt[0]), setattr(archiv_chat, "regeln_fuer", alt[1])))
        archiv_chat.richtlinien_fuer = lambda frage, extra="": gefragt.append(extra) or list(rl)
        archiv_chat.regeln_fuer = lambda frage: "[SS-02] Vorsorge: alle 4 Wochen (Quelle: Mu-RL; freigegeben: Dr. A)"
        self.rufen(patient="99001", frage="Was steht zu Kalium?")
        inhalt = self.gesehen[0][1][-1]["content"]
        self.assertIn("REGELWERK DER PRAXIS (freigegebene Regeln):\n[SS-02]", inhalt)
        self.assertIn("WISSEN DER PRAXIS (Seiten der Praxis und Richtlinien, je Abschnitt mit Beleg):\n[RL MU-RL § 2] (Fassung: 01.01.2026)", inhalt)
        self.assertLess(inhalt.index("WISSEN DER PRAXIS ("), inhalt.index("FRAGE DER MFA"))
        self.assertIn("[RL Mu-RL § 2 Abs. 9]", self.gesehen[0][1][0]["content"])                  # Anweisung kennt die Marke
        self.assertEqual(len(gefragt), 2)                                               # zweiter Lauf mit Kartei-Wörtern
        summe = sum(len(b["content"]) for b in self.gesehen[0][1][1:])
        self.assertLessEqual(summe, archiv_chat.GESAMT + 2000)
        self.assertEqual(inhalt.count("R" * 9000), inhalt.count("[RL MU-RL"))           # Abschnitte nur ganz
        # Reine Richtlinienfrage (kein Wort in den Dokumenten): Auszüge nur ihr Mindestmaß, Richtlinien Vorrang.
        self.rufen(patient="99001", frage="Wann ist das Glukose-Screening vorgesehen?")
        inhalt2 = self.gesehen[1][1][-1]["content"]
        self.assertEqual(inhalt2.count("[RL MU-RL"), 3)
        auszuege = inhalt2.split("AUSZÜGE:\n", 1)[1].split("\n\nREGELWERK", 1)[0]
        self.assertLessEqual(len(auszuege), archiv_chat.DOKS_MIN + 200)
        # J143 (1): ohne Treffer steht ausdrücklich „nichts gefunden“ da, kein Regelwerk.
        archiv_chat.richtlinien_fuer = lambda frage, extra="": []
        archiv_chat.regeln_fuer = lambda frage: ""
        self.rufen(patient="99001", frage="Was steht zu Kalium?")
        self.assertIn("WISSEN DER PRAXIS (Seiten der Praxis und Richtlinien, je Abschnitt mit Beleg):\n(zu dieser Frage nichts gefunden",
                      self.gesehen[2][1][-1]["content"])
        self.assertNotIn("REGELWERK DER PRAXIS", self.gesehen[2][1][-1]["content"])

    def test_belege_als_link_und_pruefung(self):
        """J143 (2), (3), (6): Links für gelieferte Belege im Start; unbelegte Fachaussage und fremder Beleg bekommen
        einen Hinweis als letzten Text; im Verlauf der Sitzung steht nur die Antwort selbst."""
        stueck = {"marke": "MU-RL § 2 Abs. 8", "fassung": "01.01.2026", "text": "Abstand vier Wochen.",
                  "beleg": "RL MU-RL § 2 Abs. 8", "link": "https://nc.example.org/f/4711"}
        alt = (archiv_chat.richtlinien_fuer, archiv_chat.regeln_fuer, archiv_chat.strom)
        self.addCleanup(lambda: (setattr(archiv_chat, "richtlinien_fuer", alt[0]), setattr(archiv_chat, "regeln_fuer", alt[1])))
        archiv_chat.richtlinien_fuer = lambda frage, extra="": [dict(stueck)]
        archiv_chat.regeln_fuer = lambda frage: ""

        def strom(api, modell, botschaften):
            self.gesehen.append((modell, botschaften))
            yield "Im Abstand von vier Wochen [RL MU-RL § 2].\n\nIn den letzten Wochen alle 2 Wochen.\n\nSiehe [RL MU-RL § 9]."
        archiv_chat.strom = strom
        r = self.rufen(patient="99001", frage="Wie oft Vorsorge?")
        self.assertEqual(r.zeilen[0]["wissen"], {"RL MU-RL § 2 Abs. 8": "https://nc.example.org/f/4711",
                                                  "RL MU-RL § 2": "https://nc.example.org/f/4711"})
        texte = [z["t"] for z in r.zeilen if z["art"] == "text"]
        self.assertEqual(len(texte), 2)
        self.assertIn("⚠ Prüfung durch John: 1 Aussage(n)", texte[1])
        self.assertIn("[RL MU-RL § 9]", texte[1])                                    # nicht geliefert
        self.assertNotIn("⚠", self.s.chats["99001"][-1][1])                          # Verlauf ohne Hinweis
        self.assertEqual(r.zeilen[-1]["art"], "ende")


    def test_abgeschnitten_wird_gesagt(self):
        """J143 (10): done_reason „length“ -> Hinweis unter der Antwort; Zahlen ins Protokoll, nie Text."""
        alt = archiv_chat.strom

        def strom(api, modell, botschaften):
            archiv_chat.LETZTE.clear()
            yield "Es sind die Empfehlungen der"
            archiv_chat.LETZTE.update(eingabe=32000, ausgabe=768, grund="length")
        archiv_chat.strom = strom
        self.addCleanup(setattr, archiv_chat, "strom", alt)
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            r = asyncio.run(self.w.chat(Anfrage({"sitzung": self.s.sid, "patient": "99001", "frage": "Impfungen?"})))
        texte = [z["t"] for z in r.zeilen if z["art"] == "text"]
        self.assertTrue(texte[-1].startswith("\n\n⚠ Antwort abgeschnitten"))
        self.assertIn("Archiv: chat token eingabe=32000 ausgabe=768 grund=length zeichen=", aus.getvalue())
        self.assertNotIn("Empfehlungen", aus.getvalue())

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



# ---------------------------------------------------------------- J133: Kartei aus dem Spiegel

import datetime as dt  # noqa: E402
import archiv_kartei  # noqa: E402

STAND = dt.datetime(2026, 12, 7, 23, 10)


def zeilen_kartei():
    """Erfundene Kartei: drei gleiche Diagnosen über Jahre, Befund, Leistung, Termin."""
    return [
        (501, dt.datetime(2019, 3, 4), "D", "Diagnose", "Muster, Anna", "Z12.4 G Vorsorge Zervix", STAND),
        (502, dt.datetime(2019, 3, 4), "B", "Befund", "Muster, Anna", "Portio unauffällig.", STAND),
        (503, dt.datetime(2023, 6, 1), "D", "Diagnose", "Muster, Anna", "Z12.4 G  Vorsorge Zervix", STAND),
        (504, dt.datetime(2024, 3, 14), "L", "Leistung", "Muster, Anna", "01730", STAND),
        (505, dt.datetime(2024, 3, 14), "B", "Befund", "Muster, Anna", "Mammae palpatorisch frei.", STAND),
        (506, dt.datetime(2026, 11, 2), "D", "Diagnose", "Beispiel, Berta", "z12.4 g vorsorge zervix", STAND),
        (507, dt.datetime(2026, 11, 2), "TER", "Termin", "MF", "Kontrolle in 6 Monaten", STAND),
    ]


class Verbindung:
    def __init__(self, zeilen=None, fehler=None):
        self.zeilen, self.fehler, self.gefragt, self.zu = zeilen or [], fehler, [], False

    def cursor(self):
        v = self

        class C:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args):
                v.gefragt.append((sql, args))
                if v.fehler:
                    raise v.fehler

            def fetchall(self):
                return v.zeilen
        return C()

    def close(self):
        self.zu = True


class Kartei(unittest.TestCase):
    def setUp(self):
        alt = archiv_kartei.stamm.settings
        self.addCleanup(lambda: setattr(archiv_kartei.stamm, "settings", alt))
        archiv_kartei.stamm.settings = lambda: {"host": "spiegel.test"}

    def laden(self, conn, pid="99001"):
        with STILL:
            return archiv_kartei.laden(pid, verbinden=lambda cfg: conn)

    def test_laden_nur_diese_person_mit_stand(self):
        conn = Verbindung(zeilen_kartei())
        k = self.laden(conn)
        self.assertEqual(conn.gefragt[0][1], ("99001",))
        self.assertIn("WHERE patid_ext = %s", conn.gefragt[0][0])
        self.assertTrue(conn.zu)
        self.assertEqual([e["k"] for e in k["eintraege"]], list(range(1, 8)))
        self.assertEqual((k["stand"], k["fehlt"]), (STAND, ""))

    def test_diagnosen_lesbar_j138(self):
        L = archiv_kartei.lesbar
        self.assertEqual(L("Z25.1G{Notwendigkeit der Impfung gegen Grippe [Influenza]},"),
                         "Z25.1 G Notwendigkeit der Impfung gegen Grippe [Influenza]")
        self.assertEqual(L("M54.4G{Lumboischialgie},"), "M54.4 G Lumboischialgie")
        self.assertEqual(L("E11.9G{Diabetes mellitus},I10.90V{Hypertonie},"), "E11.9 G Diabetes mellitus; I10.90 V Hypertonie")
        self.assertEqual(L("Grippeschutzimpfung i.m."), "Grippeschutzimpfung i.m.")
        self.assertEqual(L("Text mit {Klammer} bleibt"), "Text mit {Klammer} bleibt")
        d = archiv_kartei.diagnosen([{"text": "M54.4G{Lumboischialgie},", "datum": STAND, "k": 1},
                                     {"text": "M54.4G{Lumboischialgie}", "datum": STAND, "k": 2}])
        self.assertEqual([(x["text"], x["anzahl"]) for x in d], [("M54.4 G Lumboischialgie", 2)])

    def test_fehler_werden_zu_hinweisen(self):
        self.assertEqual(self.laden(Verbindung(fehler=Exception(1146, "Table doesn't exist")))["fehlt"], "TABELLE_FEHLT")
        self.assertEqual(self.laden(Verbindung(fehler=Exception(1142, "denied")))["fehlt"], "KEIN_RECHT")

        def weg(cfg):
            raise OSError("keine Verbindung")
        with STILL:
            self.assertEqual(archiv_kartei.laden("99001", verbinden=weg)["fehlt"], "NICHT_ERREICHBAR")
        archiv_kartei.stamm.settings = lambda: None
        self.assertEqual(self.laden(Verbindung())["fehlt"], "SPIEGEL_FEHLT")
        with self.assertRaises(archiv.Fehler):
            self.laden(Verbindung(), pid="99001' OR 1=1")
        self.assertIn("nur die Dokumente", archiv_kartei.hinweis({"fehlt": "TABELLE_FEHLT"}))

    def test_diagnosen_einmal_mit_zeitraum(self):
        k = self.laden(Verbindung(zeilen_kartei()))
        text, info = archiv_kartei.kontext(k, 50000)
        dg = [z for z in text.splitlines() if "Vorsorge Zervix" in z or "vorsorge zervix" in z]
        self.assertEqual(len(dg), 1)
        self.assertIn("03.2019–11.2026 (3×) [K6]", dg[0])
        self.assertIn("[K5] 14.03.2024 · Befund (B) · Muster, Anna: Mammae palpatorisch frei.", text)
        self.assertIn("[K7] 02.11.2026 · Termin (TER) · MF: Kontrolle in 6 Monaten", text)
        self.assertLess(text.index("[K2]"), text.index("[K7]"))                       # älteste zuerst
        self.assertEqual((info["eintraege"], info["gezeigt"], info["knapp"], info["ab"]), (7, 4, False, None))

    def test_diagnosen_nach_einstellung(self):
        k = self.laden(Verbindung(zeilen_kartei()))
        text, _ = archiv_kartei.kontext(k, 50000, diagnose_arten=("B",))
        self.assertIn("DIAGNOSEN", text)
        self.assertIn("[K1] 04.03.2019 · Diagnose (D)", text)                      # D ist dann ein gewöhnlicher Eintrag

    def test_zu_gross_erst_knapp_dann_aelteste_weg(self):
        zeilen = zeilen_kartei() + [(600 + i, dt.datetime(2025, 1, 1 + i), "L", "Leistung", "", "0" * 300, STAND)
                                    for i in range(20)]
        k = self.laden(Verbindung(zeilen))
        voll, _ = archiv_kartei.kontext(k, 100000)
        knapp, info = archiv_kartei.kontext(k, len(voll) - 1000, knapp=("L", "TER"))
        self.assertTrue(info["knapp"])
        self.assertIn("Q1/2025 · Leistung (L) (20×, zusammengefasst)", knapp)
        self.assertIsNone(info["ab"])
        eng, info = archiv_kartei.kontext(k, 520, knapp=("L", "TER"))
        self.assertIsNotNone(info["ab"])
        self.assertIn("vorsorge zervix", eng.casefold())                          # Diagnosen bleiben am längsten
        self.assertNotIn("[K2]", eng)
        self.assertLessEqual(len(eng) + 200, 520 + 200)
        self.assertIn("ältere Einträge", archiv_kartei.hinweis(k, info, jetzt=STAND))

    def test_stand_alt_und_seite(self):
        k = self.laden(Verbindung(zeilen_kartei()))
        self.assertFalse(archiv_kartei.ist_alt(k, jetzt=STAND + dt.timedelta(hours=20)))
        self.assertTrue(archiv_kartei.ist_alt(k, jetzt=STAND + dt.timedelta(days=3)))
        seite = archiv_kartei.seite(k, jetzt=STAND)
        self.assertEqual((seite["stand"], seite["anzahl"], seite["alt"]), ("07.12.2026 23:10", 7, False))
        self.assertEqual(seite["titel"]["2"], "04.03.2019 · Befund (B)")
        self.assertEqual(archiv_kartei.eintrag(k, 2)["text"], "Portio unauffällig.")
        self.assertIsNone(archiv_kartei.eintrag(k, 99))

    def test_protokoll_ohne_inhalt(self):
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            archiv_kartei.laden("99001", verbinden=lambda cfg: Verbindung(zeilen_kartei()))
        for geheim in ("99001", "Zervix", "Muster", "Portio"):
            self.assertNotIn(geheim, aus.getvalue())
        self.assertIn("Archiv-Chat: kartei 7", aus.getvalue())

    def test_sitzung_zaehlt_und_verwirft_kartei(self):
        alle = archiv.Sitzungen()
        with STILL:
            sid = alle.neu("mfa-1")
        s = alle.holen(sid, "mfa-1")
        s.kartei["99001"] = self.laden(Verbindung(zeilen_kartei()))
        self.assertGreater(s.groesse(), 100)
        with STILL:
            alle.ende(sid, "mfa-1", "seite verlassen")
        self.assertEqual(s.kartei, {})


class KarteiRoute(Route):
    def setUp(self):
        super().setUp()
        self.geladen = []
        alt = archiv_kartei.laden
        self.addCleanup(lambda: setattr(archiv_kartei, "laden", alt))

        def laden(pid):
            self.geladen.append(pid)
            zeilen = zeilen_kartei()
            return {"eintraege": [{"k": i, "eintrag": z[0], "datum": z[1], "art": z[2], "art_text": z[3], "arzt": z[4],
                                   "text": z[5]} for i, z in enumerate(zeilen, 1)], "stand": STAND, "fehlt": ""}
        archiv_kartei.laden = laden

    def test_kartei_im_chat_und_einmal_geladen(self):
        r = self.rufen(patient="99001", frage="Wann war die letzte Vorsorge?")
        start = r.zeilen[0]
        self.assertEqual(start["kartei"]["stand"], "07.12.2026 23:10")
        self.assertEqual(start["kartei"]["eintraege"], 7)
        inhalt = self.gesehen[0][1][-1]["content"]
        self.assertTrue(inhalt.startswith("KARTEI DER PATIENTIN (Stand 07.12.2026 23:10):"))
        self.assertIn("(3×) [K6]", inhalt)
        self.assertIn("[K" + "<Nummer>]", self.gesehen[0][1][0]["content"])
        self.rufen(patient="99001", frage="Und der Befund?")
        self.assertEqual(self.geladen, ["99001"])

    def test_seite_und_eintrag(self):
        d = self.rufen("kartei", patient="99001").data
        self.assertEqual((d["anzahl"], d["titel"]["5"]), (7, "14.03.2024 · Befund (B)"))
        e = self.rufen("kartei_eintrag", patient="99001", k=5).data
        self.assertEqual(e["text"], "Mammae palpatorisch frei.")
        with self.assertRaises(archiv.Fehler):
            self.rufen("kartei_eintrag", patient="99001", k=99)
        with self.assertRaises(archiv.Fehler):
            self.rufen("kartei", patient="99417")                                 # nicht in dieser Sitzung gewählt
        self.assertEqual(self.geladen, ["99001"])

    def test_platz_reicht_fuer_kontext(self):
        """Kartei, Liste, Auszüge und Verlauf zusammen nie über GESAMT (passt mit Anweisung in num_ctx 32768)."""
        self.s.chats["99001"] = [("F" * 3000, "A" * 3000)] * 6
        self.rufen(patient="99001", frage="Kalium?")
        botschaften = self.gesehen[0][1]
        summe = sum(len(b["content"]) for b in botschaften[1:])
        self.assertLessEqual(summe, archiv_chat.GESAMT + 2000)

    def test_routen_kartei(self):
        routen = []
        app = types.SimpleNamespace(cleanup_ctx=[], router=types.SimpleNamespace(
            add_get=lambda pfad, h: routen.append(pfad), add_post=lambda pfad, h: routen.append(pfad)))
        self.w.attach(app)
        for pfad in ("kartei", "kartei_eintrag"):
            self.assertLess(routen.index("/johm/archiv/api/" + pfad), routen.index("/johm/archiv/{name:.*}"))


class Akte(unittest.TestCase):
    """J135: Ansicht „Akte“ – Bereiche, Diagnosen, Archivverweise."""

    def kartei(self):
        return {"eintraege": [{"k": i, "eintrag": z[0], "datum": z[1], "art": z[2], "art_text": z[3], "arzt": z[4],
                               "text": z[5]} for i, z in enumerate(zeilen_kartei(), 1)], "stand": STAND, "fehlt": ""}

    def test_bereiche_aus_einstellung_und_sonstiges(self):
        wahl = {"diagnosen": (), "knapp": (), "archiv": ("PA",),
                "bereiche": [{"name": "Diagnosen", "arten": ("D",)}, {"name": "Befund", "arten": ("B",)},
                             {"name": "Termine und Abrechnung", "arten": ("L", "TER")}]}
        d = archiv_kartei.akte(self.kartei(), wahl)
        self.assertEqual(d["bereiche"], ["Diagnosen", "Befund", "Termine und Abrechnung"])
        self.assertEqual([e["bereich"] for e in d["eintraege"]],
                         ["Diagnosen", "Befund", "Diagnosen", "Termine und Abrechnung", "Befund", "Diagnosen",
                          "Termine und Abrechnung"])
        self.assertEqual(d["eintraege"][1]["datum"], "2019-03-04")
        self.assertEqual(len(d["diagnosen"]), 1)
        self.assertEqual((d["diagnosen"][0]["erst"], d["diagnosen"][0]["zuletzt"], d["diagnosen"][0]["anzahl"]),
                         ("2019-03-04", "2026-11-02", 3))
        wahl["bereiche"] = wahl["bereiche"][:1]
        d = archiv_kartei.akte(self.kartei(), wahl)
        self.assertEqual(d["bereiche"], ["Diagnosen", "Sonstiges"])               # nie gar nicht
        self.assertEqual(d["stand"], "07.12.2026 23:10")

    def test_ohne_einstellung_und_archivverweis(self):
        k = self.kartei()
        k["eintraege"].append({"k": 8, "eintrag": 508, "datum": dt.datetime(2026, 11, 9), "art": "PA",
                               "art_text": "Praxisarchiv", "arzt": "MF", "text": "Zytologie-Befund"})
        d = archiv_kartei.akte(k, {"diagnosen": (), "knapp": (), "archiv": ("PA",), "bereiche": []})
        self.assertEqual(d["bereiche"], ["Diagnosen", "Einträge"])
        self.assertEqual([e["archiv"] for e in d["eintraege"]], [False] * 7 + [True])
        self.assertIn("nur die Dokumente", archiv_kartei.akte({"fehlt": "TABELLE_FEHLT"}, {})["fehlt"])

    def test_einstellung_liest_bereiche(self):
        alt = archiv.appointments.settings
        self.addCleanup(lambda: setattr(archiv.appointments, "settings", alt))
        archiv.appointments.settings = lambda: {"archiv": {"kartei_bereiche": [
            {"name": "Diagnosen", "arten": ["D", " DD "]}, {"name": "", "arten": ["X"]}, "kaputt"],
            "kartei_archiv": ["PA", "PA0"]}}
        w = archiv_kartei.einstellung()
        self.assertEqual(w["bereiche"], [{"name": "Diagnosen", "arten": ("D", "DD")}])
        self.assertEqual(w["archiv"], ("PA", "PA0"))


class AkteRoute(KarteiRoute):
    def test_akte_route_nur_gewaehlte_person(self):
        d = self.rufen("akte", patient="99001").data
        self.assertEqual(len(d["eintraege"]), 7)
        self.assertEqual(d["eintraege"][4]["text"], "Mammae palpatorisch frei.")
        with self.assertRaises(archiv.Fehler):
            self.rufen("akte", patient="99417")
        self.assertEqual(self.geladen, ["99001"])

    def test_route_akte_angemeldet(self):
        routen = []
        app = types.SimpleNamespace(cleanup_ctx=[], router=types.SimpleNamespace(
            add_get=lambda pfad, h: routen.append(pfad), add_post=lambda pfad, h: routen.append(pfad)))
        self.w.attach(app)
        self.assertLess(routen.index("/johm/archiv/api/akte"), routen.index("/johm/archiv/{name:.*}"))

if __name__ == "__main__":
    unittest.main()
