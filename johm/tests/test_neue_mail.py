#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests für J144 (neue Mail aus dem Mailarbeitsplatz). Modell, Spiegel, Archiv und Mailserver sind
Stellvertreter; nur erfundene Personen und Adressen."""
import sqlite3
import types
import unittest
from email import policy
from email.parser import BytesParser

import test_johm as T  # Umgebung von johm
import neue_mail as N  # noqa: E402


class Konflikt(Exception):
    pass


def fake_outbound():
    db = T.TMP / "neue_mail_test.sqlite3"

    def recipients(v):
        out = [a.strip() for a in str(v).split(",") if a.strip()]
        if not out or len(out) > 5:
            raise ValueError("Empfänger")
        return out
    return types.SimpleNamespace(recipients=recipients, forward_journal=lambda: sqlite3.connect(db),
                                 special=lambda c, flag, fb: "Sent")


class Entwurf(unittest.TestCase):
    def setUp(self):
        self.alt = N.reading
        self.antwort = {}
        N.reading = types.SimpleNamespace(query=lambda regel, daten, limit, schema=None: self.antwort)

    def tearDown(self):
        N.reading = self.alt

    def test_entwurf_aus_stichworten(self):
        self.antwort = {"betreff": "Ihr Befund", "text": "Guten Tag Erika Muster,\n\nIhr Befund liegt vor.\n\nFreundliche Grüße\nIhr Praxisteam"}
        d = N.entwurf("Befund liegt vor, Termin zur Besprechung", "Erika Muster")
        self.assertEqual(d["betreff"], "Ihr Befund")

    def test_erfundene_zahl_wird_verworfen(self):
        self.antwort = {"betreff": "Termin", "text": "Ihr Termin ist am 14.01. um 9 Uhr."}
        with self.assertRaises(ValueError):
            N.entwurf("bitte Termin vereinbaren")
        # steht die Zahl in den Stichworten, ist sie erlaubt
        self.antwort = {"betreff": "Termin", "text": "Ihr Termin am 14.01. bleibt."}
        self.assertIn("14.01.", N.entwurf("Termin 14.01. bleibt")["text"])

    def test_feinschliff_laesst_ziffern_gleich(self):
        self.antwort = {"text": "Ihr Termin ist am 15.01. um 10 Uhr."}
        self.assertEqual(N.feinschliff("ihr termin ist am 15.01. um 10 uhr")["text"], "Ihr Termin ist am 15.01. um 10 Uhr.")
        self.antwort = {"text": "Ihr Termin ist am 16.01. um 10 Uhr."}
        with self.assertRaises(ValueError):
            N.feinschliff("ihr termin ist am 15.01. um 10 uhr")
        self.antwort = {"text": "Ihr Termin ist am 15.01. um 10 Uhr. Bitte bringen Sie Ihre Karte, Ihren Ausweis, alle Befunde und gute Laune mit."}
        with self.assertRaises(ValueError):
            N.feinschliff("ihr termin ist am 15.01. um 10 uhr")


class Senden(unittest.TestCase):
    def setUp(self):
        self.gesendet, self.abgelegt = [], []
        test = self

        class Smtp:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def close(self):
                pass

            def starttls(self, **kw):
                pass

            def login(self, *a):
                pass

            def sendmail(self, von, an, roh):
                test.gesendet.append((von, an, roh))
                return {}
        self.alt = (N.outbound, N.smtplib)
        N.outbound = fake_outbound()
        N.smtplib = types.SimpleNamespace(SMTP=Smtp, SMTPAuthenticationError=OSError, SMTPRecipientsRefused=OSError,
                                          SMTPResponseException=OSError, SMTPNotSupportedError=OSError)
        self.c = types.SimpleNamespace(append=lambda ordner, roh, flags=None: self.abgelegt.append((ordner, roh)))
        self.cfg = {"sender": "praxis@example.org", "host": "mail.example.org", "username": "praxis@example.org"}
    def tearDown(self):
        N.outbound, N.smtplib = self.alt

    def p(self, **mehr):
        import uuid
        return dict({"aktion": str(uuid.uuid4()), "an": "erika@example.org", "betreff": "Ihr Befund", "text": "Guten Tag,\nanbei."}, **mehr)

    def test_senden_cc_bcc_und_kopie_in_gesendet(self):
        d = N.senden(self.c, self.cfg, "geheim", self.p(an="erika@example.org", cc="labor@example.org", bcc="chefin@example.org"), Konflikt)
        self.assertIn("An 3 Empfänger gesendet", d["notice"])
        von, an, roh = self.gesendet[0]
        self.assertEqual(an, ["erika@example.org", "labor@example.org", "chefin@example.org"])
        msg = BytesParser(policy=policy.default).parsebytes(roh)
        self.assertEqual(msg["Cc"], "labor@example.org")
        self.assertIsNone(msg["Bcc"])                                  # (16): nicht in der gesendeten Mail
        ablage = BytesParser(policy=policy.default).parsebytes(self.abgelegt[0][1])
        self.assertEqual(ablage["Bcc"], "chefin@example.org")          # aber in der Kopie in „Gesendet“
        self.assertNotIn("KI", msg.get_body(("plain",)).get_content())  # J43 gilt nicht: ein Mensch sendet

    def test_hoechstens_fuenf_und_keine_doppelten(self):
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(an="a@example.org, b@example.org", cc="c@example.org, d@example.org",
                                                         bcc="e@example.org, f@example.org"), Konflikt)
        N.senden(self.c, self.cfg, "geheim", self.p(an="a@example.org", cc="A@example.org", bcc="a@example.org"), Konflikt)
        self.assertEqual(self.gesendet[0][1], ["a@example.org"])

    def test_gleicher_vorgang_nur_einmal(self):
        p = self.p()
        N.senden(self.c, self.cfg, "geheim", p, Konflikt)
        with self.assertRaises(Konflikt):
            N.senden(self.c, self.cfg, "geheim", p, Konflikt)
        self.assertEqual(len(self.gesendet), 1)

    def test_anhaenge_nur_ueber_den_versand(self):
        with self.assertRaises(ValueError):          # (19): nie als Anhang an der Mail
            N.senden(self.c, self.cfg, "geheim", self.p(dateien=[{"name": "x.pdf", "daten": "eA=="}]), Konflikt)
        paket = {"links": ["https://versand.example.org/d?id=abc"], "bis": "20.12.2026 18:00", "abrufe": "einmal abrufbar",
                 "email": "erika@example.org"}
        with self.assertRaises(ValueError):          # (22): nur an die Adresse aus dem Spiegel
            N.senden(self.c, self.cfg, "geheim", self.p(an="jemand@example.org"), Konflikt, paket=paket)
        with self.assertRaises(ValueError):          # (22): Cc und Bcc leer
            N.senden(self.c, self.cfg, "geheim", self.p(cc="labor@example.org"), Konflikt, paket=paket)
        self.assertEqual(self.gesendet, [])
        N.senden(self.c, self.cfg, "geheim", self.p(), Konflikt, paket=paket)
        msg = BytesParser(policy=policy.default).parsebytes(self.gesendet[0][2])
        text = msg.get_body(("plain",)).get_content()
        self.assertIn("https://versand.example.org/d?id=abc", text)
        self.assertIn("20.12.2026 18:00", text)
        self.assertEqual(list(msg.iter_attachments()), [])

    def test_grenzen(self):
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(betreff=""), Konflikt)
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(aktion="x"), Konflikt)
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(an=""), Konflikt)
        self.assertEqual(self.gesendet, [])


class Ampel(unittest.TestCase):
    """J144 (27): der Punkt aus dem Posteingang zur gewählten Person oder zur Adresse in „An“."""

    def setUp(self):
        import datetime as dt
        import stamm
        self.S = stamm
        alt = (stamm.settings, stamm.connect)
        self.addCleanup(lambda: (setattr(stamm, "settings", alt[0]), setattr(stamm, "connect", alt[1])))
        stamm.settings = lambda: {"host": "db.example.org"}
        self.fragen = []
        zeile = ("Erika", "Muster", dt.date(1985, 3, 2), "Beispiel, Anna", dt.date(2026, 10, 12), dt.datetime(2026, 12, 12, 6, 0))
        test = self

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args=()):
                test.fragen.append(sql)
                self.rows = [zeile] if ("patid_ext" in sql or "email" in sql) else []

            def fetchall(self):
                return self.rows
        stamm.connect = lambda cfg: types.SimpleNamespace(cursor=lambda: Cursor(), close=lambda: None)

    def test_person_und_adresse(self):
        st = self.S.licht("", "99001")
        self.assertEqual((st["state"], st["visit"], st["via"]), ("found", "12.10.2026", "Auswahl in der neuen Mail"))
        self.assertTrue(any("patid_ext = %s" in q for q in self.fragen))
        st = self.S.licht("erika@example.org")
        self.assertEqual(st["state"], "found")
        self.assertEqual(self.S.licht(""), {})

    def test_nicht_erreichbar_ist_nie_nicht_gefunden(self):
        self.S.connect = lambda cfg: (_ for _ in ()).throw(OSError("weg"))
        self.assertEqual(self.S.licht("erika@example.org")["state"], "error")


class Einbindung(unittest.TestCase):
    def test_groessere_anfrage_nur_fuer_compose_send(self):
        quelle = (T.ROOT / "quelle" / "desk.py").read_text(encoding="utf-8")
        self.assertIn('limit=neue_mail.KOERPER if req.path=="/johm/archiv/api/hochladen" else 192*1024', quelle)
        self.assertLess(quelle.index("limit=neue_mail.KOERPER"), quelle.index("if johp_web.mine(req.path)"))
        html = (T.ROOT / "quelle" / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index("app.js"), html.index("neuemail.js"))
        js = (T.ROOT / "quelle" / "neuemail.js").read_text(encoding="utf-8")
        # J144 (31): ein Vorschlag sagt, dass nichts reserviert ist; (30): Buchen über die Route des Anruf-Tabs
        self.assertIn("die Termine sind noch nicht für Sie reserviert", js)
        for route in ("termine_vorhandene", "termine_plaetze", "termine_buchen", "termine_bestaetigen"):
            self.assertIn(f'"{route}"', js)
        self.assertIn("pointer-events:none", (T.ROOT / "quelle" / "style.css").read_text(encoding="utf-8"))   # 0.10.149
        # 0.10.152: die Liste wird nach „Aktualisieren“ ohne data-id gebaut – die neue Mail schließt bei jeder Zeile
        self.assertNotIn('closest("button[data-id]")', js)
        self.assertIn('zeile.parentElement !== el("list")', js)
        for id_ in ("newmail", "compose", "nm-an", "nm-cc", "nm-bcc", "nm-text", "nm-senden", "nm-buch", "nm-pc", "nm-status",
                    "nm-s-verlauf", "nm-s-doks", "nm-s-kartei", "nm-s-pc", "nm-ergebnis", "schein", "nm-ampel",
                    "nm-s-termine", "nm-termine"):
            self.assertIn(f'id="{id_}"', html)


if __name__ == "__main__":
    unittest.main()
