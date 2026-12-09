# Änderungen – Versanddienst

Neueste Fassung zuerst. Die Nummern V1–V10 und die Nachträge verweisen auf `AGENTS.md`.

## 0.3.0 (2026-12-08)

- **Tägliche Aktualisierung (V16):** Der Installer richtet `unattended-upgrades` ein (Ubuntu-Pakete aus `-security`
  und `-updates` täglich, Neustart um 03:30 nur wenn nötig, `NEUSTART_UM`), dazu `versanddienst-pruefen` mit
  täglichem Zeitgeber: meldet eine neuere Gokapi-Fassung im Protokoll und bei der Anmeldung per SSH, lädt nichts.
  `AKTUALISIEREN=0` schaltet ab und entfernt die eigenen Dateien. Paket `unattended-upgrades` wird mit installiert.
- Tests: Dateien für apt, Vergleich der Fassungen (neuer, gleich, älter, 2.2.10 > 2.2.4, ohne Netz, unsinnige Antwort),
  Hinweis verschwindet nach dem Einspielen, Zeitgeber, Anmeldehinweis, Lauf mit und ohne V16, falsche Uhrzeit.

## Entschieden, nicht gebaut

- **V17 gebaut in johm 0.10.129 (2026-12-09):** verschlüsselte PDF mit Wasserzeichen und Prüfsummen je Seite, Teile zu 50 MB; am Versanddienst nichts geändert.
- **SHA-256 des Originals auf jeder Seite (V17d, 2026-12-09):** klein in der Fußzeile, vollständig; johm vermerkt die Prüfsummen der Originale je Vorgang.
- **V17 entschieden (2026-12-09):** Passwort der PDF je Sendung per SMS, nur PDF (Originale nur auf ausdrücklichen
  Wunsch, anderer Weg), Teile zu höchstens 50 MB mit Nummer („Teil i von n“), dieselbe Vorgangsnummer.
- **Eine verschlüsselte PDF statt ZIP (V17, 2026-12-09):** alle Dokumente in einer PDF (öffnet auf jedem Gerät
  direkt), AES-256 mit Passwort, kein PDF/A; diagonales, ganz leichtes Wasserzeichen mit Praxis, Datum, Person und
  Vorgangsnummer; johm vermerkt die SHA-256 der Ausgabe. Offen: Passwort (Vorschlag Dokumenten-Passwort je Person bei der
  TOTP-Einrichtung), Originale, Größengrenze.
- **Tägliche Aktualisierung der VM (V16, 2026-12-08):** Ubuntu-Pakete täglich über `unattended-upgrades`, Neustart
  um 03:30 nur wenn nötig; neue Gokapi-Fassungen werden nur gemeldet (Protokoll und Anmeldung per SSH), nicht eingespielt.

## 0.2.1 (2026-12-08)

- **Layout wie im Mockup** (Befund auf der VM: „das mockup hatte ein anderes layout“): Gokapi setzt über die Karte einen
  Kopf mit dem Seitentitel (`header.mb-auto`), macht die Karte 18rem schmal (`style="width: 18rem"`) und trennt das
  Formular mit `<br>`. Jetzt auf den öffentlichen Seiten:
  - kein Kopf, Karte mittig zwischen oberem Rand und Fußzeile, 460 px breit, linksbündig;
  - auf der Passwortseite Einleitung, Label „Code“ über dem Feld, breiter Knopf und Hinweis unter dem Formular.
  Geprüft im Browser mit den Original-Vorlagen, Bootstrap und `gokapi.min.css` von Gokapi 2.2.4.
- **Seitentitel** (Befund: „der titel wurde auch nicht übernommen“): `PublicName` in `config.json` (Titel im
  Browser-Tab, Vorschau in Messengern) wird bei jedem Lauf auf den Namen aus der Fußzeile gesetzt; vorher stand dort nur
  der Name vom ersten Lauf. Die übrige Konfiguration bleibt unverändert.

## 0.2.0 (2026-12-08)

- **Aussehen der öffentlichen Seiten (V11–V15):** Der Installer schreibt `custom/custom.css`, `custom/public.js`,
  `custom/version.txt` und legt Lato aus dem Paket `fonts-lato` in `custom/`.
  - Fußzeile: Name der Praxis als Link auf die Website, „Impressum und Datenschutz“, klein „mit Gokapi“.
  - Hintergrund: Verlauf von allen Seiten zur Mitte aus der Farbe der Praxis. Knopf-, Schrift- und Randfarben werden
    aus ihr abgeleitet, mit Kontrast mindestens 4,5 : 1 (Test).
  - Schrift Lato vom Versanddienst selbst, keine Anfrage an Google Fonts.
  - Passwortseite, Download- und Fehlerseite auf Deutsch („Ihre Dokumente“, „Code eingeben“, „Weiter“ …).
  - Neues Aussehen nur auf den öffentlichen Seiten; die Verwaltung bleibt, wie sie ist.
- Neue Abfragen beim ersten Lauf mit 0.2.0 (auch bei einer bestehenden Installation): `FUSS_NAME`, `FUSS_URL`,
  `IMPRESSUM_URL`, `FARBE`; gemerkt in `/var/lib/versanddienst/aussehen.json`, `AUSSEHEN_NEU=1` fragt neu.
  Optional `FAVICON_DATEI` (PNG 512 × 512, V14).
- Eine `custom.css` oder `public.js`, die nicht vom Installer stammt, bleibt als `….vorher-<Zeit>` erhalten.
- Tests: 32 (Aussehen, Kontrast, Favicon, Fußzeile und Texte im Browser auf einer Seite wie die Passwortseite von
  Gokapi 2.2.4).

## 0.1.2 (2026-12-08)

- **Dienst startete nicht:** `ProcSubset=pid` blendete `/proc/stat` und `/proc/meminfo` aus; Gokapi 2.2.4 liest dort
  CPU- und Speicherauslastung und stürzt ohne sie ab (`index out of range` in `serverstats.GetCpuUsage`). Die
  Einstellung entfällt, `ProtectProc=invisible` bleibt. Gefunden beim ersten echten Lauf; Konfiguration und Konto waren
  da schon angelegt.

## 0.1.1 (2026-12-08)

- **Name der Release-Datei** berichtigt: `gokapi-<Fassung>_linux-<Architektur>.zip` (z. B.
  `gokapi-2.2.4_linux-amd64.zip`) statt `gokapi-linux_<Architektur>.zip`. Beim ersten echten Lauf fand der Installer
  deshalb keine Prüfsumme und brach ab, bevor er etwas installierte. GitHub nennt für alle Dateien von 2.2.4 eine
  SHA-256.
- Das Programm im Archiv wird am Inhalt (ELF) erkannt, nicht am Namen; auch in einem Unterordner.
- Tests: 25.

## 0.1.0 (2026-12-08)

- **Installer für Ubuntu 26.04 LTS** (`install.sh`): Gokapi 2.2.4 von GitHub mit Prüfung der SHA-256, eigener
  Systembenutzer, Daten unter `/var/lib/versanddienst`, `config.json` vom Installer (der Einrichtungs-Assistent ohne
  Anmeldung wird nie gestartet), Administratorkonto über `--deployment-password` mit verdeckt abgefragtem Passwort,
  Dienst `versanddienst.service` mit Härtung und Netzsperre (nur `localhost` und die OPNsense), ufw. Ein zweiter Lauf
  aktualisiert nur Programm und Dienst.
- **Betrieb** (`BETRIEB.md`): Pfadregeln für Caddy auf der OPNsense (öffentlich nur die Abholseite, `/api/*` nur von
  `llm`), Verwaltung über SSH-Tunnel, Aussehen über `custom/`, bewusste Grenzen.
- Tests: `python3 versand/tests/test_install.py` (24, offline). Nicht auf einer echten VM gelaufen.
