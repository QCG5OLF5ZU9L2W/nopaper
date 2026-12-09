# SPDX-License-Identifier: AGPL-3.0-or-later
"""J136: Anruf-Tab – johm verfolgt die Anrufe der Telefonanlage (Asterisk Manager Interface, nur lesend) und sagt dem
Tab einer Nebenstelle, wer anruft.

- Beim Klingeln (DialBegin) sucht johm die Nummer im Spiegel (Tabelle `telefon`) und bereitet bei genau einer Person die
  Kartei vor (J136 (4)); der Tab erfährt nur „klingelt“, ohne Namen.
- Erst die Nebenstelle, die annimmt (DialEnd mit ANSWER), bekommt die Person (J136 (5)) – auch bei Gruppenrufen.
- Auflegen (Hangup): „aufgelegt“, die Seite behält die Akte bis zum nächsten Anruf (J136 (6)).
- johm sendet keine Aktion außer Login/Logoff an die Anlage. Protokoll nie mit Nummer, Name oder patid_ext (J136 (10)).
"""
import asyncio
import datetime as dt
import os
import re
import time
from pathlib import Path

import appointments
import archiv
import stamm

VORBEREITET_S = 180     # vorbereitete Kartei so lange halten, wenn niemand annimmt (J136 (4))
TAKT_S = 20             # Lebenszeichen im Ereignisstrom
NEU_S = (2, 5, 15, 60)  # Wartezeiten nach einem Verbindungsabbruch zur Anlage
KANAL = re.compile(r"^(?:PJSIP|SIP|IAX2|Local)/(\d{2,6})(?:@[^-]*)?-", re.I)
NEBENSTELLE = re.compile(r"^\d{2,6}$")

ZUSTAND = {"zentrale": None}


def einstellung():
    """Abschnitt `anruf` in kalender.json: {"host", "port" (5038), "benutzer", "nebenstellen": [{"nummer", "name"}]};
    Kennwort nur als Credential `anruf-ami`."""
    try:
        cfg = appointments.settings().get("anruf") or {}
    except Exception:
        cfg = {}
    neben = []
    for n in cfg.get("nebenstellen") or []:
        if isinstance(n, dict) and NEBENSTELLE.match(str(n.get("nummer", ""))):
            neben.append({"nummer": str(n["nummer"]), "name": str(n.get("name") or "")[:40]})
    try:
        port = int(cfg.get("port") or 5038)
    except (TypeError, ValueError):
        port = 5038
    return {"host": str(cfg.get("host") or ""), "port": port, "benutzer": str(cfg.get("benutzer") or ""),
            "nebenstellen": neben}


def kennwort():
    try:
        return (Path(os.environ.get("CREDENTIALS_DIRECTORY", "/nonexistent")) / "anruf-ami").read_text().strip()
    except OSError:
        return ""


def nebenstelle(kanal):
    """'PJSIP/21-0000001a' → '21'; Local-Kanäle von Gruppenrufen ('Local/21@from-queue-…') ebenso."""
    m = KANAL.match(str(kanal or ""))
    return m.group(1) if m else ""


def protokoll(was, neben="-", treffer="-", code=""):
    print(f"Anruf: {was} · Nebenstelle {neben} · Treffer {treffer}" + (f" · {code}" if code else ""), flush=True)


def personen_zur_nummer(nummer, verbinden=None):
    """Personen im Spiegel zu einer Nummer (E.164 wie in `telefon`), nicht gelöschte, höchstens 10."""
    e = stamm.e164(nummer)
    if not e:
        return []
    cfg = stamm.settings()
    if not cfg:
        return []
    try:
        conn = (verbinden or stamm.connect)(cfg)
    except Exception as ex:
        protokoll("spiegel", code=type(ex).__name__)
        return []
    try:
        with conn.cursor() as q:
            q.execute(f"SELECT DISTINCT {archiv.SPALTEN} FROM telefon t JOIN patient p ON p.patid_ext = t.patid_ext "
                      "WHERE t.nummer = %s AND p.geloescht = 0 ORDER BY p.nachname, p.vorname LIMIT 10", (e,))
            return [archiv.person(z) for z in q.fetchall()]
    except Exception as ex:
        protokoll("spiegel", code=type(ex).__name__)
        return []
    finally:
        try:
            conn.close()
        except Exception:
            pass


def nummer_zeigen(nummer):
    n = str(nummer or "").strip()
    if not n or n.lower() in ("anonymous", "unknown", "<unknown>", "restricted"):
        return ""
    return n


class Zentrale:
    """Zustand je Nebenstelle und die Abonnenten (Ereignisströme der Tabs). Nur Arbeitsspeicher."""

    def __init__(self, suchen=None, vorbereiten=None, jetzt=None):
        self.anrufe = {}          # Linkedid -> {"nummer", "personen", "klingelt": set, "an": Nebenstelle}
        self.neben = {}           # Nebenstelle -> Zustand für den Tab
        self.hoerer = {}          # Nebenstelle -> [asyncio.Queue]
        self.vorrat = {}          # pid -> (Kartei, Zeit) – vorbereitet beim Klingeln
        self.suchen = suchen or personen_zur_nummer
        self.vorbereiten = vorbereiten
        self.doks_vorbereiten = None   # J138 (7): async pid -> None, Dokumente und Vorschauen in den Vorrat (archiv_web)
        self.jetzt = jetzt or time.monotonic
        self.verbunden = False
        self.folge = 0            # 0.10.140: laufende Nummer je Zustand; die Zeit hat nur Sekunden

    # Abonnenten
    def abonnieren(self, n):
        q = asyncio.Queue(maxsize=20)
        self.hoerer.setdefault(n, []).append(q)
        q.put_nowait(self.zustand(n))
        return q

    def abbestellen(self, n, q):
        if q in self.hoerer.get(n, []):
            self.hoerer[n].remove(q)

    def zustand(self, n):
        z = dict(self.neben.get(n) or {"zustand": "ruhe"})
        z["nebenstelle"] = n
        z["anlage"] = self.verbunden
        return z

    def melden(self, n, **werte):
        self.folge += 1
        self.neben[n] = {**werte, "zeit": dt.datetime.now().isoformat(timespec="seconds"), "folge": self.folge}
        for q in list(self.hoerer.get(n, [])):
            try:
                q.put_nowait(self.zustand(n))
            except asyncio.QueueFull:
                pass

    async def _doks(self, pid):
        try:
            await self.doks_vorbereiten(pid)
        except Exception as ex:
            protokoll("vorbereiten dokumente", code=type(ex).__name__)

    def vorrat_holen(self, pid):
        k = self.vorrat.pop(pid, None)
        return k[0] if k and self.jetzt() - k[1] < VORBEREITET_S else None

    def aufraeumen(self):
        t = self.jetzt()
        for pid in [p for p, (_, z) in self.vorrat.items() if t - z >= VORBEREITET_S]:
            del self.vorrat[pid]
        for lid in [l for l, a in self.anrufe.items() if t - a["beginn"] > 6 * 3600]:
            del self.anrufe[lid]

    # Ereignisse der Anlage
    async def ereignis(self, e):
        art = e.get("Event", "")
        lid = e.get("Linkedid") or e.get("Uniqueid") or ""
        if art == "DialBegin":
            n = nebenstelle(e.get("DestChannel"))
            if not n or not lid:
                return
            a = self.anrufe.get(lid)
            if a is None:
                nummer = nummer_zeigen(e.get("CallerIDNum"))
                a = self.anrufe[lid] = {"nummer": nummer, "personen": None, "klingelt": set(), "an": "",
                                        "beginn": self.jetzt()}
                a["personen"] = await asyncio.to_thread(self.suchen, nummer) if nummer else []
                if len(a["personen"]) == 1 and self.vorbereiten:
                    pid = a["personen"][0]["pid"]
                    if self.doks_vorbereiten:     # J138 (7): parallel zur Kartei, ohne auf sie zu warten
                        asyncio.get_running_loop().create_task(self._doks(pid))
                    try:
                        self.vorrat[pid] = (await asyncio.to_thread(self.vorbereiten, pid), self.jetzt())
                    except Exception as ex:
                        protokoll("vorbereiten", code=type(ex).__name__)
            if n in a["klingelt"] or a["an"]:
                return
            a["klingelt"].add(n)
            if (self.neben.get(n) or {}).get("zustand") != "gespraech":
                self.melden(n, zustand="klingelt")           # ohne Namen (J136 (4))
            protokoll("klingelt", n, len(a["personen"] or []))
        elif art == "DialEnd":
            n = nebenstelle(e.get("DestChannel"))
            a = self.anrufe.get(lid)
            if not n or a is None:
                return
            a["klingelt"].discard(n)
            if e.get("DialStatus") == "ANSWER":
                a["an"] = n
                self.melden(n, zustand="gespraech", nummer=a["nummer"], personen=a["personen"] or [],
                            seit=dt.datetime.now().isoformat(timespec="seconds"))
                protokoll("angenommen", n, len(a["personen"] or []))
            elif (self.neben.get(n) or {}).get("zustand") == "klingelt":
                self.melden(n, zustand="ruhe")
            for andere in list(a["klingelt"]) if a["an"] else []:
                if (self.neben.get(andere) or {}).get("zustand") == "klingelt":
                    self.melden(andere, zustand="ruhe")
                a["klingelt"].discard(andere)
        elif art == "Hangup":
            a = self.anrufe.get(lid)
            if a is None:
                return
            n = nebenstelle(e.get("Channel"))
            if a["an"] and (n == a["an"] or e.get("Uniqueid") == lid):
                alt = self.neben.get(a["an"]) or {}
                if alt.get("zustand") == "gespraech":
                    self.melden(a["an"], zustand="aufgelegt", nummer=alt.get("nummer", ""),
                                personen=alt.get("personen", []), seit=alt.get("seit", ""))
                    protokoll("aufgelegt", a["an"])
            if e.get("Uniqueid") == lid:              # der Kanal des Anrufers – Anruf zu Ende
                for n2 in a["klingelt"]:
                    if (self.neben.get(n2) or {}).get("zustand") == "klingelt":
                        self.melden(n2, zustand="ruhe")
                del self.anrufe[lid]


def zentrale():
    if ZUSTAND["zentrale"] is None:
        import archiv_kartei
        ZUSTAND["zentrale"] = Zentrale(vorbereiten=archiv_kartei.laden)
    return ZUSTAND["zentrale"]


# ---------------------------------------------------------------- Verbindung zur Anlage (AMI)

async def nachricht(leser):
    """Eine AMI-Nachricht (Zeilen „Schlüssel: Wert“ bis zur Leerzeile) als dict; None am Ende des Stroms."""
    werte = {}
    while True:
        zeile = await leser.readline()
        if not zeile:
            return None
        t = zeile.decode("utf-8", "replace").rstrip("\r\n")
        if not t:
            if werte:
                return werte
            continue
        k, _, v = t.partition(":")
        werte.setdefault(k.strip(), v.strip())


async def verbinden(cfg, pw, z, oeffnen=None):
    """Einmal verbinden, anmelden, Ereignisse lesen bis zum Abbruch."""
    leser, schreiber = await (oeffnen or asyncio.open_connection)(cfg["host"], cfg["port"])
    try:
        await asyncio.wait_for(leser.readline(), 10)                   # „Asterisk Call Manager/…“
        schreiber.write(("Action: Login\r\nUsername: " + cfg["benutzer"] + "\r\nSecret: " + pw
                         + "\r\nEvents: call\r\n\r\n").encode())
        await schreiber.drain()
        antwort = await asyncio.wait_for(nachricht(leser), 10)
        if not antwort or antwort.get("Response") != "Success":
            raise PermissionError("AMI_LOGIN")
        z.verbunden = True
        protokoll("anlage verbunden")
        while True:
            e = await nachricht(leser)
            if e is None:
                raise ConnectionError("AMI_ENDE")
            if "Event" in e:
                await z.ereignis(e)
    finally:
        z.verbunden = False
        try:
            schreiber.close()
        except Exception:
            pass


async def lauschen(app):
    """Hintergrund: mit der Anlage verbunden bleiben, solange `anruf` eingerichtet ist (cleanup_ctx)."""
    async def lauf():
        versuch = 0
        while True:
            cfg, pw = einstellung(), kennwort()
            if not (cfg["host"] and cfg["benutzer"] and pw):
                await asyncio.sleep(300)
                continue
            try:
                await verbinden(cfg, pw, zentrale())
                versuch = 0
            except asyncio.CancelledError:
                raise
            except Exception as ex:
                protokoll("anlage getrennt", code=type(ex).__name__)
            await asyncio.sleep(NEU_S[min(versuch, len(NEU_S) - 1)])
            versuch += 1
            zentrale().aufraeumen()
    task = asyncio.create_task(lauf())
    try:
        yield
    finally:
        task.cancel()
