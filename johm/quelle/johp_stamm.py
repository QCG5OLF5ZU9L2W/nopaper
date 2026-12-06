# SPDX-License-Identifier: AGPL-3.0-or-later
"""Johp P18: Abgleich der gelesenen Person mit dem gemeinsamen Spiegel der Patientenstammdaten (E87).

Nur lesend, nur zur Anzeige auf der Testseite. Werte aus dem Spiegel stehen nie in einer Datei: Der
Sidecar bekommt nur Stufe, Zahl der Treffer, Suchweg und Stand des Spiegels; die Werte selbst hält
dieses Modul zehn Minuten im Arbeitsspeicher. Das Protokoll nennt Kennung, Stufe, Zahl und Dauer.

P23: genau eine passende Person im Stamm ist sicher, keine oder mehrere nicht. Gezählt wird in einer Kopie des
Stamms im Arbeitsspeicher (E88), die nur für die Dauer eines Abgleichs besteht."""
import datetime as dt
import json
import os
import ssl
import time
from pathlib import Path
from contextlib import contextmanager
from threading import Lock, Timer

import appointments
import johp

SPALTEN = "patid_ext, nachname, vorname, namensvorsatz, geburtsdatum, versichertennummer"  # E88: nur was der Vergleich braucht
ZUSATZ = "patid_ext, behandler, letzter_besuch"  # nur für die angezeigten Personen nachgelesen
MERKMALE = ("nachname", "vorname", "geburtsdatum")
OK = ("ja", "teil", "aehnlich")
SICHER = ("bestaetigt", "aehnlich", "name", "ergaenzt", "abweichend", "einzeln", "einzeln_abweichend")
VORSCHLAEGE = 5
HALTBAR_S = 600
_merk = {}
_sperre = Lock()


def einstellung():
    """Abschnitt "spiegel" in kalender.json (wie johm J110); None, wenn er fehlt oder kein Host gesetzt ist."""
    cfg = appointments.settings().get("spiegel")
    if not isinstance(cfg, dict) or not str(cfg.get("host") or "").strip():
        return None
    return cfg


def zugang(cfg):
    """Benutzer und Kennwort. Eigener Benutzer für johp, wenn sein Credential da ist (E87 Punkt 4); sonst der
    Zugang, den johm auf diesem Rechner schon hat (J110) – beide laufen im selben Dienst."""
    ordner = Path(os.environ.get("CREDENTIALS_DIRECTORY", "/nonexistent"))
    if (ordner / "spiegel-johp").exists():
        return str(cfg.get("johp_benutzer", "spiegel_johp")), (ordner / "spiegel-johp").read_text().rstrip("\r\n")
    return str(cfg.get("benutzer", "spiegel_johm")), (ordner / "spiegel-johm").read_text().rstrip("\r\n")


def verbinden(cfg):
    """Nur lesend. TLS wie bei johm: mit ca_datei wird der Server geprüft."""
    import pymysql
    tls = None
    if cfg.get("tls", True) is not False:
        tls = ssl.create_default_context(cafile=cfg["ca_datei"]) if cfg.get("ca_datei") else ssl.create_default_context()
        if not cfg.get("ca_datei") or cfg.get("hostname_pruefen") is False:
            tls.check_hostname = False
        if not cfg.get("ca_datei"):
            tls.verify_mode = ssl.CERT_NONE
    benutzer, kennwort = zugang(cfg)
    return pymysql.connect(host=str(cfg["host"]), port=int(cfg.get("port", 3306)), user=benutzer,
                           password=kennwort, database=str(cfg.get("datenbank", "spiegel")), ssl=tls,
                           connect_timeout=3, read_timeout=20, charset="utf8mb4")


def grund(fehler):
    """Warum der Spiegel nicht gelesen wurde: fehlende Rechte (MariaDB 1142/1143/1044/1045) oder die Verbindung."""
    code = fehler.args[0] if getattr(fehler, "args", None) and isinstance(fehler.args[0], int) else None
    return {1142: "rechte", 1143: "rechte", 1044: "rechte", 1045: "anmeldung"}.get(code, "verbindung")


def roh(car):
    """Alle Lesungen mit ihrem Leser: Liste aus (Leser, {nachname, vorname, geburtsdatum}), dazu die
    Versichertennummer aus dem Barcode. Der Barcode geht allem vor und zählt wie zwei gleiche Leser."""
    if not car:
        return [], None
    b = car.get("barcode") or {}
    if johp.barcode_person(car):
        les = {k: b[k] for k in MERKMALE}
        return [("barcode", les), ("barcode-2", les)], (b.get("versichertennummer") if b.get("vnr_gueltig") else None)
    out = []
    for name, e in car.get("leser", {}).items():
        gruppen = {}
        for f in e.get("felder") or []:
            gruppe, _, feld = str(f.get("pfad") or "").rpartition(".")
            if feld not in MERKMALE:
                continue
            wert = f.get("uebernommen") or f.get("gelesen")
            if feld == "geburtsdatum" and wert:
                tag_ = johp.datum(wert)
                wert = tag_.isoformat() if tag_ else None
            if wert:
                gruppen.setdefault(gruppe, {})[feld] = str(wert).strip()
        w = e.get("werte") or {}
        p = w.get("patient") if "patient" in w else w
        if isinstance(p, dict):
            gruppen["\0uebernommen"] = {k: p.get(k) for k in MERKMALE}
        for les in gruppen.values():
            les = {k: v for k, v in les.items() if v}
            if les:
                out.append((name, les))
    return out, None


def lesungen(car):
    """P19: alle Lesungen als Suchbegriff, auch verworfene, jede einmal. Rückgabe: (Lesungen, Versichertennummer)."""
    paare, vnr = roh(car)
    out, gesehen = [], set()
    for _, les in paare:
        schluessel = (johp.namenskern(les.get("nachname", "")), johp.namenskern(les.get("vorname", "")), les.get("geburtsdatum"))
        if any(schluessel) and schluessel not in gesehen:
            gesehen.add(schluessel)
            out.append(les)
    return out[:8], vnr


def kern(merkmal, wert):
    return (wert or "") if merkmal == "geburtsdatum" else johp.namenskern(wert or "")


def gelesen_von(paare):
    """Je Merkmal jeder gelesene Wert mit den Lesern, die ihn gelesen haben: {merkmal: {wert: {leser}}}."""
    out = {}
    for leser, les in paare:
        for m in MERKMALE:
            k = kern(m, les.get(m))
            if k:
                out.setdefault(m, {}).setdefault(k, set()).add(leser)
    return out


def tag(wert):
    return wert.isoformat()[:10] if isinstance(wert, (dt.date, dt.datetime)) else (str(wert)[:10] if wert else None)


def namensteil(gelesen, stamm):
    """P22: Der gelesene Name ist ein ganzer Teil des Namens im Stamm oder umgekehrt, gleich an welcher Stelle
    („Lena“ bei „Anna-Lena“); Bruchstücke eines Worts zählen nicht."""
    a, b = set(gelesen.split()), set(stamm.split())
    return bool(a and b) and (a <= b or b <= a)


def aehnlich(a, b):
    """P23 (5): höchstens ein Zeichen Unterschied bei kurzen Namen (bis fünf Zeichen), sonst zwei; unter vier
    Zeichen nie („Lea“ und „Lia“ sind zwei Namen). Einfügen, Löschen und Ersetzen zählen je eins."""
    if min(len(a), len(b)) < 4:
        return False
    grenze = 1 if min(len(a), len(b)) <= 5 else 2
    if abs(len(a) - len(b)) > grenze:
        return False
    vor = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        akt = [i]
        for j, y in enumerate(b, 1):
            akt.append(min(vor[j] + 1, akt[-1] + 1, vor[j - 1] + (x != y)))
        if min(akt) > grenze:
            return False
        vor = akt
    return vor[-1] <= grenze


def name_passt(gelesen, kerne):
    """„ja“, „teil“ (ganzer Teil eines Doppelnamens), „aehnlich“ (Schreibweise) oder „nein“."""
    beste = "nein"
    for k in kerne:
        if not k or not gelesen:
            continue
        if gelesen == k:
            return "ja"
        if namensteil(gelesen, k):
            beste = "teil"
        elif beste == "nein" and aehnlich(gelesen, k):
            beste = "aehnlich"
    return beste


class Kopie:
    """E88: der Stamm im Arbeitsspeicher, nur für einen Abgleich. Nichts davon geht auf die Platte."""
    def __init__(self, zeilen, stand):
        spalten = SPALTEN.split(", ")
        self.stand, self.verworfen = stand, False
        self.zeilen, self.nach_geb, self.nach_n, self.nach_v = [], {}, {}, {}
        for row in zeilen:
            z = dict(zip(spalten, row))
            z["geburtsdatum"] = tag(z["geburtsdatum"])
            nk = {johp.namenskern(" ".join(x for x in (z["namensvorsatz"], z["nachname"]) if x)), johp.namenskern(z["nachname"] or "")} - {""}
            p = {"z": z, "nk": nk, "vk": johp.namenskern(z["vorname"] or "")}
            self.zeilen.append(p)
            if z["geburtsdatum"]:
                self.nach_geb.setdefault(z["geburtsdatum"], []).append(p)
            for wort in {t for k in nk for t in k.split()}:
                self.nach_n.setdefault(wort, []).append(p)
            for wort in set(p["vk"].split()):
                self.nach_v.setdefault(wort, []).append(p)

    def leeren(self):
        self.verworfen = True
        self.zeilen, self.nach_geb, self.nach_n, self.nach_v = [], {}, {}, {}

    def kandidaten(self, les):
        """Wer in mindestens einem gelesenen Wert genau übereinstimmt (Geburtsdatum oder ein ganzes Namenswort)."""
        if self.verworfen:  # nie „nicht im Stamm“ aus einer geleerten Kopie
            raise RuntimeError("Stammkopie verworfen")
        funde = {}
        for r in les:
            quellen = [self.nach_geb.get(r.get("geburtsdatum"), [])]
            quellen += [self.nach_n.get(t, []) for t in kern("nachname", r.get("nachname")).split()]
            quellen += [self.nach_v.get(t, []) for t in kern("vorname", r.get("vorname")).split()]
            for liste in quellen:
                for p in liste:
                    funde[id(p)] = p
        return list(funde.values())


_kopie = None
_uhr = None
_zustand = Lock()  # schützt den Zeiger auf die Kopie
_lauf = Lock()     # ein Abgleich nach dem anderen: nie mehr als eine Kopie


def verwerfen(grund_="ende"):
    """E88 (6): Kopie leeren und loslassen. Läuft am Ende jedes Abgleichs, nach einem Fehler und vom Zeitgeber."""
    global _kopie, _uhr
    with _zustand:
        kopie, uhr, _kopie, _uhr = _kopie, _uhr, None, None
    if uhr:
        uhr.cancel()
    if kopie is not None:
        zahl = len(kopie.zeilen)
        kopie.leeren()
        print(f"johp: Stammkopie verworfen ({grund_}): {zahl} Zeilen", flush=True)


def laden(conn):
    global _kopie, _uhr
    beginn = time.monotonic()
    with conn.cursor() as q:
        q.execute(f"SELECT {SPALTEN} FROM patient WHERE geloescht = 0")
        zeilen = q.fetchall()
        q.execute("SELECT MAX(stand) FROM patient")
        stand = (q.fetchone() or [None])[0]
    verwerfen("ersetzt")
    kopie = Kopie(zeilen, stand)
    uhr = Timer(HALTBAR_S, verwerfen, ("frist",))
    uhr.daemon = True
    with _zustand:
        _kopie, _uhr = kopie, uhr
    uhr.start()
    zahl = len(kopie.zeilen)
    print(f"johp: Stammkopie geladen: {zahl} Zeilen · {int((time.monotonic() - beginn) * 1000)} ms", flush=True)
    return kopie


@contextmanager
def stammkopie(conn):
    """Lädt die Kopie für einen Abgleich und verwirft sie danach in jedem Fall."""
    with _lauf:
        try:
            yield laden(conn)
        finally:
            verwerfen("ende")


def urteil(p, werte):
    """Was an einer Person mit dem Gelesenen übereinstimmt; es zählt die beste Lesung je Merkmal (P19: der Stamm
    entscheidet zwischen widersprüchlichen Lesungen). „fehlt“ = nicht gelesen."""
    out = {}
    for m in MERKMALE:
        gelesen = werte.get(m)
        if not gelesen:
            out[m] = "fehlt"
        elif m == "geburtsdatum":
            out[m] = "ja" if p["z"]["geburtsdatum"] in gelesen else "nein"
        else:
            kerne = p["nk"] if m == "nachname" else {p["vk"]}
            out[m] = min((name_passt(w, kerne) for w in gelesen), key=("ja", "teil", "aehnlich", "nein").index)
    return out


def leserzahl(p, m, werte):
    """Wie viele Leser einen Wert gelesen haben, der zu dieser Person passt."""
    kerne = p["nk"] if m == "nachname" else {p["vk"]}
    passt_ = lambda w: p["z"]["geburtsdatum"] == w if m == "geburtsdatum" else name_passt(w, kerne) in OK
    return len(set().union(*(wer for w, wer in werte.get(m, {}).items() if passt_(w))))


def anzeige_person(z, p):
    return {"patid_ext": z["patid_ext"], "nachname": " ".join(x for x in (z["namensvorsatz"], z["nachname"]) if x),
            "vorname": z["vorname"], "geburtsdatum": tag(z["geburtsdatum"]), "behandler": z.get("behandler"),
            "letzter_besuch": tag(z.get("letzter_besuch")), "passt": p}


def zaehlen(kopie, paare, les):
    """P23: von streng nach locker. Rückgabe: (Stufe, Personen der entscheidenden Runde, passende Merkmale,
    abweichendes Merkmal)."""
    werte = gelesen_von(paare)
    gelesen = [m for m in MERKMALE if werte.get(m)]
    bewertet = [(p, urteil(p, werte)) for p in kopie.kandidaten(les)]
    rang = lambda k: (-sum(k[1][m] in OK for m in MERKMALE), -sum(k[1][m] == "ja" for m in MERKMALE), str(k[0]["z"]["patid_ext"]))

    def eine(k):
        p, u = k
        passend = [m for m in gelesen if u[m] in OK]
        weicht = next((m for m in gelesen if u[m] == "nein"), None)
        if len(passend) == 3:
            return ("bestaetigt" if all(u[m] == "ja" for m in passend) else "aehnlich"), [k], passend, None
        if len(passend) == 2:
            return ("abweichend" if weicht else "name" if "geburtsdatum" not in passend else "ergaenzt"), [k], passend, weicht
        if leserzahl(p, passend[0], werte) < 2:  # ein Merkmal allein trägt nur, wenn zwei Leser es so gelesen haben
            return "vorschlag", [k], passend, weicht
        return ("einzeln_abweichend" if weicht else "einzeln"), [k], passend, weicht

    runde = sorted((k for k in bewertet if all(k[1][m] in OK for m in gelesen)), key=rang)
    if len(runde) == 1:
        return eine(runde[0])
    if len(runde) > 1:
        return "mehrere", runde, gelesen, None
    if len(gelesen) >= 2:  # genau ein Merkmal weglassen, jedes der Reihe nach; alle Varianten zusammen zählen
        runde = sorted((k for k in bewertet if sum(k[1][m] in OK for m in gelesen) == len(gelesen) - 1), key=rang)
        if len(runde) == 1:
            return eine(runde[0])
        if runde:
            return "vorschlag", runde, [], None
    return "keiner", [], [], None  # weiter wird nicht gelockert (P23 Nachtrag, Punkt 3)


def ergebnis(kopie, paare, les, vnr, conn=None, einig=None):
    """Stufe (P23) und, was die Seite zeigt. Werte aus dem Stamm bleiben im Arbeitsspeicher."""
    stufe, runde, passend, weicht = zaehlen(kopie, paare, les)
    stand = kopie.stand
    out = {"stufe": stufe, "treffer": len(runde), "weg": "+".join(passend) + (f"-{weicht}" if weicht else "") or None,
           "stand": stand.isoformat(timespec="minutes") if isinstance(stand, dt.datetime) else None,
           "hinweis": {"widerspruch": "uneins", "keine": "verworfen"}.get(einig),
           "gelesen": {k: list(dict.fromkeys(r[k] for r in les if r.get(k))) for k in MERKMALE}}
    if stufe in SICHER:
        out["passend"], out["weicht"] = passend, weicht
    zeigen = [(dict(p["z"]), u) for p, u in runde[:1 if stufe in SICHER else VORSCHLAEGE]]
    if conn is not None and zeigen:  # Behandler und letzter Besuch nur für die angezeigten Personen
        with conn.cursor() as q:
            q.execute(f"SELECT {ZUSATZ} FROM patient WHERE patid_ext IN ({', '.join(['%s'] * len(zeigen))})", tuple(z["patid_ext"] for z, _ in zeigen))
            mehr = {row[0]: row for row in q.fetchall()}
        for z, _ in zeigen:
            if z["patid_ext"] in mehr:
                z["behandler"], z["letzter_besuch"] = mehr[z["patid_ext"]][1], mehr[z["patid_ext"]][2]
    if stufe in SICHER:
        z, u = zeigen[0]
        out["person"] = anzeige_person(z, u)
        nummer = str(z["versichertennummer"] or "").strip().upper()
        out["vnr_gleich"] = (nummer == str(vnr).strip().upper()) if vnr and nummer else None
    else:
        if stufe == "mehrere":
            nummern = {str(p["z"]["versichertennummer"]).strip().upper() for p, _ in runde if str(p["z"]["versichertennummer"] or "").strip()}
            out["vnr_verschieden"] = len(nummern) > 1
        out["vorschlaege"] = [anzeige_person(z, u) for z, u in zeigen]
    return out


def block(erg):
    """Was in den Sidecar darf: keine Werte aus dem Spiegel (E87 Punkt 5)."""
    if not erg or erg.get("stufe") in (None, "aus"):
        return None
    out = {k: erg.get(k) for k in ("stufe", "treffer", "weg", "stand")}
    if erg.get("hinweis"):
        out["hinweis"] = erg["hinweis"]  # „uneins“ oder „verworfen“: sagt etwas über die Lesung, kein Wert aus dem Stamm
    return out


def abgleichen(doc_id, car, conn=None, kopie=None):
    """Ergebnis für ein Dokument; wirft nie. Sichere Stufen stehen in SICHER; sonst mehrere, vorschlag, keiner,
    keine_person, fehler, aus."""
    cfg = einstellung()
    if not cfg:
        return {"stufe": "aus"}
    paare, vnr = roh(car)
    les, _ = lesungen(car)
    if not les:
        return {"stufe": "keine_person", "treffer": 0, "weg": None, "stand": None}
    schluessel = (doc_id, (car or {}).get("zeit"))
    with _sperre:
        for k in [k for k, (ende, _) in _merk.items() if ende <= time.monotonic()]:
            del _merk[k]
        if schluessel in _merk:
            return _merk[schluessel][1]
    beginn = time.monotonic()
    try:
        if kopie is not None:
            erg = ergebnis(kopie, paare, les, vnr, conn, einig=johp.einigkeit(car))
        else:
            eigene = conn is None
            conn = conn or verbinden(cfg)
            try:
                with stammkopie(conn) as k:
                    erg = ergebnis(k, paare, les, vnr, conn, einig=johp.einigkeit(car))
            finally:
                if eigene:
                    conn.close()
    except Exception as fehler:  # nie „nicht im Stamm“, wenn der Spiegel nicht gelesen werden kann
        warum = grund(fehler)
        print(f"johp: Stamm {doc_id} nicht lesbar ({type(fehler).__name__}, {warum})", flush=True)
        return {"stufe": "fehler", "grund": warum, "treffer": 0, "weg": None, "stand": None}
    print(f"johp: Stamm {doc_id}: Stufe {erg['stufe']} · Treffer {erg['treffer']} · {int((time.monotonic() - beginn) * 1000)} ms", flush=True)
    with _sperre:
        if len(_merk) >= 600:
            del _merk[next(iter(_merk))]
        _merk[schluessel] = (time.monotonic() + HALTBAR_S, erg)
    return erg


def eintragen(doc_id, car, erg):
    """Schreibt den Block `stamm` in den Sidecar, wenn er sich geändert hat. „fehler“ überschreibt nichts."""
    neu = block(erg)
    if not car or neu is None or erg["stufe"] == "fehler" or car.get("stamm") == neu:
        return
    car["stamm"] = neu
    johp.atomar(johp.pfad(doc_id, ".johp.json"), json.dumps(car, ensure_ascii=False, indent=2).encode())


def anzeige(doc_id, car):
    """Für die Detailansicht: Ergebnis mit Werten aus dem Arbeitsspeicher; hält den Block im Sidecar aktuell."""
    if not car or not car.get("leser"):
        return {"stufe": "aus"}
    erg = abgleichen(doc_id, car)
    eintragen(doc_id, car, erg)
    return erg


def alle_abgleichen():
    """Gleicht alle gelesenen Dokumente im Testordner ab (eine Verbindung); gibt die Zahl je Stufe zurück."""
    cfg = einstellung()
    if not cfg:
        raise ValueError("Der Spiegel ist nicht eingerichtet (Abschnitt „spiegel“ in kalender.json).")
    zahl = {}
    try:
        conn = verbinden(cfg)
    except Exception as fehler:
        warum = grund(fehler)
        print(f"johp: Stamm nicht erreichbar ({type(fehler).__name__}, {warum})", flush=True)
        raise ValueError({"anmeldung": "Der Spiegel lehnt die Anmeldung ab (Benutzer oder Kennwort).",
                          "rechte": "Der Benutzer darf die Datenbank spiegel nicht lesen."}.get(warum, "Der Spiegel ist nicht erreichbar.")) from None
    try:
        try:
            eingang = stammkopie(conn)
            kopie = eingang.__enter__()
        except Exception as fehler:
            warum = grund(fehler)
            print(f"johp: Stamm nicht lesbar ({type(fehler).__name__}, {warum})", flush=True)
            raise ValueError("Der Benutzer darf im Spiegel nicht alle nötigen Spalten lesen." if warum == "rechte" else "Der Spiegel ist nicht erreichbar.") from None
        try:
            with _sperre:
                _merk.clear()  # ein ausdrücklicher Abgleich rechnet neu
            for meta_path in sorted(johp.ordner().glob("*.meta.json")):
                doc_id = meta_path.name[:-len(".meta.json")]
                car = johp.json_lesen(johp.pfad(doc_id, ".johp.json"))
                if not johp.ID.fullmatch(doc_id) or not car or not car.get("leser"):
                    continue
                erg = abgleichen(doc_id, car, conn, kopie)
                eintragen(doc_id, car, erg)
                zahl[erg["stufe"]] = zahl.get(erg["stufe"], 0) + 1
        finally:
            eingang.__exit__(None, None, None)
    finally:
        conn.close()
    return zahl
