#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests der Kalender-Erweiterung. Postfach, Kalender und Sprachmodell sind Stellvertreter.
Es werden ausschliesslich erfundene Daten verwendet."""
import asyncio
import base64
import contextlib
import io
import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
import types
import urllib.parse
import unittest
import email.utils
from email import policy
from email.parser import BytesParser
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ZONE = ZoneInfo("Europe/Berlin")
TMP = Path(tempfile.mkdtemp(prefix="johm-test-"))
MODEL = {"reply": None, "fail": False, "calls": 0}


class Antwort:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self, *args):
        return json.dumps({"done": True, "message": {"content": json.dumps(MODEL["reply"])}}).encode()


def modell(request, timeout=0):
    MODEL["calls"] += 1
    if MODEL["fail"]:
        raise OSError("nicht erreichbar")
    return Antwort()


def konfiguration():
    cfg = json.loads((ROOT / "quelle" / "calendar.example.json").read_text(encoding="utf-8"))
    cfg["mode"] = "live"
    cfg["hosts"] = ["mail.example.org"]
    cfg["mailboxes"] = ["praxis@example.org"]
    return cfg


CFG = konfiguration()
(TMP / "nc-config").write_text(json.dumps(CFG), encoding="utf-8")
os.environ["CREDENTIALS_DIRECTORY"] = str(TMP)
sys.path[:0] = [str(ROOT / "quelle"), str(ROOT / "tests" / "fake")]
# Stellvertreter für die Teile des Mailarbeitsplatzes, die nicht zu dieser Erweiterung gehören.
sys.modules["reading"] = types.SimpleNamespace(query=None, analyse=None)
sys.modules["boxes"] = types.SimpleNamespace(
    state=lambda: TMP, credential=lambda name: "geheim",
    current=types.SimpleNamespace(get=lambda: {"config": {"username": "praxis@example.org"}}))
sys.modules["mail"] = types.SimpleNamespace(
    HTTP=types.SimpleNamespace(open=modell), API="http://modell.invalid", MODEL="test",
    FAX_ADDRESS="fax@example.org", mailbody=lambda message: (message.get_body(("plain",)) or message).get_content())
sys.modules["outbound"] = types.SimpleNamespace(special=lambda *args: "Gesendet")
import appointments as A  # noqa: E402
# J73: die Suche merkt sich ihr Ergebnis eine Minute; die Tests ändern Kalender und Wünsche zwischen zwei Suchen.
MERKENDE_SUCHE = A.search
A.search = lambda *args, **kw: MERKENDE_SUCHE(*args, **dict(kw, fresh=True))
import caldav_slots as C  # noqa: E402
import wording  # noqa: E402

JETZT = dt.datetime(2026, 11, 27, 9, 0, tzinfo=ZONE)


class FesteZeit(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return JETZT


def stempel(*teile):
    return int(dt.datetime(*teile, tzinfo=ZONE).timestamp())


def platz(titel, *teile, kalender="A"):
    start = stempel(*teile)
    return dict(id=f"{titel}{kalender}{start}", cal="termine_" + kalender.lower(), label=kalender, start=start, end=start + 900, title=titel)


class Suche(unittest.TestCase):
    """Welche Plätze werden vorgeschlagen, und in welcher Reihenfolge."""

    def setUp(self):
        self.plaetze, self.merkmale, self.schwanger, self.wuensche = [], [], "none", []
        self.alt_dt, A.dt = A.dt, types.SimpleNamespace(datetime=FesteZeit, timedelta=dt.timedelta, date=dt.date, time=dt.time)
        self.alt = {name: getattr(A, name) for name in ("client", "wishes", "reading", "wording", "offered_before", "time", "mail_facts")}
        self.fakten = {}
        A.mail_facts = lambda *args: dict(self.fakten)
        self.cfg, self.geplant, self.gesucht = CFG, None, []
        A.client = lambda: types.SimpleNamespace(
            zone=ZONE, cfg=self.cfg, agenda=lambda a, b: [], planned=self.geplant,
            scan=lambda a, b: self.gesucht.append((a, b)) or sorted((dict(p) for p in self.plaetze if a <= p["start"] < b), key=lambda p: p["start"]))
        A.wishes = lambda *args: [dict(w) for w in self.wuensche]
        A.reading = types.SimpleNamespace(analyse=lambda ctx: {
            "pregnancy": self.schwanger, "translation": "", "lang": "de", "appointment": "new", "hits": self.merkmale})
        A.wording = types.SimpleNamespace(
            FALLBACK=set(), draft_phrases=lambda lang: {"deadline": "{deadline}", "intro": "Guten Tag,"},
            salutation=lambda *args: "Guten Tag,", addressed=lambda text, *args: text)
        A.offered_before = lambda ctx: set()
        A.time = types.SimpleNamespace(time=JETZT.timestamp, monotonic=time.monotonic)

    def tearDown(self):
        A.dt = self.alt_dt
        for name, wert in self.alt.items():
            setattr(A, name, wert)

    def suche(self, vorgabe=None, tage=90):
        ctx = {"subject": "Termin", "original": "…", "sender": "Erika Beispiel <e@example.org>", "to": "Erika Beispiel <e@example.org>"}
        return A.search(ctx, tage, vorgabe)

    def wunsch(self, **werte):
        return dict(A.blank_wish("Absenderin"), kind="vorsorge", **werte)

    def labels(self, ergebnis):
        return [option["label"] for option in ergebnis["wishes"][0]["options"]]

    def test_doppeltermin_nur_zwei_plaetze_direkt_hintereinander(self):
        # J64: gleicher Kalender und Behandler, gleiche Terminart, der zweite beginnt, wo der erste endet.
        self.wuensche = [self.wunsch(extras=[{"what": "Brustultraschall", "quote": "inklusive Brustultraschall"}])]
        self.plaetze = [platz("termin:", 2026, 12, 1, 8, 0), platz("termin:", 2026, 12, 1, 8, 15), platz("termin:", 2026, 12, 1, 9, 0),
                        platz("stermin:", 2026, 12, 1, 10, 0, kalender="B"), platz("termin:", 2026, 12, 1, 10, 15)]
        self.assertEqual(len(self.suche()["wishes"][0]["options"]), 5)                 # ohne Einstellung: Einzelplätze
        self.cfg = dict(CFG, double_extras=["Ultraschall"])
        wunsch = self.suche()["wishes"][0]
        self.assertTrue(wunsch["double"])
        self.assertEqual([(o["id"], o["minutes"], o["double"]) for o in wunsch["options"]], [("termin:A" + str(stempel(2026, 12, 1, 8, 0)) + "+termin:A" + str(stempel(2026, 12, 1, 8, 15)), 30, True)])
        self.assertTrue(self.labels(self.suche())[0].startswith("Di 01.12.2026 08:00–08:30 · Doppeltermin"))
        # Die MFA schaltet ab (Schalter je Wunsch) oder an (Chat).
        ctx = {"subject": "Termin", "original": "…", "sender": "e@example.org", "to": "e@example.org"}
        self.assertFalse(A.search(ctx, 90, None, {"0": False})["wishes"][0]["double"])
        self.cfg = CFG
        self.assertTrue(A.search(ctx, 90, None, {"0": True})["wishes"][0]["double"])
        self.assertEqual(A.clean_override({"double": True}, CFG)["double"], True)
        self.assertTrue(A.DOUBLE_WORDS.search("bitte einen Doppeltermin bei Dr. Beispiel") and A.NO_DOUBLE.search("ohne Doppeltermin"))
        # Akuttermine nie doppelt.
        self.wuensche = [dict(self.wunsch(), kind="akut")]
        self.assertFalse(A.search(ctx, 90, None, {"0": True})["wishes"][0]["double"])

    def test_aerztin_des_frueheren_eingriffs_zuerst(self):
        # J108: kein Filter, aber ihre Plätze zuerst; die übrigen bleiben sichtbar.
        self.plaetze = [platz("termin:", 2026, 12, 1, 8, 0), platz("termin:", 2026, 12, 1, 8, 15), platz("stermin:", 2026, 12, 2, 10, 0, kalender="B")]
        self.wuensche = [self.wunsch()]
        self.assertEqual([o["doctor"] for o in self.suche()["wishes"][0]["options"]], ["Dr. Beispiel", "Dr. Beispiel", "Dr. Muster"])
        self.wuensche = [self.wunsch(prefer="Dr. Muster")]
        self.assertEqual([o["doctor"] for o in self.suche()["wishes"][0]["options"]], ["Dr. Muster", "Dr. Beispiel", "Dr. Beispiel"])

    def test_fristende_bindet_auch_die_ausweichtermine(self):
        # J109: über den letzten Tag einer Frist hinaus wird nie vorgeschlagen, auch nicht als Ausweichtermin.
        self.plaetze = [platz("termin:", 2026, 12, 1, 8, 0), platz("termin:", 2026, 12, 3, 8, 0)]
        self.wuensche = [self.wunsch(weekdays=[5], date_from="2026-12-01", date_to="2026-12-02", latest="2026-12-02")]
        self.assertEqual([o["date"] for o in self.suche()["wishes"][0]["options"]], ["2026-12-01"])
        self.wuensche = [self.wunsch(weekdays=[5], date_from="2026-12-01", date_to="2026-12-02")]
        self.assertEqual([o["date"] for o in self.suche()["wishes"][0]["options"]], ["2026-12-01", "2026-12-03"])   # ohne Frist wie bisher

    def test_wunschfenster_zuerst_dann_ausweichtermine(self):
        self.wuensche = [self.wunsch(weekdays=[1], **{"from": "08:30", "to": "10:00"})]
        self.plaetze = [platz("termin:", 2026, 11, 30, 9, 0), platz("termin:", 2026, 11, 30, 11, 0), platz("termin:", 2026, 12, 1, 9, 0)]
        wunsch = self.suche()["wishes"][0]
        self.assertEqual([o["time"] for o in wunsch["options"]], ["09:00"])
        self.assertFalse(wunsch["fallback"])
        self.plaetze = self.plaetze[1:]
        wunsch = self.suche()["wishes"][0]
        self.assertTrue(wunsch["fallback"])
        # Gleiche Tageszeit an einem anderen Tag steht vor dem Wunschtag zur falschen Zeit.
        self.assertEqual([o["day"] for o in wunsch["options"]], ["Di 01.12.", "Mo 30.11."])

    def test_mehrere_zeitfenster_und_ausnahmen(self):
        # J36: Mo ganztags ab 08:45, Di erst ab 13:30, Do 08:30–15:00; Do 03.12. gar nicht, Mo 07.12. erst ab 11:00.
        self.wuensche = [self.wunsch(weekdays=[1, 2, 4], windows=[{"weekdays": [1], "from": "08:45", "to": "18:00"}, {"weekdays": [2], "from": "13:30", "to": "18:00"},
                                                                  {"weekdays": [4], "from": "08:30", "to": "15:00"}],
                                     exceptions={"2026-12-03": None, "2026-12-07": ["11:00", ""]})]
        self.plaetze = [platz("termin:", 2026, 11, 30, 8, 30), platz("termin:", 2026, 11, 30, 9, 0), platz("termin:", 2026, 12, 1, 9, 0),
                        platz("termin:", 2026, 12, 1, 14, 0), platz("termin:", 2026, 12, 3, 9, 0), platz("termin:", 2026, 12, 7, 9, 0),
                        platz("termin:", 2026, 12, 7, 11, 15), platz("termin:", 2026, 12, 10, 15, 0), platz("termin:", 2026, 12, 10, 14, 30)]
        wunsch = self.suche()["wishes"][0]
        self.assertEqual([o["day"] + " " + o["time"] for o in wunsch["options"]], ["Mo 30.11. 09:00", "Di 01.12. 14:00", "Mo 07.12. 11:15", "Do 10.12. 14:30"])
        self.assertFalse(wunsch["fallback"])

    def test_bevorzugter_wochentag_steht_vorn_andere_tage_folgen(self):
        self.wuensche = [self.wunsch(weekdays=[4], weekdays_soft=True)]
        self.plaetze = [platz("termin:", 2026, 12, 1, 9, 0), platz("termin:", 2026, 12, 3, 9, 0), platz("termin:", 2026, 12, 4, 9, 0)]
        wunsch = self.suche()["wishes"][0]
        self.assertEqual([o["day"] for o in wunsch["options"]], ["Do 03.12.", "Di 01.12.", "Fr 04.12."])
        self.assertFalse(wunsch["fallback"])

    def test_arzt_richtet_sich_nach_dem_raster_nicht_nach_dem_kalender(self):
        self.wuensche = [self.wunsch(doctors=["Dr. Muster"])]
        self.plaetze = [platz("termin:", 2026, 12, 1, 9, 0), platz("stermin:", 2026, 12, 1, 9, 0)]
        wunsch = self.suche()["wishes"][0]
        self.assertEqual([(o["time"], o["doctor"]) for o in wunsch["options"]], [("09:00", "Dr. Muster")])

    def test_schwangerschaft_ohne_terminart_nur_auf_anweisung_der_mfa(self):
        # J4 mit J69: ohne Terminart für Schwangere keine eigenen Vorschläge; die MFA darf suchen lassen, nie vor SSW 6+1.
        self.schwanger = "reported"
        self.fakten = {"period": "2026-10-20", "period_quote": "letzte Periode ab 20.10.26"}
        self.wuensche = [self.wunsch()]
        self.plaetze = [platz("termin:", 2026, 12, 1, 9, 0), platz("termin:", 2026, 12, 2, 9, 0)]
        ergebnis = self.suche()
        self.assertEqual((ergebnis["wishes"][0]["kind"], ergebnis["wishes"][0]["options"]), ("manuell", []))
        self.assertIn("heute SSW 5+3", ergebnis["pregnancyInfo"])
        self.assertIn("keine Terminart für Schwangere eingestellt", ergebnis["pregnancyInfo"])
        wunsch = self.suche({"doctors": []})["wishes"][0]
        self.assertEqual([o["day"] for o in wunsch["options"]], ["Mi 02.12."])
        self.assertTrue(wunsch["hint"].startswith("Schwangerschaft – Zeitpunkt prüfen"))

    SCHW = dict(CFG, free_titles=CFG["free_titles"] + ["Schw:"],
                appointment_types=dict(CFG["appointment_types"], schwanger={"label": "Schwangerschaft", "free_titles": ["Schw:"], "pregnancy": True}))

    def test_schwangerschaft_im_raster_fuer_schwangere_ab_ssw_6_plus_1(self):
        # J69: letzte Periode 20.10.2026, heute 27.11.2026 = SSW 5+3; Fenster 6+1 (02.12.) bis 8+0 (15.12.).
        self.cfg, self.schwanger = self.SCHW, "reported"
        self.fakten = {"period": "2026-10-20", "period_quote": "letzte Periode ab 20.10.26"}
        self.wuensche = [dict(self.wunsch(), kind="manuell", pregnant=True)]
        self.plaetze = [platz("schw:", 2026, 12, 1, 9, 0), platz("schw:", 2026, 12, 2, 9, 0), platz("termin:", 2026, 12, 3, 9, 0),
                        platz("schw:", 2026, 12, 15, 9, 0), platz("schw:", 2026, 12, 16, 9, 0)]
        ergebnis = self.suche()
        wunsch = ergebnis["wishes"][0]
        self.assertEqual(wunsch["kind"], "schwanger")
        self.assertEqual([o["day"] for o in wunsch["options"]][:2], ["Mi 02.12.", "Di 15.12."])
        self.assertFalse(wunsch["fallback"])
        self.assertTrue(wunsch["hint"].startswith("Schwangerschaft – Zeitpunkt prüfen"))
        self.assertNotIn("Schwangerschaft", " ".join(o["label"] for o in wunsch["options"]))   # nie in der Liste für die Patientin
        for teil in ("heute SSW 5+3", "errechneter Termin 27.07.2027", "Termine ab 02.12.2026 (SSW 6+1) bis 15.12.2026 (SSW 8+0)", "„letzte Periode ab 20.10.26“"):
            self.assertIn(teil, ergebnis["pregnancyInfo"])
        self.assertFalse(wunsch["double"])
        # Feststellung der Schwangerschaft: Doppeltermin vorbelegt, abwählbar.
        self.fakten["confirm"] = "hatte heute meinen ersten positiven Test"
        self.plaetze.append(platz("schw:", 2026, 12, 2, 9, 15))
        self.assertTrue(self.suche()["wishes"][0]["double"])
        ctx = {"subject": "Termin", "original": "…", "sender": "e@example.org", "to": "e@example.org"}
        self.assertFalse(A.search(ctx, 90, None, {"0": False})["wishes"][0]["double"])

    def test_schwangerschaft_ohne_periode_nur_auf_anweisung_der_mfa(self):
        self.cfg, self.schwanger = self.SCHW, "uncertain"
        self.wuensche = [dict(self.wunsch(), kind="manuell", pregnant=True)]
        self.plaetze = [platz("schw:", 2026, 12, 1, 9, 0), platz("termin:", 2026, 12, 1, 10, 0)]
        ergebnis = self.suche()
        self.assertEqual((ergebnis["wishes"][0]["kind"], ergebnis["wishes"][0]["options"]), ("manuell", []))
        self.assertIn("letzte Periode nicht angegeben", ergebnis["pregnancyInfo"])
        # Die MFA lässt suchen: nur im Raster für Schwangere, auch „ohne Rücksicht auf die Terminart“.
        for vorgabe in ({"doctors": []}, {"kind": A.ALL}):
            wunsch = self.suche(vorgabe)["wishes"][0]
            self.assertEqual([(o["day"], o["time"]) for o in wunsch["options"]], [("Di 01.12.", "09:00")])
            self.assertIn("SSW unbekannt – frühestens SSW 6+1 prüfen", wunsch["hint"])

    def test_schwangerschaft_mfa_datum_vor_der_fruehesten_woche_wird_angehoben(self):
        self.cfg, self.schwanger = self.SCHW, "reported"
        self.fakten = {"period": "2026-10-20", "period_quote": "letzte Periode ab 20.10.26"}
        self.wuensche = [dict(self.wunsch(), kind="manuell", pregnant=True)]
        self.plaetze = [platz("schw:", 2026, 11, 30, 9, 0), platz("schw:", 2026, 12, 2, 9, 0), platz("schw:", 2027, 1, 20, 9, 0)]
        wunsch = self.suche({"date_from": "2026-11-28", "date_to": "2027-01-31"})["wishes"][0]
        self.assertEqual([o["day"] for o in wunsch["options"]], ["Mi 02.12.", "Mi 20.01."])
        self.assertIn("früheste Woche: ab 02.12.2026", wunsch["hint"])

    def test_schwangerschaft_zweiter_wunsch_einer_anderen_person_bleibt_manuell(self):
        self.cfg, self.schwanger = self.SCHW, "reported"
        self.fakten = {"period": "2026-10-20", "period_quote": "letzte Periode ab 20.10.26"}
        self.wuensche = [dict(self.wunsch(), kind="manuell", pregnant=True), dict(self.wunsch(), person="Tochter")]
        self.plaetze = [platz("schw:", 2026, 12, 2, 9, 0), platz("termin:", 2026, 12, 2, 10, 0)]
        wuensche = self.suche()["wishes"]
        self.assertEqual([(w["kind"], len(w["options"])) for w in wuensche], [("schwanger", 1), ("manuell", 0)])

    def test_schwangerschaft_im_chat_und_im_entwurf(self):
        self.cfg, self.schwanger = self.SCHW, "reported"
        self.fakten = {"period": "2026-10-20", "period_quote": "letzte Periode ab 20.10.26", "medical": "muss ich beim Sport etwas beachten?"}
        self.wuensche = [dict(self.wunsch(), kind="manuell", pregnant=True)]
        self.plaetze = [platz("schw:", 2026, 12, 2, 9, 0)]
        ctx = {"subject": "Termin", "original": "…", "sender": "e@example.org", "to": "e@example.org"}
        antwort = A.availability_answer(ctx, 90, {"doctors": []})
        self.assertTrue(antwort.startswith("Schwangerschaft · letzte Periode ab 20.10.2026"))
        self.assertRegex(antwort, r"Mi 02\.12\.2026 · [^\n]*09:00")
        regel = A.reply_rule(ctx, 90)
        self.assertIn("Beantworte sie nie", regel)
        self.assertIn(A.MEDICAL_DE, regel)
        self.assertIn("Nenne keine Schwangerschaftswoche", regel)
        # Ohne Terminart für Schwangere: Suche auf Anweisung, mit der Zeile zur Schwangerschaft.
        self.cfg = CFG
        self.plaetze = [platz("termin:", 2026, 12, 2, 9, 0)]
        antwort = A.availability_answer(ctx, 90, {"doctors": []})
        self.assertIn("keine Terminart für Schwangere eingestellt", antwort)
        self.assertRegex(antwort, r"Mi 02\.12\.2026 · [^\n]*09:00")

    def test_chat_zeigt_alle_plaetze_nach_der_suche_der_mfa(self):
        # J93: fragt die MFA, nennt John jeden gefundenen Platz, nach Tag, Behandler und Raster.
        self.wuensche = [self.wunsch()]
        self.plaetze = [platz("termin:", 2026, 12, 2, 9, 0), platz("termin:", 2026, 12, 2, 9, 15), platz("termin:", 2026, 12, 3, 10, 0),
                        platz("termin:", 2026, 12, 4, 8, 0), platz("termin:", 2026, 12, 7, 8, 0), platz("termin:", 2026, 12, 8, 8, 0), platz("termin:", 2026, 12, 9, 8, 0)]
        ctx = {"subject": "Termin", "original": "…", "sender": "e@example.org", "to": "e@example.org"}
        antwort = A.availability_answer(ctx, 90, {"doctors": []})
        self.assertIn("alle freien Plätze laut Nextcloud", antwort)
        self.assertRegex(antwort, r"Mi 02\.12\.2026 · [^\n]*: 09:00, 09:15")
        self.assertIn("Mi 09.12.2026", antwort)                                     # auch der siebte Platz, nicht nur fünf
        self.assertIn("Insgesamt 7 freie Plätze an 6 Tagen.", antwort)
        ohne = A.availability_answer(ctx, 90)                                        # ohne Suche der MFA: die kurze Auswahl
        self.assertIn("nächste passende Termine", ohne)
        self.assertNotIn("Mi 09.12.2026", ohne)
        zeilen = A.all_slots([{"start": 1, "date": "2027-01-05", "label": "Di 05.01.2027 12:15 · x", "doctor": "Dr. Muster", "raster": "sInternet:", "time": "12:15"},
                              {"start": 2, "date": "2027-01-05", "label": "Di 05.01.2027 12:30 · x", "doctor": "Dr. Muster", "raster": "sInternet:", "time": "12:30"},
                              {"start": 3, "date": "2027-01-05", "label": "Di 05.01.2027 13:00 · x", "doctor": "Dr. Muster", "raster": "sakut:", "time": "13:00"}])
        self.assertEqual(zeilen, "Di 05.01.2027 · Dr. Muster sInternet: 12:15, 12:30 · Dr. Muster sakut: 13:00")

    def test_infolink_nur_bei_schwangerschaft_und_frage(self):
        # J70: Link aus den Einstellungen statt des allgemeinen Satzes, nur bei Schwangerschaft.
        link = "https://www.example.org/schwangerschaft/"
        self.cfg, self.schwanger = dict(self.SCHW, pregnancy_info_url=link), "reported"
        self.fakten = {"period": "2026-10-20", "period_quote": "letzte Periode ab 20.10.26", "medical": "muss ich beim Sport etwas beachten?"}
        self.wuensche = [dict(self.wunsch(), kind="manuell", pregnant=True)]
        self.plaetze = [platz("schw:", 2026, 12, 2, 9, 0)]
        satz = self.suche()["draftPhrases"]["medical"]
        self.assertEqual(satz, A.INFO_DE.format(link=link))
        self.assertEqual(A.medical_sentence(dict(self.cfg, pregnancy_info_text="Siehe {link} – danke."), "de", True), "Siehe " + link + " – danke.")
        self.assertIn(link, A.medical_sentence(self.cfg, "en", True))
        # Ohne Schwangerschaft oder ohne Link: der allgemeine Satz.
        self.assertEqual(A.medical_sentence(self.cfg, "de", False), A.MEDICAL_DE)
        self.assertEqual(A.medical_sentence(dict(self.cfg, pregnancy_info_url="http://unsicher.example.org"), "de", True), A.MEDICAL_DE)
        self.schwanger = "none"
        self.wuensche = [self.wunsch()]
        self.plaetze = [platz("termin:", 2026, 12, 2, 9, 0)]
        self.assertEqual(self.suche()["draftPhrases"]["medical"], A.MEDICAL_DE)

    def test_gleiche_suche_innerhalb_einer_minute_einmal(self):
        # J73: Chat, Terminliste und Antwortvorschlag fragen nacheinander dieselbe Suche; der Kalender wird einmal gelesen.
        self.wuensche = [self.wunsch()]
        self.plaetze = [platz("termin:", 2026, 12, 1, 9, 0)]
        ctx = {"subject": "Termin", "original": "…", "sender": "e@example.org", "to": "e@example.org", "source": "1-1"}
        A._searches.clear()
        erste = MERKENDE_SUCHE(ctx, 90, {"doctors": []})
        zweite = MERKENDE_SUCHE(ctx, 90, {"doctors": []})
        self.assertEqual(len(self.gesucht), 1)
        self.assertEqual(erste, zweite)
        zweite["wishes"].clear()                                    # eine Kopie, das Gemerkte bleibt unverändert
        self.assertEqual(len(MERKENDE_SUCHE(ctx, 90, {"doctors": []})["wishes"]), 1)
        MERKENDE_SUCHE(ctx, 90, {"doctors": ["Dr. Beispiel"]})       # andere Vorgabe: neu gesucht
        MERKENDE_SUCHE(ctx, 90, {"doctors": []}, fresh=True)        # beim Senden immer frisch
        self.assertEqual(len(self.gesucht), 3)
        A._searches.clear()

    def test_rueckruf_nummer_neben_einer_periodenangabe(self):
        # Anlass 2026-12-01: „02.11.26-08.11.26“ galt als zweite Nummer, die Nummer der Signatur ging verloren.
        self.assertEqual(A.phones_in("Periode vom 02.11.26-08.11.26.\nTelefonnummer: 0173 1234567"), ["0173 1234567"])
        self.assertEqual(A.phones_in("am 3.12. um 9 Uhr, Tel. 030 23125 117"), ["030 23125 117"])

    def test_rueckruf_und_medizinische_frage(self):
        self.cfg = dict(CFG, medical_reply="Fragen beantwortet die Ärztin persönlich.")
        self.fakten = {"callback": "Gerne könnt ihr mich auch kurz zurückrufen!", "medical": "muss ich beim Sport etwas beachten?"}
        self.wuensche = [self.wunsch()]
        self.plaetze = [platz("termin:", 2026, 12, 1, 9, 0)]
        ctx = {"subject": "Termin", "original": "Bitte zurückrufen: 0151 2345678", "sender": "e@example.org", "to": "e@example.org"}
        ergebnis = A.search(ctx, 90, None)
        self.assertEqual(ergebnis["callback"], {"quote": "Gerne könnt ihr mich auch kurz zurückrufen!", "phone": "0151 2345678", "source": "aus der Mail"})
        self.assertEqual(ergebnis["draftPhrases"]["medical"], "Fragen beantwortet die Ärztin persönlich.")
        self.assertEqual(ergebnis["draftPhrases"]["contact"], "")   # J71: die Nummer steht in der Mail
        self.assertEqual(ergebnis["medical"], "muss ich beim Sport etwas beachten?")

    def test_suche_der_mfa_ersetzt_den_wunsch_aus_der_mail(self):
        self.wuensche = [dict(self.wunsch(weekdays=[4]), kind="manuell", action="verschieben")]
        self.plaetze = [platz("termin:", 2026, 12, 1, 9, 0), platz("termin:", 2026, 12, 3, 9, 0), platz("stermin:", 2026, 12, 2, 9, 0)]
        self.assertEqual(self.suche()["wishes"][0]["options"], [])
        wunsch = self.suche({"doctors": ["Dr. Beispiel"]})["wishes"][0]
        self.assertEqual([o["day"] for o in wunsch["options"]], ["Di 01.12.", "Do 03.12."])
        self.assertTrue(wunsch["hint"].startswith("Vorgabe der MFA"))

    def test_zeitraum_der_mfa_gilt_auch_jenseits_des_suchzeitraums(self):
        self.plaetze = [platz("termin:", 2027, 2, 4, 8, 0), platz("termin:", 2027, 2, 4, 8, 15), platz("termin:", 2027, 2, 5, 8, 0)]
        wunsch = self.suche({"date_from": "2027-02-04", "date_to": "2027-02-04"}, tage=30)["wishes"][0]
        self.assertEqual([o["time"] for o in wunsch["options"]], ["08:00", "08:15"])

    # --- J61: Suchgrenze und noch nicht geplante Zeiträume

    def test_wunsch_hinter_der_suchgrenze_ist_nicht_durchsucht_und_keine_nachrueckliste(self):
        self.cfg = dict(CFG, max_days_mfa=60)
        self.wuensche = [self.wunsch(date_from="2027-05-21", date_to="2027-06-10", doctors=["Dr. Beispiel"])]
        self.plaetze = [platz("termin:", 2026, 12, 1, 9, 0)]
        wunsch = self.suche(tage=60)["wishes"][0]
        self.assertEqual(wunsch["options"], [])
        self.assertEqual(wunsch["coverage"]["state"], "beyond")
        self.assertIn("nach der Suchgrenze (Suchzeitraum 60 Tage, gesucht bis 25.01.2027)", wunsch["coverage"]["text"])  # J77: genau 60 Tage
        self.assertFalse(wunsch["waitlist"]["offer"])
        self.assertIn("nicht durchsucht", wunsch["waitlist"]["why"])
        self.assertIn("Wunschzeitraum nicht durchsucht", A.availability_answer({"subject": "Termin", "original": "…", "sender": "e@example.org", "to": "e@example.org"}, 60))

    def test_suche_beginnt_am_wunschzeitraum_auch_hinter_drei_monaten(self):
        # Vorher begann die Suche heute und endete nach drei Monaten, vor dem Wunschzeitraum.
        self.wuensche = [self.wunsch(date_from="2027-05-21", date_to="2027-06-10")]
        self.plaetze = [platz("termin:", 2026, 12, 1, 9, 0), platz("termin:", 2027, 5, 25, 8, 0)]
        wunsch = self.suche(tage=60)["wishes"][0]
        self.assertEqual([o["date"] for o in wunsch["options"]], ["2027-05-25"])
        self.assertEqual(wunsch["coverage"], {})
        self.assertEqual(min(a for a, b in self.gesucht), stempel(2027, 5, 21, 0, 0))
        # Nur „ab …“: gesucht wird ab dem Tag über die übliche Zahl von Tagen.
        self.gesucht.clear()
        self.wuensche = [self.wunsch(date_from="2027-05-21")]
        self.assertEqual([o["date"] for o in self.suche(tage=60)["wishes"][0]["options"]], ["2027-05-25"])
        self.assertEqual(self.gesucht[0][1], stempel(2027, 7, 20, 0, 0))

    def test_wunsch_teilweise_hinter_der_grenze(self):
        self.cfg = dict(CFG, max_days_mfa=60)
        self.wuensche = [self.wunsch(date_from="2027-01-20", date_to="2027-02-10")]
        self.plaetze = []
        wunsch = self.suche(tage=60)["wishes"][0]
        self.assertEqual(wunsch["coverage"]["state"], "partial")
        self.assertIn("nur bis 26.01.2027 durchsucht", wunsch["coverage"]["text"])
        self.assertEqual((wunsch["waitlist"]["offer"], wunsch["waitlist"]["highlight"]), (True, False))

    def test_noch_keine_sprechzeiten_angelegt_ist_kein_fall_fuer_die_nachrueckliste(self):
        self.wuensche = [self.wunsch(date_from="2027-03-01", date_to="2027-03-10", doctors=["Dr. Beispiel"])]
        # Im Zeitraum nur Plätze von Dr. Muster: für Dr. Beispiel nichts angelegt.
        self.geplant = {("2027-03-02", "stermin:", "B"), ("2027-02-26", "termin:", "A")}
        wunsch = self.suche()["wishes"][0]
        self.assertEqual(wunsch["coverage"]["state"], "empty")
        self.assertEqual(wunsch["coverage"]["text"], "Im Wunschzeitraum sind noch keine Sprechzeiten angelegt für Dr. Beispiel")
        self.assertFalse(wunsch["waitlist"]["offer"])
        # Angelegt, aber belegt: dann ist die Nachrückliste das Richtige.
        self.geplant.add(("2027-03-05", "termin:", "A"))
        wunsch = self.suche()["wishes"][0]
        self.assertEqual(wunsch["coverage"], {})
        self.assertEqual(wunsch["waitlist"]["why"], "im Wunschzeitraum nichts frei")

    def test_dringend_waehlt_die_akutplaetze_mit_eigener_frist(self):
        self.merkmale = [{"id": "urgent", "state": "reported", "label": "Dringend", "evidence": "starke Schmerzen"}]
        self.wuensche = []
        self.plaetze = [platz("akut:", 2026, 11, 27, 10, 30), platz("akut:", 2026, 11, 27, 13, 0), platz("termin:", 2026, 11, 30, 9, 0), platz("akut:", 2026, 11, 30, 13, 0)]
        ergebnis = self.suche()
        wunsch = ergebnis["wishes"][0]
        self.assertEqual(wunsch["label"], "Akuttermin")
        # Der Platz um 10:30 beginnt vor dem Ende der Bestätigungsfrist von drei Stunden.
        self.assertEqual([(o["day"], o["time"]) for o in wunsch["options"]], [("Fr 27.11.", "13:00"), ("Mo 30.11.", "13:00")])
        self.assertEqual(ergebnis["deadline"], stempel(2026, 11, 27, 12, 0))

    def test_frist_je_platz_bei_suche_ueber_alle_raster(self):
        # J102: bei einer Suche über alle Raster gilt die Frist der Terminart des Platzes, nicht die kürzeste.
        jetzt = stempel(2026, 12, 1, 10, 0)
        alle = A.ALL
        self.assertEqual(A.slot_hold(CFG, alle, "Termin:"), 24)
        self.assertEqual(A.slot_hold(CFG, alle, "Akut:"), 3)
        self.assertEqual(A.slot_hold(CFG, alle, "Sonder:"), 3)                       # Raster ohne Terminart: kürzeste Frist
        self.assertEqual(A.slot_hold(CFG, "akut", "Termin:"), 3)                     # Suche nach einer Terminart: deren Frist
        self.assertEqual(A.slot_deadline(CFG, alle, "Termin:", stempel(2027, 1, 19, 10, 15), jetzt), stempel(2026, 12, 2, 10, 0))
        self.assertEqual(A.slot_deadline(CFG, alle, "Akut:", stempel(2027, 1, 19, 10, 15), jetzt), stempel(2026, 12, 1, 13, 0))
        # Ein Platz, der vor Ablauf seiner eigenen Frist beginnt, behält die kürzeste Frist vor Beginn.
        self.assertEqual(A.slot_deadline(CFG, alle, "Termin:", stempel(2026, 12, 2, 8, 0), jetzt), stempel(2026, 12, 2, 5, 0))
        self.assertEqual(A.slot_deadline(CFG, alle, "Termin:", stempel(2026, 12, 1, 14, 0), jetzt), stempel(2026, 12, 1, 13, 0))

    def test_farbe_aus_dem_kalender_und_akutfarbe(self):
        self.merkmale = [{"id": "urgent", "state": "reported", "label": "Dringend", "evidence": "starke Schmerzen"}]
        self.plaetze = [dict(platz("akut:", 2026, 11, 30, 13, 0), color="#cc0000"), dict(platz("termin:", 2026, 11, 30, 9, 0), color="green")]
        ergebnis = self.suche()
        self.assertEqual((ergebnis["urgent"], ergebnis["urgentColor"]), (True, "#cc0000"))
        self.assertEqual([o["color"] for o in ergebnis["wishes"][0]["options"]], ["#cc0000"])
        self.assertEqual((C.tint("#1a2B3c"), C.tint("red"), C.tint("red;background:url(x)"), C.tint("<b>")), ("#1a2B3c", "red", "", ""))

    # --- Bisherigen Termin finden

    def alter_termin(self, eintraege, **wunsch):
        zeilen = [dict(start=stempel(*teile), end=stempel(*teile) + 900, title=titel, calendar="A", raster=True, free=titel.endswith(":"), path="termine_a", href=f"/{nr}.ics")
                  for nr, (titel, teile) in enumerate(eintraege)]
        abfragen = []
        dav = types.SimpleNamespace(zone=ZONE, agenda=lambda a, b: abfragen.append((a, b)) or [dict(z) for z in zeilen if a <= z["start"] < b])
        A._old.clear()
        gefunden = A.find_old(dav, dict(A.blank_wish("Absenderin"), action="verschieben", **wunsch), "Erika Beispiel <e@example.org>")
        return [(z["title"], z["sure"]) for z in gefunden], abfragen

    def test_alter_termin_ohne_datum_wird_ueber_sechs_monate_gesucht(self):
        gefunden, abfragen = self.alter_termin([("Termin: Erika Beispiel", (2027, 3, 9, 10, 0)), ("Termin: Max Muster", (2026, 12, 1, 9, 0)), ("Termin:", (2026, 12, 1, 9, 15))])
        self.assertEqual(gefunden, [("Termin: Erika Beispiel", True)])
        self.assertEqual(len(abfragen), 3)
        self.assertGreaterEqual(abfragen[-1][1] - abfragen[0][0], 180 * 86400)

    def test_name_aus_gruss_und_unterschrift(self):
        # J83: Der Name steht nach dem Gruß; der Absender hat keinen Anzeigenamen.
        mail = "Guten Morgen, ich würde gern meinen Termin am 10.12. verschieben.\n\nMit freundlichen Grüßen\n\nErika Beispiel\n\n> Am 1.12. schrieb Praxis:\n> Max Muster"
        self.assertEqual(A.signature_name(mail), "Erika Beispiel")
        self.assertEqual(A.signature_name("Danke!\nLiebe Grüße, Anna-Lena von Beispiel"), "Anna-Lena von Beispiel")
        self.assertEqual(A.signature_name("Liebe Grüße und ein schönen Tag!"), "")
        self.assertEqual(A.signature_name("Viele Grüße\nIhr Praxisteam"), "")
        # J107: auch die Signatur nach „-- “ zählt.
        self.assertEqual(A.signature_name("Termin bitte.\n\n-- \nErika Beispiel\nTel. 030 1234567"), "Erika Beispiel")
        self.assertEqual(A.signed_name("Erika Beispiel", "Termin bitte.\n-- \nErika Beispiel"), "Erika Beispiel")
        self.assertEqual(A.request_name({"person": "Absenderin", "signed": "Erika Beispiel"}), "Erika Beispiel")
        self.assertEqual(A.request_name({"person": "Tochter", "signed": "Erika Beispiel"}), "")       # Termin für eine andere Person
        # Was das Modell als Namen liest, zählt nur, wenn es im eigenen Text steht (nicht im Zitat, nicht erfunden).
        self.assertEqual(A.signed_name("Erika Beispiel", mail), "Erika Beispiel")
        self.assertEqual(A.signed_name("Max Muster", mail), "")
        self.assertEqual(A.signed_name("Erika", mail), "")
        # Gesucht wird mit dem Namen; Titel wie „Typ: Name, Vorname“ oder „Typ: Vorname Name“.
        zeilen = [dict(start=stempel(2026, 12, 10, 9, 0), end=stempel(2026, 12, 10, 9, 15), title="Vorsorge: Beispiel, Erika", calendar="A", raster=True, free=False, path="termine_a", href="/1.ics"),
                  dict(start=stempel(2026, 12, 10, 9, 15), end=stempel(2026, 12, 10, 9, 30), title="Vorsorge: Max Muster", calendar="A", raster=True, free=False, path="termine_a", href="/2.ics")]
        dav = types.SimpleNamespace(zone=ZONE, agenda=lambda a, b: [dict(z) for z in zeilen if a <= z["start"] < b])
        A._old.clear()
        wunsch = dict(A.blank_wish("Absenderin"), action="verschieben", old_date="2026-12-10", signed="Erika Beispiel")
        self.assertEqual([(z["title"], z["sure"]) for z in A.find_old(dav, wunsch, "e@example.org")], [("Vorsorge: Beispiel, Erika", True)])
        # Für die Tochter zählt nur der Nachname der Unterschrift: ein Hinweis, nie vorgewählt.
        self.assertEqual(A.name_parts(dict(wunsch, person="Tochter"), "e@example.org"), ["beispiel", "tochter"])

    def test_j137_name_im_kalender_nachname_vorname(self):
        faelle = {"Erika Beispiel": "Beispiel, Erika", "Beispiel, Erika": "Beispiel, Erika", "Beispiel,Erika": "Beispiel, Erika",
                  "Dr. Erika von Beispiel": "von Beispiel, Erika", "Erika Maria van der Muster": "van der Muster, Erika Maria",
                  "Prof. Dr. med. Max Muster": "Muster, Max", "Beispiel": "Beispiel", "von Beispiel": "von Beispiel",
                  "erika@example.org": "erika@example.org", "": ""}
        for eingabe, erwartet in faelle.items():
            self.assertEqual(C.calendar_name(eingabe), erwartet, eingabe)
        self.assertEqual(C.vp_split("Erika von Beispiel"), ("von Beispiel", "Erika"))
        # die Suche findet jede Reihenfolge, auch mit Namensvorsatz und Komma
        eintraege = [("Termin: Erika Beispiel", (2026, 12, 9, 10, 0)), ("Termin: Beispiel, Erika", (2026, 12, 10, 10, 0)),
                     ("Termin: von Beispiel, Erika", (2026, 12, 11, 10, 0))]
        for tag in ("2026-12-09", "2026-12-10", "2026-12-11"):
            self.assertEqual([sicher for _, sicher in self.alter_termin(eintraege, old_date=tag)[0]], [True], tag)

    def test_j137_name_aus_dem_spiegel_nur_fuer_die_absenderin(self):
        import stamm
        alt = stamm.sure_person
        self.addCleanup(setattr, stamm, "sure_person", alt)
        stamm.sure_person = lambda sender, text="": {"names": ["Erika", "Beispiel"], "prefix": "von", "phone": False}
        ctx = {"sender": "Erika <e@example.org>", "original": "Hallo"}
        self.assertEqual(A.file_calendar_name(ctx, A.blank_wish("Absenderin")), "von Beispiel, Erika")
        self.assertEqual(A.file_calendar_name(ctx, A.blank_wish("Tochter")), "")             # Termin für eine andere Person
        stamm.sure_person = lambda sender, text="": {}                                            # nicht sicher
        self.assertEqual(A.file_calendar_name(ctx, A.blank_wish("Absenderin")), "")
        stamm.sure_person = lambda sender, text="": {"names": ["Erika", "Beispiel"], "phone": False}   # ohne Vorsatz-Spalte
        self.assertEqual(A.file_calendar_name(ctx, A.blank_wish("Absenderin")), "Beispiel, Erika")
        def kaputt(sender, text=""): raise OSError("aus")
        stamm.sure_person = kaputt
        self.assertEqual(A.file_calendar_name(ctx, A.blank_wish("Absenderin")), "")

    def test_alter_termin_mehrere_treffer_keiner_vorgewaehlt(self):
        gefunden, _ = self.alter_termin([("Termin: Erika Beispiel", (2026, 12, 9, 10, 0)), ("Termin: Beispiel, Erika", (2027, 1, 12, 8, 0))])
        self.assertEqual(gefunden, [("Termin: Erika Beispiel", False), ("Termin: Beispiel, Erika", False)])

    def test_alter_termin_nur_nachname_ist_nur_ein_hinweis(self):
        gefunden, _ = self.alter_termin([("Termin: Frau Beispiel", (2026, 12, 9, 10, 0)), ("Termin: Beispielmann", (2026, 12, 10, 10, 0))])
        self.assertEqual(gefunden, [("Termin: Frau Beispiel", False)])

    def test_alter_termin_mit_datum_und_falschem_tag_sucht_weiter(self):
        eintraege = [("Termin: Erika Beispiel", (2026, 12, 9, 10, 0)), ("Termin: Max Muster", (2026, 12, 8, 10, 0))]
        self.assertEqual(self.alter_termin(eintraege, old_date="2026-12-09")[0], [("Termin: Erika Beispiel", True)])
        self.assertEqual(self.alter_termin(eintraege, old_date="2026-12-08")[0], [("Termin: Erika Beispiel", True)])
        self.assertEqual(self.alter_termin(eintraege[1:], old_date="2026-12-08", old_time="10:00")[0], [("Termin: Max Muster", False)])

    def test_suche_der_mfa_ohne_ruecksicht_auf_art_zeigt_jedes_freie_raster(self):
        # J46: dringend erkannt, die MFA will aber alle freien Plätze morgen, auch Raster, die keiner Terminart gehören.
        self.merkmale = [{"id": "urgent", "state": "reported", "label": "Dringend", "evidence": "erfundene Beschwerden"}]
        self.plaetze = [platz("akut:", 2026, 11, 28, 13, 15), platz("termin:", 2026, 11, 28, 10, 0), platz("skv:", 2026, 11, 28, 11, 15),
                        platz("termin:", 2026, 11, 30, 9, 0)]
        zeilen = [dict(start=p["start"], end=p["end"], title={"skv:": "sKV:"}.get(p["title"], p["title"]), calendar="A", raster=True, free=True,
                       path="termine_a", href="/x.ics") for p in self.plaetze]
        A.client = lambda: types.SimpleNamespace(
            zone=ZONE, cfg=CFG, agenda=lambda a, b: [dict(z) for z in zeilen if a <= z["start"] < b],
            scan=lambda a, b: sorted((dict(p) for p in self.plaetze if a <= p["start"] < b), key=lambda p: p["start"]))
        vorgabe = {"kind": "alle", "date_from": "2026-11-28", "date_to": "2026-11-28"}
        wunsch = self.suche(vorgabe)["wishes"][0]
        self.assertEqual(wunsch["label"], "Alle freien Plätze")
        self.assertEqual([o["time"] for o in wunsch["options"]], ["10:00", "11:15", "13:15"])
        self.assertTrue(wunsch["options"][1]["label"].endswith("· sKV:"))
        self.assertIn("alle Raster", wunsch["hint"])
        # Nur was die MFA nennt, wird gefiltert: „morgen“ allein heißt jedes freie Raster an diesem Tag.
        self.assertEqual([o["time"] for o in self.suche({"date_from": "2026-11-28", "date_to": "2026-11-28"})["wishes"][0]["options"]], ["10:00", "11:15", "13:15"])
        # Nennt sie eine Terminart, gilt genau diese.
        self.assertEqual([o["time"] for o in self.suche({"kind": "akut", "date_from": "2026-11-28", "date_to": "2026-11-28"})["wishes"][0]["options"]], ["13:15"])

    def test_worte_fuer_alle_arten_und_alle_aerzte(self):
        for satz in ("finde alle freien Termine morgen ohne rücksicht auf arzt oder art", "egal welche Terminart", "alle Raster morgen"):
            self.assertTrue(A.ALL_KINDS.search(satz), satz)
        self.assertTrue(A.ALL_DOCTORS.search("ohne rücksicht auf arzt oder art"))
        self.assertFalse(A.ALL_KINDS.search("Vorsorge morgen bei Dr. Muster"))
        # Diese Bitten der MFA starten die Kalendersuche, nicht eine Besprechung der Mail.
        for satz in ("find alle termine.", "finde Termine morgen", "alle Termine morgen", "welche Termine sind frei?", "Liste die Termine am Freitag"):
            self.assertTrue(A.asks_for_slots(satz), satz)
        for satz in ("Fasse die Mail zusammen", "Termin bestätigen und freundlich antworten"):
            self.assertFalse(A.asks_for_slots(satz), satz)

    def test_ungueltige_vorgaben_werden_verworfen(self):
        sauber = A.clean_override({"doctors": ["Dr. Beispiel", "Dr. Niemand"], "weekdays": [1, 9, True], "from": "25:00", "to": "10:00",
                                   "date_from": "2027-13-01", "date_to": "2027-01-31", "kind": "gibt-es-nicht"}, CFG)
        self.assertEqual(sauber["doctors"], ["Dr. Beispiel"])
        self.assertEqual(sauber["weekdays"], [1])
        self.assertEqual((sauber["from"], sauber["date_from"], sauber["kind"]), ("", "", ""))


class Kalender(unittest.TestCase):
    """Schreibzugriffe auf Kalendereinträge, mit einem Stellvertreter für die Bibliothek icalendar."""

    def setUp(self):
        self.dav = C.DAV(CFG, "geheim")
        self.ablage = {}
        self.url = self.dav.collection("termine_a") + "a.ics"
        self.href = "/remote.php/dav/calendars/praxis/termine_a/a.ics"

        def anfrage(methode, url, body=None, headers=None):
            if methode == "GET":
                return self.ablage[url], {"ETag": '"1"'}
            self.ablage[url] = body
            return b"", {}
        self.dav.request = anfrage

    def eintrag(self, *zeilen):
        self.ablage[self.url] = ("BEGIN:VEVENT\r\n" + "\r\n".join(zeilen) + "\r\nEND:VEVENT").encode()

    def gelesen(self):
        return [(e.get("SUMMARY"), e.get("DESCRIPTION")) for e in C.Calendar.from_ical(self.ablage[self.url]).walk("VEVENT")]

    def test_telefon_nachtragen_im_kalender(self):
        start = C.instant(dt.datetime(2027, 2, 4, 10, 15), self.dav.zone)
        termin = {"cal": "termine_a", "href": self.href, "start": start, "end": start + 900, "title": "termin:"}
        self.eintrag("UID:t1", "DTSTART:20270204T101500", "DTEND:20270204T103000", "SUMMARY:Termin: Erika Beispiel",
                     "DESCRIPTION:Notiz der Praxis\\nTelefon: bitte nachreichen\\nSMS-Erinnerung: offen")
        self.assertEqual(self.dav.set_contact(termin, "Erika Beispiel", "030 1234567", "festnetz"), "ok")
        self.assertEqual(self.gelesen()[0][1], "Notiz der Praxis\nTelefon: 030 1234567\nSMS-Erinnerung: offen – Festnetznummer, keine SMS möglich")
        self.assertEqual(self.dav.set_contact(termin, "Erika Beispiel", "0151 2345 6789", "ja"), "other")   # nie überschreiben
        self.assertEqual(self.dav.set_contact(termin, "Erika Beispiel", "", "nein"), "ok")
        self.assertTrue(self.gelesen()[0][1].endswith("SMS-Erinnerung: nein"))
        self.assertEqual(self.dav.set_contact(termin, "Max Muster", "0151 2345 6789", "ja"), "changed")

    def test_buchung_schreibt_die_mailadresse_in_den_termin(self):
        # J72: Rasterkalender bekommen „E-Mail:“; bei der Absage geht die Zeile mit Telefon und SMS.
        start = C.instant(dt.datetime(2027, 2, 4, 10, 15), self.dav.zone)
        slot = {"cal": "termine_a", "href": self.href, "start": start, "end": start + 900, "title": "termin:", "uid": "t9", "rid": None, "etag": '"1"'}
        self.eintrag("UID:t9", "DTSTART:20270204T101500", "DTEND:20270204T103000", "SUMMARY:Termin:", "DESCRIPTION:Notiz der Praxis")
        stand = self.dav.change(slot, "C0DE000009", "hold", name="Erika Beispiel", until="02.02. 09:00", email="erika@example.org")
        # J79: ein zweites Angebot auf denselben Platz sagt, welcher Platz und warum.
        with self.assertRaises(ValueError) as fehler:
            self.dav.change(slot, "C0DE000010", "hold", name="Max Muster", until="02.02. 09:00")
        self.assertEqual(str(fehler.exception), "Termin 04.02.2027 10:15 ist schon für ein anderes Angebot von John reserviert (Code C0DE000009). Bitte einen anderen Platz wählen.")
        self.dav.change(slot, "C0DE000009", "book", name="Erika Beispiel", phone="0151 000000", sms="ja", expected=stand, email="erika@example.org")
        self.assertEqual(self.gelesen(), [("Termin: Beispiel, Erika", "Notiz der Praxis\nTelefon: 0151 000000\nSMS-Erinnerung: ja\nE-Mail: erika@example.org")])
        self.assertTrue(self.dav.cancel_entry(slot, "Erika Beispiel"))
        self.assertEqual(self.gelesen(), [("Termin:", "Notiz der Praxis")])

    def test_feiertage(self):
        self.assertIn(dt.date(2027, 1, 1), C.holidays(2027))
        self.assertIn(dt.date(2027, 3, 26), C.holidays(2027))  # Karfreitag
        self.assertIn(dt.date(2027, 3, 29), C.holidays(2027))  # Ostermontag
        self.assertIn(dt.date(2026, 12, 24), C.holidays(2026, ("12-24",)))
        self.assertNotIn(dt.date(2026, 12, 24), C.holidays(2026))

    def test_absage_im_titel_setzt_den_eintrag_auf_sein_raster_zurueck(self):
        self.eintrag("SUMMARY:sTermin: Erika Beispiel Absage", "DESCRIPTION:Notiz der Praxis\\nTelefon: 030 23125 117\\nSMS-Erinnerung: nein")
        self.assertEqual([e["raster"] for e in self.dav.reset_cancelled("termine_a", self.href)], ["sTermin:"])
        self.assertEqual(self.gelesen(), [("sTermin:", "Notiz der Praxis")])

    def test_absage_ohne_leerzeichen_nach_dem_raster(self):
        self.eintrag("SUMMARY:Termin:Erika Beispiel abgesagt")
        self.dav.reset_cancelled("termine_a", self.href)
        self.assertEqual(self.gelesen(), [("Termin:", None)])

    def test_serie_und_eintrag_ohne_markierung_bleiben_unberuehrt(self):
        self.eintrag("SUMMARY:Termin: Absage", "RRULE:FREQ=WEEKLY")
        self.assertEqual(self.dav.reset_cancelled("termine_a", self.href), [])
        self.eintrag("SUMMARY:Termin: Erika Beispiel")
        self.assertEqual(self.dav.reset_cancelled("termine_a", self.href), [])
        self.assertEqual(self.gelesen(), [("Termin: Erika Beispiel", None)])

    def test_absage_der_patientin_nur_wenn_der_eintrag_wie_gebucht_aussieht(self):
        start = C.instant(dt.datetime(2027, 2, 4, 10, 15), self.dav.zone)
        slot = {"cal": "termine_a", "href": self.href, "start": start, "end": start + 900, "title": "termin:"}
        self.eintrag("SUMMARY:Termin: Erika Beispiel", "DTSTART:20270204T101500", "DTEND:20270204T103000",
                     "DESCRIPTION:Telefon: 030 000000\\nSMS-Erinnerung: ja\\nNotiz der Praxis")
        self.assertFalse(self.dav.cancel_entry(slot, "Max Muster"))
        self.assertTrue(self.dav.cancel_entry(slot, "Erika Beispiel"))
        self.assertEqual(self.gelesen(), [("Termin:", "Notiz der Praxis")])
        self.assertFalse(self.dav.cancel_entry(slot, "Erika Beispiel"))

    def test_alter_termin_wird_nur_unveraendert_freigegeben(self):
        start = C.instant(dt.datetime(2027, 2, 4, 10, 15), self.dav.zone)
        verweis = {"cal": "termine_a", "href": self.href, "start": start, "title": "Termin: Erika Beispiel"}
        self.eintrag("SUMMARY:Termin: Erika Beispiel", "DTSTART:20270204T101500", "DTEND:20270204T103000")
        self.assertTrue(self.dav.free_entry(verweis))
        self.assertEqual(self.gelesen()[0][0], "Termin:")
        self.eintrag("SUMMARY:Termin: Andere Person", "DTSTART:20270204T101500", "DTEND:20270204T103000")
        self.assertFalse(self.dav.free_entry(verweis))
        self.assertEqual(self.gelesen()[0][0], "Termin: Andere Person")


    # --- J63: Verspätung markieren, nie absagen

    def test_verspaetung_markiert_mit_farbe_und_zeile_und_geht_beim_freigeben_mit(self):
        start = C.instant(dt.datetime(2027, 2, 4, 10, 15), self.dav.zone)
        verweis = {"cal": "termine_a", "href": self.href, "start": start, "title": "Termin: Erika Beispiel"}
        self.eintrag("SUMMARY:Termin: Erika Beispiel", "DTSTART:20270204T101500", "DTEND:20270204T103000", "COLOR:green", "DESCRIPTION:Notiz der Praxis")
        self.assertTrue(self.dav.mark_late(verweis, "Verspätung gemeldet per Mail um 10:05 – Termin bleibt"))
        self.assertEqual({k: v for k, v in self.eigenschaften().items() if k != "frei"},
                         {"SUMMARY": "Termin: Erika Beispiel", "DESCRIPTION": "Notiz der Praxis\nVerspätung gemeldet per Mail um 10:05 – Termin bleibt",
                          "COLOR": "orange", "X-JOHM-COLOR-BEFORE": "green"})
        self.assertTrue(self.dav.mark_late(verweis, "Verspätung gemeldet per Mail um 10:20 – Termin bleibt"))   # eine Zeile, Farbe gemerkt bleibt
        self.assertEqual((self.eigenschaften()["DESCRIPTION"].count("Verspätung"), self.eigenschaften()["X-JOHM-COLOR-BEFORE"]), (1, "green"))
        # Am Folgetag kommt die alte Farbe zurück, die Zeile bleibt.
        self.assertTrue(self.dav.late_color_done(verweis))
        self.assertEqual((self.eigenschaften()["COLOR"], "Verspätung" in self.eigenschaften()["DESCRIPTION"]), ("green", True))
        # Wird der Platz frei, geht die Zeile mit (nie im Termin einer anderen Person).
        self.dav.mark_late(verweis, "Verspätung gemeldet per Mail um 10:05 – Termin bleibt")
        self.assertTrue(self.dav.free_entry(verweis, note="Abgesagt per Mail am 04.02.2027 10:30 von Erika Beispiel", freed=True))
        self.assertEqual(self.eigenschaften(), {"SUMMARY": "Termin:", "DESCRIPTION": "Notiz der Praxis\nAbgesagt per Mail am 04.02.2027 10:30 von Erika Beispiel",
                                                "COLOR": "lightskyblue", "X-JOHM-COLOR-BEFORE": "green", "frei": True})
        # Eintrag geändert: nichts geschrieben.
        self.eintrag("SUMMARY:Termin: Max Muster", "DTSTART:20270204T101500", "DTEND:20270204T103000")
        self.assertFalse(self.dav.mark_late(verweis, "x"))

    def test_verspaetung_bei_visitplan_in_der_anmerkung(self):
        self.visitplan()
        self.ablage[self.url] = self.ablage[self.url].replace(b"Name: \\n", b"Name: Beispiel\\n", 1).replace(b"Vorname: \\n", b"Vorname: Erika\\n", 1).replace(b"X-VISITPLAN-STATE:free", b"X-VISITPLAN-STATE:booked")
        start = C.instant(dt.datetime(2027, 2, 4, 10, 15), self.dav.zone)
        titel = C.vp_title(self.ereignis())
        self.assertTrue(self.dav.mark_late({"cal": "termine_a", "href": self.href, "start": start, "title": titel}, "Verspätung gemeldet per Mail um 10:05 – Termin bleibt"))
        ev = self.ereignis()
        self.assertEqual((C.vp_fields(ev["DESCRIPTION"])["anmerkung"], ev.get("COLOR")), ("Verspätung gemeldet per Mail um 10:05 – Termin bleibt", None))

    # --- J45: frei gewordener Platz bleibt sichtbar, bis er wieder belegt ist

    def freigeben(self):
        start = C.instant(dt.datetime(2027, 2, 4, 10, 15), self.dav.zone)
        verweis = {"cal": "termine_a", "href": self.href, "start": start, "title": "Termin: Erika Beispiel"}
        self.eintrag("SUMMARY:Termin: Erika Beispiel", "DTSTART:20270204T101500", "DTEND:20270204T103000", "COLOR:green",
                     "DESCRIPTION:Notiz der Praxis\\nTelefon: 030 000000\\nSMS-Erinnerung: ja")
        self.assertTrue(self.dav.free_entry(verweis, note="Abgesagt per Mail am 03.02.2027 08:12 von Erika Beispiel", freed=True))

    def eigenschaften(self):
        ev = C.Calendar.from_ical(self.ablage[self.url]).walk("VEVENT")[0]
        return {k: ev.get(k) for k in ("SUMMARY", "DESCRIPTION", "COLOR", "X-JOHM-COLOR-BEFORE") if ev.get(k) is not None} | {"frei": "X-JOHM-RELEASED" in ev}

    def test_frei_gewordener_platz_hat_farbe_und_namen(self):
        self.freigeben()
        self.assertEqual(self.eigenschaften(), {"SUMMARY": "Termin:", "DESCRIPTION": "Notiz der Praxis\nAbgesagt per Mail am 03.02.2027 08:12 von Erika Beispiel",
                                                "COLOR": "lightskyblue", "X-JOHM-COLOR-BEFORE": "green", "frei": True})
        # Noch frei: der Abgleich lässt alles stehen.
        self.assertEqual(self.dav.clean_rebooked("termine_a", self.href), 0)

    def test_neu_belegt_im_kalender_name_und_farbe_verschwinden(self):
        self.freigeben()
        self.ablage[self.url] = self.ablage[self.url].replace(b"SUMMARY:Termin:", b"SUMMARY:Termin: Max Muster")
        self.assertEqual(self.dav.clean_rebooked("termine_a", self.href), 1)
        self.assertEqual(self.eigenschaften(), {"SUMMARY": "Termin: Max Muster", "DESCRIPTION": "Notiz der Praxis", "COLOR": "green", "frei": False})

    def test_eigene_eigenschaften_verloren_farbe_am_wert_erkannt(self):
        self.eintrag("SUMMARY:Termin: Max Muster", "COLOR:lightskyblue", "DESCRIPTION:Abgesagt per Mail am 03.02.2027 08:12 von Erika Beispiel")
        self.assertEqual(self.dav.clean_rebooked("termine_a", self.href), 1)
        self.assertEqual(self.eigenschaften(), {"SUMMARY": "Termin: Max Muster", "frei": False})
        # Einträge von VisitPlan fasst dieser Weg nicht an.
        self.eintrag("SUMMARY:GYN: Max Muster", "X-VISITPLAN-KIND:slot", "DESCRIPTION:Abgesagt per Mail am 03.02.2027 08:12 von Erika Beispiel")
        self.assertEqual(self.dav.clean_rebooked("termine_a", self.href), 0)

    def test_reservierung_durch_john_raeumt_ebenfalls_auf(self):
        self.freigeben()
        ev = C.Calendar.from_ical(self.ablage[self.url]).walk("VEVENT")[0]
        self.assertTrue(self.dav.unmark(ev))
        self.assertEqual((ev.get("DESCRIPTION"), ev.get("COLOR"), "X-JOHM-RELEASED" in ev), ("Notiz der Praxis", "green", False))
        quelle = (ROOT / "quelle" / "caldav_slots.py").read_text(encoding="utf-8")
        self.assertIn("self.unmark(ev)\n            ev.add(\"X-JOHM-ORIGINAL\",title)", quelle)


    # --- J44: Einträge von VisitPlan (Format nach docs/kalendereintrag.md, 0.5.22)

    VORLAGE = ("▶ In VisitPlan bearbeiten: https://cloud.example.org/index.php/apps/visitplan/#slot=a1/2027-02-04/vp-1\\n"
               "Pflichtfelder: Name, Vorname, Telefon\\nName: \\nVorname: \\nE-Mail: \\nTelefon: \\nSMS-Erinnerung: nein\\nAnmerkung: \\nNotiz der Praxis")

    def visitplan(self, *mehr):
        self.eintrag("UID:vp-1", "DTSTART:20270204T101500", "DTEND:20270204T103000", "SUMMARY:KV", "X-VISITPLAN-KIND:slot",
                     "X-VISITPLAN-STATE:free", "X-VISITPLAN-TYPE:KV", "DESCRIPTION:" + self.VORLAGE, *mehr)
        start = C.instant(dt.datetime(2027, 2, 4, 10, 15), self.dav.zone)
        return {"cal": "termine_a", "href": self.href, "uid": "vp-1", "rid": start, "start": start, "end": start + 900, "etag": '"1"', "title": "kv:"}

    def ereignis(self):
        return C.Calendar.from_ical(self.ablage[self.url]).walk("VEVENT")[0]

    def test_visitplan_vorlage_lesen_und_schreiben(self):
        felder = C.vp_fields("Pflichtfelder: Name, Vorname, Telefon\nNachname: Muster\nVorname: Erika\nTelefonnummer: 0151\nSMS-Erinnerung: ja")
        self.assertEqual(felder, {"name": "Muster", "vorname": "Erika", "telefon": "0151", "sms": "ja"})
        neu = C.vp_set("Kopf\nName: \nVorname: \nNotiz", {"name": "Muster", "anmerkung": "x"})
        self.assertEqual(neu, "Kopf\nName: Muster\nVorname: \nAnmerkung: x\nNotiz")

    def test_j119_kuerzel_mit_doppelpunkt(self):
        # VisitPlan führt in der Praxis Kürzel mit Doppelpunkt („KV:“); bis 0.10.88 wurde daraus „KV::“.
        self.eintrag("UID:vp-1", "DTSTART:20270204T101500", "DTEND:20270204T103000", "SUMMARY:KV:", "X-VISITPLAN-KIND:slot",
                     "X-VISITPLAN-STATE:free", "X-VISITPLAN-TYPE:KV:", "DESCRIPTION:" + self.VORLAGE)
        ev = self.ereignis()
        self.assertEqual((C.vp_code(ev), C.vp_title(ev), C.vp_free(ev)), ("KV", "KV:", True))

    def test_visitplan_frei_belegt_und_was_john_nie_als_platz_liest(self):
        self.visitplan()
        ev = self.ereignis()
        self.assertEqual((C.vp_title(ev), C.vp_free(ev), C.vp_skip(ev)), ("KV:", True, False))
        self.eintrag("SUMMARY:ENTFÄLLT · KV", "X-VISITPLAN-KIND:slot", "X-VISITPLAN-STATE:off", "TRANSP:TRANSPARENT")
        self.assertTrue(C.vp_skip(self.ereignis()))
        self.eintrag("SUMMARY:Urlaub", "X-VISITPLAN-KIND:vacation")
        self.assertTrue(C.vp_skip(self.ereignis()))
        # Ausgefüllte Vorlage gilt als belegt, auch wenn VisitPlan den Zustand noch nicht nachgezogen hat.
        self.visitplan()
        self.ablage[self.url] = self.ablage[self.url].replace(b"Name: \\n", b"Name: Muster\\n", 1)
        self.assertFalse(C.vp_free(self.ereignis()))

    def test_visitplan_reservieren_buchen_freigeben(self):
        platz_vp = self.visitplan()
        frist = C.instant(dt.datetime(2027, 2, 2, 9, 0), self.dav.zone)
        self.dav.change(platz_vp, "C0DE000001", "hold", name="Erika Beispiel · Vorsorge", until="02.02. 09:00", until_ts=frist, email="erika@example.org")
        ev = self.ereignis()
        felder = C.vp_fields(ev["DESCRIPTION"])
        self.assertEqual((ev["SUMMARY"], ev["X-VISITPLAN-STATE"], ev["X-JOHM-CODE"], ev["X-JOHM-ORIGINAL"]),
                         ("KV: Beispiel, Erika; Reserviert bis 02.02.2027 09:00", "booked", "C0DE000001", "KV:"))
        self.assertEqual((felder["name"], felder["vorname"], felder["email"], felder["anmerkung"]), ("Beispiel", "Erika", "erika@example.org", "Reserviert bis 02.02.2027 09:00"))
        self.assertTrue(ev["DESCRIPTION"].startswith("▶ In VisitPlan bearbeiten") and ev["DESCRIPTION"].endswith("Notiz der Praxis"))
        stand = C.vp_fingerprint(ev)
        # VisitPlan schreibt Titel und versteckte Felder nach jedem Speichern neu; das stört die Buchung nicht.
        self.ablage[self.url] = self.ablage[self.url].replace(b"SUMMARY:KV: Beispiel, Erika; Reserviert", b"SUMMARY:KV: Beispiel, Erika ; Reserviert")
        self.dav.change(platz_vp, "C0DE000001", "book", name="Erika Beispiel", phone="0151 000000", sms="ja", expected=stand)
        ev = self.ereignis()
        felder = C.vp_fields(ev["DESCRIPTION"])
        self.assertEqual((ev["SUMMARY"], "X-JOHM-CODE" in ev, felder["telefon"], felder["sms"], felder["anmerkung"], felder["email"]),
                         ("KV: Beispiel, Erika", False, "0151 000000", "ja", "", "erika@example.org"))
        # Absage per Mail: Vorlage geleert, wer abgesagt hat steht in X-VISITPLAN-FREED-BY, nie unter der Vorlage.
        verweis = {"cal": "termine_a", "href": self.href, "start": platz_vp["start"], "title": "KV: Beispiel, Erika"}
        self.assertTrue(self.dav.free_entry(verweis, note="Abgesagt per Mail am 01.02.2027 08:00 von Erika Beispiel", freed=True, who="Erika Beispiel"))
        ev = self.ereignis()
        felder = C.vp_fields(ev["DESCRIPTION"])
        self.assertEqual((ev["SUMMARY"], ev["X-VISITPLAN-STATE"], ev["X-VISITPLAN-FREED-BY"], felder["name"], felder["sms"]),
                         ("KV", "free", "Erika Beispiel, Absage per Mail", "", "nein"))
        self.assertNotIn("Abgesagt per Mail", ev["DESCRIPTION"])
        self.assertNotIn("X-VISITPLAN-PERSON", ev)

    def test_visitplan_vermerk_zusatz_in_reservierung_und_buchung(self):
        # J36 Teil 2: Reservierung zeigt Frist und Zusatz, die Buchung nur noch den Zusatz.
        platz_vp = self.visitplan()
        frist = C.instant(dt.datetime(2027, 2, 2, 9, 0), self.dav.zone)
        self.dav.change(platz_vp, "C0DE000002", "hold", name="Erika Beispiel · Vorsorge", until="02.02. 09:00", until_ts=frist,
                        email="erika@example.org", note="Zusatz: Ultraschall (laut Mail)")
        ev = self.ereignis()
        self.assertEqual(C.vp_fields(ev["DESCRIPTION"])["anmerkung"], "Reserviert bis 02.02.2027 09:00 · Zusatz: Ultraschall (laut Mail)")
        self.dav.change(platz_vp, "C0DE000002", "book", name="Erika Beispiel", phone="0151 000000", sms="ja", expected=C.vp_fingerprint(ev),
                        note="Zusatz: Ultraschall (laut Mail)")
        ev = self.ereignis()
        self.assertEqual((ev["SUMMARY"], C.vp_fields(ev["DESCRIPTION"])["anmerkung"], str(ev["X-VISITPLAN-NOTE"])),
                         ("KV: Beispiel, Erika; Zusatz: Ultraschall (laut Mail)", "Zusatz: Ultraschall (laut Mail)", "Zusatz: Ultraschall (laut Mail)"))

    def test_scan_merkt_sich_angelegte_sprechzeiten(self):
        # J61: freie und belegte Plätze zählen als angelegt, mit Raster und Kalender.
        platz_vp = self.visitplan()
        self.eintrag("UID:t2", "DTSTART:20270205T090000", "DTEND:20270205T091500", "SUMMARY:Termin: Erika Beispiel")
        belegt = self.ablage[self.url]
        self.visitplan()
        frei = self.ablage[self.url]
        antwort = lambda daten, href: ("<d:response><d:href>" + href + "</d:href><d:propstat><d:status>HTTP/1.1 200 OK</d:status><d:prop><c:calendar-data>"
                                       + daten.decode().replace("&", "&amp;").replace("<", "&lt;") + "</c:calendar-data></d:prop></d:propstat></d:response>")
        self.dav.request = lambda methode, url, body=None, headers=None: (
            ('<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">' + (antwort(frei, self.href) + antwort(belegt, self.href.replace("a.ics", "b.ics")) if url.endswith("termine_a/") else "")
             + "</d:multistatus>").encode(), {})
        self.dav.scan(platz_vp["start"] - 86400, platz_vp["start"] + 3 * 86400)
        self.assertEqual(self.dav.planned, {("2027-02-04", "kv:", "A"), ("2027-02-05", "termin:", "A")})

    def test_jahr_nie_aus_dem_pfad(self):
        # 0.10.29: zufällige Zeichen im Pfad („…a2041b…“) ließen Kalender aus jeder Suche fallen.
        # 0.10.30: nur ein in /admin eingetragenes Jahr zählt (Anlass: AFUE und SCH fielen aus der Dezembersuche).
        self.assertIsNone(self.dav.year_of({"path": "visitplan-3fa2041bc", "label": "A"}))
        self.assertIsNone(self.dav.year_of({"path": "termine-2027", "label": "A"}))
        self.assertIsNone(self.dav.year_of({"path": "x", "label": "A 2027"}))
        self.assertEqual(self.dav.year_of({"path": "x", "label": "A", "year": 2026}), 2026)

    def test_nextcloud_protokoll_je_anfrage(self):
        # J80: jede Anfrage an Nextcloud eine Zeile mit Art, Fenster, Status, Größe, Zeit und Auslöser; nie Inhalte.
        import contextlib, io
        C.drop_copy(); C.stats_report()

        class Antwort:
            status = 207; headers = {}
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return b'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"></d:multistatus>'

        class Fehler:
            def open(self, req, timeout): raise TimeoutError()

        dav = C.DAV(dict(CFG, calendar_copy="aus"), "geheim")
        dav.http = type("H", (), {"open": lambda self, req, timeout: Antwort()})()
        aus = io.StringIO()
        C._OWN.add("test_johm.py"); self.addCleanup(C._OWN.discard, "test_johm.py")
        with contextlib.redirect_stdout(aus):
            def nummernsuche_beispiel(): dav._report("termine_a", 1800000000, 1800086400, True)
            nummernsuche_beispiel()
            dav.http = Fehler()
            with self.assertRaises(TimeoutError): dav.request("PROPFIND", dav.collection("termine_a"), b"<x/>", {"Depth": "0"})
        zeilen = [z for z in aus.getvalue().splitlines() if z.startswith("Nextcloud:")]
        self.assertEqual(len(zeilen), 2, zeilen)
        self.assertIn("REPORT A Serien ausgerechnet · 15.01.27–16.01.27 · 207 · 0 KB", zeilen[0]); self.assertIn("ohne Sitzung", zeilen[0])
        self.assertIn("nummernsuche_beispiel", zeilen[0])
        self.assertIn("PROPFIND A Eigenschaften Tiefe 0 · TimeoutError", zeilen[1])
        self.assertNotIn("geheim", aus.getvalue())
        self.assertTrue(C.stats_report().startswith("2 Anfragen"))

    def test_tokens_sparen_anfragen(self):
        # J81: Ein PROPFIND liefert die Tokens aller Sammlungen; eine Liste mit gleichem Token wird nicht neu gelesen,
        # nach eigenem Schreiben schon.
        C._TOKENS.clear(); N._lists.clear()
        token = {"t": "http://sabre.io/ns/sync/1"}
        gefragt = []
        liste = self.dav.home + "nachruecker-a/"

        def anfrage(methode, url, body=None, headers=None):
            gefragt.append(methode)
            if methode == "PROPFIND":
                return ('<d:multistatus xmlns:d="DAV:"><d:response><d:href>' + urllib.parse.urlsplit(liste).path + '</d:href><d:propstat><d:prop>'
                        '<d:sync-token>' + token["t"] + '</d:sync-token></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response></d:multistatus>').encode(), {}
            return b'<d:multistatus xmlns:d="DAV:"></d:multistatus>', {}
        self.dav.request = anfrage
        N.entries(self.dav, liste); N.entries(self.dav, liste)
        self.assertEqual(gefragt, ["PROPFIND", "REPORT"])          # zweites Mal: Token aus dem Zwischenspeicher, gleich
        C._TOKENS.clear(); N.entries(self.dav, liste)
        self.assertEqual(gefragt[2:], ["PROPFIND"])                 # Token gleich: kein REPORT
        token["t"] = "http://sabre.io/ns/sync/2"; C._TOKENS.clear(); N.entries(self.dav, liste)
        self.assertEqual(gefragt[3:], ["PROPFIND", "REPORT"])       # Token neu: neu gelesen
        N.call(self.dav, "PUT", liste + "x.ics"); N.entries(self.dav, liste, max_age=300)
        self.assertEqual(gefragt[5:], ["PUT", "REPORT"])            # eigenes Schreiben: neu gelesen, auch für die Anzeige

    def test_abgleich_einmal_fuer_alle_postfaecher(self):
        # J81: Unverändertes Token: keine Änderungsabfrage; ein zweites Postfach fragt denselben Stand nicht noch einmal,
        # und eine Absage, die das erste fand, gilt auch im Journal des zweiten.
        A._sync_seen.clear(); A._sync_done.clear()
        fragen, stand = [], {"t": "2"}
        dav = types.SimpleNamespace(home="https://nc.example.org/dav/", calendars={"termine_a": {}},
                                    collection=lambda n: "https://nc.example.org/dav/" + n + "/",
                                    token_of=lambda url: stand["t"], sync_token=lambda n: stand["t"],
                                    changed=lambda n, t: (fragen.append(t) or (["/dav/termine_a/x.ics"], stand["t"])),
                                    refresh_copy=lambda n, h: None, clean_rebooked=lambda n, h: None,
                                    reset_cancelled=lambda n, h: [{"code": "C1", "raster": "KV"}])
        alt_client, alt_settings = A.client, A.settings
        A.client, A.settings = (lambda: dav), (lambda: dict(alt_settings(), mode="live"))
        self.addCleanup(setattr, A, "client", alt_client); self.addCleanup(setattr, A, "settings", alt_settings)
        with contextlib.closing(A.journal()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS sync(calendar TEXT PRIMARY KEY, token TEXT)")
            db.execute("INSERT OR REPLACE INTO sync VALUES('termine_a','1')")
        A._swept.clear(); A.sweep_cancellations()
        self.assertEqual(fragen, ["1"])                             # Token bewegt: eine Abfrage
        with contextlib.closing(A.journal()) as db, db:            # zweites Postfach mit altem Stand
            db.execute("INSERT OR REPLACE INTO sync VALUES('termine_a','1')")
        A._swept.clear(); A.sweep_cancellations()
        self.assertEqual(fragen, ["1"])                             # derselbe Stand: keine zweite Abfrage
        with contextlib.closing(A.journal()) as db:
            self.assertEqual(db.execute("SELECT token FROM sync").fetchone()[0], "2")
        A._swept.clear(); A.sweep_cancellations()
        self.assertEqual(fragen, ["1"])                             # unverändert: nichts gefragt
        self.assertEqual(A._sync_done[0][1], "C1")

    def test_kopie_nur_einmal_geladen_auch_gleichzeitig(self):
        # 0.10.35: zwei gleichzeitige Suchen luden dieselbe Kopie zweimal; J82: Vorab-Laden und gelöschte Einträge.
        import threading
        C.drop_copy()
        dav = C.DAV(dict(CFG, calendar_copy="an"), "geheim")
        gefragt, tor = [], threading.Event()

        arten = []
        def anfrage(methode, url, body=None, headers=None):
            gefragt.append(url); arten.append(b"<c:expand" in (body or b""))
            tor.wait(1)
            return b'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"></d:multistatus>', {}
        dav.request = anfrage
        a, b = dav.span_for("termine_a", True)
        faeden = [threading.Thread(target=dav.events, args=("termine_a", a + 86400, a + 2 * 86400)) for _ in range(3)]
        for f in faeden: f.start()
        tor.set()
        for f in faeden: f.join()
        self.assertEqual(len(gefragt), 1)
        C.drop_copy(); gefragt.clear(); tor.set()
        dav.preload()                                                              # beide Arten je Kalender
        self.assertEqual(len(gefragt), 2 * len(dav.calendars))
        n = len(dav.calendars)                                                     # J86: erst alle Suchkopien
        self.assertEqual(arten[-2 * n:], [True] * n + [False] * n)
        self.assertEqual(C.copy_days(), {dt.datetime.now(dav.zone).date().isoformat()})
        # Ein gelöschter Eintrag fehlt in der Antwort auf calendar-multiget und verlässt die Kopie.
        kopie = next(h for k, h in C._COPY.items() if k[1] == "termine_a")
        kopie["rows"]["/weg.ics"] = ("e", [])
        dav.refresh_copy("termine_a", ["/weg.ics"])
        self.assertNotIn("/weg.ics", kopie["rows"])
        C.drop_copy()

    def test_sitzung_und_wiederholung_ohne_cookie(self):
        # J85: Sitzungs-Cookie im Arbeitsspeicher; 401 mit Cookie: Cookie weg, einmal ohne wiederholt.
        import http.cookiejar, urllib.error
        dav = C.DAV(dict(CFG), "geheim")
        self.assertIs(dav.jar, C.DAV(dict(CFG), "anders").jar)                    # geteilt für Server und Konto
        dav.jar.set_cookie(http.cookiejar.Cookie(0, "nc_session_id", "x", None, False, "nc.example.org", True, False, "/", True, True, None, False, None, None, {}))
        versuche = []

        def roh(methode, url, body=None, headers=None):
            versuche.append(len(dav.jar))
            if len(versuche) == 1: raise urllib.error.HTTPError(url, 401, "nein", {}, None)
            return b"ok", {}
        dav._request = roh
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            self.assertEqual(dav.request("PROPFIND", dav.home)[0], b"ok")
        self.assertEqual(versuche, [1, 0])
        dav._request = lambda *a, **k: (_ for _ in ()).throw(urllib.error.HTTPError("u", 401, "nein", {}, None))
        with self.assertRaises(urllib.error.HTTPError): dav.request("GET", dav.home)   # ohne Cookie: kein zweiter Versuch

    def test_vorab_lesen_liest_einmal_und_sucht_nichts(self):
        # J87: Vorab liest das Modell Lesehilfe und Terminwünsche; beim Öffnen wird nicht noch einmal gelesen.
        # Gleichzeitig vorab und beim Öffnen: das Modell liest die Mail trotzdem nur einmal.
        import threading
        A._wishes.clear()
        gelesen, tor = [], threading.Event()
        alt_lesen, alt_analyse = A.read_wishes, A.reading.analyse
        def lesen(text, today, cfg, hinted=False, with_facts=False):
            gelesen.append(text); tor.wait(1)
            return {"wishes": [], "facts": {}}
        A.read_wishes = lesen
        A.reading.analyse = lambda ctx: {"translation": "", "appointment": "request"}
        self.addCleanup(setattr, A, "read_wishes", alt_lesen); self.addCleanup(setattr, A.reading, "analyse", alt_analyse)
        ctx = {"subject": "Termin", "original": "Ich hätte gern einen Termin.", "sender": "e@example.org", "to": "e@example.org"}
        faeden = [threading.Thread(target=A.warm, args=(ctx,)) for _ in range(2)]
        for f in faeden: f.start()
        tor.set()
        for f in faeden: f.join()
        A.warm(ctx)
        self.assertEqual(len(gelesen), 1)

    def wissen_dav(self, baum, etags=None, gefragt=None):
        """Stellvertreter für WebDAV: `baum` ist {pfad: inhalt} unter der Wurzel, Ordner als dict. ETags je Pfad."""
        import richtlinien as RL
        RL._baum.clear(); RL._seiten.clear()
        RL._stand.update(geprueft=None, pfade=(), stuecke=[], richtlinien=[], regeln=[], df={}, laenge=1.0, praxis=0, gebaut=False)
        etags = {} if etags is None else etags
        gefragt = [] if gefragt is None else gefragt
        basis = "/remote.php/dav/files/john/.Kollektive/Praxis/"

        def knoten(rel):
            k = baum
            for teil in [t for t in rel.split("/") if t]:
                k = k[teil]
            return k

        def anfrage(methode, url, body=None, headers=None):
            pfad = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
            rel = pfad[len(basis):] if pfad.startswith(basis) else ""
            gefragt.append(methode + (" 0" if (headers or {}).get("Depth") == "0" else ""))
            if methode == "PROPFIND":
                k = knoten(rel)
                if (headers or {}).get("Depth") == "0":
                    return (f'<d:multistatus xmlns:d="DAV:"><d:response><d:href>{pfad}</d:href><d:propstat><d:prop>'
                            f'<d:getetag>{etags.get(rel.strip("/"), "w")}</d:getetag></d:prop></d:propstat></d:response></d:multistatus>').encode(), {}
                zeilen = ""
                for name, wert in k.items():
                    unter = (rel.strip("/") + "/" + name).strip("/")
                    ordner = isinstance(wert, dict)
                    zeilen += (f"<d:response><d:href>{urllib.parse.quote(basis + unter)}{'/' if ordner else ''}</d:href><d:propstat><d:prop>"
                               f"<d:getetag>{etags.get(unter, 'e')}</d:getetag><d:resourcetype>{'<d:collection/>' if ordner else ''}"
                               f"</d:resourcetype></d:prop></d:propstat></d:response>")
                return (f'<d:multistatus xmlns:d="DAV:"><d:response><d:href>{urllib.parse.quote(pfad)}</d:href><d:propstat><d:prop>'
                        f'<d:getetag>{etags.get(rel.strip("/"), "w")}</d:getetag></d:prop></d:propstat></d:response>{zeilen}</d:multistatus>').encode(), {}
            return knoten(rel).encode(), {}
        return types.SimpleNamespace(base="https://nc.example.org", cfg={"username": "john"}, request=anfrage)

    def test_regelwerk_aus_dem_kollektiv(self):
        # J89, J142: Regelzeilen aus allen Seiten des Kollektivs, nur freigegebene, passend zur Frage.
        import regelwerk as R
        seite = ("# Schwangerschaft\n\n| Nr. | Anlass | Regel | Quelle (Stand) | Freigabe |\n|---|---|---|---|---|\n"
                 "| SS-02 | Vorsorgeuntersuchungen | Alle 4 Wochen, ab 32. SSW alle 2 Wochen. | Mu-RL | Dr. A, 10.12.2026 |\n"
                 "| SS-04 | 1. Ultraschall-Screening | 8+0 bis 11+6 SSW. | Mu-RL | offen |\n")
        nachsorge = "# Nachsorge\n\n| NS-02 | Mammakarzinom, Jahre 1 bis 3 | Vierteljährlich. | S3 | Dr. A, 10.12.2026 |\n"
        gefragt = []
        dav = self.wissen_dav({"Praxis-Regelwerk": {"1.md": seite, "Tiefer": {"2.md": nachsorge}}}, gefragt=gefragt)
        cfg = {"knowledge_paths": [".Kollektive/Praxis"]}
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            teil = R.prompt_for(dav, cfg, "In welchem Abstand sollten Vorsorgeuntersuchungen in der Schwangerschaft sein?")
        self.assertIn("[SS-02] Vorsorgeuntersuchungen: Alle 4 Wochen", teil)
        self.assertNotIn("SS-04", teil)                                             # nicht freigegeben
        self.assertNotIn("NS-02", teil)                                             # passt nicht zur Frage
        self.assertEqual(gefragt.count("GET"), 2)                                   # auch die tiefere Ebene
        self.assertIn("3 Regeln · 2 Regeln freigegeben", aus.getvalue())
        self.assertNotIn("Vorsorge", aus.getvalue())                               # keine Inhalte im Protokoll
        with contextlib.redirect_stdout(io.StringIO()):
            leer = R.prompt_for(dav, cfg, "Wann kommt das Labor?")
            self.assertIn("Dazu steht keine Regel im Regelwerk", leer)
            self.assertEqual(R.prompt_for(dav, {"knowledge_paths": []}, "egal"), "")      # aus

    def test_wissen_der_praxis(self):
        # J142: alle Seiten auf jeder Ebene; Praxisseiten gelten ohne Freigabe, Richtlinien nur mit Freigabe im Steckbrief,
        # Regelzeilen nie als Text; „alt“ und versteckte Ordner werden übergangen; nachgelesen nur bei neuem ETag.
        import richtlinien as RL
        readme = ("# Muster-Richtlinie\n\n| Steckbrief | |\n|---|---|\n| Kurzname | MU-RL |\n| Fassung | 01.01.2026 |\n"
                  "| Themen | Schwangerschaft |\n| Freigabe der Praxis | {frei} |\n")
        haupt = ("# Muster-Richtlinie – Text\n\n## § 2 Vorsorge\n\n(9) Ultraschall-Screening 8 + 0 bis 11 + 6 SSW.\n\n"
                 "(11) Screening auf Schwangerschaftsdiabetes zwischen 24 + 0 und 27 + 6 SSW.\n\n"
                 "## § 7 Wochenbett\n\n(1) Eine Untersuchung in der ersten Woche nach der Geburt.\n")
        woche = "# Eine Woche ändern\n\nIm Kalender die Woche öffnen und das Raster für die Vertretung umstellen.\n"
        regeln = ("# Regeln\n\nVorbemerkung zum Regelwerk der Praxis für alle Mitarbeitenden.\n\n"
                  "| Nr. | Anlass | Regel | Quelle (Stand) | Freigabe |\n|---|---|---|---|---|\n"
                  "| SS-09 | Geheimregel Zwischenblutung | Nie anwenden. | X | offen |\n")
        baum = {"Readme.md": "# Praxis\n\nWillkommen im Kollektiv der Praxis, hier stehen alle Abläufe.\n",
                "Eine Woche ändern.md": woche,
                "Praxis-Regelwerk": {"Readme.md": regeln,
                                     "Mutterschafts RL": {"Readme.md": readme.format(frei="AFÜ 09.12.2026"),
                                                          "01 Text.md": haupt + "\n| MU-01 | Impfung | Influenza ab 2. Trimenon | Mu-RL | AFÜ |\n"}},
                "Entwurf RL": {"Readme.md": readme.replace("MU-RL", "ZW-RL").format(frei="offen"), "01 Text.md": haupt},
                "alt": {"Alte Seite.md": "# Alt\n\nVeraltete Woche ändern Anleitung, die nie gelten soll.\n"},
                ".attachments.12": {"x.md": "# Anhang\n\nWoche ändern als Anhang, nie lesen bitte.\n"}}
        etags, gefragt = {}, []
        dav = self.wissen_dav(baum, etags, gefragt)
        cfg = {"knowledge_paths": [".Kollektive/Praxis"]}
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            st = RL.fuer("Wann ist das Screening auf Schwangerschaftsdiabetes?", 30000, dav=dav, cfg=cfg)
            woche_st = RL.fuer("Wie kann ich eine Woche ändern?", 30000, dav=dav, cfg=cfg)
        status = RL.status()
        self.assertEqual((status["namen"], status["freigegeben"], status["praxis"]), (["ZW-RL", "MU-RL"], 1, 3))
        self.assertEqual((status["regeln"], status["regeln_frei"]), (2, 1))           # J143 (9): auch unter einer Richtlinie
        self.assertEqual([s["beleg"] for s in st], ["RL MU-RL § 2 Abs. 9–11"])
        self.assertIn("[RL MU-RL § 2 Abs. 9–11] (Fassung: 01.01.2026)", RL.block(st))
        self.assertEqual(woche_st[0]["beleg"], "Praxis: Eine Woche ändern")
        self.assertIn("[Praxis: Eine Woche ändern]\n", RL.block(woche_st))
        self.assertNotIn("Fassung", RL.block(woche_st[:1]))
        texte = " ".join(s["text"] for s in RL._stand["stuecke"])
        self.assertNotIn("Geheimregel", texte)                                     # Regelzeile nie als Text
        self.assertNotIn("MU-01", texte)                                           # auch nicht im Text einer Richtlinie
        self.assertIn("Vorbemerkung", texte)                                       # der übrige Text der Seite schon
        self.assertNotIn("Veraltete", texte)                                       # „alt“ übergangen
        self.assertNotIn("Anhang", texte)                                          # versteckter Ordner übergangen
        self.assertIn("7 Seiten · 3 Praxisseiten · 2 Richtlinien · 1 freigegeben", aus.getvalue())
        self.assertNotIn("Screening", aus.getvalue())                              # keine Inhalte im Protokoll
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(RL.fuer("Wann kommt das Labor?", 30000, dav=dav, cfg=cfg), [])
            self.assertEqual(RL.fuer("diabetes", 2500, dav=dav, cfg=cfg), [])             # unter MIN_SONST
            self.assertEqual(RL.fuer("diabetes", 30000, dav=dav, cfg={"knowledge_paths": []}), [])   # aus
        # Innerhalb einer Minute keine Anfrage; danach nur das ETag der Wurzel; geändert -> nur der geänderte Zweig.
        vorher = len(gefragt)
        with contextlib.redirect_stdout(io.StringIO()):
            RL.fuer("Wochenbett", 30000, dav=dav, cfg=cfg)
        self.assertEqual(len(gefragt), vorher)
        RL._stand["geprueft"] = None
        with contextlib.redirect_stdout(io.StringIO()):
            RL.fuer("Wochenbett", 30000, dav=dav, cfg=cfg)
        self.assertEqual(gefragt[vorher:], ["PROPFIND 0"])
        baum["Eine Woche ändern.md"] = woche + "\nNeu: auch die Sprechzeiten prüfen.\n"
        etags.update({"": "w2", "Eine Woche ändern.md": "e2"})
        RL._stand["geprueft"] = None
        vorher = len(gefragt)
        with contextlib.redirect_stdout(io.StringIO()):
            neu = RL.fuer("Sprechzeiten prüfen", 30000, dav=dav, cfg=cfg)
        self.assertEqual(gefragt[vorher:], ["PROPFIND 0", "PROPFIND", "GET"])      # Unterordner mit altem ETag: kein Abstieg
        self.assertEqual(neu[0]["beleg"], "Praxis: Eine Woche ändern")
        # Ganze Abschnitte; Sätze für Patientin und MFA.
        self.assertEqual(RL.kuerzen(st, 10), [])
        self.assertIn("ohne Belege in Klammern", RL.prompt_teil(st, intern=False))
        self.assertIn("Dazu finde ich nichts in den Unterlagen der Praxis", RL.prompt_teil(st))
        self.assertIn("Was dort steht, ist zu beachten", RL.prompt_teil(st))
        self.assertEqual(RL.prompt_teil([]), "")
        # Lange Abschnitte werden an Absatzgrenzen geteilt.
        lang = "## § 3 Lang\n\n" + "\n\n".join(f"({i}) " + "Wort " * 300 for i in range(1, 8))
        teile = RL.zerlegen(lang, "MU-RL", "x")
        self.assertGreater(len(teile), 1)
        self.assertTrue(all(len(t["text"]) <= RL.STUECK + 100 for t in teile))
        self.assertEqual(teile[0]["marke"], "MU-RL § 3 Abs. 1–2")
        self.assertEqual(RL.pfade({}), [".Kollektive/Praxis"])                         # Vorgabe: das Kollektiv „Praxis“

    def test_belege_pruefen_und_verlinken(self):
        # J143: unbelegte Fachaussagen und fremde Belege; Links nur für Geliefertes; Wortteile und Synonyme in der Suche.
        import richtlinien as RL
        antwort = ("Eine reguläre Vorsorge umfasst 14 Termine (Rote Liste).\n\n"
                   "- monatlich bis zur 28. SSW\n- danach alle 2 Wochen\n\n"
                   "Laut Regel alle 4 Wochen [SS-02].\n\nKalium 4,1 mmol/l [D1 S2].\n\n"
                   "Pertussis zu Beginn des dritten Trimenons.\n*Beleg:* [IM-01]\n\nSiehe [RL Mu-RL § 9] und [XX-99].")
        unbelegt, fremd = RL.pruefen(antwort, ["RL Mu-RL § 2 Abs. 8–11"], ["SS-02", "IM-01"])
        self.assertEqual(unbelegt, 3)                                               # 14 Termine, monatlich, alle 2 Wochen
        self.assertEqual(fremd, ["[RL Mu-RL § 9]", "[XX-99]"])
        self.assertEqual(RL.pruefen("Alle vier Wochen [RL Mu-RL § 2].", ["RL Mu-RL § 2 Abs. 8–11"], []), (0, []))  # gekürzt
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            satz = RL.warnung(unbelegt, fremd)
            self.assertEqual(RL.warnung(0, []), "")
        self.assertIn("⚠ Prüfung durch John: 3 Aussage(n)", satz)
        self.assertEqual(aus.getvalue().strip(), "Wissen: BELEG_FEHLT 3 · BELEG_FREMD 2")    # nur Zahlen
        st = [{"marke": "Mu-RL § 2", "beleg": "RL Mu-RL § 2", "link": "https://nc.example.org/f/12"},
              {"marke": "Praxis: Woche", "beleg": "Praxis: Woche", "link": ""}]
        RL._stand["regeln"] = [{"id": "IM-01", "link": "https://nc.example.org/f/34"}, {"id": "SS-02", "link": "https://nc.example.org/f/56"}]
        self.assertEqual(RL.links(st, RL.regel_ids("[IM-01] Impfung …")),
                         {"RL Mu-RL § 2": "https://nc.example.org/f/12", "IM-01": "https://nc.example.org/f/34"})
        RL._stand["vokabel"] = {"vorsorg", "untersuch", "schwanger"}
        self.assertEqual(RL.teile("vorsorgeuntersuch"), ["vorsorg", "untersuch"])
        self.assertIn("(zu dieser Frage nichts gefunden", RL.NICHTS)
        # J143 (7): ein einzelner Absatz eines gelieferten Abschnitts ist geliefert und bekommt den Link; ein Punkt,
        # dessen Beleg im nächsten Punkt derselben Aufzählung steht, ist belegt.
        abschnitt = [{"marke": "Mu-RL § 2 Abs. 1–8", "beleg": "RL Mu-RL § 2 Abs. 1–8", "link": "https://nc.example.org/f/9",
                      "text": "§ 2\n(1) a\n\n(2) Influenza\n\n(8) vier Wochen"}]
        formen = RL.formen(abschnitt)
        self.assertEqual(formen["RL Mu-RL § 2 Abs. 2"], "https://nc.example.org/f/9")
        self.assertNotIn("RL Mu-RL § 2 Abs. 3", formen)
        antwort = ("1. **Influenza:**\n\n   - ab dem zweiten Trimenon.\n\n   - bei Grundleiden im ersten Trimenon. [RL Mu-RL § 2 Abs. 2]\n\n"
                   "2. **Pertussis:**\n\n   - im dritten Trimenon.\n\nSiehe [RL Mu-RL § 2 Abs. 8–9] und [RL Mu-RL § 2 Abs. 3].")
        self.assertEqual(RL.pruefen(antwort, list(formen), []), (1, ["[RL Mu-RL § 2 Abs. 3]"]))
        self.assertIn("RL Mu-RL § 2 Abs. 2", RL.links(abschnitt))

    def test_richtlinien_im_ersten_entwurf(self):
        # J141 (7): der erste Entwurf (mail.py) bekommt Regelwerk und Richtlinien; Fehler halten ihn nicht auf.
        import ast
        quelle = (ROOT / "quelle" / "mail.py").read_text(encoding="utf-8")
        baum = ast.parse(quelle)
        teile = [n for n in baum.body if (isinstance(n, ast.FunctionDef) and n.name == "guideline_part")
                 or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "ENTWURF_GESAMT")]
        raum = {}
        exec(compile(ast.Module(body=teile, type_ignores=[]), "mail.py", "exec"), raum)
        gesehen = []
        stueck = {"marke": "MU-RL § 2 Abs. 11", "fassung": "01.01.2026", "text": "Wortlaut"}
        alt = {k: sys.modules.get(k) for k in ("richtlinien", "regelwerk")}
        self.addCleanup(lambda: [sys.modules.__setitem__(k, v) if v else sys.modules.pop(k, None) for k, v in alt.items()])
        import richtlinien as RL
        client = A.client
        A.client = lambda: None
        self.addCleanup(setattr, A, "client", client)
        sys.modules["richtlinien"] = types.SimpleNamespace(
            fuer=lambda frage, platz: gesehen.append(platz) or [stueck], prompt_teil=RL.prompt_teil)
        sys.modules["regelwerk"] = types.SimpleNamespace(prompt_for=lambda *a, **k: "\nRegelwerk der Praxis: [SS-02] …")
        teil = raum["guideline_part"]("Termin", "Wann ist der Zuckertest?", 1000)
        self.assertIn("[SS-02]", teil)
        self.assertIn("RICHTLINIEN", teil)
        self.assertIn("ohne Belege in Klammern", teil)                               # Antwort an die Patientin
        self.assertEqual(gesehen, [raum["ENTWURF_GESAMT"] - 1000 - len("\nRegelwerk der Praxis: [SS-02] …")])
        sys.modules["richtlinien"] = types.SimpleNamespace(fuer=lambda *a: 1 / 0, prompt_teil=RL.prompt_teil)
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            self.assertEqual(raum["guideline_part"]("", "x", 0), "\nRegelwerk der Praxis: [SS-02] …")
        self.assertIn("Wissen: ZeroDivisionError", aus.getvalue())
        self.assertIn("guideline_part(str(msg.get(\"Subject\",\"\")), body", quelle)

    def test_zwei_postfaecher_verdraengen_sich_nicht(self):
        # 0.10.32: verschiedene Suchzeiträume (zwei Postfächer) luden denselben Kalender immer wieder neu.
        C.drop_copy()
        gefragt = []

        def anfrage(methode, url, body=None, headers=None):
            if url.endswith("termine_a/"):gefragt.append(url)
            return b'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"></d:multistatus>', {}
        lang, kurz = C.DAV(dict(CFG, calendar_copy="an", max_days_mfa=365), "g"), C.DAV(dict(CFG, calendar_copy="an", max_days_mfa=14), "g")
        lang.request = kurz.request = anfrage
        jetzt = int(time.time())
        for _ in range(3):
            lang.agenda(jetzt, jetzt + 100 * 86400)
            kurz.agenda(jetzt, jetzt + 10 * 86400)
        self.assertEqual(len(gefragt), 1)                                         # einmal geladen, die kürzere Suche nutzt die längere Kopie mit
        # Ein leeres Fenster (nichts geplant) verwirft die Kopie nicht; es wird nur einmal direkt nachgesehen.
        for _ in range(3):
            lang.scan(jetzt, jetzt + 7 * 86400)
        self.assertNotEqual(C._COPY, {})
        self.assertEqual(len(gefragt), 1)                                           # kein Neuladen, keine Nachschau
        C.drop_copy()

    def test_nummernsuche_aus_der_kopie(self):
        # 0.10.31: J66 fragt neun Abschnitte über 18 Monate; aus der Kopie ist das eine einzige Anfrage je Kalender.
        C.drop_copy()
        tag = (dt.datetime.now(ZONE) - dt.timedelta(days=100)).strftime("%Y%m%d")
        eintrag = (f"BEGIN:VEVENT\r\nUID:k1\r\nDTSTART:{tag}T090000\r\nDTEND:{tag}T091500\r\nSUMMARY:Termin: Erika Beispiel\r\n"
                   "DESCRIPTION:Telefon: 0151 2345678\\nSMS-Erinnerung: ja\\nE-Mail: erika@example.org\r\nEND:VEVENT")
        gefragt = []

        def anfrage(methode, url, body=None, headers=None):
            gefragt.append(url)
            zeile = ("<d:response><d:href>/remote.php/dav/calendars/praxis/termine_a/k1.ics</d:href><d:propstat><d:status>HTTP/1.1 200 OK</d:status><d:prop><d:getetag>\"1\"</d:getetag><c:calendar-data>"
                     + eintrag.replace("<", "&lt;") + "</c:calendar-data></d:prop></d:propstat></d:response>") if url.endswith("termine_a/") else ""
            return ('<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">' + zeile + "</d:multistatus>").encode(), {}
        dav = C.DAV(dict(CFG, calendar_copy="an"), "geheim")
        dav.request = anfrage
        jetzt = int(time.time())
        treffer = []
        for schritt in range(9):
            a = jetzt - 365 * 86400 + schritt * 61 * 86400
            treffer += dav.contacts(a, a + 61 * 86400)
        self.assertEqual([t["phone"] for t in treffer], ["0151 2345678"])                  # genau einmal, im richtigen Abschnitt
        self.assertEqual(len([u for u in gefragt if u.endswith("termine_a/")]), 1)
        C.drop_copy()

    def test_leeres_fenster_wird_direkt_nachgelesen(self):
        # 0.10.30: Jahresfilter falsch eingetragen (2027) – John liest trotzdem alles direkt und findet den Dezember.
        C.drop_copy()
        tag = (dt.datetime.now(ZONE) + dt.timedelta(days=3)).strftime("%Y%m%d")
        eintrag = f"BEGIN:VEVENT\r\nUID:d1\r\nDTSTART:{tag}T090000\r\nDTEND:{tag}T091500\r\nSUMMARY:Termin:\r\nEND:VEVENT"
        gefragt = []

        def anfrage(methode, url, body=None, headers=None):
            gefragt.append(url.rstrip("/").rsplit("/", 1)[-1])
            daten = eintrag if url.endswith("termine_a/") else ""
            zeile = ("<d:response><d:href>/remote.php/dav/calendars/praxis/termine_a/d1.ics</d:href><d:propstat><d:status>HTTP/1.1 200 OK</d:status><d:prop><d:getetag>\"1\"</d:getetag><c:calendar-data>"
                     + daten.replace("<", "&lt;") + "</c:calendar-data></d:prop></d:propstat></d:response>") if daten else ""
            return ('<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">' + zeile + "</d:multistatus>").encode(), {}
        cfg = dict(CFG, calendar_copy="an", calendars=[dict(c, year=2030) if c["path"] == "termine_a" else c for c in CFG["calendars"]])
        dav = C.DAV(cfg, "geheim")
        dav.request = anfrage
        jetzt = int(time.time())
        plaetze = dav.scan(jetzt, jetzt + 14 * 86400)
        self.assertEqual([p["title"] for p in plaetze], ["termin:"])
        self.assertIn("termine_a", gefragt)
        C.drop_copy()

    def test_ganztaegiger_hinweis_sperrt_nicht_nur_eindeutige_sperre(self):
        # J94: ein Hinweis zu einem Zeitfenster oder ein Name, ganztägig, sind Hinweise; „Urlaub“ sperrt den Kalender.
        tag = (dt.datetime.now(ZONE) + dt.timedelta(days=3))
        t, morgen = tag.strftime("%Y%m%d"), (tag + dt.timedelta(days=1)).strftime("%Y%m%d")

        def lauf(ganztags):
            C.drop_copy()
            objekte = {"/remote.php/dav/calendars/praxis/termine_a/frei.ics": f"UID:f1\r\nDTSTART:{t}T090000\r\nDTEND:{t}T091500\r\nSUMMARY:Termin:",
                       "/remote.php/dav/calendars/praxis/termine_a/note.ics": f"UID:n1\r\nDTSTART;VALUE=DATE:{t}\r\nDTEND;VALUE=DATE:{morgen}\r\nSUMMARY:{ganztags}"}

            def anfrage(methode, url, body=None, headers=None):
                zeilen = "".join("<d:response><d:href>" + href + "</d:href><d:propstat><d:status>HTTP/1.1 200 OK</d:status><d:prop><d:getetag>\"1\"</d:getetag><c:calendar-data>"
                                 + ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n" + daten + "\r\nEND:VEVENT\r\nEND:VCALENDAR").replace("<", "&lt;") + "</c:calendar-data></d:prop></d:propstat></d:response>"
                                 for href, daten in objekte.items() if "termine_a" in url)
                return ('<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">' + zeilen + "</d:multistatus>").encode(), {}
            dav = C.DAV(dict(CFG, calendar_copy="aus", day_blocks=woerter), "geheim")
            dav.request = anfrage
            jetzt = int(time.time())
            return [p["title"] for p in dav.scan(jetzt, jetzt + 14 * 86400)]
        woerter = ["Urlaub", "Praxis zu", "Fortbildung"]
        self.assertEqual(lauf("Vormittags bitte keine Schwangeren einplanen"), ["termin:"])
        self.assertEqual(lauf("Erika - B (Info)"), ["termin:"])
        self.assertEqual(lauf("Urlaub Dr. Beispiel"), [])
        self.assertEqual(lauf("Praxis zu"), [])
        self.assertEqual(lauf("Fortbildung"), [])
        self.assertEqual(lauf("Kongress"), ["termin:"])                            # nicht in der Liste der Praxis
        woerter = None                                                              # ohne Liste sperrt kein ganztägiger Eintrag
        self.assertEqual(lauf("Urlaub Dr. Beispiel"), ["termin:"])
        self.assertTrue(C.day_block({"day_blocks": ["Betriebsausflug"]}, "betriebsausflug team"))
        self.assertFalse(C.day_block({"day_blocks": ["Betriebsausflug"]}, "urlaub"))
        C.drop_copy()

    def test_link_auf_den_eintrag_in_nextcloud(self):
        # J95: Kalender-App, Editor, Base64 des CalDAV-Pfads; Serie mit Start in Sekunden, Einzeltermin „next“.
        dav = C.DAV(dict(CFG), "geheim")
        start = int(dt.datetime(2026, 12, 24, 8, 30, tzinfo=ZONE).timestamp())
        href = "/remote.php/dav/calendars/praxis/termine_a/abc.ics"
        kennung = base64.b64encode(href.encode()).decode()
        self.assertNotIn("/", kennung)
        self.assertEqual(dav.web_link(href, start), dav.base + "/index.php/apps/calendar/timeGridDay/2026-12-24/edit/full/" + kennung + "/next")
        self.assertTrue(dav.web_link(href, start, start).endswith("/" + kennung + "/" + str(start)))
        schraeg = next(h for h in ("/remote.php/dav/calendars/praxis/termine_a/" + "x" * k + "???.ics" for k in range(3)) if "/" in base64.b64encode(h.encode()).decode())
        self.assertEqual(dav.web_link(schraeg, start), dav.base + "/index.php/apps/calendar/timeGridDay/2026-12-24")
        self.assertEqual(dav.web_link("", start), dav.day_link(start))

    def test_kalenderkopie_im_arbeitsspeicher(self):
        # J78: einmal laden, danach aus der Kopie; Reservierungen lesen Nextcloud; Geschriebenes wird nachgelesen.
        C.drop_copy()
        tag = (dt.datetime.now(ZONE) + dt.timedelta(days=3)).strftime("%Y%m%d")
        objekte = {"/remote.php/dav/calendars/praxis/termine_a/frei.ics": f"UID:f1\r\nDTSTART:{tag}T090000\r\nDTEND:{tag}T091500\r\nSUMMARY:Termin:",
                   "/remote.php/dav/calendars/praxis/termine_a/weg.ics": f"UID:f2\r\nDTSTART:{tag}T100000\r\nDTEND:{tag}T101500\r\nSUMMARY:Termin: Erika Beispiel"}
        anfragen = []
        antwort = lambda href: ("<d:response><d:href>" + href + "</d:href><d:propstat><d:status>HTTP/1.1 200 OK</d:status><d:prop><d:getetag>\"1\"</d:getetag><c:calendar-data>"
                                + ("BEGIN:VEVENT\r\n" + objekte[href] + "\r\nEND:VEVENT").replace("&", "&amp;").replace("<", "&lt;") + "</c:calendar-data></d:prop></d:propstat></d:response>")

        def anfrage(methode, url, body=None, headers=None):
            if methode == "REPORT" and url.endswith("termine_a/"):
                art = "einzeln" if b"calendar-multiget" in body else "alle"
                anfragen.append(art)
                hrefs = [h for h in objekte if h.encode() in body] if art == "einzeln" else list(objekte)
                return ('<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">' + "".join(antwort(h) for h in hrefs) + "</d:multistatus>").encode(), {}
            if methode == "REPORT":
                return b'<d:multistatus xmlns:d="DAV:"></d:multistatus>', {}
            if methode == "PUT":
                return b"", {}
            raise AssertionError(methode)
        self.dav.request = anfrage
        self.dav.cfg = dict(CFG, calendar_copy="an")
        jetzt = int(time.time())
        erste = self.dav.scan(jetzt, jetzt + 14 * 86400)
        self.assertEqual(([s["title"] for s in erste], anfragen), (["termin:"], ["alle"]))
        zweite = self.dav.scan(jetzt + 86400, jetzt + 10 * 86400)                   # aus der Kopie, keine Anfrage
        self.assertEqual((len(zweite), anfragen), (1, ["alle"]))
        self.dav.scan(jetzt, jetzt + 14 * 86400, held="X")                          # Reservierung: immer Nextcloud
        self.assertEqual(anfragen, ["alle", "alle"])
        # John schreibt den freien Platz: nur dieser Eintrag wird nachgelesen.
        objekte["/remote.php/dav/calendars/praxis/termine_a/frei.ics"] = objekte["/remote.php/dav/calendars/praxis/termine_a/frei.ics"].replace("SUMMARY:Termin:", "SUMMARY:Termin: Max Muster")
        self.dav.after_write(self.dav.collection("termine_a") + "frei.ics")          # steht für das PUT in request()
        self.assertEqual(anfragen, ["alle", "alle", "einzeln"])
        self.assertEqual(self.dav.scan(jetzt, jetzt + 14 * 86400), [])
        # Außerhalb des Zeitraums der Kopie (vor gestern): direkt bei Nextcloud.
        self.dav.scan(jetzt - 10 * 86400, jetzt)
        self.assertEqual(anfragen[-1], "alle")
        # J82: Die Kopie bleibt (nicht mehr mit dem Modell verworfen); geladen wird nur, wenn keine da ist oder nachts.
        self.assertFalse(A.copy_due())
        C.drop_copy("Test", "termine_b")
        self.assertNotEqual(C._COPY, {})                                           # nur der genannte Kalender
        C.drop_copy()
        self.assertTrue(A.copy_due())

    def test_visitplan_eintraege_setzt_die_absage_im_titel_nie_zurueck(self):
        self.eintrag("SUMMARY:ABSAGEN · KV: Erika Muster", "X-VISITPLAN-KIND:slot", "X-VISITPLAN-STATE:cancel")
        self.assertEqual(self.dav.reset_cancelled("termine_a", self.href), [])


class Texte(unittest.TestCase):
    def test_anrede_ohne_platzhalter(self):
        self.assertEqual(wording.addressed("Guten Tag [Vorname Nachname],\n\nvielen Dank.", "de", "e@example.org").split("\n")[0], "Guten Tag,")
        self.assertEqual(wording.addressed("vielen Dank.", "de", "Erika Beispiel <e@example.org>").split("\n")[0], "Guten Tag Erika Beispiel,")
        self.assertEqual(wording.addressed("Sehr geehrte Frau Beispiel,\n\nvielen Dank.", "de", "e@example.org").split("\n")[0], "Sehr geehrte Frau Beispiel,")

    def test_uebersetzung_faellt_auf_englisch_zurueck(self):
        alt, wording.query = wording.query, lambda *args: {"falsch": "x"}
        try:
            wording._draft_phrases.cache_clear()
            self.assertEqual(wording.draft_phrases("ar")["offer"], "We can offer you the following appointments:")
            self.assertIn("ar", wording.FALLBACK)
        finally:
            wording.query = alt
            wording._draft_phrases.cache_clear()
            wording.FALLBACK.clear()

    def test_formular_der_vorbereiteten_mail(self):
        felder = {"name": "Vor- und Nachname", "phone": "Telefon", "sms": "SMS-Erinnerung (ja/nein)"}
        text = "Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\nTelefon: 030 23125 117\nSMS-Erinnerung (ja/nein): ja\n"
        self.assertEqual(A.reply_fields(text, felder), {"name": "Erika Beispiel", "phone": "030 23125 117", "sms": "ja"})
        self.assertEqual(A.reply_fields("Vor- und Nachname: \nTelefon: \nSMS-Erinnerung (ja/nein): ja", felder), {"name": "", "phone": "", "sms": "offen"})

    def test_nummer_in_der_sms_zeile(self):
        # J67: die Nummer steht in der falschen Zeile oder mit Zusatz.
        felder = {"name": "Vor- und Nachname", "phone": "Telefon", "sms": "SMS-Erinnerung (ja/nein)"}
        f = lambda tel, sms: A.reply_fields("Vor- und Nachname: \nTelefon: " + tel + "\nSMS-Erinnerung (ja/nein): " + sms, felder)
        self.assertEqual(f("", "Ja - 0151 2345678"), {"name": "", "phone": "0151 2345678", "sms": "ja"})
        self.assertEqual(f("", "ja-0151 2345678"), {"name": "", "phone": "0151 2345678", "sms": "ja"})
        self.assertEqual(f("", "Ja, 0151/2345678"), {"name": "", "phone": "0151/2345678", "sms": "ja"})
        self.assertEqual(f("0151 2345678 (Handy)", "ja"), {"name": "", "phone": "0151 2345678", "sms": "ja"})
        self.assertEqual(f("", "nein, aber 030 1234567"), {"name": "", "phone": "030 1234567", "sms": "nein"})
        # Zwei Nummern oder ein Datum: nichts übernehmen.
        self.assertEqual(f("", "ja 0151 2345678 oder 030 1234567"), {"name": "", "phone": "", "sms": "offen"})
        self.assertEqual(f("", "ja ab 12.01.2027"), {"name": "", "phone": "", "sms": "offen"})
        # Ein Text in der Telefonzeile wird nicht durch eine Nummer aus anderen Zeilen ersetzt.
        self.assertEqual(f("bitte anrufen", "ja 0151 2345678"), {"name": "", "phone": "", "sms": "offen"})

    def test_entscheidung_im_betreff(self):
        self.assertEqual(A.subject_commands("Terminbestätigung [OK AAAAAAAAAA]"), {"AAAAAAAAAA": "OK"})
        self.assertEqual(A.subject_commands("Terminabsage [NO AAAAAAAAAA BBBBBBBBBB]"), {"AAAAAAAAAA": "NO", "BBBBBBBBBB": "NO"})
        self.assertEqual(A.subject_commands("Re: Ihr Termin"), {})


class Wochen(unittest.TestCase):
    """Wochenangaben rechnet der Code, nicht das Modell (Anlass: „nächste Woche (oder danach)“ an einem Montag)."""
    MONTAG = dt.datetime(2027, 3, 1, 17, 0)

    def test_wochen(self):
        w = lambda text: A.week_window(text, self.MONTAG)
        self.assertEqual(w("ob nächste Woche (oder danach) ein kurzfristiger Termin möglich wäre"), ("2027-03-08", ""))
        self.assertEqual(w("Geht es kommende Woche?"), ("2027-03-08", "2027-03-14"))
        self.assertEqual(w("übernächste Woche wäre gut"), ("2027-03-15", "2027-03-21"))
        self.assertEqual(w("noch diese Woche"), ("2027-03-01", "2027-03-07"))
        self.assertEqual(w("ab nächster Woche jederzeit"), ("2027-03-08", ""))
        self.assertEqual(w("diese oder nächste Woche"), ("2027-03-01", "2027-03-14"))
        self.assertIsNone(w("nicht diese Woche, eher übernächste Woche"))
        self.assertIsNone(w("bitte zeitnah"))
        self.assertEqual(A.week_window("diese Woche", dt.datetime(2027, 3, 4, 9, 0)), ("2027-03-04", "2027-03-07"))

    def test_fenster_und_ausnahmen_lesen(self):
        alt = A.HTTP
        zeile = {"person": "Absenderin", "art": "allgemein", "aktion": "neu", "jahr": 0, "schwanger": "nein", "arzt": [], "wochentage": [1, 2],
                 "wochentage_fest": True, "tag": 0, "monat": 0, "datum_von": "2027-03-01", "datum_bis": "2027-03-31", "von": "", "bis": "",
                 "fenster": [{"wochentage": [1], "von": "08:45", "bis": "18:00"}, {"wochentage": [2], "von": "13:30", "bis": "18:00"}],
                 "ausnahmen": [{"datum": "2027-03-08", "gar_nicht": True, "ab": "", "bis": ""}, {"datum": "2027-03-16", "gar_nicht": False, "ab": "11:00", "bis": ""}],
                 "zeit_sonstig": True, "alt_datum": "", "alt_uhrzeit": ""}
        antwort = json.dumps({"done": True, "message": {"content": json.dumps({"termine": [zeile], "weitere_anliegen": False, "nachruecken": ""})}}).encode()
        A.HTTP = types.SimpleNamespace(open=lambda *a, **k: contextlib.closing(io.BytesIO(antwort)))
        try:
            w = A.read_wishes("Im März kann ich montags und dienstags, Termin bitte.", self.MONTAG, CFG, True)[0]
            zeile["fenster"][0]["von"] = "25:00"
            antwort = json.dumps({"done": True, "message": {"content": json.dumps({"termine": [zeile], "weitere_anliegen": False, "nachruecken": ""})}}).encode()
            falsch = A.read_wishes("Im März kann ich montags und dienstags, Termin bitte!", self.MONTAG, CFG, True)[0]
        finally:
            A.HTTP = alt
        self.assertEqual((w["kind"], w["weekdays"], w["from"], w["exceptions"]), ("allgemein", [1, 2], "", {"2027-03-08": None, "2027-03-16": ["11:00", ""]}))
        self.assertEqual(w["hint"], "01.03.2027–31.03.2027 Mo 08:45–18:00; Di 13:30–18:00 nicht am 08.03.2027 16.03.2027 ab 11:00")
        self.assertEqual(falsch["kind"], "manuell")                         # ungültiges Fenster: wie bisher manuell

    def test_alle_modellaufrufe_mit_gleichem_kontext(self):
        # 0.10.55: Ollama lädt das Modell neu, sobald sich num_ctx ändert; alle Aufrufe nutzen deshalb 32768.
        import glob
        groessen = set()
        for datei in glob.glob(str(ROOT / "quelle" / "*.py")):
            groessen |= set(re.findall(r'"num_ctx"\s*:\s*(\w+)', open(datei, encoding="utf-8").read()))
        self.assertTrue(groessen <= {"32768", "CONTEXT"}, groessen)

    def test_chatfeld_denkt_und_liest_die_absicht(self):
        # J98: im Chatfeld mit Denkmodus (Einstellung, Vorgabe an); die Absicht liest das Modell, Unbekanntes wird „frage“.
        alt_http, alt_settings = A.HTTP, A.settings
        gesendet = []

        def oeffnen(antwort):
            def open_(request, *a, **k):
                gesendet.append(json.loads(request.data))
                return contextlib.closing(io.BytesIO(json.dumps({"done": True, "message": {"content": json.dumps(antwort)}}).encode()))
            return types.SimpleNamespace(open=open_)
        try:
            A.settings = lambda: dict(CFG)
            A.HTTP = oeffnen({"absicht": "suche"})
            with contextlib.redirect_stdout(io.StringIO()) as aus:
                self.assertEqual(A.chat_intent("hat Dr. Beispiel am Dienstag noch was?", "Termin", CFG), "suche")
            self.assertTrue(gesendet[-1]["think"])
            self.assertGreaterEqual(gesendet[-1]["options"]["num_predict"], 8000)            # Denken zählt mit
            self.assertEqual(gesendet[-1]["options"]["num_ctx"], 32768)                      # gleiche Größe: kein Umladen
            self.assertIn("Chatmodell: Absicht gelesen · mit Denken", aus.getvalue())
            self.assertNotIn("Dienstag", aus.getvalue())                                     # keine Inhalte im Protokoll
            A.HTTP = oeffnen({"absicht": "irgendwas"})
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(A.chat_intent("hm", "", CFG), "frage")
            A.settings = lambda: dict(CFG, chat_thinking=False)
            A.HTTP = oeffnen({"absicht": "nachrueckliste"})
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(A.chat_intent("setz sie auf die Liste", "", CFG), "nachrueckliste")
            self.assertFalse(gesendet[-1]["think"])
            self.assertEqual(gesendet[-1]["options"]["num_predict"], 60)
        finally:
            A.HTTP, A.settings = alt_http, alt_settings
        self.assertTrue(A.chat_thinking({}))
        self.assertFalse(A.chat_thinking({"chat_thinking": False}))

    def test_zusatz_lesen(self):
        # J36 Teil 2: Das Modell nennt den Zusatz mit Beleg; ein erfundener Beleg fällt weg.
        alt = A.HTTP
        zeile = {"person": "Absenderin", "art": "vorsorge", "aktion": "neu", "jahr": 0, "schwanger": "nein", "arzt": [], "wochentage": [],
                 "wochentage_fest": False, "tag": 0, "monat": 0, "datum_von": "", "datum_bis": "", "von": "", "bis": "", "zeit_sonstig": False,
                 "alt_datum": "", "alt_uhrzeit": "", "zusatz": [{"was": "Ultraschall", "beleg": "gern mit Ultraschall"}, {"was": "Impfung", "beleg": "und eine Impfung"}]}
        antwort = json.dumps({"done": True, "message": {"content": json.dumps({"termine": [zeile], "weitere_anliegen": False, "nachruecken": ""})}}).encode()
        A.HTTP = types.SimpleNamespace(open=lambda *a, **k: contextlib.closing(io.BytesIO(antwort)))
        try:
            w = A.read_wishes("Bitte einen Vorsorgetermin, gern mit Ultraschall.", self.MONTAG, CFG, True)[0]
        finally:
            A.HTTP = alt
        self.assertEqual(w["extras"], [{"what": "Ultraschall", "quote": "gern mit Ultraschall"}])
        self.assertIn("zusatz", A.WISH_SCHEMA["properties"]["termine"]["items"]["required"])

    def lesen(self, text, **zeile):
        alt = A.HTTP
        zeile = dict({"person": "Absenderin", "art": "vorsorge", "aktion": "neu", "jahr": 0, "schwanger": "nein", "arzt": [], "wochentage": [],
                      "wochentage_fest": False, "tag": 0, "monat": 0, "datum_von": "", "datum_bis": "", "von": "", "bis": "", "zeit_sonstig": False,
                      "alt_datum": "", "alt_uhrzeit": "", "anlass_beleg": "", "arzt_bezug": ""}, **zeile)
        antwort = json.dumps({"done": True, "message": {"content": json.dumps({"termine": [zeile], "weitere_anliegen": False, "nachruecken": ""})}}).encode()
        A.HTTP = types.SimpleNamespace(open=lambda *a, **k: contextlib.closing(io.BytesIO(antwort)))
        try:
            return A.read_wishes(text, self.MONTAG, CFG, True)[0]
        finally:
            A.HTTP = alt

    def test_tageszeit_ab_und_abends_ohne_ende(self):
        # J108: „ab mittags oder abends“ hat kein Ende; das Modell hatte 12:00–18:00 geliefert.
        w = self.lesen("Bitte einen Termin, es passt mir eher ab mittags oder abends.", von="12:00", bis="18:00")
        self.assertEqual((w["from"], w["to"]), ("12:00", ""))
        self.assertIn("12:00–…", w["hint"])
        ende = lambda text, von, bis: A.open_end(text, von, bis)
        self.assertEqual(ende("gern ab 14 Uhr", "14:00", "18:00"), "")
        self.assertEqual(ende("am liebsten abends", "17:00", "18:00"), "")
        self.assertEqual(ende("ab 14 Uhr bis 16 Uhr", "14:00", "16:00"), "16:00")       # Ende selbst genannt
        self.assertEqual(ende("zwischen 14–16 Uhr", "14:00", "16:00"), "16:00")
        self.assertEqual(ende("vormittags, abends geht nicht", "08:00", "12:00"), "12:00")
        self.assertEqual(ende("nachmittags, aber nicht abends", "12:00", "18:00"), "18:00")
        self.assertEqual(ende("nachmittags bitte", "12:00", "18:00"), "18:00")            # kein „ab“, kein „abends“
        self.assertEqual(ende("ab dem 15.01. nachmittags", "12:00", "18:00"), "18:00")    # „ab“ vor einem Datum zählt nicht
        self.assertEqual(ende("abends bis 19 Uhr", "17:00", "19:00"), "19:00")

    def test_kontrolle_mit_frist_rueckwaerts_vom_fristende(self):
        # J109: Eingriff + Frist = letzter Tag, Fenster höchstens vier Wochen davor; gerechnet im Code. Heute: Mo 01.03.2027.
        text = ("Am 13.01. hat Dr. Muster eine Kolposkopie gemacht. Ich soll innerhalb der folgenden 3 Monate einen Termin "
                "für einen erneuten Abstrich vereinbaren. Es passt eher ab mittags.")
        frist = dict(kontrolle_datum="2027-01-13", kontrolle_frist=3, kontrolle_einheit="monate", kontrolle_beleg="innerhalb der folgenden 3 Monate")
        w = self.lesen(text, von="12:00", bis="18:00", datum_von="2027-03-01", datum_bis="2027-04-13", **frist)
        self.assertEqual((w["date_from"], w["date_to"], w["latest"], w["from"], w["to"]), ("2027-03-16", "2027-04-13", "2027-04-13", "12:00", ""))
        self.assertIn("Kontrolle: 13.01.2027 + 3 Monate → spätestens 13.04.2027, Fenster ab 16.03.2027", w["hint"])
        # Ohne Jahr der letzte zurückliegende Tag; Frist vorbei: keine Suche von sich aus, Hinweis für die MFA.
        vorbei = self.lesen("Am 13.11. war die Kolposkopie, Kontrolle in 2 Wochen.", **dict(frist, kontrolle_datum="2026-11-13", kontrolle_frist=2,
                            kontrolle_einheit="wochen", kontrolle_beleg="Kontrolle in 2 Wochen"))
        self.assertEqual((vorbei["kind"], vorbei["latest"]), ("manuell", ""))
        self.assertIn("Kontrolle: Frist abgelaufen am 27.11.2026 (13.11.2026 + 2 Wochen)", vorbei["hint"])
        # Fensterbeginn vor heute: ab heute.
        kurz = self.lesen("Eingriff am 20.02.2027, Kontrolle innerhalb von 4 Wochen.", **dict(frist, kontrolle_datum="2027-02-20", kontrolle_frist=4,
                          kontrolle_einheit="wochen", kontrolle_beleg="innerhalb von 4 Wochen"))
        self.assertEqual((kurz["date_from"], kurz["latest"]), ("2027-03-01", "2027-03-20"))
        # Nur mit Beleg und Datum aus dem eigenen Text; sonst wie bisher.
        ohne_beleg = self.lesen(text, datum_von="2027-03-01", **dict(frist, kontrolle_beleg="in drei Monaten zur Kontrolle"))
        ohne_datum = self.lesen(text.replace("13.01.", "letzten Monat"), datum_von="2027-03-01", **frist)
        self.assertEqual((ohne_beleg["latest"], ohne_beleg["date_from"], ohne_datum["latest"]), ("", "2027-03-01", ""))
        self.assertEqual(A.add_months(dt.date(2027, 1, 31), 1), dt.date(2027, 2, 28))
        self.assertEqual(A.control_window(dict(frist), text, self.MONTAG, dict(CFG, control_weeks=2))["from"], "2027-03-30")

    def test_anlass_ohne_passende_terminart_und_aerztin_des_eingriffs(self):
        text = ("Am 13.11. hat Dr. Muster eine Kolposkopie gemacht. Ich soll in den nächsten 3 Monaten einen Termin "
                "für einen erneuten Abstrich vereinbaren.")
        w = self.lesen(text, art="manuell", anlass_beleg="einen erneuten Abstrich", arzt_bezug="Dr. Muster")
        self.assertEqual(w["kind"], "manuell")
        self.assertIn("Anlass „einen erneuten Abstrich“ passt zu keiner Terminart", w["hint"])
        self.assertEqual(w["prefer"], "Dr. Muster")
        self.assertIn("Plätze von Dr. Muster zuerst (früherer Termin)", w["hint"])
        erfunden = self.lesen(text, art="manuell", anlass_beleg="Dysplasiesprechstunde", arzt_bezug="Dr. Beispiel")
        self.assertNotIn("passt zu keiner Terminart", erfunden["hint"])                  # nicht wörtlich in der Mail
        self.assertEqual(erfunden["prefer"], "")                                          # Name steht nicht in der Mail
        gewuenscht = self.lesen(text, arzt=["Dr. Muster"], arzt_bezug="Dr. Muster")
        self.assertEqual((gewuenscht["doctors"], gewuenscht["prefer"]), (["Dr. Muster"], ""))   # ausdrücklich gewünscht: Filter wie bisher
        self.assertIn("anlass_beleg", A.WISH_SCHEMA["properties"]["termine"]["items"]["required"])

    def test_beschreibung_der_terminart_geht_an_das_modell(self):
        cfg = dict(CFG, appointment_types=dict(CFG["appointment_types"], vorsorge=dict(CFG["appointment_types"]["vorsorge"],
                   description="jährliche Krebsfrüherkennung; nicht: Kontrolle nach auffälligem Befund")))
        self.assertEqual(A.kind_texts(cfg)["vorsorge"], "Vorsorge – jährliche Krebsfrüherkennung; nicht: Kontrolle nach auffälligem Befund")
        self.assertEqual(A.kind_texts(CFG)["vorsorge"], "Vorsorge")
        import admin
        self.assertTrue(admin.validate(cfg))
        self.assertTrue(admin.validate(dict(cfg, control_weeks=4)))
        for wochen in (0, 13, "4"):
            with self.assertRaises(ValueError):
                admin.validate(dict(cfg, control_weeks=wochen))
        for falsch in ("x" * 201, "zwei\nZeilen", 5):
            kaputt = dict(cfg, appointment_types=dict(cfg["appointment_types"], vorsorge=dict(cfg["appointment_types"]["vorsorge"], description=falsch)))
            with self.assertRaises(ValueError):
                admin.validate(kaputt)

    def test_lesen_ersetzt_die_falsch_gezaehlte_woche(self):
        alt = A.HTTP
        zeile = {"person": "Absenderin", "art": "allgemein", "aktion": "neu", "jahr": 0, "schwanger": "nein", "arzt": [], "wochentage": [],
                 "wochentage_fest": False, "tag": 0, "monat": 0, "datum_von": "2027-03-02", "datum_bis": "2027-03-08", "von": "", "bis": "",
                 "zeit_sonstig": False, "alt_datum": "", "alt_uhrzeit": ""}
        antwort = json.dumps({"done": True, "message": {"content": json.dumps({"termine": [zeile], "weitere_anliegen": False})}}).encode()
        A.HTTP = types.SimpleNamespace(open=lambda *a, **k: contextlib.closing(io.BytesIO(antwort)))
        try:
            gefunden = A.read_wishes("Hallo, ist nächste Woche (oder danach) ein Termin möglich?", self.MONTAG, CFG, True)
        finally:
            A.HTTP = alt
        self.assertEqual((gefunden[0]["date_from"], gefunden[0]["date_to"]), ("2027-03-08", ""))


import nachruecker as N  # noqa: E402
import urllib.error  # noqa: E402


class NachrueckDav:
    """Nachgestellte Nextcloud für die Nachrückliste: Planungsdaten, Kalenderliste, Aufgaben."""
    def __init__(self, geteilt=True, schreiben=True, plan=None):
        self.cfg = {"username": "john", "timezone": "Europe/Berlin"}
        self.base = "https://cloud.example.org"
        self.home = self.base + "/remote.php/dav/calendars/john/"
        self.zone = ZONE
        self.ablage, self.aufrufe = {}, []
        self.geteilt, self.schreiben = geteilt, schreiben
        self.plan = plan if plan is not None else {"version": 1, "types": [{"code": "KV", "name": "Vorsorge"}, {"code": "GYN", "name": "Sprechstunde"}],
            "practitioners": [{"id": "p1", "name": "Dr. Erika Muster", "waitlists": {"2027": "anna/visitplan-wait-p1-2027"}},
                              {"id": "p2", "name": "Max Beispiel", "waitlists": {}}],
            # J88: die eine Nachrückliste der Praxis (hier je Jahr); die Listen je Behandler werden nicht mehr gelesen.
            "waitlist": {"2027": "anna/visitplan-wait-p1-2027"}}
        N._cache.clear()

    def fehler(self, code):
        return urllib.error.HTTPError("https://x.example.org", code, "x", {}, None)

    def request(self, method, url, body=None, headers=None):
        self.aufrufe.append((method, url))
        if method == "GET" and "/ocs/" in url:
            if self.plan == 404:
                raise self.fehler(404)
            return json.dumps({"ocs": {"data": self.plan}}).encode(), {}
        if method == "PROPFIND":
            ziel = "/remote.php/dav/calendars/john/visitplan-wait-p1-2027_shared_by_anna/" if self.geteilt else "/remote.php/dav/calendars/john/termine/"
            return ('<d:multistatus xmlns:d="DAV:"><d:response><d:href>' + ziel + "</d:href></d:response></d:multistatus>").encode(), {}
        if method == "PUT":
            if not self.schreiben:
                raise self.fehler(403)
            self.ablage[url] = body
            return b"", {"ETag": '"2"'}
        if method == "GET":
            if url not in self.ablage:
                raise self.fehler(404)
            return self.ablage[url], {"ETag": '"1"'}
        if method == "DELETE":
            self.ablage.pop(url, None)
            return b"", {}
        if method == "REPORT":
            teile = "".join("<d:response><d:href>" + u + "</d:href><d:propstat><d:prop><c:calendar-data>" + v.decode().replace("&", "&amp;").replace("<", "&lt;")
                            + "</c:calendar-data></d:prop></d:propstat></d:response>" for u, v in self.ablage.items())
            return ('<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">' + teile + "</d:multistatus>").encode(), {}
        raise AssertionError(method)


class Nachrueckliste(unittest.TestCase):
    """J48: Erkennen, Knopf, Eintrag in die Liste von VisitPlan, Fehlermeldungen, Einwilligung."""

    def test_nachrueckwunsch_erkennen(self):
        q = lambda text, modell="": A.quote_of(modell, text)
        self.assertEqual(q("Ich hätte gern einen Vorsorgetermin. Falls kurzfristig etwas frei wird, komme ich gern."), "Falls kurzfristig etwas frei wird, komme ich gern")
        self.assertIn("Warteliste", q("Gibt es eine Warteliste? Ich brauche eine Kontrolle im Juni."))
        self.assertIn("früher", q("Mein Termin ist am 20.08. Geht es auch früher?"))
        self.assertIn("spontan", q("Ich sage ab. Bitte einen neuen Termin, gern auch spontan."))
        self.assertIn("absagt", q("Falls jemand absagt, rufen Sie mich bitte an."))
        self.assertEqual(q("Ich kann leider nur dienstags."), "")
        self.assertEqual(q("Danke!\n\n> Falls etwas frei wird, melden Sie sich."), "")        # nur im Zitat
        self.assertEqual(q("Termin bitte bald.", modell="Ich komme sofort"), "")               # Beleg steht nicht in der Mail
        self.assertEqual(q("Gern vormittags, sonst egal.", modell="Gern vormittags"), "Gern vormittags")

    def wunsch(self, **mehr):
        w = {"action": "neu", "kind": "vorsorge", "pregnant": False, "date_from": "2027-03-01", "fallback": False,
             "options": [{"date": "2027-03-03"}], "waitlist_quote": ""}
        w.update(mehr)
        return w

    def test_knopf_und_hervorhebung(self):
        heute, live, info = dt.datetime(2027, 3, 1, 9, 0, tzinfo=ZONE), {"mode": "live"}, {"pregnancy": "none"}
        m = lambda w, cfg=live, i=info: A.waitlist_marker(cfg, w, heute, i)
        self.assertEqual(m(self.wunsch()), {"offer": True, "highlight": False, "why": ""})
        self.assertTrue(m(self.wunsch(waitlist_quote="falls etwas frei wird"))["highlight"])
        self.assertEqual(m(self.wunsch(options=[]))["why"], "im Wunschzeitraum nichts frei")
        self.assertEqual(m(self.wunsch(options=[{"date": "2027-03-30"}]))["why"], "erster freier Platz erst am 30.03.2027")
        for w, cfg, i in ((self.wunsch(pregnant=True), live, info), (self.wunsch(action="absagen"), live, info), (self.wunsch(kind="manuell"), live, info),
                          (self.wunsch(kind=A.ALL), live, info), (self.wunsch(), {"mode": "preview"}, info), (self.wunsch(), live, {"pregnancy": "reported"})):
            self.assertFalse(m(w, cfg, i)["offer"])
        self.assertEqual(m(self.wunsch(pregnant=True))["why"], "Schwangerschaft, Termin vergibt die MFA")
        self.assertEqual(m(self.wunsch(), {"mode": "preview"})["why"], "nur im Livebetrieb")

    def test_eintrag_im_format_von_visitplan(self):
        dav = NachrueckDav()
        plan = N.planning(dav)
        url = N.create(dav, plan, "C0DE00000A", "KV", "p1", "2027-03-01", "2027-03-31", False, "Beispiel", "Erika", "erika@example.org")
        self.assertTrue(url.startswith(dav.home + "visitplan-wait-p1-2027_shared_by_anna/johm-"))
        _, props, _ = N.todo_part(dav.ablage[url])
        werte = {n: N.get(props, n) for n in ("SUMMARY", "DTSTART", "DUE", "PRIORITY", "STATUS", "X-VISITPLAN-KIND", "X-VISITPLAN-TYPE", "X-VISITPLAN-PRACTITIONER", "X-VISITPLAN-BY", "X-JOHM-CODE")}
        self.assertEqual(werte, {"SUMMARY": "KV: Erika Beispiel", "DTSTART": "20270301", "DUE": "20270331", "PRIORITY": "5", "STATUS": "NEEDS-ACTION", "X-VISITPLAN-KIND": "waiter",
                                 "X-VISITPLAN-TYPE": "KV", "X-VISITPLAN-PRACTITIONER": "p1", "X-VISITPLAN-BY": "johm", "X-JOHM-CODE": "C0DE00000A"})
        self.assertEqual(N.template_get(N.get(props, "DESCRIPTION")), {"Name": "Beispiel", "Vorname": "Erika", "Telefon": "", "E-Mail": "erika@example.org",
                                                                       "Angebot per Mail": "nein", "Angebot per SMS": "nein", "Anmerkung": ""})
        self.assertIn(b"DTSTART;VALUE=DATE:20270301", dav.ablage[url])
        # Einwilligung und späteres Datum, fremde Zeilen bleiben
        dav.ablage[url] = dav.ablage[url].replace(b"END:VTODO", b"X-FREMD:bleibt\r\nEND:VTODO")
        N.change(dav, url, fields={"Angebot per Mail": "ja", "Telefon": "0151 0000000"}, due="2027-03-20")
        _, props, _ = N.todo_part(dav.ablage[url])
        felder = N.template_get(N.get(props, "DESCRIPTION"))
        self.assertEqual((felder["Angebot per Mail"], felder["Telefon"], N.get(props, "DUE"), N.get(props, "X-FREMD")), ("ja", "0151 0000000", "20270320", "bleibt"))
        self.assertEqual(N.existing(dav, plan, "ERIKA@example.org")[0][0]["summary"], "KV: Erika Beispiel")

    def test_fehler_werden_mit_ursache_gemeldet(self):
        with self.assertRaisesRegex(N.Fehler, "nicht installiert, nicht aktiviert oder älter als 0.5.21"):
            N.planning(NachrueckDav(plan=404))
        dav = NachrueckDav(geteilt=False)
        with self.assertRaisesRegex(N.Fehler, "dem Konto „john“ nicht freigegeben.*Bearbeitungsrecht"):
            N.create(dav, N.planning(dav), "C", "KV", "p1", "2027-03-01", "2027-03-31", False, "B", "E", "e@example.org")
        dav = NachrueckDav(schreiben=False)
        with self.assertRaisesRegex(N.Fehler, "nur lesend freigegeben \\(403\\)"):
            N.create(dav, N.planning(dav), "C", "KV", "p1", "2027-03-01", "2027-03-31", False, "B", "E", "e@example.org")
        with self.assertRaisesRegex(N.Fehler, "noch keine Nachrückliste für 2028 \\(vorhanden: 2027\\)"):
            N.create(dav, N.planning(dav), "C", "KV", "p1", "2027-03-01", "2028-01-31", False, "B", "E", "e@example.org")
        # J88: die Listen je Behandler gibt es für John nicht mehr; Max Beispiel (ohne eigene Liste) geht in `waitlist`.
        self.assertTrue(N.list_for(dav, N.planning(dav), 2027).endswith("visitplan-wait-p1-2027_shared_by_anna/"))
        with self.assertRaisesRegex(N.Fehler, "unbekannte Fassung 2"):
            N.planning(NachrueckDav(plan={"version": 2, "types": [], "practitioners": []}))

    def test_terminart_und_behandler_vorbelegen(self):
        plan = NachrueckDav().plan
        cfg = dict(CFG, appointment_types={"vorsorge": {"label": "Vorsorge", "free_titles": ["KV:"]}})
        self.assertEqual(A.plan_code(cfg, plan, "vorsorge"), "KV")
        self.assertEqual(A.plan_code(dict(cfg, visitplan_types={"vorsorge": "GYN"}), plan, "vorsorge"), "GYN")
        self.assertEqual(A.plan_practitioner(plan, ["Dr. Muster"]), "p1")
        self.assertEqual(A.plan_practitioner(plan, []), "*")                             # J88: ohne Arztwunsch jeder Behandler

    def test_eine_liste_arzt_im_eintrag_alte_listen_ungenutzt(self):
        # J88: neue Nachrücker nur in die Liste aus `waitlist`; Arztwunsch als X-VISITPLAN-PRACTITIONER, ohne Wunsch
        # kein Feld; der Arzt wird bei jedem Lesen aus dem Eintrag genommen.
        dav = NachrueckDav()
        dav.plan = dict(dav.plan, waitlist="anna/visitplan-wait-p1-2027")                # Form „ein Schlüssel“
        N._cache.clear(); N._lists.clear()
        plan = N.planning(dav)
        url = N.create(dav, plan, "C0DE000001", "KV", "*", "2026-12-01", "2027-02-01", False, "Beispiel", "Erika", "e@example.org")
        self.assertTrue(url.startswith(dav.home + "visitplan-wait-p1-2027_shared_by_anna/"))
        self.assertNotIn(b"X-VISITPLAN-PRACTITIONER", dav.ablage[url])
        mit = N.create(dav, plan, "C0DE000002", "KV", "p1", "2026-12-01", "2027-02-01", False, "Muster", "Max", "m@example.org")
        self.assertIn(b"X-VISITPLAN-PRACTITIONER:p1", dav.ablage[mit])
        N._lists.clear()
        self.assertEqual([h["practitioner"] for h in N.existing(dav, plan, "e@example.org")[0]], ["jeder Behandler"])
        # Der Eintrag wechselt in VisitPlan den Arzt: John liest es aus dem Eintrag, nichts ist gemerkt.
        dav.ablage[url] = dav.ablage[url].replace(b"X-VISITPLAN-KIND:waiter", b"X-VISITPLAN-KIND:waiter\r\nX-VISITPLAN-PRACTITIONER:p1")
        N._lists.clear()
        self.assertEqual([h["practitioner"] for h in N.existing(dav, plan, "e@example.org")[0]], ["Dr. Erika Muster"])
        # Ohne `waitlist`: klare Meldung, die alten Listen werden nicht benutzt.
        ohne = {k: v for k, v in dav.plan.items() if k != "waitlist"}
        with self.assertRaises(N.Fehler) as fehler:
            N.create(dav, ohne, "C0DE000003", "KV", "p1", "2026-12-01", "2027-02-01", False, "Muster", "Max", "m@example.org")
        self.assertIn("`waitlist`", str(fehler.exception))

    def nur_nachrueckliste(self, senden=True):
        erstellt, entfernt = [], []
        dav = NachrueckDav()
        dav.cfg = dict(CFG, username="john")
        fresh = {"wishes": [{"waitlist": {"offer": True}}], "lang": "de", "days": 60}
        alt = {n: getattr(A, n) for n in ("search", "client", "enabled", "mailbox_sender")}
        altn = {n: getattr(N, n) for n in ("create", "remove")}
        A.search, A.client, A.enabled = (lambda ctx, days=None, override=None, **kw: fresh), (lambda: dav), (lambda: True)
        A.mailbox_sender = lambda: "Praxis <praxis@example.org>"
        N.create = lambda *a, **k: erstellt.append(a + ((k["note"],) if k.get("note") else ())) or "https://cloud.example.org/w/neu.ics"
        N.remove = lambda d, url: entfernt.append(url)
        try:
            msg = EmailMessage()
            msg.set_content("Guten Tag,\n\nderzeit ist leider nichts frei.\n\nFreundliche Grüße\nIhr Praxisteam")
            wahl = {"index": 0, "type": "KV", "practitioner": "p1", "first": "2026-12-01", "last": "2027-01-31", "urgent": True, "name": "Beispiel", "vorname": "Erika"}
            with contextlib.closing(A.journal()) as db, db:
                db.execute("DELETE FROM waiter")
            try:
                with A.prepare([], {"source": "9-9"}, msg, "erika@example.org", wahl) as angenommen:
                    if not senden:
                        raise ValueError("SMTP abgelehnt")
                    angenommen()
            except ValueError:
                pass
            with contextlib.closing(A.journal()) as db:
                zeilen = [dict(r) for r in db.execute("SELECT * FROM waiter")]
            return msg, erstellt, entfernt, zeilen
        finally:
            for n, v in alt.items():
                setattr(A, n, v)
            for n, v in altn.items():
                setattr(N, n, v)

    def test_antwort_nur_mit_nachrueckliste(self):
        msg, erstellt, entfernt, zeilen = self.nur_nachrueckliste()
        self.assertEqual(erstellt[0][3:], ("KV", "p1", max("2026-12-01", dt.date.today().isoformat()), "2027-01-31", True, "Beispiel", "Erika", "erika@example.org"))
        text = msg.get_body(("plain",)).get_content()
        self.assertIn("nichts frei.\n\nWir haben Sie auf unsere Nachrückliste gesetzt.", text)
        self.assertNotIn("oben genannten Termine", text)                  # ohne Angebot kein Satz dazu
        self.assertLess(text.index("Nachrückliste"), text.index("Freundliche Grüße"))
        html = msg.get_body(("html",)).get_content()
        code = zeilen[0]["code"]
        self.assertIn("mailto:praxis@example.org?subject=Nachr%C3%BCckliste%3A%20Zustimmung%20%5BNR%20" + code + "%5D", html)
        self.assertIn("%5BNR-NEIN%20" + code + "%5D", html)
        self.assertEqual((zeilen[0]["state"], entfernt), ("sent", []))

    def test_nicht_gesendet_entfernt_den_eintrag(self):
        _, erstellt, entfernt, zeilen = self.nur_nachrueckliste(senden=False)
        self.assertEqual((len(erstellt), entfernt, zeilen), (1, ["https://cloud.example.org/w/neu.ics"], []))

    def test_chat_anweisung_und_fakten(self):
        ja = ["auf die Nachrückliste", "Bitte auf die Warteliste setzen", "Nachrücker", "nachrücker eintragen, Vorsorge bis Ende Januar", "Nachrückliste bitte"]
        nein = ["Geht die Warteliste?", "Was ist die Nachrückliste?", "find alle Termine"]
        self.assertEqual([bool(A.WAIT_COMMAND.search(s)) for s in ja + nein], [True] * len(ja) + [False] * len(nein))
        self.assertTrue(A.WAIT_WORDS.search("Geht die Warteliste?"))
        alt = (A.search, A.enabled)
        A.enabled = lambda: True
        A.search = lambda ctx, days=None, override=None, double=None, **kw: {"wishes": [
            {"person": "Absenderin", "label": "Vorsorge", "waitlist": {"offer": True, "highlight": True, "why": "möchte nachrücken: „Falls kurzfristig etwas frei wird“"}},
            {"person": "Mutter", "label": "Termin", "waitlist": {"offer": False, "why": "Schwangerschaft, Termin vergibt die MFA"}}]}
        try:
            fakten = A.waitlist_facts({})
            antwort = A.waitlist_chat({}, None, "auf die Nachrückliste, dringend")
        finally:
            A.search, A.enabled = alt
        self.assertIn("Wunsch 1 (Absenderin · Vorsorge): Nachrückliste empfohlen – möchte nachrücken", fakten)
        self.assertIn("Wunsch 2 (Mutter · Termin): Nachrückliste nicht möglich – Schwangerschaft", fakten)
        self.assertIn("„Warteliste“ meint hier die Nachrückliste", fakten)
        self.assertEqual((antwort["waitlist"]["index"], antwort["waitlist"]["prefs"]["urgent"]), (0, True))

    def test_gebuchter_termin_aus_dem_journal(self):
        jetzt = int(time.time())
        with contextlib.closing(A.journal()) as db:
            with db:
                db.execute("DELETE FROM offer")
                for code, start, zustand in (("J1", jetzt + 86400 * 5, "booked"), ("J2", jetzt - 3600, "booked"), ("J3", jetzt + 86400 * 9, "released")):
                    db.execute("INSERT INTO offer VALUES(?,?,?,?,?,?,?,?,?,?,?)", (code, "1-1", json.dumps({"start": start}), "A", "", "erika@example.org", "<m@x>", jetzt, jetzt, zustand, ""))
            erwartet = dt.datetime.fromtimestamp(jetzt + 86400 * 5, ZONE)
            self.assertEqual(A.journal_appointment(db, "Erika Beispiel <ERIKA@example.org>", jetzt, ZONE), (erwartet.date().isoformat(), erwartet.strftime("%H:%M")))
            self.assertIsNone(A.journal_appointment(db, "fremd@example.org", jetzt, ZONE))
            with db:
                db.execute("DELETE FROM offer")

    def test_mobilnummer(self):
        self.assertEqual(A.mobile_number("0151 2345 6789"), ("0151 2345 6789", True))
        self.assertEqual(A.mobile_number("+49 30 1234567"), ("+49 30 1234567", False))  # Festnetz: keine SMS (J38)
        self.assertEqual(A.mobile_number("+43 664 1234567"), ("+43 664 1234567", True))
        self.assertEqual(A.mobile_number("abc"), ("", False))


class Schwangerschaft(unittest.TestCase):
    """J69: Woche, Periode mit Beleg, Einstellungen."""

    def test_woche_und_periode(self):
        self.assertEqual((A.week_days("6+1", 0), A.week_days(" 8 + 0 ", 0), A.week_days("6+7", 99), A.week_days("", 43)), (43, 56, 99, 43))
        heute = dt.datetime(2026, 12, 1, 9, 0, tzinfo=ZONE)
        self.assertEqual(A.period_start("2026-11-02", "Meine letzte Periode ging vom 02.11.26-08.11.26", heute), "2026-11-02")
        self.assertEqual(A.period_start("2026-11-02", "letzte Periode am 2. November", heute), "2026-11-02")
        self.assertEqual(A.period_start("2026-11-08", "Meine letzte Periode ging vom 02.11.26-08.11.26", heute), "2026-11-08")  # steht im Beleg; die Regel im Prompt sagt „erster Tag“
        self.assertEqual(A.period_start("2026-11-03", "Meine letzte Periode ging vom 02.11.26-08.11.26", heute), "")   # nicht im Beleg
        self.assertEqual(A.period_start("2026-12-05", "Periode ab 05.12.", heute), "")                                # Zukunft
        self.assertEqual(A.period_start("2025-12-01", "Periode ab 01.12.25", heute), "")                              # über 300 Tage
        fakten = A.pregnancy_facts(dict(CFG, appointment_types={"s": {"label": "Schwangerschaft", "free_titles": ["Termin:"], "pregnancy": True}}),
                                   {"period": "2026-11-02", "period_quote": "vom 02.11.26-08.11.26"}, dt.date(2026, 12, 1))
        self.assertIn("heute SSW 4+1 · errechneter Termin 09.08.2027 · Termine ab 15.12.2026 (SSW 6+1) bis 28.12.2026 (SSW 8+0)", fakten["line"])

    def test_lesen_mit_beleg(self):
        text = "Hallo, ich hatte heute meinen ersten positiven Schwangerschaftstest. Meine letzte Periode ging vom 02.11.26-08.11.26. Wann wäre ein Termin möglich? Gerne könnt ihr mich auch kurz zurückrufen!"
        MODEL.update(reply={"termine": [{"person": "Absenderin", "art": "allgemein", "aktion": "neu", "jahr": 0, "schwanger": "ja"}], "weitere_anliegen": True, "nachruecken": "",
                            "letzte_periode": "2026-11-02", "periode_beleg": "Meine letzte Periode ging vom 02.11.26-08.11.26",
                            "feststellung_beleg": "ersten positiven Schwangerschaftstest", "rueckruf_beleg": "Gerne könnt ihr mich auch kurz zurückrufen!",
                            "medizin_beleg": "Darf ich noch joggen?"}, fail=False)
        gelesen = A.read_wishes(text, dt.datetime(2026, 12, 1, 9, 0, tzinfo=ZONE), CFG, True, True)
        self.assertEqual(gelesen["facts"]["period"], "2026-11-02")
        self.assertEqual(gelesen["facts"]["confirm"], "ersten positiven Schwangerschaftstest")
        self.assertEqual(gelesen["facts"]["medical"], "")          # nicht wörtlich in der Mail
        self.assertTrue(gelesen["wishes"][0]["pregnant"])
        MODEL.update(reply=None)

    def test_einstellungen(self):
        import admin
        basis = dict(CFG, appointment_types=dict(CFG["appointment_types"], schwanger={"label": "Schwangerschaft", "free_titles": ["Termin:"], "pregnancy": True}))
        self.assertTrue(admin.validate(basis))
        self.assertTrue(admin.validate(dict(basis, pregnancy_info_url="https://www.example.org/x/", pregnancy_info_text="Mehr unter {link}.")))
        for falsch in ({"pregnancy_from": "6"}, {"pregnancy_from": "9+0", "pregnancy_to": "8+0"}, {"medical_reply": "a\nb"},
                       {"pregnancy_info_url": "http://www.example.org/"}, {"pregnancy_info_text": "ohne Platzhalter"}):
            with self.assertRaises(ValueError):
                admin.validate(dict(basis, **falsch))
        zwei = dict(basis, appointment_types=dict(basis["appointment_types"], vorsorge=dict(basis["appointment_types"]["vorsorge"], pregnancy=True)))
        with self.assertRaises(ValueError):
            admin.validate(zwei)


class Mailadresse(unittest.TestCase):
    """J72: die Mailadresse im Termin findet ihn bei Absage, Verspätung und Auskunft."""

    def test_adresse_zaehlt_wie_vor_und_nachname(self):
        start = stempel(2027, 2, 4, 10, 15)
        zeilen = [dict(start=start, end=start + 900, title="Termin: Erika Beispiel", calendar="A", raster=True, free=False, path="termine_a", href="/a.ics", email="erika@example.org"),
                  dict(start=start + 3600, end=start + 4500, title="Termin: Max Muster", calendar="A", raster=True, free=False, path="termine_a", href="/b.ics", email="")]
        dav = types.SimpleNamespace(zone=ZONE, agenda=lambda a, b: [dict(z) for z in zeilen if a <= z["start"] < b])
        jetzt = stempel(2027, 2, 1, 9, 0)
        # J76: die Adresse allein ist nicht sicher (nur ein Hinweis); mit Nachname schon.
        gefunden, sicher = A.locate(dav, "", "", [], jetzt, "Erika@Example.org")
        self.assertEqual((len(gefunden), sicher), (1, None))
        gefunden, sicher = A.locate(dav, "", "", ["beispiel"], jetzt, "Erika@Example.org")
        self.assertEqual((sicher["title"], sicher["confirm"]), ("Termin: Erika Beispiel", False))
        # Vor- und Nachname passen, die Adresse im Termin ist eine andere: nur mit Bestätigungslink.
        gefunden, sicher = A.locate(dav, "", "", ["erika", "beispiel"], jetzt, "fremd@example.org")
        self.assertEqual((sicher["title"], sicher["confirm"]), ("Termin: Erika Beispiel", True))
        # Ohne Adresse im Termin (von Hand eingetragen): Vor- und Nachname genügen wie bisher.
        self.assertFalse(A.locate(dav, "", "", ["max", "muster"], jetzt, "fremd@example.org")[1]["confirm"])
        # Andere Adresse und kein Name: nichts.
        self.assertEqual(A.locate(dav, "", "", [], jetzt, "fremd@example.org"), ([], None))
        # Am genannten Tag ebenso.
        self.assertEqual(A.locate(dav, "2027-02-04", "10:15", ["beispiel"], jetzt, "erika@example.org")[1]["href"], "/a.ics")


class VerlegenPerLink(unittest.TestCase):
    """0.10.32: [VERLEGEN Code] findet den gebuchten Termin über das Journal, nicht über den Namen im Titel."""

    def test_bisheriger_termin_ueber_den_code(self):
        start = stempel(2026, 12, 7, 13, 45)
        slot = {"cal": "termine_a", "href": "/x/termine_a/t7.ics", "start": start, "end": start + 900}
        with contextlib.closing(A.journal()) as db, db:
            db.execute("DELETE FROM offer")
            db.execute("INSERT INTO offer VALUES(?,?,?,?,?,?,?,?,?,?,?)", ("2B91A93EAE", "1-1", json.dumps(slot), "A", "", "anja@example.org", "<m@x>", 0, 0, "booked", ""))
        zeilen = [dict(start=start, end=start + 900, title="Reservierung", calendar="A", raster=True, free=False, path="termine_a", href="/x/termine_a/t7.ics", email=""),
                  dict(start=start, end=start + 900, title="Termin: Max Muster", calendar="B", raster=True, free=False, path="termine_b", href="/x/termine_b/m.ics", email="")]
        dav = types.SimpleNamespace(zone=ZONE, agenda=lambda a, b: [dict(z) for z in zeilen if a <= z["start"] < b])
        ctx = {"subject": "Terminverlegung [VERLEGEN 2B91A93EAE]", "sender": "Anja Beispiel <anja@example.org>"}
        gefunden = A.old_from_code(dav, ctx)
        self.assertEqual([(g["href"], g["sure"]) for g in gefunden], [("/x/termine_a/t7.ics", True)])
        # Fremde Adresse oder unbekannter Code: nichts (dann sucht John wie bisher über den Namen).
        self.assertEqual(A.old_from_code(dav, dict(ctx, sender="fremd@example.org")), [])
        self.assertEqual(A.old_from_code(dav, dict(ctx, subject="Terminverlegung [VERLEGEN 0000000000]")), [])
        with contextlib.closing(A.journal()) as db, db:
            db.execute("DELETE FROM offer")


class Antworten(unittest.TestCase):
    """Die Bearbeitung von Antworten auf ein Angebot, mit nachgestelltem Postfach und Kalender."""
    ANGEBOT = "<angebot@example.org>"
    M, T = "AAAAAAAAAA", "BBBBBBBBBB"

    def setUp(self):
        self.kalender, self.bestaetigungen, self.post = [], [], {}
        self.markiert, self.abgelegt, self.verweise, self.vermerke = [], [], [], []
        self.uids, self.gehalten, self.altfrei, self.kontakt = {}, True, True, "ok"
        self.freigebbar, self.platz_frei = True, True
        self.unveraendert, self.reserviert = True, "Erika Beispiel"
        self.kontakte = []
        A._phones.clear()
        MODEL.update(reply=None, fail=False, calls=0)
        test = self

        class Dav:
            zone = ZONE
            cfg = {"reply_folders": ["INBOX"], "slot_minutes": 15}

            def held_available(self, slot, code, fingerprint):
                return test.unveraendert

            def scan(self, a, b, held=None):
                # J103: der Platz des Angebots, wenn er noch frei ist.
                return [{"id": "PLATZ", "etag": '"neu"', "href": "/a.ics", "cal": "termine_a", "uid": "u", "rid": a, "start": a, "end": a + 900,
                         "title": "termin:"}] if test.platz_frei else []

            def held_person(self, slot, code):
                return test.reserviert

            def contacts(self, a, b):
                return [k for k in test.kontakte if a <= k["start"] < b]

            def change(self, slot, code, action, **werte):
                test.kalender.append((code, action, werte.get("name"), werte.get("phone"), werte.get("sms")))
                test.vermerke.append((action, werte.get("note", "")))

            def cancel_entry(self, slot, name, freed=False, dry=False, note=""):
                if not dry:
                    test.kalender.append(("ABSAGE", name) if not freed else ("ABSAGE", name, "frei geworden"))
                return test.freigebbar

            def free_entry(self, verweis):
                test.kalender.append(("ALT", verweis["title"]))
                return test.freigebbar

            def set_contact(self, slot, name, phone="", sms="", fill=False):
                test.kalender.append(("KONTAKT", slot.get("href", ""), phone, sms) if fill else ("KONTAKT", phone, sms))
                return test.kontakt

            def find_uid(self, uid):
                return test.uids.get(uid)

            def held_slot(self, cal, href, action, start, by="", note=""):
                test.kalender.append(("GEHALTEN", action, start))
                test.vermerke.append(("gehalten " + action, note))
                return test.gehalten

            def release_uid(self, uid, start, name, by):
                test.kalender.append(("ALT FREI", uid, name))
                return test.altfrei

        class Postfach:
            def select_folder(self, *args, **kw):
                return {b"UIDVALIDITY": 7}

            def folder_exists(self, folder):
                return True

            def search(self, kriterien):
                return list(test.post)

            def fetch(self, uids, teile):
                if teile == ["FLAGS"]:
                    return {uid: {b"FLAGS": ()} for uid in uids if uid in test.post}
                return {uid: test.post[uid] for uid in uids if uid in test.post}

            def append(self, *args, **kw):
                pass

            # J39: Ablage nach „Erledigt“
            def has_capability(self, name):
                return True

            def list_folders(self):
                return [((), b"/", "Erledigt")]

            def add_flags(self, uids, flags):
                test.markiert.extend((uid, tuple(flags)) for uid in uids)

            def move(self, uids, ziel):
                for uid in uids:
                    test.abgelegt.append((uid, ziel))
                    test.post.pop(uid, None)

        @contextlib.contextmanager
        def postfach():
            yield Postfach(), {"sender": "praxis@example.org", "host": "mail.example.org", "username": "praxis@example.org"}, "Entwürfe"
        self.postfach = postfach
        self.alt = (A.client, A.ack)
        A.client = lambda: Dav()

        def bestaetigung(cfg, password, recipient, mid, lines, words, links=None):
            test.bestaetigungen.append(lines)
            test.verweise.append(links)
            nachricht = EmailMessage()
            nachricht["Message-ID"] = "<quittung@example.org>"
            nachricht.set_content("x")
            return nachricht
        A.ack = bestaetigung
        A._retry.clear()
        A._cancel.update(next=0, seen=set())
        A._free.update(next=0, seen=set())
        ausgang = sys.modules["outbound"]
        ausgang.move_original = lambda c, valid, uid, ziel: c.move([uid], ziel)
        ausgang.done_folder = lambda c, entwuerfe: "Erledigt"
        with contextlib.closing(A.journal()) as db, db:
            for tabelle in ("offer", "reply_done", "notice", "moved", "receipt", "waiter", "nr_offer", "linked", "cancel_ack", "asked", "reply_log", "john_mail", "reopened", "late_mark", "late_seen", "phone_fixed", "cancel_confirm", "unclear_offer", "staff_ok"):
                db.execute("DELETE FROM " + tabelle)

    def tearDown(self):
        A.client, A.ack = self.alt

    def gebucht_mit_paar(self):
        self.angebot((self.M, 0))
        with contextlib.closing(A.journal()) as db, db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])
            slot.update(href="/a.ics", pair={"href": "/b.ics", "start": slot["start"] + 900, "end": slot["start"] + 1800, "title": "A"})
            db.execute("UPDATE offer SET state='booked', name='Erika Beispiel', slot=?", (json.dumps(slot),))

    def test_telefon_im_gebuchten_termin_nachtragen(self):
        # J68: gebucht mit „bitte nachreichen“, die Nummer stand in der SMS-Zeile.
        self.gebucht_mit_paar()
        self.antwort("Vor- und Nachname: \nTelefon: \nSMS-Erinnerung (ja/nein): Ja - 0151 2345678", betreff="Terminbestätigung [OK " + self.M + "]")
        with contextlib.closing(A.journal()) as db:
            A.fill_missing_phone(db, self.postfach, int(time.time()))
            self.assertEqual(self.kalender, [("KONTAKT", "/a.ics", "0151 2345678", "ja"), ("KONTAKT", "/b.ics", "0151 2345678", "ja")])
            self.assertEqual(len(self.bestaetigungen), 1)
            self.assertIn("Telefonnummer", self.bestaetigungen[0][0])
            self.assertIn("SMS", self.bestaetigungen[0][1])
            self.assertIn("nachgetragen", db.execute("SELECT text FROM notice").fetchone()[0])
            # Nur einmal je Angebot.
            A.fill_missing_phone(db, self.postfach, int(time.time()))
            self.assertEqual(len(self.kalender), 2)

    def test_telefon_nachtragen_nur_ohne_nummer(self):
        self.gebucht_mit_paar()
        self.kontakt = "had"
        self.antwort("Vor- und Nachname: \nTelefon: 0151 2345678\nSMS-Erinnerung (ja/nein): ja", betreff="Terminbestätigung [OK " + self.M + "]")
        with contextlib.closing(A.journal()) as db:
            A.fill_missing_phone(db, self.postfach, int(time.time()))
            self.assertEqual(self.kalender, [("KONTAKT", "/a.ics", "0151 2345678", "ja")])
            self.assertEqual(self.bestaetigungen, [])
            self.assertIsNone(db.execute("SELECT text FROM notice").fetchone())

    def test_telefon_nachtragen_nicht_von_fremder_adresse(self):
        self.gebucht_mit_paar()
        self.antwort("Telefon: 0151 2345678", absender="fremd@example.org", betreff="Terminbestätigung [OK " + self.M + "]")
        with contextlib.closing(A.journal()) as db:
            A.fill_missing_phone(db, self.postfach, int(time.time()))
        self.assertEqual(self.kalender, [])

    def angebot(self, *zeilen, alt=False):
        jetzt = int(time.time())
        with contextlib.closing(A.journal()) as db, db:
            for code, gruppe in zeilen:
                slot = {"start": stempel(2027, 1, 11 + gruppe, 9, 0), "end": 0, "label": "A", "wish_index": 0, "receipt": dict(wording.DE),
                        "fields": {"name": "Vor- und Nachname", "phone": "Telefon", "sms": "SMS-Erinnerung (ja/nein)"}}
                if alt:
                    slot["old"] = {"cal": "termine_a", "href": "/x.ics", "start": stempel(2027, 2, 4, 10, 15), "title": "Termin: Erika Beispiel"}
                db.execute("INSERT INTO offer VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                           (code, "1-1", json.dumps(slot), "Absenderin – Vorsorge", "", "patientin@example.org", self.ANGEBOT, jetzt - 100, jetzt + 3600, "sent", "fp"))

    def antwort(self, text, absender="Erika Beispiel <patientin@example.org>", betreff=None):
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = absender, "praxis@example.org", "<antwort@example.org>"
        if betreff:
            nachricht["Subject"] = betreff
        else:
            nachricht["In-Reply-To"] = self.ANGEBOT
        nachricht.set_content(text)
        roh = nachricht.as_bytes()
        self.post[1] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}

    def stand(self):
        with contextlib.closing(A.journal()) as db:
            return {zeile["code"]: zeile["state"] for zeile in db.execute("SELECT code,state FROM offer")}

    def hinweise(self):
        with contextlib.closing(A.journal()) as db:
            return [zeile["text"] for zeile in db.execute("SELECT text FROM notice")]

    def test_klare_zusage_wird_gebucht_und_nur_einmal_gelesen(self):
        self.angebot((self.M, 0))
        self.antwort("Ja, der Termin passt. Tel. 030 23125 117, gern mit SMS.\nErika Beispiel")
        MODEL["reply"] = {"klar": True, "entscheidungen": [{"code": self.M, "aktion": "bestaetigen"}], "name": "Erika Beispiel", "telefon": "030 23125 117", "sms": "ja"}
        A.maintain(self.postfach)
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})
        self.assertEqual(self.kalender, [(self.M, "book", "Erika Beispiel", "030 23125 117", "ja")])
        self.assertEqual((MODEL["calls"], len(self.bestaetigungen)), (1, 1))

    def test_eine_alternative_gewaehlt_die_andere_wird_frei(self):
        self.angebot((self.M, 0), (self.T, 1))
        self.antwort("Den zweiten bitte. Erika Beispiel")
        MODEL["reply"] = {"klar": True, "entscheidungen": [{"code": self.T, "aktion": "bestaetigen"}, {"code": self.M, "aktion": "offen"}], "name": "Erika Beispiel", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "released", self.T: "booked"})

    def test_unklare_antwort_geht_sofort_an_die_mfa(self):
        self.angebot((self.M, 0))
        self.antwort("Vielleicht, ich melde mich noch.")
        MODEL["reply"] = {"klar": False, "entscheidungen": [], "name": "", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender), ({self.M: "manual"}, []))

    def zweite_antwort(self, text):
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = "Erika Beispiel <patientin@example.org>", "praxis@example.org", "<antwort2@example.org>"
        nachricht["In-Reply-To"] = self.ANGEBOT
        nachricht.set_content(text)
        roh = nachricht.as_bytes()
        self.post[2] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}

    def test_zusage_nach_rueckfrage_wird_gebucht(self):
        # J92: erst eine Rückfrage (unklar, an die MFA), dann die Zusage: John liest die neue Antwort und bucht.
        self.angebot((self.M, 0))
        self.antwort("Um wie viel Uhr wäre denn der Termin am 11.01.?")
        MODEL["reply"] = {"klar": False, "entscheidungen": [], "name": "", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "manual"})
        A.maintain(self.postfach)                                   # ohne neue Antwort bleibt es bei der MFA
        self.assertEqual((self.stand(), MODEL["calls"]), ({self.M: "manual"}, 1))
        self.zweite_antwort("Ach Entschuldigung, habe weiter unten die Uhrzeit gesehen. Den Termin würde ich sehr gerne wahrnehmen!")
        MODEL["reply"] = {"klar": True, "entscheidungen": [{"code": self.M, "aktion": "bestaetigen"}], "name": "", "telefon": "", "sms": "offen"}
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            A.maintain(self.postfach)
        self.assertIn("Antwort nach Rückfrage: aufgenommen", aus.getvalue())
        self.assertEqual(self.stand(), {self.M: "booked"})
        self.assertEqual(self.kalender, [(self.M, "book", "Erika Beispiel", "", "offen")])
        self.assertEqual((MODEL["calls"], len(self.bestaetigungen)), (2, 1))
        A.maintain(self.postfach)
        self.assertEqual((MODEL["calls"], len(self.kalender)), (2, 1))

    def test_rueckfrage_dann_wieder_unklar_bleibt_bei_der_mfa(self):
        self.angebot((self.M, 0))
        self.antwort("Um wie viel Uhr?")
        MODEL["reply"] = {"klar": False, "entscheidungen": [], "name": "", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        self.zweite_antwort("Ich muss noch meinen Dienstplan prüfen.")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender, MODEL["calls"]), ({self.M: "manual"}, [], 2))

    def test_mfa_bucht_reservierung_in_johm(self):
        # J92: die MFA bucht die Reservierung zur geöffneten Mail; der Hintergrund bucht ohne Modell und bestätigt.
        self.angebot((self.M, 0), (self.T, 1))
        self.antwort("Um wie viel Uhr wäre der Termin?")
        MODEL["reply"] = {"klar": False, "entscheidungen": [], "name": "", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        ctx = {"sender": "Erika Beispiel <patientin@example.org>", "refs": [self.ANGEBOT], "subject": "Re: Ihr Termin", "mid": "<antwort@example.org>"}
        alt = A.enabled
        A.enabled = lambda: True
        try:
            gehalten = A.held_for(ctx)
            self.assertEqual(sorted(h["code"] for h in gehalten), [self.M, self.T])
            self.assertEqual(A.held_for(dict(ctx, sender="fremd@example.org")), [])
            self.assertEqual(A.held_for(dict(ctx, refs=[])), [])                     # Mail gehört nicht zum Angebot
            self.unveraendert = False
            with self.assertRaises(ValueError):A.staff_book(ctx, self.M)            # Eintrag geändert: von Hand
            self.unveraendert = True
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIn("11.01.2027", A.staff_book(ctx, self.M)["when"])
            self.assertTrue(A.held_for(ctx)[0]["asked"])
            with contextlib.redirect_stdout(io.StringIO()):
                A.maintain(self.postfach)
            self.assertEqual(self.stand(), {self.M: "booked", self.T: "released"})
            self.assertEqual(self.kalender[0], (self.M, "book", "Erika Beispiel", "", "offen"))
            self.assertEqual((MODEL["calls"], len(self.bestaetigungen)), (1, 1))
            self.assertEqual(A.held_for(ctx), [])
            with self.assertRaises(ValueError):A.staff_book(ctx, self.T)
        finally:
            A.enabled = alt

    def test_erfundener_name_und_erfundene_nummer_werden_verworfen(self):
        self.angebot((self.M, 0))
        self.antwort("Passt, danke!")
        MODEL["reply"] = {"klar": True, "entscheidungen": [{"code": self.M, "aktion": "bestaetigen"}], "name": "Frieda Erfunden", "telefon": "030 999999", "sms": "ja"}
        A.maintain(self.postfach)
        self.assertEqual(self.kalender, [(self.M, "book", "Erika Beispiel", "", "offen")])

    def test_fremder_code_des_modells_fuehrt_zur_mfa(self):
        self.angebot((self.M, 0))
        self.antwort("Passt, danke!")
        MODEL["reply"] = {"klar": True, "entscheidungen": [{"code": "CCCCCCCCCC", "aktion": "bestaetigen"}], "name": "", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender), ({self.M: "manual"}, []))

    def test_modell_nicht_erreichbar_reservierung_bleibt(self):
        self.angebot((self.M, 0))
        self.antwort("Passt, danke!")
        MODEL["fail"] = True
        A.maintain(self.postfach)
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), MODEL["calls"]), ({self.M: "sent"}, 1))

    def test_mail_link_bucht_ohne_modell(self):
        self.angebot((self.M, 0), (self.T, 1))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\nTelefon: 030 23125 117\nSMS-Erinnerung (ja/nein): ja\n",
                     betreff=f"Terminbestätigung [OK {self.T}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "released", self.T: "booked"})
        self.assertEqual((self.kalender[0], MODEL["calls"]), ((self.T, "book", "Erika Beispiel", "030 23125 117", "ja"), 0))

    def test_mail_link_ohne_namen_bucht_mit_dem_namen_der_reservierung(self):
        # J62: eine Zusage per Link scheitert nie am fehlenden Namen.
        self.angebot((self.M, 0), (self.T, 1))
        self.antwort("Ich bestätige den Termin am Freitag, 04.12.2026, 12:30 Uhr.\n\nVor- und Nachname:\nTelefon:\nSMS-Erinnerung (ja/nein): nein",
                     absender="patientin@example.org", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked", self.T: "released"})
        self.assertEqual(self.kalender[0], (self.M, "book", "Erika Beispiel", "", "nein"))
        self.assertIn(wording.DE["name_ask"], self.bestaetigungen[0])
        self.assertIn("kein Name", " ".join(self.hinweise()))
        self.tearDown(); self.setUp()
        self.reserviert = ""                                              # nicht einmal in der Reservierung: die Adresse
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.", absender="patientin@example.org", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender[0][2]), ({self.M: "booked"}, "patientin@example.org"))

    def test_kalender_geaendert_nennt_den_grund(self):
        self.unveraendert = False
        self.angebot((self.M, 0), (self.T, 1))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "manual", self.T: "manual"})
        self.assertEqual(A.mail_status("", "<antwort@example.org>"), "John: Antwort auf Angebot: 2 nicht gebucht (Kalendereintrag seit der Reservierung geändert) – bitte prüfen")
        self.assertIn("von Hand buchen", self.hinweise()[-1])

    def test_haengengebliebene_zusage_wird_nachgebucht(self):
        # Bis 0.10.7 ging eine Zusage per Link ohne Namen auf „manuell“; John holt sie einmal nach.
        self.angebot((self.M, 0), (self.T, 1))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname:", absender="patientin@example.org", betreff=f"Terminbestätigung [OK {self.M}]")
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET state='manual', deadline=?", (int(time.time()) - 60,))
            db.execute("INSERT INTO reply_done VALUES('x', 0)")
        self.post[1][b"INTERNALDATE"] = dt.datetime.now() - dt.timedelta(seconds=90)     # kam vor Fristende
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked", self.T: "released"})
        self.assertEqual(self.kalender[0][:3], (self.M, "book", "Erika Beispiel"))
        A.maintain(self.postfach)                                       # nur einmal
        self.assertEqual(len(self.bestaetigungen), 1)

    def test_nachholen_nur_bei_unveraenderter_reservierung_und_eindeutiger_zusage(self):
        self.angebot((self.M, 0), (self.T, 0))                            # zwei Alternativen für denselben Wunsch
        self.antwort("Ich bestätige.", betreff=f"Terminbestätigung [OK {self.M}] [OK {self.T}]")
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET state='manual', deadline=?", (int(time.time()) - 60,))
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender), ({self.M: "manual", self.T: "manual"}, []))
        self.tearDown(); self.setUp()
        self.unveraendert = False                                         # die MFA hat schon von Hand gebucht
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige.", absender="patientin@example.org", betreff=f"Terminbestätigung [OK {self.M}]")
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET state='manual', deadline=?", (int(time.time()) - 60,))
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender), ({self.M: "manual"}, []))

    def abgelaufen(self, abgelehnt=False):
        # J103: das Angebot lief ab und wurde zur Frist freigegeben (oder vorher abgelehnt).
        self.angebot((self.M, 0))
        with contextlib.closing(A.journal()) as db, db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])
            db.execute("UPDATE offer SET slot=?, deadline=?", (json.dumps(dict(slot, id="PLATZ")), int(time.time()) + (3600 if abgelehnt else -60)))
            db.execute("UPDATE offer SET state='released'")

    def test_zusage_nach_fristablauf_wird_gebucht_wenn_frei(self):
        self.abgelaufen()
        self.antwort("Ich bestätige den Termin am Montag, 11.01.2027, 09:00 Uhr.\n\nVor- und Nachname: Erika Beispiel", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})
        self.assertEqual([k[1] for k in self.kalender], ["hold", "book"])
        self.assertEqual(len(self.bestaetigungen), 1)
        self.assertTrue(A.mail_status("", "<antwort@example.org>", f"Terminbestätigung [OK {self.M}]").startswith("John: Zusage nach Fristablauf – Platz war noch frei: 1 Termin gebucht"))
        A.maintain(self.postfach)                                          # nur einmal
        self.assertEqual(len(self.bestaetigungen), 1)

    def test_zusage_nach_fristablauf_platz_vergeben(self):
        self.platz_frei = False
        self.abgelaufen()
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender, self.bestaetigungen), ({self.M: "released"}, [], []))
        self.assertIn("Platz inzwischen vergeben", self.hinweise()[0])
        self.assertIn("Zusage nach Fristablauf", A.mail_status("", "<antwort@example.org>", f"Terminbestätigung [OK {self.M}]"))
        A.maintain(self.postfach)
        self.assertEqual(len(self.hinweise()), 1)

    def test_zusage_nach_fristablauf_nicht_bei_neuerem_angebot_oder_ablehnung(self):
        self.abgelaufen()
        with contextlib.closing(A.journal()) as db, db:
            db.execute("INSERT INTO offer VALUES(?,?,?,?,?,?,?,?,?,?,?)", ("CCCCCCCCCC", "2-1", json.dumps({"start": stempel(2027, 1, 20, 9, 0)}), "x", "",
                                                                         "patientin@example.org", "<neu@example.org>", int(time.time()), int(time.time()) + 3600, "booked", "fp"))
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand()[self.M], self.kalender), ("released", []))
        self.assertIn("neueres Angebot", self.hinweise()[0])
        self.tearDown(); self.setUp()
        self.abgelaufen(abgelehnt=True)                                    # vor der Frist abgelehnt: nichts
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender, self.hinweise()), ({self.M: "released"}, [], []))

    def test_mail_link_keiner_passt_gibt_alles_frei(self):
        self.angebot((self.M, 0), (self.T, 1))
        self.antwort("Leider passt keiner.", betreff=f"Terminabsage [NO {self.M} {self.T}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "released", self.T: "released"})

    def test_mail_link_von_fremder_adresse_wird_uebergangen(self):
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.", absender="Fremd <fremd@example.org>", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender), ({self.M: "sent"}, []))

    def test_bestaetigte_verlegung_gibt_den_alten_termin_frei(self):
        self.angebot((self.M, 0), alt=True)
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.kalender[-1], ("ALT", "Termin: Erika Beispiel"))
        self.assertIn("freigegeben", self.hinweise()[0])
        self.assertTrue(any("entfällt" in zeile for zeile in self.bestaetigungen[0]))

    def test_verlegung_alter_termin_nicht_freigebbar_wird_gemeldet(self):
        self.freigebbar = False
        self.angebot((self.M, 0), alt=True)
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})
        self.assertIn("konnte nicht freigegeben werden", self.hinweise()[0])
        self.assertFalse(any("entfällt" in zeile for zeile in self.bestaetigungen[0]))

    def test_abgelehnte_verlegung_laesst_den_alten_termin_stehen(self):
        self.angebot((self.M, 0), alt=True)
        self.antwort("Passt leider nicht.", betreff=f"Terminabsage [NO {self.M}]")
        A.maintain(self.postfach)
        # J60: nur der Hinweis, dass die Reservierung aufgehoben ist; der bisherige Termin bleibt.
        self.assertEqual((self.stand(), self.hinweise()), ({self.M: "released"}, ["Angebot abgelehnt: 1 Reservierung aufgehoben · neuer Wunsch oder weitere Angaben in der Mail – bitte lesen"]))
        self.assertNotIn(("ALT", "Termin: Erika Beispiel"), self.kalender)
        self.assertEqual(A.mail_status("", "<antwort@example.org>"), "John: Angebot abgelehnt: 1 Reservierung aufgehoben · neuer Wunsch oder weitere Angaben in der Mail – bitte lesen")

    def test_status_zusage_und_noch_nicht_verarbeitet(self):
        self.angebot((self.M, 0))
        self.assertEqual(A.mail_status("", "<neu@example.org>", f"Terminbestätigung [OK {self.M}]"), "John: Antwort auf Angebot – John verarbeitet sie in den nächsten Minuten; Reservierung noch aktiv")
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(A.mail_status("", "<antwort@example.org>", f"Terminbestätigung [OK {self.M}]"), "John: Antwort auf Angebot: 1 Termin gebucht (Bestätigung gesendet)")

    # --- J39: vollständig erledigte Antworten legt John selbst nach „Erledigt“

    def test_zusage_per_link_mit_leeren_feldern_wird_gebucht_und_abgelegt(self):
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin am Montag, 11.01.2027, 09:00 Uhr.\n\nVor- und Nachname: \nTelefon: \n"
                     "SMS-Erinnerung (ja/nein): nein\n\nGesendet von Outlook für iOS<https://aka.example.org/x>", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.kalender[0][:3]), ({self.M: "booked"}, (self.M, "book", "Erika Beispiel")))
        self.assertEqual((self.abgelegt, self.markiert), ([(1, "Erledigt")], [(1, (b"\\Seen", b"$Johm"))]))

    def test_zusage_mit_weiterem_anliegen_bleibt_im_posteingang(self):
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.\nIch bräuchte noch ein Rezept für die Pille.\n\nVor- und Nachname: Erika Beispiel",
                     betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.abgelegt), ({self.M: "booked"}, []))

    def test_freie_zusage_wird_abgelegt_mit_frage_nicht(self):
        self.angebot((self.M, 0))
        self.antwort("Passt, danke!\nErika Beispiel")
        MODEL["reply"] = {"klar": True, "entscheidungen": [{"code": self.M, "aktion": "bestaetigen"}], "name": "Erika Beispiel", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        self.assertEqual(self.abgelegt, [(1, "Erledigt")])
        self.tearDown(); self.setUp()
        self.angebot((self.M, 0))
        self.antwort("Passt. Muss ich nüchtern kommen")
        MODEL["reply"] = {"klar": True, "entscheidungen": [{"code": self.M, "aktion": "bestaetigen"}], "name": "", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.abgelegt), ({self.M: "booked"}, []))

    def test_offenes_oder_unklares_wird_nicht_abgelegt(self):
        self.angebot((self.M, 0))
        self.antwort("Vielleicht, ich melde mich noch.")
        MODEL["reply"] = {"klar": False, "entscheidungen": [], "name": "", "telefon": "", "sms": "offen"}
        A.maintain(self.postfach)
        self.assertEqual(self.abgelegt, [])
        self.tearDown(); self.setUp()
        self.angebot((self.M, 0), alt=True)                            # Verlegung, alter Termin nicht freigegeben
        self.freigebbar = False
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.abgelegt), ({self.M: "booked"}, []))
        self.tearDown(); self.setUp()
        self.angebot((self.M, 0))                                      # nur abgelehnt: der neue Wunsch gehört zur MFA
        self.antwort("Leider passt mir keiner der angebotenen Termine. Besser passen würde mir: freitags", betreff=f"Terminabsage [NO {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), self.abgelegt), ({self.M: "released"}, []))

    # --- J48: Einwilligung per Maillink und Buchung kürzt die Nachrückliste

    def nachrueckeintrag(self, code="ABCDEF0123", erster="2027-01-01", letzter="2027-03-31"):
        geaendert = []
        alt = N.change
        N.change = lambda dav, url, fields=None, status=None, due=None: geaendert.append((url, fields, status, due)) or {}
        self.addCleanup(setattr, N, "change", alt)
        A._waitseen["next"] = 0
        with contextlib.closing(A.journal()) as db, db:
            db.execute("DELETE FROM waiter")
            db.execute("INSERT INTO waiter VALUES(?,?,?,?,?,?,?,?,?,?)", (code, "1-1", "https://cloud.example.org/w/1.ics", "patientin@example.org", erster, letzter,
                                                                   int(time.time()), "sent", json.dumps({k: wording.DE[k] for k in ("wl_subject", "wl_ok", "wl_ok_sms", "wl_off", "wl_end", "wl_f_mail", "wl_f_sms", "wl_f_mobile", "hello", "bye", "ai_note")}), ""))
        return geaendert

    def zustand(self, code="ABCDEF0123"):
        with contextlib.closing(A.journal()) as db:
            return db.execute("SELECT state FROM waiter WHERE code=?", (code,)).fetchone()[0]

    def test_einwilligung_per_link_mit_mobilnummer(self):
        geaendert = self.nachrueckeintrag()
        self.antwort("Angebot per E-Mail: ja\nAngebot per SMS (ja/nein): ja\nMobilnummer: 0151 2345 6789\n\nGesendet von meinem iPhone",
                     betreff="Nachrückliste: Zustimmung [NR ABCDEF0123]")
        A.maintain(self.postfach)
        self.assertEqual(geaendert, [("https://cloud.example.org/w/1.ics", {"Angebot per Mail": "ja", "Telefon": "0151 2345 6789", "Angebot per SMS": "ja"}, None, None)])
        self.assertEqual((self.zustand(), self.abgelegt), ("consented", [(1, "Erledigt")]))
        self.assertIn("per E-Mail und per SMS", self.bestaetigungen[0][0])
        self.assertEqual(self.verweise[0][0][1][0][0], "Nicht mehr auf die Nachrückliste")         # J57: Austragen per Klick
        self.assertIn("%5BNR-NEIN%20ABCDEF0123%5D", self.verweise[0][0][1][0][1])
        self.assertIn("Zustimmung per Mail eingegangen", self.hinweise()[-1])
        A._waitseen["next"] = 0
        A.maintain(self.postfach)                                       # nur einmal
        self.assertEqual(len(geaendert), 1)

    def test_festnetz_ergibt_keine_sms_fremde_adresse_nichts(self):
        geaendert = self.nachrueckeintrag()
        self.antwort("Angebot per E-Mail: ja\nAngebot per SMS (ja/nein): ja\nMobilnummer: 030 1234567", betreff="Nachrückliste: Zustimmung [NR ABCDEF0123]",
                     absender="Fremd <fremd@example.org>")
        A.maintain(self.postfach)
        self.assertEqual((geaendert, self.zustand()), ([], "sent"))
        self.antwort("Angebot per E-Mail: ja\nAngebot per SMS (ja/nein): ja\nMobilnummer: 030 1234567", betreff="Nachrückliste: Zustimmung [NR ABCDEF0123]")
        A._waitseen["next"] = 0
        A.maintain(self.postfach)
        self.assertEqual(geaendert[0][1], {"Angebot per Mail": "ja", "Telefon": "030 1234567"})

    def test_austragen_per_link(self):
        geaendert = self.nachrueckeintrag()
        self.antwort("\n", betreff="Nachrückliste: bitte austragen [NR-NEIN ABCDEF0123]")
        A.maintain(self.postfach)
        self.assertEqual((geaendert[0][2], self.zustand()), ("CANCELLED", "cancelled"))
        self.assertIn("von unserer Nachrückliste genommen", self.bestaetigungen[0][0])

    def test_nein_in_der_zustimmung_bleibt_nein(self):
        geaendert = self.nachrueckeintrag()
        self.antwort("Angebot per E-Mail: nein\nAngebot per SMS (ja/nein): nein\nMobilnummer:", betreff="Nachrückliste: Zustimmung [NR ABCDEF0123]")
        A.maintain(self.postfach)
        self.assertEqual((geaendert, self.zustand(), self.abgelegt, self.bestaetigungen), ([], "sent", [], []))
        self.assertIn("ohne Zustimmung", self.hinweise()[-1])
        # Nur SMS: E-Mail bleibt nein
        self.post.clear()
        self.antwort("Angebot per E-Mail: nein\nAngebot per SMS (ja/nein): ja\nMobilnummer: 0151 2345 6789", betreff="Nachrückliste: Zustimmung [NR ABCDEF0123]")
        self.post[1][b"BODY[]"] = self.post[1][b"BODY[]"].replace(b"<antwort@example.org>", b"<antwort2@example.org>")
        A._waitseen["next"] = 0
        A.maintain(self.postfach)
        self.assertEqual(geaendert[0][1], {"Angebot per Mail": "nein", "Telefon": "0151 2345 6789", "Angebot per SMS": "ja"})
        self.assertIn("per SMS an", self.bestaetigungen[0][0])

    def test_austragen_nach_zustimmung(self):
        geaendert = self.nachrueckeintrag()
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE waiter SET state='consented'")
        self.antwort("\n", betreff="Nachrückliste: bitte austragen [NR-NEIN ABCDEF0123]")
        A.maintain(self.postfach)
        self.assertEqual((geaendert[0][2], self.zustand()), ("CANCELLED", "cancelled"))

    def test_nextcloud_kurz_weg_wird_spaeter_nachgeholt(self):
        aufrufe = []
        def wechselhaft(dav, url, fields=None, status=None, due=None):
            aufrufe.append(fields)
            if len(aufrufe) == 1:
                raise N.passing("Eintrag der Nachrückliste ändern: Nextcloud nicht erreichbar (TimeoutError).")
            return {}
        self.nachrueckeintrag()
        N.change = wechselhaft
        A._waitseen.pop("told", None)
        self.antwort("Angebot per E-Mail: ja\nAngebot per SMS (ja/nein): nein\nMobilnummer:", betreff="Nachrückliste: Zustimmung [NR ABCDEF0123]")
        A.maintain(self.postfach)
        self.assertEqual((self.zustand(), self.abgelegt), ("sent", []))
        self.assertIn("versucht es erneut", self.hinweise()[-1])
        A._waitseen["next"] = 0
        A.maintain(self.postfach)
        self.assertEqual((len(aufrufe), self.zustand(), self.abgelegt), (2, "consented", [(1, "Erledigt")]))
        self.assertEqual(sum("versucht es erneut" in h for h in self.hinweise()), 1)

    def test_gebuchter_termin_kuerzt_den_eintrag(self):
        geaendert = self.nachrueckeintrag(erster="2027-01-01")          # angeboten: 11.01.2027
        self.angebot((self.M, 0))
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET source='1-1'")
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})
        self.assertEqual(geaendert[-1][3], "2027-01-10")
        self.assertIn("nur noch auf einen Termin bis 10.01.2027", self.hinweise()[-1])
        geaendert = self.nachrueckeintrag(erster="2027-01-11")
        self.angebot((self.T, 0))
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET source='1-1' WHERE code=?", (self.T,))
        self.post.clear()
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.T}]")
        A.maintain(self.postfach)
        self.assertEqual((geaendert[-1][2], self.zustand()), ("CANCELLED", "cancelled"))

    # --- J54: absagen oder verlegen per Klick

    def gebucht(self, beginn=None):
        self.angebot((self.M, 0))
        if beginn:
            with contextlib.closing(A.journal()) as db, db:
                slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])
                slot["start"] = beginn
                db.execute("UPDATE offer SET slot=?", (json.dumps(slot),))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})
        self.post.clear(); self.bestaetigungen.clear(); self.abgelegt.clear(); A._links["next"] = 0

    def link(self, verb, absender="Erika Beispiel <patientin@example.org>", text="Ich sage den Termin am Montag, 11.01.2027, 09:00 Uhr ab."):
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = absender, "praxis@example.org", "<link@example.org>"
        nachricht["Subject"] = ("Terminabsage [ABSAGE " if verb == "ABSAGE" else "Terminverlegung [VERLEGEN ") + self.M + "]"
        nachricht.set_content(text + "\n\nGesendet von meinem iPhone")
        roh = nachricht.as_bytes()
        self.post[3] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
        A.maintain(self.postfach)

    def test_bestaetigung_traegt_absage_und_verlegungslink(self):
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        zeile, paare = self.verweise[0][0]
        self.assertTrue(zeile.startswith("Wir bestätigen den Termin für Erika Beispiel"))
        self.assertEqual([p[0] for p in paare], ["Termin absagen", "Anderen Termin wünschen"])
        self.assertIn("%5BABSAGE%20" + self.M + "%5D", paare[0][1])
        self.assertIn("%5BVERLEGEN%20" + self.M + "%5D", paare[1][1])
        self.assertEqual(self.bestaetigungen[0][-1], wording.DE["change_hint"])
        with contextlib.closing(A.journal()) as db:
            self.assertEqual(db.execute("SELECT code FROM linked").fetchall()[0][0], self.M)

    def test_absage_per_link_gibt_sofort_frei(self):
        self.gebucht()
        self.link("ABSAGE")
        self.assertEqual((self.stand(), self.kalender[-1]), ({self.M: "cancelled"}, ("ABSAGE", "Erika Beispiel", "frei geworden")))
        self.assertIn("wie gewünscht abgesagt", self.bestaetigungen[0][0])
        self.assertTrue(self.hinweise()[-1].startswith("Absage per Link: Termin am Montag, 11.01.2027, 09:00 Uhr"))
        self.assertIn((3, "Erledigt"), self.abgelegt)
        A._links["next"] = 0
        A.maintain(self.postfach)                                       # nur einmal
        self.assertEqual(len(self.bestaetigungen), 1)

    def test_absage_per_link_kurzfristig_vorbei_fremd(self):
        jetzt = int(time.time())
        self.gebucht(beginn=jetzt + 5 * 3600)
        self.link("ABSAGE", text="Ich sage ab.")
        self.assertTrue(self.hinweise()[-1].startswith("KURZFRISTIG FREI: "))
        self.tearDown(); self.setUp()
        self.gebucht(beginn=jetzt + 3 * 86400)
        self.link("ABSAGE", absender="Fremd <fremd@example.org>")
        self.assertEqual((self.stand(), self.bestaetigungen), ({self.M: "booked"}, []))
        with contextlib.closing(A.journal()) as db, db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0]); slot["start"] = jetzt - 60
            db.execute("UPDATE offer SET slot=?", (json.dumps(slot),))
        self.post.clear(); A._links["next"] = 0
        self.link("ABSAGE")
        self.assertIn("nach Terminbeginn", self.hinweise()[-1])
        self.assertEqual(self.stand(), {self.M: "booked"})

    def test_verlegen_per_link_bleibt_bei_der_mfa(self):
        self.gebucht()
        self.link("VERLEGEN", text="Ich möchte den Termin am Montag, 11.01.2027, 09:00 Uhr verlegen. Besser passen würde mir: freitags")
        self.assertEqual((self.stand(), self.bestaetigungen, self.abgelegt), ({self.M: "booked"}, [], []))
        self.assertIn("Verlegungswunsch per Link", self.hinweise()[-1])

    def test_nachtrag_fuer_alte_bestaetigungen(self):
        self.gebucht()
        with contextlib.closing(A.journal()) as db, db:
            db.execute("DELETE FROM linked")
        alt = A.settings
        self.addCleanup(setattr, A, "settings", alt)
        A._follow["next"] = 0
        A.maintain(self.postfach)
        self.assertEqual(self.bestaetigungen, [])                        # ab Werk aus
        A.settings = lambda: dict(alt(), followup_links=True)
        A._follow["next"] = 0
        A.maintain(self.postfach)
        self.assertTrue(self.bestaetigungen[0][0].startswith("für Ihren Termin am Montag, 11.01.2027, 09:00 Uhr"))
        self.assertEqual([p[0] for p in self.verweise[-1][0][1]], ["Termin absagen", "Anderen Termin wünschen"])
        A._follow["next"] = 0
        A.maintain(self.postfach)
        self.assertEqual(len(self.bestaetigungen), 1)                     # einmal je Termin
        with contextlib.closing(A.journal()) as db:                       # J58: eine Antwort auf den Nachtrag gilt wie eine auf die Bestätigung
            self.assertEqual(db.execute("SELECT count(*) FROM receipt WHERE code=?", (self.M,)).fetchone()[0], 2)

    # --- J51: Zusage und Nachrückwunsch mit einem Klick; J53: Angebot an Nachrücker

    def nachrueck_attrappen(self):
        erstellt, geaendert = [], []
        plan = NachrueckDav().plan
        alt = {n: getattr(N, n) for n in ("planning", "create", "change", "list_url", "entries", "call")}
        self.addCleanup(lambda: [setattr(N, n, v) for n, v in alt.items()])
        N.planning = lambda dav, fresh=False: plan
        N.create = lambda *a, **k: erstellt.append(a + ((k["note"],) if k.get("note") else ())) or "https://cloud.example.org/w/neu.ics"
        N.change = lambda dav, url, fields=None, status=None, due=None, extra=None, drop=(): geaendert.append((status, due, extra, tuple(drop))) or {}
        return erstellt, geaendert

    def test_zusage_mit_nachrueckwunsch(self):
        erstellt, geaendert = self.nachrueck_attrappen()
        self.angebot((self.M, 0))
        with contextlib.closing(A.journal()) as db, db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])
            slot.update(nr=True, kind="vorsorge", doctor="Dr. Erika Muster", uid="vp-55", title="kv:")
            db.execute("UPDATE offer SET slot=?", (json.dumps(slot),))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\nTelefon: 0151 2345 6789\nSMS-Erinnerung (ja/nein): ja",
                     betreff=f"Terminbestätigung [OK NR {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})
        a = erstellt[0]
        self.assertEqual(a[3:13], ("KV", "p1", dt.date.today().isoformat(), "2027-01-10", False, "Beispiel", "Erika", "patientin@example.org", "0151 2345 6789", ("ja", "ja")))
        self.assertEqual(a[13]["X-VISITPLAN-HOLDS"], "vp-55")
        self.assertIn(wording.DE["wl_booked"], self.bestaetigungen[0])
        austragen = [paare for zeile, paare in self.verweise[0] if zeile == wording.DE["wl_booked"]][0]
        self.assertEqual(austragen[0][0], "Nicht mehr auf die Nachrückliste")
        with contextlib.closing(A.journal()) as db:
            self.assertEqual(tuple(db.execute("SELECT state, holds FROM waiter").fetchone()), ("consented", self.M))
        # J54: Absage des gebuchten Termins beendet den Eintrag.
        self.post.clear(); A._links["next"] = 0
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = "Erika Beispiel <patientin@example.org>", "praxis@example.org", "<x@example.org>"
        nachricht["Subject"] = "Terminabsage [ABSAGE " + self.M + "]"
        nachricht.set_content("Ich sage ab.")
        roh = nachricht.as_bytes()
        self.post[4] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
        A.maintain(self.postfach)
        self.assertEqual(geaendert[-1][0], "CANCELLED")

    def test_link_fuer_nachrueckwunsch_im_angebot(self):
        self.assertEqual(A.subject_commands("Terminbestätigung [OK+NR ABCDEF0123]"), {"ABCDEF0123": "OK"})
        self.assertEqual(A.nr_codes("Terminbestätigung [OK+NR ABCDEF0123]"), {"ABCDEF0123"})
        zeile = {"code": "ABCDEF0123", "label": "A", "name": "", "deadline": int(time.time()) + 3600,
                 "slot": json.dumps({"start": stempel(2027, 1, 11, 9, 0), "label": "A", "nr": True})}
        html = A.offer_html([zeile], ZONE, dict(wording.DE), False, "praxis@example.org")
        self.assertIn("und gern früher, falls etwas frei wird", html)
        self.assertIn("%5BOK%20NR%20ABCDEF0123%5D", html)
        # Ein Mailprogramm macht aus „+“ ein Leerzeichen (gesehen am 2026-12-01): beide Schreibweisen gelten.
        for betreff in ("Terminbestätigung [OK NR ABCDEF0123]", "Terminbestätigung [OKNR ABCDEF0123]", "Terminbestätigung [OK+NR ABCDEF0123]"):
            self.assertEqual((A.subject_commands(betreff), A.nr_codes(betreff)), ({"ABCDEF0123": "OK"}, {"ABCDEF0123"}))

    def test_vorbereitete_mails_sind_hoeflich(self):
        # J75: Anrede, freundlicher Satz, Gruß und Name; der Betreff von „Keiner passt“ ist keine „Terminabsage“.
        from urllib.parse import unquote
        zeile = {"code": "ABCDEF0123", "label": "A", "name": "Erika Beispiel", "deadline": int(time.time()) + 3600,
                 "slot": json.dumps({"start": stempel(2027, 1, 11, 9, 0), "label": "A"})}
        html = unquote(A.offer_html([zeile], ZONE, dict(wording.DE), False, "praxis@example.org"))
        self.assertIn("Guten Tag,\r\n\r\nvielen Dank für Ihr Angebot. Gern bestätige ich den Termin am", html)
        self.assertIn("\r\n\r\nViele Grüße\r\nErika Beispiel", html)
        self.assertIn("subject=Rückmeldung zu den Terminvorschlägen [NO ABCDEF0123]", html)
        self.assertNotIn("Terminabsage", html)
        for paar in A.change_pairs({"sender": "praxis@example.org"}, "ABCDEF0123", {"start": stempel(2027, 1, 11, 9, 0)}, ZONE, dict(wording.DE)):
            self.assertTrue(unquote(paar[1]).split("body=")[1].startswith("Guten Tag,"))
        # Die Antwort mit Anrede, Satz, Gruß und Name enthält nichts weiter; die alten Sätze gelten weiter.
        felder = {"name": "Vor- und Nachname", "phone": "Telefon", "sms": "SMS-Erinnerung (ja/nein)"}
        neu = wording.polite(wording.DE, wording.DE["ok_body"].format(when="Montag, 11.01.2027, 09:00 Uhr"), "", "Erika Beispiel")
        self.assertTrue(A.nothing_more(neu, felder, ["Erika Beispiel"]))
        self.assertTrue(A.nothing_more("Ich bestätige den Termin am Montag, 11.01.2027, 09:00 Uhr.", felder, []))
        # 0.10.61: das Mailprogramm bricht den Satz um; es bleibt trotzdem nichts weiter in der Mail.
        umbruch = "Guten Tag,\n\nvielen Dank für Ihr Angebot. Gern bestätige ich den Termin am Dienstag,\n05.01.2027, 11:00 Uhr.\n\nViele Grüße\n"
        self.assertTrue(A.nothing_more(umbruch, felder, []))
        self.assertTrue(A.nothing_more("Ich bestätige den Termin am Dienstag,\n05.01.2027, 11:00 Uhr.", felder, []))   # alter Satz
        self.assertFalse(A.nothing_more(umbruch + "Muss ich nüchtern kommen\n", felder, []))
        self.assertFalse(A.nothing_more("vielen Dank für Ihr\nAngebot. Gern bestätige ich den Termin am Dienstag, 05.01.2027, 11:00 Uhr. Bitte auch ein Rezept.", felder, []))

    def test_link_mit_nummer_aus_der_anfrage(self):
        # J71: die Nummer aus der Anfrage steht schon im Formular der vorbereiteten Antwort; SMS bleibt beim „nein“.
        zeile = {"code": "ABCDEF0123", "label": "A", "name": "Erika Beispiel", "deadline": int(time.time()) + 3600,
                 "slot": json.dumps({"start": stempel(2027, 1, 11, 9, 0), "label": "A", "phone_mail": "0173 1234567"})}
        html = A.offer_html([zeile], ZONE, dict(wording.DE), False, "praxis@example.org")
        self.assertIn("Telefon%3A%200173%201234567%0D%0ASMS-Erinnerung%20%28ja%2Fnein%29%3A%20nein", html)
        ohne = A.offer_html([dict(zeile, slot=json.dumps({"start": stempel(2027, 1, 11, 9, 0), "label": "A"}))], ZONE, dict(wording.DE), False, "praxis@example.org")
        self.assertIn("Telefon%3A%20%0D%0A", ohne)

    def nachruecker_angebot(self, halten=True, anmerkung=""):
        erstellt, geaendert = self.nachrueck_attrappen()
        start = stempel(2027, 1, 12, 10, 30)
        bisher = stempel(2027, 1, 22, 9, 0)
        props = []
        for n, v in (("STATUS", "IN-PROCESS"), ("X-VISITPLAN-OFFER", "vp-frei"), ("X-VISITPLAN-OFFER-UNTIL", "20270111T170000Z"),
                     ("X-VISITPLAN-HOLDS", "vp-alt" if halten else ""), ("X-VISITPLAN-HOLDS-AT", "20270122T080000Z" if halten else ""),
                     ("DESCRIPTION", "Name: Beispiel\nVorname: Erika\nE-Mail: patientin@example.org\nAngebot per Mail: ja\nAnmerkung: " + anmerkung)):
            N.put(props, n, v)
        N.list_url = lambda dav, key, who: "https://cloud.example.org/liste/"
        N.entries = lambda dav, url, **kw: [("/liste/w1.ics", props)]
        N.call = lambda *a, **k: (b"BEGIN:VCALENDAR\r\nBEGIN:VTODO\r\nX-VISITPLAN-DECLINED:vp-0\r\nEND:VTODO\r\nEND:VCALENDAR\r\n", {})
        self.uids["vp-frei"] = ("termine_a", "/frei.ics", start, start + 900)
        dav = A.client()
        dav.base = "https://cloud.example.org"
        A.client = lambda: dav
        A._nr.update(next=0, answers=0)
        with contextlib.closing(A.journal()) as db:
            A.nr_offers(db, self.postfach, stempel(2027, 1, 11, 9, 0))
        return geaendert

    def nr_antwort(self, verb, code, jetzt):
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = "Erika Beispiel <patientin@example.org>", "praxis@example.org", "<nr-" + verb + str(jetzt) + "@example.org>"
        nachricht["Subject"] = "Früherer Termin frei [NR-" + verb + " " + code + "]"
        nachricht.set_content("Ich nehme den angebotenen Termin am Dienstag, 12. Januar, um 10:30 Uhr an." if verb == "OK" else "Ich nehme den angebotenen Termin nicht an.")
        roh = nachricht.as_bytes()
        self.post.clear()
        self.post[5] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
        A._nr["answers"] = 0
        with contextlib.closing(A.journal()) as db:
            A.nr_answers(db, self.postfach, jetzt)

    def angebotscode(self):
        with contextlib.closing(A.journal()) as db:
            return db.execute("SELECT code, state FROM nr_offer").fetchone()

    def test_angebot_an_nachruecker_text(self):
        self.nachruecker_angebot()
        zeilen = self.bestaetigungen[0]
        self.assertEqual(zeilen[:3], ["Möchten Sie früher kommen? Wir können Ihnen Dienstag, 12. Januar, um 10:30 Uhr anbieten.",
                                      "Ihr bisheriger Termin ist Freitag, 22. Januar, um 09:00 Uhr.",
                                      "Sie können bis Montag, 11. Januar, um 18:00 Uhr entscheiden. Wenn Sie nichts tun, behalten Sie Ihren bisherigen Termin."])
        self.assertEqual([p[0] for p in self.verweise[0][0][1]], ["Früheren Termin annehmen", "Bisherigen Termin behalten"])
        self.assertEqual(self.verweise[0][1][1][0][0], "Nicht mehr auf die Nachrückliste")
        self.assertEqual(self.angebotscode()[1], "sent")
        with contextlib.closing(A.journal()) as db:                      # nur einmal je Platz und Eintrag
            A._nr["next"] = 0
            A.nr_offers(db, self.postfach, stempel(2027, 1, 11, 9, 5))
        self.assertEqual(len(self.bestaetigungen), 1)

    def test_nachruecker_nimmt_an_dann_nochmal(self):
        geaendert = self.nachruecker_angebot()
        code = self.angebotscode()[0]
        self.bestaetigungen.clear()
        self.nr_antwort("OK", code, stempel(2027, 1, 11, 10, 0))
        self.assertEqual(self.bestaetigungen[0], ["Ihr Termin ist jetzt Dienstag, 12. Januar, um 10:30 Uhr.",
                                                  "Ihren Termin Freitag, 22. Januar, um 09:00 Uhr haben wir freigegeben.",
                                                  "Für Sie gilt jetzt: Dienstag, 12. Januar, um 10:30 Uhr."])
        self.assertIn(("GEHALTEN", "confirm", stempel(2027, 1, 12, 10, 30)), self.kalender)
        self.assertEqual(self.kalender[-1], ("ALT FREI", "vp-alt", "Erika Beispiel"))
        self.assertEqual(geaendert[-1][0], "COMPLETED")
        self.assertEqual(self.angebotscode()[1], "accepted")
        self.assertIn((5, "Erledigt"), self.abgelegt)
        self.bestaetigungen.clear()
        self.nr_antwort("NO", code, stempel(2027, 1, 11, 10, 5))           # zweiter Klick: erste Entscheidung gilt
        self.assertEqual(self.bestaetigungen[0], ["Sie haben auf dieses Angebot bereits geantwortet.", "Für Sie gilt jetzt: Dienstag, 12. Januar, um 10:30 Uhr."])

    def test_nachruecker_bringt_den_zusatz_in_den_neuen_termin(self):
        # J36: der Vermerk aus dem Listeneintrag steht nach dem Ja im gebuchten Platz.
        self.nachruecker_angebot(anmerkung="Rollstuhl · Zusatz: Ultraschall (laut Mail)")
        self.nr_antwort("OK", self.angebotscode()[0], stempel(2027, 1, 11, 10, 0))
        self.assertIn(("gehalten confirm", "Zusatz: Ultraschall (laut Mail)"), self.vermerke)

    def test_nachruecker_behaelt_zu_spaet_und_alter_termin_geaendert(self):
        geaendert = self.nachruecker_angebot()
        code = self.angebotscode()[0]
        self.bestaetigungen.clear()
        self.nr_antwort("NO", code, stempel(2027, 1, 11, 10, 0))
        self.assertEqual(self.bestaetigungen[0][-1], "Für Sie gilt jetzt: Freitag, 22. Januar, um 09:00 Uhr.")
        self.assertEqual((geaendert[-1][0], geaendert[-1][2]), ("NEEDS-ACTION", {"X-VISITPLAN-DECLINED": "vp-0 vp-frei"}))
        # zu spät
        self.tearDown(); self.setUp()
        self.nachruecker_angebot()
        code = self.angebotscode()[0]
        self.bestaetigungen.clear()
        self.nr_antwort("OK", code, stempel(2027, 1, 11, 19, 0))
        self.assertEqual(self.angebotscode()[1], "lapsed")                 # Frist abgelaufen: Platz zurück, ohne eigene Mail
        self.assertEqual(self.bestaetigungen[0], ["Das Angebot ist leider abgelaufen oder der Termin schon vergeben.", "Für Sie gilt jetzt: Freitag, 22. Januar, um 09:00 Uhr."])
        self.assertIn(("GEHALTEN", "release", stempel(2027, 1, 12, 10, 30)), self.kalender)
        # bisheriger Termin geändert
        self.tearDown(); self.setUp()
        self.nachruecker_angebot()
        self.altfrei = False
        code = self.angebotscode()[0]
        self.bestaetigungen.clear()
        self.nr_antwort("OK", code, stempel(2027, 1, 11, 10, 0))
        self.assertIn("Ihren Termin Freitag, 22. Januar, um 09:00 Uhr klären wir mit Ihnen.", self.bestaetigungen[0])
        self.assertIn("sieht anders aus", self.hinweise()[-1])

    def test_nachruecker_traegt_sich_aus(self):
        geaendert = self.nachruecker_angebot()
        code = self.angebotscode()[0]
        self.bestaetigungen.clear()
        self.nr_antwort("NEIN", code, stempel(2027, 1, 11, 10, 0))
        self.assertIn(("GEHALTEN", "release", stempel(2027, 1, 12, 10, 30)), self.kalender)   # der festgehaltene Platz wird frei
        self.assertEqual(geaendert[-1][0], "CANCELLED")
        self.assertEqual(self.bestaetigungen[0], ["Wir haben Sie wie gewünscht von unserer Nachrückliste genommen.", "Für Sie gilt jetzt: Freitag, 22. Januar, um 09:00 Uhr."])
        self.assertEqual(self.angebotscode()[1], "left")

    def test_nachruecker_ohne_termin(self):
        self.nachruecker_angebot(halten=False)
        self.assertTrue(self.bestaetigungen[0][0].startswith("Sie stehen auf unserer Nachrückliste. Wir können Ihnen Dienstag, 12. Januar, um 10:30 Uhr anbieten."))
        self.assertEqual([p[0] for p in self.verweise[0][0][1]], ["Termin annehmen", "Nein, danke"])
        code = self.angebotscode()[0]
        self.bestaetigungen.clear()
        self.nr_antwort("NO", code, stempel(2027, 1, 11, 10, 0))
        self.assertEqual(self.bestaetigungen[0][-1], "Sie haben derzeit keinen Termin bei uns.")

    # --- J58: freie Antworten auf Johns Mails, Modell mit wörtlichem Beleg

    def frei(self, text, bezug="<quittung@example.org>", jetzt=None, betreff="Re: Früherer Termin frei", absender="Erika Beispiel <patientin@example.org>"):
        nachricht = EmailMessage(policy=policy.default)
        self.nr = getattr(self, "nr", 5) + 1                              # jede Antwort eine eigene Mail
        nachricht["From"], nachricht["To"], nachricht["Message-ID"], nachricht["In-Reply-To"] = absender, "praxis@example.org", f"<frei{self.nr}@example.org>", bezug
        nachricht["Subject"] = betreff
        nachricht.set_content(text + "\n\n> Möchten Sie früher kommen? Bitte nehmen Sie mich von der Liste.")
        roh = nachricht.as_bytes()
        self.post.clear()
        self.post[self.nr] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
        MODEL["calls"] = 0
        A._free["next"] = 0
        with contextlib.closing(A.journal()) as db:
            A.free_answers(db, self.postfach, jetzt or stempel(2027, 1, 11, 10, 0))

    def test_frei_nachruecker_nimmt_an(self):
        geaendert = self.nachruecker_angebot()
        self.bestaetigungen.clear()
        MODEL["reply"] = {"handlung": "annehmen", "beleg": "den früheren nehme ich gern", "mehrere_anliegen": False}
        self.frei("Hallo, den früheren nehme ich gern!\nViele Grüße\nErika Beispiel")
        self.assertEqual((MODEL["calls"], self.angebotscode()[1], geaendert[-1][0]), (1, "accepted", "COMPLETED"))
        self.assertIn(("GEHALTEN", "confirm", stempel(2027, 1, 12, 10, 30)), self.kalender)
        self.assertEqual(self.bestaetigungen[0][-1], "Für Sie gilt jetzt: Dienstag, 12. Januar, um 10:30 Uhr.")
        self.assertIn((self.nr, "Erledigt"), self.abgelegt)
        self.assertIn("freie Antwort", self.hinweise()[-1])
        self.assertEqual(A.mail_status("", f"<frei{self.nr}@example.org>"), "John: Freie Antwort auf Angebot an Nachrücker: früheren Termin angenommen")
        with contextlib.closing(A.journal()) as db:                       # nur einmal gelesen
            A._free["next"] = 0
            A.free_answers(db, self.postfach, stempel(2027, 1, 11, 10, 5))
        self.assertEqual((MODEL["calls"], len(self.bestaetigungen)), (1, 1))

    def test_frei_nachruecker_traegt_sich_aus_und_behaelt(self):
        geaendert = self.nachruecker_angebot()
        self.bestaetigungen.clear()
        MODEL["reply"] = {"handlung": "austragen", "beleg": "Bitte nehmen Sie mich von der Liste", "mehrere_anliegen": False}
        self.frei("Bitte nehmen Sie mich von der Liste, ich brauche keinen früheren Termin.")
        self.assertEqual((self.angebotscode()[1], geaendert[-1][0]), ("left", "CANCELLED"))
        self.assertEqual(self.bestaetigungen[0][0], "Wir haben Sie wie gewünscht von unserer Nachrückliste genommen.")
        self.tearDown(); self.setUp()
        self.nachruecker_angebot()
        MODEL["reply"] = {"handlung": "behalten", "beleg": "ich bleibe bei meinem Termin", "mehrere_anliegen": False}
        self.frei("Danke, ich bleibe bei meinem Termin.")
        self.assertEqual(self.angebotscode()[1], "declined")

    def test_frei_ohne_beleg_unklar_oder_mehreres_bleibt_bei_der_mfa(self):
        for antwort in ({"handlung": "annehmen", "beleg": "ja den nehme ich", "mehrere_anliegen": False},     # Beleg steht nicht im Text
                        {"handlung": "annehmen", "beleg": "den früheren nehme ich gern", "mehrere_anliegen": True},
                        {"handlung": "unklar", "beleg": "vielleicht", "mehrere_anliegen": False},
                        {"handlung": "annehmen", "beleg": "Bitte nehmen Sie mich von der Liste", "mehrere_anliegen": False}):   # nur im Zitat
            self.tearDown(); self.setUp()
            self.nachruecker_angebot()
            self.bestaetigungen.clear()
            MODEL["reply"] = antwort
            self.frei("Vielleicht, den früheren nehme ich gern, aber brauche ich ein Rezept?")
            self.assertEqual((self.angebotscode()[1], self.bestaetigungen, self.abgelegt), ("sent", [], []), antwort)
            self.assertIn("nicht eindeutig", self.hinweise()[-1])
            self.assertIn("bitte lesen", A.mail_status("", f"<frei{self.nr}@example.org>"))

    def test_frei_link_fremde_adresse_und_modell_weg(self):
        self.nachruecker_angebot()
        self.bestaetigungen.clear()
        MODEL["reply"] = {"handlung": "annehmen", "beleg": "den früheren nehme ich gern", "mehrere_anliegen": False}
        code = self.angebotscode()[0]
        self.frei("den früheren nehme ich gern", betreff="Früherer Termin frei [NR-OK " + code + "]")    # Link: eigener Weg, kein Modell
        self.frei("den früheren nehme ich gern", absender="Fremd <fremd@example.org>")
        self.assertEqual((MODEL["calls"], self.angebotscode()[1]), (0, "sent"))
        MODEL["fail"] = True
        self.frei("den früheren nehme ich gern")
        self.assertEqual((MODEL["calls"], self.angebotscode()[1]), (1, "sent"))
        MODEL["fail"] = False
        self.frei("den früheren nehme ich gern")                            # später erneut gelesen
        self.assertEqual(self.angebotscode()[1], "accepted")

    def test_frei_zustimmung_zur_nachrueckliste(self):
        geaendert = self.nachrueckeintrag()
        with contextlib.closing(A.journal()) as db:
            A.remember_mail(db, {"Message-ID": "<mfa@example.org>"}, "waiter", "ABCDEF0123", int(time.time()))
        MODEL["reply"] = {"handlung": "zustimmen_mail", "beleg": "Sie dürfen mir freie Termine gern per E-Mail anbieten", "mehrere_anliegen": False}
        self.frei("Sie dürfen mir freie Termine gern per E-Mail anbieten. Danke!", bezug="<mfa@example.org>", jetzt=int(time.time()))
        self.assertEqual((geaendert[0][1], self.zustand()), ({"Angebot per Mail": "ja"}, "consented"))
        self.assertIn((self.nr, "Erledigt"), self.abgelegt)
        self.assertEqual(self.verweise[0][0][1][0][0], "Nicht mehr auf die Nachrückliste")
        # „ja gerne“ ist keine Zustimmung zu Angeboten per Mail (J58 (4)).
        geaendert = self.nachrueckeintrag()
        with contextlib.closing(A.journal()) as db:
            A.remember_mail(db, {"Message-ID": "<mfa@example.org>"}, "waiter", "ABCDEF0123", int(time.time()))
        MODEL["reply"] = {"handlung": "zustimmen_mail", "beleg": "Ja gerne", "mehrere_anliegen": False}
        self.frei("Ja gerne.", bezug="<mfa@example.org>", jetzt=int(time.time()))
        self.assertEqual((geaendert, self.zustand()), ([], "sent"))
        self.assertIn("nicht eindeutig", self.hinweise()[-1])

    def test_frei_zustimmung_per_sms_nur_mit_mobilnummer(self):
        for nummer, erwartet in (("0151 2345 6789", {"Angebot per Mail": "nein", "Telefon": "0151 2345 6789", "Angebot per SMS": "ja"}), ("030 1234567", None)):
            self.tearDown(); self.setUp()
            geaendert = self.nachrueckeintrag()
            with contextlib.closing(A.journal()) as db:
                A.remember_mail(db, {"Message-ID": "<mfa@example.org>"}, "waiter", "ABCDEF0123", int(time.time()))
            MODEL["reply"] = {"handlung": "zustimmen_sms", "beleg": "gern per SMS an " + nummer, "mehrere_anliegen": False}
            self.frei("Bitte gern per SMS an " + nummer, bezug="<mfa@example.org>", jetzt=int(time.time()))
            self.assertEqual(geaendert[0][1] if geaendert else None, erwartet)

    def test_frei_mit_angebot_zuerst_die_termine(self):
        geaendert = self.nachrueckeintrag()
        self.angebot((self.M, 0))                                        # dieselbe Mail bot auch Termine an
        with contextlib.closing(A.journal()) as db:
            A.remember_mail(db, {"Message-ID": self.ANGEBOT}, "waiter", "ABCDEF0123", int(time.time()))
        MODEL["reply"] = {"handlung": "austragen", "beleg": "nicht mehr auf die Liste", "mehrere_anliegen": False}
        self.frei("Bitte nicht mehr auf die Liste.", bezug=self.ANGEBOT, jetzt=int(time.time()))
        self.assertEqual((MODEL["calls"], geaendert), (0, []))            # Angebot offen: erst J12
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET state='booked'")
        self.frei("Der Termin passt, danke.", bezug=self.ANGEBOT, jetzt=int(time.time()))
        self.assertEqual(MODEL["calls"], 0)                               # kein Wort zur Nachrückliste: kein Modell
        self.frei("Bitte nicht mehr auf die Liste.", bezug=self.ANGEBOT, jetzt=int(time.time()))
        self.assertEqual((geaendert[0][2], self.zustand()), ("CANCELLED", "cancelled"))

    def test_frei_auf_buchungsbestaetigung_austragen_und_verlegen(self):
        erstellt, geaendert = self.nachrueck_attrappen()
        self.angebot((self.M, 0))
        with contextlib.closing(A.journal()) as db, db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])
            slot.update(nr=True, kind="vorsorge", doctor="Dr. Erika Muster", uid="vp-55", title="kv:")
            db.execute("UPDATE offer SET slot=?", (json.dumps(slot),))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\nTelefon: 0151 2345 6789\nSMS-Erinnerung (ja/nein): ja",
                     betreff=f"Terminbestätigung [OK NR {self.M}]")
        A.maintain(self.postfach)
        self.bestaetigungen.clear(); self.post.clear()
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"], nachricht["In-Reply-To"] = "Erika Beispiel <patientin@example.org>", "praxis@example.org", "<aus@example.org>", "<quittung@example.org>"
        nachricht.set_content("Den Termin behalte ich, aber bitte nehmen Sie mich von der Nachrückliste.")
        roh = nachricht.as_bytes()
        self.post[2] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
        MODEL["reply"] = {"anliegen": "austragen", "beleg": "bitte nehmen Sie mich von der Nachrückliste"}
        A._cancel["next"] = 0
        A.maintain(self.postfach)
        self.assertEqual((self.stand(), geaendert[-1][0]), ({self.M: "booked"}, "CANCELLED"))
        with contextlib.closing(A.journal()) as db:
            self.assertEqual(db.execute("SELECT state FROM waiter").fetchone()[0], "cancelled")
        self.assertEqual(self.bestaetigungen[0], [wording.DE["wl_off"]])
        # Verlegungswunsch als Antwort: Termin bleibt, Hinweis und Statuszeile wie beim Link.
        self.tearDown(); self.setUp()
        self.gebucht_und_absage(text="Können wir den Termin auf Freitag verschieben?", modell={"anliegen": "verschieben", "beleg": "Können wir den Termin auf Freitag verschieben?"})
        self.assertEqual((self.stand(), self.bestaetigungen), ({self.M: "booked"}, []))
        self.assertIn("Verlegungswunsch als Antwort", self.hinweise()[-1])
        self.assertTrue(A.mail_status("", "<absage@example.org>").startswith("John: Verlegungswunsch: Termin Montag, 11.01.2027"))

    # --- J38: nachgereichte Telefonnummer

    def nachreichen(self, text, alt=False):
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\nTelefon:\n", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertIn(wording.DE["missing"], self.bestaetigungen[0])
        if alt:
            with contextlib.closing(A.journal()) as db, db:
                db.execute("DELETE FROM asked")
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"], nachricht["In-Reply-To"] = "Erika Beispiel <patientin@example.org>", "praxis@example.org", "<tel@example.org>", "<quittung@example.org>"
        nachricht.set_content(text + "\n\n> Wir bestätigen den Termin für Erika Beispiel am 11.01.2027 09:00.")
        roh = nachricht.as_bytes()
        self.post.clear(); self.abgelegt.clear(); self.bestaetigungen.clear()
        self.post[2] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
        MODEL.update(reply={"anliegen": "anderes", "beleg": "x"}, calls=0)
        A._cancel["next"] = 0
        A.maintain(self.postfach)

    def test_mobilnummer_wird_eingetragen_ohne_modell(self):
        self.nachreichen("Gerne, hier meine Nummer: 0151 2345 6789\nViele Grüße")
        self.assertEqual((self.kalender[-1], MODEL["calls"]), (("KONTAKT", "0151 2345 6789", "ja"), 0))
        self.assertEqual(self.bestaetigungen, [])                         # die Bestätigung hatte die Verwendung schon genannt
        self.assertEqual(self.abgelegt, [(2, "Erledigt")])
        self.assertIn("Telefon nachgetragen, SMS-Erinnerung ja.", self.hinweise()[-1])

    def test_alte_bestaetigung_festnetz_und_keine_sms(self):
        self.nachreichen("Meine Nummer ist 030 1234567.", alt=True)
        self.assertEqual(self.kalender[-1], ("KONTAKT", "030 1234567", "festnetz"))
        self.assertTrue(self.bestaetigungen[0][0].startswith("Vielen Dank, wir haben Ihre Telefonnummer"))
        self.assertEqual(len(self.bestaetigungen[0]), 1)                     # keine SMS versprochen
        self.assertNotIn("Festnetz", self.hinweise()[-1])                    # nur im Kalender
        self.tearDown(); self.setUp()
        self.nachreichen("Bitte keine SMS.")
        self.assertEqual(self.kalender[-1], ("KONTAKT", "", "nein"))
        self.assertIn("abbestellt", self.bestaetigungen[0][0])

    def test_andere_nummer_oder_mehr_text_bleibt_bei_der_mfa(self):
        self.kontakt = "other"
        self.nachreichen("0151 2345 6789")
        self.assertEqual((self.bestaetigungen, self.abgelegt), ([], []))
        self.assertIn("schon eine andere Nummer", self.hinweise()[-1])
        self.tearDown(); self.setUp()
        self.nachreichen("Ich muss leider absagen, Nummer 0151 2345 6789")  # Absagewort: kein J38, das Modell entscheidet (J31)
        self.assertEqual((MODEL["calls"], [k for k in self.kalender if k[0] == "KONTAKT"]), (1, []))

    def test_nummern_im_text(self):
        self.assertEqual(A.phones_in("Meine Nummer: 0151 2345 6789, am 12.01.2027 um 10:00"), ["0151 2345 6789"])
        self.assertEqual(A.phones_in("+49 (0)30 1234567"), ["+49 (0)30 1234567"])
        self.assertEqual(A.phones_in("Termin 12.01. passt"), [])

    # --- Absage als Antwort auf die Buchungsbestätigung

    def gebucht_und_absage(self, text="Guten Tag! Ich muss diesen Termin stornieren.", absender="Erika Beispiel <patientin@example.org>",
                           modell=None, bezug="<quittung@example.org>"):
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\nTelefon: 030 23125 117\n", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"], nachricht["In-Reply-To"] = absender, "praxis@example.org", "<absage@example.org>", bezug
        nachricht.set_content(text + "\n\n> Wir bestätigen den Termin für Erika Beispiel am 11.01.2027 09:00.")
        roh = nachricht.as_bytes()
        self.post[2] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
        MODEL["reply"] = modell or {"anliegen": "absagen", "beleg": "Ich muss diesen Termin stornieren."}
        MODEL["calls"] = 0
        self.bestaetigungen.clear()
        A._cancel["next"] = 0
        A.maintain(self.postfach)

    def test_absage_auf_die_bestaetigung_gibt_den_termin_frei(self):
        self.gebucht_und_absage()
        self.assertEqual(self.stand(), {self.M: "cancelled"})
        self.assertEqual(self.kalender[-1], ("ABSAGE", "Erika Beispiel"))
        self.assertEqual(self.bestaetigungen, [["Wir haben Ihren Termin am 11.01.2027 09:00 wie gewünscht abgesagt. Weitere Anliegen werden ggf. durch das Team der Praxis bearbeitet."]])
        self.assertIn("Absage per Mail: Termin am 11.01.2027 09:00", self.hinweise()[-1])
        self.assertEqual(self.abgelegt, [(1, "Erledigt"), (2, "Erledigt")])           # J39: Zusage und Absage abgelegt
        A._cancel["next"] = 0
        A.maintain(self.postfach)                                      # wird nur einmal bearbeitet
        self.assertEqual((MODEL["calls"], len(self.bestaetigungen)), (1, 1))

    def test_absage_mit_weiterer_bitte_bleibt_im_posteingang(self):
        self.gebucht_und_absage(text="Ich muss diesen Termin stornieren. Das Rezept hole ich trotzdem ab.")
        self.assertEqual((self.stand(), self.abgelegt), ({self.M: "cancelled"}, [(1, "Erledigt")]))

    def test_absage_andere_mitteilung_aendert_nichts(self):
        self.gebucht_und_absage(text="Vielen Dank, meine Nummer ist 030 000000.", modell={"anliegen": "anderes", "beleg": "Vielen Dank"})
        self.assertEqual((self.stand(), self.bestaetigungen), ({self.M: "booked"}, []))
        self.assertNotIn(("ABSAGE", "Erika Beispiel"), self.kalender)

    def test_absage_beleg_steht_nicht_in_der_antwort(self):
        self.gebucht_und_absage(text="Kann ich auch später kommen?", modell={"anliegen": "absagen", "beleg": "Ich sage den Termin ab"})
        self.assertEqual(self.stand(), {self.M: "booked"})

    def test_absage_steht_nur_im_zitat(self):
        self.gebucht_und_absage(text="Danke!\n\n> Ich muss diesen Termin stornieren.")
        self.assertEqual(self.stand(), {self.M: "booked"})

    def test_absage_von_fremder_adresse_oder_ohne_bezug_wird_uebergangen(self):
        self.gebucht_und_absage(absender="Fremd <fremd@example.org>")
        self.assertEqual((self.stand(), MODEL["calls"]), ({self.M: "booked"}, 0))

    def test_absage_ohne_bezug_zur_bestaetigung_wird_uebergangen(self):
        self.gebucht_und_absage(bezug="<etwas-anderes@example.org>")
        self.assertEqual((self.stand(), MODEL["calls"]), ({self.M: "booked"}, 0))

    def test_absage_eintrag_geaendert_geht_an_die_mfa(self):
        self.freigebbar = False
        self.gebucht_und_absage()
        self.assertEqual((self.stand(), self.bestaetigungen), ({self.M: "booked"}, []))
        self.assertIn("konnte nicht freigegeben werden", self.hinweise()[-1])

    def test_absage_modell_nicht_erreichbar_wird_spaeter_gelesen(self):
        MODEL["fail"] = False
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\n", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["Message-ID"], nachricht["In-Reply-To"] = "Erika Beispiel <patientin@example.org>", "<absage@example.org>", "<quittung@example.org>"
        nachricht.set_content("Ich sage den Termin ab.")
        roh = nachricht.as_bytes()
        self.post[2] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
        MODEL.update(fail=True)
        A._cancel["next"] = 0
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})
        MODEL.update(fail=False, reply={"anliegen": "absagen", "beleg": "Ich sage den Termin ab."})
        A._cancel["next"] = 0
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "cancelled"})

    def test_gebuchter_termin_bleibt_bis_zum_termintag_bekannt(self):
        self.angebot((self.M, 0), (self.T, 1))
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET created=created-30*86400, state=CASE code WHEN ? THEN 'booked' ELSE 'released' END", (self.M,))
        A.maintain(self.postfach)
        self.assertEqual(self.stand(), {self.M: "booked"})

    # --- Verlegung: Der bisherige Termin wird beim Senden des Angebots freigegeben.

    def senden(self, alt="alt1", absenden=True, zusatz=None, vermerk=None):
        """Stellt den Versand eines Angebots nach: ein gewählter Platz, dazu die Wahl des bisherigen Termins."""
        test = self
        start = stempel(2027, 1, 12, 9, 0)
        platz_neu = dict(id="neu1", cal="termine_a", label="A", start=start, end=start + 900, title="termin:", href="/n.ics", uid="u", rid=start, etag='"e"')
        dav = A.client()
        dav.cfg = dict(CFG)
        dav.scan = lambda a, b: [dict(platz_neu)]
        A.client = lambda: dav
        wunsch = dict(A.blank_wish("Absenderin"), kind="vorsorge", label="Vorsorge", action="verschieben",
                      options=[{"id": "neu1", "start": start}], old_options=[{"id": "alt1", "label": "…"}], old_pick="alt1",
                      old_refs={"alt1": {"cal": "termine_a", "href": "/x.ics", "start": stempel(2027, 2, 4, 10, 15), "title": "Termin: Erika Beispiel"}},
                      extras=zusatz or [], note=A.extras_note(zusatz or []))
        frist = int(time.time()) // 60 * 60 + 3600
        alt_suche, A.search = A.search, lambda ctx, days, override, double=None, **kw: {"wishes": [wunsch], "lang": "de"}
        alt_wechsel, type(dav).change = type(dav).change, lambda self, slot, code, action, **w: test.kalender.append((code, action)) or test.vermerke.append((action, w.get("note", ""))) or "fp"
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = "praxis@example.org", "Erika Beispiel <patientin@example.org>", "<neu@example.org>"
        nachricht.set_content("Guten Tag Frau Beispiel,\n\n[[JOHM_TERMINE]]\n\nFreundliche Grüße\nIhr Praxisteam")
        wahl = [dict({"id": "neu1", "index": 0, "days": 60, "deadline": frist, "person": "Absenderin", "kind": "vorsorge", "year": 0, "name": "", "old": alt},
                     **({} if vermerk is None else {"note": vermerk}))]
        try:
            with A.prepare(wahl, {"source": "9-9", "sender": "Erika Beispiel <patientin@example.org>"}, nachricht, "patientin@example.org") as angenommen:
                vorher = [eintrag for eintrag in self.kalender if eintrag[0] == "ALT"]
                if absenden:
                    angenommen()
        finally:
            A.search, type(dav).change = alt_suche, alt_wechsel
        return nachricht, vorher

    # --- J66: bekannte Telefonnummer

    def nummer(self, titel="Termin: Erika Beispiel", telefon="0151 2345 6789", sms="ja", email="", tage=-200):
        self.kontakte.append(dict(start=int(time.time()) + tage * 86400, title=titel, cal="termine_a", email=email, phone=telefon, sms=sms))

    def test_bekannte_nummer_wird_uebernommen_und_nicht_erfragt(self):
        self.nummer()
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\nTelefon:\nSMS-Erinnerung (ja/nein):", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.kalender[0], (self.M, "book", "Erika Beispiel", "0151 2345 6789", "ja"))
        zeilen = self.bestaetigungen[0]
        self.assertIn("(endet auf 789)", " ".join(zeilen))
        self.assertNotIn(wording.DE["missing"], zeilen)
        self.assertNotIn(wording.DE["sms_ask"], zeilen)
        self.assertTrue(any("Telefon aus einem früheren Termin übernommen, SMS-Erinnerung ja." in h for h in self.hinweise()))
        self.assertNotIn("6789", " ".join(self.hinweise()))

    def test_nummer_aus_der_anfrage_wird_uebernommen(self):
        # J71: die Patientin hat ihre Nummer schon in der Anfrage genannt; SMS bleibt offen (keine Einwilligung).
        self.angebot((self.M, 0))
        with contextlib.closing(A.journal()) as db, db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])
            db.execute("UPDATE offer SET slot=?", (json.dumps(dict(slot, phone_mail="0173 1234567")),))
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.kalender[0], (self.M, "book", "Erika Beispiel", "0173 1234567", "offen"))
        zeilen = self.bestaetigungen[0]
        self.assertIn("(endet auf 567)", " ".join(zeilen))
        self.assertIn(wording.DE["sms_ask"], zeilen)
        self.assertNotIn(wording.DE["missing"], zeilen)
        self.assertTrue(any("Telefon aus der Anfrage übernommen." in h for h in self.hinweise()))

    def test_nummer_aus_der_anfrage_geht_der_bekannten_vor(self):
        # J71: auch gelöscht im Link und neben einer anderen Nummer aus einem früheren Termin; „nein“ bleibt „nein“.
        self.nummer(telefon="030 1234567")
        self.angebot((self.M, 0))
        with contextlib.closing(A.journal()) as db, db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])
            db.execute("UPDATE offer SET slot=?", (json.dumps(dict(slot, phone_mail="0173 1234567")),))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel\nTelefon: \nSMS-Erinnerung (ja/nein): nein", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.kalender[0], (self.M, "book", "Erika Beispiel", "0173 1234567", "nein"))
        self.assertNotIn(wording.DE["sms_ask"], self.bestaetigungen[0])

    def test_name_und_nummer_aus_der_anfrage_beim_buchen(self):
        # J107: leeres Formular, Absender ohne Anzeigenamen – Name und Nummer aus der Anfrage, keine Nachfrage.
        self.angebot((self.M, 0))
        with contextlib.closing(A.journal()) as db, db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])
            db.execute("UPDATE offer SET slot=?", (json.dumps(dict(slot, phone_mail="+49 151 2345678", name_mail="Erika Beispiel")),))
        self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: \nTelefon: \nSMS-Erinnerung (ja/nein): nein", absender="patientin@example.org",
                     betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        self.assertEqual(self.kalender[0], (self.M, "book", "Erika Beispiel", "+49 151 2345678", "nein"))
        self.assertNotIn(wording.DE["name_ask"], self.bestaetigungen[0])
        self.assertTrue(any("Name aus der Anfrage" in h for h in self.hinweise()))

    def test_nummer_in_der_mail_erspart_die_frage(self):
        self.assertEqual(A.mail_phone("Periode vom 02.11.26-08.11.26.\nGrüße\nTelefonnummer: 0173 1234567"), "0173 1234567")
        # J107: mehrere Nummern – die eine Mobilnummer; die Signatur zählt mit, das Zitat nicht.
        self.assertEqual(A.mail_phone("Tel. 0173 1234567 oder 030 1234567"), "0173 1234567")
        self.assertEqual(A.mail_phone("Termin bitte.\n\n-- \nErika Beispiel\nTel. 030 1234567\nmobil +49 151 2345678"), "+49 151 2345678")
        self.assertEqual(A.mail_phone("0151 2345678 oder 0172 7654321"), "")                     # zwei Mobilnummern: keine
        self.assertEqual(A.mail_phone("Tel. 030 1234567, Büro 040 7654321"), "")                 # nur Festnetz: keine
        self.assertEqual(A.mail_phone("Gern.\n> Tel. 0151 2345678"), "")                         # nur im Zitat
        self.assertEqual(A.mail_phone("0151 2345678\n\nGrüße\n0151 2345678"), "0151 2345678")   # dieselbe Nummer zweimal
        self.assertTrue(A.phone_known({"to": "fremd@example.org", "original": "Telefonnummer: 0173 1234567"}))

    def test_bekannte_nummer_regeln(self):
        dav = A.client()
        jetzt = int(time.time())
        with contextlib.closing(A.journal()) as db:
            self.nummer(telefon="030 1234567", sms="nein")                      # Festnetz, keine SMS
            self.assertEqual(A.known_phone(dav, db, "patientin@example.org", "Erika Beispiel", jetzt), {"phone": "030 1234567", "sms": False, "source": "Name"})
            A._phones.clear()
            self.nummer(titel="Termin: Erika Beispiel", telefon="0170 000000")   # zwei verschiedene Nummern: keine
            self.assertIsNone(A.known_phone(dav, db, "patientin@example.org", "Erika Beispiel", jetzt))
            A._phones.clear()
            self.kontakte = []
            self.nummer(titel="Termin: Frau Beispiel")                           # ein Namensteil genügt nie
            self.assertIsNone(A.known_phone(dav, db, "patientin@example.org", "Erika Beispiel", jetzt))
            A._phones.clear()
            self.nummer(titel="KV: Erika Muster", email="patientin@example.org", telefon="0160 111111")  # VisitPlan mit dieser Adresse geht vor
            self.assertEqual(A.known_phone(dav, db, "patientin@example.org", "Erika Beispiel", jetzt)["phone"], "0160 111111")
            A._phones.clear()
            self.kontakte = []
            self.nummer(tage=-400)                                              # älter als zwölf Monate
            self.assertIsNone(A.known_phone(dav, db, "patientin@example.org", "Erika Beispiel", jetzt))

    def test_derselbe_platz_fuer_zwei_wuensche(self):
        # J79, Anlass 2026-12-02: Mutter Doppeltermin 09:45+10:00, Tochter 09:45 – vorher „Termin inzwischen belegt“.
        test = self
        start = stempel(2027, 1, 12, 9, 45)
        dav = A.client()
        dav.cfg = dict(CFG)
        A.client = lambda: dav
        mutter = dict(A.blank_wish("Absenderin"), kind="vorsorge", label="Vorsorge", options=[{"id": "s1+s2", "start": start}], extras=[], note="")
        tochter = dict(A.blank_wish("Tochter"), kind="vorsorge", label="Vorsorge", options=[{"id": "s1", "start": start}], extras=[], note="")
        alt_suche, A.search = A.search, lambda ctx, days, override, double=None, **kw: {"wishes": [mutter, tochter], "lang": "de"}
        alt_wechsel = type(dav).change
        type(dav).change = lambda self, slot, code, action, **w: test.kalender.append((code, action)) or "fp"
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = "praxis@example.org", "patientin@example.org", "<zwei@example.org>"
        nachricht.set_content("Guten Tag,\n\n[[JOHM_TERMINE]]\n\nFreundliche Grüße")
        frist = int(time.time()) // 60 * 60 + 3600
        wahl = [{"id": "s1+s2", "index": 0, "days": 60, "deadline": frist, "person": "Absenderin", "kind": "vorsorge", "year": 0, "name": ""},
                {"id": "s1", "index": 1, "days": 60, "deadline": frist, "person": "Tochter", "kind": "vorsorge", "year": 0, "name": ""}]
        try:
            with self.assertRaises(ValueError) as fehler:
                with A.prepare(wahl, {"source": "9-9", "sender": "patientin@example.org"}, nachricht, "patientin@example.org"):
                    pass
            self.assertEqual(str(fehler.exception), "Derselbe Platz ist zweimal gewählt (für „Absenderin“ und „Tochter“). Bitte einen anderen Platz wählen.")
            self.assertEqual(self.kalender, [])                               # nichts reserviert
        finally:
            A.search, type(dav).change = alt_suche, alt_wechsel

    def test_suche_der_mfa_ohne_terminart_reserviert_auch_fremde_raster(self):
        # Anlass 2026-12-01: „finde termine“ ohne Terminart zeigte ein sSchw:-Raster; beim Senden „Termin inzwischen belegt“,
        # weil nur ein ausdrückliches „alle“ die Raster beim Reservieren freigab.
        test = self
        start = stempel(2027, 1, 12, 9, 0)
        dav = A.client()
        dav.cfg = dict(CFG)
        dav.agenda = lambda a, b: [dict(start=start, end=start + 900, title="sSchw:", calendar="A", raster=True, free=True, path="termine_a", href="/s.ics")]
        dav.scan = lambda a, b: [dict(id="s1", cal="termine_a", label="A", start=start, end=start + 900, title="sschw:", href="/s.ics", uid="s1", rid=start, etag='"e"')] \
            if "sschw:" in {t.casefold() for t in dav.cfg["free_titles"]} else []
        A.client = lambda: dav
        wunsch = dict(A.blank_wish("Absenderin"), kind=A.ALL, label="Alle freien Plätze", options=[{"id": "s1", "start": start, "raster": "sSchw:"}], extras=[], note="")
        alt_suche, A.search = A.search, lambda ctx, days, override, double=None, **kw: {"wishes": [wunsch], "lang": "de"}
        alt_wechsel = type(dav).change
        type(dav).change = lambda self, slot, code, action, **w: test.kalender.append((code, action, slot["id"])) or "fp"
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = "praxis@example.org", "Erika Beispiel <patientin@example.org>", "<neu@example.org>"
        nachricht.set_content("Guten Tag,\n\n[[JOHM_TERMINE]]\n\nFreundliche Grüße\nIhr Praxisteam")
        wahl = [{"id": "s1", "index": 0, "days": 60, "deadline": int(time.time()) // 60 * 60 + 3600, "person": "Absenderin", "kind": A.ALL, "year": 0,
                 "name": "Erika Beispiel", "override": {"doctors": []}}]
        try:
            with A.prepare(wahl, {"source": "9-9", "sender": "Erika Beispiel <patientin@example.org>"}, nachricht, "patientin@example.org") as angenommen:
                angenommen()
            self.assertEqual([k[1:] for k in self.kalender], [("hold", "s1")])
            # J74: „Alle freien Plätze“ ist ein Wort für die MFA; die Patientin liest „Termin“ (Raster ohne Terminart).
            with contextlib.closing(A.journal()) as db:
                self.assertEqual(json.loads(db.execute("SELECT slot FROM offer").fetchone()[0])["purpose"], "Termin")
            self.assertNotIn("Alle freien", nachricht.get_body(("html", "plain")).get_content())
        finally:
            A.search, type(dav).change = alt_suche, alt_wechsel

    # --- J64: Doppeltermin

    def test_doppeltermin_reservieren_buchen_absagen(self):
        test = self
        start = stempel(2027, 1, 12, 9, 0)
        teil = lambda i, s: dict(id=i, cal="termine_a", label="A", start=s, end=s + 900, title="termin:", href="/" + i + ".ics", uid=i, rid=s, etag='"e"')
        dav = A.client()
        dav.cfg = dict(CFG)
        dav.cfg["reply_folders"] = ["INBOX"]                              # im Stellvertreter ein Ordner
        dav.scan = lambda a, b: [teil("d1", start), teil("d2", start + 900)]
        A.client = lambda: dav
        wunsch = dict(A.blank_wish("Absenderin"), kind="vorsorge", label="Vorsorge", double=True, options=[{"id": "d1+d2", "start": start}], extras=[], note="")
        alt_suche, A.search = A.search, lambda ctx, days, override, double=None, **kw: {"wishes": [wunsch], "lang": "de"}
        alt_wechsel = type(dav).change
        type(dav).change = lambda self, slot, code, action, **w: test.kalender.append((code, action, slot["id"])) or test.vermerke.append((action, w.get("note", ""))) or "fp-" + slot["id"]
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = "praxis@example.org", "Erika Beispiel <patientin@example.org>", "<neu@example.org>"
        nachricht.set_content("Guten Tag,\n\n[[JOHM_TERMINE]]\n\nFreundliche Grüße\nIhr Praxisteam")
        wahl = [{"id": "d1+d2", "index": 0, "days": 60, "deadline": int(time.time()) // 60 * 60 + 3600, "person": "Absenderin", "kind": "vorsorge", "year": 0, "name": "Erika Beispiel", "double": {"0": True}}]
        try:
            with A.prepare(wahl, {"source": "9-9", "sender": "Erika Beispiel <patientin@example.org>"}, nachricht, "patientin@example.org") as angenommen:
                angenommen()
            code = self.kalender[0][0]
            self.assertEqual([k[1:] for k in self.kalender], [("hold", "d1"), ("hold", "d2")])
            self.assertIn(("hold", "Doppeltermin 2/2"), self.vermerke)
            self.assertIn("09:00–09:30 Uhr", nachricht.get_body(("plain",)).get_content())
            with contextlib.closing(A.journal()) as db:
                slot = json.loads(db.execute("SELECT slot FROM offer WHERE code=?", (code,)).fetchone()[0])
            self.assertEqual((slot["pair"]["id"], slot["pair"]["fingerprint"], slot["note"]), ("d2", "fp-d2", "Doppeltermin 1/2"))
            # Zusage per Link: beide Plätze gebucht, die Bestätigung nennt Beginn und Ende.
            self.kalender.clear()
            self.antwort("Ich bestätige den Termin.\n\nVor- und Nachname: Erika Beispiel", betreff=f"Terminbestätigung [OK {code}]")
            A.maintain(self.postfach)
            self.assertEqual([k[1:] for k in self.kalender], [("book", "d1"), ("book", "d2")])
            self.assertIn("12.01.2027 09:00–09:30", self.bestaetigungen[0][0])
            # Absage per Link: beide Plätze frei.
            self.kalender.clear(); self.post.clear(); A._links["next"] = 0
            absage = EmailMessage(policy=policy.default)
            absage["From"], absage["To"], absage["Message-ID"], absage["Subject"] = "Erika Beispiel <patientin@example.org>", "praxis@example.org", "<ab@example.org>", f"Terminabsage [ABSAGE {code}]"
            absage.set_content("Ich sage ab.")
            roh = absage.as_bytes()
            self.post[3] = {b"INTERNALDATE": dt.datetime.now(), b"RFC822.SIZE": len(roh), b"BODY[]": roh}
            A.maintain(self.postfach)
            self.assertEqual([k for k in self.kalender if k[0] == "ABSAGE"], [("ABSAGE", "Erika Beispiel", "frei geworden")] * 2)
        finally:
            A.search, type(dav).change = alt_suche, alt_wechsel

    def test_doppeltermin_zweiter_platz_scheitert_erster_wird_frei(self):
        test = self
        start = stempel(2027, 1, 12, 9, 0)
        teil = lambda i, s: dict(id=i, cal="termine_a", label="A", start=s, end=s + 900, title="termin:", href="/" + i + ".ics", uid=i, rid=s, etag='"e"')
        dav = A.client()
        dav.cfg = dict(CFG)
        dav.scan = lambda a, b: [teil("d1", start), teil("d2", start + 900)]
        A.client = lambda: dav
        wunsch = dict(A.blank_wish("Absenderin"), kind="vorsorge", label="Vorsorge", double=True, options=[{"id": "d1+d2", "start": start}], extras=[], note="")
        alt_suche, A.search = A.search, lambda ctx, days, override, double=None, **kw: {"wishes": [wunsch], "lang": "de"}
        alt_wechsel = type(dav).change
        def wechsel(self, slot, code, action, **w):
            test.kalender.append((action, slot["id"]))
            if action == "hold" and slot["id"] == "d2":
                raise ValueError("belegt")
            return "fp"
        type(dav).change = wechsel
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"] = "praxis@example.org", "Erika Beispiel <patientin@example.org>", "<neu2@example.org>"
        nachricht.set_content("[[JOHM_TERMINE]]")
        wahl = [{"id": "d1+d2", "index": 0, "days": 60, "deadline": int(time.time()) // 60 * 60 + 3600, "person": "Absenderin", "kind": "vorsorge", "year": 0, "name": ""}]
        try:
            with self.assertRaisesRegex(ValueError, "zweite Platz"):
                with A.prepare(wahl, {"source": "9-8", "sender": "x@example.org"}, nachricht, "patientin@example.org"):
                    pass
            self.assertEqual(self.kalender, [("hold", "d1"), ("hold", "d2"), ("release", "d1")])
        finally:
            A.search, type(dav).change = alt_suche, alt_wechsel

    def test_verlegung_gibt_den_alten_termin_beim_senden_frei(self):
        nachricht, vorher = self.senden()
        self.assertEqual(vorher, [])                                   # nicht vor dem Versand
        self.assertIn(("ALT", "Termin: Erika Beispiel"), self.kalender)
        text = nachricht.get_body(("plain",)).get_content()
        self.assertIn("Ihren bisherigen Termin am 04.02.2027 10:15 haben wir wie gewünscht freigegeben.", text)
        self.assertIn("freigegeben", nachricht.get_body(("html",)).get_content())
        self.assertEqual(self.hinweise(), ["Verlegung: bisheriger Termin am 04.02.2027 10:15 freigegeben."])
        with contextlib.closing(A.journal()) as db:
            slot = json.loads(db.execute("SELECT slot FROM offer").fetchone()["slot"])
        self.assertNotIn("old", slot)                                  # bei der Bestätigung wird nichts mehr freigegeben

    def test_verlegung_ohne_wahl_laesst_den_alten_termin_stehen(self):
        nachricht, _ = self.senden(alt="")
        self.assertNotIn(("ALT", "Termin: Erika Beispiel"), self.kalender)
        self.assertNotIn("bisherigen Termin", nachricht.get_body(("plain",)).get_content())
        self.assertEqual(self.hinweise(), [])

    def test_verlegung_unbekannte_wahl_aus_dem_browser_wird_abgelehnt(self):
        with self.assertRaisesRegex(ValueError, "Bisheriger Termin"):
            self.senden(alt="erfunden")
        self.assertEqual(self.kalender, [])

    def test_verlegung_versand_gescheitert_alter_termin_bleibt(self):
        self.senden(absenden=False)
        self.assertNotIn(("ALT", "Termin: Erika Beispiel"), self.kalender)
        self.assertEqual(list(self.stand().values()), ["released"])

    def test_verlegung_freigabe_gescheitert_wird_gemeldet(self):
        self.freigebbar = False
        self.senden()
        self.assertIn("konnte nicht freigegeben werden", self.hinweise()[0])

    def test_verlegung_ohne_bestaetigung_meldet_fehlenden_termin(self):
        self.senden()
        A.maintain(self.postfach)
        self.assertEqual(len(self.hinweise()), 1)                      # Angebot läuft noch
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET state='released'")
        A.maintain(self.postfach)
        A.maintain(self.postfach)
        self.assertEqual(len(self.hinweise()), 2)                      # genau ein weiterer Hinweis
        self.assertIn("Verlegung ohne neuen Termin", self.hinweise()[1])

    def test_verlegung_mit_buchung_meldet_nichts_weiter(self):
        self.senden()
        with contextlib.closing(A.journal()) as db, db:
            db.execute("UPDATE offer SET state='booked'")
        A.maintain(self.postfach)
        self.assertEqual(len(self.hinweise()), 1)

    # --- J36 Teil 2: Zusatzleistung als Vermerk im Termin

    ZUSATZ = [{"what": "Ultraschall", "quote": "gern zusammen mit einem Ultraschall"}]

    def test_zusatz_steht_in_reservierung_buchung_und_angebot(self):
        nachricht, _ = self.senden(zusatz=self.ZUSATZ)
        self.assertEqual(self.vermerke, [("hold", "Zusatz: Ultraschall (laut Mail)")])
        text = nachricht.get_body(("plain",)).get_content()
        self.assertIn("Ihren Wunsch „Ultraschall“ haben wir im Termin vermerkt.", text)
        self.assertIn("im Termin vermerkt", nachricht.get_body(("html",)).get_content())
        self.assertNotIn("Kosten", text)
        with contextlib.closing(A.journal()) as db:
            code = db.execute("SELECT code FROM offer").fetchone()["code"]
        # Die Patientin bestätigt per Link: Der Vermerk wird mit der Buchung geschrieben.
        A.client().cfg["reply_folders"] = ["INBOX"]
        self.vermerke.clear()
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {code}]")
        A.maintain(self.postfach)
        self.assertEqual(self.vermerke, [("book", "Zusatz: Ultraschall (laut Mail)")])

    def test_zusatz_von_der_mfa_geaendert_oder_geleert(self):
        nachricht, _ = self.senden(zusatz=self.ZUSATZ, vermerk="Ultraschall, 10 Minuten mehr einplanen")
        self.assertEqual(self.vermerke, [("hold", "Zusatz: Ultraschall, 10 Minuten mehr einplanen")])
        # Der interne Vermerk geht nicht an die Patientin, nur ihr eigener Wunsch.
        text = nachricht.get_body(("plain",)).get_content()
        self.assertIn("Ihren Wunsch „Ultraschall“", text)
        self.assertNotIn("10 Minuten", text)
        with contextlib.closing(A.journal()) as db, db:
            db.execute("DELETE FROM offer")
        self.vermerke.clear()
        nachricht, _ = self.senden(zusatz=self.ZUSATZ, vermerk="  ")
        self.assertEqual(self.vermerke, [("hold", "")])
        self.assertNotIn("vermerkt", nachricht.get_body(("plain",)).get_content())

    def test_ohne_zusatz_kein_vermerk_und_kein_satz(self):
        nachricht, _ = self.senden()
        self.assertEqual(self.vermerke, [("hold", "")])
        self.assertNotIn("vermerkt", nachricht.get_body(("plain",)).get_content())

    def test_verlauf_haelt_jeden_statuswechsel_fest(self):
        self.angebot((self.M, 0))
        self.antwort("Ich bestätige den Termin.", betreff=f"Terminbestätigung [OK {self.M}]")
        A.maintain(self.postfach)
        with contextlib.closing(A.journal()) as db:
            verlauf = [(zeile["was"], zeile["now"]) for zeile in db.execute("SELECT was,now FROM history WHERE code=? ORDER BY rowid", (self.M,))]
        self.assertEqual(verlauf[-3:], [("sent", "confirming"), ("confirming", "ack_pending"), ("ack_pending", "booked")])



class Zusatz(unittest.TestCase):
    """J36 Teil 2: Zusatzleistungen erkennen, nur mit Beleg aus der Mail, und als Vermerk führen."""

    MAIL = "Guten Tag,\nich hätte gern einen Vorsorgetermin im März, gern zusammen mit einem Ultraschall.\n\nViele Grüße\n\n> Früher: inklusive Beratung"

    def test_nur_mit_beleg_aus_dem_eigenen_text(self):
        z = lambda *zeilen: A.extras_of(list(zeilen), self.MAIL)
        self.assertEqual(z({"was": "Ultraschall", "beleg": "gern zusammen mit einem  Ultraschall"}),
                         [{"what": "Ultraschall", "quote": "gern zusammen mit einem Ultraschall"}])
        self.assertEqual(z({"was": "Knochendichte", "beleg": "Knochendichte gewünscht"}), [])        # Beleg steht nicht in der Mail
        self.assertEqual(z({"was": "Beratung", "beleg": "inklusive Beratung"}), [])                      # nur im Zitat
        # Ein Name, der nicht im Beleg steht, wird durch den Beleg ersetzt; doppelte fallen weg; höchstens drei.
        self.assertEqual(z({"was": "Sonografie", "beleg": "mit einem Ultraschall"})[0]["what"], "mit einem Ultraschall")
        self.assertEqual(len(z(*[{"was": "Ultraschall", "beleg": "Ultraschall"}] * 2)), 1)
        self.assertEqual(len(z(*({"was": w, "beleg": w} for w in ("Vorsorgetermin", "Ultraschall", "März", "Guten Tag")))), 3)
        self.assertEqual(A.extras_of("unsinn", self.MAIL), [])
        self.assertEqual(A.extras_of([{"was": 3, "beleg": None}], self.MAIL), [])
        self.assertEqual(A.extras_note(z({"was": "Ultraschall", "beleg": "einem Ultraschall"})), "Ultraschall (laut Mail)")
        self.assertEqual(A.note_field("  zwei\n Zeilen "), "zwei Zeilen")
        self.assertEqual(len(A.note_field("x" * 300)), 120)

    def test_anmerkung_in_visitplan(self):
        self.assertEqual(C.keep_note("Reserviert bis 03.12.2027 18:00 · Zusatz: Ultraschall", "Zusatz: Ultraschall"), "Zusatz: Ultraschall")
        self.assertEqual(C.keep_note("Reserviert bis 03.12.2027 18:00", "Zusatz: Ultraschall"), "Zusatz: Ultraschall")
        self.assertEqual(C.keep_note("Rollstuhl · reserviert bis 03.12.2027 18:00", ""), "Rollstuhl")
        self.assertEqual(A.entry_extra("Rollstuhl · Zusatz: Ultraschall (laut Mail)"), "Zusatz: Ultraschall (laut Mail)")
        self.assertEqual(A.entry_extra(""), "")
        dav = NachrueckDav()
        url = N.create(dav, N.planning(dav), "C0DE00000B", "KV", "p1", "2027-03-01", "2027-03-31", False, "Beispiel", "Erika", "erika@example.org",
                       note="Zusatz: Ultraschall (laut Mail)")
        _, props, _ = N.todo_part(dav.ablage[url])
        self.assertEqual(N.template_get(N.get(props, "DESCRIPTION"))["Anmerkung"], "Zusatz: Ultraschall (laut Mail)")


class Weiterleiten(unittest.TestCase):
    """Weiterleiten der Originalmail an beliebige Adressen, mit nachgestelltem Postfach und SMTP."""

    def setUp(self):
        import importlib.util
        sys.modules["review"] = types.SimpleNamespace(state=lambda: TMP, account=lambda cfg, valid: "praxis@example.org/" + str(valid))
        spec = importlib.util.spec_from_file_location("outbound_echt", ROOT / "quelle" / "outbound.py")
        self.O = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.O)
        self.gesendet, self.abgelegt, self.markiert = [], [], []
        self.ablehnen = set()
        test = self
        original = EmailMessage(policy=policy.default)
        original["From"], original["To"], original["Subject"] = "Erika Beispiel <patientin@example.org>", "praxis@example.org", "Befund für Größe"
        original["Date"] = "Fri, 27 Nov 2026 08:00:00 +0100"
        original.set_content("Guten Tag, anbei mein Befund. Grüße")
        original.add_attachment(b"%PDF-1.4 erfunden", maintype="application", subtype="pdf", filename="befund.pdf")
        self.roh = original.as_bytes()

        class Postfach:
            def select_folder(self, name, readonly=True):
                return {b"UIDVALIDITY": 7}

            def fetch(self, uids, teile):
                if "BODY.PEEK[]" in teile:
                    return {5: {b"BODY[]": test.roh}}
                return {5: {b"RFC822.SIZE": len(test.roh), b"FLAGS": ()}}

            def list_folders(self):
                return [((b"\\Sent",), b"/", "Gesendet"), ((), b"/", "INBOX")]

            def append(self, ordner, roh, flags=()):
                test.abgelegt.append((ordner, roh))

            def add_flags(self, uids, flags, silent=False):
                test.markiert.append((uids, flags))

        class SMTP:
            def __init__(self, *args, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def close(self):
                pass

            def starttls(self, **kw):
                pass

            def login(self, *args):
                pass

            def sendmail(self, absender, an, roh):
                test.gesendet.append((absender, list(an), roh))
                return {a: (550, b"nein") for a in an if a in test.ablehnen}

        self.O.smtplib = types.SimpleNamespace(SMTP=SMTP, SMTPAuthenticationError=OSError, SMTPRecipientsRefused=KeyError,
                                               SMTPResponseException=LookupError, SMTPNotSupportedError=LookupError)
        self.postfach = Postfach()
        with contextlib.closing(self.O.forward_journal()) as db, db:
            db.execute("DELETE FROM forwarded")

    def tearDown(self):
        sys.modules.pop("review", None)

    def weiter(self, an, notiz="Bitte ansehen.", revision="r1"):
        ctx = {"revision": "r1", "source": "7-5"}
        return self.O.forward(self.postfach, {"sender": "praxis@example.org", "host": "mail.example.org", "username": "praxis@example.org"},
                              "Entwürfe", "r-7-5", revision, an, notiz, "geheim", None, lambda *a: (None, ctx), RuntimeError)

    def test_weiterleiten_an_beliebige_adressen_mit_originalmail(self):
        antwort = self.weiter("Dr. Muster <muster@praxis-beispiel.de>; labor@labor-beispiel.de")
        self.assertIn("An 2 Empfänger weitergeleitet", antwort["notice"])
        absender, an, roh = self.gesendet[0]
        self.assertEqual(an, ["muster@praxis-beispiel.de", "labor@labor-beispiel.de"])
        from email.parser import BytesParser
        mail = BytesParser(policy=policy.default).parsebytes(roh)
        self.assertEqual(mail["Subject"], "WG: Befund für Größe")
        text = mail.get_body(("plain",)).get_content()
        self.assertTrue(text.startswith("Bitte ansehen."))
        self.assertIn("Von: Erika Beispiel <patientin@example.org>", text)
        self.assertIn("anbei mein Befund", text)
        innen = [teil for teil in mail.iter_attachments() if teil.get_content_type() == "message/rfc822"][0].get_content()
        self.assertEqual([a.get_filename() for a in innen.iter_attachments()], ["befund.pdf"])
        self.assertEqual(self.abgelegt[0][0], "Gesendet")
        self.assertEqual(self.markiert, [([5], [b"$Forwarded"])])

    def test_gleiche_empfaenger_nur_einmal_andere_ja(self):
        self.weiter("labor@labor-beispiel.de")
        with self.assertRaisesRegex(RuntimeError, "bereits weitergeleitet"):
            self.weiter("LABOR@labor-beispiel.de")
        self.weiter("muster@praxis-beispiel.de")
        self.assertEqual(len(self.gesendet), 2)

    def test_ungueltige_adressen_und_faxgateway_werden_abgelehnt(self):
        for falsch in ("", "labor", "labor@beispiel", "a@b.de\r\nBcc: x@y.de", "fax@example.org", ",".join(f"a{i}@b.de" for i in range(6))):
            with self.assertRaises(ValueError):
                self.weiter(falsch)
        self.assertEqual(self.gesendet, [])

    def test_veraenderte_mail_wird_nicht_weitergeleitet(self):
        with self.assertRaisesRegex(RuntimeError, "geändert"):
            self.weiter("labor@labor-beispiel.de", revision="alt")
        self.assertEqual(self.gesendet, [])

    def test_teilweise_abgelehnt_wird_gemeldet(self):
        self.ablehnen = {"labor@labor-beispiel.de"}
        antwort = self.weiter("muster@praxis-beispiel.de, labor@labor-beispiel.de")
        self.assertIn("An 1 Empfänger weitergeleitet, 1 abgelehnt", antwort["notice"])

    def test_ohne_notiz(self):
        self.weiter("labor@labor-beispiel.de", notiz="")
        from email.parser import BytesParser
        text = BytesParser(policy=policy.default).parsebytes(self.gesendet[0][2]).get_body(("plain",)).get_content()
        self.assertTrue(text.startswith("---------- Weitergeleitete Nachricht"))


class ChatWerkzeug(unittest.TestCase):
    """Zeitangaben im Kalender-Werkzeug für Open WebUI."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        if "pydantic" not in sys.modules:
            try:
                import pydantic  # noqa: F401
            except ImportError:
                sys.modules["pydantic"] = types.SimpleNamespace(BaseModel=object, Field=lambda default=None, **kw: default)
        spec = importlib.util.spec_from_file_location("johm_kalender_tool", ROOT / "werkzeuge" / "johm_kalender_tool.py")
        cls.W = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.W)

    def zeit(self, von, bis=""):
        a, b = self.W.period(von, bis, dt.date(2026, 11, 27))  # Freitag
        return a.isoformat(), b.isoformat()

    def test_wochen(self):
        self.assertEqual(self.zeit("übernächste Woche"), ("2026-12-07", "2026-12-13"))
        self.assertEqual(self.zeit("in der übernächsten Woche"), ("2026-12-07", "2026-12-13"))
        self.assertEqual(self.zeit("nächste Woche"), ("2026-11-30", "2026-12-06"))
        self.assertEqual(self.zeit("diese Woche"), ("2026-11-27", "2026-11-29"))
        self.assertEqual(self.zeit("in 3 Wochen"), ("2026-12-14", "2026-12-20"))
        self.assertEqual(self.zeit("KW 2"), ("2027-01-11", "2027-01-17"))
        self.assertEqual(self.zeit("KW 50"), ("2026-12-07", "2026-12-13"))

    def test_tage_und_daten(self):
        self.assertEqual(self.zeit("morgen"), ("2026-11-28", "2026-12-04"))
        self.assertEqual(self.zeit("Montag", "Montag"), ("2026-11-30", "2026-11-30"))
        self.assertEqual(self.zeit("15.01.", "22.01."), ("2027-01-15", "2027-01-22"))
        self.assertEqual(self.zeit("2026-12-01", "2026-12-03"), ("2026-12-01", "2026-12-03"))
        self.assertEqual(self.zeit(""), ("2026-11-27", "2026-12-03"))
        self.assertEqual(self.zeit("nächsten Monat"), ("2026-12-01", "2026-12-31"))

    def test_links_im_werkzeug(self):
        # J95: jede Uhrzeit als Link auf den Eintrag, nur https und ohne Zeichen, die Markdown brechen.
        self.assertEqual(self.W.linked("08:30", "https://nc.example.org/index.php/apps/calendar/timeGridDay/2026-12-24/edit/full/abc/next"),
                         "[08:30](https://nc.example.org/index.php/apps/calendar/timeGridDay/2026-12-24/edit/full/abc/next)")
        self.assertEqual(self.W.linked("08:30", ""), "08:30")
        self.assertEqual(self.W.linked("08:30", "javascript:alert(1)"), "08:30")
        self.assertEqual(self.W.linked("08:30", "https://x.example.org/a)(b"), "08:30")

    def test_tabelle_mit_links_fuer_open_webui(self):
        # J95: Open WebUI zeigt die Tabelle selbst an (Rich UI); Text wird maskiert.
        class Antwort:
            def __init__(self, content, headers):
                self.content, self.headers = content, headers
        modul = types.ModuleType("fastapi.responses")
        modul.HTMLResponse = Antwort
        alt = {k: sys.modules.get(k) for k in ("fastapi", "fastapi.responses")}
        sys.modules["fastapi"], sys.modules["fastapi.responses"] = types.ModuleType("fastapi"), modul
        try:
            zeilen = [{"day": "Mo 04.01.2027", "day_link": "https://nc.example.org/index.php/apps/calendar/timeGridDay/2027-01-04", "doctor": "Dr. Muster",
                       "raster": "sKV:", "time": "08:15", "link": "https://nc.example.org/x/edit/full/QUJD/next", "title": "sKV:", "free": True, "minutes": 15},
                      {"day": "Mo 04.01.2027", "day_link": "", "doctor": "Dr. Muster", "raster": "sKV:", "time": "08:30", "link": "javascript:alert(1)",
                       "title": "sKV:", "free": True, "minutes": 15}]
            gruppen = self.W.grouped(zeilen, True)
            seite = self.W.table_page("Kopf <b>", gruppen, True)
            self.assertEqual(seite.headers, {"Content-Disposition": "inline"})
            # J100: keine Links in der Tabelle (ein Fenster aus der Sandbox hat keine Nextcloud-Sitzung); Links stehen im Chattext.
            self.assertNotIn("<a ", seite.content)
            self.assertNotIn("edit/full", seite.content)
            self.assertEqual(self.W.day_links(gruppen),
                             "Nextcloud öffnen: [Mo 04.01.2027](https://nc.example.org/index.php/apps/calendar/timeGridDay/2027-01-04)")
            self.assertEqual(self.W.day_links(self.W.grouped([zeilen[1]], True)), "")       # ohne sicheren Link keine Zeile
            self.assertNotIn("edit/full", "\n".join(self.W.linked_lines(gruppen, True)))
            self.assertNotIn("javascript", seite.content)
            self.assertIn("08:30", seite.content)
            self.assertIn("Kopf &lt;b&gt;", seite.content)
            # J96: ein Formular je Zeile mit freien Plätzen; Auftrag an den Chat, gebucht wird nach dem Dialog.
            self.assertIn('<div class=f data-day="04.01.2027" data-doctor="Dr. Muster" data-raster="sKV">', seite.content)
            self.assertIn("<select class=t><option>08:15</option><option>08:30</option></select>", seite.content)
            self.assertNotIn("<form", seite.content)                                # ohne allow-forms würde ein Formular nie absenden
            self.assertIn("input:prompt:submit", seite.content)
            self.assertIn("iframe:height", seite.content)                           # Höhe selbst melden, sonst Bildlaufleiste
            self.assertNotIn("Bitte die Telefonnummer eingeben", seite.content)    # J99: Telefon und SMS sind keine Pflicht
            self.assertIn("(p||'keine')", seite.content)
            belegt = self.W.table_page("Kopf", self.W.grouped([dict(zeilen[0], free=False, title="sKV: Erika Beispiel")], False), False)
            self.assertNotIn("class=f", belegt.content)
            self.assertEqual(self.W.plain_lines(gruppen, True), ["Mo 04.01.2027 · Dr. Muster · sKV: 08:15, 08:30"])
        finally:
            for k, v in alt.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
        self.assertIsNone(self.W.table_page("Kopf", {}, True))                     # ohne Open WebUI: Text mit Links

    def test_eintragen_fragt_telefon_sms_und_mail_nach(self):
        # J97: fehlende Angaben fragt das Werkzeug in Open WebUI ab, bevor geprüft und geschrieben wird.
        gesendet, dialoge = [], []

        class Opener:
            def open(self, request, timeout=60):
                daten = json.loads(request.data)
                gesendet.append(daten)
                antwort = {"status": "frei", "text": "Mo 04.01.2027 08:15", "titel": "sKV: Erika Beispiel", "id": "x"} if daten["schritt"] == "pruefen" else {"status": "eingetragen", "text": "ok"}
                return contextlib.closing(io.BytesIO(json.dumps(antwort).encode()))

        async def dialog(ereignis):
            dialoge.append(ereignis["data"]["title"])
            return {"Telefonnummer": "0151 2345678", "SMS-Erinnerung": "Ja", "E-Mail": "", "Termin eintragen?": True}[ereignis["data"]["title"]]
        werkzeug = self.W.Tools()
        werkzeug.valves = types.SimpleNamespace(johm_key="k", johm_url="http://127.0.0.1:3301", zeitzone="Europe/Berlin", tabelle=True)
        alt = self.W.urllib.request.build_opener
        self.W.urllib.request.build_opener = lambda *a: Opener()
        try:
            asyncio.run(werkzeug.termin_eintragen("Erika Beispiel", "04.01.2027", "08:15", __user__={}, __event_call__=dialog))
        finally:
            self.W.urllib.request.build_opener = alt
        self.assertEqual(dialoge, ["Telefonnummer", "SMS-Erinnerung", "E-Mail", "Termin eintragen?"])
        self.assertEqual({k: gesendet[-1][k] for k in ("telefon", "sms", "email", "schritt")},
                         {"telefon": "0151 2345678", "sms": "ja", "email": "", "schritt": "eintragen"})
        dialoge.clear()                                                             # alles schon im Auftrag: keine Rückfrage
        self.W.urllib.request.build_opener = lambda *a: Opener()
        try:
            asyncio.run(werkzeug.termin_eintragen("Erika Beispiel", "04.01.2027", "08:15", telefon="0151 2345678", sms="nein",
                                                  email="erika@example.org", __user__={}, __event_call__=dialog))
        finally:
            self.W.urllib.request.build_opener = alt
        self.assertEqual(dialoge, ["Termin eintragen?"])
        self.assertEqual(gesendet[-1]["email"], "erika@example.org")
        # J99: nichts davon ist Pflicht. Aus der Tabelle kommen „keine“/„offen“: keine Rückfrage, leer an johm.
        dialoge.clear()
        self.W.urllib.request.build_opener = lambda *a: Opener()
        try:
            asyncio.run(werkzeug.termin_eintragen("Erika Beispiel", "04.01.2027", "08:15", telefon="keine", sms="offen",
                                                  email="keine", __user__={}, __event_call__=dialog))
        finally:
            self.W.urllib.request.build_opener = alt
        self.assertEqual(dialoge, ["Termin eintragen?"])
        self.assertEqual({k: gesendet[-1][k] for k in ("telefon", "sms", "email")}, {"telefon": "", "sms": "", "email": ""})
        self.W.urllib.request.build_opener = lambda *a: Opener()
        try:
            asyncio.run(werkzeug.termin_eintragen("Erika Beispiel", "04.01.2027", "08:15", telefon="0151 2345678", sms="keine",
                                                  email="", __user__={}, __event_call__=dialog))
        finally:
            self.W.urllib.request.build_opener = alt
        self.assertEqual(gesendet[-1]["sms"], "nein")                              # „keine SMS“ heißt nein, nicht offen

    def test_eintrag_tag_und_uhrzeit(self):
        heute = dt.date(2026, 11, 27)
        self.assertEqual(self.W.one_day("14.01.26", heute).isoformat(), "2026-01-14")
        self.assertEqual(self.W.one_day("14.01.2027", heute).isoformat(), "2027-01-14")
        self.assertEqual(self.W.one_day("Montag", heute).isoformat(), "2026-11-30")
        with self.assertRaises(ValueError):
            self.W.one_day("nächste Woche", heute)
        self.assertEqual([self.W.clock(t) for t in ("13:00", "13 Uhr", "9.30", "8")], ["13:00", "13:00", "09:30", "08:00"])
        with self.assertRaises(ValueError):
            self.W.clock("25:00")

    def test_grenzen(self):
        self.assertEqual(self.zeit("2026-12-01", "2027-03-01")[1], "2027-01-01")
        with self.assertRaises(ValueError):
            self.zeit("irgendwann")
        with self.assertRaises(ValueError):
            self.zeit("2026-12-10", "2026-12-01")


    def test_abstand_zu_einem_datum(self):
        # J104: das Modell sagt, was es braucht; das Werkzeug rechnet die Tage aus.
        heute = dt.date(2026, 12, 3)
        zeit = lambda von, bis="": tuple(d.isoformat() for d in self.W.period(von, bis, heute))
        self.assertEqual(zeit("30.10.2026 + 6W1T", "30.10.2026 + 8W"), ("2026-12-12", "2026-12-25"))
        self.assertEqual(zeit("30.10.+6w1t", "30.10. + 8 Wochen"), ("2026-12-12", "2026-12-25"))   # ohne Jahr: das nächste zu heute
        self.assertEqual(zeit("2026-10-30 + 43 Tage"), ("2026-12-12", "2026-12-18"))
        self.assertEqual(zeit("heute - 2W"), ("2026-11-19", "2026-11-25"))
        self.assertEqual(zeit("ab 30.10.2026 + 6 Wochen 1 Tag"), ("2026-12-12", "2026-12-18"))
        self.assertTrue(self.W.computed("30.10.2026 + 6W1T"))
        self.assertFalse(self.W.computed("KW 2"))
        self.assertFalse(self.W.computed("2026-10-30"))
        with self.assertRaises(ValueError):
            zeit("30.10.2026 + 2 Jahre")

    def test_monate_und_mehrere_abstaende(self):
        # J109: Fristende und Fenster rückwärts, im Werkzeug gerechnet.
        heute = dt.date(2026, 12, 3)
        zeit = lambda von, bis="": tuple(d.isoformat() for d in self.W.period(von, bis, heute))
        self.assertEqual(zeit("13.11.2026 + 3M - 4W", "13.11.2026 + 3M"), ("2027-01-16", "2027-02-13"))
        self.assertEqual(zeit("13.11. + 3 Monate - 4 Wochen", "13.11. + 3 Monate"), ("2027-01-16", "2027-02-13"))
        self.assertEqual(zeit("31.01.2027 + 1M"), ("2027-02-28", "2027-03-06"))
        self.assertTrue(self.W.computed("13.11.2026 + 3M - 4W"))

    def test_terminarten_mit_regeln(self):
        arten = [{"bezeichnung": "Vorsorge", "raster": ["Termin", "sTermin"], "akut": False, "regel": ""},
                 {"bezeichnung": "Akuttermin", "raster": ["Akut"], "akut": True, "regel": ""},
                 {"bezeichnung": "Schwangerschaft", "raster": ["Schw"], "akut": False,
                  "regel": "frühestens SSW 6+1, spätestens SSW 8+0, gerechnet ab dem ersten Tag der letzten Periode"}]
        zeile = self.W.kinds_line(arten)
        self.assertIn("Vorsorge (Raster Termin, sTermin)", zeile)
        self.assertIn("Akuttermin (Raster Akut; Akut)", zeile)
        self.assertIn("Schwangerschaft (Raster Schw; Praxisregel: frühestens SSW 6+1", zeile)
        self.assertEqual(self.W.kinds_line([]), "")

    def kalender(self, zeilen, **werte):
        # Ruft praxiskalender mit einer nachgestellten Antwort von johm auf, ohne Netz.
        werkzeug = self.W.Tools()
        werkzeug.valves = types.SimpleNamespace(johm_url="http://127.0.0.1:3301", johm_key="k", zeitzone="Europe/Berlin", tabelle=False)
        antwort = {"count": len(zeilen), "truncated": False, "rows": zeilen, "doctors": ["Dr. Muster"], "today": "Do 03.12.2026",
                   "arten": [{"bezeichnung": "Schwangerschaft", "raster": ["Schw"], "akut": False, "regel": "frühestens SSW 6+1"}]}

        class Antwort(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        gesehen = {}

        def oeffnen(anfrage, timeout=None):
            gesehen["url"] = anfrage.full_url
            return Antwort(json.dumps(antwort).encode())
        alt = self.W.urllib.request.build_opener
        self.W.urllib.request.build_opener = lambda *a: types.SimpleNamespace(open=oeffnen)
        try:
            return asyncio.run(werkzeug.praxiskalender(**werte)), gesehen
        finally:
            self.W.urllib.request.build_opener = alt

    def test_grosse_liste_nur_als_zusammenfassung(self):
        # J104: eine volle Woche darf den Kontext des Modells nicht füllen (Anlass: truncated = 1 bei 252 Einträgen).
        zeilen = [{"day": f"Mo {14 + i // 40:02d}.12.2026", "day_link": "", "doctor": "Dr. Muster", "raster": "Schw:",
                   "time": f"{8 + (i % 40) // 4:02d}:{(i % 4) * 15:02d}", "link": "", "title": "Schw:", "free": True, "minutes": 15}
                  for i in range(80)]
        text, gesehen = self.kalender(zeilen, von="30.10.2026 + 6W1T", bis="30.10.2026 + 8W", art="Schwangerschaft")
        self.assertIn("von=2026-12-12", gesehen["url"])
        self.assertIn("bis=2026-12-25", gesehen["url"])
        self.assertIn("art=Schwangerschaft", gesehen["url"])
        self.assertIn("Sa 12.12.2026 bis Fr 25.12.2026 (berechnet aus von „30.10.2026 + 6W1T“, bis „30.10.2026 + 8W“)", text)
        self.assertIn("Terminarten der Praxis", text)
        self.assertIn("Praxisregel: frühestens SSW 6+1", text)
        self.assertIn("Mo 14.12.2026 · Dr. Muster · Schw: 40 frei, 08:00–17:45", text)
        self.assertNotIn("08:15", text)                                         # keine einzelnen Uhrzeiten
        self.assertIn("auch fachliche; antworte nie leer", text)
        self.assertNotIn("Nichts ergänzen", text)
        kurz, _ = self.kalender(zeilen[:3])
        self.assertIn("08:00, 08:15, 08:30", kurz.replace("](", " ").replace("[", ""))   # bis 60 Einträge die volle Liste
        self.assertNotIn("berechnet aus", kurz)

    def test_belegte_eintraege_nur_gezaehlt(self):
        zeilen = [{"day": "Mo 14.12.2026", "day_link": "", "doctor": "Dr. Muster", "raster": "Schw:", "time": f"{8 + i // 4:02d}:{(i % 4) * 15:02d}",
                   "link": "", "title": "Schw: Erika Beispiel" if i % 2 else "Schw:", "free": not i % 2, "minutes": 15} for i in range(70)]
        text, _ = self.kalender(zeilen, nur_frei=False)
        self.assertIn("Mo 14.12.2026 · Dr. Muster: 35 belegt, 35 frei (frei ab 08:00)", text)
        self.assertNotIn("Erika", text)


class ChatUebersicht(unittest.TestCase):
    """J104: der Server nennt die Terminarten mit ihren Regeln; art nimmt auch die Bezeichnung."""

    def test_terminarten_und_bezeichnung_als_art(self):
        import ast
        quelle = (ROOT / "quelle" / "desk.py").read_text(encoding="utf-8")
        teile = [n for n in ast.parse(quelle).body if isinstance(n, ast.FunctionDef) and n.name in ("flat_name", "calendar_overview")]
        start = stempel(2026, 12, 14, 8, 0)
        cfg = dict(CFG, pregnancy_from="6+1", pregnancy_to="8+0", free_titles=CFG["free_titles"] + ["Schw:"],
                   appointment_types=dict(CFG["appointment_types"], schwanger={"label": "Schwangerschaft", "free_titles": ["Schw:"], "pregnancy": True}))

        class Dav:
            zone = ZONE

            def agenda(self, a, b):
                return [dict(title=t, free=True, start=start + i * 900, end=start + i * 900 + 900, calendar="A", href=f"/{i}.ics")
                        for i, t in enumerate(("Schw:", "Termin:", "Akut:"))]

            def web_link(self, *a):
                return ""

            def day_link(self, *a):
                return ""
        ns = {"re": __import__("re"), "web": types.SimpleNamespace(HTTPForbidden=PermissionError),
              "boxes": types.SimpleNamespace(catalog=lambda: {"1": {"config": {"username": "praxis@example.org"}}}, allowed=lambda u, b: True),
              "appointments": types.SimpleNamespace(settings=lambda: cfg, client=lambda: Dav(), doctors=A.doctors, doctor_of=A.doctor_of, kinds=A.kinds)}
        exec(compile(ast.Module(body=teile, type_ignores=[]), "desk.py", "exec"), ns)
        frage = lambda **w: ns["calendar_overview"](dict({"von": "2026-12-14", "bis": "2026-12-14", "frei": "1"}, **w), {"email": "mfa@example.org"})
        alles = frage()
        schw = next(a for a in alles["arten"] if a["bezeichnung"] == "Schwangerschaft")
        self.assertEqual(schw["raster"], ["Schw"])
        self.assertIn("frühestens SSW 6+1, spätestens SSW 8+0", schw["regel"])
        self.assertTrue(next(a for a in alles["arten"] if a["bezeichnung"] == "Akuttermin")["akut"])
        self.assertEqual([r["title"] for r in frage(art="Schwangerschaft")["rows"]], ["Schw:"])   # Bezeichnung statt Raster
        self.assertEqual([r["title"] for r in frage(art="Schw")["rows"]], ["Schw:"])              # Raster wie bisher
        self.assertEqual([r["title"] for r in frage(art="vorsorge")["rows"]], ["Termin:"])


class DoppelterminGrund(unittest.TestCase):
    """J134: Grund eines Doppeltermins für den Kalender, Stichwort aus dem Mailverlauf, jedes Wort belegt."""

    def setUp(self):
        self.alt = A.reading
        A.reading = types.SimpleNamespace(query=lambda *a, **k: {"stichwort": self.antwort})
        self.addCleanup(setattr, A, "reading", self.alt)
        self.antwort = ""

    def test_beleg_wort_fuer_wort(self):
        verlauf = "Ich hätte gern die Vorsorge und dazu einen Brust-Ultraschall. Außerdem möchte ich über Verhütung sprechen."
        self.assertEqual(A.reason_backed("Brustultraschall", verlauf), "Brustultraschall")            # Wortverbindung
        self.assertEqual(A.reason_backed("Vorsorge + Ultraschall", verlauf), "Vorsorge + Ultraschall")
        self.assertEqual(A.reason_backed("Beratung Verhütung", verlauf), "")                          # „Beratung“ steht nicht da
        self.assertEqual(A.reason_backed("Ultraschall 14:00", verlauf), "")                           # Uhrzeit
        self.assertEqual(A.reason_backed("Vorsorge Ultraschall Verhütung Gespräch", verlauf), "")     # mehr als drei Wörter
        self.assertEqual(A.reason_backed("x" * 41, verlauf + "x" * 41), "")                           # mehr als 40 Zeichen
        self.assertEqual(A.reason_backed("Erika", "Gruß Erika", ["Erika Beispiel"]), "")             # kein Name

    def test_zusatz_aus_der_mail_ohne_modell(self):
        A.reading = types.SimpleNamespace(query=lambda *a, **k: self.fail("kein Modellaufruf"))
        r = A.double_reason("Bitte mit Brustultraschall.", [], [{"what": "Brustultraschall", "quote": "mit Brustultraschall"}])
        self.assertEqual(r, {"reason": "Brustultraschall", "source": "mail"})

    def test_terminart_geht_mit_ans_modell(self):
        gesehen = []
        A.reading = types.SimpleNamespace(query=lambda regel, daten, *a, **k: gesehen.append(daten) or {"stichwort": "Kontrolle Tastbefund"})
        r = A.double_reason("Ich muss den Termin (Vorsorge und Kontrolle Tastbefund) verschieben.", [], [], [], "Vorsorge")
        self.assertEqual(r, {"reason": "Kontrolle Tastbefund", "source": "john"})
        self.assertEqual(gesehen[0]["terminart"], "Vorsorge")
        self.assertIn("Stichwort", A.REASON_RULE)

    def test_vorschlag_aus_dem_verlauf_nur_mit_beleg(self):
        self.antwort = "Spirale legen"
        r = A.double_reason("Passt der Montag?", ["Ich möchte mir die Spirale legen lassen."])
        self.assertEqual(r, {"reason": "Spirale legen", "source": "john"})
        self.antwort = "Spirale entfernen"                                                             # „entfernen“ steht nicht da
        self.assertEqual(A.double_reason("Passt der Montag?", ["Ich möchte mir die Spirale legen lassen."]), {"reason": "", "source": "keiner"})
        # höchstens zehn Mails und 6.000 Zeichen, die geöffnete Mail zuerst
        self.antwort = "Spirale legen"
        lang = ["Füllmail " + "x" * 2990] * 12 + ["Ich möchte mir die Spirale legen lassen."]
        self.assertEqual(A.double_reason("Passt der Montag?", lang)["reason"], "")
        def kaputt(*a, **k): raise OSError("aus")
        A.reading = types.SimpleNamespace(query=kaputt)
        self.assertEqual(A.double_reason("Passt der Montag?", ["Spirale legen"]), {"reason": "", "source": "fehler"})


class MailVerlauf(unittest.TestCase):
    """J106: Verlauf mit der Absenderadresse aus allen Ordnern, nur lesend."""

    def setUp(self):
        import ast
        baum = ast.parse((ROOT / "quelle" / "desk.py").read_text(encoding="utf-8"))
        namen = ("trail_folders", "trail_address", "mail_trail", "received_at", "trail_mail", "recent_texts")
        teile = [n for n in baum.body if (isinstance(n, ast.FunctionDef) and n.name in namen)
                 or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") in ("TRAIL", "TRAIL_SKIP", "TRAIL_NAMES") for t in n.targets))]
        zeit = lambda tag: dt.datetime(2026, 12, tag, 10, 0)
        def mail(von, an, betreff, mid, tag):
            datum = email.utils.format_datetime(zeit(tag).replace(tzinfo=ZONE))
            roh = f"From: {von}\r\nTo: {an}\r\nSubject: {betreff}\r\nMessage-ID: {mid}\r\nDate: {datum}\r\n\r\nText {betreff}".encode()
            return {"roh": roh, "zeit": zeit(tag)}
        P = "Erika Beispiel <patientin@example.org>"
        self.ordner = {
            "INBOX": {1: mail(P, "praxis@example.org", "Terminwunsch", "<m1@x>", 3)},
            "Gesendet": {2: mail("praxis@example.org", P, "Ihr Termin", "<m2@x>", 1)},
            "Erledigt": {3: mail(P, "praxis@example.org", "Terminbestätigung [OK AAAAAAAAAA]", "<m3@x>", 2)},
            "INBOX/erledigt": {4: mail(P, "praxis@example.org", "Terminbestätigung [OK AAAAAAAAAA]", "<m3@x>", 2),
                               5: mail("andere-patientin@example.org", "praxis@example.org", "Fremd", "<m5@x>", 2)},
            "Spam": {6: mail(P, "praxis@example.org", "Spam", "<m6@x>", 2)},
            "Johns_Entwürfe": {7: mail("praxis@example.org", P, "Entwurf", "<m7@x>", 3)},
        }
        test = self

        class Postfach:
            aktuell = None

            def list_folders(self):
                flaggen = {"Spam": (b"\\Junk",), "Gesendet": (b"\\Sent",)}
                return [(flaggen.get(n, ()), b"/", n) for n in test.ordner] + [((b"\\Trash",), b"/", "Papierkorb")]

            def select_folder(self, name, readonly=False):
                self.aktuell = name
                return {b"UIDVALIDITY": 7}

            def search(self, kriterien):
                return list(test.ordner.get(self.aktuell, {}))         # der Server findet auch Teiltreffer der Adresse

            def fetch(self, uids, teile):
                feld = b"BODY[HEADER.FIELDS (FROM TO CC SUBJECT MESSAGE-ID)]"
                return {u: {feld: test.ordner[self.aktuell][u]["roh"], b"INTERNALDATE": test.ordner[self.aktuell][u]["zeit"]} for u in uids}

        @contextlib.contextmanager
        def postfach():
            yield Postfach(), {"username": "praxis@example.org"}, "Johns_Entwürfe"

        ctx = {"revision": "r1", "sender": P, "mid": "<m1@x>"}
        self.ns = {"re": __import__("re"), "time": time, "policy": policy, "BytesParser": BytesParser, "Conflict": RuntimeError,
                   "mailbox": postfach, "context": lambda c, f, i: (None, ctx), "review_context": lambda *a: (None, ctx),
                   "fetch_message": lambda c, uid: (BytesParser(policy=policy.default).parsebytes(test.ordner[c.aktuell][uid]["roh"]), "x"),
                   "mailbody": lambda m: m.get_body(("plain",)).get_content(), "anhaenge": types.SimpleNamespace(names=lambda m: []),
                   "appointments": types.SimpleNamespace(enabled=lambda: True, settings=lambda: {}, own_text=A.own_text,
                                                         reference_time=lambda ctx, zone, now: int(dt.datetime(2026, 12, 3, 10, 0, tzinfo=ZONE).timestamp()),
                                                         mail_status=lambda src, mid, betreff: "John: gebucht" if "[OK" in betreff else ""),
                   "print": lambda *a, **k: None}
        exec(compile(ast.Module(body=teile, type_ignores=[]), "desk.py", "exec"), self.ns)

    def test_verlauf_aus_allen_ordnern_ohne_spam_entwuerfe_und_teiltreffer(self):
        zeilen = self.ns["mail_trail"]("5-1", "r1")
        self.assertEqual([(z["subject"], z["folder"], z["way"], z["current"]) for z in zeilen],
                         [("Terminwunsch", "Posteingang", "von", True),
                          ("Terminbestätigung [OK AAAAAAAAAA]", "Erledigt", "von", False),   # doppelt in zwei Ordnern: einmal
                          ("Ihr Termin", "Gesendet", "an", False)])
        self.assertEqual(zeilen[1]["john"], "John: gebucht")
        self.assertEqual(zeilen[0]["when"], "Do 03.12.2026 10:00")
        with self.assertRaises(RuntimeError):
            self.ns["mail_trail"]("5-1", "alt")                                          # Mail inzwischen geändert

    def test_j134_mails_der_letzten_vier_tage_ohne_die_geoeffnete(self):
        lesen = lambda tage: self.ns["recent_texts"](*self.ns["mailbox"]().__enter__()[::2], "patientin@example.org", {"mid": "<m1@x>"}, days=tage)
        # neueste zuerst, doppelte Mail einmal, ohne Spam, Entwürfe und fremde Adresse
        vier = [t.strip() for t in lesen(4)]
        self.assertEqual(len(vier), 2)
        self.assertTrue(vier[0].startswith("Text Terminbest") and vier[1] == "Text Ihr Termin")
        eins = [t.strip() for t in lesen(1)]                                                     # Eingang 03.12., 10:00
        self.assertEqual(len(eins), 1)
        self.assertTrue(eins[0].startswith("Text Terminbest"))

    def test_verlauf_mail_lesen_nur_mit_dieser_adresse(self):
        zeilen = self.ns["mail_trail"]("5-1", "r1")
        self.assertEqual(self.ns["trail_mail"]("5-1", "r1", zeilen[2]["ref"])["text"].strip(), "Text Ihr Termin")
        with self.assertRaises(ValueError):
            self.ns["trail_mail"]("5-1", "r1", "INBOX/erledigt\x007\x005")              # fremde Adresse
        with self.assertRaises(ValueError):
            self.ns["trail_mail"]("5-1", "r1", "Spam\x007\x006")                          # Ordner nicht im Verlauf


class InstallerListen(unittest.TestCase):
    """Anlass 2026-12-04: stamm.py stand nur in dateien.txt, nicht in den Kopierlisten von fuss.sh; die Prüfung bei der
    Installation brach mit ModuleNotFoundError ab. Jedes Modul aus quelle/, das desk.py importiert, muss in allen drei Listen stehen."""

    def test_jedes_importierte_modul_wird_installiert(self):
        quelle = ROOT / "quelle"
        desk = (quelle / "desk.py").read_text(encoding="utf-8")
        module = {m + ".py" for m in re.findall(r"^import (\w+)\s*$", desk, re.M) if (quelle / (m + ".py")).exists()}
        self.assertIn("stamm.py", module)
        fuss = (ROOT / "installer" / "fuss.sh").read_text(encoding="utf-8")
        kopie = next(l for l in fuss.splitlines() if l.startswith("for file in lesehilfe.json"))
        pruefung = next(l for l in fuss.splitlines() if l.startswith('for name in ("reading.py"'))
        dateien = set((ROOT / "installer" / "dateien.txt").read_text(encoding="utf-8").split())
        for name in sorted(module):
            if name.startswith("johp"):
                continue
            self.assertIn(" " + name + " ", kopie, name)
            self.assertIn('"' + name + '"', pruefung, name)
            self.assertIn(name, dateien, name)


class StammAnzeige(unittest.TestCase):
    """J110/J111: letzter Besuch und Arzt aus dem Spiegel (E87), Name auch aus Gruß oder Signatur, sonst „Nicht im Stamm
    gefunden“; nur erfundene Daten."""

    def setUp(self):
        import stamm
        self.S = stamm
        stamm._memo.clear()
        self.alt = (stamm.settings, stamm.connect)
        self.addCleanup(lambda: (setattr(stamm, "settings", self.alt[0]), setattr(stamm, "connect", self.alt[1])))
        stamm.settings = lambda: {"host": "db.example.org"}
        self.stand = dt.datetime(2026, 12, 4, 14, 44)
        self.fragen = []

    def spiegel(self, treffer):
        """Nachgestellter Spiegel: treffer je Stufe ("adresse", "name", "weit", "telefon") als Zeilen."""
        test = self

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args=()):
                stufe = ("telefon" if "telefon" in sql else "adresse" if "email" in sql
                         else ("einzeln-nachname" if "einzeln nachname" in sql else "einzeln-vorname") if "einzeln" in sql
                         else "weit" if "LIKE" in sql else "name" if "nachname" in sql else "stand")
                test.fragen.append((stufe, args))
                self.rows = treffer.get(stufe, [])

            def fetchall(self):
                return self.rows

            def fetchone(self):
                return (test.stand,)
        self.S.connect = lambda cfg: types.SimpleNamespace(cursor=lambda: Cursor(), close=lambda: None)

    def zeile(self, vorname="Erika", geb=dt.date(1985, 3, 2), behandler="Muster, Anna", besuch=dt.date(2026, 10, 12)):
        return (vorname, "Beispiel", geb, behandler, besuch, self.stand)

    def ctx(self, sender="Erika Beispiel <erika@example.org>", text="Ich hätte gern einen Termin."):
        return {"sender": sender, "original": text, "subject": "Anfrage"}

    def protokoll(self, ctx, info):
        import contextlib, io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = self.S.lookup(ctx, info)
        return r, out.getvalue()

    def test_namen_nummern_behandler(self):
        S = self.S
        self.assertEqual(S.sender_name("Erika Beispiel"), ("Erika", "Erika", "Beispiel"))
        self.assertEqual(S.sender_name("Beispiel, Erika Maria"), ("Erika Maria", "Erika", "Beispiel"))
        self.assertEqual(S.sender_name("Dr. Erika von Beispiel"), ("Erika", "Erika", "Beispiel"))
        self.assertIsNone(S.sender_name("Erika"))
        self.assertIsNone(S.sender_name("erika@example.org"))
        self.assertEqual(S.e164("0151 2345678"), "+491512345678")
        self.assertEqual(S.e164("+49 (0)30 123456".replace("(0)", "")), "+4930123456")
        self.assertEqual(S.e164("0049 151 2345678"), "+491512345678")
        self.assertEqual(S.e164(""), "")
        self.assertEqual(S.doctor("Muster, Anna"), "Anna Muster")
        self.assertEqual(S.doctor("Dr. Anna Muster"), "Dr. Anna Muster")
        self.assertEqual(S.plain("Bei%spiel_\\"), "Beispiel")

    def test_treffer_ueber_die_adresse_als_karte(self):
        self.spiegel({"adresse": [self.zeile()]})
        r = self.S.lookup(self.ctx(), {"patient": "eigen", "appointment": "new"})
        self.assertEqual((r["state"], r["title"], r["visit"], r["doctor"], r["via"], r["stand"]),
                         ("found", "In der Kartei", "12.10.2026", "Anna Muster", "Mailadresse", "04.12.2026 14:44"))
        self.assertEqual(r["line"], "Kartei: zuletzt da am 12.10.2026 · Arzt beim letzten Besuch Anna Muster · Stand der Kartei 04.12.2026 14:44")
        self.assertEqual([f[0] for f in self.fragen], ["adresse"])                      # erste Stufe mit Treffer gilt
        self.assertEqual(self.fragen[0][1], ("erika@example.org",))

    def test_arzt_leer_heisst_nicht_hinterlegt(self):
        self.spiegel({"adresse": [self.zeile(behandler=None)]})
        r = self.S.lookup(self.ctx(), {"patient": "eigen"})
        self.assertEqual(r["doctor"], "")
        self.assertIn("Arzt beim letzten Besuch nicht hinterlegt", r["line"])

    def test_name_aus_der_signatur_ohne_anzeigenamen(self):
        # Befund vom 2026-12-04: Mail ohne Anzeigenamen und ohne Adresse im Stamm, der Name nur in der Signatur.
        self.spiegel({"name": [self.zeile()]})
        text = "Liebes Praxisteam,\nich hatte im November einen Termin und brauche ein Rezept.\n\nViele Grüße\nErika Beispiel"
        r, log = self.protokoll(self.ctx(sender="<e.b.1985@example.org>", text=text), {"patient": "eigen"})
        # J112: der volle Name ist grün („sowas ist grün“, 2026-12-04).
        self.assertEqual((r["state"], r["title"], r["via"]), ("found", "In der Kartei", "Name in Gruß oder Signatur"))
        self.assertIn("(über Name in Gruß oder Signatur)", r["line"])
        self.assertEqual(self.fragen[1], ("name", ("Beispiel", "Erika", "Erika")))
        self.assertIn("Stamm: adresse 0 · signatur 1 · ", log)             # jede Stufe, nie ein Wert
        self.assertNotIn("Beispiel", log)

    def test_anzeigename_zuerst_und_kein_name_doppelt(self):
        self.spiegel({})
        text = "Guten Tag\n\nMit freundlichen Grüßen\nErika Beispiel"
        r, log = self.protokoll(self.ctx(text=text), {"patient": "eigen"})
        self.assertEqual([f[0] for f in self.fragen], ["adresse", "name", "weit", "einzeln-nachname", "einzeln-vorname",
                                                       "stand"])                       # gleicher Name nur einmal; J118
        self.assertIn("anzeigename 0 · anzeigename-weit 0", log)
        self.S._memo.clear(); self.fragen.clear()
        r, log = self.protokoll(self.ctx(text="Guten Tag\n\nMit freundlichen Grüßen\nMaria Muster"), {"patient": "eigen"})
        self.assertEqual([f[0] for f in self.fragen], ["adresse", "name", "name", "weit", "weit", "einzeln-nachname",
                                                       "einzeln-vorname", "einzeln-nachname", "einzeln-vorname", "stand"])
        self.assertIn("anzeigename 0 · signatur 0 · anzeigename-weit 0 · signatur-weit 0", log)

    def test_aehnliche_schreibweise(self):
        self.spiegel({"weit": [self.zeile("Erika Maria")]})
        r = self.S.lookup(self.ctx(sender="Erika Beispiel-Muster <x@example.org>"), {"patient": "eigen"})
        self.assertEqual((r["state"], r["via"]), ("check", "Name im Absender, ähnliche Schreibweise"))
        weit = [f[1] for f in self.fragen if f[0] == "weit"][0]
        self.assertEqual(weit, ("Beispiel-Muster", "Beispiel-Muster-%", "%-Beispiel-Muster", "Beispiel-Muster", "Beispiel-Muster",
                                "Erika", "Erika %", "Erika-%", "Erika"))

    def test_telefon_ist_sicher(self):
        self.spiegel({"telefon": [self.zeile()]})
        r = self.S.lookup(self.ctx(sender="<info@example.org>", text="Bitte rufen Sie mich an: 0151 2345678"), {"patient": "eigen"})
        self.assertEqual((r["state"], r["via"]), ("found", "Telefonnummer"))
        self.assertIn("(über Telefonnummer)", r["line"])
        self.assertIn("Kartei:", r["line"])
        self.assertEqual([f[0] for f in self.fragen], ["adresse", "telefon"])           # ohne Namen keine Namenssuche
        self.assertEqual(self.fragen[-1][1], ("+491512345678",))

    def test_mehrere_personen_mit_vorname_und_jahr(self):
        self.spiegel({"adresse": [self.zeile(), self.zeile("Ben", dt.date(2015, 6, 1), "Muster, Anna", None)]})
        r = self.S.lookup(self.ctx(), {"patient": "andere"})
        self.assertEqual((r["state"], r["title"], r["other"]), ("several", "2 Personen in der Kartei", True))
        self.assertEqual(r["people"], [{"first": "Erika", "year": 1985, "doctor": "Anna Muster", "visit": "12.10.2026"},
                                       {"first": "Ben", "year": 2015, "doctor": "Anna Muster", "visit": ""}])
        self.assertIn("2 Personen über Mailadresse: Erika, *1985, Arzt Anna Muster, zuletzt da am 12.10.2026; "
                      "Ben, *2015, Arzt Anna Muster, noch kein Besuch erfasst", r["line"])
        self.assertNotIn("Beispiel", str(r))                                              # kein Nachname, kein volles Datum
        self.assertNotIn("02.03.1985", str(r))

    def test_nicht_gefunden_statt_neupatient(self):
        self.spiegel({})
        r = self.S.lookup(self.ctx(), {"patient": "eigen"})
        self.assertEqual((r["state"], r["line"]), ("none", "Nicht in der Kartei gefunden · Stand der Kartei 04.12.2026 14:44"))
        self.assertNotIn("Neupatient", str(r))
        self.assertNotIn("Stamm", str(r))                                                   # J112: für die MFA „Kartei“
        self.S._memo.clear()
        self.assertTrue(self.S.lookup(self.ctx(), {"patient": "andere"})["other"])
        self.S._memo.clear()
        self.assertEqual(self.S.lookup(self.ctx(), {"patient": "unklar", "appointment": "cancel"})["state"], "none")   # Terminanliegen zählt
        self.S._memo.clear()
        self.assertEqual(self.S.lookup(self.ctx(), {"patient": "keiner", "appointment": "none"}), {"state": "", "line": ""})

    def test_nicht_erreichbar_und_ohne_einrichtung_nichts(self):
        def kaputt(cfg):
            raise OSError("keine Verbindung")
        self.S.connect = kaputt
        r = self.S.lookup(self.ctx(), {"patient": "eigen"})
        self.assertEqual(r["state"], "error")
        self.assertEqual(r["line"], "Kartei nicht erreichbar")
        self.S.settings = lambda: None
        self.assertEqual(self.S.lookup(self.ctx(), {"patient": "eigen"}), {})

    def test_gemerkt_je_mail(self):
        self.spiegel({"adresse": [self.zeile()]})
        self.S.lookup(self.ctx(), {"patient": "eigen"})
        self.S.lookup(self.ctx(), {"patient": "eigen"})
        self.assertEqual(len(self.fragen), 1)

    def test_name_aus_dem_terminwunsch_nur_aus_dem_gedaechtnis(self):
        import appointments
        vorher = appointments.remembered_name
        self.addCleanup(setattr, appointments, "remembered_name", vorher)
        appointments.remembered_name = lambda ctx, info: "Erika Beispiel"
        self.spiegel({"name": [self.zeile()]})
        r = self.S.lookup(self.ctx(sender="<x@example.org>", text="Termin bitte."), {"patient": "eigen"})
        self.assertEqual(r["via"], "Name aus dem Terminwunsch")

    def test_einstellung_und_tls(self):
        alt = self.alt[0]
        self.S.settings = alt
        import appointments
        vorher = appointments.settings
        self.addCleanup(setattr, appointments, "settings", vorher)
        appointments.settings = lambda: {"spiegel": {"host": ""}}
        self.assertIsNone(self.S.settings())                                            # leerer Rechner = aus
        appointments.settings = lambda: {}
        self.assertIsNone(self.S.settings())

    def test_leseschritt_liefert_patientenbezug(self):
        # Der echte Leseschritt (in den übrigen Tests ist reading nachgestellt), Modell nachgestellt.
        import importlib.util
        spec = importlib.util.spec_from_file_location("reading_echt", ROOT / "quelle" / "reading.py")
        R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
        antwort = {"lang": "de", "translation": "", "signals": {}, "appointment": "none", "patient": "andere"}
        R.query = lambda *a, **k: dict(antwort)
        ctx = {"subject": "Rezept", "original": "Ich brauche ein Rezept für meine Tochter.", "revision": "1"}
        self.assertEqual(R.interpret(ctx)["patient"], "andere")
        antwort["patient"] = "quatsch"
        self.assertEqual(R.interpret(ctx)["patient"], "unklar")

    def test_merker_der_terminwuensche_wird_nur_gelesen(self):
        import appointments
        if not hasattr(appointments, "wish_key"):
            self.skipTest("appointments nachgestellt")
        cfg = {"timezone": "Europe/Berlin", "appointment_types": []}
        vorher = (appointments.enabled, appointments.settings)
        self.addCleanup(lambda: (setattr(appointments, "enabled", vorher[0]), setattr(appointments, "settings", vorher[1])))
        appointments.enabled = lambda: True
        appointments.settings = lambda: cfg
        ctx = {"subject": "Termin", "original": "Bitte einen Termin."}
        info = {"translation": "", "appointment": "new"}
        self.assertEqual(appointments.remembered_name(ctx, info), "")                    # nichts gelesen: leer, kein Modell
        from zoneinfo import ZoneInfo
        key = appointments.wish_key("Termin\nBitte einen Termin.", dt.datetime.now(ZoneInfo("Europe/Berlin")), cfg, True)
        appointments._wishes[key] = (time.monotonic() + 60, json.dumps({"wishes": [{"person": "absenderin", "signed": "Erika Beispiel"}], "facts": {}}))
        self.addCleanup(appointments._wishes.pop, key, None)
        self.assertEqual(appointments.remembered_name(ctx, info), "Erika Beispiel")

    # J118: genau eine Person über einen Namen allein (Befund vom 2026-12-06: Spitzname als Vorname, Nachname eindeutig).
    def test_j118_spitzname_nachname_eindeutig_ist_gelb(self):
        self.spiegel({"einzeln-nachname": [self.zeile("Katharina")]})
        r, log = self.protokoll(self.ctx(sender="Kathi Beispiel <k.b@example.org>"), {"patient": "eigen"})
        self.assertEqual((r["state"], r["title"], r["via"]), ("check", "Bitte prüfen", "Nachname im Absender"))
        self.assertEqual((r["kartei_first"], r["read_first"]), ("Katharina", "Kathi"))
        self.assertIn("(über Nachname im Absender – bitte prüfen; Vorname in der Kartei Katharina, gelesen Kathi)", r["line"])
        self.assertIn("anzeigename-weit 0 · anzeigename-nachname 1", log)
        self.assertNotIn("Beispiel", log)
        nachname = [f[1] for f in self.fragen if f[0] == "einzeln-nachname"][0]
        self.assertEqual(nachname, ("Beispiel", "Beispiel-%", "%-Beispiel", "Beispiel", "Beispiel"))

    def test_j118_haeufiger_nachname_ist_kein_treffer(self):
        # Mehr als eine Person über einen Namen allein: kein Treffer, keine Liste fremder Personen.
        self.spiegel({"einzeln-nachname": [self.zeile("Anna"), self.zeile("Berta")]})
        r, log = self.protokoll(self.ctx(sender="Kathi Beispiel <k.b@example.org>"), {"patient": "eigen"})
        self.assertEqual(r["state"], "none")
        self.assertNotIn("people", r)
        self.assertIn("anzeigename-nachname >1 · anzeigename-vorname 0", log)

    def test_j118_vorname_eindeutig_nachname_passt_nicht_ist_gelb(self):
        self.spiegel({"einzeln-vorname": [self.zeile("Erika")]})
        r = self.S.lookup(self.ctx(sender="Erika Anders <e.a@example.org>"), {"patient": "eigen"})
        self.assertEqual((r["state"], r["via"], r["read_last"]), ("check", "Vorname im Absender", "Anders"))
        self.assertIn("gelesener Nachname Anders passt nicht", r["line"])
        self.assertNotIn("kartei_first", r)

    def test_j118_ein_wort_eindeutig_ist_gruen(self):
        self.spiegel({"einzeln-nachname": [self.zeile()]})
        r, log = self.protokoll(self.ctx(sender="Beispiel <x@example.org>"), {"patient": "eigen"})
        self.assertEqual((r["state"], r["title"], r["via"]), ("found", "In der Kartei", "Nachname im Absender"))
        self.assertIn("(über Nachname im Absender)", r["line"])
        self.assertIn("anzeigename-nachname-allein 1", log)
        self.assertEqual([f[0] for f in self.fragen], ["adresse", "einzeln-nachname"])

    def test_j118_ein_wort_als_vorname(self):
        self.spiegel({"einzeln-vorname": [self.zeile()]})
        r = self.S.lookup(self.ctx(sender="Erika <x@example.org>"), {"patient": "eigen"})
        self.assertEqual((r["state"], r["via"]), ("found", "Vorname im Absender"))

    def test_j118_ein_wort_zaehlt_nicht_neben_vollem_namen(self):
        # Steht irgendwo Vor- und Nachname, wird ein einzelnes Wort nicht allein gesucht.
        self.spiegel({})
        text = "Guten Tag\n\nViele Grüße\nErika Beispiel"
        r, log = self.protokoll(self.ctx(sender="Beispiel <x@example.org>", text=text), {"patient": "eigen"})
        self.assertNotIn("allein", log)
        self.assertIn("signatur-nachname 0", log)

    def test_ohne_patientenbezug_keine_ampel_auch_bei_treffer(self):
        # Befund vom 2026-12-06 nach J118: Mail ohne Patientenbezug zeigte eine Person über den Vornamen allein.
        self.spiegel({"adresse": [self.zeile()], "einzeln-vorname": [self.zeile()]})
        for info in ({"patient": "keiner", "appointment": "none"}, {"patient": "unklar"}, {}):
            self.S._memo.clear(); self.fragen.clear()
            self.assertEqual(self.S.lookup(self.ctx(sender="Erika Anders <e.a@example.org>"), info), {"state": "", "line": ""})
            self.assertEqual(self.fragen, [])                                              # Kartei gar nicht gefragt

    def test_j120_namen_fuer_die_terminsuche(self):
        S = self.S
        self.spiegel({"adresse": [self.zeile()]})
        self.assertEqual(S.names_for("E. B. <erika@example.org>"), ["Erika", "Beispiel"])          # über die Adresse
        S._names.clear(); self.fragen.clear()
        self.spiegel({"einzeln-nachname": [self.zeile()]})
        self.assertEqual(S.names_for("Kathi Beispiel <k@example.org>"), [])                        # nur ein Name: nicht sicher genug
        S._names.clear()
        self.spiegel({"weit": [self.zeile()]})
        self.assertEqual(S.names_for("Erika Beispiel <x@example.org>"), [])                       # weitere Schreibweise: nicht sicher
        S._names.clear()
        self.spiegel({"adresse": [self.zeile(), self.zeile("Anna")]})
        self.assertEqual(S.names_for("x <x@example.org>"), [])                                    # zwei Personen

    def test_j118_einzelnes_wort(self):
        S = self.S
        self.assertEqual(S.single_name("Beispiel"), "Beispiel")
        self.assertEqual(S.single_name("Müller-Lüdenscheidt"), "Müller-Lüdenscheidt")
        self.assertEqual(S.single_name("Dr. Beispiel"), "Beispiel")
        for wort in ("", "Erika Beispiel", "x@example.org", "Dr.", "E", "Praxis123", "Frau"):
            self.assertEqual(S.single_name(wort), "", wort)


class AmpelInDerListe(unittest.TestCase):
    """J112: Ampel der Kartei in der Postfachliste, nur aus dem Gedächtnis, je Postfach getrennt."""

    def setUp(self):
        import ast
        baum = ast.parse((ROOT / "quelle" / "desk.py").read_text(encoding="utf-8"))
        teile = [k for k in baum.body if isinstance(k, ast.FunctionDef) and k.name in ("light_key", "remember_light", "lights")]
        self.kasten = {"id": "p"}
        self.ns = {"time": time, "PREFETCH_HOURS": 8, "LIGHTS": {},
                   "boxes": types.SimpleNamespace(current=types.SimpleNamespace(get=lambda: self.kasten))}
        exec(compile(ast.Module(body=teile, type_ignores=[]), "desk.py", "exec"), self.ns)

    def test_bekannt_unbekannt_fehler(self):
        n = self.ns
        n["remember_light"]("r-1", {"state": "found", "title": "In der Kartei"})
        n["remember_light"]("r-2", {"state": "", "line": ""})                              # kein Patientenbezug
        n["remember_light"]("r-3", {"state": "error", "line": "Kartei nicht erreichbar"})  # nie gemerkt
        rows = n["lights"]([{"id": "r-1"}, {"id": "r-2"}, {"id": "r-3"}, {"id": "r-4"}])
        self.assertEqual(rows[0]["ampel"]["state"], "found")
        self.assertEqual([("ampel" in r) for r in rows], [True, False, False, False])
        self.kasten = {"id": "q"}                                                           # anderes Postfach
        self.assertNotIn("ampel", n["lights"]([{"id": "r-1"}])[0])
        self.kasten = {"id": "p"}
        n["remember_light"]("r-1", {"state": "error"})                                      # ein Fehler entfernt den alten Stand
        self.assertNotIn("ampel", n["lights"]([{"id": "r-1"}])[0])

    def test_abgelaufen(self):
        n = self.ns
        n["remember_light"]("r-1", {"state": "none"})
        key = next(iter(n["LIGHTS"]))
        n["LIGHTS"][key] = (time.monotonic() - 1, n["LIGHTS"][key][1])
        self.assertNotIn("ampel", n["lights"]([{"id": "r-1"}])[0])


class ChatEintragen(unittest.TestCase):
    """Eintragen aus dem Chat: Prüfung, Bestätigung, Schreiben in einen freien Platz."""

    def setUp(self):
        import ast
        quelle = (ROOT / "quelle" / "desk.py").read_text(encoding="utf-8")
        baum = ast.parse(quelle)
        teile = [n for n in baum.body if isinstance(n, ast.FunctionDef) and n.name in ("flat_name", "calendar_enter", "calendar_remove")]
        self.schreiben = []
        test = self
        start = stempel(2027, 1, 14, 13, 0)
        self.freigebbar = True
        self.belegt = [("Termin: Erika Beispiel Kontrolle", start + 7200, "A"), ("sTermin: Max Muster", start + 7200, "B"),
                       ("Termin: Erika Beispielmann", start + 8100, "A"), ("RESERVIERT für Erika Beispiel · bis morgen · Termin:", start + 9000, "A")]

        plaetze = [dict(id="p0", title="schwanger:", label="A", start=start - 3600, end=start - 2700, cal="termine_a"),
                   dict(id="p1", title="termin:", label="A", start=start, end=start + 900, cal="termine_a"),
                   dict(id="p2", title="termin:", label="A", start=start + 900, end=start + 1800, cal="termine_a"),
                   dict(id="p3", title="stermin:", label="B", start=start + 3600, end=start + 4500, cal="termine_b")]

        class Dav:
            zone = ZONE
            cfg = dict(CFG, mode="live")

            def agenda(self, a, b):
                return [{"title": "Schwanger:" if p["id"] == "p0" else p["title"].capitalize().replace("Stermin", "sTermin"),
                         "free": True, "raster": True, "start": p["start"]} for p in plaetze] + [
                    dict(title=t, free=False, raster=True, start=st, end=st + 900, calendar=c, path="termine_" + c.lower(), href=f"/{i}.ics")
                    for i, (t, st, c) in enumerate(test.belegt)]

            def free_entry(self, verweis):
                test.schreiben.append(("frei", verweis["title"], verweis["start"]))
                return test.freigebbar

            def scan(self, a, b):
                erlaubt = {t.strip().casefold() for t in self.cfg["free_titles"]}
                return [dict(p) for p in plaetze if p["title"] in erlaubt]

            def change(self, slot, code, action, **werte):
                test.schreiben.append((slot["id"], action, werte.get("name"), werte.get("phone"), werte.get("note", "")))
                return "fp"

        cfg = dict(CFG, mode="live")
        self.ns = {"re": __import__("re"), "time": types.SimpleNamespace(time=lambda: JETZT.timestamp()), "wording": wording,
                   "hashlib": __import__("hashlib"), "json": json,
                   "web": types.SimpleNamespace(HTTPForbidden=PermissionError),
                   "boxes": types.SimpleNamespace(catalog=lambda: {"1": {"config": {"username": "praxis@example.org"}}}, allowed=lambda u, b: True),
                   "appointments": types.SimpleNamespace(settings=lambda: cfg, client=lambda: Dav(), doctors=A.doctors, doctor_of=A.doctor_of),
                   "print": lambda *a, **k: None}
        exec(compile(ast.Module(body=teile, type_ignores=[]), "desk.py", "exec"), self.ns)

    def eintragen(self, **werte):
        anfrage = dict({"name": "Erika Beispiel", "datum": "2027-01-14", "uhrzeit": "13:00"}, **werte)
        return self.ns["calendar_enter"](anfrage, {"email": "mfa@example.org"})

    def test_pruefen_schreibt_nichts_eintragen_bucht(self):
        gefunden = self.eintragen()
        self.assertEqual((gefunden["status"], gefunden["id"], gefunden["titel"]), ("frei", "p1", "Termin: Erika Beispiel"))
        self.assertIn("Do 14.01.2027 13:00–13:15 · Dr. Beispiel", gefunden["text"])
        self.assertEqual(self.schreiben, [])
        fertig = self.eintragen(schritt="eintragen", id="p1", telefon="030 000000")
        self.assertEqual(fertig["status"], "eingetragen")
        self.assertEqual([(s[0], s[1]) for s in self.schreiben], [("p1", "hold"), ("p1", "book")])
        self.assertEqual(self.schreiben[1][2:4], ("Erika Beispiel", "030 000000"))
        self.assertIn("Eingetragen im Chat von mfa@example.org", self.schreiben[1][4])

    def test_falsche_kennung_wird_nicht_gebucht(self):
        with self.assertRaisesRegex(ValueError, "nicht mehr frei"):
            self.eintragen(schritt="eintragen", id="p2")
        self.assertEqual(self.schreiben, [])

    def test_belegte_zeit_nennt_freie_plaetze_des_tages(self):
        antwort = self.eintragen(uhrzeit="11:00")
        self.assertEqual(antwort["status"], "belegt")
        self.assertEqual(antwort["frei_am_tag"], ["12:00 Schwanger: (Dr. Beispiel)", "13:00 Termin: (Dr. Beispiel)", "13:15 Termin: (Dr. Beispiel)", "14:00 sTermin: (Dr. Muster)"])

    def test_jedes_freie_raster_des_tages_ist_eintragbar(self):
        # "Schwanger:" steht nicht in free_titles, ist aber ein unberührter Rasterplatz.
        gefunden = self.eintragen(uhrzeit="12:00")
        self.assertEqual((gefunden["status"], gefunden["titel"]), ("frei", "Schwanger: Erika Beispiel"))

    def test_arzt_filter_und_unbekannter_arzt(self):
        self.assertEqual(self.eintragen(uhrzeit="13:00", arzt="Muster")["status"], "belegt")
        with self.assertRaisesRegex(ValueError, "Bekannt sind: Dr. Beispiel, Dr. Muster"):
            self.eintragen(arzt="Dr. Niemand")

    def entfernen(self, **werte):
        anfrage = dict({"name": "Erika Beispiel", "datum": "2027-01-14"}, **werte)
        return self.ns["calendar_remove"](anfrage, {"email": "mfa@example.org"})

    def test_entfernen_findet_den_termin_und_gibt_ihn_nach_bestaetigung_frei(self):
        gefunden = self.entfernen(uhrzeit="15:00")
        self.assertEqual((gefunden["status"], gefunden["raster"]), ("gefunden", "Termin:"))
        self.assertIn("15:00–15:15 · Dr. Beispiel · Termin: Erika Beispiel Kontrolle", gefunden["text"])
        self.assertEqual(self.schreiben, [])
        fertig = self.entfernen(uhrzeit="15:00", schritt="entfernen", id=gefunden["id"])
        self.assertEqual(fertig["status"], "entfernt")
        self.assertEqual(self.schreiben[0][:2], ("frei", "Termin: Erika Beispiel Kontrolle"))

    def test_entfernen_nur_ganze_namen_und_keine_reservierung(self):
        # "Beispielmann" ist ein anderer Name, die Reservierung eines Angebots wird hier nicht angefasst.
        self.assertEqual(self.entfernen()["status"], "gefunden")
        self.assertEqual(self.entfernen(name="Max Muster", arzt="Dr. Beispiel")["status"], "nicht_gefunden")
        self.assertEqual(self.entfernen(name="Max Muster")["status"], "gefunden")

    def test_entfernen_mit_falscher_kennung_oder_abgelehnt(self):
        with self.assertRaisesRegex(ValueError, "inzwischen geändert"):
            self.entfernen(schritt="entfernen", id="falsch")
        self.freigebbar = False
        gefunden = self.entfernen()
        with self.assertRaisesRegex(ValueError, "Freigabe abgelehnt"):
            self.entfernen(schritt="entfernen", id=gefunden["id"])

    def test_vergangenheit_und_name_werden_geprueft(self):
        with self.assertRaisesRegex(ValueError, "Vergangenheit. Gemeint ist vielleicht Do 14.01.2027"):
            self.eintragen(datum="2026-01-14")
        with self.assertRaisesRegex(ValueError, "Vor- und Nachnamen"):
            self.eintragen(name="Erika")


class Einstellungen(unittest.TestCase):
    """Einstellungen unter /johm/admin: Überlagerung der Datei, Prüfung, Speichern."""

    def setUp(self):
        import admin
        self.admin = admin
        self.ordner = Path(tempfile.mkdtemp(prefix="johm-admin-"))
        self.alt = os.environ.get("STATE_DIRECTORY")
        os.environ["STATE_DIRECTORY"] = str(self.ordner)
        self.basis = dict(CFG)

    def tearDown(self):
        if self.alt is None:
            os.environ.pop("STATE_DIRECTORY", None)
        else:
            os.environ["STATE_DIRECTORY"] = self.alt

    def werte(self, **neu):
        werte = {k: json.loads(json.dumps(self.basis[k])) for k in self.admin.EDITABLE if k in self.basis}
        werte.update(neu)
        return werte

    def test_einstellungen_liegen_im_zustandsordner_des_arbeitsplatzes(self):
        # Hätte systemd zwei Zustandsordner gesetzt, zählt der erste, der des Mailarbeitsplatzes (0.7.2).
        os.environ["STATE_DIRECTORY"] = str(self.ordner) + ":/var/lib/johm-kalender"
        self.assertEqual(self.admin.path(), self.ordner / "johm-einstellungen.json")
        quelle = (ROOT / "installer" / "fuss.sh").read_text(encoding="utf-8")
        self.assertNotIn("\nStateDirectory=", quelle)

    def test_ohne_einstellungen_gilt_die_datei(self):
        self.assertEqual(self.admin.effective(self.basis), self.basis)
        self.assertEqual(self.admin.sources(self.basis)["calendars"], "Datei")

    def test_gespeicherte_einstellungen_liegen_ueber_der_datei(self):
        rev, geaendert = self.admin.save(self.basis, self.werte(mode="preview", hold_hours=12), 0, "admin@example.org")
        self.assertEqual((rev, "hold_hours" in geaendert), (1, True))
        wirksam = self.admin.effective(self.basis)
        self.assertEqual((wirksam["mode"], wirksam["hold_hours"], wirksam["calendar_home"]), ("preview", 12, self.basis["calendar_home"]))
        self.assertEqual(self.admin.sources(self.basis)["hold_hours"], "Admin")
        gespeichert = json.loads((self.ordner / "johm-einstellungen.json").read_text())
        self.assertNotIn("password_file", gespeichert["settings"])
        self.assertEqual(gespeichert["history"][-1]["by"], "admin@example.org")

    def test_geheimes_und_fremdes_wird_nie_uebernommen(self):
        self.admin.save(self.basis, self.werte(password_file="/tmp/x", calendar_home="https://boese.example"), 0, "a")
        wirksam = self.admin.effective(self.basis)
        self.assertEqual((wirksam["password_file"], wirksam["calendar_home"]), (self.basis["password_file"], self.basis["calendar_home"]))

    def test_gleichzeitiges_speichern_wird_abgelehnt(self):
        self.admin.save(self.basis, self.werte(), 0, "a")
        with self.assertRaisesRegex(ValueError, "inzwischen geändert"):
            self.admin.save(self.basis, self.werte(), 0, "b")

    def test_pruefung_der_eingaben(self):
        faelle = [
            (dict(mode="an"), "Modus"),
            (dict(calendars=[]), "Kalender"),
            (dict(calendars=[{"path": "../x", "label": "A"}]), "Kalenderpfad"),
            (dict(calendars=[{"path": "a", "label": "A", "blocks_only": True}]), "Terminkalender"),
            (dict(free_titles=["Termin"]), "Doppelpunkt"),
            (dict(appointment_types={"x": {"label": "X", "free_titles": ["Unbekannt:"]}}), "als frei markiert"),
            (dict(appointment_types={"a": {"label": "A", "free_titles": ["Termin:"], "urgent": True}, "b": {"label": "B", "free_titles": ["Termin:"], "urgent": True}}), "Nur eine"),
            (dict(doctors=[{"name": "Dr. A", "rasters": ["Termin:"], "calendars": []}, {"name": "Dr. B", "rasters": ["termin:"], "calendars": []}]), "zugeordnet"),
            (dict(doctors=[{"name": "Dr. A", "rasters": [], "calendars": ["Z"]}]), "ausgewählte Kalender"),
            (dict(extra_holidays=["31.12."]), "Freier Tag"),
            (dict(forward_recipients=[{"name": "X", "address": "kaputt"}]), "Weiterleiten"),
            (dict(default_days=900, max_days_mfa=30), "Suchzeitraum"),
            (dict(fachgebiet="x" * 81), "Fachgebiet"),
        ]
        for neu, meldung in faelle:
            with self.subTest(meldung):
                with self.assertRaisesRegex(ValueError, meldung):
                    self.admin.save(self.basis, self.werte(**neu), 0, "a")
        self.assertFalse((self.ordner / "johm-einstellungen.json").exists())

    def test_wer_die_einstellungen_oeffnen_darf(self):
        import ast
        baum = ast.parse((ROOT / "quelle" / "desk.py").read_text(encoding="utf-8"))
        teil = [k for k in baum.body if isinstance(k, ast.FunctionDef) and k.name == "calendar_staff"]
        kasten = {"id": "p", "config": {"username": "praxis@example.org"}}
        ns = {"boxes": types.SimpleNamespace(catalog=lambda: {"p": kasten}, allowed=lambda user, box: user.get("id") == "mfa"),
              "appointments": types.SimpleNamespace(settings=lambda: {"mailboxes": ["Praxis@example.org"]})}
        exec(compile(ast.Module(body=teil, type_ignores=[]), "desk.py", "exec"), ns)
        darf = ns["calendar_staff"]
        self.assertTrue(darf({"id": "mfa", "role": "user"}))
        self.assertTrue(darf({"id": "chef", "role": "admin"}))
        self.assertFalse(darf({"id": "fremd", "role": "user"}))
        self.assertFalse(darf({"id": "mfa", "role": "pending"}))

    def test_kalender_aus_nextcloud_lesen(self):
        antworten = {"PROPFIND": (
            '<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" xmlns:a="http://apple.com/ns/ical/">'
            '<d:response><d:href>/dav/calendars/praxis/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>'
            '<d:response><d:href>/dav/calendars/praxis/2027_a/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/><c:calendar/></d:resourcetype><d:displayname>2027 A</d:displayname>'
            '<a:calendar-color>#aa3377</a:calendar-color><d:current-user-privilege-set><d:privilege><d:write/></d:privilege></d:current-user-privilege-set></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>'
            '</d:multistatus>').encode()}
        dav = types.SimpleNamespace(home="https://cloud.example.org/dav/calendars/praxis/", cfg=dict(CFG),
                                    request=lambda method, url, body=None, headers=None: (antworten[method], {}))
        aufrufe = []

        def agenda(self, a, b):
            aufrufe.append((a, b))
            return [dict(title="Termin:", path="2027_a"), dict(title="Termin: Erika Beispiel", path="2027_a"), dict(title="Schw:", path="2027_a")]
        alt = C.DAV.agenda
        C.DAV.agenda = agenda
        try:
            gefunden = self.admin.discover(dav)
        finally:
            C.DAV.agenda = alt
        self.assertEqual(len(gefunden), 1)
        self.assertEqual((gefunden[0]["path"], gefunden[0]["name"], gefunden[0]["color"], gefunden[0]["writable"]), ("2027_a", "2027 A", "#aa3377", True))
        self.assertEqual(gefunden[0]["rasters"], {"Termin:": 2, "Schw:": 2})   # zwei Abschnitte zu je vier Wochen
        self.assertEqual(len(aufrufe), 2)

class Mailvorlagen(unittest.TestCase):
    """J114: alle Mails von John als änderbare Vorlagen unter /johm/admin; KI-Hinweis und Datenschutz bleiben fest."""

    def setUp(self):
        import admin
        import wording
        self.admin, self.W = admin, wording
        self.ordner = Path(tempfile.mkdtemp(prefix="johm-vorlagen-"))
        self.alt = os.environ.get("STATE_DIRECTORY")
        os.environ["STATE_DIRECTORY"] = str(self.ordner)
        self.basis = dict(CFG)
        self.addCleanup(lambda: wording.sync({}))

    def tearDown(self):
        if self.alt is None:
            os.environ.pop("STATE_DIRECTORY", None)
        else:
            os.environ["STATE_DIRECTORY"] = self.alt

    def werte(self, **neu):
        werte = {k: json.loads(json.dumps(self.basis[k])) for k in self.admin.EDITABLE if k in self.basis}
        werte.update(neu)
        return werte

    def test_jeder_text_genau_einmal_eingeordnet(self):
        W = self.W
        editierbar = {k for k in W.EDITABLE_TEXTS if not k.startswith("draft_")}
        self.assertEqual(editierbar | set(W.FIXED) | set(W.TECHNICAL), set(W.DEFAULT))
        self.assertFalse(editierbar & set(W.FIXED) or editierbar & set(W.TECHNICAL) or set(W.FIXED) & set(W.TECHNICAL))
        self.assertEqual({k[6:] for k in W.EDITABLE_TEXTS if k.startswith("draft_")}, set(W.DRAFT_DEFAULT))
        self.assertEqual(len(W.EDITABLE_TEXTS), len(set(W.EDITABLE_TEXTS)))
        for key in W.EDITABLE_TEXTS:
            self.assertTrue(W.check_texts({key: W.default_text(key)}), key)
            W.default_text(key).format(**W.SAMPLE)                                      # Vorschau kennt jeden Platzhalter

    def test_katalog_fuer_die_seite(self):
        k = self.W.catalog()
        self.assertEqual(k["fixed"], [self.W.DEFAULT[x] for x in ("ai_note", "ai_local", "ai_basis", "ai_privacy")])
        eintrag = [i for g in k["groups"] for i in g["items"] if i["key"] == "booked"][0]
        self.assertEqual(eintrag["fields"], ["clinic", "name", "when"])
        self.assertNotIn("ai_note", [i["key"] for g in k["groups"] for i in g["items"]])

    def test_pruefung_der_vorlagen(self):
        W = self.W
        for werte, meldung in (({"ai_note": "Kein KI-Hinweis."}, "nicht änderbar"),
                               ({"f_phone": "Tel"}, "nicht änderbar"),
                               ({"booked": "Termin am {when}."}, "Platzhalter fehlt"),
                               ({"booked": "{name} am {when} ({clinic}) um {uhrzeit}."}, "unbekannter Platzhalter"),
                               ({"one": "Bitte {wählen."}, "geschweifte Klammern"),
                               ({"one": "  "}, "Text fehlt"),
                               ({"ok_subject": "Zusage\nzweite Zeile"}, "einer Zeile"),
                               ({"one": "x" * 1501}, "1500 Zeichen")):
            with self.assertRaisesRegex(ValueError, meldung):
                W.check_texts(werte)
        self.assertTrue(W.check_texts({"booked": "Ihr Termin für {name}: {when}, {clinic}.\nBis bald."}))

    def test_speichern_und_wirken(self):
        A, W = self.admin, self.W
        rev, geaendert = A.save(self.basis, self.werte(mail_texts={"one": "Bitte suchen Sie sich einen Termin aus.",
                                                                    "draft_offer": "Wir können Ihnen anbieten:",
                                                                    "bye": W.DEFAULT["bye"]}), 0, "admin@example.org")
        self.assertIn("mail_texts", geaendert)
        gespeichert = json.loads((self.ordner / "johm-einstellungen.json").read_text())["settings"]["mail_texts"]
        self.assertEqual(gespeichert, {"one": "Bitte suchen Sie sich einen Termin aus.", "draft_offer": "Wir können Ihnen anbieten:"})  # Standard fällt weg
        W.refresh()
        self.assertEqual(W.DE["one"], "Bitte suchen Sie sich einen Termin aus.")
        self.assertEqual(W.draft_phrases("de")["offer"], "Wir können Ihnen anbieten:")
        self.assertEqual(W.DEFAULT["one"], "Bitte wählen Sie einen dieser Termine aus.")       # Standard bleibt im Code
        self.assertEqual(W.DE["ai_note"], W.DEFAULT["ai_note"])
        A.save(self.basis, self.werte(), 1, "admin@example.org")                              # zurück auf Standard
        W.refresh()
        self.assertEqual((W.DE["one"], W.draft_phrases("de")["offer"]), (W.DEFAULT["one"], W.DRAFT_DEFAULT["offer"]))

    def test_ungueltiges_wird_nicht_gespeichert_und_nicht_verwendet(self):
        with self.assertRaisesRegex(ValueError, "Platzhalter fehlt"):
            self.admin.save(self.basis, self.werte(mail_texts={"until": "Wir halten die Termine frei."}), 0, "a")
        self.assertFalse((self.ordner / "johm-einstellungen.json").exists())
        self.W.sync({"until": "ohne Frist", "one": "Bitte einen wählen."})                  # kaputte Datei: nur Gültiges
        self.assertEqual((self.W.DE["until"], self.W.DE["one"]), (self.W.DEFAULT["until"], "Bitte einen wählen."))

    def test_geaenderter_gruss_bleibt_deutsch(self):
        # Eine Bestätigung aus einem Angebot von vor der Änderung trägt den alten Gruß; sie bleibt deutsch.
        W = self.W
        W.sync({"bye": "Herzliche Grüße\nIhr Praxisteam"})
        alt = {k: W.DEFAULT[k] for k in ("bye",)}
        self.assertTrue(W.polite(alt, "Text").startswith(W.DEFAULT["mail_hello"]))

class VisitPlanQuelle(unittest.TestCase):
    """J119: VisitPlan als zusätzliche Quelle, ein Terminkalender je Behandler und Jahr; nur erfundene Daten."""

    PLAN = {"version": 1, "rev": 7,
            "settings": {"closedDays": [{"date": "2027-05-07", "label": "Brückentag"}]},
            "types": [{"id": "t1", "code": "KV:", "name": "Gyn-Termin", "duration": 15}, {"id": "t2", "code": "sKV:", "name": "Gyn-Termin_X", "duration": 15}],
            "practitioners": [{"id": "p1", "name": "Dr. Erika Beispiel", "calendarMode": "yearly", "calendars": {"2027": "anna/visitplan-p1-2027"}, "types": ["t1"]},
                              {"id": "p2", "name": "Dr. Max Neu", "calendarMode": "fixed", "calendar": "max/sprechzeiten", "calendars": {}, "types": ["t1", "t2"]}],
            "vacations": [{"practitionerId": "", "from": "2027-08-02", "to": "2027-08-03", "allDay": True},
                          {"practitionerId": "p1", "from": "2027-09-01", "to": "2027-09-01", "allDay": True}]}

    def setUp(self):
        import admin
        self.A, self.admin = A, admin
        self.cfg = json.loads(json.dumps(CFG))
        self.cfg["calendars"] = [{"path": "termine_a", "label": "A", "year": 2026}, {"path": "termine_b", "label": "B"},
                                 {"path": "visitplan-p1-2027_shared_by_anna", "label": "EB", "year": 2027},
                                 {"path": "sprechzeiten_shared_by_max", "label": "MN"},
                                 {"path": "personal", "label": "Sperrhinweise", "blocks_only": True}]

    def test_zusammenfuehren_behandler_kalender_sperrtage(self):
        cfg = dict(self.cfg, visitplan_links={"p1": "Dr. Beispiel"})
        neu = self.A.merge_visitplan(cfg, self.PLAN)
        self.assertEqual(neu["calendar_owner"], {"EB": "Dr. Beispiel", "MN": "Dr. Max Neu"})
        beispiel = [d for d in neu["doctors"] if d["name"] == "Dr. Beispiel"][0]
        self.assertEqual(beispiel["calendars"], ["A", "EB"])                                   # verknüpft: alt und neu zusammen
        self.assertIn({"name": "Dr. Max Neu", "rasters": [], "calendars": ["MN"]}, neu["doctors"])  # ohne Verknüpfung: eigener Behandler
        self.assertTrue({"2027-05-07", "2027-08-02", "2027-08-03"} <= set(neu["extra_holidays"]))
        self.assertNotIn("2027-09-01", neu["extra_holidays"])                                   # Abwesenheit eines Behandlers sperrt nicht die Praxis
        self.assertNotIn("calendar_owner", self.cfg)                                            # Einstellungen bleiben unverändert
        # 0.10.99 (ändert J119): ein Raster, das in /admin genau einer Ärztin gehört, entscheidet auch im VisitPlan-Kalender
        # einer anderen (Befund 2026-12-07: „sKV:“-Plätze von Dr. S erschienen als Plätze von Dr. F). Ein Raster ohne
        # Zuordnung oder mit mehreren: der Kalender entscheidet.
        self.assertEqual(self.A.doctor_of(neu, "stermin:", "EB"), "Dr. Muster")
        self.assertEqual(self.A.doctor_of(neu, "kv:", "EB"), "Dr. Beispiel")
        geteilt = dict(neu, doctors=neu["doctors"] + [{"name": "Dr. Zweit", "rasters": ["sTermin:"], "calendars": []}])
        self.assertEqual(self.A.doctor_of(geteilt, "stermin:", "EB"), "Dr. Beispiel")
        self.assertEqual(self.A.doctor_of(neu, "stermin:", "B"), "Dr. Muster")

    def test_ein_terminkalender_je_behandler_und_jahr(self):
        H = self.admin.highlander
        cfg = self.A.merge_visitplan(dict(self.cfg, visitplan_links={"p1": "Dr. Beispiel"}), self.PLAN)
        self.assertTrue(H(cfg))                                                                  # A 2026 und EB 2027: verschiedene Jahre
        alt = dict(cfg, calendars=cfg["calendars"] + [{"path": "alt_2027", "label": "A", "year": 2027}])
        with self.assertRaisesRegex(ValueError, "Dr. Beispiel: zwei Terminkalender für 2027 – visitplan-p1-2027_shared_by_anna und alt_2027"):
            H(alt)
        ohne_jahr = dict(cfg, calendars=cfg["calendars"] + [{"path": "alt", "label": "A"}])
        with self.assertRaisesRegex(ValueError, "Es kann nur einen geben"):
            H(ohne_jahr)                                                                         # „alle“ überschneidet jedes Jahr
        sperre = dict(cfg, calendars=cfg["calendars"] + [{"path": "alt_2027", "label": "A", "year": 2027, "blocks_only": True}])
        self.assertTrue(H(sperre))                                                               # Sperrhinweise zählen nicht
        fremd = json.loads(json.dumps(cfg))
        fremd["doctors"][1]["calendars"].append("EB")
        with self.assertRaisesRegex(ValueError, "Kürzel EB gehört zu einem VisitPlan-Kalender"):
            H(fremd)

    def test_speichern_prueft_mit_visitplan(self):
        ordner = Path(tempfile.mkdtemp(prefix="johm-vp-"))
        alt = os.environ.get("STATE_DIRECTORY")
        os.environ["STATE_DIRECTORY"] = str(ordner)
        self.addCleanup(lambda: os.environ.__setitem__("STATE_DIRECTORY", alt) if alt else os.environ.pop("STATE_DIRECTORY", None))
        werte = {k: json.loads(json.dumps(self.cfg[k])) for k in self.admin.EDITABLE if k in self.cfg}
        werte["calendars"].append({"path": "alt_2027", "label": "A", "year": 2027})
        werte["visitplan_links"] = {"p1": "Dr. Beispiel"}
        ohne = self.admin.save(CFG, werte, 0, "a")                                                # ohne Planungsdaten kein Besitzer bekannt
        self.assertEqual(ohne[0], 1)
        with self.assertRaisesRegex(ValueError, "Es kann nur einen geben"):
            self.admin.save(CFG, werte, 1, "a", lambda c: self.A.merge_visitplan(c, self.PLAN))

    def test_installationspruefung_vergleicht_wie_admin(self):
        # 0.10.91: „AKUT:“ aus VisitPlan gegen das Raster „akut:“ hielt johm-kalender-install.sh --check an.
        import probe
        cfg = {"free_titles": ["akut:", "Termin: "], "appointment_types": {"akut": {"label": "Akut", "free_titles": ["AKUT:", "termin:"]}}}
        self.assertTrue(probe.titles_ok(cfg))
        self.assertTrue(self.admin.validate(dict(CFG, free_titles=["Termin:", "sTermin:", "akut:"],
                                                 appointment_types={"vorsorge": {"label": "Vorsorge", "free_titles": ["Termin:", "STERMIN:"]},
                                                                    "akut": {"label": "Akut", "free_titles": ["AKUT:"], "urgent": True}})))
        self.assertFalse(probe.titles_ok(dict(cfg, appointment_types={"akut": {"label": "Akut", "free_titles": ["Notfall:"]}})))
        self.assertFalse(probe.titles_ok(dict(cfg, appointment_types={"akut": {"label": "", "free_titles": ["akut:"]}})))

    def test_pruefung_der_neuen_felder(self):
        V = self.admin.validate
        cfg = self.A.merge_visitplan(self.cfg, self.PLAN)
        self.assertTrue(V(dict(cfg, visitplan_links={"p1": "Dr. Beispiel"}, visitplan_ignored=["MITP"], visitplan_source=False)))
        for falsch, meldung in (({"visitplan_links": {"p1": "Dr. Niemand"}}, "kein Behandler"),
                                ({"visitplan_links": {"p 1": ""}}, "ungültig"),
                                ({"visitplan_ignored": ["zu lang für ein Kürzel"]}, "ungültig"),
                                ({"visitplan_source": "ja"}, "an oder aus")):
            with self.assertRaisesRegex(ValueError, meldung):
                V(dict(cfg, **falsch))
        lang = json.loads(json.dumps(cfg))
        lang["doctors"][0]["kartei"] = "x" * 81
        with self.assertRaisesRegex(ValueError, "Name in der Kartei"):
            V(lang)

    def test_einstellungen_nehmen_die_zuletzt_gelesenen_planungsdaten(self):
        import nachruecker
        alt = dict(nachruecker.LAST)
        self.addCleanup(lambda: nachruecker.LAST.update(alt))
        nachruecker.LAST.update(data=None, at=0.0)
        self.assertNotIn("calendar_owner", self.A.settings())
        nachruecker.LAST.update(data=self.PLAN, at=time.monotonic())
        self.assertIn("2027-05-07", self.A.settings()["extra_holidays"])
        nachruecker.LAST.update(at=time.monotonic() - 7200)                                      # zu alt: nicht verwenden
        self.assertNotIn("2027-05-07", self.A.settings()["extra_holidays"])

    def test_pruefbericht_zaehlt_je_kalender(self):
        import caldav_slots
        class Dav:
            def __init__(self, cfg, password):
                self.calendars = {e["path"]: e for e in cfg["calendars"]}
            def request(self, *a, **k):
                return (b'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:response><d:propstat><d:prop>'
                        b'<d:resourcetype><c:calendar/></d:resourcetype><d:current-user-privilege-set><d:privilege><d:write/></d:privilege>'
                        b'</d:current-user-privilege-set></d:prop></d:propstat></d:response></d:multistatus>', {})
            def collection(self, key):
                return key
            def scan(self, a, b):
                return [{"cal": "termine_a", "label": "A", "title": "termin:"}] * 3 + [{"cal": "alt_2027", "label": "A", "title": "termin:"}]
        alt = caldav_slots.DAV
        caldav_slots.DAV = Dav
        self.addCleanup(lambda: setattr(caldav_slots, "DAV", alt))
        cfg = dict(CFG, calendars=[{"path": "termine_a", "label": "A", "year": 2026}, {"path": "alt_2027", "label": "A", "year": 2027},
                                   {"path": "termine_b", "label": "B"}])
        zeilen = self.admin.check(cfg, "x")
        self.assertIn("A (termine_a): 3 freie Plätze in 14 Tagen", zeilen)
        self.assertIn("A (alt_2027): 1 freie Plätze in 14 Tagen", zeilen)


class Absagen(unittest.TestCase):
    """Absage per freier Mail (J41), Absage mit neuem Wunsch (J37), Fachgebiet (J42). Nur erfundene Mails."""

    def setUp(self):
        self.zeilen, self.freigaben, self.plaetze, self.merkmale, self.wuensche = [], [], [], [], []
        # setUp läuft in einem Test auch mehrfach; gemerkt wird nur der ursprüngliche Stand.
        if not hasattr(self, "alt"):
            self.alt_dt = A.dt
            self.alt = {name: getattr(A, name) for name in ("client", "wishes", "reading", "time", "ack", "offered_before")}
        A.dt = types.SimpleNamespace(datetime=FesteZeit, timedelta=dt.timedelta, date=dt.date, time=dt.time)
        test = self

        def freigeben(verweis, note="", freed=False, who=""):
            test.freigaben.append((verweis["title"], note))
            test.markiert = freed
            return True
        self.vermerkt = []
        self.dav = types.SimpleNamespace(
            zone=ZONE, cfg=CFG, free_entry=freigeben, mark_late=lambda verweis, zeile: test.vermerkt.append((verweis["title"], zeile)) or True,
            agenda=lambda a, b: [dict(z) for z in self.zeilen if a <= z["start"] < b],
            scan=lambda a, b: sorted((dict(p) for p in self.plaetze if a <= p["start"] < b), key=lambda p: p["start"]))
        A.client = lambda: self.dav
        A.wishes = lambda *args: [json.loads(json.dumps(w)) for w in self.wuensche]
        A.reading = types.SimpleNamespace(analyse=lambda ctx: {
            "pregnancy": "none", "translation": "", "lang": "de", "appointment": "cancel", "hits": self.merkmale})
        A.time = types.SimpleNamespace(time=JETZT.timestamp, monotonic=time.monotonic)
        A.offered_before = lambda ctx: set()
        with contextlib.closing(A.journal()) as db, db:
            for tabelle in ("cancel_mail", "notice", "inbox_seen", "offer", "receipt", "cancel_ack", "late_mark", "cancel_confirm"):
                db.execute("DELETE FROM " + tabelle)

    def tearDown(self):
        A.dt = self.alt_dt
        for name, wert in self.alt.items():
            setattr(A, name, wert)

    def eintrag(self, titel, *teile, nr=None, email=""):
        start = stempel(*teile)
        self.zeilen.append(dict(start=start, end=start + 900, title=titel, calendar="A", raster=True, free=titel.endswith(":"),
                                path="termine_a", href=f"/{nr or len(self.zeilen)}.ics", email=email))

    def verspaetung(self):
        return dict(A.blank_wish("Absenderin"), kind="manuell", action="verspaetet", more=True, said={"day": 0, "month": 0, "from": "", "to": ""})

    STAU = "Hello,\nI have an appointment today at 1:15 PM, but I'm stuck in traffic. Is it okay if I arrive a little late?\nBest,"

    def test_verspaetung_wird_markiert_nie_abgesagt(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 13, 15)
        self.eintrag("Termin: Max Muster", 2026, 11, 27, 13, 15)
        self.wuensche = [self.verspaetung()]
        ergebnis, _ = self.suche(self.STAU)
        wunsch = ergebnis["wishes"][0]
        self.assertEqual((wunsch["late"]["state"], wunsch["late"]["when"], wunsch["options"], wunsch["label"]), ("verspaetung", "27.11.2026 13:15", [], "Verspätung"))
        self.assertEqual((self.freigaben, self.vermerkt), ([], [("Termin: Erika Beispiel", "Verspätung gemeldet per Mail um 09:00 – Termin bleibt")]))
        self.assertTrue(self.hinweise()[-1].startswith("VERSPÄTUNG: Termin heute 13:15"))
        self.assertNotIn("Erika", " ".join(self.hinweise()))
        self.assertEqual(A.mail_status("7-1"), "John: Verspätung gemeldet – Termin 27.11.2026 13:15 markiert, nicht abgesagt · bitte antworten")
        self.assertFalse(wunsch["waitlist"]["offer"])
        self.suche(self.STAU)
        self.assertEqual(len(self.vermerkt), 1)                                # nur einmal
        with contextlib.closing(A.journal()) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM cancel_ack").fetchone())   # keine Mail an die Patientin

    def test_verspaetung_ohne_sicheren_treffer_mit_knopf(self):
        self.eintrag("Termin: Frau Beispiel", 2026, 11, 27, 13, 15)
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 6, 30)            # mehr als zwei Stunden vorbei: nie markiert
        self.wuensche = [self.verspaetung()]
        ergebnis, ctx = self.suche(self.STAU)
        spaet = ergebnis["wishes"][0]["late"]
        self.assertEqual((spaet["state"], len(spaet["options"]), self.vermerkt), ("offen", 1, []))
        self.assertEqual(A.mark_late_choice(ctx, 0, spaet["options"][0]["id"]), {"state": "verspaetung", "when": "27.11.2026 13:15"})
        self.assertEqual((self.vermerkt[0][0], self.freigaben), ("Termin: Frau Beispiel", []))

    def test_verspaetung_ist_keine_absage(self):
        heute = JETZT
        absage = dict(self.absage(27, 11, "13:15"), windows=[], exceptions={}, extras=[], waitlist_quote="")
        self.assertEqual([w["action"] for w in A.late_guard([absage], self.STAU, heute)], ["verspaetet"])
        self.assertEqual([w["action"] for w in A.late_guard([], "Ich stehe im Stau und komme etwa 20 Minuten später.", heute)], ["verspaetet"])
        # Ausdrückliche Absage oder Verlegung: dann gelten J41 und J9.
        self.assertEqual([w["action"] for w in A.late_guard([absage], "Ich stehe im Stau und sage den Termin ab.", heute)], ["absagen"])
        self.assertEqual(A.late_guard([], "Ich komme später, können wir den Termin verschieben?", heute), [])
        self.assertEqual(A.late_guard([], "Ich hätte gern einen Termin, gern auch später im Monat.", heute), [])
        self.assertEqual(A.times_in_text("today at 1:15 PM"), {"13:15"})
        self.assertEqual(A.times_in_text("um 9 am Montag"), set())
        self.assertEqual(A.cancel_when(self.verspaetung(), self.STAU, heute.date()), ("2026-11-27", "13:15"))
        # Das Modell liest „absagen“: der Code macht eine Verspätung daraus.
        alt = A.wishes
        MODEL["reply"] = {"termine": [{"person": "Absenderin", "art": "allgemein", "aktion": "absagen", "jahr": 0, "schwanger": "nein"}], "weitere_anliegen": True, "nachruecken": ""}
        try:
            self.assertEqual([w["action"] for w in A.read_wishes(self.STAU, heute, CFG, True)], ["verspaetet"])
        finally:
            A.wishes = alt

    def absage(self, tag=0, monat=0, von="", person="Absenderin"):
        return dict(A.blank_wish(person), kind="manuell", action="absagen", more=False,
                    said={"day": tag, "month": monat, "from": von, "to": ""})

    def suche(self, text, quelle="7-1", absender="Erika Beispiel <e@example.org>"):
        ctx = {"subject": "Termin", "original": text, "sender": absender, "to": absender, "source": quelle}
        return A.search(ctx, 60), ctx

    def hinweise(self):
        with contextlib.closing(A.journal()) as db:
            return [zeile["text"] for zeile in db.execute("SELECT text FROM notice")]

    def test_tag_und_uhrzeit_nur_wie_in_der_mail(self):
        heute = JETZT.date()
        w = self.absage(27, 11, "14:20")
        self.assertEqual(A.cancel_when(w, "Den Termin heute um 14:20 Uhr kann ich nicht wahrnehmen, bitte absagen.", heute), ("2026-11-27", "14:20"))
        # Das Modell nennt einen Tag, der nicht in der Mail steht: es gilt, was die Mail sagt.
        self.assertEqual(A.cancel_when(dict(w, old_date="2026-12-03"), "Heute sage ich leider ab.", heute), ("2026-11-27", ""))
        self.assertEqual(A.cancel_when(self.absage(), "Für den 02.12.um 11 uhr sage ich ab.", heute), ("2026-12-02", "11:00"))
        self.assertEqual(A.cancel_when(self.absage(), "Guten Morgen, mein Termin um 10:40h entfällt, ich sage ab.", heute), ("", "10:40"))
        self.assertEqual(A.times_in_text("Brief vom 12.11. und 9.30 Uhr"), {"09:30"})
        # J55: Nennt der eigene Text keinen Tag, zählt der eine Termin aus dem zitierten Verlauf, auch wenn er schon vorbei ist.
        self.assertEqual(A.cancel_when(self.absage(), "Ich sage ab.\n> Ihr Termin am 03.12. um 10:00", heute), ("2026-12-03", "10:00"))
        self.assertEqual(A.cancel_when(self.absage(), "Ich muss leider absagen.\n\n>>> Wir können Ihnen einen Termin am Montag, den 30.11.2026 um 11.00 Uhr anbieten.", heute), ("2026-11-30", "11:00"))
        self.assertEqual(A.cancel_when(self.absage(), "Ich sage ab.\n> Termine: 03.12. um 10:00 oder 04.12. um 11:00", heute), ("", ""))   # zwei: unklar
        self.assertEqual(A.cancel_when(self.absage(), "Ich sage den Termin am 05.12. ab.\n> Ihr Termin am 03.12. um 10:00", heute), ("2026-12-05", ""))

    def test_ohne_tag_nur_nachname_ohne_knopf(self):
        # J55: Ohne Tag in der Mail sucht John sechs Monate; Einträge, in denen nur ein Teil des Namens steht, sind oft andere Patientinnen.
        self.eintrag("Termin: Frau Beispiel", 2026, 12, 17, 8, 30)
        self.eintrag("Termin: Paul Beispiel", 2027, 1, 13, 8, 0)
        self.wuensche = [self.absage()]
        ergebnis, ctx = self.suche("Guten Morgen, ich muss den Termin leider absagen, ich bin erkältet.")
        absage = ergebnis["wishes"][0]["cancel"]
        self.assertEqual([o["weak"] for o in absage["options"]], [True, True])
        with self.assertRaisesRegex(ValueError, "nur ein Teil des Namens"):
            A.release_cancel(ctx, 0, absage["options"][0]["id"])
        self.assertEqual(self.freigaben, [])

    def test_sicherer_treffer_wird_sofort_freigegeben(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20, email="e@example.org")
        self.eintrag("Termin: Max Muster", 2026, 11, 27, 14, 20)
        self.eintrag("Termin:", 2026, 11, 27, 16, 0)
        self.wuensche = [self.absage(27, 11, "14:20")]
        ergebnis, _ = self.suche("Hallo,\nden Termin heute um 14:20 Uhr sage ich ab, es geht nicht.\nGruß")
        wunsch = ergebnis["wishes"][0]
        self.assertEqual((wunsch["cancel"]["state"], wunsch["cancel"]["when"], wunsch["options"]), ("freigegeben", "27.11.2026 14:20", []))
        # J45: Wer abgesagt hat, steht im Kalender, bis der Platz wieder belegt ist; der Name kommt aus dem Eintrag.
        self.assertEqual(self.freigaben, [("Termin: Erika Beispiel", "Abgesagt per Mail am 27.11.2026 09:00 von Erika Beispiel")])
        self.assertTrue(self.markiert)
        self.assertTrue(self.hinweise()[0].startswith("HEUTE frei: Absage per Mail: Termin am 27.11.2026 14:20"))
        self.assertNotIn("Erika", " ".join(self.hinweise()))
        self.suche("Hallo,\nden Termin heute um 14:20 Uhr sage ich ab, es geht nicht.")
        self.assertEqual(len(self.freigaben), 1)                        # nur einmal
        # J59: auch beim Öffnen freigegeben ⇒ Bestätigung kommt in die Warteschlange und geht im Hintergrund hinaus.
        with contextlib.closing(A.journal()) as db:
            self.assertEqual(tuple(db.execute("SELECT address, state FROM cancel_ack").fetchone()), ("e@example.org", "pending"))

    # --- J65: Terminauskunft

    def auskunft(self):
        return dict(A.blank_wish("Absenderin"), kind="manuell", action="auskunft", more=True, windows=[], exceptions={}, extras=[], waitlist_quote="")

    FRAGE = "Hallo, wann ist mein nächster Kontrolltermin? Ich hatte mir den 10.12. um 9:45 Uhr aufgeschrieben oder war es der 17.12.?"

    def test_terminauskunft_zeigt_gebuchte_termine_und_sucht_keine_plaetze(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 12, 10, 9, 45)
        self.eintrag("Termin: Frau Beispiel", 2026, 12, 17, 9, 45)
        self.eintrag("Termin: Max Muster", 2026, 12, 10, 10, 0)
        self.eintrag("Termin:", 2026, 12, 10, 11, 0)
        self.plaetze = [platz("termin:", 2026, 12, 10, 11, 0)]
        self.wuensche = [self.auskunft()]
        ergebnis, ctx = self.suche(self.FRAGE)
        w = ergebnis["wishes"][0]
        self.assertEqual((w["label"], w["options"], w["waitlist"]["offer"], w["double"]), ("Terminauskunft", [], False, False))
        look = w["lookup"]
        self.assertEqual([(o["label"].split(" · ")[0], o["weak"]) for o in look["options"]], [("Do 10.12.2026 09:45", False), ("Do 17.12.2026 09:45", True)])
        self.assertEqual(look["pick"], look["options"][0]["id"])
        # Eindeutiger Treffer: die Antwort ist vorformuliert, für jeden Treffer, den die MFA wählen kann.
        self.assertEqual(look["drafts"][look["pick"]], "Guten Tag Erika Beispiel,\n\nIhr nächster Termin bei uns ist am Donnerstag, 10.12.2026, 09:45 Uhr (Dr. Beispiel).\n\nFreundliche Grüße\nIhr Praxisteam")
        self.assertNotIn("Max Muster", json.dumps(look))
        regel = A.reply_rule(ctx, 60)
        self.assertIn("Nenne genau diesen Termin und keinen anderen: Donnerstag, 10.12.2026, 09:45 Uhr", regel)
        self.assertNotIn("17.12.", regel)
        # Die MFA wählt den anderen oder keinen.
        self.assertIn("Donnerstag, 17.12.2026", A.reply_rule(ctx, 60, None, {"0": look["options"][1]["id"]}))
        self.assertIn("[VON DER MFA ZU ERGÄNZEN]", A.reply_rule(ctx, 60, None, {"0": ""}))
        self.assertEqual(self.freigaben, [])
        self.assertIn("gebuchte Termine laut Nextcloud", A.availability_answer(ctx, 60))

    ZUSAGE = "Vielen Dank für die schnelle Rückmeldung, ich bestätige den neuen Termin am\n10.12. um 9:45 Uhr gern.\n\nMit freundlichen Grüßen\n\nErika Beispiel\n\n> Wir können Ihnen einen Termin am 10.12.2026 um 9.45 Uhr anbieten."

    def zusage(self):
        return dict(self.auskunft(), confirms=True, asked_kind="termin", more=False, signed="Erika Beispiel")

    def test_zusage_auf_angebot_von_hand_termin_steht_im_kalender(self):
        # J84: Der zugesagte Termin steht unter ihrem Namen im Kalender: anzeigen, kurz bestätigen, nichts suchen oder buchen.
        self.eintrag("Vorsorge: Beispiel, Erika", 2026, 12, 10, 9, 45)
        self.eintrag("Vorsorge: Max Muster", 2026, 12, 10, 10, 0)
        self.plaetze = [platz("termin:", 2026, 12, 10, 11, 0)]
        self.wuensche = [self.zusage()]
        ergebnis, ctx = self.suche(self.ZUSAGE, absender="e@example.org")
        w = ergebnis["wishes"][0]
        self.assertEqual((w["label"], w["options"]), ("Zusage", []))
        look = w["lookup"]
        self.assertEqual([o["label"].split(" · ")[0] for o in look["options"]], ["Do 10.12.2026 09:45"])
        self.assertEqual(look["pick"], look["options"][0]["id"])
        self.assertIn("gern bestätigen wir Ihnen Ihren Termin am Donnerstag, 10.12.2026, 09:45 Uhr", look["drafts"][look["pick"]])
        self.assertIn("bestätigt den angebotenen Termin. Bestätige kurz genau diesen Termin", A.reply_rule(ctx, 60))
        self.assertIn("Termin steht im Kalender", A.availability_answer(ctx, 60))
        self.assertEqual(self.freigaben, [])

    def test_zusage_ohne_eintrag_sucht_um_die_zugesagte_zeit(self):
        # J84: Nicht unter ihrem Namen im Kalender: die zugesagte Zeit wird wie ein Wunsch gesucht, ein freier Platz dort zuerst.
        self.eintrag("Vorsorge: Max Muster", 2026, 12, 10, 10, 0)
        self.plaetze = [platz("termin:", 2026, 12, 11, 8, 0), platz("termin:", 2026, 12, 10, 9, 45)]
        self.wuensche = [self.zusage()]
        ergebnis, _ = self.suche(self.ZUSAGE, absender="e@example.org")
        w = ergebnis["wishes"][0]
        self.assertEqual(w["action"], "neu")
        self.assertTrue(w["options"][0]["label"].startswith("Do 10.12.2026 09:45"))
        self.assertIn("Zusage", w["hint"])

    def test_zusage_ohne_namen_zeigt_den_einen_termin_zur_zeit(self):
        # J84: Kein Name, aber genau ein belegter Termin zur zugesagten Zeit: gezeigt, nicht vorgewählt.
        self.eintrag("Vorsorge: Muster, Erika", 2026, 12, 10, 9, 45)
        self.plaetze = []
        self.wuensche = [dict(self.zusage(), signed="")]
        ergebnis, _ = self.suche(self.ZUSAGE.replace("Erika Beispiel", ""), absender="x@example.org")
        look = ergebnis["wishes"][0]["lookup"]
        self.assertEqual(([o["weak"] for o in look["options"]], look["pick"]), ([True], ""))
        self.assertTrue(A.CONFIRM_WORDS.search("ich bestätige den Termin") and A.CONFIRM_WORDS.search("Der Termin passt mir gut"))
        self.assertFalse(A.CONFIRM_WORDS.search("Ich hätte gern einen Termin"))

    def test_terminauskunft_im_chat_statt_freier_plaetze(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 12, 10, 9, 45)
        self.plaetze = [platz("termin:", 2026, 12, 10, 8, 45)]
        self.wuensche = [dict(A.blank_wish("Absenderin"), kind="vorsorge")]                  # die Mail las John als neuen Wunsch
        ctx = {"subject": "Termin", "original": "Wann ist mein Termin?", "sender": "Erika Beispiel <e@example.org>", "to": "Erika Beispiel <e@example.org>", "source": "7-3"}
        w = A.search(ctx, 60, {"lookup": True, "date_from": "2026-12-10", "date_to": "2026-12-10"})["wishes"]
        self.assertEqual([x["action"] for x in w], ["auskunft"])
        self.assertEqual((w[0]["options"], w[0]["lookup"]["options"][0]["label"].split(" · ")[0]), ([], "Do 10.12.2026 09:45"))
        self.assertEqual(A.clean_override({"lookup": True}, CFG)["lookup"], True)

    def test_chat_auskunft_nur_mit_hinweis_der_mfa(self):
        # J90: „finde alle termine“ ist eine Suche nach freien Plätzen, auch wenn das Modell Auskunft liest.
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            self.assertFalse(A.wants_lookup("auskunft", "finde alle termine"))
        self.assertIn("gesucht werden freie Plätze", aus.getvalue())
        for frage in ("wann hat sie ihren Termin?", "finde ihren Termin", "hat sie schon einen Termin?", "den gebuchten Termin bitte", "Terminauskunft"):
            self.assertTrue(A.wants_lookup("auskunft", frage), frage)
        self.assertFalse(A.wants_lookup("suche", "wann hat sie ihren Termin?"))

    def test_zeitraum_in_der_mail_ist_ein_zeitraum(self):
        # J90: „vom 04.01. bis zum 10.01.“ sind sieben Tage, nicht zwei.
        heute = dt.date(2026, 12, 2)
        text = "Ich habe in der Woche vom 04.01. bis zum 10.01. Urlaub."
        tage = A.ranges_in_text(text, heute)
        self.assertEqual((len(tage), tage[0][0], tage[0][-1], len(tage[0])), (1, dt.date(2027, 1, 4), dt.date(2027, 1, 10), 7))
        self.assertEqual(A.ranges_in_text("zwischen dem 28.12. und 3.1.", heute)[0][-1], dt.date(2027, 1, 3))
        self.assertEqual(A.ranges_in_text("am 10.12. um 9 Uhr", heute), [])
        self.eintrag("Termin: Erika Beispiel", 2027, 1, 6, 9, 45)
        self.plaetze = []
        self.wuensche = [self.auskunft()]
        ergebnis, _ = self.suche("Hallo, habe ich vom 04.01. bis zum 10.01. einen Termin bei Ihnen?")
        look = ergebnis["wishes"][0]["lookup"]
        self.assertEqual([o["label"].split(" · ")[0] for o in look["options"]], ["Mi 06.01.2027 09:45"])
        self.assertEqual(look["period"], "Zeitraum laut Mail: 04.01.2027–10.01.2027")

    def test_absage_eines_doppeltermins_gibt_beide_plaetze_frei(self):
        # J64: freie Absage, John findet den ersten Teil sicher; der zweite (aus dem Journal) geht mit, nur wenn er unverändert ist.
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20)
        teil = lambda t: {"cal": "termine_a", "href": "/x.ics", "start": t, "end": t + 900, "title": "termin:"}
        with contextlib.closing(A.journal()) as db, db:
            db.execute("INSERT INTO offer VALUES(?,?,?,?,?,?,?,?,?,?,?)", ("DDDDDDDDDD", "1-1", json.dumps(dict(teil(stempel(2026, 11, 27, 14, 20)), pair=teil(stempel(2026, 11, 27, 14, 35)))),
                                                                          "x", "Erika Beispiel", "e@example.org", "<m@example.org>", 0, 0, "booked", "fp"))
        zweiter = []
        self.dav.cancel_entry = lambda slot, name, **k: zweiter.append((slot["start"], name, bool(k.get("dry")))) or self.unveraendert
        self.unveraendert = True
        self.wuensche = [self.absage(27, 11, "14:20")]
        self.suche("Den Termin heute um 14:20 Uhr sage ich ab.")
        self.assertEqual(len(self.freigaben), 1)
        self.assertEqual(zweiter, [(stempel(2026, 11, 27, 14, 35), "Erika Beispiel", True), (stempel(2026, 11, 27, 14, 35), "Erika Beispiel", False)])
        # Zweiter Teil verändert: nichts freigegeben, die MFA entscheidet.
        self.setUp()
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20)
        with contextlib.closing(A.journal()) as db, db:
            db.execute("INSERT INTO offer VALUES(?,?,?,?,?,?,?,?,?,?,?)", ("DDDDDDDDDD", "1-1", json.dumps(dict(teil(stempel(2026, 11, 27, 14, 20)), pair=teil(stempel(2026, 11, 27, 14, 35)))),
                                                                          "x", "Erika Beispiel", "e@example.org", "<m@example.org>", 0, 0, "booked", "fp"))
        self.dav.cancel_entry = lambda slot, name, **k: False
        self.wuensche = [self.absage(27, 11, "14:20")]
        absage = self.suche("Den Termin heute um 14:20 Uhr sage ich ab.", quelle="7-9")[0]["wishes"][0]["cancel"]
        self.assertEqual((absage["state"], self.freigaben), ("gescheitert", []))
        with contextlib.closing(A.journal()) as db, db:
            db.execute("DELETE FROM offer")

    def test_ohne_uhrzeit_reicht_ein_einziger_termin_am_tag(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 11, 0)
        self.wuensche = [self.absage()]
        ergebnis, _ = self.suche("Der heutige Termin passt mir nicht mehr, ich sage ihn ab.")
        self.assertEqual(ergebnis["wishes"][0]["cancel"]["state"], "freigegeben")

    def test_nur_nachname_mehrere_treffer_oder_vorbehalt_nur_mit_knopf(self):
        self.eintrag("Termin: Frau Beispiel", 2026, 11, 27, 14, 20)
        self.wuensche = [self.absage(27, 11, "14:20")]
        ergebnis, ctx = self.suche("Den Termin heute um 14:20 Uhr kann ich nicht wahrnehmen, bitte absagen.")
        absage = ergebnis["wishes"][0]["cancel"]
        self.assertEqual((absage["state"], absage["pick"], len(absage["options"]), self.freigaben), ("offen", "", 1, []))
        # Die MFA drückt „Freigeben“: der Eintrag wird aus dem aktuellen Kalender genommen, nie aus dem Browser.
        with self.assertRaisesRegex(ValueError, "geändert"):
            A.release_cancel(ctx, 0, "gibt-es-nicht")
        self.assertEqual(A.release_cancel(ctx, 0, absage["options"][0]["id"]), {"state": "freigegeben", "when": "27.11.2026 14:20"})
        self.assertEqual(len(self.freigaben), 1)

        self.setUp()
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 10, 0)
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 0)
        self.wuensche = [self.absage()]
        absage = self.suche("Heute sage ich ab.", quelle="7-2")[0]["wishes"][0]["cancel"]
        self.assertEqual((absage["state"], len(absage["options"]), self.freigaben), ("offen", 2, []))

        self.setUp()
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20)
        self.wuensche = [self.absage(27, 11, "14:20")]
        absage = self.suche("Ich sage heute um 14:20 Uhr vielleicht ab.", quelle="7-3")[0]["wishes"][0]["cancel"]
        self.assertEqual((absage["state"], self.freigaben), ("offen", []))

    def test_vergangener_termin_wird_nicht_freigegeben(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 8, 0)
        self.wuensche = [self.absage(27, 11, "08:00")]
        absage = self.suche("Den Termin heute um 8:00 Uhr sage ich ab.")[0]["wishes"][0]["cancel"]
        self.assertEqual((absage["state"], self.freigaben), ("vorbei", []))

    def test_absage_mit_neuem_wunsch_anlass_aus_dem_bisherigen_termin(self):
        self.merkmale = [{"id": "urgent", "state": "reported", "label": "Dringend", "evidence": "Schnupfen"}]
        self.eintrag("sTermin: Erika Beispiel", 2026, 12, 2, 11, 0)
        self.plaetze = [platz("termin:", 2026, 12, 8, 9, 0), platz("stermin:", 2026, 12, 9, 9, 0), platz("akut:", 2026, 11, 30, 13, 0)]
        neu = dict(A.blank_wish("Absenderin"), kind="akut", more=False)
        self.wuensche = [self.absage(2, 12, "11:00"), neu]
        ergebnis, _ = self.suche("Am 02.12. um 11 Uhr schaffe ich es nicht, wegen Schnupfen sage ich ab. Bitte geben Sie mir einen anderen Termin.")
        absage, wunsch = ergebnis["wishes"]
        self.assertEqual((absage["cancel"]["state"], self.freigaben[0][0]), ("freigegeben", "sTermin: Erika Beispiel"))
        # Der Grund der Absage macht keinen Akuttermin; der Anlass kommt aus dem bisherigen Termin.
        self.assertEqual(wunsch["label"], "Vorsorge")
        self.assertIn("Anlass aus dem bisherigen Termin", wunsch["hint"])
        self.assertIn("Dringlichkeit", wunsch["hint"])
        self.assertEqual([o["time"] for o in wunsch["options"]], ["09:00", "09:00"])
        self.assertEqual(A.kind_of_old(CFG, "Akut:", "vorsorge"), "manuell")
        self.assertEqual(A.kind_of_old(CFG, "Schw:", "vorsorge"), "manuell")

    def test_regel_fuer_den_antwortentwurf(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20)
        self.wuensche = [self.absage(27, 11, "14:20")]
        regel = A.reply_rule({"subject": "Termin", "original": "Ich sage den Termin heute um 14:20 Uhr ab.", "sender": "Erika Beispiel <e@example.org>",
                              "to": "e@example.org", "source": "7-9"}, 60)
        self.assertIn("ist abgesagt und im Kalender freigegeben", regel)

    # --- Im Hintergrund, beim Eingang der Mail

    def eingang(self, text, absender="Erika Beispiel <erika@example.org>", anhang=False, betreff="Termin heute"):
        nachricht = EmailMessage(policy=policy.default)
        nachricht["From"], nachricht["To"], nachricht["Message-ID"], nachricht["Subject"] = absender, "praxis@example.org", "<frei@example.org>", betreff
        nachricht.set_content(text)
        if anhang:
            nachricht.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="befund.pdf")
        roh = nachricht.as_bytes()
        test = self
        self.ablage, self.bestaetigungen, self.marken = [], [], []

        class Postfach:
            normalise_times = True

            def select_folder(self, *args, **kw):
                return {b"UIDVALIDITY": 7}

            def search(self, kriterien):
                return [5]

            def fetch(self, uids, teile):
                return {5: {b"INTERNALDATE": JETZT - dt.timedelta(minutes=10), b"RFC822.SIZE": len(roh), b"BODY[]": roh}}

            def add_flags(self, uids, flags):
                test.marken.append(tuple(flags))

            def append(self, *args, **kw):
                pass

        @contextlib.contextmanager
        def postfach():
            yield Postfach(), {"sender": "praxis@example.org", "host": "mail.example.org", "username": "praxis@example.org"}, "Entwürfe"

        def bestaetigung(cfg, password, recipient, mid, lines, words, links=None):
            test.bestaetigungen.append((recipient, lines, words["subject"]))
            test.links = links
            return EmailMessage()
        A.ack = bestaetigung
        ausgang = sys.modules["outbound"]
        ausgang.move_original = lambda c, valid, uid, ziel: test.ablage.append((valid, uid, ziel))
        ausgang.done_folder = lambda c, entwuerfe: "Erledigt"
        A.wishes = self.alt["wishes"]
        A._wishes.clear()
        A._incoming["next"] = 0
        return postfach

    def modellantwort(self, weitere=False, **zeile):
        termin = {"person": "Absenderin", "art": "allgemein", "aktion": "absagen", "jahr": 0, "schwanger": "nein", "arzt": [], "wochentage": [],
                  "wochentage_fest": False, "tag": 27, "monat": 11, "datum_von": "", "datum_bis": "", "von": "14:20", "bis": "",
                  "zeit_sonstig": False, "alt_datum": "2026-11-27", "alt_uhrzeit": "14:20"}
        termin.update(zeile)
        MODEL.update(reply={"termine": [termin], "weitere_anliegen": weitere}, fail=False, calls=0)

    def hintergrund(self, postfach):
        with contextlib.closing(A.journal()) as db:
            A.cancel_incoming(db, postfach, int(JETZT.timestamp()))

    def test_absage_wird_beim_eingang_freigegeben_beantwortet_und_abgelegt(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20, email="erika@example.org")
        postfach = self.eingang("Hallo Praxisteam,\nmein Termin heute um 14:20 Uhr klappt nicht, ich sage ihn hiermit ab.\nGruß\nErika Beispiel")
        self.modellantwort()
        self.hintergrund(postfach)
        self.assertEqual(len(self.freigaben), 1)
        self.assertEqual(self.bestaetigungen, [("erika@example.org", ["Wir haben Ihren Termin am 27.11.2026 14:20 wie gewünscht abgesagt. Weitere Anliegen werden ggf. durch das Team der Praxis bearbeitet."], "Ihre Terminabsage")])
        self.assertEqual((self.ablage, self.marken), ([(7, 5, "Erledigt")], [(b"\\Seen", b"$Johm")]))
        A._incoming["next"] = 0
        self.hintergrund(postfach)                                       # jede Mail nur einmal
        self.assertEqual((MODEL["calls"], len(self.freigaben)), (1, 1))
        # Beim Öffnen sieht die MFA, was John getan hat.
        A.wishes = lambda *args: [self.absage(27, 11, "14:20")]
        absage = self.suche("den Termin heute um 14:20 Uhr sage ich ab, es geht nicht.", quelle="7-5")[0]["wishes"][0]["cancel"]
        self.assertEqual((absage["state"], len(self.freigaben)), ("freigegeben", 1))

    def test_verspaetung_beim_eingang_markiert_ohne_antwort_und_farbe_am_folgetag(self):
        # J63: auch englisch, das Modell liest „absagen“; markiert wird sofort, abgesagt, beantwortet und abgelegt wird nichts.
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 13, 15)
        postfach = self.eingang(self.STAU + "\nErika Beispiel")
        self.modellantwort(tag=27, monat=11, von="13:15", alt_uhrzeit="13:15")
        self.hintergrund(postfach)
        self.assertEqual((self.freigaben, self.bestaetigungen, self.ablage), ([], [], []))
        self.assertEqual(self.vermerkt, [("Termin: Erika Beispiel", "Verspätung gemeldet per Mail um 08:50 – Termin bleibt")])
        self.assertEqual(A.mail_status("7-5"), "John: Verspätung gemeldet – Termin 27.11.2026 13:15 markiert, nicht abgesagt · bitte antworten")
        zurueck = []
        self.dav.late_color_done = lambda verweis: zurueck.append(verweis["start"]) or True
        with contextlib.closing(A.journal()) as db:
            A.late_colours(db, int(JETZT.timestamp()))                   # am selben Tag bleibt die Farbe
            self.assertEqual(zurueck, [])
            A.late_colours(db, int(JETZT.timestamp()) + 86400)           # am Folgetag nicht mehr
            A.late_colours(db, int(JETZT.timestamp()) + 2 * 86400)
        self.assertEqual(zurueck, [stempel(2026, 11, 27, 13, 15)])

    def test_weiteres_anliegen_freigabe_ja_antwort_und_ablage_nein(self):
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20, email="erika@example.org")
        postfach = self.eingang("Bitte sagen Sie meinen Termin heute um 14:20 Uhr ab. Und wäre ein Überweisungsschein möglich?")
        self.modellantwort(weitere=True)
        self.hintergrund(postfach)
        # J59: Die Absage wird auch dann bestätigt (mit „Weitere Anliegen … Team der Praxis“); abgelegt wird nicht.
        self.assertEqual((len(self.freigaben), len(self.bestaetigungen), self.ablage), (1, 1, []))
        self.assertIn("Weitere Anliegen werden ggf. durch das Team der Praxis bearbeitet.", self.bestaetigungen[0][1][0])
        self.assertEqual(A.mail_status("7-5"), "John: Termin 27.11.2026 14:20 abgesagt und im Kalender freigegeben · Absage bestätigt · weitere Anliegen offen")

        self.setUp()
        # J76: von Hand eingetragen (keine Adresse im Termin): frei wie bisher, aber keine Bestätigung mit Termindaten.
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20)
        postfach = self.eingang("Bitte sagen Sie meinen Termin heute um 14:20 Uhr ab.", anhang=True)
        self.modellantwort()
        self.hintergrund(postfach)
        self.assertEqual((len(self.freigaben), len(self.bestaetigungen), self.ablage), (1, 0, []))
        self.assertTrue(any("keine Bestätigung an die Patientin (keine Adresse im Termin)" in h for h in self.hinweise()))

    def test_fremde_adresse_nur_mit_bestaetigungslink(self):
        # J76: Name passt, Absender ist nicht die Adresse im Termin: nichts frei, Link an die hinterlegte Adresse.
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20, email="erika@example.org")
        postfach = self.eingang("Hallo,\nich sage meinen Termin heute um 14:20 Uhr ab.\nErika Beispiel", absender="Erika Beispiel <fremd@example.org>")
        self.modellantwort()
        self.hintergrund(postfach)
        self.assertEqual((self.freigaben, self.bestaetigungen), ([], []))
        self.assertTrue(any("Bestätigungslink an die hinterlegte Adresse" in h for h in self.hinweise()))
        jetzt = int(JETZT.timestamp())
        with contextlib.closing(A.journal()) as db:
            zeile = db.execute("SELECT token, address, state FROM cancel_confirm").fetchone()
            self.assertEqual((zeile["address"], zeile["state"]), ("erika@example.org", "pending"))
            A.confirm_cancels(db, postfach, jetzt)
            self.assertEqual(self.bestaetigungen[0][0], "erika@example.org")                # nie an die fremde Adresse
            self.assertIn("nicht von dieser E-Mail-Adresse", self.bestaetigungen[0][1][0])
            self.assertIn("ABSAGE-OK%20" + zeile["token"], self.links[0][1][0][1])
            # Antwort mit dem Code, aber von der fremden Adresse: nichts.
            fremd = self.eingang("Absage", absender="fremd@example.org", betreff="Terminabsage bestätigen [ABSAGE-OK " + zeile["token"] + "]")
            A.confirm_cancels(db, fremd, jetzt)
            self.assertEqual(self.freigaben, [])
            # Von der hinterlegten Adresse: frei, Bestätigung nur an diese Adresse, Mail abgelegt.
            echt = self.eingang("Absage", absender="erika@example.org", betreff="Terminabsage bestätigen [ABSAGE-OK " + zeile["token"] + "]")
            A.confirm_cancels(db, echt, jetzt)
            self.assertEqual(len(self.freigaben), 1)
            self.assertEqual(tuple(db.execute("SELECT address, state FROM cancel_ack").fetchone()), ("erika@example.org", "pending"))
            self.assertEqual(db.execute("SELECT state FROM cancel_confirm").fetchone()[0], "done")
            self.assertTrue(self.ablage)

    def test_verhinderung_ist_absage_plus_neuer_wunsch(self):
        # J59: „ist mir … dazwischengekommen“ – die Verlegung wird zur Absage, die sofort gilt, und zu einem neuen Wunsch.
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 14, 20, email="erika@example.org")
        postfach = self.eingang("Guten Tag,\nich habe heute um 14:20 Uhr einen Termin zur Kontrolle, nun ist mir aber ein Arbeitstermin dazwischen gekommen.\nGruß")
        self.modellantwort(aktion="verschieben", art="allgemein", von="14:00", bis="15:00")
        self.hintergrund(postfach)
        self.assertEqual(len(self.freigaben), 1)
        self.assertEqual(len(self.bestaetigungen), 1)
        self.assertEqual(self.ablage, [])                                   # der neue Wunsch bleibt bei der MFA
        self.assertIn("weitere Anliegen offen", A.mail_status("7-5"))

    # J120: das Modell liest nur den neuen Termin, nicht die Absage daneben (Befund vom 2026-12-07).
    MITTE_JANUAR = ("Sehr geehrtes Praxisteam,\n\nleider kann ich meinen Vorsorgetermin am Dienstag, den 01.12., nicht\nwahrnehmen, da ich verhindert bin.\n\n"
                    "Ich bitte daher um eine Absage des Termins und würde mich freuen, wenn wir einen neuen Termin finden könnten. "
                    "Wäre es möglich einen für Mitte Januar zu bekommen.\n\nVielen Dank für Ihre Hilfe.\n\nMit freundlichen Grüßen\nErika Beispiel")

    def test_j120_absage_neben_neuem_wunsch_wird_ergaenzt(self):
        neu = dict(A.blank_wish("Absenderin"), action="neu", kind="vorsorge", date_from="2027-01-11", date_to="2027-01-20")
        heute = JETZT.date()
        aus = A.add_missed_cancel([dict(neu)], self.MITTE_JANUAR, heute)
        self.assertEqual([w["action"] for w in aus], ["absagen", "neu"])
        self.assertEqual(aus[0]["said"], {"day": 1, "month": 12, "from": "", "to": ""})
        self.assertTrue(aus[0]["more"])
        unveraendert = lambda text: [w["action"] for w in A.add_missed_cancel([dict(neu)], text, heute)]
        self.assertEqual(unveraendert("Falls nicht anders möglich, sage ich den Termin am 01.12. ab. Mitte Januar wäre gut."), ["neu"])  # Vorbehalt
        self.assertEqual(unveraendert("Ich sage ab. Bitte einen neuen Termin Mitte Januar."), ["neu"])            # kein Tag genannt
        self.assertEqual(unveraendert("Ich kann am 01.12. und am 03.12. nicht kommen. Bitte Mitte Januar."), ["neu"])  # zwei Tage
        self.assertEqual(unveraendert("Ich hätte gern einen Termin am 14.01."), ["neu"])                         # keine Absage
        # Der Tag des neuen Wunschs ist nie der abgesagte.
        am_tag = dict(neu, date_from="", date_to="", day=14, month=1)
        self.assertEqual([w["action"] for w in A.add_missed_cancel([am_tag], "Den Termin am 01.12. sage ich ab, bitte stattdessen am 14.01.", heute)],
                         ["absagen", "neu"])
        verlegung = dict(A.blank_wish("Absenderin"), action="verschieben")
        self.assertEqual([w["action"] for w in A.add_missed_cancel([verlegung], self.MITTE_JANUAR, heute)], ["verschieben"])  # J59 regelt das

    def test_j120_im_hintergrund_sofort_freigegeben(self):
        self.eintrag("sTermin: Beispiel, Erika", 2026, 12, 1, 10, 15)
        postfach = self.eingang(self.MITTE_JANUAR, absender='"Erika B." <erika@example.org>', betreff="Termin")
        self.modellantwort(aktion="neu", art="vorsorge", tag=0, monat=0, datum_von="2027-01-11", datum_bis="2027-01-20", von="", alt_datum="", alt_uhrzeit="")
        self.hintergrund(postfach)
        self.assertEqual([f[0] for f in self.freigaben], ["sTermin: Beispiel, Erika"])
        self.assertEqual(self.ablage, [])                                   # der neue Wunsch bleibt bei der MFA

    def test_j120_tage_zaehlen_ab_eingang_der_mail(self):
        w = dict(A.blank_wish("Absenderin"), action="absagen", said={"day": 25, "month": 11, "from": "", "to": ""})
        text = "Den Termin am Dienstag, den 25.11. sage ich ab."
        self.assertEqual(A.cancel_when(w, text, dt.date(2026, 11, 27))[0], "2027-11-25")            # vom Lesen aus gerechnet: falsches Jahr
        self.assertEqual(A.cancel_when(w, text, dt.date(2026, 11, 24))[0], "2026-11-25")            # vom Eingang aus: richtig
        jetzt = int(JETZT.timestamp())
        self.assertEqual(A.reference_time({"received": "Mo 24.11.2026 18:30"}, ZONE, jetzt), int(dt.datetime(2026, 11, 24, 18, 30, tzinfo=ZONE).timestamp()))
        self.assertIsNone(A.reference_time({"received": "Mo 30.11.2026 18:30"}, ZONE, jetzt))       # Zukunft: nicht verwenden
        self.assertIsNone(A.reference_time({}, ZONE, jetzt))

    def test_j120_namen_aus_der_kartei_bei_der_suche(self):
        import stamm
        alt = stamm.names_for
        stamm.names_for = lambda sender, text="": ["Erika", "Beispiel"]
        self.addCleanup(lambda: setattr(stamm, "names_for", alt))
        self.assertEqual(A.file_name_parts(["erika"], "E. B. <e@example.org>"), ["beispiel", "erika"])
        stamm.names_for = lambda sender, text="": (_ for _ in ()).throw(OSError("weg"))
        self.assertEqual(A.file_name_parts(["erika"], "E. B. <e@example.org>"), ["erika"])           # Spiegel weg: nichts verloren

    def test_verlegung_mit_vorbehalt_bleibt_verlegung(self):
        w = dict(A.blank_wish("Absenderin"), action="verschieben", old_date="2026-12-15", old_time="11:00", day=15, month=12, hint="Verlegung 15.12.")
        aufteilen = lambda text: [x["action"] for x in A.split_cannot([dict(w)], text)]
        self.assertEqual(aufteilen("Mir ist etwas dazwischen gekommen. Können wir verschieben? Falls nicht, komme ich."), ["verschieben"])
        self.assertEqual(aufteilen("Können wir den Termin verschieben?"), ["verschieben"])
        geteilt = A.split_cannot([dict(w)], "Ich kann am 15.12. leider nicht kommen, ich muss arbeiten.")
        self.assertEqual([x["action"] for x in geteilt], ["absagen", "neu"])
        self.assertEqual((geteilt[0]["said"], geteilt[1]["day"], geteilt[1]["month"], geteilt[1]["hint"]),
                         ({"day": 15, "month": 12, "from": "11:00", "to": ""}, 0, 0, ""))   # der alte Tag ist nie der Wunsch

    def test_j122_verlegung_mit_absage_wird_absage_und_neuer_wunsch(self):
        w = dict(A.blank_wish("Absenderin"), action="verschieben", old_date="2026-12-10", old_time="10:15", hint="Verlegung")
        aufteilen = lambda text: [x["action"] for x in A.split_cannot([dict(w)], text)]
        text = ("Leider muss ich meinen bevorstehenden Vormittagstermin (von 10.12.26//10uhr15) aus beruflichen Gründen absagen. "
                "Könnten wir den Termin stattdessen auf Februar oder März verschieben?")
        geteilt = A.split_cannot([dict(w)], text)
        self.assertEqual([x["action"] for x in geteilt], ["absagen", "neu"])
        self.assertEqual(geteilt[0]["said"], {"day": 10, "month": 12, "from": "10:15", "to": ""})
        self.assertEqual(aufteilen("Ich möchte den Termin storniert haben und lieber im Januar kommen."), ["absagen", "neu"])
        # (3) reine Verlegung ohne Absage bleibt Verlegung; ebenso mit Vorbehalt oder „nicht absagen“
        self.assertEqual(aufteilen("Könnten wir den Termin auf nächste Woche schieben?"), ["verschieben"])
        self.assertEqual(aufteilen("Ich muss eventuell absagen, können wir verschieben?"), ["verschieben"])
        self.assertEqual(aufteilen("Ich will nicht absagen, nur verschieben."), ["verschieben"])
        self.assertEqual(aufteilen("Ich möchte den Termin nicht ganz absagen, sondern verschieben."), ["verschieben"])

    def test_j129_angaben_zur_person_sind_kein_weiteres_anliegen(self):
        felder = {"name": "Vor- und Nachname", "phone": "Telefon", "sms": "SMS-Erinnerung (ja/nein)"}
        kopf = ("Guten Tag,\n\nvielen Dank für Ihr Angebot. Gern bestätige ich den Termin am Montag,\n14.12.2026, 10:30–11:00 Uhr.\n\n"
                "Vor- und Nachname: Erika Beispiel\nTelefon: 0176-1234567\nSMS-Erinnerung (ja/nein): ja\n\nViele Grüße\n")
        ok = lambda zusatz, namen=(): A.nothing_more(kopf + zusatz, felder, list(namen))
        # Name aus dem Namensfeld zählt, auch ohne Absendernamen
        self.assertTrue(ok("Erika Beispiel\n"))
        self.assertFalse(A.nothing_more(kopf.replace("Erika Beispiel", "") + "Erika Beispiel\n", felder, []))
        # (1) jede Art von Angabe zur Person, mit und ohne Bezeichnung
        for zusatz in ("Erika Beispiel\ngeb. 01.02.1980\n", "Erika Beispiel, geboren am 01.02.1980\n", "Erika Beispiel\nGeburtsdatum: 01.02.1980\n",
                       "Erika Beispiel * 01.02.1980\n", "Erika Beispiel\nMusterstraße 12a\n12345 Beispielstadt\n",
                       "Erika Beispiel\nAm Musterweg 3, 12345 Neu Beispieldorf\n", "Erika Beispiel\nVersichertennr.: A123456789\n",
                       "Erika Beispiel\nKVNR A123456789\n", "Erika Beispiel\nTel.: 030 123456\nMobil: 0176 1234567\n",
                       "Erika Beispiel\nE-Mail: erika@example.org\n", "Max Beispiel\nfür meine Tochter Erika Beispiel, geb. 01.02.2015\n",
                       "Max Beispiel\nPatientin: Erika Beispiel\n", "Max Beispiel\nDate of birth: 01.02.1980\n"):
            self.assertTrue(ok(zusatz, ["Max Beispiel"]), zusatz)
        # Name des gebuchten Termins oder der Kartei, auch wenn er vom Absender abweicht
        self.assertTrue(A.nothing_more(kopf.replace("Erika Beispiel", "") + "Lena Muster\n", felder, ["Lena Muster"]))
        # (3) Fragezeichen, Wörter für weitere Anliegen und andere Wörter lassen die Mail liegen
        self.assertFalse(ok("Erika Beispiel\ngeb. 01.02.1980\nMuss ich nüchtern kommen\n"))
        self.assertFalse(ok("Erika Beispiel\ngeb. 01.02.1980\nBrauche noch ein Rezept.\n"))
        self.assertFalse(ok("Erika Beispiel\nGeburtsdatum: 01.02.1980?\n"))
        self.assertFalse(ok("Erika Beispiel\nMusterstraße\n"))                       # Straße ohne Hausnummer bleibt ein Wort
        # die Grenze von 160 Zeichen gilt ohne die Angaben zur Person
        lang = "Erika Beispiel\n" + "Musterstraße 12\n12345 Beispielstadt\nTel.: 030 123456\nE-Mail: erika.beispiel@example.org\n" * 3
        self.assertTrue(ok(lang))
        self.assertTrue(A.short_enough("Ich sage den Termin ab.\nErika Beispiel\nMusterstraße 12\n12345 Beispielstadt\n" + "Tel.: 030 123456\n" * 12))
        self.assertFalse(A.short_enough("Ich sage den Termin ab, weil " + "x" * 160))

    def test_j139_vorbehalt_nur_im_satz_der_absage(self):
        w = dict(A.blank_wish("Absenderin"), action="verschieben", old_date="2027-01-25", old_time="11:45", hint="Verlegung")
        teilen = lambda text: [x["action"] for x in A.split_cannot([dict(w)], text, dt.datetime(2026, 12, 9, 9, 0, tzinfo=ZONE))]
        mail = ("Liebes Praxisteam,\n\nleider muss ich meinen Termin vom 25.1.27 um 11:45 (Vorsorge und Kontrolle Tastbefund) verschieben. "
                "Gäbe es vielleicht noch Termine bei Frau Dr. Beispiel am 18., 19. oder 26.1.? Oder alternativ an einem Montag im Februar?\n\nViele Grüße\nErika Muster")
        self.assertEqual(teilen(mail), ["absagen", "neu"])
        self.assertFalse(A.hedged(A.own_text(mail)))
        # weich im selben Satz hält, echte Bedingung überall
        self.assertEqual(teilen("Ich muss den Termin vielleicht verschieben. Geht der Montag?"), ["verschieben"])
        self.assertEqual(teilen("Ich kann eventuell nicht kommen."), ["verschieben"])
        self.assertEqual(teilen("Ich muss den Termin verschieben. Falls nicht anders möglich, komme ich trotzdem."), ["verschieben"])
        self.assertEqual(teilen("Ich muss den Termin verschieben. Geht vielleicht der Montag? Sonst komme ich wie geplant."), ["verschieben"])
        self.assertEqual(teilen("I have to move my appointment. Maybe you have something on Monday?"), ["absagen", "neu"])
        self.assertEqual(teilen("I might have to move it, maybe. If not, I will come."), ["verschieben"])

    def test_j139_grenze_und_grund_im_protokoll(self):
        alt, gesendet = A.HTTP, []
        self.addCleanup(setattr, A, "HTTP", alt)
        def oeffnen(paket):
            def open_(req, timeout=None):
                gesendet.append(json.loads(req.data))
                return contextlib.closing(io.BytesIO(json.dumps(paket).encode()))
            return types.SimpleNamespace(open=open_)
        heute = dt.datetime(2026, 12, 9, 9, 0, tzinfo=ZONE)
        faelle = (({"done": True, "done_reason": "length", "eval_count": 3000, "message": {"content": "{\"termine\": ["}}, "ABGESCHNITTEN"),
                  ({"done": True, "done_reason": "stop", "message": {"content": "kein json"}}, "KEIN_JSON"),
                  ({"done": True, "done_reason": "stop", "message": {"content": json.dumps({"termine": [{"person": "x"}]})}}, "FORM"))
        for paket, code in faelle:
            A.HTTP = oeffnen(paket)
            puffer = io.StringIO()
            with contextlib.redirect_stdout(puffer), self.assertRaises(ValueError):
                A._read_wishes("Ich hätte gern einen Termin.", heute, CFG, True)
            self.assertIn("Terminerkennung: " + code, puffer.getvalue())
            self.assertNotIn("Termin.", puffer.getvalue())
        self.assertEqual({p["options"]["num_predict"] for p in gesendet}, {3000})

    def test_j128_muss_verschieben_englisch_und_heute_morgen(self):
        heute = dt.datetime(2026, 12, 8, 7, 0, tzinfo=ZONE)
        w = dict(A.blank_wish("Absenderin"), action="verschieben", old_date="2026-12-15", old_time="", hint="Verlegung")
        teilen = lambda text, tag=heute, wunsch=w: [x["action"] for x in A.split_cannot([dict(wunsch)], text, tag)]
        # (1) „muss verschieben“ ohne Frage und ohne Vorbehalt ist eine Absage, auch mit Datum und „Dr.“ im Satz
        self.assertEqual(teilen("Es tut mir leid, aber ich muss meinen Termin am 15.12. mit Dr. Beispiel verschieben."), ["absagen", "neu"])
        self.assertEqual(teilen("Ich müsste den Termin leider verlegen. Hat sie im Januar etwas frei?"), ["absagen", "neu"])
        self.assertEqual(teilen("Muss ich den Termin dann verschieben?"), ["verschieben"])                 # Frage
        self.assertEqual(teilen("Ich muss den Termin vielleicht verschieben."), ["verschieben"])            # Vorbehalt
        self.assertEqual(teilen("Könnten wir den Termin verschieben?"), ["verschieben"])
        # (2) Englisch: muss verschieben, kann nicht, Absage; Vorbehalt und „nicht absagen“ halten den Termin
        self.assertEqual(teilen("I am sorry but I have to move my appointment on 15.12 with Dr. Beispiel. Does she have availability in January?"),
                         ["absagen", "neu"])
        self.assertEqual(teilen("I can't make it on the 15th, could we find another day?"), ["absagen", "neu"])
        self.assertEqual(teilen("I won't be able to attend, please give me a new date."), ["absagen", "neu"])
        self.assertEqual(teilen("I need to cancel and would like a date in January."), ["absagen", "neu"])
        self.assertEqual(teilen("Could we move my appointment? If not, I will come."), ["verschieben"])
        self.assertEqual(teilen("I do not want to cancel, only reschedule please."), ["verschieben"])
        self.assertEqual(teilen("Could we reschedule my appointment?"), ["verschieben"])
        # (3) Termin heute oder morgen: jede Verlegung ohne Vorbehalt gibt ihn sofort frei
        for alt in ("2026-12-08", "2026-12-09"):
            bald = dict(w, old_date=alt)
            geteilt = A.split_cannot([dict(bald)], "Können wir den Termin verschieben?", heute)
            self.assertEqual([x["action"] for x in geteilt], ["absagen", "neu"])
            self.assertEqual(geteilt[0]["why"], "bald")
        self.assertEqual(teilen("Können wir den Termin verschieben?", wunsch=dict(w, old_date="2026-12-10")), ["verschieben"])
        self.assertEqual(teilen("Können wir den Termin verschieben? Sonst komme ich.", wunsch=dict(w, old_date="2026-12-08")), ["verschieben"])
        ohne = dict(w, old_date="")
        self.assertEqual(teilen("Können wir den Termin morgen verschieben?", wunsch=ohne), ["absagen", "neu"])   # Tag aus dem Text
        self.assertEqual(teilen("Können wir den Termin verschieben?", tag=None), ["verschieben"])                 # ohne Bezugstag nichts
        self.assertEqual(A.split_cannot([dict(w)], "Ich muss den Termin verschieben.", heute)[0]["why"], "absage")
        # Hintergrund: solche Mails werden gelesen, gewöhnliche Wünsche nicht
        self.assertTrue(A.worth_reading("I have to move my appointment on Monday.", heute))
        self.assertTrue(A.worth_reading("Können wir den Termin morgen verschieben?", heute))
        self.assertTrue(A.worth_reading("I cannot come tomorrow.", heute))
        self.assertFalse(A.worth_reading("Können wir den Termin am 20.12. verschieben?", heute))
        self.assertFalse(A.worth_reading("Ich hätte gern einen Termin im Januar.", heute))

    def test_ohne_absagewort_kein_modellaufruf_nicht_sicher_nur_hinweis(self):
        postfach = self.eingang("Können Sie mir einen Termin nächste Woche geben?")
        self.modellantwort()
        self.hintergrund(postfach)
        self.assertEqual(MODEL["calls"], 0)
        self.setUp()
        self.eintrag("Termin: Frau Beispiel", 2026, 11, 27, 14, 20)
        postfach = self.eingang("Bitte sagen Sie meinen Termin heute um 14:20 Uhr ab.")
        self.modellantwort()
        self.hintergrund(postfach)
        self.assertEqual((self.freigaben, self.bestaetigungen), ([], []))
        self.assertIn("nicht sicher gefunden", self.hinweise()[0])

    def test_absage_vor_dem_termin_erst_danach_gelesen(self):
        # Eingegangen um 8:50, Termin um 8:55, gelesen um 9:00.
        self.eintrag("Termin: Erika Beispiel", 2026, 11, 27, 8, 55)
        postfach = self.eingang("Den Termin heute um 8:55 Uhr sage ich ab.")
        self.modellantwort(von="08:55", alt_uhrzeit="08:55")
        self.hintergrund(postfach)
        self.assertEqual((self.freigaben, self.bestaetigungen), ([], []))
        self.assertIn("ging am 27.11.2026 08:50 vor dem Termin am 27.11.2026 08:55 ein", self.hinweise()[0])

    # --- Fachgebiet (J42)

    def test_fachgebiet_geht_als_satz_an_die_lesehilfe(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("reading_echt", ROOT / "quelle" / "reading.py")
        lesen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lesen)
        merkmale = [{"id": "urgent"}, {"id": "pregnancy"}]
        alt = A.settings
        try:
            A.settings = lambda: {"fachgebiet": "Gynäkologie und  Geburtshilfe"}
            satz = lesen.area_rule(merkmale)
            self.assertIn("Praxis für Gynäkologie und Geburtshilfe", satz)
            self.assertIn("Grund einer Absage", satz)
            self.assertEqual(lesen.area_rule([{"id": "pregnancy"}]), "")
            A.settings = lambda: {}
            self.assertEqual(lesen.area_rule(merkmale), "")
        finally:
            A.settings = alt


class KiHinweis(unittest.TestCase):
    """J43: Jede Mail, die John ohne Klick der MFA verschickt, nennt am Ende, dass eine KI sie geschrieben hat."""

    def senden(self, words):
        gesendet = []

        class Smtp:
            def __init__(self, *args, **kw):
                pass

            def starttls(self, **kw):
                pass

            def login(self, *args):
                pass

            def send_message(self, nachricht, **kw):
                gesendet.append(nachricht.get_body(("plain",)).get_content())
                html = nachricht.get_body(("html",))
                if html is not None and html is not nachricht.get_body(("plain",)):
                    gesendet.append(html.get_content())

            def close(self):
                pass
        alt = A.smtplib
        A.smtplib = types.SimpleNamespace(SMTP=Smtp)
        try:
            A.ack({"sender": "praxis@example.org", "host": "mail.example.org", "username": "praxis@example.org"}, "geheim",
                  "erika@example.org", "<x@example.org>", ["Wir haben Ihren Termin am 03.12.2026 10:40 wie gewünscht abgesagt."], words)
        finally:
            A.smtplib = alt
        return gesendet[0]

    def test_hinweis_steht_vor_der_grussformel(self):
        text = self.senden(dict(wording.DE, hello="Guten Tag Erika Beispiel,"))
        self.assertEqual(text.strip(), "Guten Tag Erika Beispiel,\n\nWir haben Ihren Termin am 03.12.2026 10:40 wie gewünscht abgesagt.\n\n"
                         "Diese Nachricht hat John, der KI-Assistent der Praxis, geschrieben. Bei Fragen erreichen Sie unser Team wie gewohnt.\n\n"
                         "Freundliche Grüße\nIhr Praxisteam\n\n"
                         "John verarbeitet Ihre Daten ausschließlich lokal auf den Rechnern der Praxis, ohne Cloud-Dienst.\n" + wording.DE["ai_basis"])

    def test_link_zu_den_datenschutzhinweisen(self):
        # J56: mit Einstellung privacy_url steht der Link unter dem Hinweis, im HTML-Teil anklickbar.
        alt = A.settings
        A.settings = lambda: dict(alt(), privacy_url="https://praxis.example.org/datenschutz")
        try:
            text = self.senden(dict(wording.DE))
        finally:
            A.settings = alt
        self.assertTrue(text.strip().endswith("lit. a DSGVO.\nUnsere Datenschutzhinweise: https://praxis.example.org/datenschutz"))
        self.assertLess(text.index("Ihr Praxisteam"), text.index("Datenschutzhinweise"))

    def test_angebote_von_vor_0_7_bekommen_den_hinweis_trotzdem(self):
        alt = {k: v for k, v in wording.DE.items() if k not in ("ai_note", "staff_more")}
        self.assertIn("KI-Assistent der Praxis", self.senden(alt))
        englisch = {k: v for k, v in wording.EN.items() if k not in ("ai_note", "staff_more")}
        self.assertIn("the practice's AI assistant", self.senden(englisch))


class PdfAnzeigen(unittest.TestCase):
    """J47: PDF-Anhänge der geöffneten Mail, mit erfundenen Dateien."""

    def test_pdfs_auch_in_weitergeleiteten_mails_und_nur_echte(self):
        import anhaenge
        innen = EmailMessage()
        innen["Subject"] = "Befund"
        innen.set_content("siehe Anhang")
        innen.add_attachment(b"%PDF-1.4 erfunden", maintype="application", subtype="pdf", filename="Überweisung Ärztin.pdf")
        aussen = EmailMessage()
        aussen.set_content("Fw")
        aussen.add_attachment(b"%PDF-1.7 auftrag", maintype="application", subtype="octet-stream", filename="auftrag.PDF")
        aussen.add_attachment(innen)
        aussen.add_attachment(b"kein pdf", maintype="application", subtype="pdf", filename="kaputt.pdf")
        self.assertEqual(anhaenge.names(aussen), ["auftrag.PDF", "Ueberweisung Aerztin.pdf", "kaputt.pdf"])
        self.assertEqual(anhaenge.content(aussen, 1), ("Ueberweisung Aerztin.pdf", b"%PDF-1.4 erfunden"))
        with self.assertRaisesRegex(ValueError, "kein lesbares PDF"):
            anhaenge.content(aussen, 2)
        with self.assertRaisesRegex(ValueError, "nicht gefunden"):
            anhaenge.content(aussen, 3)
        self.assertEqual(anhaenge.clean_name('"; x=<y>', 4), "x__y.pdf")
        self.assertEqual(anhaenge.clean_name("", 2), "Anhang 2.pdf")


class ScheinImQuartal(StammAnzeige):
    """J121: Kassenschein im Quartal aus dem Spiegel; Hinweis nur bei Rezeptwunsch ohne Schein; ohne die neuen Spalten
    (alter Spiegel, GRANT fehlt) wie bisher. Nur erfundene Daten."""

    def setUp(self):
        super().setUp()
        self.S._extra["off_until"] = 0.0
        self.jetzt = self.S.quarter(dt.date.today())

    def voll(self, q, karte=1, vers="gkv"):
        return self.zeile() + (q, karte, vers)

    def test_quartal_und_text(self):
        S = self.S
        self.assertEqual(S.quarter(dt.date(2026, 12, 7)), "2026Q4")
        self.assertEqual(S.quarter(dt.date(2027, 1, 1)), "2027Q1")
        self.assertEqual(S.quarter_label("2026Q3"), "Q3/2026")
        heute = dt.date(2026, 12, 7)
        z = lambda q, k=1, v="gkv": ("E", "B", None, None, None, None, q, k, v)
        self.assertEqual(S.schein(z("2026Q4"), False, heute)["text"], "Schein Q4/2026")
        self.assertEqual(S.schein(z("2026Q4", 0), False, heute)["text"], "Schein Q4/2026, Karte nicht gelesen")
        ohne = S.schein(z("2026Q3"), True, heute)
        self.assertEqual((ohne["text"], ohne["warn"]), ("Kein Schein in Q4/2026 (zuletzt Q3/2026)", True))
        self.assertIn("Karte einlesen lassen", ohne["hint"])
        self.assertFalse(S.schein(z("2026Q3"), False, heute)["warn"])
        self.assertEqual(S.schein(z(None), False, heute)["text"], "Kein Schein in Q4/2026")
        privat = S.schein(z(None, 0, "pkv"), True, heute)
        self.assertEqual((privat["text"], privat["warn"]), ("Privat", False))
        self.assertIsNone(S.schein(("E", "B", None, None, None, None), True, heute))

    def test_rezeptwunsch_ohne_schein_vorne_mit_hinweis(self):
        self.spiegel({"adresse": [self.voll("2001Q1")]})
        r = self.S.lookup(self.ctx(text="Ich brauche ein Folgerezept für mein Medikament."), {"patient": "eigen", "appointment": "none"})
        self.assertEqual(r["state"], "found")
        self.assertTrue(r["schein"]["warn"])
        self.assertTrue(r["line"].startswith("Kartei: Kein Schein in "), r["line"])
        self.assertIn("Karte einlesen lassen", r["line"])

    def test_rezeptwunsch_in_fremder_sprache(self):
        """0.10.93: eine Mail in anderer Sprache; das Rezept steht im Original englisch, in der Übersetzung deutsch."""
        self.spiegel({"adresse": [self.voll("2001Q1")]})
        r = self.S.lookup(self.ctx(text="Could you issue another e-prescription for my medication?"), {"patient": "eigen", "appointment": "none"})
        self.assertTrue(r["schein"]["warn"])
        self.S._memo.clear()
        r = self.S.lookup(self.ctx(text="Mohon dibuatkan resep lagi."), {"patient": "eigen", "appointment": "none",
                                                                          "translation": "Bitte stellen Sie noch ein E-Rezept aus."})
        self.assertTrue(r["schein"]["rezept"])
        self.S._memo.clear()
        r = self.S.lookup(self.ctx(text="Mohon dibuatkan janji."), {"patient": "eigen", "appointment": "none", "translation": "Bitte einen Termin."})
        self.assertFalse(r["schein"]["rezept"])

    def test_terminwunsch_mit_schein_hinten_ohne_hinweis(self):
        self.spiegel({"adresse": [self.voll(self.jetzt)]})
        r = self.S.lookup(self.ctx(), {"patient": "eigen", "appointment": "new"})
        self.assertFalse(r["schein"]["rezept"])
        self.assertTrue(r["line"].startswith("Kartei: zuletzt da"), r["line"])
        self.assertIn("Schein " + self.S.quarter_label(self.jetzt), r["line"])

    def test_alter_spiegel_ohne_spalten_wie_bisher(self):
        self.spiegel({"adresse": [self.zeile()]})
        echt = self.S.connect

        class Fehlt(Exception):
            pass

        def connect(cfg):
            conn = echt(cfg)
            cur = conn.cursor()
            ausfuehren = cur.execute

            def execute(sql, args=()):
                if "schein_quartal" in sql:
                    raise Fehlt(1054, "Unknown column 'p.schein_quartal'")
                return ausfuehren(sql, args)
            cur.execute = execute
            return types.SimpleNamespace(cursor=lambda: cur, close=lambda: None)
        self.S.connect = connect
        r, log = self.protokoll(self.ctx(text="Bitte ein Rezept."), {"patient": "eigen", "appointment": "none"})
        self.assertEqual(r["state"], "found")
        self.assertNotIn("schein", r)
        self.assertIn("Spalten für den Schein", log)
        self.assertGreater(self.S._extra["off_until"], 0)

    def test_anzeige_im_browser(self):
        app = (Path(__file__).resolve().parents[1] / "quelle" / "app.js").read_text(encoding="utf-8")
        self.assertIn("st.schein", app)
        self.assertIn('className:"schein"', app)
        self.assertNotIn("innerHTML", app[app.index("function ampel"):app.index("async function loadReading")])


class RezeptOhneSchein(unittest.TestCase):
    """J123: vollständige Antwort auf einen Rezeptwunsch ohne Schein im Quartal; nur im klaren Fall. Erfundene Daten."""

    def setUp(self):
        import reading
        self.R = reading
        self.alt = reading.query
        self.addCleanup(lambda: setattr(reading, "query", self.alt))
        A._rezept.clear()
        self.fragen = []
        self.antwort = {"nur_rezept": True, "medizinische_frage": False, "weiteres_anliegen": False}
        reading.query = lambda *a, **k: (self.fragen.append(a), dict(self.antwort))[1]
        self.ctx = {"subject": "Rezept", "original": "Bitte noch ein E-Rezept für mein Medikament.", "to": "erika@example.org"}
        self.info = {"appointment": "none", "pregnancy": "none", "patient": "eigen", "lang": "de"}
        self.light = {"state": "found", "schein": {"warn": True, "rezept": True, "missing": True}}

    def test_klarer_fall_vollstaendige_antwort(self):
        text = A.rezept_draft(self.ctx, self.info, self.light)
        self.assertIn("Gesundheitskarte in jedem Quartal einmal bei uns in der Praxis eingelesen", text)
        self.assertIn("in die Praxis", text)
        self.assertTrue(text.rstrip().endswith("Ihr Praxisteam"))
        self.assertNotIn("[VON DER MFA", text)
        for wort in ("Vollmacht", "Angehörig", "vorbeibringen"):
            self.assertNotIn(wort, text)                                        # (3) nichts zur Abgabe durch Dritte
        A.rezept_draft(self.ctx, self.info, self.light)
        self.assertEqual(len(self.fragen), 1)                                   # zweite Prüfung aus dem Speicher

    def test_kein_vorschlag_ausserhalb_des_klaren_falls(self):
        faelle = [
            (self.info, dict(self.light, state="check")),                       # gelb
            (self.info, dict(self.light, state="several")),
            (self.info, {"state": "found", "schein": {"warn": False, "rezept": True}}),   # Schein da oder privat
            (self.info, {"state": "found", "schein": {"warn": False, "rezept": False}}),
            (dict(self.info, appointment="new"), self.light),                   # dazu ein Terminwunsch
            (dict(self.info, pregnancy="reported"), self.light),
            (dict(self.info, patient="andere"), self.light),
            (self.info, {"state": "found"}),                                     # Spiegel ohne Schein-Spalten
        ]
        for info, light in faelle:
            self.assertEqual(A.rezept_draft(self.ctx, info, light), "", (info, light))
        self.assertEqual(self.fragen, [])                                       # das Modell wird gar nicht gefragt

    def test_medizinische_frage_oder_weiteres_anliegen(self):
        for antwort in ({"nur_rezept": True, "medizinische_frage": True, "weiteres_anliegen": False},
                        {"nur_rezept": True, "medizinische_frage": False, "weiteres_anliegen": True},
                        {"nur_rezept": False, "medizinische_frage": False, "weiteres_anliegen": False}, {}):
            A._rezept.clear()
            self.antwort = antwort
            self.assertEqual(A.rezept_draft(self.ctx, self.info, self.light), "", antwort)

    def test_modell_weg_kein_vorschlag(self):
        self.R.query = lambda *a, **k: (_ for _ in ()).throw(OSError("weg"))
        self.assertEqual(A.rezept_draft(self.ctx, self.info, self.light), "")

    def test_vorlage_in_admin_aenderbar(self):
        import wording
        self.assertIn("draft_rezept", wording.EDITABLE_TEXTS)
        self.addCleanup(lambda: wording.sync({}))
        wording.sync({"draft_rezept": "Bitte kommen Sie mit Ihrer Karte in die Praxis."})
        alt = wording.refresh
        wording.refresh = lambda: None
        self.addCleanup(lambda: setattr(wording, "refresh", alt))
        self.assertIn("Bitte kommen Sie mit Ihrer Karte in die Praxis.", A.rezept_draft(self.ctx, self.info, self.light))

    def test_anzeige(self):
        app = (Path(__file__).resolve().parents[1] / "quelle" / "app.js").read_text(encoding="utf-8")
        teil = app[app.index("function rezeptDraft"):app.index("async function loadReading")]
        self.assertIn('if(!el("draft").value.trim())', teil)                    # nur ein leerer Entwurf wird gefüllt
        self.assertNotIn("innerHTML", teil)
        desk = (Path(__file__).resolve().parents[1] / "quelle" / "desk.py").read_text(encoding="utf-8")
        self.assertIn("rezeptDraft=appointments.rezept_draft(ctx,info,light)", desk)


class TelefonAusDerKartei(StammAnzeige):
    """J115 (1)-(3): eine Nummer im Spiegel für die eine sichere Person heißt: nicht nach dem Telefon fragen. Der Spiegel
    ist die führende Quelle. Nur ob es eine Nummer gibt, nie welche. Erfundene Daten."""

    def setUp(self):
        super().setUp()
        self.S._names.clear()

    def mit_id(self):
        return self.zeile() + ("P-1",)

    def test_nummer_im_spiegel(self):
        self.spiegel({"adresse": [self.mit_id()], "telefon": [(1,)]})
        self.assertTrue(self.S.phone_on_file("E. B. <erika@example.org>", "Bitte ein Rezept."))
        self.assertEqual(self.S.names_for("E. B. <erika@example.org>", "Bitte ein Rezept."), ["Erika", "Beispiel"])
        self.assertEqual(self.fragen[-1][1], ("P-1",))

    def test_keine_nummer_mehrere_personen_oder_unsicher(self):
        self.spiegel({"adresse": [self.mit_id()], "telefon": []})
        self.assertFalse(self.S.phone_on_file("E. B. <erika@example.org>"))
        self.S._names.clear()
        self.spiegel({"adresse": [self.mit_id(), self.mit_id()], "telefon": [(1,)]})
        self.assertFalse(self.S.phone_on_file("E. B. <erika@example.org>"))
        self.S._names.clear()
        self.spiegel({"weit": [self.mit_id()], "telefon": [(1,)]})                  # nur ähnliche Schreibweise
        self.assertFalse(self.S.phone_on_file("Erika Beispiel <x@example.org>"))
        self.S._names.clear()
        self.S.connect = lambda cfg: (_ for _ in ()).throw(OSError("weg"))
        self.assertFalse(self.S.phone_on_file("E. B. <erika@example.org>"))

    def test_entwurf_fragt_nicht(self):
        import stamm
        alt = stamm.phone_on_file
        self.addCleanup(lambda: setattr(stamm, "phone_on_file", alt))
        stamm.phone_on_file = lambda sender, text="": True
        self.assertTrue(A.phone_known({"sender": "E. B. <erika@example.org>", "original": "Bitte ein Rezept."}))
        quelle = (Path(__file__).resolve().parents[1] / "quelle" / "appointments.py").read_text(encoding="utf-8")
        self.assertIn('["sms_ask"] if file_phone() else words["missing"]', quelle)   # Bestätigung: nur noch die SMS-Frage


class KeineVideosprechstunde(unittest.TestCase):
    """J125: John bietet in Mails keine Videosprechstunde an."""

    def test_satz_mit_video_faellt_weg(self):
        import wording
        text = ("Guten Tag Frau Beispiel,\n\nvielen Dank für Ihre Nachricht. Gern können Sie auch unsere Videosprechstunde nutzen. "
                "Bitte kommen Sie in die Praxis.\n\nAlternativ bieten wir eine Online-Sprechstunde an.\n\nFreundliche Grüße\nIhr Praxisteam")
        neu = wording.without_video(text, "Ich brauche ein Rezept.")
        self.assertNotIn("Video", neu)
        self.assertNotIn("Online-Sprechstunde", neu)
        self.assertIn("vielen Dank für Ihre Nachricht. Bitte kommen Sie in die Praxis.", neu)
        self.assertNotIn("\n\n\n", neu)
        self.assertTrue(neu.endswith("Ihr Praxisteam"))
        self.assertEqual(wording.without_video("We offer a video consultation. See you soon.", ""), "See you soon.")

    def test_gefragt_bleibt_fuer_die_mfa(self):
        import wording
        text = "Eine Videosprechstunde bieten wir [VON DER MFA ZU ERGÄNZEN]."
        self.assertEqual(wording.without_video(text, "Geht das auch per Video?"), text)
        self.assertEqual(wording.without_video("Ohne Bezug.", ""), "Ohne Bezug.")

    def test_regel_in_den_anweisungen(self):
        quelle = Path(__file__).resolve().parents[1] / "quelle"
        self.assertIn("Biete nie eine Videosprechstunde", (quelle / "mail.py").read_text(encoding="utf-8"))
        self.assertIn("text=without_video(text,body)", (quelle / "mail.py").read_text(encoding="utf-8"))
        desk = (quelle / "desk.py").read_text(encoding="utf-8")
        self.assertIn("wording.NO_VIDEO_RULE if patient_reply", desk)
        self.assertIn("wording.without_video(text,", desk)


class TerminabstimmungInRunden(unittest.TestCase):
    """J113 (a)–(c): Antworten auf Johns Angebote zählen als Runden; Anlass aus dem früheren Angebot; ab Runde 2 alle
    Ärztinnen und Ärzte und ein längerer Zeitraum; nach der letzten Runde keine Vorschläge mehr. Erfundene Daten."""

    def setUp(self):
        self.jetzt = int(time.time())
        with contextlib.closing(A.journal()) as db:
            with db:
                db.execute("DELETE FROM offer")
        self.addCleanup(self.leeren)

    def leeren(self):
        with contextlib.closing(A.journal()) as db:
            with db:
                db.execute("DELETE FROM offer")

    def angebot(self, mid, codes, art="vorsorge", empfaenger="erika@example.org", alter=0, tage=(55, 56)):
        with contextlib.closing(A.journal()) as db:
            with db:
                for code, tag in zip(codes, tage):
                    slot = {"start": self.jetzt + tag * 86400, "cal": "k", "kind": art, "doctor": "Dr. A", "title": "vs:"}
                    db.execute("INSERT INTO offer VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                               (code, "1-" + code, json.dumps(slot), "A", "", empfaenger, mid, self.jetzt - alter, self.jetzt + 86400, "released", ""))

    def ctx(self, refs=(), betreff="Re: Termin"):
        return {"sender": "Erika Beispiel <erika@example.org>", "refs": list(refs), "subject": betreff, "original": "Leider passt mir keiner davon."}

    def wunsch(self, **k):
        return dict(A.blank_wish("Absenderin"), **k)

    def test_thread_und_runde(self):
        self.angebot("<m1@x>", ["AAAAAAAAA1", "AAAAAAAAA2"])
        self.angebot("<fremd@x>", ["BBBBBBBBB1"], empfaenger="andere@example.org")
        self.angebot("<alt@x>", ["CCCCCCCCC1"], alter=40 * 86400)
        gruppen = A.thread_offers(self.ctx(["<m1@x>", "<alt@x>", "<fremd@x>"]), CFG)
        self.assertEqual([g["mid"] for g in gruppen], ["<m1@x>"])                    # fremde Adresse und zu alt zählen nicht
        self.assertEqual(A.thread_offers(self.ctx([]), CFG), [])                      # ohne Bezug keine Runde
        self.assertEqual(len(A.thread_offers(self.ctx([], "Re: Termin AAAAAAAAA1"), CFG)), 1)   # Code im Betreff
        w = [self.wunsch(kind="allgemein", doctors=["Dr. A"], date_from="2027-01-29", date_to="2027-02-05")]
        r = A.apply_rounds(CFG, w, gruppen)
        self.assertEqual((r["n"], r["closed"], r["offered"]), (2, False, 2))
        self.assertEqual(w[0]["kind"], "vorsorge")                                    # Anlass aus dem früheren Angebot
        self.assertEqual(w[0]["doctors"], [])                                         # ab Runde 2 alle Ärztinnen und Ärzte
        self.assertEqual(w[0]["date_to"], "2027-03-05")                               # plus vier Wochen
        self.assertIn("Runde 2 von 3", w[0]["hint"])

    def test_runde_drei_und_abschluss(self):
        self.angebot("<m1@x>", ["AAAAAAAAA1"], alter=200)
        self.angebot("<m2@x>", ["AAAAAAAAA2"], alter=100)
        gruppen = A.thread_offers(self.ctx(["<m1@x>", "<m2@x>"]), CFG)
        w = [self.wunsch(kind="allgemein", date_from="2027-01-29", date_to="2027-02-05")]
        r = A.apply_rounds(CFG, w, gruppen)
        self.assertEqual(r["n"], 3)
        self.assertEqual(w[0]["date_to"], "")                                         # bis zur Suchgrenze
        self.angebot("<m3@x>", ["AAAAAAAAA3"], alter=50)
        gruppen = A.thread_offers(self.ctx(["<m1@x>", "<m2@x>", "<m3@x>"]), CFG)
        w = [self.wunsch(kind="allgemein")]
        r = A.apply_rounds(CFG, w, gruppen)
        self.assertTrue(r["closed"])
        self.assertEqual((w[0]["kind"], w[0]["closed"]), ("manuell", True))
        self.assertIn("Abstimmung abgeschlossen (3 von 3)", w[0]["hint"])
        w = [self.wunsch(kind="allgemein")]
        self.assertFalse(A.apply_rounds(dict(CFG, rounds=4), w, gruppen)["closed"])  # Rundenzahl aus /admin

    def test_anderes_anliegen_beginnt_neu(self):
        self.angebot("<m1@x>", ["AAAAAAAAA1"])
        gruppen = A.thread_offers(self.ctx(["<m1@x>"]), CFG)
        w = [self.wunsch(kind="akut", doctors=["Dr. A"])]
        r = A.apply_rounds(CFG, w, gruppen)
        self.assertEqual(r["n"], 1)
        self.assertEqual(w[0]["doctors"], ["Dr. A"])
        w = [self.wunsch(action="absagen", kind="manuell")]
        self.assertEqual(A.apply_rounds(CFG, w, gruppen)["n"], 1)                     # keine neue Suche, keine Runde

    def test_hinweis_der_praxis_fuer_die_lesung(self):
        self.angebot("<m1@x>", ["AAAAAAAAA1", "AAAAAAAAA2"])
        text = A.read_text(self.ctx(["<m1@x>"]), {"translation": ""}, CFG)
        self.assertIn("[Hinweis der Praxis: In diesem Vorgang hat die Praxis zuletzt diese Termine angeboten: ", text)
        self.assertEqual(text.count(" Uhr"), 2)
        self.assertEqual(A.read_text(self.ctx([]), {"translation": ""}, CFG), "Re: Termin\nLeider passt mir keiner davon.")

    def test_vorlagen_und_anzeige(self):
        import wording
        for key in ("draft_round2", "draft_round3", "draft_round_closed"):
            self.assertIn(key, wording.EDITABLE_TEXTS)
        self.assertIn("bitten wir Sie, aus diesen Vorschlägen zu wählen", wording.DRAFT_DE["round2"])
        self.assertIn("keine", wording.DRAFT_DE["round3"].replace("nicht möglich", "keine"))
        for text in wording.DRAFT_DE["round2"], wording.DRAFT_DE["round3"], wording.DRAFT_DE["round_closed"]:
            for wort in ("reserviert", "gebucht für Sie", "Telefon"):
                self.assertNotIn(wort, text)
        app = (Path(__file__).resolve().parents[1] / "quelle" / "app.js").read_text(encoding="utf-8")
        self.assertIn("if(list && phrases.round && !body.includes(slotToken))body=phrases.intro;", app)
        self.assertIn("draftBlock+\"\\n\\n\"+phrases.round", app)
        import admin
        with self.assertRaises(ValueError):
            admin.validate(dict(CFG, rounds=0))
        admin.validate(dict(CFG, rounds=3, round_weeks=4, round_restart_days=30))


class TerminabstimmungRest(TerminabstimmungInRunden):
    """J113 (1), (2), (6), (8): Stammbehandlung in Runde 1, Ablehnung per Link mit festem Grund, drei Termine über den
    Zeitraum verteilt, weitere Runde per Knopf. Erfundene Daten."""

    def test_ablehnung_mit_grund_im_betreff(self):
        self.assertEqual(A.subject_commands("Rückmeldung [NO VM AA ABCDEF0123 ABCDEF0124]"), {"ABCDEF0123": "NO", "ABCDEF0124": "NO"})
        self.assertEqual(A.no_reasons("Re: Rückmeldung [NO VM AA ABCDEF0123]"), {"VM", "AA"})
        self.assertEqual(A.no_reasons("Rückmeldung [NO ABCDEF0123]"), set())
        self.assertEqual(A.no_reasons("[OK ABCDEF0123]"), set())
        self.assertEqual(A.subject_commands("Terminbestätigung [OK ABCDEF0123]"), {"ABCDEF0123": "OK"})

    def test_links_mit_grund_im_angebot(self):
        from urllib.parse import unquote
        zeile = lambda runde, letzte=False: {"code": "ABCDEF0123", "label": "A", "name": "", "deadline": int(time.time()) + 3600,
                                             "slot": json.dumps({"start": stempel(2027, 1, 11, 9, 0), "label": "A", "round": runde, "last_round": letzte})}
        html = unquote(A.offer_html([zeile(1)], ZONE, dict(wording.DE), False, "praxis@example.org"))
        for code in ("[NO VM ABCDEF0123]", "[NO NM ABCDEF0123]", "[NO SP ABCDEF0123]", "[NO FR ABCDEF0123]", "[NO AA ABCDEF0123]"):
            self.assertIn(code, html)
        self.assertIn("Keiner passt – vormittags wäre besser", html)
        self.assertIn("Vormittags würde mir besser passen.", html)
        html = unquote(A.offer_html([zeile(2)], ZONE, dict(wording.DE), False, "praxis@example.org"))
        self.assertIn("[NO VM ABCDEF0123]", html)
        self.assertNotIn("[NO AA ABCDEF0123]", html)                                   # ab Runde 2 ohnehin alle
        html = unquote(A.offer_html([zeile(3, True)], ZONE, dict(wording.DE), False, "praxis@example.org"))
        self.assertNotIn("[NO VM ", html)                                              # letzte Runde: kein Grund mehr
        self.assertIn("[NO ABCDEF0123]", html)                                         # „keiner passt“ bleibt

    def test_grund_engt_die_naechste_suche_ein(self):
        self.angebot("<m1@x>", ["AAAAAAAAA1", "AAAAAAAAA2"], tage=(30, 37))
        gruppen = A.thread_offers(self.ctx(["<m1@x>"]), CFG)
        erster = dt.datetime.fromtimestamp(self.jetzt + 30 * 86400, ZONE).date()
        letzter = dt.datetime.fromtimestamp(self.jetzt + 37 * 86400, ZONE).date()
        w = [self.wunsch(kind="allgemein")]
        A.apply_rounds(CFG, w, gruppen, "", {"NM", "SP"}, 0, dt.date.today())
        self.assertEqual((w[0]["from"], w[0]["to"]), ("12:00", "18:00"))
        self.assertEqual(w[0]["date_from"], (letzter + dt.timedelta(days=1)).isoformat())
        self.assertIn("Grund per Link: nachmittags, später", w[0]["hint"])
        w = [self.wunsch(kind="allgemein")]
        A.apply_rounds(CFG, w, gruppen, "", {"FR"}, 0, dt.date.today())
        self.assertEqual((w[0]["date_from"], w[0]["date_to"]), ("", (erster - dt.timedelta(days=1)).isoformat()))
        w = []                                                                          # Lesung fand nichts: Grund genügt
        r = A.apply_rounds(CFG, w, gruppen, "", {"VM"}, 0, dt.date.today())
        self.assertEqual((r["n"], len(w), w[0]["kind"], w[0]["from"]), (2, 1, "vorsorge", "08:00"))

    def test_stammbehandlung_in_runde_eins(self):
        w = [self.wunsch(kind="vorsorge")]
        r = A.apply_rounds(CFG, w, [], "Dr. A")
        self.assertEqual((r["n"], r["home"], w[0]["doctors"], w[0]["round"]), (1, "Dr. A", ["Dr. A"], 1))
        self.assertIn("Stammbehandlung laut Kartei: Dr. A", w[0]["hint"])
        w = [self.wunsch(kind="vorsorge", doctors=["Dr. B"])]                          # genannte Ärztin geht vor
        A.apply_rounds(CFG, w, [], "Dr. A")
        self.assertEqual(w[0]["doctors"], ["Dr. B"])
        w = [self.wunsch(kind="akut")]                                                   # Akut: keine Bindung
        A.apply_rounds(CFG, w, [], "Dr. A")
        self.assertEqual(w[0]["doctors"], [])

    def test_name_in_der_kartei_zum_arzt(self):
        import stamm
        alt = stamm.sure_person
        self.addCleanup(lambda: setattr(stamm, "sure_person", alt))
        cfg = dict(CFG, doctors=[{"name": "Dr. Anna Muster", "kartei": "Muster, Anna"}, {"name": "Dr. Bernd Probe"}])
        for roh, erwartet in (("Muster, Anna", "Dr. Anna Muster"), ("Anna Muster", "Dr. Anna Muster"), ("Probe, Bernd", "Dr. Bernd Probe"),
                              ("Fremd, Fritz", ""), ("", "")):
            stamm.sure_person = lambda sender, text="", roh=roh: {"names": ["E", "B"], "phone": False, "doctor": roh}
            self.assertEqual(A.home_doctor(self.ctx(), cfg), erwartet, roh)
        stamm.sure_person = lambda sender, text="": {}
        self.assertEqual(A.home_doctor(self.ctx(), cfg), "")

    def test_drei_termine_verteilt(self):
        tag = lambda d: {"id": d, "date": d, "week": dt.date.fromisoformat(d).strftime("%G-%V"), "start": d}
        optionen = [tag(d) for d in ("2027-02-01", "2027-02-02", "2027-02-03", "2027-02-09", "2027-02-16", "2027-02-23", "2027-03-02")]
        self.assertEqual(A.spread(optionen), ["2027-02-01", "2027-02-16", "2027-03-02"])
        self.assertEqual(A.spread(optionen[:3]), ["2027-02-01", "2027-02-02", "2027-02-03"])   # eine Woche: drei Tage
        self.assertEqual(A.spread([]), [])

    def test_weitere_runde_per_knopf(self):
        for mid in ("<m1@x>", "<m2@x>", "<m3@x>"):
            self.angebot(mid, ["A" + mid[2] * 9])
        ctx = self.ctx(["<m1@x>", "<m2@x>", "<m3@x>"])
        gruppen = A.thread_offers(ctx, CFG)
        with contextlib.closing(A.journal()) as db:
            with db:
                db.execute("DELETE FROM round_extra")
        self.assertTrue(A.apply_rounds(CFG, [self.wunsch(kind="allgemein")], gruppen, extra=A.round_extra(gruppen))["closed"])
        alt = A.settings
        A.settings = lambda: CFG
        self.addCleanup(lambda: setattr(A, "settings", alt))
        A.allow_round(ctx, "konto-1")
        self.assertEqual(A.round_extra(gruppen), 1)
        r = A.apply_rounds(CFG, [self.wunsch(kind="allgemein")], gruppen, extra=A.round_extra(gruppen))
        self.assertEqual((r["n"], r["max"], r["closed"]), (4, 4, False))
        with contextlib.closing(A.journal()) as db:
            zeile = db.execute("SELECT * FROM round_extra").fetchone()
        self.assertEqual(sorted(zeile.keys()), ["account", "at", "extra", "root"])     # nur Konto und Zeit
        with self.assertRaises(ValueError):
            A.allow_round(self.ctx([]), "konto-1")
        desk = (Path(__file__).resolve().parents[1] / "quelle" / "desk.py").read_text(encoding="utf-8")
        self.assertIn("appointments.allow_round(ctx,account)", desk)


class FarbenUndVerteilung(unittest.TestCase):
    """0.10.100: Farben der Terminarten aus VisitPlan; Johns drei Vorschläge zuerst im Wunschzeitraum. Erfundene Daten."""

    def test_vorschlaege_im_wunschzeitraum(self):
        tag = lambda d: {"id": d, "date": d, "week": dt.date.fromisoformat(d).strftime("%G-%V"), "start": d}
        tage = ["2027-01-29", "2027-02-01", "2027-02-02", "2027-02-03", "2027-02-04", "2027-02-05", "2027-02-19", "2027-03-01"]
        optionen = [tag(d) for d in tage]
        self.assertEqual(A.spread(optionen, 3, "2027-01-29", "2027-02-04"), ["2027-01-29", "2027-02-02", "2027-02-04"])
        self.assertEqual(A.spread(optionen), ["2027-01-29", "2027-02-19", "2027-03-01"])          # ohne Wunsch: ganzer Zeitraum
        self.assertEqual(A.spread(optionen, 3, "2027-02-19", "2027-02-20"), ["2027-01-29", "2027-02-19", "2027-03-01"])  # zu wenig im Wunsch

    def test_wunschende_bleibt_in_runde_zwei(self):
        w = [dict(A.blank_wish("Absenderin"), kind="vorsorge", date_from="2027-01-29", date_to="2027-02-04")]
        gruppe = [{"mid": "<m@x>", "created": 0, "slots": [{"start": int(time.time()) + 86400 * 50, "kind": "vorsorge"}]}]
        A.apply_rounds(CFG, w, gruppe)
        self.assertEqual((w[0]["wish_to"], w[0]["date_to"]), ("2027-02-04", "2027-03-04"))

    def test_farben_der_terminarten(self):
        plan = {"types": [{"id": "t1", "code": "KV:", "color": "#b8d8e0"}, {"id": "t2", "code": "sKV", "color": "#c9d9f5"},
                          {"id": "t3", "code": "X:", "color": "url(javascript:1)"}], "practitioners": []}
        neu = A.merge_visitplan(json.loads(json.dumps(CFG)), plan)
        self.assertEqual(neu["type_colors"], {"kv:": "#b8d8e0", "skv:": "#c9d9f5"})
        quelle = (Path(__file__).resolve().parents[1] / "quelle" / "caldav_slots.py").read_text(encoding="utf-8")
        self.assertIn('tint(shown) or (self.cfg.get("type_colors") or {}).get(slot["title"],"") or self.calendar_color(name)', quelle)


if __name__ == "__main__":
    unittest.main()
