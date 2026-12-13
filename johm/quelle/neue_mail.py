# SPDX-License-Identifier: AGPL-3.0-or-later
"""J144: Neue Mail aus dem Mailarbeitsplatz.

Empfänger frei (höchstens fünf, wie J32) oder über die Personensuche aus dem Spiegel (E87); John formuliert aus
Stichworten oder glättet den Text der MFA – beides auf Knopfdruck, im Code gegen erfundene Zahlen geprüft; Anhänge vom
PC oder aus dem Praxisarchiv. Die MFA prüft und sendet (J1); kein KI-Hinweis (J43). Protokoll nur Anzahlen und Größe."""
import base64
import mimetypes
import re
import smtplib
import ssl
import time
import uuid
from contextlib import closing
from email import policy
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import outbound
import reading

GRENZE = 25 * 1024 * 1024                  # alle Anhänge zusammen, wie FORWARD_LIMIT beim Weiterleiten (J32)
KOERPER = GRENZE * 4 // 3 + 512 * 1024     # Base64 plus Text: so groß darf die Anfrage „compose-send“ sein
NAME = re.compile(r"[^\w .,()+-]")


def protokoll(was, anzahl="-", beginn=None, code=""):
    dauer = f" · {int((time.monotonic() - beginn) * 1000)} ms" if beginn else ""
    print(f"Neue Mail: {was} · {anzahl}{dauer}" + (f" · {code}" if code else ""), flush=True)


# ---------------------------------------------------------------- Personen aus dem Spiegel (2)

def personen(text):
    import archiv
    return archiv.personen(str(text or "")[:200])


def person(pid):
    """Mailadresse und Name für die Anrede; nichts sonst geht an den Browser."""
    import anruf_termine
    import archiv
    pid = str(pid or "")
    if not archiv.PID.match(pid):
        raise ValueError("Person ungültig.")
    k = anruf_termine.kontakt(pid)
    if not k.get("nachname"):
        raise ValueError("Person im Spiegel nicht gefunden.")
    return {"pid": pid, "email": k.get("email", ""), "anrede": k.get("anrede", ""),
            "name": k["nachname"] + (", " + k["vorname"] if k.get("vorname") else "")}


def dokumente(pid):
    """(5 b): Dokumente der Person aus dem Praxisarchiv, nur was die Auswahl braucht."""
    import archiv
    pid = str(pid or "")
    if not archiv.PID.match(pid):
        raise ValueError("Person ungültig.")
    if not archiv.einstellungen():
        raise ValueError("Praxisarchiv nicht eingerichtet.")
    liste = archiv.dokumente(pid)
    return {"dokumente": [{"datum": d["datum_text"], "art": d["art"], "beschreibung": d["beschreibung"],
                           "dateien": [{"kennung": f["kennung"], "endung": f["endung"]} for f in d["dateien"]]}
                          for d in liste["dokumente"]], "gekuerzt": liste["gekuerzt"]}


# ---------------------------------------------------------------- John schreibt mit (3)

def ziffern(text):
    return re.findall(r"\d+", text or "")


def _anrede(name):
    name = " ".join(str(name or "").split())[:80]
    return f"Guten Tag {name}," if name else "Guten Tag,"


def entwurf(stichworte, name="", fachgebiet=""):
    """(3 a): Betreff und Text aus Stichworten. Jede Zahl im Ergebnis muss in den Stichworten stehen – sonst hat
    John ein Datum, eine Uhrzeit oder einen Betrag erfunden, und der Entwurf wird verworfen."""
    beginn = time.monotonic()
    stichworte = str(stichworte or "").strip()
    if not 3 <= len(stichworte) <= 2500:
        raise ValueError("Bitte Stichworte eingeben (höchstens 2500 Zeichen).")
    regel = ("Du schreibst für eine Medizinische Fachangestellte einer Arztpraxis"
             + (f" ({fachgebiet})" if fachgebiet else "") + " eine neue, kurze und höfliche E-Mail auf Deutsch "
             "aus ihren Stichworten. Antworte als JSON mit betreff und text. Der Text beginnt mit der vorgegebenen "
             "Anrede und endet mit „Freundliche Grüße“ und „Ihr Praxisteam“. Verwende nur, was in den Stichworten "
             "steht: keine Termine zusagen oder vorschlagen, keine Daten, Uhrzeiten, Beträge oder Nummern ergänzen, "
             "keine medizinischen Aussagen, Ratschläge oder Diagnosen, die nicht wörtlich in den Stichworten stehen.")
    schema = {"type": "object", "properties": {"betreff": {"type": "string"}, "text": {"type": "string"}},
              "required": ["betreff", "text"]}
    out = reading.query(regel, {"anrede": _anrede(name), "stichworte": stichworte}, 1500, schema)
    betreff = " ".join(str((out or {}).get("betreff", "")).split())[:200]
    text = str((out or {}).get("text", "")).strip()[:8000]
    if not text:
        protokoll("entwurf", 0, beginn, "LEER")
        raise ValueError("John hat keinen Entwurf geliefert. Bitte erneut versuchen oder selbst schreiben.")
    erlaubt = set(ziffern(stichworte)) | set(ziffern(_anrede(name)))
    fremd = [z for z in ziffern(betreff + " " + text) if z not in erlaubt]
    if fremd:
        protokoll("entwurf", len(fremd), beginn, "ZAHL_ERFUNDEN")
        raise ValueError("John hat eine Zahl ergänzt, die nicht in den Stichworten steht. Der Entwurf wurde verworfen – "
                         "bitte die Zahlen in die Stichworte schreiben oder selbst formulieren.")
    protokoll("entwurf", len(text), beginn)
    return {"betreff": betreff, "text": text}


def feinschliff(text):
    """(3 b): Rechtschreibung und Ton. Die Folge der Ziffern bleibt genau gleich, die Länge ähnlich (nopaper 5.4);
    sonst gilt der Text der MFA."""
    beginn = time.monotonic()
    text = str(text or "").strip()
    if not 3 <= len(text) <= 8000:
        raise ValueError("Bitte zuerst einen Text schreiben (höchstens 8000 Zeichen).")
    regel = ("Korrigiere Rechtschreibung, Zeichensetzung und Grammatik dieser E-Mail einer Arztpraxis und mache den "
             "Ton freundlich und klar. Inhalt, Reihenfolge, Namen, Daten, Uhrzeiten, Beträge und Nummern bleiben "
             "unverändert; nichts ergänzen, nichts weglassen. Antworte als JSON mit text.")
    schema = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
    neu = str((reading.query(regel, {"text": text}, 3000, schema) or {}).get("text", "")).strip()
    if not neu:
        protokoll("feinschliff", 0, beginn, "LEER")
        raise ValueError("John hat nichts geliefert. Der Text bleibt, wie er ist.")
    if ziffern(neu) != ziffern(text):
        protokoll("feinschliff", 0, beginn, "ZIFFERN")
        raise ValueError("John hätte Zahlen verändert. Der Feinschliff wurde verworfen, der Text bleibt, wie er ist.")
    if not 0.8 * len(text) <= len(neu) <= 1.3 * len(text) + 40:
        protokoll("feinschliff", 0, beginn, "LAENGE")
        raise ValueError("John hätte zu viel verändert. Der Feinschliff wurde verworfen, der Text bleibt, wie er ist.")
    protokoll("feinschliff", len(neu), beginn)
    return {"text": neu}


# ---------------------------------------------------------------- Senden (4)–(6)

def _journal():
    db = outbound.forward_journal()
    db.execute("CREATE TABLE IF NOT EXISTS neue_mail (aktion TEXT PRIMARY KEY, state TEXT, at INTEGER)")
    db.execute("DELETE FROM neue_mail WHERE at < ?", (int(time.time()) - 7 * 86400,))
    return db


def _dateiname(name, endung=""):
    name = NAME.sub("_", " ".join(str(name or "").split()))[:120].strip(" .") or "Anhang"
    return name if not endung or name.lower().endswith("." + endung.lower()) else f"{name}.{endung.lower()}"


def _hochgeladen(liste):
    out = []
    if not isinstance(liste, list) or len(liste) > 20:
        raise ValueError("Höchstens 20 Dateien vom PC.")
    for f in liste:
        if not isinstance(f, dict):
            raise ValueError("Anhang ungültig.")
        try:
            daten = base64.b64decode(str(f.get("daten", "")), validate=True)
        except ValueError:
            raise ValueError("Anhang ungültig.") from None
        if not daten:
            raise ValueError("Leere Datei: " + _dateiname(f.get("name")))
        name = _dateiname(f.get("name"))
        typ = str(f.get("typ") or mimetypes.guess_type(name)[0] or "application/octet-stream")
        if not re.fullmatch(r"[\w.+-]+/[\w.+-]+", typ):
            typ = "application/octet-stream"
        out.append((daten, typ, name))
    return out


def _aus_dem_archiv(pid, kennungen, empfaenger):
    """(5 b): nur Dateien dieser Person (frisch aus dem Archiv geprüft), nur an ihre Adresse im Spiegel."""
    import anruf_termine
    import archiv
    if not kennungen:
        return []
    if not isinstance(kennungen, list) or len(kennungen) > 40 or not all(isinstance(k, str) and archiv.KENNUNG.match(k) for k in kennungen):
        raise ValueError("Auswahl aus dem Archiv ungültig.")
    pid = str(pid or "")
    if not archiv.PID.match(pid):
        raise ValueError("Für Dokumente aus dem Archiv bitte zuerst die Person suchen.")
    adresse = str(anruf_termine.kontakt(pid).get("email", "")).strip()
    # Vorschlag aus J144 (5): Archiv-Dokumente nur an die Adresse, die im Spiegel bei genau dieser Person steht.
    if not adresse or [a.casefold() for a in empfaenger] != [adresse.casefold()]:
        raise ValueError("Dokumente aus dem Archiv gehen nur an die Mailadresse, die im Spiegel bei dieser Person "
                         "hinterlegt ist, und an niemanden sonst. Für andere Empfänger bitte den Versand nutzen.")
    zuordnung = {}
    for d in archiv.dokumente(pid)["dokumente"]:
        for f in d["dateien"]:
            zuordnung[f["kennung"]] = (d, f)
    out = []
    for k in kennungen:
        if k not in zuordnung:
            raise ValueError("Die Auswahl aus dem Archiv ist veraltet. Bitte die Dokumente neu laden und wählen.")
        d, f = zuordnung[k]
        with archiv.datei_oeffnen(k) as antwort:
            typ = antwort.headers.get("Content-Type", "application/octet-stream").split(";")[0].strip()
            daten = antwort.read(GRENZE + 1)
        name = _dateiname(" ".join(x for x in (d["datum"], d["art"]) if x), f["endung"] if re.fullmatch(r"[A-Za-z0-9]{1,6}", f["endung"] or "") else "")
        out.append((daten, typ, name))
    return out


def senden(c, cfg, password, p, Conflict, check=None):
    beginn = time.monotonic()
    try:
        aktion = str(uuid.UUID(str(p.get("aktion", ""))))
    except ValueError:
        raise ValueError("Ungültiger Sendevorgang. Bitte die Seite neu laden.") from None
    empfaenger = outbound.recipients(p.get("an"))
    betreff = " ".join(str(p.get("betreff") or "").split())
    text = str(p.get("text") or "").strip()
    if not betreff or len(betreff) > 200:
        raise ValueError("Bitte einen Betreff eingeben (höchstens 200 Zeichen).")
    if not text or len(text) > 20000:
        raise ValueError("Bitte einen Text eingeben (höchstens 20000 Zeichen).")
    if check:
        check([betreff, text])               # J130 (15): kein gültiger Abholcode ohne „JA!“
    anhaenge = _hochgeladen(p.get("dateien") or []) + _aus_dem_archiv(p.get("person"), p.get("archiv") or [], empfaenger)
    groesse = sum(len(a[0]) for a in anhaenge)
    if groesse > GRENZE:
        raise ValueError("Anhänge zusammen über 25 MB. Bitte weniger anhängen oder den Versand nutzen.")
    msg = EmailMessage(policy=policy.SMTP)
    msg["From"] = cfg["sender"]
    msg["To"] = ", ".join(empfaenger)
    msg["Subject"] = betreff
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=cfg["sender"].rsplit("@", 1)[-1])
    msg.set_content(text + "\n")
    for daten, typ, name in anhaenge:
        haupt, _, unter = typ.partition("/")
        msg.add_attachment(daten, maintype=haupt, subtype=unter or "octet-stream", filename=name)
    sent = outbound.special(c, b"\\sent", {"sent", "gesendet", "sent items", "sent messages"})
    if not sent or sent == "INBOX":
        raise ValueError("Gesendet-Ordner nicht eindeutig. Bitte in Mailcow prüfen.")
    out = msg.as_bytes()
    with closing(_journal()) as db:
        prev = db.execute("SELECT state FROM neue_mail WHERE aktion=?", (aktion,)).fetchone()
        if prev:
            raise Conflict("Diese Mail wurde schon gesendet (" + prev[0] + "). Keine erneute Übermittlung.")
        with closing(smtplib.SMTP(cfg.get("smtp_host") or cfg["host"], 587, timeout=120)) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            try:
                smtp.login(cfg["username"], password)
            except smtplib.SMTPAuthenticationError:
                raise ValueError("Mailcow hat die SMTP-Anmeldung abgelehnt. App-Passwort auf SMTP-Freigabe prüfen.") from None
            with db:
                db.execute("INSERT INTO neue_mail VALUES(?,'Versand ungeklärt',?)", (aktion, int(time.time())))
            try:
                refused = smtp.sendmail(cfg["sender"], empfaenger, out)
            except smtplib.SMTPRecipientsRefused:
                with db:
                    db.execute("DELETE FROM neue_mail WHERE aktion=?", (aktion,))
                raise ValueError("Mailcow hat die Empfänger abgelehnt. Adressen prüfen.") from None
            except (smtplib.SMTPResponseException, smtplib.SMTPNotSupportedError):
                with db:
                    db.execute("DELETE FROM neue_mail WHERE aktion=?", (aktion,))
                raise ValueError("SMTP hat die Nachricht abgelehnt. Größe und Absenderberechtigung prüfen.") from None
            except OSError:
                raise Conflict("Verbindung beim Senden unterbrochen. Versandstatus unklar. Bitte Gesendet prüfen.") from None
        with db:
            db.execute("UPDATE neue_mail SET state=? WHERE aktion=?", ("gesendet" if not refused else "teilweise gesendet", aktion))
    fehlt = len(refused or {})
    protokoll("gesendet", f"{len(empfaenger) - fehlt} Empfänger, {len(anhaenge)} Anhänge, {groesse // 1024} KB", beginn)
    satz = f"An {len(empfaenger) - fehlt} Empfänger gesendet" + (f", {fehlt} abgelehnt" if fehlt else "")
    try:
        c.append(sent, out, flags=[b"\\Seen"])
    except Exception:
        return {"notice": satz + ". Ablage in Gesendet bitte in Mailcow prüfen."}
    return {"notice": satz + ". Kopie in Gesendet."}

