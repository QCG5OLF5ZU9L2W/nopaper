# SPDX-License-Identifier: AGPL-3.0-or-later
"""J144: Neue Mail aus dem Mailarbeitsplatz.

Empfänger frei in An, Cc und Bcc (zusammen höchstens fünf, geprüft wie J32) oder über die Personensuche aus dem
Spiegel (E87); John formuliert aus Stichworten oder glättet den Text der MFA – beides auf Knopfdruck, im Code gegen
erfundene Zahlen geprüft. Anhänge hängen nie an der Mail: sie gehen als Paket über den Versanddienst (Gokapi, J130),
die Mail enthält den Link (J144 (19)–(25)). Die MFA prüft und sendet (J1); kein KI-Hinweis (J43).
Protokoll nur Anzahlen."""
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

DATEI_MAX = 60 << 20                       # eine Datei vom PC, wie archiv.MAX_DATEI
KOERPER = DATEI_MAX * 4 // 3 + 64 * 1024   # so groß darf nur „/johm/archiv/api/hochladen“ sein (Base64)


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


def _felder(p):
    """(15): An, Cc, Bcc – jede Adresse nur einmal, zusammen höchstens fünf."""
    gesehen, felder = set(), {}
    for feld in ("an", "cc", "bcc"):
        wert = str(p.get(feld) or "").strip()
        liste = outbound.recipients(wert) if wert else []
        felder[feld] = [a for a in liste if a.casefold() not in gesehen and not gesehen.add(a.casefold())]
    if not felder["an"]:
        raise ValueError("Bitte mindestens einen Empfänger in „An“ eingeben.")
    if sum(len(v) for v in felder.values()) > 5:
        raise ValueError("Höchstens fünf Empfänger in An, Cc und Bcc zusammen.")
    return felder


def abholblock(paket):
    """(20): Link, Frist und Zahl der Abrufe unter dem Text der MFA – nie das Passwort."""
    return ("\n\nIhre Dokumente aus der Praxis stehen für Sie zum Abruf bereit:\n" + "\n".join(paket["links"])
            + f"\nAbrufbar bis {paket['bis']}, {paket['abrufe']}. Den Code zum Öffnen erhalten Sie von uns auf einem anderen Weg.")


def senden(c, cfg, password, p, Conflict, check=None, paket=None):
    """(4), (6), (15)–(22): die Mail aus dem Postfach. paket (vom Aufrufer gegen die Archiv-Sitzung geprüft): Links,
    Frist, Abrufe und die Adresse der Person aus dem Spiegel."""
    beginn = time.monotonic()
    try:
        aktion = str(uuid.UUID(str(p.get("aktion", ""))))
    except ValueError:
        raise ValueError("Ungültiger Sendevorgang. Bitte die Seite neu laden.") from None
    if p.get("dateien") or p.get("archiv"):
        raise ValueError("Anhänge gehen über den Versand. Bitte die Seite neu laden.")
    felder = _felder(p)
    betreff = " ".join(str(p.get("betreff") or "").split())
    text = str(p.get("text") or "").strip()
    if not betreff or len(betreff) > 200:
        raise ValueError("Bitte einen Betreff eingeben (höchstens 200 Zeichen).")
    if not text or len(text) > 20000:
        raise ValueError("Bitte einen Text eingeben (höchstens 20000 Zeichen).")
    if check:
        check([betreff, text])               # J130 (15): kein gültiger Abholcode ohne „JA!“
    if paket:
        # (22): ein Paket, ein Empfänger – die Adresse aus dem Spiegel bei dieser Person, Cc und Bcc leer
        if felder["cc"] or felder["bcc"] or len(felder["an"]) != 1:
            raise ValueError("Mit Anhängen geht die Mail an genau einen Empfänger in „An“; Cc und Bcc bitte leeren.")
        if not paket.get("email") or felder["an"][0].casefold() != paket["email"].casefold():
            raise ValueError("Mit Anhängen geht die Mail nur an die Mailadresse, die im Spiegel bei dieser Person steht.")
        text += abholblock(paket)
    msg = EmailMessage(policy=policy.SMTP)
    msg["From"] = cfg["sender"]
    msg["To"] = ", ".join(felder["an"])
    if felder["cc"]:
        msg["Cc"] = ", ".join(felder["cc"])
    msg["Subject"] = betreff
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=cfg["sender"].rsplit("@", 1)[-1])
    msg.set_content(text + "\n")
    sent = outbound.special(c, b"\\sent", {"sent", "gesendet", "sent items", "sent messages"})
    if not sent or sent == "INBOX":
        raise ValueError("Gesendet-Ordner nicht eindeutig. Bitte in Mailcow prüfen.")
    out = msg.as_bytes()                     # (16): ohne Bcc im Kopf
    if felder["bcc"]:
        msg["Bcc"] = ", ".join(felder["bcc"])
    ablage = msg.as_bytes()                  # die Kopie in „Gesendet“ nennt Bcc
    alle = felder["an"] + felder["cc"] + felder["bcc"]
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
                refused = smtp.sendmail(cfg["sender"], alle, out)
            except smtplib.SMTPRecipientsRefused:
                with db:
                    db.execute("DELETE FROM neue_mail WHERE aktion=?", (aktion,))
                raise ValueError("Mailcow hat die Empfänger abgelehnt. Adressen prüfen.") from None
            except (smtplib.SMTPResponseException, smtplib.SMTPNotSupportedError):
                with db:
                    db.execute("DELETE FROM neue_mail WHERE aktion=?", (aktion,))
                raise ValueError("SMTP hat die Nachricht abgelehnt. Absenderberechtigung prüfen.") from None
            except OSError:
                raise Conflict("Verbindung beim Senden unterbrochen. Versandstatus unklar. Bitte Gesendet prüfen.") from None
        with db:
            db.execute("UPDATE neue_mail SET state=? WHERE aktion=?", ("gesendet" if not refused else "teilweise gesendet", aktion))
    fehlt = len(refused or {})
    protokoll("gesendet", f"{len(alle) - fehlt} Empfänger, {1 if paket else 0} Paket", beginn)
    satz = f"An {len(alle) - fehlt} Empfänger gesendet" + (f", {fehlt} abgelehnt" if fehlt else "") + (" (mit Link zum Paket)" if paket else "")
    try:
        c.append(sent, ablage, flags=[b"\\Seen"])
    except Exception:
        return {"notice": satz + ". Ablage in Gesendet bitte in Mailcow prüfen."}
    return {"notice": satz + ". Kopie in Gesendet."}
