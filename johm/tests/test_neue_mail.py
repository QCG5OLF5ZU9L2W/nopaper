#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests für J144 (neue Mail aus dem Mailarbeitsplatz). Modell, Spiegel, Archiv und Mailserver sind
Stellvertreter; nur erfundene Personen und Adressen."""
import base64
import contextlib
import sqlite3
import sys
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
        self.c = types.SimpleNamespace(append=lambda ordner, roh, flags=None: self.abgelegt.append(ordner))
        self.cfg = {"sender": "praxis@example.org", "host": "mail.example.org", "username": "praxis@example.org"}
        # Archiv und Spiegel als Stellvertreter
        self.module = {k: sys.modules.get(k) for k in ("archiv", "anruf_termine")}

        class Antwort:
            headers = {"Content-Type": "application/pdf"}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return b"%PDF-1.4 erfunden"
        import re
        sys.modules["archiv"] = types.SimpleNamespace(
            PID=re.compile(r"\d{1,12}"), KENNUNG=re.compile(r"[A-Za-z0-9_-]{8,64}"), einstellungen=lambda: {"adresse": "x"},
            dokumente=lambda pid: {"dokumente": [{"datum": "02.01.2027", "datum_text": "02.01.2027", "art": "Befund", "beschreibung": "",
                                                  "dateien": [{"kennung": "kennung0001", "endung": "PDF"}]}], "gekuerzt": False},
            datei_oeffnen=lambda k: Antwort())
        sys.modules["anruf_termine"] = types.SimpleNamespace(kontakt=lambda pid: {"email": "erika@example.org", "nachname": "Muster", "vorname": "Erika"})

    def tearDown(self):
        N.outbound, N.smtplib = self.alt
        for k, v in self.module.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    def p(self, **mehr):
        import uuid
        return dict({"aktion": str(uuid.uuid4()), "an": "erika@example.org", "betreff": "Ihr Befund", "text": "Guten Tag,\nanbei."}, **mehr)

    def test_senden_mit_pc_anhang_und_kopie_in_gesendet(self):
        d = N.senden(self.c, self.cfg, "geheim", self.p(dateien=[{"name": "Brief.pdf", "typ": "application/pdf",
                                                                    "daten": base64.b64encode(b"%PDF erfunden").decode()}]), Konflikt)
        self.assertIn("Kopie in Gesendet", d["notice"])
        self.assertEqual(self.abgelegt, ["Sent"])
        msg = BytesParser(policy=policy.default).parsebytes(self.gesendet[0][2])
        self.assertEqual([a.get_filename() for a in msg.iter_attachments()], ["Brief.pdf"])
        self.assertNotIn("KI", msg.get_body(("plain",)).get_content())     # J43 gilt nicht: ein Mensch sendet

    def test_gleicher_vorgang_nur_einmal(self):
        p = self.p()
        N.senden(self.c, self.cfg, "geheim", p, Konflikt)
        with self.assertRaises(Konflikt):
            N.senden(self.c, self.cfg, "geheim", p, Konflikt)
        self.assertEqual(len(self.gesendet), 1)

    def test_archiv_nur_an_die_adresse_im_spiegel(self):
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(an="jemand@example.org", person="99001", archiv=["kennung0001"]), Konflikt)
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(an="erika@example.org, jemand@example.org", person="99001", archiv=["kennung0001"]), Konflikt)
        with self.assertRaises(ValueError):   # veraltete Auswahl
            N.senden(self.c, self.cfg, "geheim", self.p(person="99001", archiv=["kennung9999"]), Konflikt)
        self.assertEqual(self.gesendet, [])
        N.senden(self.c, self.cfg, "geheim", self.p(person="99001", archiv=["kennung0001"]), Konflikt)
        msg = BytesParser(policy=policy.default).parsebytes(self.gesendet[0][2])
        self.assertEqual([a.get_filename() for a in msg.iter_attachments()], ["02.01.2027 Befund.pdf"])

    def test_grenzen(self):
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(betreff=""), Konflikt)
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(aktion="x"), Konflikt)
        gross = base64.b64encode(b"x" * (N.GRENZE + 1)).decode()
        with self.assertRaises(ValueError):
            N.senden(self.c, self.cfg, "geheim", self.p(dateien=[{"name": "gross.bin", "daten": gross}]), Konflikt)
        self.assertEqual(self.gesendet, [])


class Einbindung(unittest.TestCase):
    def test_groessere_anfrage_nur_fuer_compose_send(self):
        quelle = (T.ROOT / "quelle" / "desk.py").read_text(encoding="utf-8")
        self.assertIn('limit=neue_mail.KOERPER if req.path.endswith("/api/compose-send") else 192*1024', quelle)
        self.assertLess(quelle.index("limit=neue_mail.KOERPER"), quelle.index("if johp_web.mine(req.path)"))
        html = (T.ROOT / "quelle" / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index("app.js"), html.index("neuemail.js"))
        for id_ in ("newmail", "compose", "nm-an", "nm-text", "nm-senden", "nm-buch", "nm-archiv", "nm-pc", "nm-status"):
            self.assertIn(f'id="{id_}"', html)


if __name__ == "__main__":
    unittest.main()
