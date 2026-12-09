#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests für J140 (Termine im Anruf-Tab). Kalender, Spiegel und Mailserver sind Stellvertreter; nur erfundene
Personen, Nummern und Adressen."""
import contextlib
import datetime as dt
import json
import sys
import types
import unittest
from email import policy
from email.parser import BytesParser

import test_johm as T  # Umgebung von johm: Stellvertreter, Konfiguration, Zeitzone
import anruf_termine as AT  # noqa: E402

A = T.A
ZONE = T.ZONE
ERIKA = {"vorname": "Erika", "nachname": "Muster", "email": "erika@example.org", "telefon": ["4930123456789"], "anrede": "Erika Muster"}


def ts(tag, stunde, minute=0):
    return int(dt.datetime(2027, 1, tag, stunde, minute, tzinfo=ZONE).timestamp())


def zeile(titel, start, dauer=20, kal="Kalender A", **mehr):
    return dict({"title": titel, "raster": "KV:", "free": False, "start": start, "end": start + dauer * 60, "calendar": kal,
                 "path": "/p", "href": f"/{titel}/{start}", "rid": "", "email": "", "phone": ""}, **mehr)


def platz(pid, start, dauer=20, titel="KV:", kal="c1", label="Kalender A"):
    return {"id": pid, "start": start, "end": start + dauer * 60, "title": titel, "label": label, "cal": kal}


class Dav:
    def __init__(self, zeilen=(), frei=(), fehler_bei=None):
        self.cfg = dict(T.CFG, mode="live")
        self.zone = ZONE
        self.zeilen, self.frei, self.fehler_bei = list(zeilen), list(frei), fehler_bei
        self.aenderungen = []
        self.fresh = False

    def agenda(self, a, b):
        return [z for z in self.zeilen if a <= z["start"] < b]

    def scan(self, a, b):
        return [s for s in self.frei if a <= s["start"] < b]

    def web_link(self, *args):
        return ""

    def change(self, s, code, was, **kw):
        self.aenderungen.append((s["id"], was, kw))
        if self.fehler_bei == (s["id"], was):
            raise OSError("412")
        return "etag-" + s["id"]


class Vorhandene(unittest.TestCase):
    def test_treffer_name_mail_telefon_und_nur_nachname(self):
        self.assertEqual(AT.treffer({"title": "KV: Muster, Erika; Kontrolle"}, ERIKA), "sicher")
        self.assertEqual(AT.treffer({"title": "KV: Erika Muster"}, ERIKA), "sicher")               # jede Reihenfolge
        self.assertEqual(AT.treffer({"title": "KV: E. M.", "email": "ERIKA@example.org"}, ERIKA), "sicher")
        self.assertEqual(AT.treffer({"title": "KV: x", "phone": "030123456789"}, ERIKA), "sicher")
        self.assertEqual(AT.treffer({"title": "KV: Muster, Hans"}, ERIKA), "vielleicht")
        self.assertEqual(AT.treffer({"title": "KV: Mustermann, Erika"}, ERIKA), "")                # ganze Wörter

    def test_sechs_monate_doppeltermin_als_ein_termin(self):
        jetzt = ts(4, 8)
        zeilen = [zeile("KV: Muster, Erika; Doppeltermin 1/2", ts(5, 9)), zeile("KV: Muster, Erika; Doppeltermin 2/2", ts(5, 9, 20)),
                  zeile("KV: Muster, Hans", ts(6, 10)), zeile("KV: Andere, Person", ts(7, 10)),
                  zeile("KV: Muster, Erika", jetzt + 200 * 86400), zeile("KV:", ts(8, 9), free=True)]
        d = AT.vorhandene("99001", Dav(zeilen), jetzt, ERIKA)
        self.assertEqual(len(d["sicher"]), 1)
        self.assertEqual((d["sicher"][0]["zeit"], d["sicher"][0]["bis"], d["sicher"][0]["doppelt"]), ("09:00", "09:40", True))
        self.assertEqual(len(d["vielleicht"]), 1)
        self.assertEqual((d["monate"], d["email"]), (6, "erika@example.org"))


class Plaetze(unittest.TestCase):
    def setUp(self):
        self.zeit = AT.time.time
        AT.time.time = lambda: ts(1, 0)

    def tearDown(self):
        AT.time.time = self.zeit

    def test_doppeltermin_nur_zusammenhaengend_im_selben_kalender(self):
        frei = [platz("a", ts(5, 9)), platz("b", ts(5, 9, 20)), platz("c", ts(5, 11)), platz("d", ts(5, 11, 20), kal="c2")]
        heute = dt.date(2027, 1, 4)
        d = AT.plaetze("", 3, True, dav=Dav(frei=frei), heute=heute)["plaetze"]
        self.assertEqual([p["id"] for p in d], ["a+b"])
        self.assertEqual((d[0]["time"], d[0]["minutes"], d[0]["double"]), ("09:00", 40, True))
        self.assertIn("09:00–09:40 · Doppeltermin", d[0]["label"])
        self.assertEqual(len(AT.plaetze("", 3, dav=Dav(frei=frei), heute=heute)["plaetze"]), 4)

    def test_format_der_wochenansicht_j140_8(self):
        frei = [platz("a", ts(5, 14))]
        x = AT.plaetze("", 3, dav=Dav(frei=frei), heute=dt.date(2027, 1, 4))["plaetze"][0]
        for k in ("id", "start", "label", "date", "day", "time", "weekday", "pm", "kw", "week", "doctor", "raster", "color", "minutes"):
            self.assertIn(k, x, k)
        self.assertEqual((x["date"], x["weekday"], x["pm"], x["kw"], x["week"]), ("2027-01-05", 2, True, 1, "2027-01"))

    def test_tage_geprueft(self):
        dav = Dav()
        hoch = AT.zeitraum(dav.cfg)[1]
        for falsch in (0, hoch + 1, "x"):
            with self.assertRaises(ValueError):
                AT.plaetze("", falsch, dav=dav)
        with self.assertRaises(ValueError):
            AT.plaetze("gibt-es-nicht", 3, dav=dav)
        self.assertEqual(AT.plaetze("", None, dav=dav, heute=dt.date(2027, 1, 4))["tage"], AT.zeitraum(dav.cfg)[0])


class Kalenderdatei(unittest.TestCase):
    def test_nur_zeit_ort_und_neutraler_titel(self):
        s = dict(platz("a", ts(5, 9)), doctor="Dr. Beispiel", title="Vorsorge:", pair=platz("b", ts(5, 9, 20)))
        text = AT.ics(s, ZONE, "ABC123", "Praxis Beispiel, Weg 1", "example.org").decode()
        self.assertIn("SUMMARY:Termin in der Praxis", text)
        self.assertIn("LOCATION:Praxis Beispiel\\, Weg 1", text)
        self.assertIn("DTEND:20270105T084000Z", text)
        for verboten in ("Dr. Beispiel", "Vorsorge"):
            self.assertNotIn(verboten, text)


class Buchen(unittest.TestCase):
    def setUp(self):
        self.kontakt = AT.kontakt
        AT.kontakt = lambda pid: dict(ERIKA)

    def tearDown(self):
        AT.kontakt = self.kontakt

    def test_doppeltermin_gebucht_und_im_journal(self):
        dav = Dav(frei=[platz("a", ts(5, 9)), platz("b", ts(5, 9, 20))])
        d = AT.buchen("99001", "a+b", ts(5, 9), "030 123456789", "", "Zusatzuntersuchung", dav=dav, jetzt=ts(1, 0))
        self.assertEqual([(i, w) for i, w, _ in dav.aenderungen], [("a", "hold"), ("b", "hold"), ("a", "book"), ("b", "book")])
        self.assertEqual(dav.aenderungen[2][2]["name"], "Muster, Erika")
        self.assertIn("Doppeltermin 1/2", dav.aenderungen[2][2]["note"])
        self.assertEqual(d["email"], "erika@example.org")
        with contextlib.closing(A.journal()) as db:
            row = db.execute("SELECT source, state, recipient FROM offer WHERE code=?", (d["code"],)).fetchone()
        self.assertEqual(tuple(row), ("anruf", "booked", ""))

    def test_zweite_haelfte_scheitert_erste_wird_frei(self):
        dav = Dav(frei=[platz("a", ts(5, 9)), platz("b", ts(5, 9, 20))], fehler_bei=("b", "hold"))
        with self.assertRaises(ValueError):
            AT.buchen("99001", "a+b", ts(5, 9), dav=dav)
        self.assertEqual([(i, w) for i, w, _ in dav.aenderungen], [("a", "hold"), ("b", "hold"), ("a", "release")])

    def test_vorschau_und_vergebener_platz(self):
        dav = Dav(frei=[platz("a", ts(5, 9))])
        dav.cfg["mode"] = "preview"
        with self.assertRaises(ValueError):
            AT.buchen("99001", "a", ts(5, 9), dav=dav)
        with self.assertRaises(ValueError):
            AT.buchen("99001", "x", ts(5, 9), dav=Dav(frei=[platz("a", ts(5, 9))]))


class Bestaetigen(unittest.TestCase):
    def test_mail_mit_kalenderdatei_und_absage_link(self):
        gesendet = []

        class Smtp:
            def __init__(self, *a, **kw):
                pass

            def starttls(self, **kw):
                pass

            def login(self, *a):
                pass

            def send_message(self, nachricht, **kw):
                gesendet.append((nachricht, kw))

            def close(self):
                pass
        dav = Dav(frei=[platz("a", ts(5, 9))])
        cfg = {"sender": "praxis@example.org", "host": "mail.example.org", "username": "praxis@example.org", "practice_name": "Praxis Beispiel"}
        alt = (A.smtplib, A.client, AT.kontakt, sys.modules["boxes"])
        A.smtplib = types.SimpleNamespace(SMTP=Smtp)
        A.client = lambda *a, **kw: dav
        AT.kontakt = lambda pid: dict(ERIKA)
        sys.modules["boxes"] = types.SimpleNamespace(use=lambda box: contextlib.nullcontext(),
                                                     credential=lambda n: json.dumps(cfg) if n == "config" else "geheim")
        try:
            code = AT.buchen("99001", "a", ts(5, 9), dav=dav, jetzt=ts(1, 0))["code"]
            d = AT.bestaetigen(code, "erika@example.org", "praxis@example.org")
        finally:
            A.smtplib, A.client, AT.kontakt, sys.modules["boxes"] = alt
        self.assertIn("erika@example.org", d["hinweis"])
        msg, kw = gesendet[0]
        self.assertEqual(kw["to_addrs"], ["erika@example.org"])
        msg = BytesParser(policy=policy.default).parsebytes(msg.as_bytes())
        text = msg.get_body(("plain",)).get_content()
        self.assertIn("05.01.2027 09:00", text)
        self.assertIn(code, msg.get_body(("html",)).get_content())
        anhang = [t for t in msg.iter_attachments() if t.get_filename() == "termin.ics"]
        self.assertEqual(len(anhang), 1)
        self.assertIn("SUMMARY:Termin in der Praxis", anhang[0].get_content() if isinstance(anhang[0].get_content(), str) else anhang[0].get_content().decode())
        with contextlib.closing(A.journal()) as db:
            self.assertEqual(db.execute("SELECT recipient FROM offer WHERE code=?", (code,)).fetchone()[0], "erika@example.org")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM receipt WHERE code=?", (code,)).fetchone()[0], 1)
        with self.assertRaises(ValueError):
            AT.bestaetigen("GIBTSNICHT", "erika@example.org", "praxis@example.org")



class Installation(unittest.TestCase):
    def test_jede_programmdatei_wird_installiert(self):
        """0.10.138: anruf_termine.py war im Paket, aber nicht in der Liste, die ins Release-Verzeichnis kopiert."""
        import re
        from pathlib import Path
        inst = Path(__file__).resolve().parents[1] / "installer"
        fuss = (inst / "fuss.sh").read_text(encoding="utf-8")
        kopiert = set(re.findall(r"[\w.-]+", next(l for l in fuss.splitlines() if l.startswith("for file in lesehilfe.json"))))
        geprueft = set(re.findall(r'"([\w.-]+)"', next(l for l in fuss.splitlines() if l.startswith('for name in ("reading.py"'))))
        johp = {"johp.py", "johp_web.py", "johp_stamm.py", "johp.html", "johp.js", "johp.css"}
        for name in (inst / "dateien.txt").read_text(encoding="utf-8").split():
            if name.endswith((".py", ".html", ".js", ".css")) and name not in johp | {"probe.py"}:
                self.assertIn(name, kopiert, name)
                self.assertIn(name, geprueft, name)


class Reihenfolge(unittest.TestCase):
    def test_akte_kartei_termine_warten_auf_die_dokumentliste(self):
        """0.10.139: Der Server kennt eine Person erst nach der Dokumentliste; Akte im Anruf-Tab blieb sonst leer."""
        from pathlib import Path
        js = (Path(__file__).resolve().parents[1] / "quelle" / "archiv.js").read_text(encoding="utf-8")
        for start, aufruf in (("async function akteLaden", 'rufen("akte"'), ("async function karteiLaden", 'rufen("kartei"')):
            teil = js[js.index(start):]
            self.assertLess(teil.index("listeAbwarten(pid)"), teil.index(aufruf), start)
        waehlen = js[js.index("function waehlen("):js.index("function waehlen(") + 3000]
        self.assertLess(waehlen.index("fertig: laden()"), waehlen.index("karteiLaden()"))
        self.assertIn("listeAbwarten(p.pid).then", waehlen)
        self.assertNotIn("ANRUF.an && neu", waehlen)          # J140 (14): Termine auch auf der Archiv-Seite

    def test_wochenansicht_gemeinsam_j140_12(self):
        from pathlib import Path
        q = Path(__file__).resolve().parents[1] / "quelle"
        self.assertIn("Wochen.bauen(", (q / "app.js").read_text(encoding="utf-8"))
        self.assertIn("Wochen.bauen(", (q / "archiv.js").read_text(encoding="utf-8"))
        self.assertNotIn("weeksBox", (q / "app.js").read_text(encoding="utf-8"))
        for html in ("index.html", "archiv.html"):
            t = (q / html).read_text(encoding="utf-8")
            self.assertLess(t.index("wochen.js"), t.index("app.js" if html == "index.html" else "archiv.js?"), html)

if __name__ == "__main__":
    unittest.main()
