#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests. Ein Fake-Server spielt paperless-REST-API und Ollama, OCR wird simuliert.
Es werden ausschliesslich synthetische Musterdaten verwendet."""
import copy
import datetime as dt
from decimal import Decimal
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
from nopaper import config, invoice, llm, ocr  # noqa: E402
from nopaper.main import _paperless_skript  # noqa: E402
from nopaper.paperless import Voruebergehend  # noqa: E402
from nopaper.pipeline import Nopaper  # noqa: E402

RECHNUNG_TEXT = """Praxis Dr. Beispiel  Hauptstr. 1  10115 Berlin
Steuernummer 12/345/67890
Rechnuug Nr. RE-2026-0815     Datum 03.11.2026
Leistungen lt. Anlage
Summe netto 1.234,56 EUR
Steuerfrei nach § 4 Nr. 14 UStG
Rechnungsbetrag 1.234,56 EUR
IBAN DE89 3704 0044 0532 0130 00"""

POSITIONEN_TEXT = """
Pos Art-Nr. Bezeichnung               Menge          Einzelpreis   Gesamtpreis
  1 4711    Musterhandschuhe Nitril   2 Packung      400,0000 EUR  800,0000 EUR
            1 Packung = 100 Stück
  2 4712    Musterpapier weiss        1 Karton       434,5600 EUR  434,5600 EUR
"""
POSITIONEN = [
    {"pos": "1", "artikelnummer": "4711", "bezeichnung": "Musterhandschuhe Nitril", "menge": "2",
     "einheit": "Packung", "inhalt": "100 Stück", "einzelpreis": "400,0000", "gesamtpreis": "800,0000",
     "steuersatz": None},
    {"pos": "2", "artikelnummer": "4712", "bezeichnung": "Musterpapier weiss", "menge": "1", "einheit": "Karton",
     "inhalt": None, "einzelpreis": "434,5600", "gesamtpreis": "434,5600", "steuersatz": None},
]

ZBERICHT_TEXT = """Musterpay Limited                                   19.11.2026
Zahlungsbericht
Kundennummer: MUSTER1    Berichtszeitraum: 18-11-2026
Verarbeitete Kartenzahlungen  €295.36   Bearbeitungsgebuehren  €3.33   Abzuege  €0.00
Ausgezahlter Betrag  €237.03   Auszuzahlen  €55.00
"""

MAHNUNG_TEXT = """Musterkasse des Landes                 Datum: 04.03.2026
Bankverbindung: IBAN: DE89 3704 0044 0532 0130 00
Kassenzeichen:  0912340001234
MAHNUNG
Aktenzeichen:   7 A 1234/26 MS
Die Forderung war am 02.02.2026 faellig.
Hauptforderung:   341,00 EUR      bereits gezahlt:   0,00 EUR
Mahnung:            5,00 EUR      noch zu zahlen:  346,00 EUR
"""

LADUNG_TEXT = """Verwaltungsgericht Musterstadt
Musterallee 1, 12345 Musterstadt                      Musterstadt, 12.11.2026
Az.: 7 A 1234/26 MS
                              Ladung
                   (Zum Termin bitte mitbringen!)
Sehr geehrte Frau Mustermann,

Termin zur muendlichen Verhandlung vor der Einzelrichterin wird anberaumt auf

            Freitag, den 15.01.2027, 11:00 Uhr, Sitzungssaal V

Zu diesem Termin werden Sie hiermit geladen.
"""

# Rechnung, deren Nummer von Hand hinter "RE-Nr." eingetragen ist: die Texterkennung liest sie nicht
HANDNR_TEXT = RECHNUNG_TEXT.replace("Rechnuug Nr. RE-2026-0815", "Rechnung   RE-Nr. ..............")

BRIEF_TEXT = "Sehr geehrte Damen und Herreu,\nanbei die Unterlagen vom 12.10.2026.\nMit freundlichen Gruessen"

LLM_RECHNUNG = {
    "document_type": "rechnung", "invoice_number": "RE-2026-0815", "issue_date": "2026-11-03",
    "delivery_date": None, "due_date": "2026-12-03", "currency": "EUR",
    "seller": {"name": "Praxis Dr. Beispiel", "street": "Hauptstr. 1", "postcode": "10115", "city": "Berlin",
               "country_code": "DE", "vat_id": None, "tax_number": "12/345/67890"},
    "payment": {"iban": "DE89 3704 0044 0532 0130 00", "bic": None, "reference": "RE-2026-0815"},
    "totals": {"net_total": 1234.56, "tax_total": 0, "gross_total": 1234.56, "prepaid": None,
               "amount_due": 1234.56},
    "vat_breakdown": [{"rate": 0, "basis": 1234.56, "tax": 0,
                       "exemption_reason": "Steuerfrei nach § 4 Nr. 14 UStG"}],
}

TAGS = ["Rechnung", "Eingangsrechnung", "Scan", "nopaper prüfen", "nopaper Rechnung",
        "Bewirtung", "Kassenbon", "Versicherung", "Behörde", "totext"]
FELDER = {"Erkannt: Rechnungsnummer": "string", "Erkannt: Rechnungsdatum": "date", "Zahlungsziel": "date",
          "Erkannt: Rechnungssteller": "string", "Erkannt: Betrag brutto": "monetary",
          "Erkannt: Betrag netto": "monetary", "Erkannt: Steuer_High": "monetary",
          "Erkannt: Steuer_Low": "monetary", "Erkannt: Zahlbetrag": "monetary", "Erkannt: Skonto": "string",
          "IBAN": "string", "Erkannt: Belegart": "string", "Erkannt: Verwendungszweck": "string",
          "Erkannt: Sidecar": "longtext", "Erkannt: Termin": "date", "Erkannt: Terminzeit": "string",
          "Erkannt: Gebühren": "monetary", "Erkannt: Aktenzeichen": "string", "Erkannt: Barcode": "string", "Erkannt: QR-Code": "longtext"}


class Welt:
    """Zustand des Fake-paperless und Steuerung des Fake-Ollama."""
    def reset(self):
        self.tags = {i + 1: n for i, n in enumerate(TAGS)}
        self.felder = {i + 1: (n, t) for i, (n, t) in enumerate(FELDER.items())}
        self.docs, self.tasks, self.next_id = {}, {}, 100
        self.uploads = 0
        self.dateinamen = []
        self.einordnung = "rechnung"
        self.positionen = []
        self.zahlungsbericht = {}
        self.kontexte = []
        self.extraktion = LLM_RECHNUNG
        self.bild_extraktion = None
        self.glaettung_kaputt = False
        self.llm_calls = []
        self.patches = []                 # (Dokument-ID, geaenderte Schluessel) je PATCH
        self.feldabfrage = "ok"           # ok | 400 (aeltere paperless-Fassung ohne custom_field_query)
        # nachgebautes kumero (Buchhaltung): Verhalten und Mitschnitt
        self.kumero_modus = "ok"          # ok | 503 | 422 | 401 | 404 | 429 | langsam | falscher_hash
        self.kumero_status_modus = "ok"   # ok | 401 | 404 | 503 | nicht_bereit
        self.kumero_anfragen = []         # (Methode, Pfad, Kopfzeilen als dict, Koerper)
        self.kumero_bekannt = {}          # paperless_id -> sha256


W = Welt()


class Handler(BaseHTTPRequestHandler):
    def _send(self, obj, ctype="application/json", code=200):
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass  # der Client hat wegen Zeitueberschreitung schon aufgelegt

    def _body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def log_message(self, *a):
        pass

    def _kumero(self, methode):
        body = self._body() if methode == "PUT" else b""
        kopf = {k.lower(): v for k, v in self.headers.items()}
        W.kumero_anfragen.append((methode, self.path, kopf, body))
        if kopf.get("authorization") != "Bearer kmr_testtoken":
            return self._send({"detail": "unauthorized"}, code=401)
        if self.path.endswith("/belegeingang/status"):
            m = W.kumero_status_modus
            if m == "ok":
                return self._send({"bereit": True})
            if m == "nicht_bereit":
                return self._send({"bereit": False})
            return self._send({}, code=int(m))
        m = W.kumero_modus
        if m == "langsam":
            time.sleep(1.5)
            m = "ok"
        if m == "503":
            return self._send({}, code=503)
        if m in ("401", "404"):
            return self._send({}, code=int(m))
        if m == "429":
            self.send_response(429)
            self.send_header("Retry-After", "30")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if m == "422":
            return self._send({"type": "about:blank", "code": "sidecar.pflichtangabe"},
                              ctype="application/problem+json", code=422)
        pid = int(self.path.rsplit("/", 1)[1])
        sha = hashlib.sha256(body).hexdigest()
        if m == "falscher_hash":
            return self._send({"ergebnis": "angelegt", "paperless_id": pid, "sha256": "0" * 64}, code=201)
        if W.kumero_bekannt.get(pid) == sha:
            return self._send({"ergebnis": "unveraendert", "paperless_id": pid, "sha256": sha})
        neu = pid not in W.kumero_bekannt
        W.kumero_bekannt[pid] = sha
        self._send({"ergebnis": "angelegt" if neu else "ersetzt", "paperless_id": pid, "sha256": sha},
                   code=201 if neu else 200)

    def do_PUT(self):
        if self.path.startswith("/m/"):
            return self._kumero("PUT")
        self._send({}, code=404)

    def do_GET(self):
        if self.path.startswith("/m/"):
            return self._kumero("GET")
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path == "/api/tags":  # Ollama
            return self._send({"models": [{"name": "qwen3.5:9b"}, {"name": "qwen3-vl:8b-instruct"},
                                          {"name": "qwen3.5:4b"}]})
        assert self.headers["Authorization"] == "Token testtoken"
        if u.path == "/api/tags/":
            return self._send({"next": None, "results": [{"id": i, "name": n} for i, n in W.tags.items()]})
        if u.path == "/api/custom_fields/":
            return self._send({"next": None, "results": [{"id": i, "name": n, "data_type": t}
                                                         for i, (n, t) in W.felder.items()]})
        if u.path == "/api/tasks/":
            if "task_id" not in q:
                return self._send(list(W.tasks.values())[-5:])
            t = W.tasks.get(q["task_id"])
            return self._send([t] if t else [])
        if u.path == "/api/documents/" and "custom_field_query" in q:
            if W.feldabfrage != "ok":
                return self._send({"detail": "unbekannter Filter"}, code=400)
            abfrage = json.loads(q["custom_field_query"])
            # wie das echte paperless: nur [Feld, Operator, Wert] mit einem bekannten Operator, sonst HTTP 400
            if len(abfrage) != 3 or abfrage[1] not in ("exact", "icontains", "istartswith", "iendswith"):
                return self._send({"custom_field_query": ["Invalid custom field query expression"]}, code=400)
            fid, op, wert = abfrage

            def passt(d):
                v = str({f["field"]: f.get("value") for f in d.get("custom_fields") or []}.get(fid, ""))
                return v == str(wert) if op == "exact" else str(wert).lower() in v.lower()
            return self._send({"next": None, "results": [{"id": i, "custom_fields": d["custom_fields"]}
                                                         for i, d in sorted(W.docs.items()) if passt(d)]})
        if u.path == "/api/documents/":
            tid = int(q["tags__id__all"])
            return self._send({"next": None, "results": [{"id": i} for i, d in sorted(W.docs.items())
                                                         if tid in d["tags"]]})
        p = u.path.rstrip("/").split("/")
        d = W.docs.get(int(p[3]))
        if d is None:
            return self._send({"detail": "not found"}, code=404)
        if len(p) == 4:
            return self._send({k: d[k] for k in ("id", "content", "tags", "custom_fields", "owner")})
        if p[4] == "metadata":
            return self._send({"original_checksum": hashlib.md5(d["original"]).hexdigest(),
                               "archive_checksum": hashlib.md5(d["archive"]).hexdigest(),
                               "has_archive_version": True, "original_mime_type": "application/pdf"})
        if p[4] == "download":
            return self._send(d["original"] if q.get("original") == "true" else d["archive"], "application/pdf")
        self._send({}, code=404)

    def do_POST(self):
        body = self._body()
        if self.path == "/api/chat":
            return self._ollama(json.loads(body))
        assert self.path == "/api/documents/post_document/"
        W.uploads += 1
        boundary = self.headers["Content-Type"].split("boundary=")[1].encode()
        tags, datei = [], None
        for part in body.split(b"--" + boundary):
            if b'name="tags"' in part:
                tags.append(int(part.split(b"\r\n\r\n", 1)[1].strip()))
            if b'name="document"' in part:
                datei = part.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
                W.dateinamen.append(re.search(rb'filename="([^"]*)"', part).group(1).decode("utf-8"))
        task = str(uuid.uuid4())
        md5 = hashlib.md5(datei).hexdigest()
        if any(hashlib.md5(d["original"]).hexdigest() == md5 for d in W.docs.values()):
            W.tasks[task] = {"task_id": task, "status": "FAILURE", "related_document": None,
                             "result": "Not consuming x: It is a duplicate of y"}
        else:
            W.next_id += 1
            W.docs[W.next_id] = {"id": W.next_id, "content": "paperless-ocr", "tags": tags, "custom_fields": [],
                                 "owner": 7, "original": datei, "archive": b"ARCHIV" + datei}
            W.tasks[task] = {"task_id": task, "status": "SUCCESS", "related_document": str(W.next_id), "result": "ok"}
        self._send(task)

    def do_PATCH(self):
        body = json.loads(self._body())
        doc = W.docs[int(self.path.rstrip("/").split("/")[3])]
        W.patches.append((doc["id"], sorted(body)))
        doc.update({k: v for k, v in body.items() if k in ("content", "tags", "custom_fields", "owner", "title", "created")})
        self._send({"id": doc["id"]})

    def _ollama(self, req):
        if req["messages"][0]["role"] == "template":  # NuExtract3
            W.llm_calls.append((req["model"], "nuextract", bool(req["messages"][-1].get("images"))))
            ans = copy.deepcopy(W.extraktion)
            ans["kategorie"] = [W.einordnung]
            ans["seller"]["country_code"] = "Deutschland"
            ans["issue_date"] = ans["issue_date"] + "T00:00:00"
            return self._send({"message": {"role": "assistant",
                                           "content": "```json\n" + json.dumps(ans) + "\n```"}})
        system = req["messages"][0]["content"]
        user = req["messages"][1]["content"]
        W.llm_calls.append((req["model"], system[:20], bool(req["messages"][1].get("images"))))
        W.kontexte.append((req["model"], system[:14], req["options"]["num_ctx"]))
        if system.startswith("Du liest die Summen"):
            ans = W.zahlungsbericht
        elif system.startswith("Du liest die Positionen"):
            ans = {"positionen": W.positionen}
        elif system.startswith("Du korrigierst"):
            t = user.replace("Rechnuug", "Rechnung").replace("Herreu", "Herren")
            if W.glaettung_kaputt:
                t = t.replace("1.234,56", "1.234,59")
            ans = {"text": t}
        elif req["messages"][1].get("images"):
            ans = W.bild_extraktion or W.extraktion
        else:  # kombinierte Analyse: Kategorie + Rechnungsdaten
            ans = dict(W.extraktion, kategorie=W.einordnung, sicherheit=0.9)
        self._send({"message": {"role": "assistant", "content": json.dumps(ans)}})


def fake_ocr(original: Path, workdir: Path, sprache: str = "deu") -> str:
    data = original.read_bytes()
    if b"UMLADUNG" in data:
        return ("Umladung\nDer Termin vom 10.12.2026, 10:00 Uhr wird aufgehoben.\n"
                "Neuer Termin: 15.01.2027, 11:00 Uhr, Saal 2\n")
    if b"LADUNG" in data:
        return LADUNG_TEXT
    if b"MAHNUNG" in data:
        return MAHNUNG_TEXT
    if b"ZBERICHT" in data:
        return ZBERICHT_TEXT
    if b"POSRECHNUNG" in data:
        return RECHNUNG_TEXT + POSITIONEN_TEXT
    if b"HANDNR" in data:
        return HANDNR_TEXT
    return RECHNUNG_TEXT if b"RECHNUNG" in data else (BRIEF_TEXT if b"BRIEF" in data else "")


class NopaperTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        W.reset()
        self.tmp = Path(tempfile.mkdtemp())
        d = json.loads((ROOT / "config.example.json").read_text())
        d["paperless"]["url"] = self.base
        d["paperless"]["token_datei"] = str(self.tmp / "token")
        (self.tmp / "token").write_text("testtoken\n")
        d["basisverzeichnis"] = str(self.tmp)
        d["eingang"] = {"rechnungen": str(self.tmp / "ein/rechnungen"), "dokumente": str(self.tmp / "ein/dokumente"),
                        "fehler": str(self.tmp / "fehler")}
        d["ausgang"]["rechnungsdaten"] = str(self.tmp / "aus")
        d["empfaenger"] = "Test Klinik GmbH"
        d["modelle"]["ollama_url"] = self.base
        d["eingang_ruhezeit_s"] = 0
        (self.tmp / "config.json").write_text(json.dumps(d))
        for p in ("ein/rechnungen", "ein/dokumente"):
            (self.tmp / p).mkdir(parents=True)
        self.cfg = config.load(self.tmp / "config.json")
        self.np = Nopaper(self.cfg, ocr_text=fake_ocr, seite_als_bild=lambda o, w: "QklMRA==",
                          zweite_lesung=lambda o, w, s="deu": "")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def scan(self, ordner, name, inhalt: bytes):
        f = self.tmp / "ein" / ordner / name
        f.write_bytes(inhalt)
        os.utime(f, (time.time() - 60, time.time() - 60))
        return f

    def tagnamen(self, doc_id):
        return {W.tags[t] for t in W.docs[doc_id]["tags"]}

    def note(self, doc_id):
        root = ET.parse(self.tmp / "aus" / f"{doc_id:07d}.xml").getroot()
        c = root.find(".//{%s}IncludedNote/{%s}Content" % (invoice.NS["ram"], invoice.NS["ram"])).text
        return root, dict(l.split("=", 1) for l in c.splitlines()[1:])

    # ------------------------------------------------------------------ Tests
    def test_rechnung_komplett(self):
        orig = b"%PDF-1.4 RECHNUNG scan 1"
        f = self.scan("rechnungen", "scan_0001.pdf", orig)
        self.np.ein_durchlauf()
        self.assertFalse(f.exists(), "Eingang muss nach Erfolg geloescht sein")
        self.assertEqual(list((self.tmp / "arbeit").glob("*.pdf")), [])
        doc_id = max(W.docs)
        doc = W.docs[doc_id]
        self.assertEqual(doc["original"], orig, "Original muss unveraendert hochgeladen werden")
        self.assertEqual(self.tagnamen(doc_id), {"Rechnung", "Eingangsrechnung"})
        self.assertIn("Rechnung Nr.", doc["content"])            # geglaettet
        self.assertNotIn("Rechnuug", doc["content"])
        self.assertIsNone(doc["owner"])                           # nicht dem API-Benutzer gehoeren lassen
        felder = {W.felder[f["field"]][0]: f["value"] for f in doc["custom_fields"]}
        self.assertEqual(felder["Erkannt: Rechnungsnummer"], "RE-2026-0815")
        self.assertEqual(felder["Erkannt: Betrag brutto"], "EUR1234.56")
        self.assertEqual(felder["Erkannt: Rechnungsdatum"], "2026-11-03")
        self.assertNotIn("Erkannt: Steuer_High", felder)  # steuerfreier Beleg: Felder bleiben leer, nicht 0
        self.assertNotIn("Erkannt: Steuer_Low", felder)
        self.assertEqual(felder["Erkannt: Zahlbetrag"], "EUR1234.56")
        self.assertNotIn("Erkannt: Skonto", felder)
        self.assertEqual(doc["title"], "2026-11-03 Praxis Dr. Beispiel 1234,56 EUR")
        self.assertEqual(W.dateinamen[-1], "2026-11-03 Praxis Dr. Beispiel 1234,56 EUR.pdf")
        root, note = self.note(doc_id)
        self.assertEqual(note["paperless-document-id"], str(doc_id))
        self.assertEqual(note["sha256-original"], hashlib.sha256(orig).hexdigest())
        self.assertEqual(note["sha256-archiv"], hashlib.sha256(b"ARCHIV" + orig).hexdigest())
        self.assertEqual(note["quelle"], "scanner")
        self.assertEqual(note["pruefstatus"], "ok", note.get("pruefhinweise"))
        ram = "{%s}" % invoice.NS["ram"]
        self.assertEqual(root.find(f".//{ram}BuyerTradeParty/{ram}Name").text, "Test Klinik GmbH")
        self.assertEqual(W.uploads, 1)
        # Datenminimierung: Empfaenger wird nicht abgefragt
        self.assertNotIn("buyer", invoice.build_schema(False)["properties"])

    def test_nuextract_bild(self):
        from nopaper import ocr
        alt = ocr.seiten_als_bilder
        ocr.seiten_als_bilder = lambda *a, **k: ["QklMRA=="]
        try:
            self.cfg.extraktor, self.cfg.modell_extraktion = "nuextract3", "numind/nuextract3:Q4_K_M"
            self.cfg.nuextract_eingabe = "bild"
            self.scan("rechnungen", "n.pdf", b"%PDF RECHNUNG nx")
            self.np.ein_durchlauf()
        finally:
            ocr.seiten_als_bilder = alt
        self.assertIn(("numind/nuextract3:Q4_K_M", "nuextract", True), W.llm_calls)
        root, note = self.note(max(W.docs))
        self.assertEqual(note["pruefstatus"], "ok", note.get("pruefhinweise"))
        self.assertEqual(note["extraktion-modell"], "numind/nuextract3:Q4_K_M")
        self.assertEqual(note["extraktion-methode"], "bild")
        ram = "{%s}" % invoice.NS["ram"]
        self.assertEqual(root.find(f".//{ram}CountryID").text, "DE")

    def test_nuextract_text(self):
        self.cfg.extraktor, self.cfg.modell_extraktion = "nuextract3", "numind/nuextract3:Q4_K_M"
        self.cfg.nuextract_eingabe = "text"
        self.scan("rechnungen", "n.pdf", b"%PDF RECHNUNG nt")
        self.np.ein_durchlauf()
        self.assertIn(("numind/nuextract3:Q4_K_M", "nuextract", False), W.llm_calls)
        _, note = self.note(max(W.docs))
        self.assertEqual(note["pruefstatus"], "ok", note.get("pruefhinweise"))

    def test_dokument(self):
        W.einordnung = "brief"
        self.scan("dokumente", "brief.pdf", b"%PDF BRIEF 1")
        self.np.ein_durchlauf()
        doc_id = max(W.docs)
        self.assertEqual(self.tagnamen(doc_id), {"Scan"})
        self.assertIn("Damen und Herren", W.docs[doc_id]["content"])
        self.assertEqual(W.docs[doc_id]["custom_fields"], [])
        self.assertFalse((self.tmp / "aus" / f"{doc_id:07d}.xml").exists())

    def test_widerspruch(self):
        W.einordnung = "brief"
        self.scan("rechnungen", "falsch.pdf", b"%PDF BRIEF 2")
        self.np.ein_durchlauf()
        doc_id = max(W.docs)
        self.assertEqual(self.tagnamen(doc_id), {"Scan", "nopaper prüfen"})
        self.assertFalse((self.tmp / "aus" / f"{doc_id:07d}.xml").exists())

    def test_glaettung_ziffernregel(self):
        W.glaettung_kaputt = True
        self.scan("rechnungen", "r.pdf", b"%PDF RECHNUNG 3")
        self.np.ein_durchlauf()
        doc_id = max(W.docs)
        self.assertIn("1.234,56", W.docs[doc_id]["content"])
        self.assertNotIn("1.234,59", W.docs[doc_id]["content"])
        self.assertIn("Rechnung Nr.", W.docs[doc_id]["content"])  # andere Zeilen bleiben korrigiert
        _, note = self.note(doc_id)
        self.assertIn("GLAETTUNG_TEILWEISE", note["pruefhinweise"])

    def test_brutto_aus_aufschluesselung(self):
        # Modell liest falschen Endbetrag, Aufschluesselung stimmt und ihre Summe steht im Text
        bad = copy.deepcopy(LLM_RECHNUNG)
        bad["totals"]["gross_total"] = 1300.0
        W.extraktion = bad
        self.scan("rechnungen", "r.pdf", b"%PDF RECHNUNG 4b")
        self.np.ein_durchlauf()
        _, note = self.note(max(W.docs))
        self.assertEqual(note["pruefstatus"], "ok", note.get("pruefhinweise"))
        self.assertIn("BRUTTO_AUS_AUFSCHLUESSELUNG", note["pruefhinweise"])
        self.assertEqual(note["extraktion-methode"], "text")

    def test_bild_rueckfall(self):
        bad = copy.deepcopy(LLM_RECHNUNG)
        bad["totals"]["gross_total"] = 1300.0
        bad["vat_breakdown"][0]["basis"] = 1300.0
        W.extraktion = bad
        W.bild_extraktion = LLM_RECHNUNG
        self.scan("rechnungen", "r.pdf", b"%PDF RECHNUNG 4")
        self.np.ein_durchlauf()
        _, note = self.note(max(W.docs))
        self.assertEqual(note["extraktion-methode"], "bild")
        self.assertEqual(note["extraktion-modell"], "qwen3-vl:8b-instruct")
        self.assertIn("BILDMODELL_VERWENDET", note["pruefhinweise"])
        self.assertEqual(note["pruefstatus"], "ok")

    def test_pruefen_bei_fehlern(self):
        bad = copy.deepcopy(LLM_RECHNUNG)
        bad["invoice_number"] = "RE-9999"
        W.extraktion = bad
        self.scan("rechnungen", "r.pdf", b"%PDF RECHNUNG 5")
        self.np.ein_durchlauf()
        doc_id = max(W.docs)
        self.assertIn("nopaper prüfen", self.tagnamen(doc_id))
        _, note = self.note(doc_id)
        self.assertEqual(note["pruefstatus"], "pruefen")
        self.assertIn("RECHNUNGSNUMMER_NICHT_IM_TEXT", note["pruefhinweise"])

    def test_kein_doppelter_upload_nach_absturz(self):
        self.scan("rechnungen", "r.pdf", b"%PDF RECHNUNG 6")
        orig = self.np.pl.aendern
        calls = {"n": 0}

        def flaky(doc_id, data):
            calls["n"] += 1
            if calls["n"] == 1:
                raise Voruebergehend("Netz weg")
            return orig(doc_id, data)
        self.np.pl.aendern = flaky
        self.np.ein_durchlauf()
        self.np.state.db.execute("UPDATE eingang SET nicht_vor=0")
        self.np.ein_durchlauf()
        self.assertEqual(W.uploads, 1)
        self.assertTrue((self.tmp / "aus" / f"{max(W.docs):07d}.xml").exists())

    def test_duplikat_eingang(self):
        self.scan("rechnungen", "a.pdf", b"%PDF RECHNUNG 7")
        self.np.ein_durchlauf()
        self.scan("rechnungen", "b.pdf", b"%PDF RECHNUNG 7")
        self.np.ein_durchlauf()
        self.assertTrue((self.tmp / "fehler" / "b.pdf").exists())
        info = json.loads((self.tmp / "fehler" / "b.pdf.fehler.json").read_text())
        self.assertEqual(info["codes"], ["DUPLIKAT_EINGANG"])
        self.assertEqual(W.uploads, 1)

    def test_duplikat_in_paperless(self):
        W.docs[50] = {"id": 50, "content": "", "tags": [], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG 8", "archive": b"x"}
        self.scan("rechnungen", "c.pdf", b"%PDF RECHNUNG 8")
        self.np.ein_durchlauf()
        info = json.loads((self.tmp / "fehler" / "c.pdf.fehler.json").read_text())
        self.assertEqual(info["codes"], ["DUPLIKAT_PAPERLESS"])

    def test_text_erneuern(self):
        t = self.np
        t.ids_laden()
        tid = t.tag_text
        # schlechter alter Text -> wird ersetzt; nur Volltext und Ausloeser-Tag aendern sich
        W.docs[70] = {"id": 70, "content": "R3chn||ng ~~ %% ##", "tags": [3, tid], "title": "alt",
                      "custom_fields": [{"field": 99, "value": "x"}], "owner": 3,
                      "original": b"%PDF BRIEF Sehr geehrte Herreu", "archive": b"A"}
        # guter alter Text, neuer waere viel kuerzer -> bleibt
        lang = "Sehr geehrte Damen und Herren, " * 40
        W.docs[71] = {"id": 71, "content": lang, "tags": [tid], "title": "alt", "custom_fields": [], "owner": None,
                      "original": b"%PDF BRIEF kurz", "archive": b"A"}
        n_up = W.uploads
        t.nachbearbeitung_abfragen()
        d = W.docs[70]
        self.assertNotIn("R3chn", d["content"])
        self.assertEqual(d["tags"], [3])
        self.assertEqual(d["title"], "alt")
        self.assertEqual(d["custom_fields"], [{"field": 99, "value": "x"}])
        self.assertEqual(d["owner"], 3)
        self.assertEqual(W.docs[71]["content"], lang)
        self.assertEqual(W.docs[71]["tags"], [])
        self.assertEqual(W.uploads, n_up)
        self.assertEqual(list(self.cfg.ausgang_rechnungsdaten.glob("*.xml")), [])
        self.assertFalse(ocr.text_nicht_schlechter("guter langer Text mit Inhalt", ""))
        self.assertTrue(ocr.text_nicht_schlechter("", "neuer Text"))

    # ------------------------------------------------------------------ kumero (E56), Messpunkte des Auftrags
    def mit_kumero(self, url=None, token="kmr_testtoken\n", ca=None):
        d = json.loads((self.tmp / "config.json").read_text())
        (self.tmp / "kumero.token").write_text(token)
        d["kumero"] = {"url": url or self.base, "mandant": "praxis", "token_datei": str(self.tmp / "kumero.token")}
        if ca:
            d["kumero"]["ca_datei"] = str(ca)
        d["tags"]["zu_buchen"] = "Scan"   # irgendein vorhandener Tag als "noch zu buchen"
        (self.tmp / "config.json").write_text(json.dumps(d))
        self.cfg = config.load(self.tmp / "config.json")
        self.np = Nopaper(self.cfg, ocr_text=fake_ocr, seite_als_bild=lambda o, w: "QklMRA==",
                          zweite_lesung=lambda o, w, s="deu": "")
        return self.np

    def sidecar_erzeugen(self, name="k1.pdf", inhalt=b"%PDF RECHNUNG kumero 1"):
        """Verarbeitet einen Beleg, waehrend kumero nicht antwortet – der Sidecar bleibt in der Warteschlange."""
        W.kumero_modus = "503"
        self.scan("rechnungen", name, inhalt)
        self.np.ein_durchlauf()
        dateien = sorted((self.tmp / "aus").glob("*.xml"))
        self.assertEqual(len(dateien), 1)
        W.kumero_anfragen.clear()
        self.np.state.db.execute("UPDATE zustellung SET nicht_vor=0")
        return dateien[0]

    def test_kumero_einliefern_und_sidecar_1_1(self):
        np = self.mit_kumero()
        orig = b"%PDF RECHNUNG kumero 1"
        datei = self.sidecar_erzeugen(inhalt=orig)
        inhalt = datei.read_bytes()
        doc_id = int(datei.stem)
        # Messpunkt 8: Kennung 1.1, belegart, md5-original
        self.assertIn(b"SCAN-SIDECAR/1.1", inhalt)
        _, note = self.note(doc_id)
        self.assertEqual(note["belegart"], "rechnung")
        self.assertEqual(note["md5-original"], hashlib.md5(orig).hexdigest())
        self.assertIn("Scan", self.tagnamen(doc_id))                      # Tag "noch zu buchen"
        # Messpunkt 1: PUT mit vier Kopfzeilen, Koerper Byte fuer Byte, Schluessel = SHA-256
        W.kumero_modus = "ok"
        self.assertEqual(np.sidecars_zustellen(), 1)
        methode, pfad, kopf, body = W.kumero_anfragen[-1]
        self.assertEqual(methode, "PUT")
        self.assertEqual(pfad, f"/m/praxis/api/v1/belegeingang/sidecars/{doc_id}")
        self.assertEqual(body, inhalt)
        self.assertEqual(kopf["idempotency-key"], hashlib.sha256(inhalt).hexdigest())
        self.assertEqual(kopf["content-type"], "application/xml")
        self.assertEqual(kopf["accept"], "application/json")
        self.assertEqual(kopf["authorization"], "Bearer kmr_testtoken")
        # Messpunkt 2: nach 201 ist die Datei weg
        self.assertFalse(datei.exists())
        self.assertEqual(np.kumero.uebersicht()["wartend"], 0)

    def test_kumero_unveraendert_und_falscher_hash(self):
        np = self.mit_kumero()
        datei = self.sidecar_erzeugen()
        inhalt = datei.read_bytes()
        W.kumero_bekannt[int(datei.stem)] = hashlib.sha256(inhalt).hexdigest()
        W.kumero_modus = "ok"
        self.assertEqual(np.sidecars_zustellen(), 1)                      # 200 "unveraendert"
        self.assertFalse(datei.exists())
        datei.write_bytes(inhalt)
        W.kumero_modus = "falscher_hash"
        self.assertEqual(np.sidecars_zustellen(), 0)                      # abweichender Hash wie 5xx
        self.assertTrue(datei.exists())

    def test_kumero_voruebergehend_und_zeitueberschreitung(self):
        np = self.mit_kumero()
        datei = self.sidecar_erzeugen()
        schluessel = hashlib.sha256(datei.read_bytes()).hexdigest()
        # Messpunkt 3: nach 503 liegt die Datei noch da ...
        self.assertEqual(np.sidecars_zustellen(), 0)
        self.assertTrue(datei.exists())
        self.assertEqual(len(W.kumero_anfragen), 1)
        self.assertEqual(np.sidecars_zustellen(), 0)                      # Wartezeit: kein zweiter Versuch
        self.assertEqual(len(W.kumero_anfragen), 1)
        row = np.state.zustellung(datei.name)
        self.assertGreaterEqual(row["nicht_vor"] - time.time(), 250)      # zweiter Abstand: 5 min
        # ... ebenso nach einer Zeitueberschreitung
        np.state.db.execute("UPDATE zustellung SET nicht_vor=0")
        np.kumero.timeout = 0.5
        W.kumero_modus = "langsam"
        self.assertEqual(np.sidecars_zustellen(), 0)
        self.assertTrue(datei.exists())
        # ... und wird spaeter mit demselben Schluessel erneut gesendet
        np.state.db.execute("UPDATE zustellung SET nicht_vor=0")
        np.kumero.timeout = 30
        W.kumero_modus = "ok"
        time.sleep(1.6)                                                   # der langsame Aufruf laeuft im Server aus
        self.assertEqual(np.sidecars_zustellen(), 1)
        self.assertEqual({a[2]["idempotency-key"] for a in W.kumero_anfragen if a[0] == "PUT"}, {schluessel})
        self.assertFalse(datei.exists())

    def test_kumero_abgelehnt(self):
        np = self.mit_kumero()
        datei = self.sidecar_erzeugen()
        W.kumero_modus = "422"
        np.sidecars_zustellen()
        # Messpunkt 4: liegt in abgelehnt/ mit Begleitdatei, wird nicht erneut gesendet
        ziel = self.tmp / "aus" / "abgelehnt" / datei.name
        self.assertTrue(ziel.exists() and not datei.exists())
        info = json.loads(ziel.with_name(ziel.name + ".abgelehnt.json").read_text())
        self.assertEqual(sorted(info), ["code", "zeit"])
        self.assertEqual(info["code"], "sidecar.pflichtangabe")
        n = len(W.kumero_anfragen)
        W.kumero_modus = "ok"
        np.sidecars_zustellen()
        self.assertEqual(len(W.kumero_anfragen), n)
        self.assertEqual(np.kumero.uebersicht()["abgelehnt"], 1)

    def test_kumero_token_ungueltig_haelt_an(self):
        np = self.mit_kumero()
        datei = self.sidecar_erzeugen()
        W.kumero_modus = "401"
        np.sidecars_zustellen()
        n = len(W.kumero_anfragen)
        W.kumero_modus = "ok"
        np.sidecars_zustellen()
        # Messpunkt 5: nichts mehr gesendet, Sidecar bleibt, Belegverarbeitung laeuft weiter
        self.assertEqual(len(W.kumero_anfragen), n)
        self.assertTrue(datei.exists())
        self.scan("rechnungen", "k2.pdf", b"%PDF RECHNUNG kumero 2")
        np.ein_durchlauf()
        self.assertEqual(len(W.docs), 2)
        self.assertEqual(len(W.kumero_anfragen), n)
        # nach dem Ersetzen der Token-Datei geht es weiter
        (self.tmp / "kumero.token").write_text("kmr_testtoken\n\n")      # gleiches Token, Datei unveraendert im Inhalt
        np.sidecars_zustellen()
        self.assertEqual(len(W.kumero_anfragen), n)
        (self.tmp / "kumero.token").write_text("kmr_anderes\n")
        np.sidecars_zustellen()                                           # neues Token -> neuer Versuch (hier 401 vom Test-Server)
        self.assertGreater(len(W.kumero_anfragen), n)

    def test_kumero_429_wartet(self):
        np = self.mit_kumero()
        self.sidecar_erzeugen()
        W.kumero_modus = "429"
        t = time.time()
        np.sidecars_zustellen()
        # Messpunkt 6: fruehestens 30 Sekunden Pause
        self.assertGreaterEqual(np.kumero._pause_bis - t, 29.5)
        n = len(W.kumero_anfragen)
        W.kumero_modus = "ok"
        np.sidecars_zustellen()
        self.assertEqual(len(W.kumero_anfragen), n)

    def test_kumero_ohne_abschnitt_wie_bisher(self):
        # Messpunkt 7: ohne Abschnitt kumero bleibt der Sidecar im Abholordner, es gibt keinen Aufruf
        self.assertIsNone(self.np.kumero)
        self.scan("rechnungen", "k3.pdf", b"%PDF RECHNUNG ohne kumero")
        self.np.ein_durchlauf()
        self.assertEqual(len(list((self.tmp / "aus").glob("*.xml"))), 1)
        self.assertEqual(W.kumero_anfragen, [])

    def test_kumero_pruefen_und_keine_geheimnisse_im_log(self):
        np = self.mit_kumero()
        # Messpunkt 10: die vier Fehlerfaelle von `check`
        self.assertIsNone(np.kumero.pruefen())
        for modus, code in (("401", "KUMERO_TOKEN"), ("404", "KUMERO_ZIEL"), ("nicht_bereit", "KUMERO_ZIEL"),
                            ("503", "KUMERO_NICHT_ERREICHBAR")):
            W.kumero_status_modus = modus
            self.assertEqual(np.kumero.pruefen(), code)
        W.kumero_status_modus = "ok"
        (self.tmp / "kumero.token").write_text("")
        self.assertEqual(np.kumero.pruefen(), "KUMERO_TOKEN")
        tot = self.mit_kumero(url="http://127.0.0.1:9")                   # nichts lauscht dort
        self.assertEqual(tot.kumero.pruefen(), "KUMERO_NICHT_ERREICHBAR")
        # Befehle `check` und `status` zeigen kumero an, ohne Token
        import contextlib
        import io
        from nopaper.main import main as cli
        self.mit_kumero()
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            cli(["--config", str(self.tmp / "config.json"), "check"])
            W.kumero_status_modus = "503"
            cli(["--config", str(self.tmp / "config.json"), "check"])
            W.kumero_status_modus = "ok"
            cli(["--config", str(self.tmp / "config.json"), "status"])
        text = aus.getvalue()
        self.assertIn("ok   kumero", text)
        self.assertIn("WARN kumero: KUMERO_NICHT_ERREICHBAR", text)
        self.assertIn("kumero  wartend 0, abgelehnt 0", text)
        self.assertNotIn("kmr_testtoken", text)
        # Messpunkt 11a: http:// ausserhalb von localhost wird beim Start abgelehnt
        d = json.loads((self.tmp / "config.json").read_text())
        d["kumero"]["url"] = "http://kumero.example.org"
        (self.tmp / "config.json").write_text(json.dumps(d))
        with self.assertRaises(config.ConfigError) as e:
            config.load(self.tmp / "config.json")
        self.assertIn("KUMERO_URL", str(e.exception))
        # Messpunkt 9: in keinem Log stehen Token oder Belegangaben
        np = self.mit_kumero()
        self.sidecar_erzeugen()
        with self.assertLogs("nopaper", level="INFO") as lg:
            for modus in ("503", "429", "422"):
                W.kumero_modus = modus
                np.kumero._pause_bis = 0
                np.state.db.execute("UPDATE zustellung SET nicht_vor=0")
                np.sidecars_zustellen()
            self.scan("rechnungen", "k4.pdf", b"%PDF RECHNUNG kumero 4")
            W.kumero_modus = "401"
            np.kumero._pause_bis = 0
            np.ein_durchlauf()
        alles = "\n".join(lg.output)
        self.assertIn("kumero:", alles)
        for geheim in ("kmr_testtoken", "RE-2026-0815", "1234.56", "1.234,56", "Praxis Dr. Beispiel",
                       "DE89370400440532013000"):
            self.assertNotIn(geheim, alles)

    def test_kumero_ungueltiges_zertifikat(self):
        # Messpunkt 11b: ein nicht vertrauenswuerdiges Zertifikat wird abgelehnt (nichts wird gesendet)
        import ssl
        import subprocess
        if not shutil.which("openssl"):
            self.skipTest("openssl fehlt")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                        "-keyout", str(self.tmp / "k.pem"), "-out", str(self.tmp / "c.pem")],
                       check=True, capture_output=True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(self.tmp / "c.pem"), str(self.tmp / "k.pem"))
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            np = self.mit_kumero(url=f"https://localhost:{srv.server_port}")
            self.assertEqual(np.kumero.pruefen(), "KUMERO_NICHT_ERREICHBAR")
            datei = self.sidecar_erzeugen()
            W.kumero_modus = "ok"
            self.assertEqual(np.sidecars_zustellen(), 0)
            self.assertTrue(datei.exists())
            self.assertEqual(W.kumero_anfragen, [])
            # Dasselbe selbst signierte Zertifikat, ausdruecklich als vertrauenswuerdig hinterlegt: zulaessig
            np = self.mit_kumero(url=f"https://localhost:{srv.server_port}", ca=self.tmp / "c.pem")
            self.assertIsNone(np.kumero.pruefen())
            np.state.db.execute("UPDATE zustellung SET nicht_vor=0")   # Wartezeit des Fehlversuchs ueberspringen
            self.assertEqual(np.sidecars_zustellen(), 1)
            self.assertFalse(datei.exists())
            # ... aber nur fuer den Namen, auf den es ausgestellt ist
            np = self.mit_kumero(url=f"https://127.0.0.1:{srv.server_port}", ca=self.tmp / "c.pem")
            self.assertEqual(np.kumero.pruefen(), "KUMERO_NICHT_ERREICHBAR")
            # eine fehlende Zertifikatsdatei wird beim Start gemeldet
            with self.assertRaises(config.ConfigError):
                self.mit_kumero(ca=self.tmp / "gibt-es-nicht.pem")
        finally:
            srv.shutdown()

    def test_nachbearbeitung(self):
        W.docs[60] = {"id": 60, "content": "alt", "tags": [3, 5], "custom_fields": [{"field": 99, "value": "x"}],
                      "owner": 3, "original": b"%PDF RECHNUNG alt", "archive": b"A"}
        self.np.nachbearbeitung_abfragen()
        d = W.docs[60]
        self.assertEqual(self.tagnamen(60), {"Scan", "Rechnung", "Eingangsrechnung"})
        self.assertEqual(d["owner"], 3, "Besitzer vorhandener Dokumente bleibt unveraendert")
        self.assertIn({"field": 99, "value": "x"}, d["custom_fields"])  # fremde Felder bleiben
        _, note = self.note(60)
        self.assertEqual(note["quelle"], "nachbearbeitung")
        self.assertEqual(note["sha256-original"], hashlib.sha256(b"%PDF RECHNUNG alt").hexdigest())
        self.assertEqual(list((self.tmp / "arbeit").iterdir()), [])  # nichts liegen geblieben

    # ------------------------------------------------------------------ Betriebsart "paperless" (E61)
    def paperless_zuerst(self, **extra):
        d = json.loads((self.tmp / "config.json").read_text())
        d["betriebsart"] = "paperless"
        d["felder"]["sidecar"] = "Erkannt: Sidecar"
        d.pop("eingang", None), d.pop("ausgang", None)   # Ordner sind in dieser Betriebsart keine Pflicht
        d.update(extra)
        (self.tmp / "config.json").write_text(json.dumps(d))
        if hasattr(self.np.state, "db"):
            self.np.state.db.close()
        for alt in ("arbeit", "aus", "fehler", "zustand"):      # Reste der Scanner-Instanz aus setUp
            shutil.rmtree(self.tmp / alt, ignore_errors=True)
        self.cfg = config.load(self.tmp / "config.json")
        self.np = Nopaper(self.cfg, ocr_text=fake_ocr, seite_als_bild=lambda o, w: "QklMRA==",
                          zweite_lesung=lambda o, w, s="deu": "")
        return self.np

    def feld(self, doc_id, name):
        fid = next(i for i, (n, _) in W.felder.items() if n == name)
        return next((f["value"] for f in W.docs[doc_id]["custom_fields"] if f["field"] == fid), None)

    def test_paperless_zuerst_rechnung(self):
        np = self.paperless_zuerst()
        W.docs[70] = {"id": 70, "content": "Text von paperless", "tags": [3, 5],
                      "custom_fields": [{"field": 99, "value": "x"}], "owner": 3,
                      "original": b"%PDF RECHNUNG pz", "archive": b"A"}
        np.ein_durchlauf()
        self.assertEqual(self.tagnamen(70), {"Scan", "Rechnung", "Eingangsrechnung"})   # Ausloeser entfernt
        self.assertEqual(self.feld(70, "Erkannt: Rechnungsnummer"), "RE-2026-0815")
        self.assertIn({"field": 99, "value": "x"}, W.docs[70]["custom_fields"])        # fremde Felder bleiben
        # der Sidecar steht als Feld am Dokument, mit Dokument-ID und Pruefsumme des Originals
        root = ET.fromstring(self.feld(70, "Erkannt: Sidecar"))
        c = root.find(".//{%s}IncludedNote/{%s}Content" % (invoice.NS["ram"], invoice.NS["ram"])).text
        note = dict(l.split("=", 1) for l in c.splitlines()[1:])
        self.assertEqual(note["paperless-document-id"], "70")
        self.assertEqual(note["quelle"], "nachbearbeitung")
        self.assertEqual(note["sha256-original"], hashlib.sha256(b"%PDF RECHNUNG pz").hexdigest())
        self.assertEqual(note["pruefstatus"], "ok", note.get("pruefhinweise"))
        # alles in EINEM Aufruf: Volltext, Tags, Felder (mit Sidecar) und Titel
        self.assertEqual(W.patches[0], (70, ["content", "custom_fields", "tags", "title"]))
        # danach, getrennt und nicht kritisch: das Dokumentdatum in paperless = Rechnungsdatum
        self.assertEqual(W.patches[1:], [(70, ["created"])])
        self.assertEqual(W.docs[70]["created"], "2026-11-03")
        # nopaper haelt nichts: keine Datenbank, kein Ausgang, kein Fehlerordner, Arbeitsverzeichnis leer
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir() if p.is_dir()), ["arbeit", "ein"])
        self.assertEqual(list((self.tmp / "arbeit").iterdir()), [])
        self.assertFalse(list(self.tmp.rglob("*.db")) + list(self.tmp.rglob("*.xml")))
        self.assertEqual(W.uploads, 0)

    def test_paperless_zuerst_kein_scanner_eingang(self):
        np = self.paperless_zuerst()
        f = self.scan("rechnungen", "liegt.pdf", b"%PDF RECHNUNG liegt")
        np.ein_durchlauf()
        self.assertTrue(f.exists(), "der Eingangsordner wird in dieser Betriebsart nicht angefasst")
        self.assertEqual((W.uploads, W.patches), (0, []))

    def test_paperless_zuerst_duplikat_aus_paperless(self):
        np = self.paperless_zuerst()
        nr = next(i for i, (n, _) in W.felder.items() if n == "Erkannt: Rechnungsnummer")
        st = next(i for i, (n, _) in W.felder.items() if n == "Erkannt: Rechnungssteller")
        W.docs[40] = {"id": 40, "content": "", "tags": [1], "owner": None, "original": b"x", "archive": b"A",
                      "custom_fields": [{"field": nr, "value": "re-2026-0815"},
                                        {"field": st, "value": "Praxis Dr. Beispiel"}]}
        W.docs[71] = {"id": 71, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG dup", "archive": b"A"}
        # gleiche Nummer als Teil einer laengeren Nummer bzw. bei anderem Absender ist KEIN Duplikat
        W.docs[41] = {"id": 41, "content": "", "tags": [1], "owner": None, "original": b"x", "archive": b"A",
                      "custom_fields": [{"field": nr, "value": "RE-2026-08150"},
                                        {"field": st, "value": "Praxis Dr. Beispiel"}]}
        W.docs[42] = {"id": 42, "content": "", "tags": [1], "owner": None, "original": b"x", "archive": b"A",
                      "custom_fields": [{"field": nr, "value": "RE-2026-0815"},
                                        {"field": st, "value": "Andere Firma GmbH"}]}
        np.ein_durchlauf()
        self.assertIn("DUPLIKAT_VON_DOKUMENT_40", self.feld(71, "Erkannt: Sidecar"))
        self.assertNotIn("DOKUMENT_41", self.feld(71, "Erkannt: Sidecar"))
        self.assertNotIn("DOKUMENT_42", self.feld(71, "Erkannt: Sidecar"))
        self.assertIn("nopaper prüfen", self.tagnamen(71))
        # ein zweiter Lauf ueber dasselbe Dokument haelt es nicht fuer sein eigenes Duplikat
        W.docs[40]["tags"] = [5]
        W.docs[40]["original"] = b"%PDF RECHNUNG erste"
        W.docs[71]["custom_fields"] = []
        np._letzte_abfrage = 0
        np.ein_durchlauf()
        self.assertNotIn("DUPLIKAT", self.feld(40, "Erkannt: Sidecar"))

    def test_paperless_zuerst_alte_fassung_ohne_feldabfrage(self):
        np = self.paperless_zuerst()
        W.feldabfrage = "400"
        W.docs[72] = {"id": 72, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG alt", "archive": b"A"}
        np.ein_durchlauf()
        self.assertNotIn(5, W.docs[72]["tags"])                 # trotzdem verarbeitet, nur ohne Duplikatsuche
        self.assertIn("SCAN-SIDECAR", self.feld(72, "Erkannt: Sidecar"))

    def test_paperless_zuerst_fehler_laesst_alles_wie_es_war(self):
        np = self.paperless_zuerst()
        np.ki.url = "http://127.0.0.1:1"                         # Ollama nicht erreichbar
        W.docs[73] = {"id": 73, "content": "Text von paperless", "tags": [3, 5], "custom_fields": [],
                      "owner": None, "original": b"%PDF RECHNUNG weg", "archive": b"A"}
        np.ein_durchlauf()
        self.assertEqual(W.patches, [])
        self.assertEqual((W.docs[73]["content"], W.docs[73]["tags"]), ("Text von paperless", [3, 5]))
        self.assertEqual(np.state.nach(73)["versuche"], 1)       # Zaehler nur im Arbeitsspeicher
        # Wartezeit: gleich noch einmal abfragen versucht es nicht sofort wieder
        np.ki.url = self.base
        np.nachbearbeitung_abfragen()
        self.assertEqual(W.patches, [])
        np.state.nach_setzen(73, 1, 0, "VORUEBERGEHEND")         # Wartezeit abgelaufen
        np.nachbearbeitung_abfragen()
        self.assertNotIn(5, W.docs[73]["tags"])
        self.assertIsNone(np.state.nach(73))

    def test_paperless_zuerst_volltext(self):
        np = self.paperless_zuerst()
        tt = next(i for i, n in W.tags.items() if n == "totext")
        W.docs[74] = {"id": 74, "content": "x", "tags": [3, tt], "custom_fields": [], "owner": None,
                      "original": b"%PDF BRIEF pz", "archive": b"A"}
        np.ein_durchlauf()
        self.assertEqual(self.tagnamen(74), {"Scan"})
        self.assertIn("Unterlagen", W.docs[74]["content"])
        self.assertEqual(W.docs[74]["custom_fields"], [])        # kein Sidecar, keine Felder

    # ------------------------------------------------------------------ Termin aus einer Ladung (E62)
    def mit_termin(self, felder=("termin", "terminzeit", "aktenzeichen")):
        namen = {"termin": "Erkannt: Termin", "terminzeit": "Erkannt: Terminzeit",
                 "aktenzeichen": "Erkannt: Aktenzeichen"}
        d = json.loads((self.tmp / "config.json").read_text())
        for k in felder:
            d["felder"][k] = namen[k]
        (self.tmp / "config.json").write_text(json.dumps(d))
        self.np.state.db.close()
        self.cfg = config.load(self.tmp / "config.json")
        self.np = Nopaper(self.cfg, ocr_text=fake_ocr, seite_als_bild=lambda o, w: "QklMRA==",
                          zweite_lesung=lambda o, w, s="deu": "")
        self.tt = next(i for i, n in W.tags.items() if n == "totext")
        return self.np

    def test_ladung_termin_in_felder(self):
        np = self.mit_termin()
        W.docs[80] = {"id": 80, "content": "x", "tags": [3, self.tt], "owner": None,
                      "custom_fields": [{"field": 99, "value": "bleibt"}],
                      "original": b"%PDF LADUNG 1", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.feld(80, "Erkannt: Termin"), "2027-01-15")
        self.assertEqual(self.feld(80, "Erkannt: Terminzeit"), "11:00 Uhr, Sitzungssaal V")
        self.assertEqual(self.feld(80, "Erkannt: Aktenzeichen"), "7 A 1234/26 MS")
        self.assertIn({"field": 99, "value": "bleibt"}, W.docs[80]["custom_fields"])
        self.assertEqual(self.tagnamen(80), {"Scan"})                    # Ausloeser weg, kein Pruef-Tag
        self.assertIn("anberaumt", W.docs[80]["content"])                # der Volltext wird wie bisher erneuert
        self.assertEqual(len(W.patches), 1)                              # alles in einem Aufruf
        self.assertFalse([c for c in W.llm_calls if not c[1].startswith("Du korrigierst")],
                         "die Termin-Erkennung braucht kein Sprachmodell")

    def test_ladung_mit_dem_rechnungs_ausloeser(self):
        # E69: Das Modell haelt ein Schreiben vom Gericht fuer "behoerde" – ohne Betrag ist es aber kein Beleg.
        # Die Ladung nimmt den Volltext-Weg, der Termin kommt in die Felder, keine Rechnungs-Tags, kein Sidecar.
        np = self.mit_termin()
        e = copy.deepcopy(LLM_RECHNUNG)
        e.update(invoice_number=None, issue_date="2026-11-12", due_date=None)
        e["seller"] = dict(e["seller"], name="Verwaltungsgericht Musterstadt", tax_number=None)
        e["payment"] = {"iban": None, "bic": None, "reference": None}
        e["totals"] = {"net_total": None, "tax_total": None, "gross_total": None, "prepaid": None,
                       "amount_due": None}
        e["vat_breakdown"] = []
        W.extraktion, W.einordnung = e, "behoerde"
        W.docs[85] = {"id": 85, "content": "x", "tags": [3, 5], "custom_fields": [], "owner": None,
                      "original": b"%PDF LADUNG gericht", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.feld(85, "Erkannt: Termin"), "2027-01-15")
        self.assertEqual(self.feld(85, "Erkannt: Terminzeit"), "11:00 Uhr, Sitzungssaal V")
        self.assertEqual(self.tagnamen(85), {"Scan"})                         # keine Rechnungs-Tags, kein Pruef-Tag
        self.assertIsNone(self.feld(85, "Erkannt: Rechnungssteller"))
        self.assertFalse(list((self.tmp / "aus").glob("*.xml")))

    # ------------------------------------------------------------------ Aktenzeichen als Tag (E70)
    def mit_az(self, *namen):
        d = json.loads((self.tmp / "config.json").read_text())
        d["tags"]["aktenzeichen"] = True
        (self.tmp / "config.json").write_text(json.dumps(d))
        np = self.mit_termin(("termin", "terminzeit"))
        for n in namen:
            W.tags[max(W.tags) + 1] = n
        return np

    def test_aktenzeichen_tag_wird_zugeordnet(self):
        np = self.mit_az("7 A 1234/26 MS", "3 K 99/25")
        W.docs[87] = {"id": 87, "content": "x", "tags": [3, self.tt], "custom_fields": [], "owner": None,
                      "original": b"%PDF LADUNG az", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.tagnamen(87), {"Scan", "7 A 1234/26 MS"})
        self.assertEqual(self.feld(87, "Erkannt: Termin"), "2027-01-15")
        self.assertEqual(len(W.patches), 1)

    def test_aktenzeichen_ohne_tag_legt_nichts_an(self):
        np = self.mit_az("3 K 99/25")
        vorher = dict(W.tags)
        W.docs[88] = {"id": 88, "content": "x", "tags": [3, self.tt], "custom_fields": [], "owner": None,
                      "original": b"%PDF LADUNG az2", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.tagnamen(88), {"Scan"})
        self.assertEqual(W.tags, vorher)

    def test_aktenzeichen_tag_ohne_schalter(self):
        np = self.mit_termin(("termin",))
        W.tags[max(W.tags) + 1] = "7 A 1234/26 MS"
        W.docs[89] = {"id": 89, "content": "x", "tags": [3, self.tt], "custom_fields": [], "owner": None,
                      "original": b"%PDF LADUNG az3", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.tagnamen(89), {"Scan"})

    # ------------------------------------------------------------------ Rechnungspositionen (E72)
    def mit_positionen(self):
        np = self.paperless_zuerst(positionen=True)
        W.positionen = copy.deepcopy(POSITIONEN)
        return np

    def sidecar(self, doc_id):
        return ET.fromstring(self.feld(doc_id, "Erkannt: Sidecar"))

    def test_positionen_im_sidecar(self):
        np = self.mit_positionen()
        W.docs[90] = {"id": 90, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF POSRECHNUNG 1", "archive": b"A"}
        np.ein_durchlauf()
        x = self.sidecar(90)
        ns = {"ram": invoice.NS["ram"], "rsm": invoice.NS["rsm"]}
        zeilen = x.findall(".//ram:IncludedSupplyChainTradeLineItem", ns)
        self.assertEqual(len(zeilen), 2)
        z = zeilen[0]
        self.assertEqual(z.findtext(".//ram:SellerAssignedID", namespaces=ns), "4711")
        self.assertEqual(z.findtext(".//ram:Name", namespaces=ns), "Musterhandschuhe Nitril")
        menge = z.find(".//ram:BilledQuantity", ns)
        self.assertEqual((menge.text, menge.get("unitCode")), ("2", "PK"))
        self.assertEqual(z.findtext(".//ram:NetPriceProductTradePrice/ram:ChargeAmount", namespaces=ns), "400.0000")
        self.assertEqual(z.findtext(".//ram:LineTotalAmount", namespaces=ns), "800.0000")
        self.assertEqual(z.findtext(".//ram:AssociatedDocumentLineDocument/ram:IncludedNote/ram:Content", namespaces=ns),
                         "pos=1\neinheit=Packung\ninhalt=100 Stück")
        notiz = x.findtext("./rsm:ExchangedDocument/ram:IncludedNote/ram:Content", namespaces=ns)
        self.assertIn("positionen-status=belegt", notiz)
        self.assertIn("positionen-anzahl=2", notiz)
        self.assertIn("positionen-preise=netto", notiz)
        self.assertIn("POSITIONEN_BELEGT", notiz)
        self.assertIn("pruefstatus=ok", notiz)
        self.assertIn("urn:factur-x.eu:1p0:basic", x.findtext(".//ram:GuidelineSpecifiedDocumentContextParameter/ram:ID",
                                                               namespaces=ns))
        # die Reihenfolge der Norm: Positionen vor den Kopfangaben
        kinder = [k.tag.split("}")[1] for k in x.find("./rsm:SupplyChainTradeTransaction", ns)]
        self.assertEqual(kinder[:3], ["IncludedSupplyChainTradeLineItem", "IncludedSupplyChainTradeLineItem",
                                      "ApplicableHeaderTradeAgreement"])
        self.assertEqual(self.tagnamen(90) & {"nopaper prüfen"}, set())

    def test_positionen_abweichend_aendern_den_pruefstatus_nicht(self):
        np = self.mit_positionen()
        W.positionen[1]["gesamtpreis"] = "434,5700"          # steht so nicht im Text, Summe passt nicht
        W.docs[91] = {"id": 91, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF POSRECHNUNG 2", "archive": b"A"}
        np.ein_durchlauf()
        notiz = self.sidecar(91).findtext(".//{%s}IncludedNote/{%s}Content" % (invoice.NS["ram"], invoice.NS["ram"]))
        self.assertIn("positionen-status=abweichend", notiz)
        self.assertIn("POSITIONEN_BETRAG_NICHT_IM_TEXT", notiz)
        self.assertIn("pruefstatus=ok", notiz)                # Kopfdaten und Pruefstatus bleiben
        self.assertNotIn("nopaper prüfen", self.tagnamen(91))

    def test_ohne_schalter_keine_positionen(self):
        np = self.paperless_zuerst()
        W.positionen = copy.deepcopy(POSITIONEN)
        W.docs[92] = {"id": 92, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF POSRECHNUNG 3", "archive": b"A"}
        np.ein_durchlauf()
        xml = self.feld(92, "Erkannt: Sidecar")
        self.assertNotIn("IncludedSupplyChainTradeLineItem", xml)
        self.assertIn("urn:factur-x.eu:1p0:basicwl", xml)
        self.assertFalse([c for c in W.llm_calls if c[1].startswith("Du liest die Posit")])

    def test_positionen_regeln(self):
        from nopaper import positionen as p
        D = Decimal
        self.assertEqual([p.zahl(s) for s in ("8,1933", "1.234,56", "1,234.56", "16.6807", "1.000", "3,00-", "-0,77 €",
                                              "12", "x", None)],
                         [D("8.1933"), D("1234.56"), D("1234.56"), D("16.6807"), D("1000"), D("-3.00"), D("-0.77"),
                          D("12"), None, None])
        self.assertEqual([p.dezimal(D(s)) for s in ("8.1933", "5", "2.5")], ["8.1933", "5.00", "2.50"])
        self.assertEqual([p.einheit_code(e) for e in ("Packung", "Stk.", "Karton", "kg", "Gebinde", None)],
                         ["PK", "C62", "CT", "KGM", "C62", "C62"])
        self.assertEqual(p.abschnitte("a\nb\n\fc\n", 100), ["a\nb\n", "c\n"])
        self.assertEqual(p.abschnitte("aaaa\nbbbb\ncccc\n", 10), ["aaaa\nbbbb\n", "cccc\n"])
        text = "1 Muster 2 x 8,1933 16,3866\n2 Zweit 1 x 3,6134 3,6134\nNetto 20,00  MwSt 3,80  Gesamt 23,80"
        pos = p.normalisieren([
            {"bezeichnung": "Muster", "menge": "2", "einzelpreis": "8,1933", "gesamtpreis": "16,3866"},
            {"bezeichnung": "Zweit", "menge": "1", "einzelpreis": "3,6134", "gesamtpreis": "3,6134"},
            {"bezeichnung": "", "gesamtpreis": "1,00"}, {"bezeichnung": "ohne Betrag"}])
        self.assertEqual(len(pos), 2)
        inv = {"net": D("20.00"), "gross": D("23.80")}
        self.assertEqual(p.pruefen(pos, inv, text), ("belegt", "netto", ["POSITIONEN_BELEGT"]))
        self.assertEqual(p.pruefen(pos, {"net": None, "gross": D("20.00")}, text)[:2], ("belegt", "brutto"))
        self.assertEqual(p.pruefen(pos[:1], inv, text), ("abweichend", None, ["POSITIONEN_SUMME_WEICHT_AB"]))
        falsch = [dict(pos[0], menge=D("3")), pos[1]]
        self.assertEqual(p.pruefen(falsch, inv, text)[2], ["POSITIONEN_ZEILE_RECHNET_NICHT"])
        self.assertEqual(p.pruefen([], inv, text), ("keine", None, ["POSITIONEN_NICHT_GELESEN"]))

    def test_glaettung_mit_kleinem_kontext(self):
        # eigenes Glaettungsmodell: 4.096; die uebrigen Aufrufe die Stufe, die das Dokument braucht
        d = json.loads((self.tmp / "config.json").read_text())
        d["modelle"]["kontext"] = 16384
        d["modelle"]["glaettung"] = "klein:4b"
        (self.tmp / "config.json").write_text(json.dumps(d))
        np = self.paperless_zuerst()
        W.docs[93] = {"id": 93, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG ctx", "archive": b"A"}
        np.ein_durchlauf()
        glatt = {k for m, s, k in W.kontexte if s.startswith("Du korrigierst")}
        rest = {k for m, s, k in W.kontexte if not s.startswith("Du korrigierst")}
        self.assertEqual((glatt, rest), ({4096}, {8192}))      # kurzes Dokument: kleinste Stufe

    def test_glaettung_teilt_modell_gleiche_stufe(self):
        d = json.loads((self.tmp / "config.json").read_text())
        d["modelle"]["kontext"] = 16384
        d["modelle"].pop("glaettung", None)
        (self.tmp / "config.json").write_text(json.dumps(d))
        np = self.paperless_zuerst()
        W.docs[94] = {"id": 94, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG ctx2", "archive": b"A"}
        np.ein_durchlauf()
        self.assertEqual({k for m, s, k in W.kontexte}, {8192})  # kein Neuladen: alle Aufrufe in derselben Stufe

    # ------------------------------------------------------------------ Vorlauf (E75)
    def test_vorlauf_mehrere_dokumente(self):
        np = self.paperless_zuerst()
        folge = []

        def ocr_mit_spur(original, workdir, sprache="deu"):
            folge.append(("ocr", original.read_bytes()[-1:]))
            return fake_ocr(original, workdir, sprache)
        np.ocr_text = ocr_mit_spur
        for i, ende in ((95, b"a"), (96, b"b"), (97, b"c"), (98, b"d")):
            W.docs[i] = {"id": i, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                         "original": b"%PDF RECHNUNG vorlauf " + ende, "archive": b"A"}
        W.docs[96]["original"] = b"%PDF leer b"                  # kein erkennbarer Text: scheitert im Vorlauf
        self.assertEqual(np.nachbearbeitung_abfragen(), 3)
        for i in (95, 97, 98):
            self.assertIn("Rechnung", self.tagnamen(i))
            self.assertNotIn("nopaper Rechnung", self.tagnamen(i))
        self.assertEqual(self.tagnamen(96), {"nopaper prüfen"})   # Fehler eines Vorlaufs trifft nur dieses Dokument
        self.assertEqual(sorted(e[1] for e in folge), [b"a", b"b", b"c", b"d"])
        self.assertFalse(list(self.cfg.arbeit.glob(".tmp-*")))    # keine Arbeitsverzeichnisse bleiben liegen

    def test_vorlauf_raeumt_bei_abbruch_auf(self):
        np = self.paperless_zuerst()
        for i in (95, 96, 97):
            W.docs[i] = {"id": i, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                         "original": b"%%PDF RECHNUNG abbruch %d" % i, "archive": b"A"}

        def kaputt(*a, **k):
            raise llm.OllamaNichtErreichbar("aus")
        np.ki.chat_json = kaputt
        np.ki._post = kaputt
        self.assertEqual(np.nachbearbeitung_abfragen(), 0)        # voruebergehend: Runde endet, nichts geht verloren
        self.assertTrue(all(5 in W.docs[i]["tags"] for i in (95, 96, 97)))
        self.assertFalse(list(self.cfg.arbeit.glob(".tmp-*")))

    # ------------------------------------------------------------------ Zahlungsbericht (E82)
    def zbericht_vorbereiten(self, einordnung="zahlungsbericht", **summen):
        d = json.loads((self.tmp / "config.json").read_text())
        d.setdefault("kategorie_tags", {})["zahlungsbericht"] = ["Zahlungsbericht"]
        d["felder"]["gebuehren"] = "Erkannt: Gebühren"
        (self.tmp / "config.json").write_text(json.dumps(d))
        W.tags[max(W.tags) + 1] = "Zahlungsbericht"
        np = self.paperless_zuerst()
        e = copy.deepcopy(LLM_RECHNUNG)
        e.update(invoice_number=None, issue_date="2026-11-19", due_date=None)
        e["seller"] = dict(e["seller"], name="Musterpay Limited", tax_number=None)
        e["payment"] = {"iban": None, "bic": None, "reference": None}
        e["totals"] = {"net_total": 0, "tax_total": None, "gross_total": 0, "prepaid": None, "amount_due": 0}
        e["vat_breakdown"] = []
        W.extraktion, W.einordnung = e, einordnung
        W.zahlungsbericht = dict({"verarbeitet": "€295.36", "gebuehren": "€3.33", "abzuege": "€0.00",
                                  "ausgezahlt": "€237.03", "offen": "€55.00"}, **summen)
        W.docs[110] = {"id": 110, "content": "x", "title": "Scan_9", "tags": [5], "custom_fields": [], "owner": None,
                       "original": b"%PDF ZBERICHT 1", "archive": b"A"}
        return np

    def test_zahlungsbericht_felder_ohne_sidecar(self):
        for einordnung in ("zahlungsbericht", "gutschrift", "sonstiges"):   # auch wenn das Modell falsch einordnet
            with self.subTest(einordnung=einordnung):
                W.reset()
                np = self.zbericht_vorbereiten(einordnung)
                np.ein_durchlauf()
                self.assertEqual(self.tagnamen(110), {"Zahlungsbericht"})           # keine Rechnungs-Tags, kein Pruef-Tag
                self.assertEqual(self.feld(110, "Erkannt: Belegart"), "zahlungsbericht")
                self.assertEqual(self.feld(110, "Erkannt: Betrag brutto"), "EUR295.36")
                self.assertEqual(self.feld(110, "Erkannt: Gebühren"), "EUR3.33")
                self.assertEqual(self.feld(110, "Erkannt: Zahlbetrag"), "EUR237.03")
                self.assertEqual(self.feld(110, "Erkannt: Rechnungssteller"), "Musterpay Limited")
                self.assertIsNone(self.feld(110, "Erkannt: Betrag netto"))
                self.assertIsNone(self.feld(110, "Erkannt: Sidecar"))
                self.assertEqual(W.docs[110]["title"], "2026-11-19 Musterpay Limited Zahlungsbericht 237,03 EUR")

    def test_zahlungsbericht_nur_belegte_werte(self):
        np = self.zbericht_vorbereiten(ausgezahlt="€999.99")            # steht nicht im Text
        np.ein_durchlauf()
        self.assertIsNone(self.feld(110, "Erkannt: Zahlbetrag"))
        self.assertEqual(self.feld(110, "Erkannt: Betrag brutto"), "EUR295.36")
        self.assertNotIn("nopaper prüfen", self.tagnamen(110))           # reine Information: kein Pruef-Tag
        self.assertEqual(W.docs[110]["title"], "2026-11-19 Musterpay Limited Zahlungsbericht")

    def test_zahlungsbericht_nichts_gelesen_geht_in_die_pruefung(self):
        np = self.zbericht_vorbereiten(verarbeitet=None, gebuehren=None, ausgezahlt=None)
        np.ein_durchlauf()
        self.assertIn("nopaper prüfen", self.tagnamen(110))

    # ------------------------------------------------------------------ Mahnung (E77)
    def mahnung_vorbereiten(self, **totals):
        d = json.loads((self.tmp / "config.json").read_text())
        d.setdefault("kategorie_tags", {})["mahnung"] = ["Mahnung"]
        d["tags"]["aktenzeichen"] = True
        (self.tmp / "config.json").write_text(json.dumps(d))
        W.tags[max(W.tags) + 1] = "Mahnung"
        W.tags[max(W.tags) + 1] = "7 A 1234/26 MS"
        np = self.paperless_zuerst()
        e = copy.deepcopy(LLM_RECHNUNG)
        e.update(invoice_number=None, issue_date="2026-03-04", due_date=None)
        e["seller"] = dict(e["seller"], name="Musterkasse des Landes", tax_number=None)
        e["payment"] = {"iban": "DE89 3704 0044 0532 0130 00", "bic": None, "reference": "0912340001234"}
        e["totals"] = dict({"net_total": None, "tax_total": None, "gross_total": None, "prepaid": None,
                            "amount_due": 346.00}, **totals)
        e["vat_breakdown"] = []
        W.extraktion, W.einordnung = e, "mahnung"
        return np

    def test_mahnung_zahlungsangaben_ohne_buchungsvorschlag(self):
        np = self.mahnung_vorbereiten()
        W.docs[99] = {"id": 99, "content": "x", "title": "Scan_0001", "tags": [3, 5], "custom_fields": [],
                      "owner": None, "original": b"%PDF MAHNUNG 1", "archive": b"A"}
        np.ein_durchlauf()
        self.assertEqual(self.tagnamen(99), {"Scan", "Mahnung", "7 A 1234/26 MS"})    # keine Rechnungs-Tags
        self.assertEqual(self.feld(99, "Erkannt: Belegart"), "mahnung")
        self.assertEqual(self.feld(99, "Erkannt: Zahlbetrag"), "EUR346.00")
        self.assertEqual(self.feld(99, "IBAN"), "DE89370400440532013000")
        self.assertEqual(self.feld(99, "Erkannt: Verwendungszweck"), "0912340001234")
        self.assertEqual(self.feld(99, "Erkannt: Rechnungssteller"), "Musterkasse des Landes")
        self.assertEqual(self.feld(99, "Erkannt: Rechnungsdatum"), "2026-03-04")
        self.assertIsNone(self.feld(99, "Erkannt: Betrag brutto"))
        self.assertIsNone(self.feld(99, "Erkannt: Sidecar"))                           # kein Buchungsvorschlag
        self.assertEqual(W.docs[99]["title"], "2026-03-04 Musterkasse des Landes Mahnung 346,00 EUR")
        self.assertEqual(len(W.patches), 1)
        # kein Bild-Rueckfall und keine zweite Lesung fuer ein Dokument, das keine Rechnung ist
        self.assertFalse([c for c in W.llm_calls if c[2]])

    def test_mahnung_ohne_belegten_betrag_geht_in_die_pruefung(self):
        np = self.mahnung_vorbereiten(amount_due=999.99)          # steht nicht im Text
        W.docs[99] = {"id": 99, "content": "x", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF MAHNUNG 2", "archive": b"A"}
        np.ein_durchlauf()
        self.assertIsNone(self.feld(99, "Erkannt: Zahlbetrag"))
        self.assertIn("nopaper prüfen", self.tagnamen(99))
        self.assertEqual(self.feld(99, "Erkannt: Belegart"), "mahnung")

    def test_kontext_faellt_nicht_zurueck(self):
        o = llm.Ollama("http://127.0.0.1:1", num_ctx=65536)
        self.assertEqual([o.kontext("a", k) for k in (8192, 16384, 8192, 65536, 8192)],
                         [8192, 16384, 16384, 65536, 16384])     # nach dem langen Dokument wieder die mittlere Stufe
        self.assertEqual(o.kontext("b", 4096), 4096)             # je Modell getrennt

    def test_kontext_fest_fuer_geteiltes_modell(self):
        o = llm.Ollama("http://127.0.0.1:1", num_ctx=32768, fest={"gross": 32768})
        self.assertEqual([o.kontext("gross", k) for k in (4096, 8192, 16384, 65536)], [32768] * 4)
        self.assertEqual(o.kontext("bild", 16384), 16384)        # andere Modelle wie bisher

    def test_kontext_fest_einstellung(self):
        d = json.loads((self.tmp / "config.json").read_text())
        self.assertEqual(config.load(self.tmp / "config.json").kontext_fest, {})
        d["modelle"]["kontext"] = 32768
        for falsch in ([], {"m": "32768"}, {"m": True}, {"m": 1024}, {"m": 16384}, {"": 32768}):
            d["modelle"]["kontext_fest"] = falsch
            (self.tmp / "config.json").write_text(json.dumps(d))
            with self.assertRaises(config.ConfigError):
                config.load(self.tmp / "config.json")
        d["modelle"]["kontext_fest"] = {"gross": 32768}
        (self.tmp / "config.json").write_text(json.dumps(d))
        self.assertEqual(config.load(self.tmp / "config.json").kontext_fest, {"gross": 32768})

    def test_vorlauf_einstellung(self):
        d = json.loads((self.tmp / "config.json").read_text())
        for falsch in (0, 9, "3", True):
            d["vorlauf"] = falsch
            (self.tmp / "config.json").write_text(json.dumps(d))
            with self.assertRaises(config.ConfigError):
                config.load(self.tmp / "config.json")
        d["vorlauf"] = 1
        (self.tmp / "config.json").write_text(json.dumps(d))
        self.assertEqual(config.load(self.tmp / "config.json").vorlauf, 1)

    @unittest.skipUnless(shutil.which("pdftoppm"), "pdftoppm fehlt")
    def test_codes_schnelles_bildformat_mit_rueckfall(self):
        from nopaper import codes
        # kleinste gueltige PDF mit einer leeren Seite
        teile = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                 b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>"]
        pdf, stellen = b"%PDF-1.4\n", []
        for i, t in enumerate(teile, 1):
            stellen.append(len(pdf))
            pdf += b"%d 0 obj\n" % i + t + b"\nendobj\n"
        xref = len(pdf)
        pdf += b"xref\n0 4\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in stellen)
        pdf += b"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
        original = self.tmp / "muster.pdf"
        original.write_bytes(pdf)
        xml = ("<barcodes xmlns='http://zbar.sourceforge.net/2008/barcode'><source href='x'><index num='0'>"
               "<symbol type='CODE-128'><data>MUSTER-1</data></symbol></index></source></barcodes>")
        werkzeuge = self.tmp / "bin"
        werkzeuge.mkdir()
        spur = self.tmp / "zbar.spur"

        def zbar(skript: str) -> None:
            (werkzeuge / "zbarimg").write_text("#!/bin/sh\necho \"$@\" >> %s\n%s" % (spur, skript))
            (werkzeuge / "zbarimg").chmod(0o755)

        alt = os.environ["PATH"]
        os.environ["PATH"] = f"{werkzeuge}:{alt}"
        try:
            zbar(f"echo \"{xml}\"\n")
            self.assertEqual([c.inhalt for c in codes.lesen(original, self.tmp / "w1")], ["MUSTER-1"])
            self.assertIn(".pgm", spur.read_text())
            self.assertNotIn(".png", spur.read_text())              # das schnelle Format reicht
            spur.unlink()
            # ein zbarimg, das PGM nicht lesen kann: zweiter Versuch mit PNG
            zbar(f"case \"$*\" in *.pgm*) exit 1;; esac\necho \"{xml}\"\n")
            self.assertEqual([c.inhalt for c in codes.lesen(original, self.tmp / "w2")], ["MUSTER-1"])
            self.assertIn(".png", spur.read_text())
        finally:
            os.environ["PATH"] = alt
        self.assertFalse((self.tmp / "w1" / "codes").exists())

    def test_stoppuhr(self):
        from nopaper.pipeline import Stoppuhr
        u = Stoppuhr(vorlauf=4.2)
        u.runde("lesen")
        u.runde("schreiben")
        self.assertRegex(str(u), r"^vorlauf:4,lesen:\d+,schreiben:\d+$")

    def test_fehlerantwort_nur_feldnamen(self):
        from nopaper.paperless import _fehlerschluessel
        antwort = json.dumps({"custom_fields": [{}, {"non_field_errors": ["Wert 'Muster 11:00 Uhr' ungueltig"]}],
                              "Muster GmbH": ["x"]}).encode()
        self.assertEqual(_fehlerschluessel(antwort), "custom_fields,non_field_errors")
        self.assertEqual(_fehlerschluessel(b"<html>"), "")

    def test_betrag_null_ist_kein_gelesener_betrag(self):
        # E81: Uebersicht mit vielen Betraegen, das Modell liefert 0,00 (steht woertlich im Text): kein Titel
        # "... 0,00 EUR", kein Sidecar, sondern Volltext-Weg mit Pruef-Tag
        np = self.paperless_zuerst()
        e = copy.deepcopy(LLM_RECHNUNG)
        e["totals"] = {"net_total": 0, "tax_total": None, "gross_total": 0, "prepaid": None, "amount_due": 0}
        e["vat_breakdown"] = []
        W.extraktion, W.einordnung = e, "gutschrift"
        W.docs[86] = {"id": 86, "content": "", "title": "Scan_7", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG null", "archive": b"A"}
        np.ein_durchlauf()
        self.assertEqual(self.tagnamen(86), {"nopaper prüfen"})
        self.assertEqual(W.docs[86]["title"], "Scan_7")
        self.assertIsNone(self.feld(86, "Erkannt: Sidecar"))
        self.assertIsNone(self.feld(86, "Erkannt: Betrag brutto"))

    def test_beleg_ohne_lesbaren_betrag_geht_in_die_pruefung(self):
        # sieht nach Rechnung aus, aber der Betrag wurde nicht gelesen: Volltext-Weg MIT Pruef-Tag
        e = copy.deepcopy(LLM_RECHNUNG)
        e["totals"] = {"net_total": None, "tax_total": None, "gross_total": None, "prepaid": None,
                       "amount_due": None}
        e["vat_breakdown"] = []
        W.extraktion = e
        W.docs[86] = {"id": 86, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG ohne betrag", "archive": b"A"}
        self.np.nachbearbeitung_abfragen()
        self.assertEqual(self.tagnamen(86), {"nopaper prüfen"})
        self.assertFalse(list((self.tmp / "aus").glob("*.xml")))

    def test_ladung_nur_eingerichtete_felder(self):
        np = self.mit_termin(felder=("termin",))
        W.docs[81] = {"id": 81, "content": "x", "tags": [self.tt], "custom_fields": [], "owner": None,
                      "original": b"%PDF LADUNG 2", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(len(W.docs[81]["custom_fields"]), 1)
        self.assertEqual(self.feld(81, "Erkannt: Termin"), "2027-01-15")

    def test_umladung_mehrdeutig_geht_in_die_pruefung(self):
        np = self.mit_termin()
        W.docs[82] = {"id": 82, "content": "x", "tags": [self.tt], "custom_fields": [], "owner": None,
                      "original": b"%PDF UMLADUNG", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.feld(82, "Erkannt: Termin"), "2027-01-15")   # der als neu bezeichnete Termin
        self.assertEqual(self.feld(82, "Erkannt: Terminzeit"), "11:00 Uhr, Saal 2")
        self.assertEqual(self.tagnamen(82), set())                           # eindeutig: kein Pruef-Tag

    def test_brief_bekommt_keine_termin_felder(self):
        np = self.mit_termin()
        W.docs[83] = {"id": 83, "content": "x", "tags": [self.tt], "custom_fields": [], "owner": None,
                      "original": b"%PDF BRIEF t", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual((W.docs[83]["custom_fields"], W.docs[83]["tags"]), ([], []))

    def test_ohne_termin_felder_bleibt_der_volltext_weg_wie_bisher(self):
        W.docs[84] = {"id": 84, "content": "x", "tags": [next(i for i, n in W.tags.items() if n == "totext")],
                      "custom_fields": [], "owner": None, "original": b"%PDF LADUNG 3", "archive": b"A"}
        self.np.nachbearbeitung_abfragen()
        self.assertEqual(W.docs[84]["custom_fields"], [])
        self.assertEqual(W.patches, [(84, ["content", "tags"])])

    def test_termin_regeln(self):
        from nopaper import termin
        e = termin.erkennen
        self.assertEqual(e(LADUNG_TEXT)[1], ["TERMIN_ERKANNT"])
        w, c = e("Ladung\nSie werden geladen zum Termin am Dienstag, 3. März 2027 um 9.30 Uhr in Saal 4.\n")
        self.assertEqual((w["termin"].isoformat(), w["terminzeit"], c), ("2027-03-03", "09:30 Uhr, Saal 4",
                                                                         ["TERMIN_ERKANNT"]))
        w, c = e("Ladung zum Termin\nTermin zur Erörterung: 02.02.2027, 14 Uhr, Raum 1.07\n")
        self.assertEqual((w["termin"].isoformat(), w["terminzeit"]), ("2027-02-02", "14:00 Uhr, Raum 1.07"))
        # keine Ladung: nichts, auch wenn ein Termin mit Uhrzeit im Text steht
        self.assertEqual(e("Sehr geehrte Frau Muster, Ihr Termin ist am 03.12.2026 um 10:00 Uhr.\n"), ({}, []))
        self.assertEqual(e("Einladung zur Mitgliederversammlung\nTermin: 03.12.2026, 19:00 Uhr\n"), ({}, []))
        # Ladung, aber kein sicherer Termin: Feld leer, Hinweis fuer die Pruefung
        self.assertEqual(e("Ladung\nTermin zur Verhandlung am 15.01.2027.\n"), ({}, ["TERMIN_NICHT_ERKANNT"]))
        self.assertEqual(e("Ladung\nTermin wird anberaumt auf Freitag, den 15.O1.2027, 11:00 Uhr\n"),
                         ({}, ["TERMIN_NICHT_ERKANNT"]))                  # Lesefehler im Datum
        self.assertEqual(e("Musterstadt, 12.11.2026\nLadung\nSie werden geladen. Näheres folgt.\n"),
                         ({}, ["TERMIN_NICHT_ERKANNT"]))                  # das Briefdatum ist kein Termin
        self.assertEqual(e("Ladung\nTermin anberaumt auf 31.02.2027, 11:00 Uhr\n")[1], ["TERMIN_NICHT_ERKANNT"])
        # Verlegung (E71): der neue Termin zaehlt, auch wenn er frueher liegt und spaeter im Text steht
        w, c = e("Ladung\nSehr geehrte Frau Mustermann, der Termin 17. Dezember 2026, 13:00 Uhr ist durch\n"
                 "richterliche Verfügung verlegt worden auf: Donnerstag, 10.12.2026, 11:00 Uhr, Saal 3\n")
        self.assertEqual((w["termin"], w["terminzeit"], c),
                         (dt.date(2026, 12, 10), "11:00 Uhr, Saal 3", ["TERMIN_ERKANNT", "TERMIN_VERLEGT"]))
        w, c = e("Umladung\nTermin am 10.12.2026, 10:00 Uhr entfaellt. Sie werden nunmehr auf den\n"
                 "15.01.2027, 9 Uhr geladen.\n")
        self.assertEqual((w["termin"], c), (dt.date(2027, 1, 15), ["TERMIN_ERKANNT", "TERMIN_VERLEGT"]))
        # zwei Termine ohne Angabe, welcher gilt: nicht raten
        w, c = e("Ladung\nTermin am 10.12.2026, 10:00 Uhr. Weiterer Termin zur Verhandlung am 15.01.2027, 9 Uhr.\n")
        self.assertEqual((w.get("termin"), c), (None, ["TERMIN_MEHRDEUTIG"]))
        # zwei als neu bezeichnete Termine: ebenfalls nicht raten
        w, c = e("Ladung\nTermin verlegt auf 10.12.2026, 10:00 Uhr. Termin verlegt auf 15.01.2027, 9 Uhr.\n")
        self.assertEqual(c, ["TERMIN_MEHRDEUTIG"])
        # Aktenzeichen als Tag (E70)
        t = termin.aktenzeichen_tags
        text = "Az.: 7 A 1234/26 MS\nIhr Zeichen 17 A 1234/26, Rechnung 2025/26"
        self.assertEqual(t(text, {"7 a 1234/26": 1, "rechnung": 2, "3 k 99/25": 3}), ([1], False))
        self.assertEqual(t(text, {"7 a 1234/26": 1, "7 a 1234/26 ms": 4}), ([4], False))   # der laengere zaehlt
        self.assertEqual(t(text, {"az 7a 1234 / 26": 1}), ([1], False))                    # Schreibweise frei
        self.assertEqual(t("Az. 7 A\n1234/26", {"7 a 1234/26": 1}), ([1], False))           # Zeilenumbruch
        self.assertEqual(t(text, {"a 1234/2": 1, "7 a 1234/261": 2, "234/26": 3}), ([], False))  # keine Teilstuecke
        self.assertEqual(t(text, {"7 a 1234/26": 1, "17 a 1234/26": 5}), ([1, 5], True))    # zwei Verfahren: beide
        self.assertEqual(t("12 K 2059/21, BFH IX R 19/22", {"12 k 2059/21": 1, "ix r 19/22": 2, "x r 19/22": 3}),
                         ([1, 2], True))                                                  # zwei Instanzen
        # zwei verschiedene Aktenzeichen: keines uebernehmen
        w, _ = e("Ladung\nAz.: 7 A 1234/26\nAktenzeichen: 3 K 99/25\nTermin anberaumt auf 15.01.2027, 11:00 Uhr\n")
        self.assertNotIn("aktenzeichen", w)
        self.assertEqual(w["termin"].isoformat(), "2027-01-15")

    def test_paperless_zuerst_konfiguration(self):
        d = json.loads((self.tmp / "config.json").read_text())

        def laden(**aend):
            x = copy.deepcopy(d)
            for k, v in aend.items():
                if v is None:
                    x.pop(k, None)
                else:
                    x[k] = v
            (self.tmp / "c2.json").write_text(json.dumps(x))
            return config.load(self.tmp / "c2.json")
        self.assertEqual(laden().betriebsart, "scanner")                       # Standard bleibt wie bisher
        with self.assertRaisesRegex(config.ConfigError, "betriebsart"):
            laden(betriebsart="irgendwas")
        with self.assertRaisesRegex(config.ConfigError, "felder.sidecar"):      # ohne Sidecar-Feld kein Start
            laden(betriebsart="paperless")
        mit = dict(d["felder"], sidecar="Erkannt: Sidecar")
        with self.assertRaisesRegex(config.ConfigError, "nur in der betriebsart"):
            laden(felder=mit)
        self.assertTrue(laden(betriebsart="paperless", felder=mit, eingang=None, ausgang=None).zustandslos)
        with self.assertRaisesRegex(config.ConfigError, "kumero"):
            laden(betriebsart="paperless", felder=mit,
                  kumero={"url": "https://k.example.org", "mandant": "p", "token_datei": "/x"})
        with self.assertRaisesRegex(config.ConfigError, "Pflichtangabe fehlt: eingang"):
            laden(eingang=None)                                                 # Scanner-Betrieb braucht die Ordner

    def test_ausloeser_an_einem_brief_nimmt_den_volltext_weg(self):
        # E69: ein Dokument mit dem Ausloeser, das keine Rechnung ist, wird nicht zur Rechnung erklaert,
        # sondern wie im Volltext-Weg behandelt – ohne Pruef-Tag, ein Brief ist kein Fehler
        W.einordnung = "brief"
        W.docs[90] = {"id": 90, "content": "x", "tags": [3, 5], "custom_fields": [{"field": 99, "value": "x"}],
                      "owner": None, "original": b"%PDF BRIEF kein beleg", "archive": b"A"}
        self.assertEqual(self.np.nachbearbeitung_abfragen(), 1)
        self.assertEqual(self.tagnamen(90), {"Scan"})                         # Ausloeser weg, kein Pruef-Tag
        self.assertEqual(W.patches, [(90, ["content", "tags"])])              # nur Volltext und Tags
        self.assertIn("Unterlagen", W.docs[90]["content"])
        self.assertEqual(W.docs[90]["custom_fields"], [{"field": 99, "value": "x"}])   # keine Rechnungsfelder
        self.assertFalse(list((self.tmp / "aus").glob("*.xml")))              # kein Sidecar
        # das naechste Dokument laeuft normal weiter
        W.einordnung = "rechnung"
        W.docs[91] = {"id": 91, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG danach", "archive": b"A"}
        self.np.nachbearbeitung_abfragen()
        self.assertIn("Rechnung", self.tagnamen(91))

    def test_von_hand_erzwungen_bleibt_moeglich(self):
        W.einordnung = "brief"
        W.docs[92] = {"id": 92, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG von hand", "archive": b"A"}
        self.np.nachbearbeiten(92, erzwingen=True)
        self.assertIn("Rechnung", self.tagnamen(92))
        _, note = self.note(92)
        self.assertIn("EINORDNUNG_UEBERSTIMMT", note["pruefhinweise"])

    def test_abgelehnte_anfrage_wird_nicht_fuenfmal_wiederholt(self):
        # paperless lehnt den Schreibvorgang ab (HTTP 400): sofort Ausloeser weg und Pruef-Tag, kein Warten
        from nopaper.paperless import PaperlessFehler
        echt, aufrufe = self.np.pl.aendern, []

        def aendern(doc_id, daten):
            aufrufe.append(sorted(daten))
            if "custom_fields" in daten:
                raise PaperlessFehler("PAPERLESS_HTTP_400", "/api/documents/93/")
            return echt(doc_id, daten)
        self.np.pl.aendern = aendern
        W.docs[93] = {"id": 93, "content": "alt", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG abgelehnt", "archive": b"A"}
        self.np.nachbearbeitung_abfragen()
        self.assertEqual(self.tagnamen(93), {"nopaper prüfen"})
        self.assertEqual(W.docs[93]["content"], "alt")
        self.assertIsNone(self.np.state.nach(93))                             # kein weiterer Versuch vorgemerkt
        self.assertEqual(aufrufe[-1], ["tags"])

    # ------------------------------------------------------------------ Rechnungsnummer von Hand (E64)
    def handnr(self, erst, bild, nuextract=False):
        """Nachbearbeitung eines Scans mit handschriftlicher Nummer; erst/bild = Nummer der ersten Lesung bzw.
        des Bild-Rueckfalls (None = nicht gelesen)."""
        from nopaper import ocr

        def ext(nr):
            e = copy.deepcopy(LLM_RECHNUNG)
            e["invoice_number"] = nr
            e["payment"]["reference"] = None
            return e
        W.extraktion, W.bild_extraktion = ext(erst), ext(bild)
        if nuextract:
            self.cfg.extraktor, self.cfg.modell_extraktion = "nuextract3", "numind/nuextract3:Q6_K"
            self.cfg.nuextract_eingabe = "bild"
        W.docs[95] = {"id": 95, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF HANDNR", "archive": b"A"}
        alt = ocr.seiten_als_bilder
        ocr.seiten_als_bilder = lambda *a, **k: ["QklMRA=="]
        try:
            self.np.nachbearbeitung_abfragen()
        finally:
            ocr.seiten_als_bilder = alt
        _, note = self.note(95)
        return self.feld(95, "Erkannt: Rechnungsnummer"), note

    def test_handschriftliche_nummer_nur_vom_bildmodell_gelesen(self):
        nr, note = self.handnr(erst=None, bild="241126-07")
        self.assertEqual(nr, "241126-07")                                   # steht im Feld ...
        self.assertEqual(note["pruefstatus"], "pruefen")                    # ... aber ein Mensch bestaetigt sie
        self.assertIn("RECHNUNGSNUMMER_AUS_BILD", note["pruefhinweise"])
        self.assertIn("RECHNUNGSNUMMER_NICHT_IM_TEXT", note["pruefhinweise"])
        self.assertNotIn("FEHLT_RECHNUNGSNUMMER", note["pruefhinweise"])

    def test_handschriftliche_nummer_von_zwei_bildmodellen_gleich_gelesen(self):
        nr, note = self.handnr(erst="241126-07", bild="241126-07", nuextract=True)
        self.assertEqual(nr, "241126-07")
        self.assertEqual(note["pruefstatus"], "ok", note.get("pruefhinweise"))
        self.assertIn("RECHNUNGSNUMMER_ZWEI_BILDLESUNGEN", note["pruefhinweise"])

    def test_handschriftliche_nummer_verschieden_gelesen(self):
        nr, note = self.handnr(erst="241126-07", bild="247126-01", nuextract=True)
        self.assertEqual(nr, "241126-07")
        self.assertEqual(note["pruefstatus"], "pruefen")
        self.assertIn("RECHNUNGSNUMMER_NICHT_IM_TEXT", note["pruefhinweise"])
        self.assertNotIn("RECHNUNGSNUMMER_ZWEI_BILDLESUNGEN", note["pruefhinweise"])

    def test_handschriftliche_nummer_textmodell_und_bildmodell_zaehlen_nicht_als_zwei_bildlesungen(self):
        # die erste Lesung kam vom Textmodell (das die Handschrift gar nicht sehen kann): keine Bestaetigung
        nr, note = self.handnr(erst="241126-07", bild="241126-07", nuextract=False)
        self.assertEqual(note["pruefstatus"], "pruefen")

    def test_rechnungsnummer_bezeichnung(self):
        b = invoice.rechnungsnummer_bezeichnet
        for t in ("RE-Nr. ............", "Rechnungs-Nr.:", "Rechnungsnummer", "Rg.-Nr. 5", "Rechnung Nr. 12",
                  "Beleg-Nr.", "Invoice No"):
            self.assertTrue(b(t), t)
        for t in ("Kunden-Nr. 4711", "St.-Nr. 12/345/67890", "Tel.-Nr. 030 1234", "Rechnung vom 03.11.2026"):
            self.assertFalse(b(t), t)

    def test_dokumentdatum_nur_bei_gesichertem_datum(self):
        np = self.paperless_zuerst()
        e = copy.deepcopy(LLM_RECHNUNG)
        e["issue_date"] = "2026-10-09"                        # steht nicht im Text -> DATUM_NICHT_IM_TEXT
        W.extraktion = e
        W.docs[96] = {"id": 96, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG datum", "archive": b"A", "created": "1983-08-25"}
        np.ein_durchlauf()
        self.assertEqual(W.docs[96]["created"], "1983-08-25")  # unsicheres Datum: paperless-Datum bleibt
        self.assertNotIn((96, ["created"]), W.patches)

    def test_dokumentdatum_abschaltbar_und_fehler_haelt_nicht_auf(self):
        from nopaper.paperless import PaperlessFehler
        np = self.paperless_zuerst(dokumentdatum_setzen=False)
        W.docs[97] = {"id": 97, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG aus", "archive": b"A"}
        np.ein_durchlauf()
        self.assertEqual(W.patches, [(97, ["content", "custom_fields", "tags", "title"])])
        del W.docs[97]                                    # sonst gaelte das naechste als Duplikat
        np = self.paperless_zuerst(dokumentdatum_setzen=True)
        echt = np.pl.aendern

        def aendern(doc_id, daten):
            if "created" in daten:
                raise PaperlessFehler("PAPERLESS_HTTP_400", "/api/documents/98/")
            return echt(doc_id, daten)
        np.pl.aendern = aendern
        W.docs[98] = {"id": 98, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG zwei", "archive": b"A"}
        np.ein_durchlauf()
        self.assertEqual(self.tagnamen(98), {"Rechnung", "Eingangsrechnung"})   # Beleg trotzdem fertig, kein Pruef-Tag
        self.assertIsNone(np.state.nach(98))

    def test_geburtsdatum_ist_kein_rechnungsdatum(self):
        g = invoice.datum_ist_geburtsdatum
        import datetime
        d = datetime.date(1983, 8, 25)
        self.assertTrue(g(d, "Patient: Muster, Max geb. 25.08.1983\nBerlin, d. ............"))
        self.assertTrue(g(d, "Geburtsdatum: 25.08.1983"))
        self.assertTrue(g(d, "Max Muster, geboren am 25.08.1983 in Musterstadt"))
        self.assertTrue(g(d, "Muster, Max *25.08.1983"))
        self.assertFalse(g(d, "Rechnungsdatum 25.08.1983"))
        self.assertFalse(g(d, "geb. 25.08.1983\nRechnung vom 25.08.1983"))   # steht auch ohne Geburtsbezeichnung da
        self.assertFalse(g(d, "Gebuehr faellig am 25.08.1983"))               # "Geb" in "Gebuehr" zaehlt nicht
        self.assertFalse(g(d, "kein Datum im Text"))
        # in der Auswertung: das Datum wird verworfen und der Beleg geht wegen fehlendem Datum in die Pruefung
        raw = copy.deepcopy(LLM_RECHNUNG)
        raw["issue_date"] = "1983-08-25"
        i = invoice.normalize(raw, "Test GmbH")
        text = RECHNUNG_TEXT.replace("Datum 03.11.2026", "Patient geb. 25.08.1983")
        self.assertIn("RECHNUNGSDATUM_VERWORFEN", invoice.complete_vat(i, text))
        self.assertIsNone(i["issue_date"])
        self.assertIn("FEHLT_RECHNUNGSDATUM", invoice.validate(i, text))

    def test_handschriftliches_datum_und_betrag_von_zwei_bildmodellen(self):
        # Datum und Betrag von Hand: nicht im erkannten Text, aber beide Bildmodelle lesen dasselbe
        from nopaper import ocr
        e = copy.deepcopy(LLM_RECHNUNG)
        e.update(issue_date="2026-11-17", due_date=None)
        e["payment"]["reference"] = None
        e["totals"].update(net_total=2468.10, gross_total=2468.10, amount_due=2468.10)
        e["vat_breakdown"][0]["basis"] = 2468.10
        W.extraktion, W.bild_extraktion = e, copy.deepcopy(e)
        self.cfg.extraktor, self.cfg.modell_extraktion = "nuextract3", "numind/nuextract3:Q6_K"
        self.cfg.nuextract_eingabe = "bild"
        W.docs[99] = {"id": 99, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                      "original": b"%PDF RECHNUNG handschrift", "archive": b"A"}
        alt = ocr.seiten_als_bilder
        ocr.seiten_als_bilder = lambda *a, **k: ["QklMRA=="]
        try:
            self.np.nachbearbeitung_abfragen()
            _, note = self.note(99)
            self.assertIn("DATUM_ZWEI_BILDLESUNGEN", note["pruefhinweise"])
            self.assertIn("BRUTTO_ZWEI_BILDLESUNGEN", note["pruefhinweise"])
            self.assertNotIn("DATUM_NICHT_IM_TEXT", note["pruefhinweise"])
            self.assertNotIn("BRUTTO_NICHT_IM_TEXT", note["pruefhinweise"])
            # lesen die beiden verschieden, bleibt der Beleg in der Pruefung
            W.bild_extraktion["issue_date"] = "2026-11-11"
            W.docs[99]["tags"] = [5]
            self.np.nachbearbeitung_abfragen()
            _, note = self.note(99)
            self.assertIn("DATUM_NICHT_IM_TEXT", note["pruefhinweise"])
            self.assertEqual(note["pruefstatus"], "pruefen")
        finally:
            ocr.seiten_als_bilder = alt

    # ------------------------------------------------------------------ Strich- und QR-Codes (E67)
    GIRO = "BCD\n002\n1\nSCT\nCOBADEFFXXX\nPraxis Dr. Beispiel\nDE89370400440532013000\nEUR1234.56\n\n\nRE-2026-0815 Kunde 4711"

    def mit_codes(self, gelesen, felder=("barcode", "qrcode")):
        from nopaper import codes
        namen = {"barcode": "Erkannt: Barcode", "qrcode": "Erkannt: QR-Code"}
        d = json.loads((self.tmp / "config.json").read_text())
        for k in felder:
            d["felder"][k] = namen[k]
        (self.tmp / "config.json").write_text(json.dumps(d))
        if hasattr(self.np.state, "db"):
            self.np.state.db.close()
        self.cfg = config.load(self.tmp / "config.json")
        self.aufrufe = []

        def lesen(original, workdir):
            self.aufrufe.append(original.name)
            return [codes.Code(t, i) for t, i in gelesen]
        self.np = Nopaper(self.cfg, ocr_text=fake_ocr, seite_als_bild=lambda o, w: "QklMRA==",
                          zweite_lesung=lambda o, w, s="deu": "", codes_lesen=lesen)
        return self.np

    def test_strichcode_und_qr_in_felder_rechnung(self):
        np = self.mit_codes([("CODE-128", "123456789-1234567-7654321"), ("QR-Code", "https://example.org/x")])
        W.docs[100] = {"id": 100, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                       "original": b"%PDF RECHNUNG code", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.feld(100, "Erkannt: Barcode"), "123456789-1234567-7654321")
        self.assertEqual(self.feld(100, "Erkannt: QR-Code"), "https://example.org/x")
        self.assertEqual(self.feld(100, "Erkannt: Rechnungsnummer"), "RE-2026-0815")   # uebrige Felder wie bisher

    def test_strichcode_im_volltext_weg(self):
        np = self.mit_codes([("CODE-128", "A-1"), ("CODE-128", "B-2"), ("QR-Code", "eins"), ("QR-Code", "zwei")])
        tt = next(i for i, n in W.tags.items() if n == "totext")
        W.docs[101] = {"id": 101, "content": "x", "tags": [tt], "custom_fields": [], "owner": None,
                       "original": b"%PDF BRIEF code", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.feld(101, "Erkannt: Barcode"), "A-1 | B-2")
        self.assertEqual(self.feld(101, "Erkannt: QR-Code"), "eins\n---\nzwei")

    def test_ohne_code_felder_wird_im_volltext_weg_nichts_geschrieben(self):
        # gelesen wird seit E78 im Vorlauf, bevor feststeht, ob es eine Rechnung ist; geschrieben nur in Felder
        np = self.mit_codes([("CODE-128", "A-1")], felder=())
        tt = next(i for i, n in W.tags.items() if n == "totext")
        W.docs[102] = {"id": 102, "content": "x", "tags": [tt], "custom_fields": [], "owner": None,
                       "original": b"%PDF BRIEF ohne", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(W.docs[102]["custom_fields"], [])

    def test_girocode_liefert_iban_und_verwendungszweck(self):
        # das Modell hat die IBAN falsch und den Zweck gar nicht gelesen; der Ueberweisungs-Code geht vor
        e = copy.deepcopy(LLM_RECHNUNG)
        e["payment"] = {"iban": "DE89 3704 0044 0532 0130 99", "bic": None, "reference": None}
        W.extraktion = e
        np = self.mit_codes([("QR-Code", self.GIRO)], felder=())
        W.docs[103] = {"id": 103, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                       "original": b"%PDF RECHNUNG giro", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        self.assertEqual(self.feld(103, "IBAN"), "DE89370400440532013000")
        self.assertEqual(self.feld(103, "Erkannt: Verwendungszweck"), "RE-2026-0815 Kunde 4711")
        _, note = self.note(103)
        for code in ("IBAN_AUS_QR", "VERWENDUNGSZWECK_AUS_QR", "BETRAG_IM_QR"):
            self.assertIn(code, note["pruefhinweise"])
        self.assertEqual(note["pruefstatus"], "ok", note["pruefhinweise"])

    def test_girocode_mit_anderem_betrag_geht_in_die_pruefung(self):
        np = self.mit_codes([("QR-Code", self.GIRO.replace("EUR1234.56", "EUR999.00"))], felder=())
        W.docs[104] = {"id": 104, "content": "", "tags": [5], "custom_fields": [], "owner": None,
                       "original": b"%PDF RECHNUNG giro2", "archive": b"A"}
        np.nachbearbeitung_abfragen()
        _, note = self.note(104)
        self.assertIn("QR_BETRAG_ABWEICHEND", note["pruefhinweise"])
        self.assertEqual(note["pruefstatus"], "pruefen")

    def test_codes_regeln(self):
        from nopaper import codes
        g = codes.girocode(self.GIRO)
        self.assertEqual((g.iban, g.betrag, g.zweck, g.name),
                         ("DE89370400440532013000", Decimal("1234.56"), "RE-2026-0815 Kunde 4711",
                          "Praxis Dr. Beispiel"))
        self.assertIsNone(codes.girocode("https://example.org"))
        self.assertIsNone(codes.girocode("BCD\n002\n1\nSCT\n\nName\nkeine iban"))
        ohne = codes.girocode("BCD\n001\n1\nSCT\nBIC\nName\nDE89 3704 0044 0532 0130 00")
        self.assertEqual((ohne.iban, ohne.betrag, ohne.zweck), ("DE89370400440532013000", None, ""))
        # strukturierte Referenz geht dem freien Verwendungszweck vor
        self.assertEqual(codes.girocode(self.GIRO.replace("\n\n\nRE-", "\n\nRF18539007547034\nRE-")).zweck,
                         "RF18539007547034")
        # zwei Ueberweisungs-Codes auf einem Dokument: nicht raten
        c = [codes.Code("QR-Code", self.GIRO), codes.Code("QR-Code", self.GIRO.replace("0130", "0131"))]
        self.assertIsNone(codes.erster_girocode(c))
        self.assertIsNotNone(codes.erster_girocode(c[:1]))
        self.assertTrue(codes.Code("QR-Code", "x").ist_2d)
        self.assertFalse(codes.Code("CODE-128", "x").ist_2d)
        # Ausgabe von zbarimg --xml: Typ und Inhalt, mehrzeiliger Inhalt, doppelte Codes nur einmal
        xml = ("<barcodes xmlns='http://zbar.sourceforge.net/2008/barcode'><source href='s-1.png'><index num='0'>"
               "<symbol type='CODE-128' quality='1'><data><![CDATA[123-45]]></data></symbol>"
               "<symbol type='QR-Code' quality='1'><data><![CDATA[BCD\n002\n1\nSCT]]></data></symbol>"
               "</index></source><source href='s-2.png'><index num='0'>"
               "<symbol type='CODE-128' quality='1'><data><![CDATA[123-45]]></data></symbol>"
               "<symbol type='QR-Code' quality='1'><data format='base64'>SGFsbG8=</data></symbol>"
               "</index></source></barcodes>")
        self.assertEqual([(x.typ, x.inhalt) for x in codes.aus_zbar_xml(xml)],
                         [("CODE-128", "123-45"), ("QR-Code", "BCD\n002\n1\nSCT"), ("QR-Code", "Hallo")])
        self.assertEqual(codes.aus_zbar_xml("kein xml"), [])
        # kurzes Textfeld: nur ganze Codes, nie abgeschnitten
        self.assertEqual(codes.feldtext(["a" * 100, "b" * 50, "c" * 20], 128, " | "), "a" * 100 + " | " + "c" * 20)
        self.assertEqual(codes.feldtext(["x" * 200], 128, " | "), None)
        self.assertEqual(codes.feldtext(["x" * 200, "y"], None, "\n"), "x" * 200 + "\ny")

    def test_ollama_weg(self):
        self.np.ki.url = "http://127.0.0.1:1"
        self.scan("rechnungen", "r.pdf", b"%PDF RECHNUNG 9")
        self.np.ein_durchlauf()
        row = self.np.state.db.execute("SELECT * FROM eingang").fetchone()
        self.assertEqual(row["status"], "wartend")
        self.assertEqual(row["fehler"], "VORUEBERGEHEND")
        self.assertEqual(W.uploads, 0)

    def test_konfig_pruefungen(self):
        d = json.loads((self.tmp / "config.json").read_text())
        for patch, msg in (({"paperless": {**d["paperless"], "url": "http://paperless.intern"}}, "https"),
                           ({"empfaenger": "Muster GmbH"}, "Platzhalter"),
                           ({"felder": {"unsinn": "X"}}, "Unbekannte"),
                           ({"modelle": {**d["modelle"], "ollama_url": "http://10.0.0.5:11434"}}, "localhost")):
            p = self.tmp / "c2.json"
            p.write_text(json.dumps({**d, **patch}))
            with self.assertRaises(config.ConfigError) as cm:
                config.load(p)
            self.assertIn(msg, str(cm.exception))

    def test_paperless_skript_ist_python(self):
        src = _paperless_skript(self.cfg, "nopaper")
        compile(src, "nopaper-setup.py", "exec")
        self.assertIn('"Zahlungsziel": "date"', src)
        self.assertIn("nopaper Rechnung", src)

    def test_glaettung_regeln(self):
        self.assertIsNone(llm.pruefe_glaettung("Betrag 12 345,00", "Betrag 12345,00"))
        self.assertEqual(llm.pruefe_glaettung("Betrag 12,00", "Betrag 13,00"), "ZIFFERN")
        self.assertEqual(llm.pruefe_glaettung("x" * 100, "x" * 50), "LAENGE")
        teile = llm._abschnitte(("Absatz " * 100 + "\n\n") * 10)
        self.assertTrue(all(len(t) <= llm.ABSCHNITT_ZEICHEN + 800 for t in teile))
        self.assertEqual("".join(teile), ("Absatz " * 100 + "\n\n") * 10)

    def test_testlauf_ohne_paperless(self):
        from nopaper import testlauf
        d = json.loads((self.tmp / "config.json").read_text())
        d["paperless"]["url"] = "https://paperless.beispiel.intern"   # Platzhalter erlaubt
        d["paperless"]["token_datei"] = "/gibt/es/nicht"
        d["empfaenger"] = "Muster GmbH"
        (self.tmp / "t.json").write_text(json.dumps(d))
        cfg = config.load(self.tmp / "t.json", read_token=False, testlauf=True)
        ein = cfg.test / "eingang"
        ein.mkdir(parents=True)
        (cfg.arbeit).mkdir(parents=True, exist_ok=True)
        (ein / "rechnung1.pdf").write_bytes(b"%PDF RECHNUNG t1")
        (ein / "rechnung1.soll.json").write_text(json.dumps({
            "art": "rechnung", "kategorie": "rechnung", "invoice_number": "RE-2026-0815", "issue_date": "2026-11-03",
            "seller": "Praxis Dr. Beispiel", "tax_number": "12/345/67890", "gross": "1234.56", "net": "1234.56",
            "tax": "0", "iban": ["DE89370400440532013000"]}))
        W.einordnung = "rechnung"
        ki = llm.Ollama(self.base)
        ziel = testlauf.testlauf(cfg, "auto", ki=ki, ocr_text=fake_ocr, seite_als_bild=lambda o, w: "x")
        erg = json.loads((ziel / "rechnung1" / "ergebnis.json").read_text())
        self.assertEqual(erg["pruefstatus"], "ok", erg)
        self.assertEqual(erg["rechnungsdaten"]["invoice_number"], "RE-2026-0815")
        self.assertTrue((ziel / "rechnung1" / "sidecar.xml").exists())
        self.assertIn("Rechnung Nr.", (ziel / "rechnung1" / "volltext.txt").read_text())
        self.assertIn("rechnung1.pdf;rechnung", (ziel / "zusammenfassung.csv").read_text())
        self.assertTrue(all(v in (True, None) for v in erg["soll_vergleich"].values()), erg["soll_vergleich"])
        self.assertIn("datum;1;1", (ziel / "trefferquote.csv").read_text())
        self.assertTrue((ein / "rechnung1.pdf").exists(), "Testeingang bleibt erhalten")
        self.assertEqual(W.uploads, 0)
        testlauf.aufraeumen(cfg)
        self.assertEqual(list(ein.iterdir()), [])


class RegelTest(unittest.TestCase):
    """Regeln aus den echten Testbelegen (Nov. 2026)."""

    def inv(self, **k):
        raw = copy.deepcopy(LLM_RECHNUNG)
        raw.update(k.pop("raw", {}))
        i = invoice.normalize(raw, "Test GmbH")
        i.update(k)
        return i

    def test_steuer_nicht_ausgewiesen(self):
        # E65: Beleg ohne Umsatzsteuer, das Modell hat das Porto als Steuer gelesen (Netto 25,00 + "Steuer" 1,01)
        text = ("Praxis Dr. Beispiel  Steuernummer 12/345/67890  Finanzamt Musterstadt\n"
                "Musterbericht (25,00 €)  25,00 €\nPortogebühren  1,01 €\nSumme  26,01 €\n")

        def lauf(text, net=25.0, tax=1.01, gross=26.01):
            raw = {"totals": {"net_total": net, "tax_total": tax, "gross_total": gross, "prepaid": None,
                              "amount_due": None}, "vat_breakdown": []}
            i = self.inv(raw=raw)
            return i, invoice.complete_vat(i, text)
        i, notes = lauf(text)
        self.assertIn("STEUER_NICHT_AUSGEWIESEN", notes)
        self.assertEqual((i["net"], i["tax"], i["gross"]), (Decimal("26.01"), Decimal("0"), Decimal("26.01")))
        self.assertEqual([r["rate"] for r in i["vat"]], [Decimal("0")])
        # Befreiungshinweis auf dem Beleg: ebenfalls keine Steuer
        i, notes = lauf(text + "Umsatzsteuerfrei nach § 4 Nr. 14 UStG\n")
        self.assertIn("STEUER_NICHT_AUSGEWIESEN", notes)
        # der Beleg weist Steuer aus (Prozentsatz bzw. Steuerwort): nichts anfassen
        for mit in ("zzgl. 19 % 4,75\n", "MwSt 1,01\n", "Netto 25,00 Brutto 26,01\n"):
            i, notes = lauf(text + mit)
            self.assertNotIn("STEUER_NICHT_AUSGEWIESEN", notes, mit)
            self.assertEqual(i["tax"], Decimal("1.01"), mit)
        # kein Steuerwort lesbar, aber der Satz ist genau 19 %: die Texterkennung kann das Wort verloren haben
        i, notes = lauf("Leistung 100,00\nSumme 119,00\n", net=100.0, tax=19.0, gross=119.0)
        self.assertNotIn("STEUER_NICHT_AUSGEWIESEN", notes)
        self.assertEqual(i["tax"], Decimal("19"))
        # das Modell liefert vom Bild eine stimmige Zeile zu 19 %: bleibt, auch wenn der Text kein Steuerwort hat
        raw = {"totals": {"net_total": 25.0, "tax_total": 4.75, "gross_total": 29.75, "prepaid": None,
                          "amount_due": None},
               "vat_breakdown": [{"rate": 19, "basis": 25.0, "tax": 4.75, "exemption_reason": None}]}
        i = self.inv(raw=raw)
        self.assertNotIn("STEUER_NICHT_AUSGEWIESEN", invoice.complete_vat(i, "Leistung 25,00\nSumme 29,75\n"))
        # eine "Zeile" zu einem Satz, den es nicht gibt (Porto als 4 % gelesen), ist kein Beleg
        raw["totals"].update(tax_total=1.01, gross_total=26.01)
        raw["vat_breakdown"] = [{"rate": 4.04, "basis": 25.0, "tax": 1.01, "exemption_reason": None}]
        i = self.inv(raw=raw)
        self.assertIn("STEUER_NICHT_AUSGEWIESEN", invoice.complete_vat(i, text))
        self.assertEqual((i["net"], i["tax"]), (Decimal("26.01"), Decimal("0")))
        # die Hilfsfunktion: Steuernummer, USt-IdNr. und Finanzamt sind kein Ausweis von Steuer
        self.assertFalse(invoice.steuer_ausgewiesen("Steuernummer 12/345/67890 USt-IdNr. DE123456789 Finanzamt X"))
        self.assertFalse(invoice.steuer_ausgewiesen("Die Leistung ist umsatzsteuerfrei (§ 4 Nr. 14 UStG)."))
        self.assertTrue(invoice.steuer_ausgewiesen("Hust. 13% 7,06 1,34"))
        self.assertTrue(invoice.steuer_ausgewiesen("enthaltene Umsatzsteuer 4,56"))

    def test_summen_aus_aufschluesselung(self):
        # Fall aus einem Testlauf, Bewirtungsbeleg: Modell setzte Netto=47,66 (7%-Zeile) und Steuer=14,29 (19%-Netto)
        raw = {"totals": {"net_total": 47.66, "tax_total": 14.29, "gross_total": 68.0, "prepaid": None,
                          "amount_due": None},
               "vat_breakdown": [{"rate": 7, "basis": 47.66, "tax": 3.34, "exemption_reason": None},
                                 {"rate": 19, "basis": 14.29, "tax": 2.71, "exemption_reason": None}]}
        i = self.inv(raw=raw)
        notes = invoice.complete_vat(i, "RECHNUNGSBETRAG 68,00")
        self.assertIn("SUMMEN_AUS_AUFSCHLUESSELUNG", notes)
        self.assertEqual((i["net"], i["tax"]), (Decimal("61.95"), Decimal("6.05")))

    def test_keine_reparatur_wenn_brutto_nicht_passt(self):
        raw = {"totals": {"net_total": 47.66, "tax_total": 14.29, "gross_total": 58.0, "prepaid": None,
                          "amount_due": None},
               "vat_breakdown": [{"rate": 7, "basis": 47.66, "tax": 3.34, "exemption_reason": None},
                                 {"rate": 19, "basis": 14.29, "tax": 2.71, "exemption_reason": None}]}
        i = self.inv(raw=raw)
        invoice.complete_vat(i)
        self.assertEqual(i["net"], Decimal("47.66"))
        self.assertIn("SUMME_NETTO_STEUER_BRUTTO", invoice.validate(i, "58,00 47,66 14,29"))

    def test_kleinbetrag_kassenbon(self):
        raw = {"kategorie": "kassenbon", "invoice_number": None,
               "seller": {**LLM_RECHNUNG["seller"], "tax_number": None, "vat_id": None},
               "totals": {"net_total": 8.19, "tax_total": 0.83, "gross_total": 9.02, "prepaid": 9.02,
                          "amount_due": 0},
               "vat_breakdown": [{"rate": 7, "basis": 6.10, "tax": 0.43, "exemption_reason": None},
                                 {"rate": 19, "basis": 2.09, "tax": 0.40, "exemption_reason": None}],
               "payment": {"iban": None, "bic": None, "reference": None}}
        i = invoice.normalize({**copy.deepcopy(LLM_RECHNUNG), **raw}, None)
        text = "Praxis Dr. Beispiel\nZU ZAHLEN 9,02 EUR\nDatum 03.11.26"
        v = invoice.validate(i, text)
        self.assertNotIn("FEHLT_RECHNUNGSNUMMER", v)
        self.assertNotIn("FEHLT_STEUERNUMMER_UND_USTID", v)
        self.assertNotIn("FEHLT_RECHNUNGSEMPFAENGER", v)
        self.assertEqual(v, [], v)

    def test_versicherungsteuer_ist_keine_ust(self):
        raw = {"kategorie": "versicherung",
               "totals": {"net_total": 550.60, "tax_total": 104.61, "gross_total": 655.21, "prepaid": None,
                          "amount_due": None},
               "vat_breakdown": [{"rate": 19, "basis": 550.60, "tax": 104.61, "exemption_reason": None}]}
        i = self.inv(raw=raw)
        v = invoice.validate(i, "Jahresbeitrag inkl. 19 % Versicherungsteuer von 104,61 EUR 655,21")
        self.assertIn("VERSICHERUNGSTEUER_ALS_UST", v)

    def test_ocr_verwechslung_in_betrag(self):
        i = self.inv(raw={"totals": {"net_total": 61.95, "tax_total": 6.05, "gross_total": 68.0, "prepaid": None,
                                     "amount_due": None}})
        self.assertNotIn("BRUTTO_NICHT_IM_TEXT", invoice.validate(i, "RECHNUNGSBETRAG 68,DO"))
        self.assertIn("BRUTTO_NICHT_IM_TEXT", invoice.validate(i, "RECHNUNGSBETRAG 63,00"))

    def test_datum_mehrdeutig_und_verankert(self):
        d = dt.date(2026, 8, 3)
        self.assertTrue(invoice.datum_mehrdeutig(d, "Date Added: 08/03/2026"))
        self.assertFalse(invoice.datum_mehrdeutig(d, "Datum 03.08.2026"))
        self.assertTrue(invoice.datum_im_text(dt.date(2026, 7, 17), "Datum 17.07.26 14:22 Uhr"))
        self.assertTrue(invoice.datum_im_text(dt.date(2026, 5, 28), "vom 28. 05.2026"))
        self.assertFalse(invoice.datum_im_text(dt.date(2026, 1, 16), "Beleg 15.01.2026"))

    def test_rechnungssteller_unscharf(self):
        self.assertGreaterEqual(invoice.name_im_text("Trattoria Esempio", "Trattorla Esernpio\nMusterchaussee"), 0.6)
        self.assertLess(invoice.name_im_text("Deutsche Telekom AG", "Trattoria Esempio Musterchaussee"), 0.6)

    def test_auslaendischer_rechnungssteller(self):
        raw = {"currency": "USD", "seller": {**LLM_RECHNUNG["seller"], "country_code": "US", "vat_id": "81-1807778",
                                             "tax_number": None}}
        v = invoice.validate(self.inv(raw=raw), "")
        self.assertNotIn("USTID_FORMAT", v)
        self.assertNotIn("FEHLT_STEUERNUMMER_UND_USTID", v)

    def test_kategorien(self):
        self.assertTrue(invoice.ist_rechnungsartig("bewirtung"))
        self.assertFalse(invoice.ist_rechnungsartig("mahnung"))
        i = invoice.normalize({"kategorie": "mahnung"}, None)
        self.assertEqual(i["document_type"], "keine_rechnung")

    def test_muellfilter_handschrift(self):
        from nopaper import ocr
        seite1 = "Trattorla Esempıo\nMusterchaussee 2\n12345 Musterdorf/Nordbahn\nRECHNUNGSBETRAG 68,00"
        seite2 = "Bewirtete Person(en)\nu\nkei r ve ie ir ı Kl I\nTe u Hi\nar"
        text, n = ocr.fuer_ki(seite1 + "\f" + seite2)
        self.assertIn("Musterdorf", text)
        self.assertNotIn("Te u Hi", text)
        self.assertEqual(n, 5)  # Seite 2 ueberwiegend unlesbar -> ganz entfernt

    def test_versicherung_nullsatz(self):
        raw = {"kategorie": "versicherung",
               "totals": {"net_total": 550.60, "tax_total": 104.61, "gross_total": 655.21, "prepaid": None,
                          "amount_due": None},
               "vat_breakdown": [{"rate": 0, "basis": 655.21, "tax": 104.61, "exemption_reason": "x"}]}
        i = self.inv(raw=raw)
        text = "inkl. 19 % Versicherungsteuer von 104,61 € 655,21 umsatzsteuerfrei nach § 4 Nr. 10 a UStG"
        notes = invoice.complete_vat(i, text)
        self.assertIn("VERSICHERUNGSTEUER_KORRIGIERT", notes)
        self.assertEqual((i["net"], i["tax"]), (Decimal("655.21"), Decimal("0")))
        self.assertNotIn("VERSICHERUNGSTEUER_ALS_UST", invoice.validate(i, text))

    def test_versicherungsteuer_mit_19_prozent(self):
        # Fall aus einem Testlauf: Versicherung mit rate 19 / tax 104,61 (Versicherungsteuer) ausgelesen
        raw = {"kategorie": "versicherung",
               "totals": {"net_total": 550.5, "tax_total": 104.61, "gross_total": 655.21, "prepaid": None,
                          "amount_due": None},
               "vat_breakdown": [{"rate": 19, "basis": 550.5, "tax": 104.61, "exemption_reason": None}]}
        i = self.inv(raw=raw)
        text = "Jahresbeitrag inkl. 19 % Versicherungsteuer von 104,61 € 655,21 €"
        self.assertIn("VERSICHERUNGSTEUER_KORRIGIERT", invoice.complete_vat(i, text))
        v = invoice.validate(i, text)
        for c in ("VERSICHERUNGSTEUER_ALS_UST", "SUMME_NETTO_STEUER_BRUTTO", "UST_BEFREIUNG_OHNE_GRUND"):
            self.assertNotIn(c, v)

    def test_brutto_ist_zwischensumme(self):
        # Fall aus einem Testlauf: mehrseitige Rechnung, nur Seiten 1-2 gelesen -> Uebertrag als Brutto
        text = "Übertrag 1.199,90\nNettobetrag 1.239,32\nUmsatzsteuer 19,00 % 235,47\nEndbetrag 1.474,79"
        self.assertTrue(invoice.brutto_ist_zwischensumme(Decimal("1199.90"), text))
        self.assertFalse(invoice.brutto_ist_zwischensumme(Decimal("1474.79"), text))
        self.assertFalse(invoice.brutto_ist_zwischensumme(Decimal("344.00"),
                                                          "Zwischensumme 344,00 €\nSumme Positionen: 344,00 €"))
        from nopaper import ocr
        self.assertEqual(ocr.seiten_auswahl(6, 3), [1, 2, 6])
        self.assertEqual(ocr.seiten_auswahl(2, 3), [1, 2])

    def test_zwischensumme_durch_aufschluesselung_belegt(self):
        # Kassenbon ohne Summenzeile: der Endbetrag steht im erkannten Text nur neben "Zwischensumme"
        # (die fett gedruckte Zahlzeile wurde falsch gelesen), die Steuertabelle bestaetigt ihn aber.
        text = ("2 X Mustergericht 10,70 21,40\n1 X Mustergetraenk 11,90\nZwischensumme *33,30\nKarte x3/, 30\n"
                "Netto MwSt Brutto\nMwSt. 19% *10,00 *1,90 *11,90\nMwSt. 7% *20,00 *1,40 *21,40\n")
        vat = [{"rate": Decimal("19"), "basis": Decimal("10.00"), "tax": Decimal("1.90"), "exemption_reason": None},
               {"rate": Decimal("7"), "basis": Decimal("20.00"), "tax": Decimal("1.40"), "exemption_reason": None}]
        inv = {"gross": Decimal("33.30"), "vat": vat}
        self.assertTrue(invoice.brutto_ist_zwischensumme(Decimal("33.30"), text))
        self.assertTrue(invoice.brutto_durch_aufschluesselung_belegt(inv, text))
        # Uebertrag einer mehrseitigen Rechnung: die Aufschluesselung ergibt den Endbetrag, nicht den Uebertrag
        lang = "Übertrag 1.199,90\nNettobetrag 1.239,32\nUmsatzsteuer 19,00 % 235,47\nEndbetrag 1.474,79"
        v19 = [{"rate": Decimal("19"), "basis": Decimal("1239.32"), "tax": Decimal("235.47"), "exemption_reason": None}]
        self.assertFalse(invoice.brutto_durch_aufschluesselung_belegt({"gross": Decimal("1199.90"), "vat": v19}, lang))
        # nicht belegt: Betraege der Aufschluesselung stehen nicht im Text (vom Modell passend erfunden)
        erfunden = [{"rate": Decimal("19"), "basis": Decimal("27.98"), "tax": Decimal("5.32"), "exemption_reason": None}]
        self.assertFalse(invoice.brutto_durch_aufschluesselung_belegt({"gross": Decimal("33.30"), "vat": erfunden}, text))
        # nicht belegt: nur eine steuerfreie Zeile - deren Basis IST der fragliche Betrag, also kein eigener Beleg
        frei = [{"rate": Decimal("0"), "basis": Decimal("33.30"), "tax": Decimal("0"), "exemption_reason": None}]
        self.assertFalse(invoice.brutto_durch_aufschluesselung_belegt({"gross": Decimal("33.30"), "vat": frei}, text))
        # ohne Aufschluesselung bleibt es bei der Pruefung
        self.assertFalse(invoice.brutto_durch_aufschluesselung_belegt({"gross": Decimal("33.30"), "vat": []}, text))

    def test_brutto_vorzeichen(self):
        # Auszahlungsbon: Pfandrueckgabe groesser als der Einkauf, alle Summen mit Minus gedruckt
        bon = ("Mustergetraenk 2,00 x 2 4,00 B\nPfandrueckgabe -5,23 B\nzu zahlen -1,23\n"
               "MWST% MWST + Netto = Brutto\nB 19 % -0,20 -1,03 -1,23\nSumme -0,20 -1,03 -1,23\n")
        self.assertEqual(invoice.vorzeichen_im_text(Decimal("1.23"), bon), (3, 0))
        self.assertTrue(invoice.brutto_vorzeichen_falsch(Decimal("1.23"), bon))     # Modell: positiv -> pruefen
        self.assertFalse(invoice.brutto_vorzeichen_falsch(Decimal("-1.23"), bon))   # Modell: wie gedruckt
        # gewoehnliche Rechnung: positiv gedruckt
        rechnung = "Nettobetrag 100,00\nUmsatzsteuer 19 % 19,00\nRechnungsbetrag 119,00 EUR\n"
        self.assertFalse(invoice.brutto_vorzeichen_falsch(Decimal("119.00"), rechnung))
        self.assertTrue(invoice.brutto_vorzeichen_falsch(Decimal("-119.00"), rechnung))  # Minus erfunden
        # Minus hinter dem Betrag (kaufmaennische Schreibweise) zaehlt als negativ, ein Bereich nicht
        self.assertEqual(invoice.vorzeichen_im_text(Decimal("45.00"), "Gutschrift 45,00-\nSumme 45,00 -"), (2, 0))
        self.assertEqual(invoice.vorzeichen_im_text(Decimal("10.00"), "Staffel 10,00-20,00 EUR"), (0, 1))
        # Bindestrich in Nummern oder Datumsangaben ist kein Vorzeichen des Betrags
        self.assertEqual(invoice.vorzeichen_im_text(Decimal("12.50"), "Beleg 2026-12,50 Summe 12,50"), (0, 2))
        # Rabattzeile mit gleichem Betrag neben der positiven Summe: unentschieden, keine Meldung
        self.assertFalse(invoice.brutto_vorzeichen_falsch(Decimal("50.00"), "Rabatt -50,00\nSumme 50,00"))
        # Betrag steht gar nicht im Text: Sache der Verankerung, nicht dieser Regel
        self.assertFalse(invoice.brutto_vorzeichen_falsch(Decimal("7.77"), bon))
        # in der Gesamtpruefung: positiv gelesener Auszahlungsbon geht in die Pruefung
        i = self.inv(gross=Decimal("1.23"), net=Decimal("1.03"), tax=Decimal("0.20"))
        self.assertIn("BRUTTO_VORZEICHEN", invoice.validate(i, bon))
        i = self.inv(gross=Decimal("-1.23"), net=Decimal("-1.03"), tax=Decimal("-0.20"))
        self.assertNotIn("BRUTTO_VORZEICHEN", invoice.validate(i, bon))

    def test_langer_text_fuer_das_modell(self):
        from nopaper import llm
        # Budget waechst mit modelle.kontext, faellt aber nie unter den bisherigen Wert
        self.assertEqual(llm.text_budget(8192), 12000)
        self.assertEqual(llm.text_budget(4096), 12000)
        self.assertEqual(llm.text_budget(32768), 48000)
        self.assertEqual(llm.text_budget(65536), 96000)
        # Seitenbilder: Standard (3 Seiten bei 8k) bleibt, grosser Kontext erlaubt die ganze Rechnung
        self.assertGreaterEqual(llm.seiten_budget(8192), 3)
        self.assertEqual(llm.seiten_budget(4096), llm.seiten_budget(16384))
        self.assertEqual(llm.seiten_budget(65536), 18)
        # passt der Text, geht er unveraendert und vollstaendig an das Modell
        kurz = "Kopf\n" + "Position 1,00\n" * 500 + "Endbetrag 500,00\n"
        self.assertEqual(llm.text_fuer_modell(kurz, 12000), kurz)
        # mehrseitige Rechnung: mit grossem Kontext vollstaendig, Anfang bis Ende
        lang = "RECHNUNG Nr. 4711\n" + "Artikel 0815 Muster 1,00 A\n" * 2000 + "Endbetrag 2.000,00 EUR\n"
        self.assertGreater(len(lang), 48000)
        self.assertEqual(llm.text_fuer_modell(lang, llm.text_budget(65536)), lang)
        # passt er nicht: Anfang UND Ende, nie nur der Anfang
        t = llm.text_fuer_modell(lang, 12000)
        self.assertLessEqual(len(t), 12000)
        self.assertTrue(t.startswith("RECHNUNG Nr. 4711\n"))
        self.assertTrue(t.endswith("Endbetrag 2.000,00 EUR\n"))
        self.assertEqual(t.count(llm.AUSLASSUNG), 1)
        for teil in t.split(llm.AUSLASSUNG):      # an Zeilengrenzen geschnitten, keine halben Zeilen
            for zeile in teil.strip("\n").split("\n")[1:-1]:
                self.assertEqual(zeile, "Artikel 0815 Muster 1,00 A")
        self.assertTrue(t.split(llm.AUSLASSUNG)[0].endswith("1,00 A"))
        self.assertTrue(t.split(llm.AUSLASSUNG)[1].startswith("Artikel"))

    def test_analyse_bekommt_den_ganzen_text(self):
        from nopaper import llm
        gesehen, kontexte = [], []

        class Mitschnitt(llm.Ollama):
            def chat_json(self, model, system, user, schema, images=None, num_ctx=None):
                gesehen.append(user)
                kontexte.append(num_ctx)
                return {}

        lang = "RECHNUNG Nr. 4711\n" + "Artikel 0815 Muster 1,00 A\n" * 2000 + "Endbetrag 2.000,00 EUR\n"
        llm.analysieren(Mitschnitt("http://127.0.0.1:1", num_ctx=65536), "m", lang)
        self.assertIn(lang, gesehen[-1])                       # grosser Kontext: alles
        self.assertEqual(kontexte[-1], 65536)                  # ... und nur dann der grosse Kontext (E76)
        llm.analysieren(Mitschnitt("http://127.0.0.1:1", num_ctx=65536), "m", "RECHNUNG Nr. 4711\nEndbetrag 2,00 EUR\n")
        self.assertEqual(kontexte[-1], 8192)                   # kurzes Dokument: kleinste Stufe
        self.assertEqual([llm.kontext_stufe(b, 65536) for b in (1, 8192, 8193, 20000, 70000)],
                         [8192, 8192, 16384, 32768, 65536])
        self.assertEqual(llm.kontext_stufe(20000, 16384), 16384)     # nie mehr als modelle.kontext
        self.assertEqual(llm.kontext_stufe(100, 4096), 4096)
        self.assertEqual([llm.kontext_bilder(n, 65536) for n in (1, 3, 8)], [8192, 16384, 32768])
        self.assertEqual(llm.kontext_bilder(3, 8192), 16384)         # Seitenbilder: mindestens 16.384 moeglich
        llm.analysieren(Mitschnitt("http://127.0.0.1:1", num_ctx=8192), "m", lang)
        self.assertIn("RECHNUNG Nr. 4711", gesehen[-1])        # kleiner Kontext: Anfang und Ende
        self.assertIn("Endbetrag 2.000,00 EUR", gesehen[-1])
        self.assertLess(len(gesehen[-1]), 12100)

    def test_steuersatz_aus_betraegen(self):
        # abgeschnittener Supermarkt-Bon: Satz fehlt, Modell setzt 0 %
        raw = {"kategorie": "kassenbon", "totals": {"net_total": 5.60, "tax_total": 0.39, "gross_total": 5.99,
                                                    "prepaid": 5.99, "amount_due": 0},
               "vat_breakdown": [{"rate": 0, "basis": 5.60, "tax": 0.39, "exemption_reason": "Kassenbon"}]}
        i = self.inv(raw=raw)
        self.assertIn("UST_SATZ_BERECHNET", invoice.complete_vat(i, "5,60 0,39 5,99"))
        self.assertEqual(i["vat"][0]["rate"], Decimal("7"))

    def test_steuernummer_formate(self):
        i = self.inv(raw={"invoice_number": "12/345/006", "seller": {**LLM_RECHNUNG["seller"],
                                                                     "tax_number": "IK330313304"}})
        notes = invoice.complete_vat(i, "")
        self.assertIsNone(i["invoice_number"])
        self.assertIsNone(i["seller"]["tax_number"])
        self.assertIn("RECHNUNGSNUMMER_VERWORFEN", notes)
        self.assertIn("STEUERNUMMER_VERWORFEN", notes)
        self.assertTrue(invoice.steuernummer_ok("346/5871/1049"))
        self.assertTrue(invoice.steuernummer_ok("5205/577711510"))

    def test_rueckgeld_und_zahlungsvermerk(self):
        i = self.inv(raw={"kategorie": "kassenbon", "totals": {**LLM_RECHNUNG["totals"], "prepaid": 2000.0,
                                                               "amount_due": 525.21}})
        notes = invoice.complete_vat(i, "gegeben 2000,00 EUR\nRückgabe 525,21 EUR")
        self.assertIn("RUECKGELD_ERKANNT", notes)
        self.assertEqual(i["prepaid"], i["gross"])
        self.assertEqual(i["due"], 0)
        i = self.inv(raw={"kategorie": "kassenbon", "totals": {**LLM_RECHNUNG["totals"], "prepaid": None,
                                                               "amount_due": None}})
        self.assertIn("ZAHLUNG_AUS_TEXT", invoice.complete_vat(i, "Bezahlung VISA\nZahlung erfolgt"))
        self.assertEqual(i["due"], 0)
        i = self.inv(raw={"totals": {**LLM_RECHNUNG["totals"], "prepaid": None, "amount_due": None}})
        invoice.complete_vat(i, "Bitte ueberweisen Sie den Betrag. Zahlung erfolgt per Ueberweisung.")
        self.assertEqual(i["due"], i["gross"])  # Rechnung: kein Rueckschluss aus Woertern

    def test_belegnummer_im_steuernummernformat(self):
        i = self.inv(raw={"kategorie": "kassenbon", "invoice_number": "318/004/00007"})
        notes = invoice.complete_vat(i, "Bzleg-Nr. 318/004/00007 05.11.2026 14:14\nMUSTER AG   12/345/00678-1")
        self.assertEqual(i["invoice_number"], "318/004/00007")
        self.assertNotIn("RECHNUNGSNUMMER_VERWORFEN", notes)
        i = self.inv(raw={"invoice_number": "12/345/00678"})
        self.assertIn("RECHNUNGSNUMMER_VERWORFEN", invoice.complete_vat(i, "Steuer-Nr. 12/345/00678"))
        # Bildmodell liest 919, Texterkennung 319: Wert bleibt, Beleg geht in die Pruefung
        text = "Bzleg-Nr. 318/004/00007 05.11.2026 14:14\nMUSTER AG   12/345/00678-1"
        i = self.inv(raw={"kategorie": "kassenbon", "invoice_number": "918/004/00007"})
        notes = invoice.complete_vat(i, text)
        self.assertEqual(i["invoice_number"], "918/004/00007")
        self.assertIn("RECHNUNGSNUMMER_ABWEICHEND", notes)
        self.assertIn("RECHNUNGSNUMMER_NICHT_IM_TEXT", invoice.validate(i, text))
        i = self.inv(raw={"kategorie": "kassenbon", "invoice_number": "12/345/00679"})
        self.assertIn("RECHNUNGSNUMMER_VERWORFEN", invoice.complete_vat(i, "Steuer-Nr. 12/345/00678"))
        i = self.inv(raw={"kategorie": "kassenbon", "invoice_number": "918/004/00008"})  # zwei Ziffern anders
        self.assertIn("RECHNUNGSNUMMER_VERWORFEN", invoice.complete_vat(i, text))

    def test_skonto_faelligkeit_steuerklassen(self):
        raw = {"due_date": None, "payment_terms": {"due_days": 30, "skonto": [
            {"percent": 2, "days": 10, "until": None, "amount": None},
            {"percent": 5, "days": 3, "until": None, "amount": None}]}}
        i = self.inv(raw=raw)
        text = "Zahlbar innerhalb 30 Tagen netto, bei Zahlung innerhalb 10 Tagen 2 % Skonto."
        notes = invoice.complete_vat(i, text)
        self.assertIn("FAELLIGKEIT_BERECHNET", notes)
        self.assertEqual(i["due_date"], i["issue_date"] + dt.timedelta(days=30))
        self.assertIn("SKONTO_VERWORFEN", notes)  # 5 % steht nicht im Text
        self.assertEqual(invoice.skonto_text(i), f"2:{(i['issue_date'] + dt.timedelta(days=10)).isoformat()}:")
        self.assertIn(b"#SKONTO#TAGE=10#PROZENT=2.00#", invoice.build_cii(i, {}))
        i = self.inv(raw=raw)
        invoice.complete_vat(i, "Zahlbar sofort ohne Abzug.")
        self.assertIsNone(i["due_date"])
        self.assertIsNone(invoice.skonto_text(i))
        i = self.inv(raw={"vat_breakdown": [{"rate": 7, "basis": 5.59, "tax": 0.39, "exemption_reason": None},
                                            {"rate": 19, "basis": 8.01, "tax": 1.52, "exemption_reason": None}]})
        self.assertEqual(invoice.steuer_nach_klasse(i), (Decimal("1.52"), Decimal("0.39")))
        i = self.inv(raw={"vat_breakdown": [{"rate": 7, "basis": 5.59, "tax": 0.39, "exemption_reason": None}]})
        self.assertEqual(invoice.steuer_nach_klasse(i), (None, Decimal("0.39")))

    def test_aufgabenformate_paperless(self):
        from nopaper.paperless import Paperless, PaperlessFehler
        lesen = Paperless._task_lesen
        self.assertEqual(lesen({"status": "SUCCESS", "related_document": "42", "result": "ok"})[:2], ("SUCCESS", 42))
        neu = {"task_id": "x", "task_type": "consume_file", "status": "success", "result_data": None,
               "related_document_ids": [4711], "input_data": {}}
        self.assertEqual(lesen(neu)[:2], ("SUCCESS", 4711))
        self.assertEqual(lesen({"status": "success", "related_document_ids": [],
                                "result_data": {"document_id": 9}})[:2], ("SUCCESS", 9))
        self.assertEqual(lesen({"status": "failure", "result_data": {"error": "is a duplicate of #3"}})[0], "FAILURE")
        self.assertIn("duplicate", lesen({"status": "failed", "result_data": {"error": "is a duplicate"}})[2])
        # paperless ignoriert den Filter und liefert eine fremde, fertige Aufgabe: nicht verwechseln, klar abbrechen
        pl = Paperless("http://127.0.0.1:1", "t")
        pl.json = lambda *a, **k: [{"task_id": "fremd", "status": "success", "related_document_ids": []}]
        with self.assertRaises(PaperlessFehler) as e:
            pl.warte_auf_dokument("meine", timeout_s=5, intervall=0.01, ohne_antwort_s=0.05)
        self.assertEqual(e.exception.code, "PAPERLESS_AUFGABE_NICHT_GEFUNDEN")
        pl.json = lambda *a, **k: {"results": [{"task_id": "meine", "status": "success", "related_document_ids": [7]}]}
        self.assertEqual(pl.warte_auf_dokument("meine", timeout_s=5, intervall=0.01), 7)

    def test_pruefsumme_md5_oder_sha256(self):
        from nopaper.pipeline import pruefsumme_passt
        d = b"%PDF original"
        sha, md5 = hashlib.sha256(d).hexdigest(), hashlib.md5(d).hexdigest()
        self.assertTrue(pruefsumme_passt(md5, sha, md5))            # paperless 2.x
        self.assertTrue(pruefsumme_passt(sha.upper(), sha, md5))    # paperless 3.x
        self.assertTrue(pruefsumme_passt(None, sha, md5))
        self.assertFalse(pruefsumme_passt(hashlib.sha256(b"x").hexdigest(), sha, md5))
        self.assertFalse(pruefsumme_passt(hashlib.md5(b"x").hexdigest(), sha, md5))

    def test_titel(self):
        i = self.inv()
        t = invoice.titel(i, "{datum} {lieferant} {betrag}")
        self.assertEqual(t, f"{i['issue_date'].isoformat()} {i['seller']['name']} 1234,56 EUR")
        self.assertIsNone(invoice.titel(i, ""))
        i["issue_date"] = None
        self.assertEqual(invoice.titel(i, "{datum} {lieferant} {betrag}"), f"{i['seller']['name']} 1234,56 EUR")
        i["seller"]["name"] = None
        self.assertIsNone(invoice.titel(i, "{datum} {lieferant} {betrag}"))
        self.assertIsNone(invoice.titel(self.inv(), "{unbekannt}"))

    def test_verwendungszweck(self):
        text = "* K A S S E N Z E I C H E N *\n   1234500067890\nunter Angabe des Kassenzeichens zu überweisen"
        i = self.inv(raw={"kategorie": "behoerde", "payment": {"iban": None, "bic": None, "reference": None}})
        self.assertIn("VERWENDUNGSZWECK_AUS_TEXT", invoice.complete_vat(i, text))
        self.assertEqual(i["payment_reference"], "1234500067890")
        i = self.inv(raw={"payment": {"iban": None, "bic": None, "reference": "1234500067897"}})
        notes = invoice.complete_vat(i, text)                      # Modell hat eine Ziffer falsch
        self.assertIn("VERWENDUNGSZWECK_VERWORFEN", notes)
        self.assertEqual(i["payment_reference"], "1234500067890")
        i = self.inv(raw={"payment": {"iban": None, "bic": None, "reference": "RE 2026-0815"}})
        invoice.complete_vat(i, "Bitte angeben: RE2026-0815")
        self.assertEqual(i["payment_reference"], "RE 2026-0815")
        i = self.inv(raw={"payment": {"iban": None, "bic": None, "reference": "erfunden 4711"}})
        invoice.complete_vat(i, "kein Zahlungshinweis")
        self.assertIsNone(i["payment_reference"])
        self.assertIsNone(invoice.kassenzeichen_im_text("Kassenzeichen 12345678\nKassenzeichen 87654321"))

    def test_lastschrift_und_mandatsreferenz(self):
        text = ("Rechnungsbetrag 119,00 EUR\nDen Betrag von 119,00 EUR buchen wir am 08.09.2026 ab.\n"
                "Wir beziehen uns auf die Mandatsreferenz DE0001000000000012345.\nBuchungskonto 123 456 7890")
        i = self.inv(raw={"payment": {"iban": None, "bic": None, "reference": "DE0001000000000012345"}})
        notes = invoice.complete_vat(i, text)
        self.assertIn("VERWENDUNGSZWECK_IST_MANDAT", notes)
        self.assertIn("ZAHLUNG_PER_LASTSCHRIFT", notes)
        self.assertIsNone(i["payment_reference"])
        self.assertTrue(i["lastschrift"])
        self.assertIn(b"<ram:TypeCode>59</ram:TypeCode>", invoice.build_cii(i, {}))
        # eine Nummer, die auch als Verwendungszweck bezeichnet ist, bleibt
        i = self.inv(raw={"payment": {"iban": None, "bic": None, "reference": "123 456 7890"}})
        invoice.complete_vat(i, text)
        self.assertEqual(i["payment_reference"], "123 456 7890")
        # das blosse Angebot einer Lastschrift ist keine Abbuchung
        f = invoice.lastschrift_im_text
        self.assertFalse(f("Zahlen Sie bequem per Lastschrift. Mandatsreferenz: ________\nBitte ueberweisen Sie 10,00"))
        self.assertTrue(f("Der Betrag wird am 01.12.2026 von Ihrem Konto abgebucht."))
        self.assertTrue(f("Den Rechnungsbetrag ziehen wir in den naechsten Tagen per Lastschrift ein."))
        i = self.inv(raw={})
        invoice.complete_vat(i, "Bitte ueberweisen Sie den Betrag bis 01.12.2026.")
        self.assertFalse(i.get("lastschrift"))
        self.assertNotIn(b"<ram:TypeCode>59", invoice.build_cii(i, {}))

    def test_rechnungsnummer_bezeichnung(self):
        text = "Rechnungsnummer   1000051858\n   Kundennummer:   39386258\nRe-Nr.: RE2026-127426 (Auftrag-Nr.: AU199491)"
        self.assertTrue(invoice.nummer_bezeichnung_falsch("39386258", text))
        self.assertTrue(invoice.nummer_bezeichnung_falsch("AU199491", text))
        self.assertFalse(invoice.nummer_bezeichnung_falsch("1000051858", text))
        self.assertFalse(invoice.nummer_bezeichnung_falsch("40312", "RECHNUNG NR. 40312 vom 14.03.2026"))

    def test_zeilenweise_glaettung(self):
        roh = "RECHNUNG NR. 40312 vom 14. 03.2026\nBAR EURO 568, DO\nTrattorla Esemplo"
        neu = "RECHNUNG NR. 40312 vom 14.03.2026\nBAR EURO 68,00\nTrattoria Esempio"
        text, n = llm._zeilenweise_retten(roh, neu)
        self.assertEqual(text, "RECHNUNG NR. 40312 vom 14.03.2026\nBAR EURO 568, DO\nTrattoria Esempio")
        self.assertEqual(n, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
