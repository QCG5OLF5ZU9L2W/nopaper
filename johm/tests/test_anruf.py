#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests für J136 (Anruf-Tab). Telefonanlage und Spiegel sind Stellvertreter; nur erfundene Nummern und Personen."""
import asyncio
import contextlib
import io
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "quelle")]
sys.modules.setdefault("appointments", types.SimpleNamespace(settings=lambda: {}))
import anruf  # noqa: E402

ERIKA = {"pid": "99001", "nachname": "Muster", "vorname": "Erika", "titel": "", "geb": "12.03.1984", "besuch": "",
         "arzt": "", "versicherung": "", "schein": ""}
RUF = "+49301234567"


def lauf(coro):
    return asyncio.run(coro)


def zentrale(personen=(ERIKA,)):
    gesucht, vorbereitet = [], []

    def suchen(n):
        gesucht.append(n)
        return list(personen)

    def vorbereiten(pid):
        vorbereitet.append(pid)
        return {"eintraege": [], "stand": None, "fehlt": ""}
    z = anruf.Zentrale(suchen=suchen, vorbereiten=vorbereiten)
    return z, gesucht, vorbereitet


def klingeln(n, lid="L1", nummer=RUF):
    return {"Event": "DialBegin", "Linkedid": lid, "Uniqueid": lid, "CallerIDNum": nummer,
            "DestChannel": f"PJSIP/{n}-0000001{n[-1]}"}


def ende(n, status, lid="L1"):
    return {"Event": "DialEnd", "Linkedid": lid, "Uniqueid": lid, "DialStatus": status,
            "DestChannel": f"PJSIP/{n}-0000001{n[-1]}"}


class Nebenstelle(unittest.TestCase):
    def test_kanaele(self):
        self.assertEqual(anruf.nebenstelle("PJSIP/21-0000001a"), "21")
        self.assertEqual(anruf.nebenstelle("SIP/305-00000002"), "305")
        self.assertEqual(anruf.nebenstelle("Local/22@from-queue-00000003;1"), "22")
        self.assertEqual(anruf.nebenstelle("PJSIP/telekom-trunk-00000004"), "")
        self.assertEqual(anruf.nummer_zeigen("anonymous"), "")


class Gruppenruf(unittest.TestCase):
    """J136 (4), (5): klingeln bei allen ohne Namen, die Person nur an der Nebenstelle, die annimmt."""

    def setUp(self):
        self.z, self.gesucht, self.vorbereitet = zentrale()
        self.aus = io.StringIO()
        self.addCleanup(contextlib.ExitStack().close)

    def ereignisse(self, *es):
        async def los():
            for e in es:
                await self.z.ereignis(e)
        with contextlib.redirect_stdout(self.aus):
            lauf(los())

    def test_annehmen_in_derselben_sekunde_ist_ein_neuer_zustand(self):
        """0.10.140: Klingeln und Annehmen in derselben Sekunde – der Tab erkennt das Gespräch an der laufenden Nummer."""
        self.ereignisse(klingeln("21"))
        vorher = self.z.zustand("21")
        self.ereignisse(ende("21", "ANSWER"))
        nachher = self.z.zustand("21")
        self.assertEqual(nachher["zustand"], "gespraech")
        self.assertGreater(nachher["folge"], vorher["folge"])
        js = (ROOT / "quelle" / "archiv.js").read_text(encoding="utf-8")
        self.assertIn("ANRUF.letzt.folge !== d.folge", js)
        self.assertNotIn("ANRUF.letzt.zeit !== d.zeit", js)

    def test_klingeln_ohne_namen_und_vorbereitet(self):
        self.ereignisse(klingeln("21"), klingeln("22"))
        for n in ("21", "22"):
            z = self.z.zustand(n)
            self.assertEqual(z["zustand"], "klingelt")
            self.assertNotIn("personen", z)
            self.assertNotIn("nummer", z)
        self.assertEqual(self.gesucht, [RUF])                    # einmal je Anruf, nicht je Nebenstelle
        self.assertEqual(self.vorbereitet, ["99001"])
        self.assertIsNotNone(self.z.vorrat_holen("99001"))
        self.assertIsNone(self.z.vorrat_holen("99001"))         # nur einmal

    def test_dokumente_beim_klingeln_einmal_je_anruf_j138(self):
        doks = []

        async def vorbereiten(pid):
            doks.append(pid)
        self.z.doks_vorbereiten = vorbereiten

        async def los():
            for e in (klingeln("21"), klingeln("22")):
                await self.z.ereignis(e)
            await asyncio.sleep(0)
        with contextlib.redirect_stdout(self.aus):
            lauf(los())
        self.assertEqual(doks, ["99001"])

    def test_dokumente_nicht_bei_mehreren_personen_j138(self):
        z, _g, _v = zentrale(personen=(ERIKA, {**ERIKA, "pid": "99002"}))
        doks = []

        async def vorbereiten(pid):
            doks.append(pid)
        z.doks_vorbereiten = vorbereiten

        async def los():
            await z.ereignis(klingeln("21"))
            await asyncio.sleep(0)
        with contextlib.redirect_stdout(self.aus):
            lauf(los())
        self.assertEqual(doks, [])

    def test_fehler_beim_vorbereiten_nur_im_protokoll_j138(self):
        async def kaputt(pid):
            raise OSError("weg")
        self.z.doks_vorbereiten = kaputt

        async def los():
            await self.z.ereignis(klingeln("21"))
            await asyncio.sleep(0.01)
        with contextlib.redirect_stdout(self.aus):
            lauf(los())
        self.assertIn("vorbereiten dokumente", self.aus.getvalue())
        self.assertNotIn("99001", self.aus.getvalue())
        self.assertEqual(self.z.zustand("21")["zustand"], "klingelt")

    def test_annehmen_nur_an_einer_nebenstelle(self):
        self.ereignisse(klingeln("21"), klingeln("22"), ende("22", "ANSWER"), ende("21", "CANCEL"))
        an, nicht = self.z.zustand("22"), self.z.zustand("21")
        self.assertEqual(an["zustand"], "gespraech")
        self.assertEqual(an["personen"], [ERIKA])
        self.assertEqual(an["nummer"], RUF)
        self.assertEqual(nicht["zustand"], "ruhe")
        self.assertNotIn("personen", nicht)

    def test_auflegen_behaelt_person(self):
        self.ereignisse(klingeln("21"), ende("21", "ANSWER"),
                        {"Event": "Hangup", "Linkedid": "L1", "Uniqueid": "L1-b", "Channel": "PJSIP/21-0000001a"},
                        {"Event": "Hangup", "Linkedid": "L1", "Uniqueid": "L1", "Channel": "PJSIP/telekom-00000009"})
        z = self.z.zustand("21")
        self.assertEqual(z["zustand"], "aufgelegt")
        self.assertEqual(z["personen"], [ERIKA])
        self.assertEqual(self.z.anrufe, {})

    def test_niemand_nimmt_ab(self):
        self.ereignisse(klingeln("21"), ende("21", "NOANSWER"),
                        {"Event": "Hangup", "Linkedid": "L1", "Uniqueid": "L1", "Channel": "PJSIP/telekom-00000009"})
        self.assertEqual(self.z.zustand("21")["zustand"], "ruhe")

    def test_mehrdeutig_und_unbekannt(self):
        self.z, *_ = zentrale(personen=(ERIKA, dict(ERIKA, pid="99002", vorname="Clara")))
        self.ereignisse(klingeln("21"), ende("21", "ANSWER"))
        self.assertEqual(len(self.z.zustand("21")["personen"]), 2)
        self.z, self.gesucht, _ = zentrale(personen=())
        self.ereignisse(klingeln("21", nummer="anonymous"), ende("21", "ANSWER"))
        z = self.z.zustand("21")
        self.assertEqual((z["personen"], z["nummer"], self.gesucht), ([], "", []))   # nichts gesucht

    def test_abonnent_bekommt_aenderungen(self):
        async def los():
            q = self.z.abonnieren("21")
            erst = q.get_nowait()
            await self.z.ereignis(klingeln("21"))
            await self.z.ereignis(ende("21", "ANSWER"))
            return erst, q.get_nowait(), q.get_nowait()
        with contextlib.redirect_stdout(self.aus):
            erst, a, b = lauf(los())
        self.assertEqual([erst["zustand"], a["zustand"], b["zustand"]], ["ruhe", "klingelt", "gespraech"])

    def test_protokoll_ohne_nummer_und_namen(self):
        self.ereignisse(klingeln("21"), ende("21", "ANSWER"))
        text = self.aus.getvalue()
        for geheim in (RUF, "1234567", "Muster", "99001"):
            self.assertNotIn(geheim, text)
        self.assertIn("Anruf: angenommen · Nebenstelle 21 · Treffer 1", text)

    def test_vorrat_laeuft_ab(self):
        t = [1000.0]
        z = anruf.Zentrale(suchen=lambda n: [ERIKA], vorbereiten=lambda pid: {"eintraege": []}, jetzt=lambda: t[0])
        with contextlib.redirect_stdout(self.aus):
            lauf(z.ereignis(klingeln("21")))
        t[0] += anruf.VORBEREITET_S + 1
        z.aufraeumen()
        self.assertEqual(z.vorrat, {})


class Anlage(unittest.TestCase):
    """AMI: anmelden, Ereignisse lesen, falsches Kennwort."""

    def strom(self, text):
        r = asyncio.StreamReader()
        r.feed_data(text.encode())
        r.feed_eof()
        return r

    def test_verbinden_liest_ereignisse(self):
        z, *_ = zentrale()
        geschrieben = []

        class S:
            def write(self, b): geschrieben.append(b)
            async def drain(self): pass
            def close(self): pass

        async def oeffnen(host, port):
            self.assertEqual((host, port), ("anlage.test", 5038))
            return self.strom("Asterisk Call Manager/7.0.3\r\nResponse: Success\r\nMessage: Authentication accepted\r\n\r\n"
                              "Event: DialBegin\r\nLinkedid: L1\r\nUniqueid: L1\r\nCallerIDNum: " + RUF
                              + "\r\nDestChannel: PJSIP/21-00000001\r\n\r\n"), S()
        cfg = {"host": "anlage.test", "port": 5038, "benutzer": "johm"}
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(ConnectionError):
                lauf(anruf.verbinden(cfg, "geheim", z, oeffnen))
        self.assertEqual(z.zustand("21")["zustand"], "klingelt")
        self.assertIn(b"Action: Login", b"".join(geschrieben))
        self.assertNotIn(b"Originate", b"".join(geschrieben))   # nur Login, nie eine Aktion an der Anlage
        self.assertFalse(z.verbunden)

    def test_falsches_kennwort(self):
        z, *_ = zentrale()

        class S:
            def write(self, b): pass
            async def drain(self): pass
            def close(self): pass

        async def oeffnen(host, port):
            return self.strom("Asterisk Call Manager/7.0.3\r\nResponse: Error\r\nMessage: Authentication failed\r\n\r\n"), S()
        with self.assertRaises(PermissionError):
            lauf(anruf.verbinden({"host": "a", "port": 1, "benutzer": "b"}, "x", z, oeffnen))


class Spiegel(unittest.TestCase):
    def test_personen_zur_nummer(self):
        gefragt = []

        class C:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def execute(self, sql, args): gefragt.append((sql, args))
            def fetchall(self):
                return [("99001", "Muster", "Erika", "", "", None, None, None, None)]

        class V:
            def cursor(self): return C()
            def close(self): pass
        alt = anruf.stamm.settings
        self.addCleanup(lambda: setattr(anruf.stamm, "settings", alt))
        anruf.stamm.settings = lambda: {"host": "spiegel.test"}
        p = anruf.personen_zur_nummer("030 1234567", verbinden=lambda cfg: V())
        self.assertEqual(p[0]["pid"], "99001")
        self.assertEqual(gefragt[0][1], ("+49301234567",))
        self.assertIn("p.geloescht = 0", gefragt[0][0])
        self.assertEqual(anruf.personen_zur_nummer(""), [])

    def test_einstellung(self):
        alt = anruf.appointments.settings
        self.addCleanup(lambda: setattr(anruf.appointments, "settings", alt))
        anruf.appointments.settings = lambda: {"anruf": {"host": "anlage.test", "benutzer": "johm", "nebenstellen": [
            {"nummer": "21", "name": "Empfang links"}, {"nummer": "x1"}, "kaputt"]}}
        cfg = anruf.einstellung()
        self.assertEqual(cfg["nebenstellen"], [{"nummer": "21", "name": "Empfang links"}])
        self.assertEqual(cfg["port"], 5038)


if __name__ == "__main__":
    unittest.main()
