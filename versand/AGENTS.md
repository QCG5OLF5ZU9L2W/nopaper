# AGENTS.md – Versanddienst

Diese Datei hält fest, **was** der Versanddienst ist und **welche Entscheidungen gefallen sind**. Es gelten die
Regeln aus der `AGENTS.md` im Wurzelverzeichnis, vor allem „Erst dokumentieren, dann bauen“, Abschnitt 2
(Rahmenbedingungen) und Abschnitt 9 (Sicherheit und Datenschutz), E87 und E88 (Spiegel der Stammdaten) sowie
`archiv/AGENTS.md` A17 (keine Formate ändern, keine Daten verändern).

Stand: 2026-12-08. **Entschieden, nichts gebaut.** Entstanden aus johm J126 Punkt 3 („Die Pat. bekommen einen Link zu
einem Webdienst, der die Daten für N-Tage zur Verfügung stellt“) und J127 (13) (Auswahl zum Versand).

## 1. Ziel

Ein kleiner Webdienst, über den eine Patientin Dokumente aus dem Praxisarchiv abholt, die die MFA in johm ausgewählt
und angesehen hat. Die Patientin bekommt einen Link per Mail und einen Code per SMS. Kein Dokument geht als Anhang einer
Mail hinaus. Der Dienst hält ein Paket höchstens N Tage, gibt es **genau einmal** heraus und löscht es danach.

Der Dienst ist herstellerneutral: Er kennt weder das Praxisarchiv noch den Spiegel noch die Praxissoftware. Er bekommt
fertige Dateien von johm und gibt sie unverändert heraus.

## 2. Entscheidungen

| # | Entscheidung |
|---|---|
| V1 | **Eigene kleine VM in der DMZ** (Entscheidung des Verantwortlichen, zugleich DSB, vom 2026-12-08: „Eigene kleine VM/DMZ“). Der Versanddienst ist der einzige Teil, der aus dem Internet erreichbar ist. `llm`, der Spiegel, der Archiv-Dienst und das Praxisnetz sind es nicht. Verworfen: Betrieb auf `llm` hinter Caddy (dann wäre `llm` von außen erreichbar) und Freigabelinks der Nextcloud. |
| V2 | **Nur Schieben, nie Holen:** johm auf `llm` liefert ein Paket an den Versanddienst (HTTPS, eigener Bearer-Token je Nutzer wie `archiv/AGENTS.md` A15). Der Versanddienst baut **nie** eine Verbindung ins Praxisnetz auf. Firewall: aus dem Internet nur Port 443 auf die Abholseite; aus dem Praxisnetz nur `llm` auf die Schnittstelle zum Einliefern; von der VM ins Praxisnetz nichts. Jeder weitere einliefernde Nutzer ist eine Entscheidung des DSB (wie A3). |
| V3 | **Zugang: Link und SMS-Code, optional zusätzlich ein TOTP** (Entscheidung vom 2026-12-08: „2. + optional einen totp den wir den patienten in der praxis geben“). (1) Der Link enthält eine zufällige Kennung (mindestens 256 Bit) und sonst nichts – keinen Namen, kein Datum, keine `patid_ext`. (2) Zum Öffnen braucht die Patientin zusätzlich einen **Code, der per SMS** an ihre Mobilnummer geht. (3) **Optional TOTP:** Hat die Patientin in der Praxis einen TOTP (QR-Code für eine Authenticator-App) bekommen, wird zusätzlich ein gültiger TOTP-Wert verlangt. |
| V4 | **Frist N ist einstellbar** (Entscheidung vom 2026-12-08: „konfigurierbar“). Vorgabe in der Konfiguration des Versanddienstes, Obergrenze dort ebenfalls einstellbar; die MFA kann je Paket kürzer, nicht länger wählen. Nach Ablauf wird das Paket gelöscht (V7). |
| V5 | **Einmalabruf** (Entscheidung vom 2026-12-08: „Nach 1. Abruf löschen“). Ein Paket wird genau einmal herausgegeben und unmittelbar danach gelöscht (V7). Weil ein Paket mehrere Dokumente enthalten kann, ist **ein Abruf das ganze Paket** in einem Download. |
| V6 | **Höchstzahl an Fehlversuchen** (Entscheidung vom 2026-12-08). Falsche Codes (SMS oder TOTP) werden je Paket gezählt. Ist die einstellbare Höchstzahl erreicht, wird das Paket **gesperrt und gelöscht** (V7); die Patientin sieht nur „Dieser Link ist nicht mehr gültig. Bitte wenden Sie sich an die Praxis.“ Die Seite sagt nie, ob ein Link nie bestanden hat, abgelaufen, abgerufen oder gesperrt ist. |
| V7 | **Daten auf dem Webdienst werden gelöscht** (Vorgabe vom 2026-12-08: „die daten auf dem webdienst werden dann auch bitte gelöscht!“). Nach dem Abruf, nach Ablauf der Frist und nach der Sperre werden Dateien, Code-Prüfwerte und TOTP-Geheimnis des Pakets sofort gelöscht – auch nach Fehlern (im `finally`), zusätzlich durch einen Zeitgeber unabhängig von Anfragen und beim Start des Dienstes für alles, was abgelaufen ist. Es bleibt nur die Protokollzeile (V9). Die Daten der VM werden nicht gesichert (kein Backup, keine Snapshots mit Paketen), der Dienst schreibt keine Speicherabbilder und lagert nicht aus (wie E88). |
| V8 | **Dateien unverändert** (wie `archiv/AGENTS.md` A17): Die Dokumente gehen Byte für Byte so hinaus, wie der Archiv-Dienst sie liefert; johm wandelt nichts um. Die Vorschauen aus J127 (12) werden nie versendet. |
| V9 | **Protokoll nur Metadaten:** Ereignis (eingeliefert, Code falsch, abgerufen, abgelaufen, gesperrt, gelöscht), Zeit, Zahl der Dateien, Bytes, Fehlercode und ein gekürzter Hash der Paketkennung. Nie Link, Code, Mobilnummer, Name, Dateiname oder Inhalt. |
| V10 | **Keine Rückmeldung an johm** (am 2026-12-08 nicht gewählt: „Abruf an johm melden“). Folgt auch aus V2: Der Versanddienst meldet nichts ins Praxisnetz. Ob ein Paket abgeholt wurde, steht nur im Protokoll der VM. |

## 3. Ablauf (Entwurf, zu bestätigen)

1. Die MFA wählt in johm auf der Seite „Archiv“ Dokumente zum Versand (J127 (13)) und hat jedes angesehen
   (J126 (8)); johm verlangt dafür eine ausdrückliche Bestätigung.
2. „Versenden“ im Kasten „Auswahl zum Versand“: johm zeigt die Mobilnummern der gewählten Person aus dem Spiegel
   (`telefon`, Typ `mobil`, wie J115); die MFA wählt eine. Ohne Mobilnummer kein Versand über den Link.
3. johm erzeugt Kennung und SMS-Code, packt die Dateien aus dem Arbeitsspeicher der Sitzung (J127 (23)) und liefert das
   Paket an den Versanddienst: Dateien, Frist, Prüfwert des Codes, ggf. TOTP-Geheimnis (V3 (3)). Danach hält johm
   nichts davon fest; Kennung und Code gibt es nur noch im Link bzw. in der SMS.
4. johm sendet die SMS mit dem Code über das vorhandene SMS-Gateway der Praxis und gibt der MFA den Link für die
   Antwortmail (später direkt im Antwortentwurf der Befundanforderung, J127 (7)). Die Mail sendet die MFA.
5. Die Patientin öffnet den Link, gibt den Code (und ggf. den TOTP-Wert) ein und lädt das Paket herunter. Danach ist
   es gelöscht (V5, V7).

## 4. Offen

1. **SMS:** Wer sendet und wann – Vorschlag: johm beim Einliefern über das Gateway der Praxis (hält V2 ein; der
   Versanddienst kennt die Nummer nie). Gültigkeit des Codes = Frist des Pakets. Länge des Codes (Vorschlag 8 Ziffern).
2. **TOTP im Spiegel** (Vorschlag des Verantwortlichen vom 2026-12-08: „das TOTP halten wir im spiegel?!“; zu
   bestätigen). Folgen: (a) eigene Tabelle (`patid_ext`, Geheimnis, angelegt, widerrufen), die die tägliche Befüllung
   aus dem AIS nicht anfasst; (b) erstmals ein **schreibender** Benutzer am Spiegel (Ausgabe und Widerruf in der Praxis,
   etwa über johm) – Abweichung von E87 Punkt 4 und damit Entscheidung des DSB (E87 Punkt 7); (c) das Geheimnis
   verschlüsselt ablegen, Schlüssel nur beim ausgebenden bzw. einliefernden Dienst, und nur diesem Benutzer die
   Tabelle freigeben – die übrigen Leser (johp, johv) sehen sie nicht; (d) mit jedem Paket geht das Geheimnis für
   dessen Frist auf die VM (V3 (3)) und wird mit dem Paket gelöscht (V7). Weiter offen: wie die Praxis den TOTP ausgibt
   (QR-Code am Empfang) und widerruft; ob TOTP für Personen ohne Mobilnummer den SMS-Code **ersetzen** darf.
3. **Abgebrochener Download:** Vorschlag: Gelöscht wird erst, wenn die Antwort vollständig gesendet ist; ein Abbruch
   verbraucht den Abruf nicht. Alternative: jeder begonnene Download zählt.
4. **Form des Pakets:** Vorschlag ZIP ohne Kompression, darin die Originaldateien unter `JJJJ-MM-TT Art.<endung>`
   (Datum der Ablage, Art wie im Archiv); bei einem einzigen Dokument die Datei selbst.
5. **Verschlüsselung auf der VM:** Vorschlag: Schlüssel je Paket aus der Kennung im Link abgeleitet, die VM speichert
   nur einen Hash der Kennung; ohne Link sind die Dateien auf der Platte nicht lesbar.
6. **Zahlen:** Vorgabe und Obergrenze von N (Vorschlag 7 bzw. 30 Tage), Höchstzahl der Fehlversuche (Vorschlag 5 je
   Paket), Grenze je Paket (Größe, Zahl der Dateien), Bremse je Absender-IP (nur im Arbeitsspeicher).
7. **Betrieb:** Wirt der VM, Name und Zertifikat (Let's Encrypt wie beim RDS), Betriebssystem, Härtung, Updates.
8. **Code:** öffentlich in diesem Repository (herstellerneutral) oder im privaten Repository der Praxis.
   **Vorhandene freie Software prüfen, bevor selbst gebaut wird** (Frage des Verantwortlichen vom 2026-12-08). Nahe dran
   sind Nachfolger von Firefox Send (`timvisee/send` und Abkömmlinge: Verschlüsselung im Browser, Schlüssel im
   Link-Fragment, Ablauf nach Zeit und Zahl der Downloads, optionales Passwort) und **Gokapi** (AGPL-3.0, Hochladen nur
   für angemeldete Nutzer bzw. per REST-API, Ablauf nach Tagen oder Downloads, optional Ende-zu-Ende-Verschlüsselung).
   Abgedeckt wären V4, V5, V7 und V8 und – mit dem SMS-Code als Passwort – V3 (2). **Keines bietet TOTP** (V3 (3));
   Sperre nach Fehlversuchen (V6) und Protokoll ohne Inhalte (V9) sind beim Bau am Code zu prüfen. Entscheidung: fertige
   Software (ggf. mit kleiner Ergänzung für TOTP) oder eigener kleiner Dienst.
9. **Texte:** Abholseite (Praxisname, Hinweis auf die Einmaligkeit, keine medizinischen Angaben), SMS-Text, Absatz der
   Antwortmail als Vorlage nach J114.
10. **johm-Seite** (Knopf „Versenden“, Bestätigung, Wahl der Nummer, Anzeige des Links) bekommt beim Bau eine eigene
    Nummer in `johm/AGENTS.md`.

## 5. Nachtrag 2026-12-08, 08:20 – Gokapi gegen V1–V10 geprüft

Auftrag des Verantwortlichen: „prüfe das mal durch ob sich die anforderungen mit unseren decken oder was wir anpassen
müssen.“ Geprüft am Quelltext von Gokapi (`Forceu/Gokapi`, Stand `main` vom 2026-11-29, Fassung 2.2.5-dev, AGPL-3.0),
nicht an einer laufenden Instanz. **Nichts entschieden.**

| # | Gokapi | Anpassung |
|---|---|---|
| V2 | REST-API (`POST /api/files/add`, Header `apikey`), Schlüssel mit einzelnen Rechten, z. B. nur Hochladen. API, Anmeldung und Verwaltung laufen auf derselben Adresse wie die Abholseite. | Vorgeschalteter Proxy auf der VM: aus dem Internet nur Abholseite (`/d`, `/downloadFile`, `/error`, statische Dateien); `/api/` nur von `llm`; Anmeldung und Verwaltung nur aus dem Praxisnetz oder gar nicht. |
| V3 (2) | Passwort je Datei, Argon2id-Hash. Als SMS-Code nutzbar. | keine |
| V3 (3) | **Kein TOTP.** | Ergänzung im Code von Gokapi (zweites Feld auf der Passwortseite, Geheimnis je Datei) oder eigener Dienst. |
| V4 | Frist je Datei in ganzen Tagen (`expiryDays`). | keine |
| V5 | Höchstzahl der Downloads je Datei (`allowedDownloads` = 1). Gezählt wird **vor** dem Senden: ein abgebrochener Download verbraucht den Abruf (beantwortet Abschnitt 4 Punkt 3 im Sinne von „jeder begonnene Download zählt“). Ein Paket = eine Datei; johm liefert eine ZIP-Datei. | Abbruch-Verhalten bestätigen oder ändern. |
| V6 | **Keine Sperre je Link.** Nur eine Bremse je IP-Adresse (nach rund zehn schnellen Versuchen etwa ein Versuch alle zwei Sekunden), danach geht es weiter. | Ergänzung: Fehlversuche je Datei zählen, bei der Höchstzahl Datei löschen. |
| V7 | Abgelaufene und abgerufene Dateien löscht ein Aufräumlauf **einmal pro Stunde** (beim Start und dann stündlich); nach dem einzigen Download liegt die Datei also bis zu einer Stunde weiter auf der Platte. Gleiche Inhalte werden nur einmal gespeichert und erst gelöscht, wenn kein Eintrag mehr darauf zeigt. | Ergänzung: nach vollständigem Download und bei Sperre sofort löschen. |
| V8 | Dateien unverändert; Bilder ohne Passwort bekämen einen „Hotlink“ – bei Passwortschutz nie. | keine |
| V9 | Protokoll je Download: **Dateiname**, Kennung, Browserkennung, IP nur mit `SaveIp`. Die Abholseite zeigt **Name und Größe schon vor dem Passwort**. | Neutraler Dateiname (z. B. `Dokumente.zip`), `SaveIp` aus; Kennung im Protokoll hinnehmen oder ändern. |
| V10 | Rückmeldung nur innerhalb von Gokapi. | keine |
| Verschlüsselung | Stufen: keine; Schlüssel auf derselben Platte (nutzlos gegen Plattenzugriff); Passwort bei jedem Start; Ende-zu-Ende mit Schlüssel im Link-Fragment (`#…`, entspricht Abschnitt 4 Punkt 5). Ende-zu-Ende braucht Verschlüsselung beim Hochladen (Browser oder Kommandozeilenwerkzeug von Gokapi), nicht über ein einfaches `files/add`. | johm müsste das Format von Gokapi nachbauen oder dessen Kommandozeilenwerkzeug auf `llm` aufrufen. |
| Netz | Im Betrieb mit lokaler Platte keine Aufrufe nach außen gefunden (kein Update-Abruf). | keine |

**Ergebnis:** Gokapi deckt V2, V3 (2), V4, V5, V8 und V10 ab. Für V3 (3) TOTP, V6 Sperre je Link und V7 sofortiges
Löschen sind Änderungen am Go-Code nötig (eigener Zweig, bei jedem Update nachzuziehen, oder Beitrag an das Projekt);
V9 und der Zugang zur API lassen sich ohne Code über Einstellungen, Dateinamen und Proxy lösen. Alternative bleibt ein
eigener kleiner Dienst, der genau V1–V10 umsetzt.

**Nachtrag 2026-12-08, 08:15** (Verantwortlicher zu den nötigen Änderungen an Gokapi: „wesentlich wäre nur totp.“):
(a) Als Änderung am Code von Gokapi – und als möglicher Beitrag an das Projekt – gilt nur **TOTP** (V3 (3)): neuer
optionaler Parameter beim Hochladen über die API (Geheimnis je Datei), zweites Feld auf der Passwortseite, Prüfung
serverseitig, Test und Doku nach `CONTRIBUTING.md` des Projekts. Vor dem Bau eine Anfrage an den Betreuer
(GitHub-Discussion oder Draft-PR), ob er das übernehmen würde. (b) **V6 und V7 ohne Änderung am Code – Vorschlag, zu
bestätigen:** ein kleines Skript auf der VM, das jede Minute über die API (eigener Schlüssel nur mit Lesen und Löschen,
nur von `localhost`) Dateien mit verbrauchtem Download löscht (das Löschen über die API stößt den Aufräumlauf sofort
an) und fehlgeschlagene Passworteingaben je Kennung am Protokoll des Proxys zählt (falsches Passwort = Antwort 200 auf
`POST /d`, richtiges = Weiterleitung) und die Datei bei der Höchstzahl löscht. Alternativ V6 und V7 lockern: Bremse je
IP-Adresse plus 8-stelliger Code und TOTP genügen, Löschen spätestens nach einer Stunde.

**Nachtrag 2026-12-08, 08:17 – Gokapi wird genommen** (Entscheidung des Verantwortlichen: „dann würde ich gokapi nehmen, weil wir praktisch fertig sind. TOTP ist derzeit ja noch nicht fertig.“; **entschieden, nicht eingerichtet**; beantwortet Abschnitt 4 Punkt 8). (a) Der Versanddienst ist eine unveränderte Gokapi-Instanz auf der VM in der DMZ, betrieben nach Abschnitt 5 (Proxy, `SaveIp` aus, neutraler Dateiname, Schlüssel für johm nur zum Hochladen). (b) TOTP (V3 (3)) kommt später als Beitrag an Gokapi (Nachtrag 08:15 (a)); bis dahin Link plus SMS-Code als Passwort. (c) Weiter offen: V6/V7 über das Skript auf der VM oder gelockert (Nachtrag 08:15 (b)); Verschlüsselungsstufe; die Folgen für die TOTP-Ablage im Spiegel (Abschnitt 4 Punkt 2) erst, wenn TOTP kommt. (d) **Aussehen:** ohne Änderung am Code anpassbar über den Ordner `custom/` (`custom.css` für Farben, Schrift und Logo, `public.js` für die öffentlichen Seiten, `favicon.png`), den „Public Name“ im Seitentitel und eine Weiterleitung der Startseite auf die Website der Praxis. Gokapi hat keine Übersetzung; die englischen Texte der Abholseite („Password required“, „Continue“, „Incorrect password!“) werden über `public.js` ins Deutsche gesetzt oder bleiben – eine Änderung der Vorlagen hieße wieder ein eigener Zweig.

**Nachtrag 2026-12-08, 08:30 – Installer für Ubuntu 26.04 LTS** (Antworten des Verantwortlichen: Betrieb „Binary +
systemd“, Proxy „caddy via OPNsense, die macht alles schon“, V6/V7 „Lockern“, Freigabe „Ja, bau“; **entschieden**).
(a) **V6 und V7 gelockert:** Gegen Raten gilt die Bremse je IP-Adresse von Gokapi plus ein Code von mindestens
8 Zeichen; abgerufene und abgelaufene Pakete löscht Gokapi spätestens nach einer Stunde. Kein Skript auf der VM.
(b) **TLS, Zertifikat und Pfadregeln macht Caddy auf der OPNsense.** Der Installer richtet keinen Proxy ein. Aus dem
Internet nur die Abholseite (`/d`, `/d/*`, `/dh/*`, `/downloadFile`, `/error*`, `/assets/*`, `/css/*`, `/js/*`,
`/custom/*`, `/favicon*`, `/site.webmanifest`, `/robots.txt`, `/main.wasm`, `/serviceworker/*`, `/`); `/api/*` nur von
`llm`; alles andere (Anmeldung, Verwaltung, `/apidocumentation`) gesperrt. Verwaltung nur über einen SSH-Tunnel auf
`127.0.0.1` der VM. Die Regeln stehen in `versand/BETRIEB.md`. (c) **Auf der VM** nimmt Gokapi Verbindungen nur von der
OPNsense und von `localhost` an – doppelt: Firewall (ufw) und Netzsperre im systemd-Dienst (`IPAddressAllow`). Gokapi
baut selbst keine Verbindung nach außen auf. (d) **Keine offene Ersteinrichtung:** Gokapi öffnet beim ersten Start
ohne Konfiguration einen Einrichtungs-Assistenten **ohne Anmeldung**. Der Installer schreibt deshalb `config.json`
selbst und legt das Administratorkonto mit `--deployment-password` an; das Passwort wird mit `read -s` abgefragt.
(e) **Gokapi 2.2.4** (letzte stabile Fassung), Release-Datei von GitHub, Prüfsumme gegen die von GitHub zur Datei
angegebene SHA-256 oder gegen eine fest vorgegebene; ohne Prüfsumme keine Installation. Hinweis: In 2.2.4 werden
Passwörter der Dateien noch als gesalzenes SHA-1 gespeichert (Argon2id erst ab der nächsten Fassung); bei einem
Diebstahl der Platte sind kurze Codes damit schnell zu raten – die Dateien liegen dort ohnehin unverschlüsselt (f).
(f) **Verschlüsselungsstufe 0** (keine): Die Stufen mit Schlüssel auf derselben Platte schützen nicht, die Stufe mit
Passwort beim Start verträgt keinen unbeaufsichtigten Neustart, Ende-zu-Ende kann johm über die API nicht hochladen.
Schutz der Platte über die Verschlüsselung der VM bzw. ihres Wirts – offen. (g) Einstellungen: `SaveIp` aus,
Dateiname nicht in der URL, Kennung der Links 32 Zeichen (`GOKAPI_LENGTH_ID`), Passwort mindestens 8 Zeichen,
Daten unter `/var/lib/versanddienst`, eigener Systembenutzer, systemd-Härtung wie nopaper, keine Auslagerung, keine
Speicherabbilder. (h) Ein zweiter Lauf aktualisiert nur Programm und Dienst; Konfiguration, Konto und Pakete bleiben.

**Umsetzung Installer 0.1.0** (Freigabe vom 2026-12-08: „Ja, bau“; gebaut nach Nachtrag 08:30 (a)–(h)). `versand/install.sh`
(Bash, Ubuntu 26.04, amd64/arm64), Betrieb und Regeln für Caddy auf der OPNsense in `versand/BETRIEB.md`, Tests
`versand/tests/test_install.py` (24, offline: Erkennung des Systems, Eingaben, `config.json` mit den Feldern von
Gokapi 2.2.4, Umgebung, Dienst samt `systemd-analyze verify`, Herunterladen mit richtiger, falscher und fehlender
Prüfsumme, Ablauf von `main` mit Platzhaltern für Paketverwaltung, systemd und Netz – erster und zweiter Lauf, Passwort
in keiner Datei). Release-Datei `gokapi-linux_<arch>.zip` nach dem Build-Skript von 2.2.4; ob GitHub für diese
Dateien eine SHA-256 angibt, ist nicht geprüft – sonst `GOKAPI_SHA256` setzen. **Nicht auf einer echten VM gelaufen;**
nicht geprüft sind insbesondere die Annahme der selbst geschriebenen `config.json` durch Gokapi, `--deployment-password`
und der Start unter der Härtung (`MemoryDenyWriteExecute`, `SystemCallFilter`).

**Nachtrag 2026-12-08, 10:46 – Passwort, Frist und Anzeige in johm** (Vorgaben des Verantwortlichen; Einzelheiten in
`johm/AGENTS.md` J130; **entschieden, nicht gebaut**). (a) Das Passwort je Paket erzeugt johm selbst: 12 Zeichen,
Zusammensetzung in `/johm/admin` einstellbar. Es ersetzt den 8-stelligen SMS-Code (V3 (2), Abschnitt 4 Punkt 1).
(b) `allowedDownloads` (Vorgabe 1) und `expiryDays` stehen in den Einstellungen von johm und gehen bei jedem Hochladen
mit; Gokapi selbst braucht dafür keine Einstellung. (c) Vorläufig zeigt johm Link und Passwort der MFA an; der Weg per
SMS ist offen. (d) Damit ändern sich Abschnitt 3 Schritt 3 und 4: johm liefert über `POST /api/files/add` (Abschnitt 5)
und verschickt vorerst keine SMS. Abschnitt 4 Punkt 10 ist mit J130 beantwortet.

**Berichtigung 2026-12-08, 10:55 zum Nachtrag 10:46 (a)** (Verantwortlicher: „so nicht, dass ist der SMS-Code derzeit
nur mit einem anderen transportweg.“): Das Passwort ersetzt den SMS-Code nicht, **es ist der SMS-Code** (V3 (2)), mit
12 Zeichen statt der vorgeschlagenen 8 Ziffern (Abschnitt 4 Punkt 1). Vorläufig erreicht er die Patientin über die
Anzeige in johm und die MFA, später per SMS.

**Nachtrag 2026-12-08, 10:59 – Code und Link im Spiegel, Sperre in johm** (Einzelheiten in `johm/AGENTS.md` J130
(8)–(12); **entschieden, nicht gebaut**). Bestätigt: Zeichenarten ohne verwechselbare Zeichen; nur der Link geht per
Mail. Code und Link stehen je Paket für die Dauer der Gültigkeit in einer eigenen Tabelle des Spiegels (mehrere Pakete
je Person gleichzeitig möglich); johm verhindert jede Mail, die einen gültigen Code enthält. Der Versanddienst selbst
ändert sich dadurch nicht; Abschnitt 4 Punkt 2 (TOTP im Spiegel) würde dieselbe Art von Tabelle nutzen.

**Nachtrag 2026-12-08, 11:02** (`johm/AGENTS.md` J130 (13)–(15)): Fristablauf je Paket im Spiegel; abgelaufene Zeilen
werden einmal täglich gelöscht; eine Mail mit gültigem Code sendet johm nur nach Warnung und der Eingabe „JA!“.

**Nachtrag 2026-12-08, 11:06** (`johm/AGENTS.md` J130 (16)): Abgelaufene Zeilen löscht MariaDB selbst einmal täglich
über ein Ereignis; johm bekommt auf die Tabelle nur Einfügen und Lesen.

**Berichtigung 2026-12-08, 11:10 zum Nachtrag 08:30 (b):** Zur Abholseite gehört auch `/index`: `/` leitet auf
`/index` weiter, erst dort geht es zur Website der Praxis (`RedirectUrl`). Ohne `/index` in der Freigabe ergäbe die
Startseite 403. `versand/BETRIEB.md` ist ergänzt.

**Berichtigung 2026-12-08, 11:15 zur Umsetzung 0.1.0 – Installer 0.1.1:** Die Release-Dateien von 2.2.4 heißen
`gokapi-<Fassung>_linux-<Architektur>.zip` (gesehen in der Release-Liste von GitHub, alle mit SHA-256), nicht
`gokapi-linux_<Architektur>.zip`. Der erste echte Lauf brach deshalb ab, bevor er etwas installierte. Das Programm im
Archiv wird jetzt am Inhalt (ELF) erkannt. Tests: 25.

**Nachtrag 2026-12-08, 11:20 – erster echter Lauf, Installer 0.1.2:** Gokapi 2.2.4 nimmt die vom Installer
geschriebene `config.json` an, `--deployment-password` legt das Konto an. Der Dienst stürzte unter der Härtung ab:
`ProcSubset=pid` verbirgt `/proc/stat`, Gokapi liest dort die CPU-Last und prüft das leere Ergebnis nicht. Die
Einstellung entfällt (Abweichung von Nachtrag 08:30 (g) „Härtung wie nopaper“ nur in diesem Punkt). Der fehlende
Schutz gegen ein leeres Ergebnis ist ein Fehler in Gokapi und kann dort gemeldet werden.

**Nachtrag 2026-12-08, 11:29** (`johm/AGENTS.md` J130 (17)–(19)): Der Code steht im Klartext im Spiegel; die MFA kann
Link und Code eines gültigen Pakets erneut anzeigen. Folge: Lesezugriff auf die Tabelle (auch über Sicherungen) bedeutet
bis zum Fristablauf Zugriff auf die Dokumente; Rechte nur für johm, TLS zur Datenbank für diesen Benutzer.

**Nachtrag 2026-12-08, 11:40 zu V2 und Nachtrag 08:30 (b):** `llm` steht bewusst nicht im Netz der VM und kommt bei
der OPNsense von außen an. Die Freigabe von `/api/*` richtet sich deshalb nach der öffentlichen, festen Adresse des
Anschlusses von `llm` (Adresse nur in der Konfiguration der OPNsense, nicht in diesem Repository). Durch die Sperre
kommen damit alle Rechner hinter diesem Anschluss; hochladen kann nur, wer den API-Schlüssel hat.

## Nachtrag 2026-12-08, 13:45 – Fußzeile der Abholseite: Praxis, Impressum und Datenschutz

Vorgabe des Verantwortlichen (Name der Praxis und Adresse hier ersetzt, sie stehen im privaten Repository der Praxis):
„wir müssten gokapi noch optimieren: da muss powerd by <Praxis> hin. zudem braucht es einen Link auf das Impressum und
Datenschutzinformation: <Adresse>“. **Entschieden, nicht gebaut.**

(V11) **Fußzeile:** Auf den öffentlichen Seiten (Abholseite, Passwortseite, Fehlerseite) steht statt „Powered by Gokapi“
der Name der Praxis und ein Link „Impressum und Datenschutz“ auf die Seite der Praxis. Gokapi bleibt unverändert
(Nachtrag 08:17): Die Fußzeile wird über `custom/public.js` ersetzt, das Gokapi auf öffentlichen Seiten lädt; Aussehen
über `custom/custom.css` (BETRIEB.md Abschnitt 4).

(V12) **Werte nur auf der VM:** Name der Praxis und Adresse von Impressum und Datenschutz fragt der Installer ab (wie die
übrigen Werte, Nachtrag 08:30) und schreibt `public.js` daraus; im öffentlichen Repository stehen keine Praxisdaten. Der
Link geht nur auf `https://`-Adressen und öffnet sich ohne Weitergabe der Abholadresse (`rel="noopener noreferrer"`,
`Referrer-Policy` der Seite bleibt). Werte werden als Text gesetzt, nie als HTML.

**Offen (Vorschlag):** ob „Powered by Gokapi“ ganz entfällt oder klein dahinter stehen bleibt („Praxis … · Impressum und
Datenschutz · mit Gokapi“). Vorschlag: stehen lassen – Gokapi steht unter der AGPL-3.0, der Link führt zum Quellcode des
unveränderten Programms und nennt fair, womit die Seite läuft.

**Nachtrag 2026-12-08, 13:46 – Hintergrund als Farbverlauf** (Verantwortlicher: „als farbverlauf bitte:“ mit einem Bild in der
Farbe der Praxis; **entschieden, nicht gebaut**). (V13) Der Hintergrund der öffentlichen Seiten wird ein **Farbverlauf aus
der Farbe der Praxis** statt des dunklen Verlaufs von Gokapi, über `custom/custom.css`. Die Farbe fragt der Installer ab
wie die Werte aus V12 (Wert im privaten Repository). Vorschlag, zu bestätigen: schräger Verlauf von der Farbe der Praxis
oben links zu einer sehr hellen Fassung derselben Farbe unten rechts; weil der Hintergrund damit hell wird, stellt
`custom.css` Texte, Eingabefeld und Knopf auf dunkle Schrift um (Kontrast nach WCAG AA, mindestens 4,5 : 1).

**Nachtrag 2026-12-08, 13:48** (Verantwortlicher: „Klein und fair ist ok.“): Zu V11 Offen – „Powered by Gokapi“ bleibt **klein
hinter** Name der Praxis und „Impressum und Datenschutz“, mit Link auf Gokapi. Zu V13: Entwurf als Mockup angefragt.

**Nachtrag 2026-12-08, 13:52 – Favicon** (Verantwortlicher: „das Flavicon müssten wir aucn noch anpassen“; **entschieden, nicht
gebaut**). (V14) Die öffentlichen Seiten bekommen ein eigenes Favicon (Symbol im Browser-Tab und auf dem Startbildschirm des
Handys) statt des Gokapi-Symbols: Gokapi nimmt dafür `custom/favicon.png`, 512 × 512 PNG (BETRIEB.md Abschnitt 4). Das Bild
ist praxisbezogen und kommt nicht ins öffentliche Repository; der Installer übernimmt es aus einer angegebenen Datei auf der VM
und prüft Format und Größe (PNG, 512 × 512). **Offen:** Vorlage – Logo der Praxis oder ein schlichtes Symbol in der Farbe der
Praxis (V13).

**Nachtrag 2026-12-08, 13:52** zu V13 (Verantwortlicher: „zur mitte“, nach dem Mockup „Abholseite Versanddienst – Farbverlauf“):
**Verlauf von allen Seiten zur Mitte** – `radial-gradient(ellipse at center, <hell> 0%, <hell> 22%, <Praxisfarbe> 100%)`, außen
die Farbe der Praxis, in der Mitte eine sehr helle Fassung davon (hinter der Karte); Karte halbtransparent weiß, dunkle Schrift,
Knopf dunkelgrün mit weißer Schrift. Der schräge Verlauf entfällt.

**Nachtrag 2026-12-08, 13:55 – Schrift** (Verantwortlicher: „lato kommt ach drauf, bitte vom Server ausliefern nicht via google
fonts“; **entschieden, nicht gebaut**). (V15) Die öffentlichen Seiten setzen **Lato** (wie die Website der Praxis), Ersatz
`system-ui, sans-serif`. Die Schrift kommt **vom Versanddienst selbst**: aus dem Ubuntu-Paket `fonts-lato` (SIL Open Font
License), vom Installer in `custom/` kopiert (Regular, Bold; bei Bedarf Italic) und in `custom.css` per `@font-face` mit
relativer Adresse eingebunden. **Keine Anfrage an Google Fonts oder einen anderen fremden Dienst**; die Seite lädt nur von
ihrer eigenen Adresse. Fehlt das Paket, installiert der Installer es (`apt-get install fonts-lato`, gepflegtes Paket aus
Ubuntu main) oder bricht mit Hinweis ab.

**Nachtrag 2026-12-08, 13:56** zu V11 (Verantwortlicher: „den footer bitte so: [<Name der Praxis>](<Website der Praxis>)“, Wortlaut
im privaten Repository): Der **Name in der Fußzeile ist ein Link auf die Website der Praxis**, dahinter „Impressum und
Datenschutz“ und klein „mit Gokapi“. Der Installer fragt Name, Website und Impressum-Adresse ab.

**Umsetzung V11–V13, V15 in Installer 0.2.0** (Freigabe vom 2026-12-08: „merge und bau“). Grundlage: die Vorlagen von Gokapi
2.2.4 (`html_footer.tmpl`: `<footer class="mt-auto text-white-50"><p> Powered by …`; `customjs` wird **vor** der Fußzeile
geladen; `custom.css` lädt auch auf den Seiten der Verwaltung; Gokapi liest `custom/` beim Start). Deshalb: `public.js` wartet
auf `DOMContentLoaded`, setzt die Klasse `vo` an `<html>` und `lang="de"`; alle Regeln in `custom.css` gelten nur unter
`html.vo` – die Verwaltung bleibt unverändert. Fußzeile, Links und deutsche Texte werden mit DOM-Methoden gesetzt, Werte nur
als Text (`textContent`), Links mit `rel="noopener noreferrer"`. Farben: Verlauf `radial-gradient(ellipse at center, H 0%,
H 22%, F 100%)` mit F = Farbe der Praxis, H = F um 70 % zu Weiß; Knopf, Schrift und Rand im Farbton von F mit fester
Helligkeit (Kontrast Knopf/Weiß und Schrift/F bzw. Weiß mindestens 4,5 : 1, im Test geprüft). Lato Regular und Bold aus
`/usr/share/fonts/truetype/lato` (Paket `fonts-lato`, wird mit installiert). `version.txt` = Zahl aus dem Inhalt, damit
Browser nach jeder Änderung neu laden. Deutsche Texte für Passwort-, Download- und Fehlerseite (Zuordnung in `public.js`).
V14 (Favicon) ist vorbereitet (`FAVICON_DATEI`, PNG 512 × 512 geprüft); die Vorlage fehlt noch.

**Nachtrag 2026-12-08, 14:06 – Layout wie im Mockup, Installer 0.2.1** (Befund des Verantwortlichen auf der VM: „das mockup
hatte ein anderes layout.“ – großer Seitentitel oben, schmale Karte weit unten, ohne Einleitung und Label). Ursache: Die
Vorlagen von Gokapi setzen über die Karte einen Kopf mit `PublicName` (`header.mb-auto`), die Karte fest auf 18rem und das
Formular mit `<br>`. `custom.css` blendet den Kopf auf den öffentlichen Seiten aus (der Name steht in der Fußzeile, V11),
setzt die Karte mittig auf 460 px und linksbündig; `public.js` ergänzt auf der Passwortseite Einleitung, Label „Code“ und
Hinweis wie im Mockup. Der Knopf bleibt „Weiter“ (Gokapi zeigt danach die Downloadseite mit „Dokumente herunterladen“).
Fehler der Prüfung vor 0.2.0: Die Seite im Test war ohne Bootstrap und `gokapi.min.css` gebaut; jetzt mit beiden aus
Gokapi 2.2.4.

**Nachtrag 2026-12-08, 14:07 – Seitentitel** (Verantwortlicher: „der titel wurde auch nicht übernommen“; Lesart: Titel im
Browser-Tab und in der Vorschau von Links zeigten noch den Namen vom ersten Lauf). Gokapi nimmt Seitentitel, `og:title` und
Kopf aus `PublicName` in `config.json`, das der Installer bisher nur beim ersten Lauf schrieb. Ab 0.2.1 setzt jeder Lauf
`PublicName` auf den Namen der Fußzeile (V11) – eine Quelle für den Namen; sonst bleibt `config.json` unverändert.

**Nachtrag 2026-12-08, 17:58 – tägliche Aktualisierung der VM** (Vorgabe des Verantwortlichen: „für die neue maschine
brauchen wir noch ein script, dass die täglich aktualisiert.“; Antworten auf die Rückfrage: „Ubuntu-Pakete, Gokapi
melden“ und „Nachts automatisch“ neu starten; **entschieden, nicht gebaut**; beantwortet Abschnitt 4 Punkt 7 für die
Updates). (V16) **Ubuntu aktualisiert sich selbst, Gokapi wird nur gemeldet.** (1) **Ubuntu-Pakete:** täglich alle
Pakete aus den Quellen von Ubuntu (`…-security` und `…-updates` der eigenen Fassung), über `unattended-upgrades` mit
den Zeitgebern von Ubuntu (`apt-daily`, `apt-daily-upgrade`); keine fremden Quellen, kein Wechsel der Ubuntu-Fassung;
nicht mehr gebrauchte Kernel und Abhängigkeiten werden entfernt. (2) **Neustart nachts, nur wenn nötig:** Verlangt ein
Update einen Neustart (`/var/run/reboot-required`, z. B. neuer Kernel), startet die VM um **03:30 Uhr** neu; die
Abholseite ist dann ein bis zwei Minuten nicht erreichbar. Gokapi startet als Dienst von selbst wieder; Pakete und
Konfiguration liegen auf der Platte und bleiben. (3) **Gokapi wird nicht automatisch ersetzt:** Ein eigener täglicher
Zeitgeber fragt bei GitHub die neueste Fassung von Gokapi ab und vergleicht sie mit der eingespielten. Ist sie neuer,
steht das im Protokoll (`journalctl -t versanddienst-pruefen`) und in einer Datei unter `/var/lib/versanddienst/`, und
die Anmeldung per SSH zeigt den Hinweis mit beiden Fassungen und dem Befehl zum Einspielen (`GOKAPI_FASSUNG=… sudo -E bash
install.sh`, Prüfsumme nach BETRIEB.md). Es wird nichts heruntergeladen oder ausgeführt. Fehlt die Verbindung zu GitHub,
steht nur das im Protokoll. (4) **Sichtbar:** Auch das Ergebnis der Ubuntu-Updates (eingespielt, Neustart nötig, Fehler)
steht im Protokoll und kurz in der Anmeldung per SSH; Mails verschickt die VM nicht (V2, V10: keine Verbindung ins
Praxisnetz). (5) **Voraussetzung:** Die OPNsense lässt von der VM ausgehend HTTPS zu den Spiegeln von Ubuntu und zu
`api.github.com` zu; ins Praxisnetz weiter nichts (V2). (6) **Einrichtung** durch `install.sh` (erster und jeder weitere
Lauf), abschaltbar mit `AKTUALISIEREN=0`; Uhrzeit des Neustarts mit `NEUSTART_UM` (Vorgabe `03:30`). Tests: erzeugte
Dateien für `unattended-upgrades` und die Zeitgeber, Vergleich der Fassungen (gleich, neuer, älter, keine Antwort),
Hinweis nur bei neuerer Fassung, ohne Netz kein Fehler.

**Umsetzung V16 in Installer 0.3.0** (Freigabe vom 2026-12-08: „bau mal“; PR #213 war ungemergt geschlossen, Doku und
Bau kommen deshalb zusammen). Dateien: `/etc/apt/apt.conf.d/20auto-upgrades` (täglich Listen und Updates),
`52versanddienst-unattended-upgrades` (leert mit `#clear` die Quellen aus `50unattended-upgrades` von Ubuntu und setzt
nur `${distro_id}:${distro_codename}`, `-security`, `-updates`; Neustart `Automatic-Reboot` um `NEUSTART_UM`, auch wenn
jemand angemeldet ist; alte Kernel und Abhängigkeiten entfernen; Konfigurationsdateien der Pakete bleiben wie sie sind),
`/usr/local/sbin/versanddienst-pruefen` mit `versanddienst-pruefen.service`/`.timer` (täglich 07:15, bis 30 min
später, nachgeholt nach Ausfall; nur Lesezugriff außer `/var/lib/versanddienst`), Hinweis bei der Anmeldung
`/etc/update-motd.d/90-versanddienst` (neuere Gokapi-Fassung, Neustart ausstehend, letzte Zeile des Protokolls von
`unattended-upgrades`). Die eingespielte Fassung liest das Skript aus dem Verweis `/opt/versanddienst/gokapi`, die neueste
aus `releases/latest` von GitHub (`tag_name`); verglichen wird mit `sort -V`. Der Prüfzeitgeber läuft nach den
Ubuntu-Updates des Morgens. Tests in `tests/test_install.py` (Klasse `Aktualisierung`, zwei neue Läufe in `Ablauf`); nur
offline geprüft, nicht auf der VM.

**Nachtrag 2026-12-09, 03:20 – eine verschlüsselte PDF statt ZIP** (Frage des Verantwortlichen und DSB: „müssen wir die
dokumente via ZIP bereitstellen? z.B. auf Iphone ist das schwierig … Eventuell diskriminieren wir damit Personen?“;
Zustimmung zum Vorschlag „eine PDF Datei erzeugen“; dazu: „die originalgetreue Reproduktion im Sinne des EuGH geht durch
ein Wasserzeichen nicht verloren“, „als Wasserzeichen eignet sich … eine Diagonale nur ganz leicht sichtbare Darstellung …
mit: Wer hat bereitgestellt, Wann und für Wen sowie die Vorgangsnummer“, „die Verschlüsselung der Dateien schützt sehr
wohl die Daten weiterhin. ein Akteur muss beides haben, die Daten und das Passwort“; **entschieden, nicht gebaut**;
ändert V5 „johm liefert eine ZIP-Datei“ und Abschnitt 3 Punkt 4 „Form des Pakets“). (V17) **Das Paket ist eine einzige
PDF.** (1) **Warum:** Eine ZIP öffnet auf dem iPhone zwar über die Dateien-App, verlangt aber Entpacken und Suchen; das
schließt Menschen mit wenig Übung oder mit Screenreader faktisch aus. Eine PDF öffnet auf jedem Gerät direkt. Art. 15
Abs. 3 DSGVO verlangt bei elektronischem Antrag ein gängiges elektronisches Format. (2) **Inhalt:** alle gewählten
Dokumente in der Reihenfolge der Auswahl in einer PDF, erzeugt in johm wie „Ansehen“ (J127 (36)): PDFs angehängt,
Bilder und Faxe als Seiten, Word und Tabellen über LibreOffice, DICOM als Bild. Ein Paket bleibt eine Datei mit einem
Abruf (V5). (3) **Verschlüsselung:** AES-256 mit einem Passwort zum Öffnen; ohne Einschränkungen von Drucken, Kopieren
oder Vorlesen (Barrierefreiheit). Zweck: Schutz der Daten auch nach dem Download, wenn Datei und Passwort getrennt liegen
(z. B. Passwort im Passwort-Manager). Folge: **kein PDF/A** – PDF/A verbietet Verschlüsselung. (4) **Wasserzeichen:**
auf jeder Seite diagonal, ganz leicht sichtbar, mit wer bereitgestellt hat (Name der Praxis), wann (Datum), für wen
(Name der Person) und der **Vorgangsnummer**; dieselben Angaben in den Eigenschaften der PDF. Der Inhalt der Dokumente
bleibt sonst unverändert. (5) **Nachweis:** johm vermerkt je Vorgang Vorgangsnummer, Datum, Person (`patid_ext`) und
SHA-256 der ausgegebenen PDF – nur diese Angaben, nicht die Datei. Taucht eine PDF auf, lässt sich prüfen, ob sie genau
diese Ausgabe ist; die Originale im Archiv tragen kein Wasserzeichen. Grenze: Ein Wasserzeichen verhindert nichts und
lässt sich mit Aufwand entfernen; es belegt, welche Ausgabe es war, nicht wer sie weitergab. (6) **Offen – Passwort der
PDF:** TOTP-Codes eignen sich nicht (die Datei wird einmal mit festem Schlüssel verschlüsselt, ein TOTP-Code gilt nur
30 s; das TOTP-Geheimnis kennt die Person nicht). Vorschlag: ein festes **Dokumenten-Passwort je Person**, ausgehändigt
einmal bei der TOTP-Einrichtung am Empfang (mit dem QR-Code), gültig für alle Sendungen; für Personen ohne TOTP ein
eigenes Passwort je Sendung über einen zweiten Weg. Wo es gespeichert wird (Spiegel wie TOTP, Abschnitt 4 Punkt 2),
entscheidet der DSB. (7) **Offen – Originale:** Annahme bis zur Entscheidung: nur die PDF; Originaldateien (z. B. DICOM
für eine andere Praxis) nur auf ausdrücklichen Wunsch auf anderem Weg. Vorschlag: Haken für die MFA, zweites Paket als
verschlüsseltes ZIP mit demselben Passwort, ohne Wasserzeichen, Prüfsummen in johm (Hinweis: iPhone öffnet
verschlüsselte ZIP nur mit Zusatz-App). (8) **Offen – Größe:** Bei vielen Bildern kann die PDF groß werden; Grenze und
Hinweis an die MFA vor dem Senden festlegen (Bezug `MAX_DATEI_MB`).

**Nachtrag 2026-12-09, 03:23 – Entscheidungen zu V17 (6)–(8)** (Verantwortlicher und DSB: „1. Derzeit ein Passwort per
SMS 2. Vorerst nur PDF als Format, Originale nur auf den ausdrücklichen Wunsch der Pat. 3. ich halte eine Stückelung in
50MB Happen für sinnvoll, die Dateien bekommen dann eine Nr.“; **entschieden, nicht gebaut**; beantwortet V17 (6)–(8)).
(V17a) **Passwort per SMS:** johm erzeugt je Sendung ein eigenes Passwort für die PDF (getrennt vom Abrufcode) und
schickt es per SMS über das Gateway der Praxis an dieselbe Mobilnummer; alle Teile einer Sendung haben dasselbe Passwort.
Es wird nirgends gespeichert (johm vermerkt nur, dass es gesendet wurde). Schutz nach dem Download bleibt: Datei und
Passwort liegen getrennt, sobald die Person das Passwort z. B. in einen Passwort-Manager legt. Das Dokumenten-Passwort
je Person bei der TOTP-Einrichtung bleibt als spätere Möglichkeit, nicht entschieden. (V17b) **Nur PDF:** Originaldateien
gibt es nur auf ausdrücklichen Wunsch der Person und nicht über diesen Weg; der Haken für ein zweites Paket entfällt
vorerst. (V17c) **Teile zu höchstens 50 MB:** Wird die PDF größer, teilt johm sie in Teile zu höchstens 50 MB, an
Dokumentgrenzen (ein Dokument wird nur dann über Seiten geteilt, wenn es allein größer ist). Jeder Teil ist ein eigenes
Paket mit eigenem Abruf (V5), Dateiname `Dokumente Teil <i> von <n>.pdf`, im Wasserzeichen zusätzlich „Teil i von n“;
alle Teile tragen dieselbe Vorgangsnummer. johm vermerkt die SHA-256 jedes Teils. Bei einem Teil heißt die Datei nur
`Dokumente.pdf`. Offen: ob die Links aller Teile in einer SMS bzw. Mail stehen oder auf einer Sammelseite.

**Nachtrag 2026-12-09, 03:24 – Prüfsumme des Originals auf jeder Seite** (Verantwortlicher: „SHA-256: dadurch, dass wir
die Input haben hashen wir diese und schreiben den SHA auf die jeweilige PDF Seite“; **entschieden, nicht gebaut**;
ergänzt V17 (5)). (V17d) Jede Seite der PDF trägt die **SHA-256 der Originaldatei**, aus der sie stammt (die Datei, wie
sie aus dem Praxisarchiv kam, vor jeder Umwandlung). Sie steht klein und vollständig (64 Zeichen) in einer Fußzeile am
unteren Rand, nicht im diagonalen Wasserzeichen: „Original SHA-256: <64 Zeichen> · Dokument j von m, Seite k von l“.
Zweck: Jede Seite lässt sich gegen das Original im Archiv prüfen (Herkunft und Unverfälschtheit des Inhalts). Das
Wasserzeichen mit Vorgangsnummer kennzeichnet dagegen die **Ausgabe**; beides zusammen: welche Ausgabe, aus welchem
Original. Die Prüfsumme des Originals ist für jede Ausgabe desselben Dokuments gleich und verrät nichts über den Inhalt.
johm vermerkt je Vorgang zusätzlich die Prüfsummen der Originale (neben der SHA-256 jedes ausgegebenen Teils, V17c);
die Prüfsummen rechnet johm schon beim Holen (J127 (38 i)), künftig vollständig statt der ersten 20 Zeichen.

**Umsetzung V17, V17a–d in johm 0.10.129** (Freigabe vom 2026-12-09: „bau“). Gebaut in johm (`versand.py`,
`archiv_web.py`, siehe J130); am Versanddienst ändert sich nichts außer dem Dateinamen und dem Typ der Pakete
(`Dokumente.pdf`, `application/pdf`). Abweichungen siehe J130: Passwort der PDF gibt die MFA per SMS weiter (Gateway
folgt mit J131 (2)), Vermerk im Protokoll von johm, neue Abhängigkeit `qpdf` auf llm.
