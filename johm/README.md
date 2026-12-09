# Johm Kalender

**Deutsch** | [English](README.en.md)

Erweiterung des Mailarbeitsplatzes `nopaper-mail` für Arztpraxen: erkennt Terminanliegen in der
Eingangspost, schlägt freie Plätze aus einem Nextcloud-Kalender vor, reserviert sie beim Versand des
Angebots und bucht nach der Bestätigung der Patientin. Alles läuft lokal mit einem Sprachmodell über
Ollama.

**Stand:** in Erprobung an einer Bezugsinstallation. Fast alles ist nur mit Offline-Tests geprüft.
Was John in der Praxis tut, für Menschen beschrieben: [`ANWENDUNGSFAELLE.md`](ANWENDUNGSFAELLE.md).
Entscheidungen und offene Punkte stehen in [`AGENTS.md`](AGENTS.md), Änderungen in
[`CHANGELOG.md`](CHANGELOG.md).

**Kein Medizinprodukt.** Die MFA prüft jeden Entwurf und jedes Angebot, bevor es hinausgeht.

## Voraussetzungen

- Der Mailarbeitsplatz `nopaper-mail` in der Fassung, deren Prüfsummen in `quelle/original.sha256`
  stehen. Er ist **nicht** Teil dieses Repositorys.
- Ein Nextcloud-Kalender mit Rastereinträgen, deren Titel frei bedeutet (z. B. `Termin:`), und ein
  Nextcloud-Benutzer mit Schreibrecht darauf.
- Ollama mit dem Modell aus der Konfiguration.
- Für den Versand als PDF/A (J130): Ghostscript und LibreOffice. Unter Ubuntu sperrt das AppArmor-Profil `gs`
  Ghostscript aus `/dev/shm` aus; siehe „Versand: Ghostscript und AppArmor“ unten.
- Für den QR-Code auf dem Abholschein (J131): `python3-segno` (`apt install python3-segno`).
- Für den Versand als verschlüsselte PDF (versand V17): `qpdf` (`apt install qpdf`); ohne qpdf stellt „Versenden“
  nichts bereit.

## Installieren und aktualisieren

Installiert wird immer aus einem git-Arbeitsstand von `main` (J40), nie aus einem weitergegebenen
Skript und nie aus einem Branch. Änderungen kommen erst über einen zusammengeführten PR nach `main`.

Alles läuft als root, weil der Klon unter `/root/johm` liegt. Deshalb zuerst `sudo -i`.

Einmalig auf dem Server des Mailarbeitsplatzes:

```
sudo -i
git clone https://github.com/QCG5OLF5ZU9L2W/nopaper /root/johm
```

Jede Installation und jedes Update:

```
sudo -i
cd /root/johm && git switch main && git pull --ff-only
git log -1 --oneline                         # dieser Stand wird installiert
bash johm/werkzeuge/installer-bauen.sh
bash johm/johm-kalender-install.sh --check   # prüft Konfiguration und Kalender, ändert nichts am Dienst
bash johm/johm-kalender-install.sh           # installiert und schaltet um
exit
```

Abschalten (als root): `bash johm/johm-kalender-install.sh --rollback`. Eine ältere Fassung: nach
`git switch --detach <commit>` dieselben Schritte, danach `git switch main`.

Im Klon wird auf dem Server nichts geändert; `git pull --ff-only` bricht sonst ab. Das gebaute
`johm-kalender-install.sh` ist nicht versioniert.

Beim ersten Lauf legt das Skript `/etc/nopaper-mail/kalender.json` aus der Beispielkonfiguration an.
Sie muss vor dem zweiten Lauf ausgefüllt werden.

## Einstellungen im Browser

Unter `/johm/admin` stellen alle, die ein Postfach mit Kalender bearbeiten dürfen (und Administratoren von Open WebUI), Kalender, Raster, Terminarten, Behandler,
Fristen, freie Tage und Empfänger fürs Weiterleiten ein. „Kalender aus Nextcloud lesen“ zeigt alle
Kalender des Kontos mit den gefundenen Rastern; „Prüfen“ testet gegen Nextcloud, „Speichern“ prüft
und übernimmt sofort. Gespeichert wird im Zustandsordner des Mailarbeitsplatzes als `johm-einstellungen.json` (meist `/var/lib/nopaper-mail/`); diese Werte
gehen der Datei unten vor. Was nur in der Datei steht, zeigt die Seite unter „Nur auf dem Server“.

## Konfiguration

`/etc/nopaper-mail/kalender.json`, Vorlage: [`quelle/calendar.example.json`](quelle/calendar.example.json).

| Schlüssel | Bedeutung |
|---|---|
| `mode` | `preview` zeigt Vorschläge, reserviert und sendet nichts mit Terminen. `live` reserviert beim Senden und wertet Antworten aus. |
| `hosts` | Hostnamen, unter denen der Mailarbeitsplatz im Browser erreichbar ist. |
| `fax_address` | Adresse eines Faxgateways, an die nie geantwortet wird. Leer, wenn es keines gibt. |
| `freed_color` | Optional: Farbe eines Platzes, der nach einer Absage per Mail frei wurde, bis er wieder belegt ist (J45). Standard `lightskyblue`, leer = keine. |
| `late_color` | Optional: Farbe eines Termins, zu dem eine Verspätung per Mail gemeldet wurde, bis zum Folgetag (J63). Ohne Eintrag `orange`, leer = keine. |
| `pregnancy_from`, `pregnancy_to` | Optional: Zeitfenster für den ersten Termin in der Schwangerschaft, als Woche+Tag ab dem ersten Tag der letzten Periode; Vorgabe `6+1` und `8+0` (J69). Gilt nur, wenn eine Terminart in `appointment_types` `"pregnancy": true` hat; ohne sie schlägt John nichts von sich aus vor und sucht nur auf Anweisung der MFA, ebenfalls nie vor der frühesten Woche. |
| `medical_reply` | Optional: der Satz im Entwurf, wenn die Mail eine medizinische Frage stellt; John beantwortet sie nie. Leer = „Ihre Fragen besprechen wir gern mit Ihnen persönlich, beim Rückruf oder beim Termin.“ (J69). |
| `pregnancy_info_url`, `pregnancy_info_text` | Optional: Link für Schwangere mit Fragen zu Verhalten, Ernährung oder Sport, und der Satz dazu mit `{link}` (J70). Leer = kein Link, dann gilt `medical_reply`. |
| `calendar_copy` | Kalenderkopie im Arbeitsspeicher (J78, J82): beim Dienststart und nachts ab 3 Uhr geladen, im Hintergrund aktuell gehalten; `an` (Vorgabe; Suche aus der Kopie), `probe` (Nextcloud zählt zusätzlich, Abweichungen ins Protokoll; langsam), `aus`. |
| `background_minutes` | Hintergrundprüfung alle n Minuten, 1–15, Vorgabe 2 (J78). |
| `rules_path` | Regelwerk der Praxis (J89): Ordner des Nextcloud-Kollektivs in den Dateien des Kontos, Vorgabe `.Kollektive/Praxis/Praxis-Regelwerk`, leer = aus. |
| `day_blocks` | Sperrwörter für ganztägige Einträge (J94): ein ganztägiger Eintrag sperrt die Plätze seines Kalenders nur, wenn er eines davon enthält (Wortanfang, Groß/klein egal). Ohne Eintrag sperrt kein ganztägiger Eintrag. Vorschläge: urlaub, geschlossen, praxis zu, betriebsferien, fortbildung, kongress, krank, abwesend, nichts eintragen, keine termine, keine sprechstunde, feiertag, brückentag. |
| `chat_thinking` | Denkmodus im Chatfeld (J98): `true` (Vorgabe) oder `false`. Mit Denkmodus versteht John unklare Anweisungen besser, antwortet aber langsamer. Die Arbeit im Hintergrund denkt nie. |
| `double_extras` | Optional: Wörter für Zusätze, die einen Doppeltermin brauchen, z. B. `["Brustultraschall"]` (J64). Leer = John schlägt von sich aus keinen vor; die MFA kann ihn trotzdem wählen. |
| `privacy_url` | Optional: Adresse der Datenschutzhinweise der Praxis (https). Erscheint unter dem KI-Hinweis jeder Mail, die John selbst schreibt (J56). |
| `visitplan_types` | Optional: Terminart von johm → Kürzel in VisitPlan für die Nachrückliste (J48), z. B. `{"vorsorge": "KV"}`. Ohne Eintrag nimmt John das Kürzel, das als freies Raster der Terminart eingetragen ist. Das Konto braucht in Nextcloud Bearbeitungsrecht auf die Nachrücklisten der Behandler. |
| `fachgebiet` | Optional: Fachgebiet der Praxis, z. B. „Gynäkologie und Geburtshilfe“. Hilft der Lesehilfe, Dringlichkeit einzuordnen (J42). |
| `calendar_home`, `username`, `password_file` | Zugang zum Nextcloud-Kalender. |
| `calendars` | Kalender mit Pfad und Kürzel. `blocks_only` für einen Kalender, der nur Sperrhinweise enthält. |
| `free_titles` | Titel der Rastereinträge, die als frei gelten. |
| `doctors` | Je Ärztin oder Arzt: `name`, `rasters` (deren Rastertitel), `calendars` (Kürzel, falls kein Raster zugeordnet ist). |
| `appointment_types` | Terminarten mit `label` und `free_titles`. Optional `urgent: true` für die Akut-Terminart und `hold_hours` für eine kürzere Bestätigungsfrist. |
| `hold_hours` | Bestätigungsfrist in Stunden. Plätze, die früher beginnen, werden nicht angeboten. |
| `default_days`, `max_days_mfa` | Suchzeitraum und seine Obergrenze. Ein Wunschzeitraum nach der Obergrenze wird nicht durchsucht; John sagt das ausdrücklich (J61). Für Anfragen ein halbes Jahr im Voraus mindestens 200 Tage. |
| `global_blocks` | Muster für Sperrhinweise in Titel oder Beschreibung. |
| `extra_holidays` | Zusätzliche freie Tage, `JJJJ-MM-TT` oder jährlich `MM-TT`. |
| `request_pattern` | Stichwörter als zweites Netz der Erkennung. |
| `reply_folders` | Ordner, in denen Antworten auf Angebote gesucht werden. |
| `forward_recipients` | Optional: Empfänger, die beim Weiterleiten als Knöpfe erscheinen, je `name` und `address`. Andere Adressen können trotzdem eingegeben werden. |
| `model`, `model_api` | Optional: Modellname und Adresse von Ollama. |

Die Lesemerkmale (Schwangerschaft, Dringlichkeit usw.) stehen in `/etc/nopaper-mail/lesehilfe.json`
und können von der Praxis angepasst werden. Das Merkmal `pregnancy` muss bleiben.

## Versand: Ghostscript und AppArmor

Der Versand wandelt jedes Dokument mit Ghostscript in PDF/A, nur im Arbeitsspeicher (`/dev/shm/johm-archiv-*`,
J130 (28)). Das AppArmor-Profil `/etc/apparmor.d/gs` von Ubuntu verbietet Ghostscript dort das Anlegen von Dateien;
im Kernelprotokoll steht dann `apparmor="DENIED" operation="mknod" profile="gs" name="/dev/shm/…"`, im Journal von
johm `Versand: pdfa 0 · … · GS_1`. Erlaubt wird nur der RAM-Ordner von johm, über die Zusatzdatei, die das Profil
einbindet (`include if exists <local/gs>`) und die Updates von Ubuntu nicht überschreiben (J130 (31)).

Ab 0.10.117 setzt der Installer diesen Block selbst und lädt das Profil neu; `--rollback` nimmt ihn wieder
heraus. Ein schon von Hand gesetzter Block mit denselben Markierungen wird erkannt und bleibt unverändert.

Von Hand, als root, ein Befehl nach dem anderen:

```
printf '# johm J130 (31) – Anfang\nowner /dev/shm/johm-archiv-*/ r,\nowner /dev/shm/johm-archiv-*/** rwk,\n# johm J130 (31) – Ende\n' >> /etc/apparmor.d/local/gs
apparmor_parser -r /etc/apparmor.d/gs
```

Prüfen mit einer leeren Testseite (gibt `PDF/A: True` aus):

```
cd / && PYTHONPATH=/root/johm/johm/quelle:/usr/local/lib/nopaper-mail python3 -B -c 'import io,versand; from PIL import Image; b=io.BytesIO(); Image.new("RGB",(200,200),"white").save(b,"PDF"); print("PDF/A:", bool(versand.pdfa(b.getvalue())))'
```

Verweigerungen von AppArmor zeigt `journalctl -k --since "10 min ago" | grep -i apparmor | grep gs`. Zurücknehmen: den
Block zwischen den beiden Markierungen aus `/etc/apparmor.d/local/gs` löschen und das Profil neu laden.

## Bedienung in Kürze

- Mail öffnen: Übersetzung, Merkmale und passende Termine erscheinen.
- Plätze anklicken: Sie stehen im Entwurf. „Jetzt senden“ reserviert sie im Kalender.
- Im Chat: „suche Termine bei Dr. … nächste Woche vormittags“ sucht nach Vorgabe der MFA.
- Absage: im Nextcloud-Kalender „Absage“ in den Titel des Termins schreiben.
- Absage per Mail: Einen sicher gefundenen Termin gibt John selbst frei, schon beim Eingang der Mail (J41). Sonst zeigt
  John den Termin mit einem Knopf „Freigeben“.

## Tests

```
python3 johm/tests/test_johm.py
```

Die Tests laufen ohne Netz und verwenden nur erfundene Daten. Eine Seite mit 37 Testmails für die
Erprobung am echten System baut `python3 johm/werkzeuge/testmails-bauen.py`.

## Lizenz

GNU AGPL, Version 3 oder später, wie das übrige Repository.

### Fremder Code

`quelle/zeitleiste.js` (Zeitleiste mit Schieberegler auf der Archiv-Seite, J138) ist übertragen und angepasst aus
**Nextcloud Memories**, Datei `src/components/ScrollerManager.vue` (https://github.com/pulsejet/memories, Stand
`6d8da89` vom 2026-12-08), Copyright Varun Patil und Mitwirkende. Memories steht unter der GNU AGPL Version 3; diese
eine Datei deshalb nur unter `AGPL-3.0-only`, nicht „oder später“. Herkunft und Änderungen stehen im Kopf der Datei.
