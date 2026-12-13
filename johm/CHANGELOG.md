# Änderungen – Johm Kalender

Neueste Fassung zuerst. Die Nummern J1–J110 verweisen auf die Entscheidungen in `AGENTS.md`.

## Entschieden, nicht gebaut

- **Vergrößerung beim Überfahren im Versand-Dialog** (J130 (44), 2026-12-09): erste Seite groß neben der Dokumentzeile, wie über den Kacheln; „ansehen“ bleibt.
- **Zuordnung: Rufname aus mehreren Vornamen passt; Lesefehler ohne „Interner Fehler“** (J130 (42), (43), 2026-12-09).
- **Dokument aus dem Versand-Dialog ansehen** (J130 (41), 2026-12-09): je Dokument „ansehen“ öffnet die große Vorschau über dem Dialog; Schließen führt zurück, nichts geht verloren.
- **Zuordnung vor dem Versenden durch die KI prüfen** (J130 (35)–(40), 2026-12-09): auf Wunsch je Dokument Person lesen wie johp (Barcode, NuExtract, Qwen), nur im RAM, Vergleich mit dem Spiegel; „passt nicht“ wird abgewählt (MFA kann zurückholen) und zeigt den gelesenen Namen (Ausnahme, DSB).
- **AppArmor für qpdf** (J130 (32)–(34), 2026-12-09): Ubuntus Profil `qpdf` verbietet den RAM-Ordner; Installer setzt einen markierten Block in `local/qpdf` wie für Ghostscript; Fehlermeldung von qpdf (ohne Pfade) ins Protokoll.
- **Versand als eine verschlüsselte PDF mit Wasserzeichen** (J130, versand V17, 2026-12-09): statt ZIP; AES-256, kein PDF/A; Wasserzeichen mit Praxis, Datum, Person, Vorgangsnummer; SHA-256 der Ausgabe im Vermerk. Passwort noch offen.
- **Installation nur aus git** (J40, 2026-11-30): eigener Klon `/root/johm` auf dem Server, Stand `main`, Installationsskript wird dort gebaut. Kein Code geändert; gilt ab sofort.
- **Vormerkung für noch nicht geplante Zeiträume** (aus J61, 2026-12-01): angesprochen, nicht entschieden.
- **Terminabstimmung in höchstens drei Runden** (J113, 2026-12-06): Runde 1 bei der Stammbehandlerin im Wunschzeitraum, Ablehnung per Klick mit Grund; Runde 2 bei allen Ärztinnen und Ärzten mit erweitertem Zeitraum und sachlichem Hinweis; Runde 3 bis zur Suchgrenze, mit früheren Angeboten, Nachrückliste und ohne weitere Abstimmung per Mail. Ausnahmen durch MFA oder Ärztin, Neubeginn nach Anliegen oder Frist.
- **`/admin` mit Menü und änderbaren Mailvorlagen** (J114, 2026-12-06): alle Mails von John als Vorlagen mit Vorschau und Rücksetzen; KI-Hinweis und Datenschutzzeile bleiben fest.
- **Telefonnummer aus dem Spiegel nicht noch einmal erfragen** (J115, 2026-12-06): Hat die über J110 gefundene Person eine Nummer im Spiegel, entfällt die Frage nach dem Telefon; die Nummer kommt in den Termin, die SMS-Einwilligung wird weiter erfragt.
- **Sprechzeiten beachten** (J116, 2026-12-06): Sprechzeit aus den Rastern im Kalender, Regelwerk als Gegenprobe; Fristen laufen nur in der Sprechzeit; außerhalb der Sprechzeit eine kurze Eingangsbestätigung mit Hinweis für dringende Fälle; Chat nennt die Sprechzeiten und warnt beim Eintragen außerhalb.
- **Knöpfe „Erledigt“ und „Löschen“** (J117, 2026-12-06): an jeder Mail; „Löschen“ verschiebt in den Papierkorb, ohne Rückfrage; Termine und Reservierungen bleiben unberührt.
- **Kartei über einen Namen** (J118, 2026-12-06): Nachname oder Vorname allein auf genau eine Person ist grün; Nachname eindeutig, aber der gelesene Vorname passt nicht (Spitzname), ist gelb. Spitznamen werden noch nicht erkannt.
- **Schein im Quartal in der Kartei** (J121, 2026-12-07): Spiegel um Quartal des letzten Kassenscheins, gelesene Karte und Versicherungsart erweitern; die Kartei-Karte zeigt „Schein Q4/2026“, „Kein Schein“ oder „Privat“, bei Rezept- und Überweisungswünschen hervorgehoben mit Hinweis für die MFA.
- **Verlegung mit ausdrücklicher Absage gibt den alten Termin sofort frei** (J122, 2026-12-07): wie eine Absage nach J120 (4); eine Verlegung ohne Absage hält den alten Termin weiter bis zum Senden.
- **Rezeptwunsch ohne Schein: vollständige Antwort** (J123, 2026-12-07): Vorlage „Rezept ohne Schein“ (Karte im Quartal in der Praxis einlesen lassen, Sprechzeiten); nur bei grüner Kartei, Kasse, ohne medizinische Frage und ohne weiteres Anliegen; kein Wort zur Abgabe durch Dritte.
- **Befundanforderung: Lesen aus dem Praxisarchiv vorbereiten** (J126, 2026-12-07): noch kein Versand; Lesen über ein Export-Skript am Archiv, nur Dokumente; später Link auf einen eigenen Webdienst, der den Befund N Tage bereithält; Person zur Anfrage über die Absenderadresse als änderbarer Vorschlag.
- **Menüpunkt „Archiv“** (J127, 2026-12-07): Seite `/johm/archiv/` zum Testen des Archiv-Dienstes – Person über `patid_ext` oder Spiegel, Filter Art und Zeitraum, Trefferliste, Datei öffnen bzw. herunterladen; johm ruft den Dienst mit eigenem Token, nichts wird gespeichert; später in die Mailansicht bei Befundanforderungen (J126). Ergänzt: Suchmaske über den Spiegel, Dokumente als Kacheln im Stil von paperless-ngx mit Vorschau (im Arbeitsspeicher erzeugt), Filter und Sortierung, Auswahl zum Versand (vorerst nur angezeigt). Ergänzt: Ausfüllhilfen (Filtern beim Tippen, Geburtsdatum als Ziffern, Enter bei eindeutigem Treffer); ein Suchfeld über alle Spalten mit Wortanfängen („mus, e“), Treffer aufklappend direkt darunter; Volltext-Index nur im Arbeitsspeicher (Ort und Umfang offen).
- **Archiv: Daten im Arbeitsspeicher, solange die Seite offen ist** (J127 (22)–(27), 2026-12-07): alle Dateien, Vorschauen und Volltext der in der Sitzung gewählten Personen nur im RAM auf llm, vorab parallel geholt; beim Verlassen der Seite (Abmeldung, 2 Minuten ohne Lebenszeichen, Mitternacht, Neustart) alles verworfen.
- **Archiv: alle Bildformate anzeigen, alle Dokumente mit Seiten zu 100** (J127 (28), (29), archiv A22, 2026-12-07): Format am Inhalt erkannt, Leser über Pipes im RAM, Seitenansicht für Bilder; Herunterladen bleibt das Original; ganze Liste, je Seite 100.
- **Archiv: Texterkennung für den Volltext** (J127 (30), 2026-12-07): alle Seiten ohne Textschicht mit Tesseract `deu` im RAM, größtmögliche Parallelität; Ansehen von Bildern als PDF aus dem Speicher.
- **Archiv: Zeitachse** (J127 (39)–(41), 2026-12-08): dritte Ansicht mit senkrechter Zeitachse, Gruppen nach Jahr und Monat in allen Ansichten, seitliche Sprungleiste der Jahre (beim Überfahren Monate), springt auch über die Hunderterseiten.
- **Archiv: Kachelansicht wieder ein durchgehendes Raster** (J127 (42), 2026-12-08): keine Jahres- und Monatszeilen in „Kacheln“, nur in „Liste“ und „Zeitachse“; die Sprungleiste springt in der Kachelansicht zur ersten Kachel des Zeitraums.
- **Archiv: Art-Chips wie Tag-Filter in paperless** (J127 (43), 2026-12-08): mehrere wählbar, gewählte gefüllt mit „×“ zum Entfernen, „Filter zurücksetzen“ leert auch die Chips und ist hervorgehoben, solange ein Filter wirkt; Klick auf das Etikett einer Kachel setzt den Filter.
- **Archiv: „× Auswahl leeren“ im Kopf der Auswahl zum Versand** (J127 (44), 2026-12-08): direkt hinter der Anzahl, nur sichtbar, solange etwas gewählt ist; wirkt wie „Keine“.
- **Archiv: Sprungleiste direkt neben der Dokumentliste** (J127 (45), 2026-12-08): statt am Fensterrand; bleibt beim Scrollen stehen, nur solange die Liste zu sehen ist.
- **„Muss verschieben“ ist eine Absage** (J128, 2026-12-08): „muss … verschieben/verlegen“ ohne Vorbehalt gibt den alten Termin sofort frei wie „kann nicht“ (J59, J122); Absage- und Verhinderungswörter auch auf Englisch und in weiteren Sprachen; ein Termin heute oder morgen wird bei jeder Verlegung ohne Vorbehalt sofort frei. Eine offene Bitte ums Verschieben mit späterem Termin hält ihn weiter bis zum Senden.
- **Ablage nach „Erledigt“ trotz Angaben zur Person** (J129, 2026-12-08): Geburtsdatum, Anschrift, Versichertennummer, Telefon, Mailadresse und Name der Patientin in einer Antwort zählen nicht als weiteres Anliegen (ergänzt J39); Fragezeichen, Wörter für weitere Anliegen und jedes andere Wort lassen die Mail weiter liegen.
- **Die ganze Akte für John** (J133, 2026-12-08): Kartei der Person aus dem Spiegel (nächtlicher Export, nie direkt aus dem Praxisverwaltungssystem) im Chat, nur im Arbeitsspeicher, immer nur eine Person; alle Arten, Diagnosen zusammengefasst; ohne vertrauliche Einträge; Kontext bleibt 32768. Gebaut in 0.10.120.
- **Chat über das Archiv einer Person** (J132, 2026-12-08): in `/johm/archiv/`, nicht in Open WebUI; finden, zusammenfassen, Fragen zu Befunden, Antworten vorbereiten; Inhalte dürfen gezeigt werden; nur Arbeitsspeicher der Sitzung, lokales Modell, jede Aussage mit Beleg. Gebaut in 0.10.119.
- **Link per Mail und Abholschein** (J131, 2026-12-08): nach dem Bereitstellen Mailadresse abfragen und den Link direkt aus johm senden (ohne Code); Code später per SMS; Abholschein zum Drucken mit Anrede, Anleitung, Link als Text und QR-Code und Code. Gebaut in 0.10.118.
- **Versand: AppArmor-Ergänzung für Ghostscript** (J130 (31), 2026-12-08): `/etc/apparmor.d/local/gs` erlaubt Ghostscript nur die RAM-Ordner von johm; von Hand beschrieben in `README.md`, Installer folgt. Gebaut in 0.10.117.
- **Versand: Länge des Codes in `/johm/admin`** (J130 (30), 2026-12-08): Vorgabe 12, Vorschlag 8–32. Gebaut in 0.10.117.
- **Versand: Bilder als PDF** (J130 (20)–(24), 2026-12-08): DICOM und TIFF gehen als PDF ins Paket (dieselbe wie für „Ansehen“), PDF unverändert; Bildserien eines Dokuments in eine PDF (J130 (25)); ergänzt (J130 (26)–(29)): alles als PDF/A, auch Word, Text und vorhandene PDF; was sich nicht umwandeln lässt, geht nicht mit, die MFA bekommt einen Hinweis. Gebaut in 0.10.116.
- **Versanddienst für Befunde** (J126 (14), (15), `versand/AGENTS.md`, 2026-12-08): eigene VM in der DMZ, johm liefert nur hin; Link per Mail, Code per SMS, optional TOTP; Frist einstellbar, Einmalabruf, Sperre nach Fehlversuchen, alles auf der VM danach gelöscht.
- **Versenden aus johm** (J130, 2026-12-08): Knopf „Versenden“ lädt die Auswahl als ZIP per API zu Gokapi hoch; johm erzeugt je Paket den 12-stelligen Code (= SMS-Code, als Passwort in Gokapi; Zeichenarten in `/johm/admin`), Frist und Zahl der Downloads in den Einstellungen; vorläufig zeigt der Dialog Link und Passwort, der Weg per SMS ist offen. Code und Link je Paket für die Dauer der Gültigkeit im Spiegel (mehrere Pakete je Person); johm warnt vor Mails mit einem gültigen Code, Senden nur nach Eingabe „JA!“; Fristablauf im Spiegel, abgelaufene Zeilen löscht MariaDB einmal täglich selbst (J130 (9)–(16)).
- **Archiv: Vergrößerung beim Überfahren des Vorschaubilds** (J127 (47), 2026-12-08): wie paperless nach etwa einer halben Sekunde die erste Seite groß daneben, nur mit Maus, verschwindet beim Verlassen, Scrollen und mit Esc.
- **Ansicht „Akte“** (J135, 2026-12-08): vierte Ansicht auf `/johm/archiv/` – Suchzeile, Zeitachse der Kartei, darunter Diagnosen und Raster (Bereiche × Jahre, neueste links, Klick filtert), ganz unten Dokumente mit Chat; Vorschau bei Verweisen auf das Praxisarchiv vorerst über gleichen Tag und gleiche Beschreibung.
- **Anruf-Tab** (J136, 2026-12-08): Archiv-Seite, die die Anrufe einer Nebenstelle verfolgt – beim Klingeln vorbereiten, Akte nur an der Nebenstelle, die annimmt; bleibt nach dem Auflegen stehen, im Hintergrund geleert; Auswahl bei geteilter Nummer.
- **Doppeltermin mit Grund im Kalender** (J134, 2026-12-08): Hinter dem Haken „Doppeltermin“ steht der Vermerk als „Grund (in den Kalender)“; ist er leer, schlägt John ein Stichwort aus dem Mailverlauf der letzten vier Tage vor (wörtlicher Zusatz ohne Modell, sonst kurzer Aufruf des Sprachmodells, jedes Wort im Verlauf belegt). Der Grund steht wie bisher in beiden Hälften des Termins.
- **Name im Kalender „Nachname, Vorname“** (J137, 2026-12-08): in jedem Eintrag, den John schreibt; Quelle ist der Spiegel, wenn die Person dort sicher erkannt ist, sonst die Mail (Komma = „Nachname, Vorname“, sonst letztes Wort samt Namensvorsatz als Nachname). Alte Einträge bleiben.
- **Archiv und Akte übersichtlicher** (J138, 2026-12-08): Filter in einer Zeile; Zeitleiste rechts mit aufklappbaren Jahren und Quartalen, Klick zeigt nur den Zeitraum; in der Akte Zeitachse und Dokumente in Kästen mit eigener Scrollleiste und Jahresleiste wie Nextcloud Memories; Diagnosen nie höher als das Raster, abgeschnitten; Chat oben; beim Klingeln auch Dokumente und Vorschauen vorbereiten (nur Arbeitsspeicher, 180 s). Gebaut in 0.10.124.
- **Lesen der Terminwünsche: Platz, Protokoll, Vorbehalt** (J139, 2026-12-09): Antwortgrenze 3.000 statt 1.100 Token (eine Verlegung mit vier Wunschtagen brauchte 1.125); Grund eines Fehlschlags im Protokoll (`ABGESCHNITTEN`, `KEIN_JSON`, `FORM`); „vielleicht“ & Co. sind nur im Satz der Absage ein Vorbehalt, echte Bedingungen im ganzen Text.
- **Anruf-Tab: Termine der Person, Buchen am Telefon, Bestätigung per Mail** (J140, 2026-12-09): kommende Termine der nächsten sechs Monate beim Annehmen; „Termin suchen“ mit gesetzter Person, direkt buchen; Bestätigung per Mail an die Adresse aus dem Spiegel (MFA kann ändern), mit Absage-Link (Antwort nach J31) und ICS-Anhang. SMS erst mit eigenem Gateway. Gebaut in 0.10.137.
- **Anruf am Tab erkennbar** (J136 (11)–(16), 2026-12-09): Beim Klingeln wechseln Favicon und Titel („☎ Anruf“) etwa einmal je Sekunde, im Gespräch grünes Symbol und „☎ Im Gespräch“, danach Normalzustand; nie Name oder Nummer im Titel; bei „Bewegung reduzieren“ ohne Wechsel.
- **Anruf-Tab: Terminsuche wie in johm Mail, Button „Termin buchen“** (J140 (8)–(12), 2026-12-09): Wochenansicht nach J20 mit Filtern, Farben, Tooltip und Doppeltermin; Terminart und Tage statt von–bis; Platz anklicken, dann „Termin buchen“; die Wochenansicht wird ein gemeinsamer Baustein für johm Mail und den Anruf-Tab; Termine und Buchen auch auf der gewöhnlichen Archiv-Seite (J140 (13)), Telefon dort aus dem Spiegel. Grundsatz (J140 (14)): Der Anruf-Tab ist die Archiv-Seite mit Automatik; Funktionen gibt es immer auf beiden. Gebaut in 0.10.141.
- **Richtlinien im Wortlaut** (J141, 2026-12-09): Richtlinien (erste: Mutterschafts-Richtlinie) als Unterseiten im Kollektiv, Freigabe je Richtlinie im Steckbrief; John sucht passende Abschnitte (BM25, Wortteile) und gibt sie ganz mit – im ersten Entwurf, im Chat zur Mail und im Archiv-Chat; Platz nach Bedarf (Archiv-Chat mindestens 6.000, höchstens 30.000 Zeichen), Beleg `[RL …]`; Praxisregel geht vor; der erste Entwurf und der Archiv-Chat bekommen auch das Regelwerk.
- **Das ganze Kollektiv** (J142, 2026-12-09): John beachtet alle Seiten der Ordner aus `/admin` (Vorgabe `.Kollektive/Praxis`) auf jeder Ebene; Praxisseiten ohne eigene Freigabe, Richtlinien und Regelzeilen nur freigegeben; Regelzeilen nie als Text. Gebaut in 0.10.143.
- **Keine Fachaussage ohne Beleg** (J143, 2026-12-09): „nichts gefunden“ wird dem Modell gesagt; Prüfung im Code nach jeder Antwort im Archiv-Chat und im Chat zur Mail mit Hinweis bei unbelegten Fachaussagen und fremden Belegen; Belege als Link auf die Seite in Nextcloud; Suche zerlegt zusammengesetzte Wörter. Gebaut in 0.10.144.
- **Neue Mail aus dem Mailarbeitsplatz** (J144, 2026-12-13): Knopf „Neue Mail“; Empfänger frei mit Rückfrage oder über die Personensuche aus dem Spiegel; John formuliert aus Stichworten oder glättet den Text der MFA (Ziffern unverändert, im Code geprüft); Anhänge vom PC oder aus dem Archiv, Archiv-Dokumente nur mit ausdrücklichem Hinweis (Ziel-Adresse vom DSB zu bestätigen); die MFA sendet, kein KI-Hinweis. Gebaut in 0.10.146.
- **Neue Mail: Verlauf, Archiv und Karteikarte** (J144 (8)–(14), 2026-12-13): drei eingeklappte Bereiche mit Dreieck – Mailverlauf der letzten sechs Monate (jede Mail mit eigenem Dreieck zum Lesen im Formular), Dokumente aus dem Praxisarchiv (Haken zur Auswahl, eigenes Dreieck mit Seitenbildern), Karteikarte aus dem Spiegel; Vorschau beim Überfahren für Mails und Dokumente; nur Arbeitsspeicher. Dazu Cc und Bcc (J144 (15)–(18)): zusammen höchstens fünf Empfänger, Bcc nur in der Kopie in „Gesendet“, mit Archiv-Dokumenten beide leer. **Anhänge immer über Gokapi** (J144 (19)–(25)): Dateien vom PC und Archiv-Dokumente als ein Paket über den Versanddienst, die Mail enthält den Link (nie das Passwort), Passwort und Abholschein für die MFA nach dem Senden, mit Anhängen genau ein Empfänger. Gebaut in 0.10.147.
- **Neue Mail: große Vorschau und Ampel** (J144 (26), (27), 2026-12-13): Vorschau beim Überfahren in lesbarer Größe (Seitenbild groß, Mailtext bis 1500 Zeichen); der farbige Punkt aus dem Posteingang (J112) neben der Person bzw. zur Adresse in „An“, mit denselben Angaben. Gebaut in 0.10.148.
- **Neue Mail: Termine** (J144 (28)–(32), 2026-12-13): vierter eingeklappter Bereich – vorhandene Termine der Person, freie Plätze in der Wochenansicht mit „Termin buchen“ (Bestätigung wie J140, Satz in den Text) und bis zu drei Plätze als unverbindlichen Vorschlag in den Text. Gebaut in 0.10.150.

## 0.10.152 (2026-12-13)

Fehler behoben (Befund vom 2026-12-13: nach dem Öffnen der neuen Mail lud ein Klick in den Posteingang die zu
beantwortende Mail nicht mehr). Zwischenspeicher von johm Mail: `?v=runden-16`.

- Die neue Mail schloss sich beim Klick in die Liste nur bei Zeilen mit `data-id`; diese haben nur die vom Server
  gelieferten Zeilen, nicht die nach „Aktualisieren“ neu gebauten. Die Mail lud dann zwar, aber die Sperre aus 0.10.151
  blendete sie sofort wieder aus. Jetzt schließt jede Zeile der Liste die neue Mail (mit Rückfrage, wenn schon etwas
  geschrieben ist); lehnt die MFA ab, bleibt die neue Mail offen und die andere Mail verborgen.

## 0.10.151 (2026-12-13)

Fehler behoben (Befund vom 2026-12-13: „bei click auf neue mail soll das mailformular an Stelle des originalen
Formulars aufgehen. Nicht unten links, das ist unerwartet.“). Zwischenspeicher von johm Mail: `?v=runden-15`.

- **Neue Mail an Stelle der geöffneten Mail:** Das Formular stand als drittes Element im Raster der Seite und rutschte
  in eine neue Zeile links unter die Postfachliste. Es steht jetzt in der rechten Spalte, wo sonst die geöffnete Mail
  steht (auf schmalen Bildschirmen wie diese unter der Liste); die Seite scrollt zu ihm.
- **Geöffnete Mail verborgen:** Beim Öffnen der neuen Mail wird die geöffnete Mail ausgeblendet, auch wenn ihr Laden
  erst danach fertig wird. Eine Mail aus der Liste schließt die neue Mail wie bisher (mit Rückfrage, wenn schon etwas
  geschrieben ist).

## 0.10.150 (2026-12-13)

J144 (28)–(32) gebaut. Zwischenspeicher von johm Mail: `?v=runden-14`.

- **Bereich „Termine“** in der neuen Mail (eingeklappt, nur mit gewählter Person): vorhandene Termine der nächsten
  sechs Monate wie im Anruf-Tab; darunter die freien Plätze in der Wochenansicht (Terminart, Tage, Doppeltermin mit
  Grund). Plätze werden angeklickt: einer → „Termin buchen …“ mit Telefon und Mail aus dem Spiegel, danach
  „Bestätigung senden“ (Kalenderdatei, Absage-Link, J140) und „Termin in den Text übernehmen“; bis zu drei →
  „Als Vorschlag in den Text“ mit dem Hinweis, dass nichts reserviert ist. Der Satz kommt vor den Gruß.
- Genutzt werden die Routen des Anruf-Tabs (`termine_*`) über die Sitzung der neuen Mail; neu auf dem Server nichts.

## 0.10.149 (2026-12-13)

Fehler behoben (Befund vom 2026-12-13: „die vorschau beim hoover ist kaputt zumindest für die nopaper tests“ – „es
flakert kurz auf und ist wieder weg. die regulären dokumente gehen.“). Zwischenspeicher von johm Mail: `?v=runden-13`.

- **Vorschau flackerte:** Lag die große Vorschau über der Zeile selbst (wenig Platz darunter und darüber), verließ der
  Zeiger die Zeile, die Vorschau verschwand und erschien wieder. Die Vorschau nimmt jetzt keine Maus an
  (`pointer-events: none`). Lässt sich ein Seitenbild nicht laden, steht dort „Keine Vorschau verfügbar“.
- **Haken der Dokumente** steht jetzt in der Zeile, auf Höhe des Textes; ein Klick darauf wählt nur aus und klappt
  nicht auf.

## 0.10.148 (2026-12-13)

J144 (26), (27) gebaut. Zwischenspeicher von johm Mail: `?v=runden-12`.

- **Vorschau zum Lesen groß:** Beim Überfahren eines Dokuments das Seitenbild in hoher Auflösung (wie „groß“ in der
  Akte), bis 70 % der Fensterhöhe und die halbe Fensterbreite; bei einer Mail bis 1500 Zeichen ihres eigenen Textes in
  einem breiten Fenster. Die Vorschau richtet sich nach dem Laden des Bildes neu aus und bleibt im Fenster.
- **Punkt wie im Posteingang (J112):** neben der gewählten Person – gelesen über ihre patid_ext – mit denselben
  Angaben beim Überfahren oder Antippen (zuletzt da, Arzt, Quartalsschein, Stand der Kartei); ohne Person zur ersten
  Adresse in „An“, gesucht wie bei einer eingehenden Mail. „Kartei nicht erreichbar“ ist nie „nicht gefunden“.
  Neue Funktion `stamm.licht`, Route `compose-light`; im Protokoll nur Stufe, Trefferzahl und Dauer.

## 0.10.147 (2026-12-13)

J144 (8)–(25) gebaut. Zwischenspeicher von johm Mail: `?v=runden-11`.

- **Cc und Bcc** unter „An“; zusammen höchstens fünf Empfänger, jede Adresse nur einmal. Bcc steht nicht in der
  gesendeten Mail, aber in der Kopie in „Gesendet“. Die Rückfrage nennt An, Cc und Bcc getrennt.
- **Mailverlauf mit dieser Adresse** (eingeklappt): wie der Verlauf in johm Mail (J106), sechs Monate, alle Ordner,
  zur ersten Adresse in „An“ bzw. der Adresse aus dem Spiegel. Jede Mail mit eigenem Dreieck – aufgeklappt steht sie
  im Formular; beim Überfahren die ersten Zeilen ihres eigenen Textes.
- **Dokumente aus dem Praxisarchiv** (eingeklappt): die Liste der Archiv-Seite, je Dokument Haken und Dreieck –
  aufgeklappt die Seitenbilder, ein Klick öffnet groß im neuen Tab; beim Überfahren das Bild der ersten Seite.
  Genutzt wird eine eigene Sitzung der Archiv-Seite (nur Arbeitsspeicher, beendet mit der neuen Mail).
- **Karteikarte** (eingeklappt): die Kartei der Person aus dem Spiegel wie in der Akte, je Eintrag ein Dreieck.
- **Anhänge immer über Gokapi:** Dateien vom PC (je höchstens 60 MB) kommen in die Sitzung der Archiv-Seite
  (neue Route `/johm/archiv/api/hochladen`) und gehen mit den gewählten Archiv-Dokumenten als ein Paket über den
  Versand (J130: eine verschlüsselte PDF, Wasserzeichen, Code). Die Mail bekommt unter dem Text den Link mit Frist und
  Zahl der Abrufe, nie Code oder Passwort. Danach zeigt johm Code und PDF-Passwort mit „Abholschein drucken“. An der
  Mail hängt nie mehr eine Datei; `compose-send` lehnt Anhänge ab.
- **Größe der Anfragen:** Nur `/johm/archiv/api/hochladen` darf groß sein (eine Datei als Base64); alles andere, auch
  `compose-send`, wieder höchstens 192 KB.
- Tests: `test_neue_mail.py` (Cc/Bcc, Paket nur an die Spiegel-Adresse, keine Anhänge an der Mail), `test_archiv.py`
  (Datei vom PC in der Sitzung und für den Versand wählbar); Bildschirmprobe der Seite ohne JS-Fehler.

## 0.10.146 (2026-12-13)

J144 gebaut. Zwischenspeicher von johm Mail: `?v=runden-10`.

- **Knopf „Neue Mail“** neben „Aktualisieren“. Die neue Mail öffnet sich an Stelle der gelesenen; eine Mail aus der
  Liste zu öffnen schließt sie (mit Rückfrage, wenn schon etwas geschrieben ist).
- **Empfänger (J144 (2)):** Feld „An“ (höchstens fünf, geprüft wie beim Weiterleiten), feste Empfänger als Knöpfe,
  dazu die Personensuche aus dem Spiegel wie auf der Archiv-Seite; ein Treffer setzt die Adresse aus dem Spiegel ein.
  Vor dem Senden zeigt eine Rückfrage alle Adressen, unbekannte mit „bitte Schreibweise prüfen“.
- **John hilft (J144 (3)):** „Entwurf von John“ formuliert Betreff und Text aus Stichworten (Anrede mit dem Namen aus
  dem Spiegel); eine Zahl, die nicht in den Stichworten steht, verwirft den Entwurf. „Feinschliff von John“ glättet
  den Text; ändert sich eine Ziffernfolge oder die Länge zu stark, bleibt der Text der MFA.
- **Anhänge (J144 (5)):** Dateien vom PC (zusammen höchstens 25 MB, höchstens 20) und Dokumente aus dem Praxisarchiv
  der gewählten Person (nur für Konten mit Archivrecht). **Archiv-Dokumente gehen nur an die Mailadresse, die im
  Spiegel bei dieser Person steht, und an niemanden sonst** – der Vorschlag aus J144 (5) ist damit gebaut; die
  Rückfrage nennt den unverschlüsselten Anhang und den Versand als sicheren Weg.
- **Senden (J144 (4), (6)):** aus dem Postfach, Kopie in „Gesendet“, kein KI-Hinweis; derselbe Vorgang geht nur
  einmal hinaus (Kennung je Mail im Journal, sieben Tage, ohne Inhalt); Abholcodes nur mit „JA!“ (J130 (15)).
  Protokoll nur Anzahl der Empfänger und Anhänge und die Größe.
- **Größe der Anfragen:** Nur „compose-send“ darf bis etwa 34 MB groß sein (Anhänge als Base64); jede andere
  Anfrage bleibt bei 192 KB, geprüft im Wächter vor allen Bereichen.
- Neue Dateien `neue_mail.py`, `neuemail.js`; Tests `johm/tests/test_neue_mail.py`.

## 0.10.145 (2026-12-09)

Nachtrag zu J143 (AGENTS.md Abschnitt 8 Punkt 20).

- **Absatzgenaue Belege als Link:** `richtlinien.formen` liefert alle zulässigen Schreibweisen eines Abschnitts (ganz, ohne
  Absätze, je enthaltenem Absatz); Prüfung und Links nutzen sie. Ein nicht gelieferter Absatz bleibt fremd.
- **Aufzählungen:** Ein Punkt gilt als belegt, wenn einer der nächsten drei Punkte derselben Aufzählung einen Beleg trägt.
- **Regelzeilen aus jeder Seite**, auch unter einer Richtlinie, nie als Text; Protokoll nennt die Kurznamen der Richtlinien.
- **Abgeschnittene Antworten (J143 (10)):** Token der Eingabe und Ausgabe und `done_reason` ins Protokoll; bei „length“
  Hinweis „⚠ Antwort abgeschnitten …“ unter der Antwort im Archiv-Chat.

## 0.10.144 (2026-12-09)

J143 gebaut. Zwischenspeicher: Archiv-Seite `?v=archiv-35`, johm Mail `app.js?v=runden-9`.

- **„Nichts gefunden“ (J143 (1)):** Ohne passenden Abschnitt bekommt das Modell den Satz „zu dieser Frage nichts
  gefunden – nenne keine Regeln, Fristen … aus eigenem Wissen“; Anweisung im Archiv-Chat schließt Allgemeinwissen aus.
- **Prüfung im Code (J143 (2)–(4)):** `richtlinien.pruefen` zählt Zeilen mit Fachaussage ohne Beleg und nicht gelieferte
  Belege; `richtlinien.warnung` hängt „⚠ Prüfung durch John: …“ an die Antwort (Archiv-Chat als letzter Text, Chat zur Mail
  im Text). Protokoll „Wissen: BELEG_FEHLT n · BELEG_FREMD m“.
- **Suche (J143 (5)):** Wortteile (0,6), Entsprechungen für Häufigkeit und Zeitpunkt, Paragrafen doppelt.
- **Belege als Link (J143 (6)):** `oc:fileid` je Seite; `[RL …]`, `[Praxis: …]`, `[IM-01]` als Link auf
  `<Nextcloud>/f/<fileid>` in `archiv.js` (Start-Ereignis `wissen`) und `app.js` (Feld `links`), nur für gelieferte Belege.

## 0.10.143 (2026-12-09)

J142 gebaut. Zwischenspeicher: `/johm/admin` `?v=wissen-1`.

- **Ordner in `/admin` (J142 (1)):** Liste „Ordner, die John beachtet“ (`knowledge_paths`, Vorgabe `.Kollektive/Praxis`,
  leer = aus) statt der Felder für Regelwerk und Richtlinien. Beim Speichern: Erreichbarkeit je Ordner und Zahlen
  (Seiten, Praxisseiten, Richtlinien, Regeln).
- **Alles auf jeder Ebene (J142 (2)–(4)):** `richtlinien.py` liest rekursiv (bis 8 Ebenen, höchstens 3.000 Seiten), ohne
  „alt“ und versteckte Ordner; prüft zuerst nur das ETag der Wurzel und steigt nur in geänderte Ordner hinab. Richtlinie =
  Ordner mit Steckbrief in `Readme.md` (nur freigegeben); alle übrigen Seiten = Praxiswissen ohne eigene Freigabe;
  Regelzeilen werden aus dem Text entfernt und gehen nur über das Regelwerk (freigegeben) an das Modell.
- **Regelwerk (J89):** `regelwerk.rows_for` nimmt die Regelzeilen aus allen Seiten; der Archiv-Chat ebenso.
- **Belege:** `[Praxis: <Seite> – <Abschnitt>]` neben `[RL …]` und `[SS-02]`; Anweisung „Was dort steht, ist zu beachten“;
  ohne Treffer „Dazu finde ich nichts in den Unterlagen der Praxis.“
- **Protokoll:** „Wissen: …“ statt „Regelwerk: …“ und „Richtlinien: …“, nur Zahlen.

## 0.10.142 (2026-12-09)

J141 gebaut. Zwischenspeicher: `/johm/admin` `?v=richtlinien-1`.

- **Richtlinien im Wortlaut (J141):** Neues Modul `richtlinien.py` liest den Ordner `guidelines_path` (Vorgabe
  `.Kollektive/Praxis/Richtlinien`, leer = aus) im Kollektiv: je Richtlinie ein Unterordner mit `Readme.md` (Steckbrief,
  „Freigabe der Praxis“) und Seiten in Markdown; „alt“ wird übergangen; nur freigegebene Richtlinien. Seiten im
  Arbeitsspeicher, `PROPFIND` höchstens einmal je Minute, `GET` nur bei neuem ETag. Zerlegt an Überschriften und
  Absatzgrenzen (bis 4.000 Zeichen), Marke wie `Mu-RL § 2 Abs. 9–11b` mit Fassung. Suche BM25 mit Wortteilen.
- **Wo:** erster Entwurf beim Eingang (`mail.py`, jetzt auch mit dem Regelwerk), Chat zur Mail und Antwortvorschlag
  (`desk.py`, freier Platz bis zur Grenze von 44.000 Zeichen), Archiv-Chat (Regelwerk und Richtlinien, mindestens 6.000
  Zeichen, Vorrang bei einer reinen Richtlinienfrage, Kartei-Wörter ordnen nach; Beleg `[RL …]` bzw. `[SS-02]`).
  Höchstens `guidelines_max` Zeichen (Vorgabe 30.000, `/admin`). In Antworten an Patientinnen keine Marken.
- **Protokoll:** „Richtlinien: n Richtlinien · m freigegeben · k Abschnitte“ und je Aufruf „Richtlinien: n Abschnitte ·
  z Zeichen“; nie Frage oder Inhalt. Fehler beim Lesen nur als Fehlerart; der Aufruf läuft dann ohne Richtlinien.
- Installation und Prüfung: `richtlinien.py` in `dateien.txt` und `fuss.sh`.

## 0.10.141 (2026-12-09)

J140 (8)–(14) gebaut. Zwischenspeicher: Archiv-Seite `?v=archiv-34`, johm Mail `?v=runden-8`.

- **Terminsuche wie in johm Mail (J140 (8)–(10)):** Die freien Plätze erscheinen in der Wochenansicht nach J20 –
  Wochentage in Spalten, vormittags über nachmittags, eine Woche offen, oben die frühesten Plätze, Filter für Ärztin
  oder Arzt und Tageszeit, Farben aus Nextcloud, Tooltip mit Raster. Gesucht wird nach Terminart und Tagen (Vorgabe
  und Obergrenze aus `/admin`, J77); Doppeltermin mit „Grund:“ wie J134; Wechsel von Art oder Doppeltermin sucht neu.
- **Button „Termin buchen“ (J140 (11)):** Unter den vorhandenen Terminen öffnet „Termin buchen“ die Suche; ein Klick
  auf einen Platz zeigt Telefon, E-Mail und den großen Button „Termin buchen“, danach die Bestätigung wie bisher.
- **Auch auf der Archiv-Seite (J140 (13), (14)):** Der Kasten mit Terminen und Buchen steht unter „Gewählt“, auf der
  Archiv-Seite wie im Anruf-Tab. Telefon im Anruf-Tab aus dem Anruf, sonst aus dem Spiegel (Mobil vor Festnetz, nie Fax).
- **Ein Baustein (J140 (12)):** Die Wochenansicht steht in `wochen.js` und wird von johm Mail (`app.js`) und der
  Archiv-Seite genutzt; in johm Mail ist der Code unverändert herausgelöst, Auswahl, Reservierung und Angebot bleiben dort.
- Server: `plaetze` nach Tagen statt von–bis, Plätze im Format der Wochenansicht (höchstens 400), Auswahl liefert
  Vorgabe und Obergrenze der Tage; `wochen.js` in Installation und Prüfung.

## 0.10.140 (2026-12-09)

Fehler behoben (Befund vom 2026-12-09: nach dem Gespräch „Aufgelegt“ mit Namen im Band, aber „Noch keine Person
gewählt“ und leere Akte). Zwischenspeicher der Archiv-Seite: `?v=archiv-33`.

- **Annehmen in derselben Sekunde wie das Klingeln (J136):** Der Tab erkannte einen neuen Zustand der Nebenstelle am
  Zeitstempel, der nur Sekunden hat. Wurde in derselben Sekunde angenommen, galt das Gespräch als „nichts Neues“, und
  die Person wurde nie gewählt. Jeder Zustand trägt jetzt eine laufende Nummer (`folge`); der Tab vergleicht sie und den
  Zustand selbst.

## 0.10.139 (2026-12-09)

Fehler behoben (Befund vom 2026-12-09: „akte bleibt leer“ im Anruf-Tab, „beim klick auf akte füllt die sich“).
Zwischenspeicher der Archiv-Seite: `?v=archiv-32`.

- **Akte und Kartei warten auf die Dokumentliste:** Der Server prüft Akte, Kartei (Chat) und Termine gegen die
  Personen der Sitzung; dort steht eine Person erst, wenn ihre Dokumentliste geladen ist. Beim Annehmen eines Anrufs
  wählt der Tab die Person und schaltet sofort auf „Akte“; die Akte wurde vor der Dokumentliste angefragt, der Server
  antwortete „Person ungültig“ und die Zeitachse blieb leer. Jetzt startet das Wählen zuerst die Dokumentliste, Akte,
  Kartei und Termine warten darauf. Ein zweites gleichzeitiges Laden der Akte (Wählen und Ansicht „Akte“) entfällt.

## 0.10.138 (2026-12-09)

Fehler aus 0.10.137 behoben (Befund vom 2026-12-09: „Termine: Kalender nicht erreichbar“ und beim Klick auf „Termin
suchen“ „Interner Fehler“).

- **`anruf_termine.py` wurde nicht installiert:** Das Modul war im Installationsskript, fehlte aber in der Liste, die
  `fuss.sh` ins Release-Verzeichnis kopiert und vor dem Umschalten prüft. Jetzt in beiden Listen; die Startprüfung
  importiert das Modul ausdrücklich. Ein Test stellt sicher, dass jede Programmdatei aus `dateien.txt` auch kopiert
  und geprüft wird.
- **Meldungen der Termin-Routen:** Ein fehlendes Modul heißt jetzt „Termine nicht verfügbar: Modul fehlt in der
  Installation“, nicht mehr „Kalender nicht erreichbar“; jeder andere Fehler steht mit Art und Datei:Zeile (ohne
  Werte) im Protokoll („Anruf-Termine: Fehler …“). Auch die Auswahl der Terminarten fängt ihre Fehler ab.

## 0.10.137 (2026-12-09)

J140 gebaut. Zwischenspeicher der Archiv-Seite: `?v=archiv-31`.

- **Anruf-Tab: Termine der Person (J140 (1)):** Ist eine Person gewählt, zeigt der Tab unter dem Band ihre Termine der
  nächsten sechs Monate aus allen Kalendern von John – sicher über vollen Namen (jede Reihenfolge), Mailadresse oder
  Telefonnummer (letzte acht Ziffern), „vielleicht“ nur über den Nachnamen, höchstens acht. Die Hälften eines
  Doppeltermins stehen als ein Termin da. Ohne Termin: „Kein Termin in den nächsten 6 Monaten“ mit letztem Besuch.
- **Termin suchen und buchen (J140 (2)):** Terminart, Behandler, Zeitraum (höchstens 62 Tage), Doppeltermin mit Grund;
  freie Plätze wie im Kalender, ein Doppeltermin nur als zwei zusammenhängende Plätze im selben Kalender. Buchen setzt
  den Namen nach J137 aus dem Spiegel, das Telefon des Anrufs (änderbar) und die Mailadresse; nie ein halber
  Doppeltermin. Nur im Livebetrieb.
- **Bestätigung per Mail (J140 (3), (4)):** an die Adresse aus dem Spiegel, die MFA kann sie ändern oder die Bestätigung
  mündlich geben; Text wie die Buchungsbestätigung (Vorlagen aus `/admin`), Absage- und Verlegungslink, Anhang
  `termin.ics` nur mit Zeit, Ort und „Termin in der Praxis“ (ohne Art und Behandler). Ablage in „Gesendet“; Antworten
  findet John über den Code wie bei J31/J54.
- Neues Modul `anruf_termine.py`; Routen `termine_vorhandene`, `termine_auswahl`, `termine_plaetze`, `termine_buchen`,
  `termine_bestaetigen`. Kalenderzeilen tragen jetzt die Telefonnummer (nur Ziffern); `ack` nimmt Anhänge.
  Protokoll nur Anzahl, Dauer und Codes. Tests: `johm/tests/test_anruf_termine.py`.

## 0.10.136 (2026-12-09)

J127 (48) gebaut. Zwischenspeicher der Archiv-Seite: `?v=archiv-30`.

- **Archiv: Punkt blau bei privat Versicherten (J127 (48)):** Ein einzelner Treffer, dessen Versicherungsart im Spiegel
  „PKV“ ist, bekommt im Suchfeld einen blau blinkenden statt grünen Punkt (etwa einmal pro Sekunde, ruhig bei „Bewegung reduzieren“); beim Überfahren „Genau ein Treffer · privat
  versichert“. Mehrere Treffer bleiben gelb, keiner rot. Ohne Versicherungsart im Spiegel bleibt es grün.

## 0.10.135 (2026-12-09)

Nachtrag zu J134. Nur offline geprüft. Zwischenspeicher der Seite: `?v=runden-7`.

- **Grund eines Doppeltermins: einfache Anweisung.** Das Modell liest die Mail und nennt ein Stichwort, wofür die Person
  den Termin möchte (höchstens drei Wörter aus der Mail); ist die Terminart bekannt, nennt es, was dazukommt. Die Seite
  schickt die Terminart mit. Anlass: Bei „Vorsorge und Kontrolle Tastbefund“ blieb das Feld leer, weil die erste Anweisung
  zu viel verlangte („zusätzlich … weshalb er länger dauert“, „keine Diagnose …“). Die Belegprüfung bleibt unverändert.

## 0.10.134 (2026-12-09)

J139 gebaut. Nur offline geprüft (erfundene Mails); die Grenze am Server mit der echten Mail gemessen (1.125 Token).

- **Antwortgrenze beim Lesen der Terminwünsche 3.000 Token** (bisher 1.100): Eine Verlegung mit vier Wunschtagen wurde
  abgeschnitten, John meldete „Terminwünsche bitte manuell prüfen“.
- **Grund im Protokoll:** `Terminerkennung: ABGESCHNITTEN <n> Token`, `KEIN_JSON <Fehlerart>` oder `FORM <Anzahl>`,
  nie Inhalt.
- **Vorbehalt nur im Satz der Absage:** `hedged()` statt `HEDGE` in `split_cannot`, `add_missed_cancel` und
  `settle_cancel`. Echte Bedingungen (falls nicht, wenn nicht, sonst komm…, es sei denn, unter Vorbehalt, if not,
  otherwise, unless) gelten im ganzen Text; „vielleicht“, „eventuell“, „evtl.“, „möglicherweise“, „maybe“, „perhaps“,
  „possibly“ nur im Satz mit Absage, „kann nicht“ oder „muss verschieben“. „Gäbe es vielleicht noch Termine …“ hält die
  Verlegung nicht mehr fest; der alte Termin wird nach J128 sofort frei.

## 0.10.133 (2026-12-09)

Nur offline geprüft (im Browser mit erfundenen Daten).

- **Vergrößerung beim Überfahren im Versand-Dialog (J130 (44)):** Eine halbe Sekunde über einer Dokumentzeile zeigt
  die erste Seite groß neben dem Dialog; Esc schließt zuerst nur die Vergrößerung; „ansehen“ bleibt zum Blättern.

## 0.10.132 (2026-12-09)

Nur offline geprüft.

- **Dokument aus dem Versand-Dialog ansehen (J130 (41)):** „ansehen“ je Dokument öffnet die große Vorschau über dem
  Dialog, blättert durch die Auswahl; Schließen führt zurück, Prüfergebnis und Haken bleiben.
- **Rufname (J130 (42)):** Der gelesene Vorname passt, wenn er einer der Vornamen in der Kartei ist (und umgekehrt) –
  „andere Person“ bei mehreren Vornamen im Spiegel war ein Fehlalarm.
- **Kein „Interner Fehler“ beim Prüfen (J130 (43), (43a)):** Ursache waren sehr große Seitenbilder beim Barcode
  (`DecompressionBombError`). Barcode-Stufen über der Bildgrenze werden ausgelassen, Barcode-Fehler halten das Lesen
  nicht an (auch in johp); scheitert das Lesen trotzdem, heißt es „keine Person lesbar (Lesen fehlgeschlagen)“.
  Protokoll mit Fehlerart und Codezeile.

## 0.10.131 (2026-12-09)

Nur offline geprüft (im Browser mit erfundenen Antworten), nicht mit den Modellen auf llm.

- **Zuordnung vor dem Versenden prüfen, freiwillig (J130 (35)–(40)):** Knopf „Zuordnung prüfen (KI)“ im Dialog
  „Versenden“. Je Dokument liest johm wie johp (Barcode, NuExtract, Qwen) Name, Vorname und Geburtsdatum – nur im
  Arbeitsspeicher – und vergleicht mit der Kartei: „passt“, „andere Person gelesen“ (mit Name und Geburtsdatum; das
  Dokument fällt aus dem Paket, „trotzdem mitschicken“ holt es zurück) oder „keine Person lesbar“. Versenden geht
  weiterhin ohne Prüfung. Protokoll nur mit Anzahlen.
- johp: Lese-Kern als `johp.lesen` herausgelöst, Verhalten unverändert.

## 0.10.130 (2026-12-09)

Nur offline geprüft.

- **AppArmor für qpdf (J130 (32)):** Ubuntus Profil `qpdf` verbot qpdf den RAM-Ordner von johm („Versenden“ endete mit
  „Das Wasserzeichen ließ sich nicht setzen“). Der Installer setzt jetzt wie für Ghostscript einen markierten Block in
  `/etc/apparmor.d/local/qpdf` (nur `/dev/shm/johm-archiv-*`, nur eigene Dateien), lädt das Profil neu und nimmt den
  Block beim Rollback heraus. Ein von Hand gesetzter gleicher Block wird erkannt.
- **Grund im Protokoll (J130 (33)):** bei einem Fehler von qpdf die letzte Zeile seiner Meldung, ohne Pfade.

## 0.10.129 (2026-12-09)

Nur offline geprüft. Neue Abhängigkeit: **`qpdf`** (`apt install qpdf`) – ohne qpdf stellt „Versenden“ nichts bereit.

- **Versand als eine verschlüsselte PDF statt ZIP (J130, versand V17, V17a–d):** alle gewählten Dokumente in einer PDF;
  diagonal ganz leicht das Wasserzeichen „Bereitgestellt von <Praxis> am <Datum> für <Name> · Vorgang <Nummer>“; unten
  auf jeder Seite die vollständige SHA-256 der Originaldatei, aus der die Seite stammt („Dokument j von m, Seite k von
  l“); Titel, Autor, Betreff (Vorgang) und Stichwörter in den Eigenschaften; AES-256 mit einem eigenen Passwort je
  Sendung, ohne Einschränkungen (Drucken, Kopieren, Vorlesen erlaubt). Das Passwort steht nur im Ergebnis des Dialogs,
  nirgends gespeichert. Über 50 MB nummerierte Teile („Dokumente Teil i von n.pdf“, „Teil i von n“ im Wasserzeichen),
  derselbe Abrufcode und dasselbe Passwort; Mail und Abholschein nennen alle Teile.
- Vermerk je Teil im Protokoll: Vorgang, Teil, Paket, SHA-256 des Teils und der Originale – ohne Person, Link, Code,
  Passwort.
- Prüfsummen der Dateien beim Holen jetzt vollständig (J127 (38 i)).

## 0.10.128 (2026-12-08)

J138 Nachtrag 20:32. Nur offline geprüft (erfundene Daten). Cache-Schlüssel der Seite: `?v=archiv-25`.

- **Zeitleiste ragt nie aus dem Fenster:** Am Fensterrand ist sie so hoch wie der sichtbare Teil unter ihrem oberen Rand und
  wächst beim Scrollen mit, bis sie oben anliegt; die Punkte rücken mit.
- **Farbige Punkte der Akte wieder sichtbar:** Stilangaben über das CSSOM statt als `style`-Attribut, das die
  Sicherheitsregel der Seite sperrt (Meldung „style-src-attr“ in der Browserkonsole).

## 0.10.127 (2026-12-08)

J138 Nachtrag 20:11/20:12 und J132 Nachtrag 20:17 gebaut. Nur offline geprüft (erfundene Daten). Cache-Schlüssel der Seite:
`?v=archiv-23`.

- **Zeitleiste mit Schieberegler aus Nextcloud Memories:** `quelle/zeitleiste.js`, übertragen und angepasst aus
  `src/components/ScrollerManager.vue` von Memories (github.com/pulsejet/memories, Stand `6d8da89`, Varun Patil und
  Mitwirkende, AGPL-3.0; diese Datei deshalb `AGPL-3.0-only`). Ein Punkt je Monat, Jahreszahlen ohne Überlappung, Lage nach
  der Zahl der Einträge davor; Strich für die aktuelle Stelle; Datumsschild am Zeiger; Klicken und Ziehen scrollt stufenlos;
  Pfeile, Bild auf/ab, Pos1, Ende; mit Touch ein runder Griff. Ersetzt alle drei Jahresleisten (Kacheln/Liste/Zeitachse am
  Fenster, Akte-Zeitachse und Akte-Dokumente im Kasten); die Quartale beim Überfahren entfallen. Schwach sichtbar statt
  ausgeblendet. Nennung auch in `README.md`.
- **Abstand umschaltbar** (J138 Nachtrag 20:25): Knopf unten in jeder Zeitleiste, „≡“ nach Anzahl (Vorgabe) oder „◷“ nach
  Zeit (logarithmisch, jüngere Jahre breiter); gilt für alle Leisten der Seite bis zum Neuladen, nichts gespeichert. Die
  Jahreszahl steht am Anfang ihres Jahres (Memories setzt sie an das Ende). Cache-Schlüssel jetzt `?v=archiv-24`.
- **Chatantwort mit Markdown:** Absätze, Aufzählungen, nummerierte Listen, Überschriften, fett und Code werden dargestellt,
  Belege bleiben Knöpfe; nur Elemente, kein Markup aus dem Text. „Kopieren“ ohne Sternchen.

## 0.10.126 (2026-12-08)

Leistung der Texterkennung (J127 (30) Nachtrag). Nur offline geprüft.

- **Seitenbilder mit fester längster Kante statt dpi:** `pdftoppm -scale-to` mit der Kante einer A4-Seite bei der gewünschten
  Auflösung (300 dpi → 3508 px, 150 dpi → 1754 px) für Texterkennung, Ansehen-PDF und Versand. Eine mit 72 dpi abgelegte
  Scanseite wurde bisher bei 300 dpi zu 10334 × 14617 Pixeln (gemessen: 151 Mio. Pixel, zehnmal so lange; im Betrieb über 40 s
  und über 400 MB je Seite), jetzt zu 2480 × 3508. A4-Seiten bleiben wie bisher. Parallel liefen schon so viele Seiten wie Kerne.

## 0.10.125 (2026-12-08)

J138 (2) nach Rückmeldung geändert. Nur offline geprüft (erfundene Daten). Cache-Schlüssel der Seite: `?v=archiv-21`.

- **Zeitleiste neben Kacheln, Liste und Zeitachse ganz wie Memories:** schmale Jahresleiste am Rand, beim Scrollen stehend,
  das sichtbare Jahr markiert; Klick springt, beim Überfahren die Quartale mit Anzahl (Klick springt zum ersten Dokument).
  Dreiecke und Filtern nach Zeitraum entfallen.
- **Höhe logarithmisch** (1 + log2 n) in allen Jahresleisten, auch in der Akte.
- **Kästen der Akte zeigen, dass es weitergeht:** weicher Rand unten und Knopf „▼ noch n Dokumente/Einträge“ (blättert
  um eine Kastenhöhe), am Ende weg; Scrollleiste immer sichtbar, Rand deutlicher. Cache-Schlüssel jetzt `?v=archiv-22`.

## 0.10.124 (2026-12-08)

J138 gebaut. Nur offline geprüft (erfundene Daten). Cache-Schlüssel der Seite: `?v=archiv-20`.

- **Filter in einer Zeile:** Volltext, Art, von/bis, Typ, Zurücksetzen, Ansichten, „Chat mit John“ und Sortieren in einem
  Kasten; die Seite ist bis 1800 px breit.
- **Zeitleiste rechts** (Kacheln, Liste, Zeitachse): Jahre und Quartale mit Dreieck aufklappbar, im Quartal die Dokumente
  (Klick springt zur Kachel); Klick auf Jahr oder Quartal zeigt nur diesen Zeitraum, „Zeitraum aufheben“ hebt es auf.
- **Akte:** Zeitachse der Kartei und Dokumente aus dem Praxisarchiv je in einem Kasten mit eigener Scrollleiste und
  stehender Überschrift, daneben eine Jahresleiste wie Nextcloud Memories (springt im Kasten). Diagnosen nie höher als
  „Akte im Überblick“, lange Zeilen mit „…“, voller Text beim Überfahren. Diagnosen lesbar: `Z25.1G{…},` → „Z25.1 G …“.
- **Chat oben**, volle Breite, in allen Ansichten.
- **Beim Klingeln** (genau eine Person zur Nummer): Liste, Dateien und Kachel-Vorschauen in einen Vorrat (eigene Sitzung,
  nur Arbeitsspeicher, 180 s); die Seite, die die Person wählt, übernimmt ihn und macht den Rest.

## 0.10.123 (2026-12-08)

J137 gebaut. Nur offline geprüft (erfundene Daten).

- **Name im Kalender immer „Nachname, Vorname“ (J137):** VisitPlan-Titel `Code: Nachname, Vorname; Vermerk`, die
  VisitPlan-Felder getrennt; in Raster-Kalendern „RESERVIERT für Nachname, Vorname · …“ und beim Buchen „Titel
  Nachname, Vorname“. `vp_split` nimmt ein Komma als „Nachname, Vorname“, sonst das letzte Wort samt Namensvorsatz (von,
  van, de, zu, vom, zur, ten, ter, der, den) als Nachnamen; Titel (Dr., Prof., med. …) entfallen. Gilt auch beim Chat-
  Eintrag und beim Nachtragen von Telefon und SMS.
- **Spiegel zuerst:** Ist die Absenderin im Spiegel sicher erkannt und der Wunsch für sie selbst, kommt der Name mit
  Namensvorsatz aus dem Spiegel (`stamm.calendar_name`); er steht im Angebot (`cal_name`) und gilt beim Reservieren,
  beim Buchen beider Hälften und beim Nachtragen. Für eine andere Person (Tochter …) oder ohne sicheren Treffer: der
  Name aus der Mail. Das Protokoll nennt nur `Kalendername: quelle=spiegel|mail`.
- **Suche nach dem Namen** findet weiter jede Reihenfolge (ganze Wörter im Titel); Kontaktdaten und Absage erkennen
  einen gebuchten Eintrag in alter und neuer Form.

## 0.10.122 (2026-12-08)

J134 gebaut. Nur offline geprüft (erfundene Mails). Zwischenspeicher der Seite: `?v=runden-6`.

- **Grund eines Doppeltermins im Kalender (J134):** Ist ein Wunsch ein Doppeltermin, steht der Vermerk im Termin in
  einer Zeile mit dem Haken: „☐ Doppeltermin  Grund: …“ (Vorgabe des Verantwortlichen: „einfach in eine zeile,
  doppeltermin reicht grund: … nen mouse hover gibt details raus“); Erklärungen nur im Tooltip. Sonst bleibt er, wo er war. Ist das Feld leer, holt die Seite einen
  Vorschlag (`double-reason`): ein wörtlicher Zusatz aus der Mail ohne Modell, sonst ein Stichwort des Sprachmodells aus
  der geöffneten Mail und den Mails von und an dieselbe Adresse der letzten vier Tage vor ihrem Eingang (alle Ordner wie
  J106, höchstens zehn Mails, 6.000 Zeichen). Jedes Wort muss im Verlauf stehen; Namen, Ziffern und mehr als drei Wörter
  oder 40 Zeichen werden verworfen (`DOPPEL_GRUND_OHNE_BELEG`). Die Plätze erscheinen sofort, das Feld füllt sich nach.
  Was die MFA tippt, bleibt beim Umschalten des Hakens stehen; ein Vorschlag von John verschwindet ohne Haken.

## 0.10.121 (2026-12-08)

Nur offline geprüft (Spiegel und Telefonanlage als Stellvertreter; im Browser mit erfundenen Daten). Zwischenspeicher
der Seite: `?v=archiv-19`. Braucht die Kartei im Spiegel (0.10.120); der Anruf-Tab zusätzlich den Abschnitt `anruf` in
`kalender.json` und `/etc/nopaper-mail/anruf-ami.pw` – ohne beides zeigt er „Telefonanlage nicht eingerichtet“.

- **Ansicht „Akte“ (J135):** vierter Knopf in der Ansichtsleiste. Oben die Zeitachse der Kartei (neueste zuerst, nach
  Monat, mit Archivdokumenten dazwischen), darunter Diagnosen und das Raster Bereiche × Jahre (neueste links,
  umschaltbar auf Quartale); ein Klick filtert die Zeitachse. Einträge mit Verweis auf das Praxisarchiv zeigen beim
  Darüberfahren die erste Seite des Dokuments, wenn es am selben Tag genau eines mit dieser Beschreibung gibt.
  Neue Einstellungen `archiv.kartei_bereiche` und `archiv.kartei_archiv`.
- **Anruf-Tab (J136):** `/johm/archiv/?anruf=21` verfolgt über die Asterisk-Schnittstelle der Telefonanlage (nur
  lesend) die Anrufe der Nebenstelle 21. Beim Klingeln „Anruf klingelt“ ohne Namen und die Kartei wird vorbereitet;
  nimmt diese Nebenstelle an, erscheint die Akte der anrufenden Person; nach dem Auflegen bleibt sie stehen; im
  Hintergrund wird der Tab geleert. Bei geteilter Nummer eine Auswahl, bei unbekannter nur die Nummer.

## 0.10.120 (2026-12-08)

Nur offline geprüft (Spiegel und Modell als Stellvertreter; im Browser mit erfundenen Daten). Zwischenspeicher der Seite:
`?v=archiv-18`. Braucht im Spiegel die Tabelle `kartei` und `SELECT` darauf für `spiegel_johm`; ohne sie arbeitet der
Chat wie in 0.10.119 und sagt es.

- **Kartei im Chat mit John (J133):** Beim Öffnen des Chats lädt johm die Kartei der gewählten Person aus dem Spiegel
  in die Sitzung (nur Arbeitsspeicher, beim Verlassen weg). John bekommt alle Einträge, die Diagnosen je Diagnose
  einmal mit Zeitraum und Anzahl, und belegt mit „K12“; ein Klick zeigt den Eintrag in einem kleinen Fenster. Über
  dem Chat steht der Stand der Kartei, mit Hinweis, wenn er älter als zwei Tage ist oder die Kartei fehlt.
- **Platz im Kontext:** Kartei, Dokumentliste, Auszüge und Verlauf zusammen höchstens 70 000 Zeichen, damit alles mit
  Anweisung und Antwort in die festen 32768 Token passt (J19). Zu große Akten: erst Verwaltungseinträge je Quartal
  zusammengefasst (Einstellung `archiv.kartei_knapp`), dann die ältesten Einträge weggelassen, mit Hinweis.
- **Neue Einstellungen** im Abschnitt `archiv` von `kalender.json`: `kartei` (Vorgabe an), `kartei_diagnosen`,
  `kartei_knapp`.

## 0.10.119 (2026-12-08)

Nur offline geprüft (Modell als Stellvertreter; im Browser mit erfundenen Daten). Zwischenspeicher der Seite:
`?v=archiv-17`.

- **Chat mit John über das Archiv einer Person (J132):** Knopf „Chat mit John“ auf `/johm/archiv/`, Spalte neben der
  Dokumentliste (auf dem Handy darunter). John findet Dokumente, fasst zusammen, beantwortet Fragen zu Befunden und
  entwirft Antworten; jede Aussage mit Beleg „D3 S2“, ein Klick öffnet das Dokument an der Seite. Modell `qwen3.8:27b`
  über Ollama mit festem Kontext 32768 (J19), eine Frage nach der anderen, Antwort Stück für Stück. Nichts davon in
  Open WebUI; Fragen und Antworten nur im Arbeitsspeicher der Sitzung, beim Verlassen weg.
- **Text je Seite in der Schreibweise des Dokuments** in der Sitzung (Textschicht und Texterkennung), damit der Chat
  Seiten belegen und richtig zitieren kann; die Suche bleibt unverändert.

## 0.10.118 (2026-12-08)

Nur offline geprüft (SMTP, IMAP, Spiegel und `segno` als Stellvertreter; im Browser mit erfundenen Daten, auch die
Druckansicht). Zwischenspeicher der Seite: `?v=archiv-16`. Voraussetzung für den QR-Code: `python3-segno` (auf `llm`
installiert).

- **Link per Mail direkt aus johm (J131 (1), (8)–(10)):** im Ergebnis des Versands und bei „Link und Code anzeigen“
  Mailadresse (Vorschlag aus der Kartei, Hinweis bei Abweichung), „Senden“ aus dem ersten Postfach des Kontos, Kopie
  in dessen „Gesendet“; die Mail enthält nie den Code.
- **Abholschein drucken (J131 (3), (5), (11), (12)):** Kopf aus `/johm/admin`, Anrede „Guten Tag Vorname Nachname“,
  derselbe Text wie die Mail, Link als Text und QR-Code, Code und Frist; nur im Browser gedruckt, danach geleert.
- **Code per SMS:** Knopf vorgesehen, ohne Funktion (J131 (2)).
- **Vorlage „Dokumente versenden“** unter `/johm/admin` → „Mailvorlagen“ (Betreff, Text); **Kopf des Abholscheins**
  unter „Versand“.

## 0.10.117 (2026-12-08)

Nur offline geprüft (im Browser mit erfundenen Daten; AppArmor-Teil des Installers in bash mit Testdateien). Die
Ergänzung für AppArmor ist auf `llm` von Hand geprüft (`PDF/A: True`).

- **Länge des Codes einstellbar (J130 (30)):** `/johm/admin` → „Versand“ → „Länge des Codes“, 8 bis 32, Vorgabe 12,
  mindestens so viele Zeichen wie gewählte Zeichenarten; gilt für neue Pakete.
- **Installer setzt die AppArmor-Ergänzung für Ghostscript (J130 (31)):** markierter Block in `/etc/apparmor.d/local/gs`
  (nur `/dev/shm/johm-archiv-*`), Profil neu geladen; ein von Hand gesetzter Block wird erkannt, fremde Zeilen bleiben;
  `--rollback` entfernt den Block.

## 0.10.116 (2026-12-08)

Nur offline geprüft (Ghostscript als Stellvertreter, LibreOffice echt; im Browser mit erfundenen Daten). Zwischenspeicher
der Seite: `?v=archiv-15`.

- **Versand als PDF/A (J130 (20)–(29)):** jedes Dokument geht als eine PDF/A-2b ins Paket – Bilder (auch DICOM und Fax),
  Word und andere Bürodateien, Text und vorhandene PDF; Bildserien in eine PDF je Dokument. Ghostscript im RAM-Ordner.
- **Prüfung vorab:** Beim Öffnen von „Versenden …“ wandelt johm um und nennt, wie viele Dokumente bereit sind und
  welche sich nicht umwandeln lassen; diese gehen nicht mit und stehen auch im Ergebnis. Ohne ein einziges Dokument
  wird nichts bereitgestellt.
- **Fehler behoben:** Ein unlesbares Bild hätte den ganzen Versand abgebrochen; jetzt fehlt nur dieses Dokument.

## 0.10.115 (2026-12-08)

Nur offline geprüft (im Browser mit erfundenen Daten, Liste mit neuen Kennungen nach dem Wählen). Zwischenspeicher der
Seite: `?v=archiv-14`.

- **Fehler behoben (J130):** „Paket bereitstellen“ meldete „Die Auswahl passt nicht zur Liste dieser Person“, wenn die
  Liste nach dem Wählen neu geladen worden war (neue Sitzung nach Neustart, Frist oder Mitternacht, anderer Zeitraum).
  Der Archiv-Dienst vergibt bei jeder Abfrage neue Kennungen; die Auswahl übernimmt jetzt die der aktuellen Liste.
  Steht ein gewähltes Dokument in keiner Liste der Sitzung mehr, sagt die Meldung, dass die Auswahl neu zu wählen ist.

## 0.10.114 (2026-12-08)

Nur offline geprüft (Gokapi und Spiegel als Stellvertreter, im Browser mit erfundenen Daten). Zwischenspeicher der
Seite: `?v=archiv-13`. Einrichtung: `kalender.json` Abschnitt `versand` mit `adresse`, Schlüssel in
`/etc/nopaper-mail/versand-johm.key`, Tabelle `versand` im Spiegel (J130 Umsetzung).

- **Versenden über den Versanddienst (J130):** Knopf „Versenden …“ in der Auswahl zum Versand; johm packt die gewählten
  Dokumente unverändert in eine ZIP, erzeugt einen Code mit 12 Zeichen, lädt mit einem Aufruf zu Gokapi hoch, vermerkt
  Kennung, Link, Code und Fristablauf im Spiegel und zeigt Link und Code im Dialog.
- **Gültige Pakete erneut anzeigen (J130 (18)):** Liste unter der Auswahl, „Link und Code anzeigen“.
- **Einstellungen „Versand“ in `/johm/admin` (J130 (3)):** Downloads je Paket, Tage, Zeichenarten des Codes.
- **Sperre für gültige Codes in Mails (J130 (11), (15)):** Antworten und Weiterleitungen mit einem gültigen Code werden
  nur nach der Eingabe `JA!` gesendet.

## 0.10.113 (2026-12-08)

Nur offline geprüft (im Browser mit erfundenen Daten). Zwischenspeicher der Seite: `?v=archiv-12`.

- **Vergrößerung beim Überfahren (J127 (47)):** wie paperless erscheint nach einer halben Sekunde über dem
  Vorschaubild die erste Seite groß daneben; nur mit Maus, verschwindet beim Verlassen, Scrollen und mit Esc, fängt
  keine Klicks ab.

## 0.10.112 (2026-12-08)

J128 und J129 gebaut. Nur offline geprüft (erfundene Mails). Zwischenspeicher der Seite: `?v=runden-4`.

- **„Muss verschieben“ ist eine Absage (J128 (1)):** „ich muss meinen Termin am … verschieben“, „müsste … verlegen“
  ohne Vorbehalt teilt die Verlegung in eine Absage und einen neuen Wunsch wie „kann nicht“ (J59, J122); der alte
  Termin wird sofort freigegeben. Datum und „Dr.“ im Satz zählen nicht als Satzende; eine Frage („Muss ich den Termin
  verschieben?“) zählt nicht.
- **Englisch (J128 (2)):** „have to / need to / must move · reschedule · postpone · cancel“, „can't make it“,
  „cannot come / attend“, „won't be able to“, „unable to“ wie die deutschen Wörter; Vorbehalt auch mit „maybe“,
  „perhaps“, „unless“, „if not“, „otherwise“; „do not cancel“ ist keine Absage. Die Prüfung beim Eingang liest solche
  Mails im Hintergrund.
- **Termin heute oder morgen (J128 (3)):** Jede Verlegung ohne Vorbehalt gibt einen solchen Termin sofort frei; die
  Anzeige sagt „Abgesagt und im Kalender freigegeben: … (Termin heute/morgen).“ bzw. „(Absage in der Mail).“. Im
  Hintergrund wird eine Verlegungsmail gelesen, wenn sie den Tag des Eingangs oder den nächsten nennt.
- **Ablage trotz Angaben zur Person (J129):** Geburtsdatum (auch „geb.“, „*“), Anschrift (Straße mit Hausnummer,
  Postleitzahl und Ort), Versichertennummer, Telefon, Mailadresse, „Patientin:“, „für meine Tochter …“ und die Namen
  aus dem Namensfeld, dem gebuchten Termin und der Kartei zählen nicht als weiteres Anliegen. Die Grenze von 160
  Zeichen gilt ohne diese Angaben, auch für die Absage auf die Buchungsbestätigung und die nachgereichte Nummer.
- **Archiv: Dienst nicht erreichbar schnell und klar melden** (J127 (46), archiv A26, 2026-12-08): Verbindungsaufbau höchstens 5 s, Satz „Archiv-Dienst auf rds-a nicht erreichbar“ mit „Erneut versuchen“, Vorab-Holen hält an; Fristen für Antworten bleiben.

## 0.10.112 (2026-12-08)

Nur offline geprüft. Passt zu Archiv-Dienst 0.4.3 (läuft auch mit 0.4.2). Zwischenspeicher der Seite: `?v=archiv-11`.

- **Archiv-Dienst nicht erreichbar (J127 (46)):** Verbindungsaufbau höchstens 5 s statt bis zu 60 s; die Seite sagt
  „Der Archiv-Dienst auf rds-a ist nicht erreichbar“ mit „Erneut versuchen“; antwortet er zu langsam, „antwortet nicht
  rechtzeitig“. Die Fristen für Antworten bleiben (Liste 60 s, Datei 120 s).
- Das Vorab-Holen hält bei einem Ausfall an, statt jede Datei einzeln warten zu lassen; „Erneut versuchen“ holt die
  fehlenden Dateien nach.
- Protokoll unterscheidet `NICHT_ERREICHBAR` und `ZEITUEBERSCHREITUNG` statt nur `URLError`.

## 0.10.111 (2026-12-08)

Nur offline geprüft (im Browser mit erfundenen Daten). Zwischenspeicher der Seite: `?v=archiv-8`.

- **Kachelansicht wieder ein lückenloses Raster (J127 (42)):** keine Jahres- und Monatszeilen mehr in „Kacheln“; sie
  gelten nur in „Liste“ und „Zeitachse“. Die Sprungleiste springt in den Kacheln zur ersten Kachel des Zeitraums.
- Hervorgehobenes Jahr in der Sprungleiste nach dem ersten mindestens halb sichtbaren Dokument.
- **Art-Chips wie Tag-Filter in paperless (J127 (43)):** mehrere wählbar, gewählte in der Farbe der Art mit „×“;
  „Filter zurücksetzen“ leert auch die Chips und ist nur gefüllt, solange ein Filter wirkt; Klick auf das Etikett
  einer Kachel setzt den Filter seiner Art. Zwischenspeicher der Seite damit `?v=archiv-9`.
- **„× Auswahl leeren“ im Kopf der Auswahl zum Versand (J127 (44)):** hinter der Anzahl, nur bei einer Auswahl.
- **Sprungleiste direkt neben der Dokumentliste (J127 (45))** statt am Fensterrand; bleibt beim Scrollen stehen, nur
  solange die Liste zu sehen ist. Zwischenspeicher der Seite damit `?v=archiv-10`.

## 0.10.110 (2026-12-08)

Nur offline geprüft. Passt zu Archiv-Dienst 0.4.2. Zwischenspeicher der Seite: `?v=archiv-6`.

- **Kein Flackern mehr (J127 (38 a)):** Der Fortschritt im Hintergrund ändert nur noch die Zeile oben und die eine
  Kachel, deren Vorschau neu ist (`api/volltext` mit `seit`, Antwort `geaendert`); Kacheln werden wiederverwendet,
  ihre Bilder nicht neu geladen. Die ganze Liste baut sich nur nach einer Handlung der MFA neu auf.
- **Texterkennung je Seite parallel (38 b):** jede Seite eine eigene Aufgabe im Pool der Texterkennung (Seitenbild und
  Tesseract zusammen), statt alle Seitenbilder einer Datei nacheinander.
- **Titel (38 c):** Beschreibung, sonst Freitext, sonst „Art · Datum“; Freitext wie „['KV-PAP I']“ lesbar.
- **Kacheln (38 d)–(38 f), (38 i), (38 j):** „wird geladen …“ mit Format, Jahreszeilen bei Sortierung nach Datum,
  Art-Chips mit Anzahl als Schnellfilter, „gleiche Datei wie …“ für doppelt abgelegte Dateien (SHA-256 im RAM; „Alle“
  wählt davon nur eine), „Treffer im Text“, wenn das Wort nur im erkannten Text steht.
- **Vorschau-Dialog (38 g):** Klick ins linke oder rechte Drittel blättert (Pfeil beim Überfahren), Wischen und
  Pfeiltasten auch; nach der letzten Seite das nächste Dokument. Darunter Titel, Datum, „Seite i von n“ und
  „Dokument j von m“; „Zum Versand“ (Leertaste), Klick in die Mitte vergrößert, Mausrad zoomt, Vollbild.
- **Personen der Sitzung (38 h)** als Leiste unter der gewählten Person; ein Klick wechselt sofort.
- **Tastatur (38 k):** `/` in die Suche der Dokumente, Pfeiltasten durch die Kacheln, Enter Vorschau, Leertaste Versand.
- **Zeitachse (J127 (39)–(41)):** Umschalter „Kacheln · Liste · Zeitachse“; Zeitachse mit senkrechter Linie, Punkt in
  der Farbe der Art und Tag links; Zwischenzeilen je Jahr und Monat in allen Ansichten; Sprungleiste der Jahre am
  rechten Rand (Monate klappen beim Überfahren auf, springt auch auf die andere Hunderterseite; auf dem Handy eine
  Zeile über der Liste). Zwischenspeicher der Seite damit `?v=archiv-7`.
- **Behoben vor dem Merge:** fehlendes Blättern (Liste blieb leer), Vorschaubilder blieben bei „wird geladen …“,
  versteckte Leisten erschienen leer, weiße Schrift auf Chips und Personenleiste.

## 0.10.109 (2026-12-08)

Nur offline geprüft (mit LibreOffice und pdfunite). Passt zu Archiv-Dienst 0.4.2.

- **Word und Bürodateien (J127 (35)):** sofort als Text in Vorschau und Ansicht; mit LibreOffice auf llm im
  Hintergrund originalgetreu als PDF (Datei nur kurz in einem Ordner unter `/dev/shm`). LibreOffice nachinstallieren:
  `apt install libreoffice-writer-nogui libreoffice-calc-nogui`.
- **Dokumente aus mehreren Dateien (J127 (36)):** große Vorschau blätterbar über alle Seiten aller Dateien;
  „Ansehen“ zeigt alle in einer PDF; „Herunterladen“ liefert ein ZIP aller Originaldateien.
- **„Im Praxisarchiv nicht lesbar“ (J127 (37))** statt „nicht erreichbar“; solche Dateien werden nicht erneut
  angefragt.

## 0.10.108 (2026-12-08)

- **Fehler behoben (J127 (23)):** Der Zähler „Dateien werden geladen“ blieb stehen, wenn ein Klick eine Datei vor dem
  Vorab-Holen geholt hatte oder eine Datei im Archiv nicht lesbar war; solche Dateien bekamen keinen Volltext und keine
  Hintergrund-Vorschau. Jetzt wird jede Datei genau einmal gezählt und verarbeitet.

## 0.10.107 (2026-12-07)

Nur offline geprüft. Passt zu Archiv-Dienst 0.4.0 (A23), setzt ihn aber nicht voraus.

- **Fehler behoben (0.10.105, 0.10.106):** Wächter und Seitenauslieferung der Archiv-Seite fehlten nach einem Umbau;
  johm wäre nicht gestartet, die Installationsprüfung hätte die Installation abgebrochen. Neuer Test prüft das Modul
  vollständig.
- **Abgelaufene Kennungen selbst erneuern (J127 (34)):** Nach einem Neustart des Archiv-Dienstes fragt johm die Liste
  einmal neu ab und holt die Datei mit der neuen Kennung; Vorschau, Ansehen, Herunterladen und Vorab-Holen laufen
  weiter. In einem Tab steht ein Satz statt JSON.

## 0.10.106 (2026-12-07)

- **Archiv: erst die Vorschauen, dann der Volltext (J127 (33)):** Kachel-Vorschauen aller Dateien zuerst, dann große
  Vorschauen und Ansehen-PDF, erst danach die Texterkennung; Vorschauen einer weiteren Person gehen einer laufenden
  Texterkennung vor.

## 0.10.105 (2026-12-07)

Nur offline geprüft.

- **Vorschauen im Hintergrund (J127 (31)):** Kachel- und große Vorschau sowie die Ansehen-PDF entstehen nach dem
  Holen in einem eigenen Thread-Pool; ein Klick zeigt sofort das Richtige. Der Dialog der großen Vorschau leert das
  alte Bild und zeigt „Vorschau wird erstellt …“ (vorher kam das richtige Bild erst beim zweiten Klick).
- **Letzte Formate (J127 (32)):** abgeschnittene JPEG werden angezeigt, so weit sie reichen; Textdateien mit
  Vorschau und Ansicht im passenden Zeichensatz; Word-Dateien mit Hinweis und Volltext; Unlesbares wird je Sitzung nur
  einmal versucht.

## 0.10.104 (2026-12-07)

Nur offline geprüft. Setzt Archiv-Dienst 0.3.0 voraus (bis zu 1000 Dokumente je Antwort).

- **Alle Bildformate (J127 (28)):** Format am Inhalt erkannt; Ultraschall im DICOM-Format (im Archiv als TIFF geführt)
  bekommt Vorschau und Ansicht; Faxbilder (CCITT G4) notfalls verlustfrei über eine PDF im Speicher. „Ansehen“ zeigt
  jedes Bild als PDF im Browser; „Herunterladen“ liefert weiter das Original. Unlesbares nennt im Protokoll nur die
  Formatkennung (erste 4 Bytes).
- **Alle Dokumente, Seiten zu 100 (J127 (29)).**
- **Texterkennung (J127 (30)):** alle Seiten ohne Textschicht mit Tesseract `deu`, so viele gleichzeitig wie Kerne,
  im eigenen Thread-Pool; der Volltext findet damit auch gescannte Befunde. Fortschritt auf der Seite.

## 0.10.103 (2026-12-07)

Nur offline geprüft.

- **Archiv: alles im Arbeitsspeicher, solange die Seite offen ist (J127 (22)–(27)):** Wählt die MFA eine Person, holt
  johm alle Dateien parallel vorab; Vorschau, Ansehen und Herunterladen kommen danach ohne Wartezeit aus dem Speicher,
  auch beim Zurückwechseln auf eine frühere Person. Volltext aus PDF mit Textschicht; das Textfeld sucht in
  Beschreibung, Freitext und Volltext. Beim Verlassen der Seite, nach 2 Minuten ohne Lebenszeichen, um Mitternacht, bei
  Abmeldung und beim Neustart wird alles verworfen. Obergrenzen `speicher_sitzung_mb` und `speicher_gesamt_mb`.
- Enthält 0.10.102 (sechs Vorschauen gleichzeitig), das mit #169 nicht in `main` angekommen war.

## 0.10.102 (2026-12-07)

- **Archiv schneller (archiv A21):** bis zu sechs Vorschauen gleichzeitig, passend zu den Threads des Archiv-Dienstes
  0.2.0. Eine Vorschau, die nicht entsteht, nennt im Protokoll die Fehlerart (nie Inhalt oder Kennung).

## 0.10.101 (2026-12-07)

Nur offline geprüft.

- **Menüpunkt „Archiv“ (J127):** neue Seite `/johm/archiv/`, Link „Archiv“ in der Kopfzeile. Ein Suchfeld über den
  Spiegel (Name, Vorname, Namensvorsatz, Geburtsdatum auch als `120384`, Jahr, `patid_ext`, Mailadresse; Wortanfänge
  mit Leerzeichen oder Komma, z. B. „mus, e“), Treffer aufklappend direkt darunter mit Ampel, Pfeiltasten, Enter und
  Esc; dezent Versicherung, letzter Besuch und Schein im Quartal (J121). Darunter die Dokumente der Person aus dem
  Archiv-Dienst als Kacheln oder Liste im Stil von paperless-ngx: Art als Etikett, Beschreibung als Titel, Freitext,
  Datum der Ablage, Dateityp, Seiten, Vorschau der ersten Seite (nur im Arbeitsspeicher erzeugt), Ansehen, größere
  Vorschau, Herunterladen (unverändert). Filter Beschreibung und Freitext, Art, Zeitraum, Dateityp; Sortierung.
  Auswahl zum Versand nur im Browser, geleert beim Wechsel der Person; versendet wird nichts.
- **Einrichtung:** `kalender.json` Abschnitt `archiv` mit `adresse` (https) und optional `ca_datei`; Token in
  `/etc/nopaper-mail/archiv-johm.token` (root, 0600), der Installer übergibt es als Credential `archiv-johm`. Ohne
  beides zeigt die Seite „Archiv nicht eingerichtet“. Kein neuer Leser des Spiegels, keine neue Spalte.
- **Nicht gebaut:** Volltext-Index (J127 (20), Ort, Umfang und Texterkennung offen).

## 0.10.100 (2026-12-07)

Nur offline geprüft.

- **Farben aus VisitPlan:** Ein Platz ohne eigene Farbe bekommt die Farbe seiner Terminart aus VisitPlan (passend zum
  Raster), erst danach die Farbe des Kalenders. Ärztinnen mit eigenen Rastern sind so in johm so unterscheidbar wie im
  Kalender. Vorgabe 2026-12-07: nach VisitPlan sollten Eintrags- und Terminartfarbe bis auf Ausnahmen gleich sein; die
  Farbe des Eintrags geht vor.
- **Johns drei Vorschläge im Wunschzeitraum (J113 (6)):** Zuerst innerhalb des Zeitraums, den die Person gewünscht hat
  (verschiedene Wochen, sonst erster, mittlerer und letzter Tag); erst wenn dort zu wenig frei ist, über den ganzen,
  ab Runde 2 erweiterten Suchzeitraum.

## 0.10.99 (2026-12-07)

Fehlerbehebung zu J119. Nur offline geprüft.

- **Raster vor Kalender:** Ein Raster, das in `/admin` genau einer Ärztin zugeordnet ist, nennt diese Ärztin, auch wenn
  der Platz in einem VisitPlan-Kalender einer anderen liegt. Befund 2026-12-07: Freie Plätze mit dem Raster einer Ärztin
  erschienen in johm als Plätze der anderen; John schien „nur bei einer Ärztin“ zu suchen. Raster ohne Zuordnung oder mit
  mehreren Ärztinnen: wie bisher entscheidet der Kalender.

## 0.10.98 (2026-12-07)

Rest von J113 gebaut (Freigabe „BAU!“). Nur offline geprüft.

- **Stammbehandlung in Runde 1 (J113 (1)):** Findet die Kartei die Person sicher, sucht Runde 1 bei der Ärztin oder dem
  Arzt aus der Kartei (Zuordnung über „Name in der Kartei“ in `/admin`, sonst über einen eindeutigen Nachnamen). Hat sie
  im Suchzeitraum keinen passenden freien Platz, sucht John bei allen und sagt es. Eine in der Mail genannte Ärztin, Akut
  und die eigene Suche der MFA gehen vor.
- **Ablehnung per Link mit Grund (J113 (2)):** Das Angebot hat neben „Keiner dieser Termine passt“ Links mit festem Grund:
  vormittags, nachmittags, später, früher und (nur in Runde 1) „gern auch bei einer anderen Ärztin“. Der Grund steht im
  Betreff (`[NO VM …]`) und wird ohne Sprachmodell ausgewertet; Freitext darunter liest John wie bisher. In der letzten
  Runde gibt es keine Gründe mehr. Alle Linktexte sind Vorlagen in `/admin`.
- **Drei Termine verteilt (J113 (6)):** John schlägt je Wunsch drei Termine aus verschiedenen Wochen vor (früheste,
  mittlere, späteste Woche) mit Knopf „Diese 3 wählen“; die MFA entscheidet.
- **Weitere Runde per Knopf (J113 (8)):** Nach der letzten Runde „Eine weitere Runde erlauben“; vermerkt werden nur
  Konto und Zeit.

## 0.10.97 (2026-12-07)

J113 Teile (a) bis (c) gebaut. Nur offline geprüft. Befund am selben Tag: Auf „Leider passt mir keiner davon. Besser
passen würde mir: der Freitag oder die Woche darauf“ schlug John einen Entwurf mit „… für Sie reserviert“, anderer
Ärztin ohne Hinweis und Rasterkürzel statt Terminart vor.

- **Der Verlauf zählt:** Eine Antwort auf Johns Angebot (im Mailverlauf oder mit dem Code im Betreff) übernimmt die
  Terminart aus dem früheren Angebot, wenn sie selbst keine nennt. Die Lesung bekommt die zuletzt angebotenen Termine als
  Hinweis der Praxis, damit „der Freitag“ oder „die Woche darauf“ sich auf sie bezieht. Schon angebotene Termine werden
  wie bisher nicht erneut vorgeschlagen.
- **Runden:** Runde 2 sucht bei allen Ärztinnen und Ärzten mit um vier Wochen erweitertem Zeitraum, Runde 3 bis zur
  Obergrenze für die MFA. Nach der letzten Runde schlägt John nichts mehr vor; die MFA sieht „Abstimmung abgeschlossen
  (3 von 3)“ und kann einen Abschlusstext einsetzen; die eigene Suche bleibt. Ein anderer Anlass oder eine Frist von
  30 Tagen beginnt die Zählung neu. In `/admin` unter Kalender einstellbar (Runden, Wochen, Tage).
- **Feste Texte:** Ab Runde 2 wird das Angebot nur aus Vorlagen gebaut (Anrede, Liste, Frist, Text der Runde, Gruß); ein
  vorher vom Sprachmodell geschriebener Entwurf wird nicht verwendet. Die Texte der Runden stehen in `/admin` →
  Mailvorlagen („Terminabstimmung in Runden“).
- **Noch nicht:** Ablehnung per Klick mit Grund (J113 (2)), Bindung an die Stammbehandlerin in Runde 1 (J113 (1)),
  Verteilen der drei Termine über den Zeitraum (J113 (6)), Knopf für eine weitere Runde (J113 (8)).

## 0.10.96 (2026-12-07)

J125 gebaut. Nur offline geprüft.

- **Keine Videosprechstunde in Mails:** Erster Entwurf und Antwortentwurf im Chat bieten keine Video- oder
  Online-Sprechstunde mehr an; ein Satz, der sie trotzdem nennt, wird aus dem Entwurf gestrichen. Fragt die Mail selbst
  nach Video, bleibt der Satz für die MFA stehen. Schon erzeugte Entwürfe bleiben, wie sie sind.

## 0.10.95 (2026-12-07)

J115 Schritt 1 gebaut. Nur offline geprüft.

- **Telefonnummer aus der Kartei:** Findet die Kartei genau eine sichere Person (Mailadresse, Vor- und Nachname gleich
  oder Telefonnummer) und hat der Spiegel für sie eine Nummer, fragt John nicht mehr nach dem Telefon: nicht im
  Antwortentwurf, nicht im Angebot; die Buchungsbestätigung fragt dann nur noch nach der SMS-Erinnerung. Der Spiegel
  ist die führende Quelle. johm liest dafür nur, ob es eine Nummer gibt, nicht welche.
- **Noch nicht:** die Nummer aus dem Spiegel in den gebuchten Termin übernehmen und der Hinweis an die MFA (J115 (4)–(6)).

## 0.10.94 (2026-12-07)

J122 und J123 gebaut. Nur offline geprüft.

- **Verlegung mit ausdrücklicher Absage (J122):** „muss … absagen“, „stornieren“ neben einer Bitte um Verlegung macht
  daraus eine Absage und einen neuen Wunsch (wie J59 bei „kann nicht kommen“). Die Absage wird sofort freigegeben, im
  Hintergrund wie beim Öffnen (J120 (4)); die Anzeige sagt „Abgesagt und im Kalender freigegeben“. Eine Verlegung ohne
  Absage, mit Vorbehalt oder mit „nicht absagen“ bleibt eine Verlegung; der alte Termin bleibt bis zum Senden.
- **Rezeptwunsch ohne Schein (J123):** Neue Vorlage „Rezept ohne Schein“ (`/admin` → Mailvorlagen). John setzt die
  vollständige Antwort in einen leeren Entwurf, sonst per Knopf neben der Ampel. Nur bei grüner Kartei, Kasse, kein
  Schein im Quartal, kein Terminwunsch, keine Schwangerschaft, eigene Behandlung, und wenn eine zweite kurze Lesung
  bestätigt, dass die Mail nur um ein Rezept bittet, ohne medizinische Frage und ohne weiteres Anliegen. In anderer
  Sprache übersetzt wie die übrigen Entwurfssätze. Gesendet wird von der MFA.

## 0.10.93 (2026-12-07)


Fehlerbehebung zu 0.10.92 (J121). Nur offline geprüft.

- **Rezeptwunsch in einer anderen Sprache:** Die Rezeptwörter werden auch in Johns deutscher Übersetzung gesucht, dazu
  „Medikation“ und englische Wörter (prescription, refill, referral, medication, medicine). Befund 2026-12-07: eine Mail
  in anderer Sprache bat um ein E-Rezept; die Schein-Zeile stand nur im Ampel-Hinweis, nicht vorn.

## 0.10.92 (2026-12-07)

Schein im Quartal in der Kartei (J121). Nur offline geprüft; braucht den erweiterten Spiegel (privates Repository) und
den zusätzlichen Spalten-GRANT für johm, sonst bleibt die Karte wie bisher.

- **Kartei-Karte mit Schein:** „Schein Q4/2026“, „…, Karte nicht gelesen“, „Kein Schein in Q4/2026 (zuletzt …)“ oder
  „Privat“; nur bei genau einer gefundenen Person.
- **Rezept, Verordnung, Überweisung oder Medikament im eigenen Text:** Die Schein-Zeile steht vorn und neben der Ampel;
  ohne Schein im Quartal mit dem Hinweis „Ohne Schein in diesem Quartal kein Kassenrezept: Karte einlesen lassen.“
- **Alter Spiegel:** Fehlen die Spalten oder das Leserecht, liest johm wie bisher und versucht es zehn Minuten nicht neu.

## 0.10.91 (2026-12-07)

Fehlerbehebung zu 0.10.89 (J119). Nur offline geprüft (313 Tests).

- **Installationsprüfung angehalten:** `johm-kalender-install.sh --check` meldete „Termintitel passen nicht zur Freigabeliste“, wenn eine Terminart ein Kürzel aus VisitPlan in anderer Schreibweise trug als das freie Raster (`AKUT:` gegen `akut:`). `/admin` und die Terminsuche vergleichen ohne Groß- und Kleinschreibung; die Prüfung tut das jetzt auch.
- **`/admin`:** Beim Übernehmen oder Hinzufügen eines Kürzels aus VisitPlan bleibt die Schreibweise eines vorhandenen Rasters erhalten.

## 0.10.90 (2026-12-07)

Absage neben einem neuen Wunsch (J120). Nur offline geprüft (312 Tests).

- **Absage ergänzt:** Schreibt eine Patientin, dass sie einen Termin an einem genannten Tag nicht wahrnehmen kann oder absagt, und bittet zugleich um einen neuen, und liest das Modell nur den neuen Wunsch, ergänzt johm die Absage selbst – ohne Modell, nur ohne Vorbehalt und mit genau einem Tag.
- **Tage ab Eingang der Mail:** „Dienstag, den 08.12.“ zählt ab dem Datum der Mail, nicht ab dem Lesen.
- **Kartei bei der Terminsuche:** Ist die Absenderin in der Kartei sicher gefunden, sucht johm ihren Termin auch mit Vor- und Nachnamen aus der Kartei.
- **Freigabe sofort**, wie bei jeder sicher gefundenen Absage (J41).

## 0.10.89 (2026-12-06)

VisitPlan als zusätzliche Quelle (J119). Nur offline geprüft (306 Tests), Seiten im Browser mit erfundenen Daten angesehen.

- **Planungsdaten von VisitPlan** ergänzen `/admin`: Behandler mit ihren Kalendern, Terminarten, Schließtage und ganztägige Abwesenheiten der Praxis. Was in `/admin` steht, geht vor; ist VisitPlan nicht erreichbar, arbeitet John mit `/admin` allein.
- **Ein Terminkalender je Behandler und Jahr:** Prüfen und Speichern lehnen zwei angehakte Terminkalender desselben Behandlers mit überschneidendem Jahr ab. Umgeschaltet wird durch Anhaken und Abhaken.
- **In VisitPlan-Kalendern entscheidet der Kalender, wem ein Platz gehört**, nicht das Raster.
- **Seiten:** Kalender aus VisitPlan gekennzeichnet; Behandler aus VisitPlan mit Verknüpfung und „Name in der Kartei“; Terminarten aus VisitPlan nach Versorgungsart gruppiert (`sKV:` zu `KV:`), neue übernehmen, einer Terminart hinzufügen oder ausblenden.
- **Behoben:** Kürzel mit Doppelpunkt aus VisitPlan („KV:“) wurden zu „KV::“, freie VisitPlan-Plätze damit nie angeboten. Der Prüfbericht zählt freie Plätze jetzt je Kalender statt je Kürzel.

## 0.10.88 (2026-12-06)

`/admin` mit Menü und Mailvorlagen (J114). Nur offline geprüft (299 Tests), Seite im Browser mit erfundenen Daten angesehen.

- **Menü:** Die Einstellungen sind in Bereiche gegliedert – Kalender, Terminarten, Ärztinnen und Ärzte, Nachrückliste, Mailvorlagen, System. Die Felder sind dieselben; gespeichert wird weiter alles mit einem Knopf.
- **Mailvorlagen:** Jeder deutsche Textbaustein der Mails von John und der Entwürfe der MFA ist sichtbar und änderbar, mit Vorschau aus erfundenen Daten und „Standard“ zum Zurücksetzen. Wirksam sofort nach dem Speichern.
- **Fest:** KI-Hinweis, lokale Verarbeitung, Rechtsgrundlage und Datenschutzlink werden immer angehängt und sind nicht änderbar.
- **Prüfung beim Speichern:** Jeder Platzhalter des Standardtexts muss bleiben, unbekannte Platzhalter und mehrzeilige Betreffzeilen werden abgelehnt.

## 0.10.87 (2026-12-06)

Nur Kartei. Nur offline geprüft (293 Tests).

- **Keine Ampel ohne Patientenbezug** (J112 Punkt 1): Eine Mail ohne Patientenbezug zeigte nach J118 eine Person, die über den Vornamen allein gefunden wurde. Ohne Patientenbezug fragt johm die Kartei jetzt gar nicht und zeigt keinen Punkt, auch nicht bei einem Treffer über die Adresse.

## 0.10.86 (2026-12-06)

Nur Kartei (J118). Nur offline geprüft (292 Tests).

- **Kartei über einen Namen** (J118): Passt kein voller Name, sucht johm den Nachnamen allein und dann den Vornamen allein. Genau eine Person mit diesem Nachnamen, aber der gelesene Vorname passt nicht (etwa ein Spitzname): gelb, mit dem Vornamen aus der Kartei neben dem gelesenen. Steht als Name nur ein Wort und passt genau eine Person: grün.
- Passen über einen Namen allein mehrere Personen, gilt das als kein Treffer; es werden keine fremden Personen aufgelistet.

## 0.10.85 (2026-12-06)

Nur Johp (johp 0.9.0, P23 und E88). Nur offline geprüft.

- **Johp:** Abgleich mit dem Stamm nach der Regel „genau eine Person ist sicher“; der Stamm liegt dafür je Abgleich im Arbeitsspeicher und wird danach verworfen. Einzelheiten in `johp/CHANGELOG.md`.
- **Dienst:** `MemorySwapMax=0` und `LimitCORE=0` im Drop-in des Mailarbeitsplatzes (E88), damit nichts aus dem Arbeitsspeicher auf die Platte gelangt.

## 0.10.84 (2026-12-06)

Nur Johp (johp 0.8.1, P24). Nur offline geprüft.

- **Johp:** Dateien im Testordner werden erst übernommen, wenn sie vollständig sind; eine nicht lesbare Datei hält den Hintergrunddienst nicht mehr an. Einzelheiten in `johp/CHANGELOG.md`.

## 0.10.83 (2026-12-05)

Nur Johp (johp 0.8.0, P21). Nur offline geprüft.

- **Name ohne Geburtsdatum** (johp P21, setzt P14 um): Hat kein Leser ein Geburtsdatum gelesen und trägt genau eine Person im Stamm den gelesenen Nachnamen und Vornamen, gilt die eigene Stufe „Stamm bestätigt (ohne Geb.-Datum)“.
- **Spalte „passt“** in der Vorschlagstabelle: der Grund jedes Vorschlags im Klartext.
- **Namenssuche** fragt den Nachnamen auch in der anderen Umlaut-Schreibweise ab.
- **Doppelvorname** (johp P22): Ein ganzer Teil des Vornamens genügt für „teilweise passend“.

## 0.10.82 (2026-12-05)

Nur Johp (johp 0.7.0, P19). Nur offline geprüft.

- **Der Stamm hilft, wo die Lesung nicht reicht** (johp P19): Suche mit allen Lesungen, auch verworfenen; neue Stufen „Stamm ergänzt“ und „Stamm: Vorschläge“; bei Widerspruch der Modelle entscheidet der Stamm, wenn genau eine Person passt; bis zu fünf Vorschläge aus dem Stamm mit Markierung, was übereinstimmt.
- **Namensvorsatz auch am Ende** eines Namens ignoriert („Erika von“).

## 0.10.81 (2026-12-05)

Nur Johp (johp 0.6.1), nur Anzeige.

- **Einheitliche Spalten** (Befund vom 2026-12-05: „ich meine nur die einheitliche Anordnung der Spalten“): Der Block „Daten aus dem Spiegel“ und der Feldvergleich darunter teilen dieselben Spalten – Bezeichnung, dann „gelesen“ über NuExtract und „Spiegel“ über Qwen.
- **Überschrift bei fehlenden Rechten:** „Stamm: Leserechte fehlen“ bzw. „Stamm: Anmeldung abgelehnt“ statt „Stamm nicht erreichbar“.

## 0.10.80 (2026-12-04)

Nur Johp (johp 0.6.0, P18), kein Kalenderanteil. Nur offline geprüft.

- **Testseite Johp gleicht mit dem Spiegel ab** (johp P18, zweiter Leser des Spiegels nach E87): neues Modul `johp_stamm.py`, eigener lesender Benutzer `spiegel_johp`, Credential `spiegel-johp` aus `/etc/nopaper-mail/spiegel-johp.pw` (nur wenn die Datei existiert). Der Abschnitt `spiegel` in `kalender.json` gilt für beide; `johp_benutzer` ändert den Benutzernamen.
- **Installer:** `johp_stamm.py` in allen drei Listen; Hinweis, wenn die Kennwortdatei fehlt.

## 0.10.79 (2026-12-04)

Wunsch vom selben Tag: die Angaben aus der Kartei dezenter, als Ampel mit Details beim Darüberfahren, schon im Posteingang; „Stamm“ höflicher benennen. Freigabe „bau mal“. Nur offline geprüft.

- **Ampel statt Karte** (J112): grün gefunden (auch über den vollen Namen aus der Signatur), gelb bitte prüfen oder mehrere Personen, rot nicht gefunden, grau nicht erreichbar. Details beim Darüberfahren, mit der Tastatur oder durch Antippen.
- **Ampel im Posteingang** vor jeder Mail, die John schon vorab gelesen oder geöffnet hat; die Liste fragt dafür nie selbst nach. Acht Stunden im Arbeitsspeicher.
- **„Kartei“ statt „Stamm“** in allen Texten für die MFA.

## 0.10.78 (2026-12-04)

Befund vom selben Tag an einer echten Mail: eine bekannte Patientin erschien als „Neupatient“, weil johm den Namen nur im Absender suchte; Wunsch nach einer ansprechenderen Anzeige mit Behandler. Freigabe „probieren wir es mal“. Nur offline geprüft.

- **Name auch aus Gruß oder Signatur** (J111): dieselbe Quelle wie Anrede und Terminvormerkung (J83); dazu der vom Modell mit dem Terminwunsch gelesene Name, nur wenn die Mail schon gelesen wurde.
- **Großzügigere Namenssuche:** erster Vorname, Teil eines Doppelnamens; solche Treffer immer „Bitte prüfen“.
- **„Nicht im Stamm gefunden“ statt „Neupatient“.**
- **Karte statt Zeile:** Zustandsschild, „Zuletzt da“ und „Arzt beim letzten Besuch“ (leer: „nicht hinterlegt“), darunter Fundweg und Stand des Spiegels; bei mehreren Personen eine kleine Tabelle.
- **Protokoll mit allen Stufen**, ohne Werte, z. B. `Stamm: adresse 0 · signatur 1 · 12 ms`.

## 0.10.77 (2026-12-04)

Fehler bei der Installation von 0.10.76 behoben (Befund vom selben Tag: „ModuleNotFoundError: No module named 'stamm'“, Prüfung als Dienstbenutzer fehlgeschlagen, laufender Dienst nicht umgeschaltet).

- **`stamm.py` wird installiert** (J110): Die Datei stand nur in `installer/dateien.txt`, nicht in den beiden Listen von `installer/fuss.sh`, die die Dateien ins Release-Verzeichnis kopieren und vor dem Umschalten prüfen.
- **Neuer Test:** Jedes Modul aus `quelle/`, das `desk.py` importiert, muss in allen drei Listen stehen.

## 0.10.76 (2026-12-04)

Wunsch „dass bei einem mailkontakt in Johm angezeigt wird, wann der pat das letzte mal da war und wer sein behandler ist“, Freigabe „dann bau“. Nur offline geprüft.

- **Letzter Besuch und Behandler aus dem Spiegel, sonst „Neupatient“** (J110, erster Leser des Spiegels nach E87): Unter Absender und Datum steht „Stamm: zuletzt da am … · Behandler …“. Gesucht wird über die Absenderadresse, dann Vor- und Nachname, dann eine Telefonnummer aus der Mail. Mehrere Treffer erscheinen mit Vorname und Geburtsjahr. Ohne Treffer steht bei Patientenbezug „Neupatient“, bei Labor, Kasse und Ähnlichem nichts. Ist der Spiegel nicht erreichbar, steht „Stamm nicht erreichbar“. Nichts davon geht an das Modell oder in Mails.
- **Leseschritt:** neues Merkmal `patient` (eigen, andere, keiner, unklar), im selben Modellaufruf.
- **Einrichtung:** `python3-pymysql`; Kennwort in `/etc/nopaper-mail/spiegel-johm.pw` (root, 0600); in `kalender.json` Abschnitt `spiegel` mit `host` (leer = aus). Der Installer übergibt das Kennwort als Credential, wenn die Datei existiert, und weist auf ein fehlendes `python3-pymysql` hin.

## 0.10.75 (2026-12-03)

Freigabe „bau“ zu J109. Nur offline geprüft.

- **Kontrolle mit Frist nach einem Eingriff** (J109): „innerhalb der folgenden 3 Monate“ nach einem Eingriff am 13.11. ergibt jetzt: spätestens 13.02., Fenster ab 16.01., statt „ab sofort“. Das Modell liefert nur Eingriffstag, Frist und Beleg; der Code rechnet. Das Fristende bindet auch die Ausweichtermine. Ist die Frist vorbei, sieht die MFA „Frist abgelaufen am …“.
- **Einstellung „Kontrollfenster vor Fristende“** in `/admin` (1–12 Wochen, ohne Eintrag 4).
- **Kalender-Werkzeug 3.10** (Open WebUI): `von`/`bis` rechnen Monate und mehrere Abstände, z. B. `13.11.2026 + 3M - 4W`. Werkzeug in Open WebUI austauschen, neuen Chat öffnen.

## 0.10.74 (2026-12-03)

Befund an einer Anfrage zum Kontrollabstrich nach Kolposkopie („das geht besser“), Freigabe „halte das fest und bau neu“. Nur offline geprüft.

- **„ab …“ und „abends“ ohne Ende** (J108): „ab mittags oder abends“ wurde zu 12:00–18:00, Plätze nach 18:00 fehlten. Die Anweisung an das Modell erklärt jetzt „ab …“ und „abends“; der Code streicht zusätzlich ein Ende bis 18:00, das die Person nicht selbst genannt hat.
- **Beschreibung je Terminart** (J108): Feld „Wofür (für John)“ in `/admin`, höchstens 200 Zeichen; es geht mit der Bezeichnung an das Modell. Passt keine Art, sieht die MFA „Anlass „…“ passt zu keiner Terminart“ (nur wörtlich aus der Mail).
- **Ärztin eines früheren Eingriffs zuerst** (J108): Nennt die Mail eine Ärztin nur als Behandelnde eines früheren Termins, kommen ihre Plätze zuerst, ohne Filter; die Wunschzeile sagt es.
- Nach der Installation in `/admin` je Terminart „Wofür (für John)“ ausfüllen, z. B. bei der Vorsorge „jährliche Krebsfrüherkennung; nicht: Kontrolle nach auffälligem Befund oder Kolposkopie“.

## 0.10.73 (2026-12-03)

- **Johp: Barcode in Stufen**: Ein Suchlauf über 214 Dokumente fand 5 Barcodes, die bei 300 dpi nicht gelesen wurden. Johp versucht jetzt 300, 400 und 600 dpi, je mit lokaler und globaler Binarisierung, und hört beim ersten lesbaren Code auf.

## 0.10.72 (2026-12-03)

- **Johp: Bewertung je Modell** (johp P10a): Statt die Zuordnung als Ganzes zu bestätigen, bewertet der Verantwortliche die Lesung von NuExtract und Qwen einzeln, auch bei Widerspruch und ohne Person. Neue Tabelle „Lesung je Modell“; die Quote je Stufe wird daraus abgeleitet. Tasten S (beide stimmen), N und Q (Modell falsch).

## 0.10.71 (2026-12-03)

- **Johp: Namensvorsatz** („von“, „van“, „de“, Titel wie „Dr.“): Ließ ein Modell den Vorsatz weg, galt die Person als Widerspruch. Beim Vergleich zählt jetzt der Kern des Namens; Vorname und Geburtsdatum müssen gleich sein. Im Barcode von Muster 6/10 wird das Vorsatzwort vor den Nachnamen gesetzt.

## 0.10.70 (2026-12-03)

- **Name und Telefon aus der Anfrage** (J107): Die Signatur zählt mit (auch nach „-- “); bei mehreren Nummern gilt die eine Mobilnummer; fehlt ein Anzeigename, nimmt John den Namen aus Gruß oder Signatur. Beides steht vorausgefüllt im Antwortlink und wird beim Buchen übernommen, die Bestätigung fragt nicht mehr danach. Die MFA sieht über den Vorschlägen, was John übernimmt.

## 0.10.69 (2026-12-03)

- **Johp: Barcode von Muster 6 und 10** (Korrektur zu johp P11): Bei diesen Mustern steht vor dem Namen die Anforderungs-Ident, nach der Kostenträgerkennung Kostenträgername und WOP. Johp nahm den Standardaufbau an und verwarf solche Barcodes als „ohne Person“ (`BARCODE_OHNE_PERSON`). Jetzt wird der Name vor dem Geburtsdatum gesucht, Kennung und Versicherten-ID an ihrer Form erkannt.

## 0.10.68 (2026-12-03)

- **Johp: Geburtsdatum nicht mehr fälschlich verworfen**: Die Regel „Datum des Schreibens“ sah das Wort vor dem Datum ohne Wortgrenze an; endete der Name davor auf „-den“, galt das Geburtsdatum als Datum des Schreibens (`GEBURTSDATUM_IST_DOKUMENTDATUM`), obwohl beide Modelle es gleich lasen. Jetzt zählen nur ganze Wörter.
- **Johp: Anzeige „am Bild gelesen“** statt „zwei Bildlesungen (Handschrift?)“: meist ist es Druck, den nur die Texterkennung nicht schafft.

## 0.10.67 (2026-12-03)

- **Mailverlauf zur geöffneten Mail** (J106): Unter der Originalmail steht zugeklappt „Verlauf mit dieser Adresse“ mit einem zarten Dreieck. Aufgeklappt zeigt johm alle Mails von und an die Absenderadresse aus allen Ordnern (auch Gesendet, „Erledigt“ und „Posteingang/erledigt“, Unterordner), ohne Spam, Papierkorb und Entwürfe, aus den letzten sechs Monaten, höchstens 50, die neueste zuerst, je mit Johns Statuszeile. Ein Klick klappt den Text einer Mail auf; nur lesen. Gesucht wird erst beim Aufklappen.

## 0.10.66 (2026-12-03)

Auftrag „ich will alle fragen beantwortet haben“, Bau freigegeben („festhalten und bauen“). Nur offline geprüft.

- **Keine leeren Antworten mehr wegen voller Chats** (J104, Kalender-Werkzeug 3.9): Bei mehr als 60 Einträgen bekommt das Modell nur noch eine Zusammenfassung je Tag (Anzahl, erste und letzte Uhrzeit); die Tabelle zeigt weiter alles. Anlass: Eine Woche mit 252 Einträgen füllte den Kontext von 32768 Token, Ollama schnitt ab, und das Modell antwortete zweimal gar nicht.
- **Das Modell entscheidet, das Werkzeug rechnet** (J104): Jede Antwort des Werkzeugs nennt die Terminarten der Praxis mit Rastern und Regeln aus `/admin` (z. B. Schwangerschaft: frühestens SSW 6+1, spätestens 8+0). `art` nimmt auch die Bezeichnung einer Terminart. `von` und `bis` nehmen Abstände wie „30.10.2026 + 6W1T“; die Kopfzeile zeigt die ausgerechneten Tage.
- **Jede Frage wird beantwortet, auch fachlich** (J104): Das Werkzeug verbietet dem Modell keine Ergänzungen mehr. Empfohlene Systemanweisung für das Chatmodell steht in J104.
- johm neu installieren (geänderte Antwort von `/intern/kalender`), dann das Werkzeug in Open WebUI austauschen und einen neuen Chat öffnen.

## 0.10.65 (2026-12-03)

- **Johp: Alle neu lesen**: Knopf über der Dokumentenliste; alle Dokumente im Testordner werden mit der aktuellen Fassung neu gelesen, jedes mit seinem Schema. Bisher ging das nur einzeln oder über Leeren und neu Hochladen.

## 0.10.64 (2026-12-03)

- **Johp: Barcode zuerst** (johp P11): Formulare der Blankoformularbedruckung (etwa Muster 06, 39) tragen einen PDF417-Code mit Name, Vorname und Geburtsdatum. Johp liest ihn mit zxing-cpp; die Person aus dem Barcode ist die oberste Stufe „Barcode“, die Modelle werden dagegen abgeglichen. Neue Pakete auf `llm`: `python3-zxing-cpp`, `python3-pil`; fehlen sie, meldet der Installer es und Johp liest ohne Barcode.
- **Johp: Personalienfeld als Ausschnitt** (johp P12): NuExtract und Qwen bekommen immer zusätzlich den vergrößerten Ausschnitt oben links von Seite 1 (400 dpi). Anlass: blasser Nadeldruck auf Durchschlägen; in der Probe las Qwen das Feld im Ausschnitt richtig, auf der ganzen Seite nicht.

## 0.10.63 (2026-12-03)

- **Johp: Handschrift** (johp P9): Mit `johp_qwen_bild` (auf `llm`: `qwen3.8:27b`) liest Qwen Seitenbild und Text. Ein Wert, der nicht im Text steht, gilt als gelesen, wenn NuExtract und Qwen ihn am Bild gleich lesen (Marke „zwei Bildlesungen“); eine solche Person bekommt die gelbe Stufe „zwei Bildlesungen – bitte prüfen“, nie „beide sicher“.
- **Johp: Erfolgsquote** (johp P10): Knöpfe „✓ stimmt“/„✗ falsch“ je Dokument (Tasten S/F); die Zählung zeigt je Stufe richtig/geprüft, Quote und 95-%-Bereich. Die Urteile bleiben über die 72-Stunden-Löschung hinaus, nur mit Prüfsumme, Stufe und Urteil.
## 0.10.62 (2026-12-03)

- **Bestätigungsfrist je Platz** (J102): Bei einer Suche über alle Raster bekam jeder Platz die kürzeste Frist aller Terminarten, im Anlassfall drei Stunden für einen Termin sieben Wochen später. Jetzt gilt die Frist der Terminart des Platzes; das Angebot nimmt die früheste Frist der gewählten Plätze, der Satz im Entwurf folgt der Auswahl.
- **Zusage nach Fristablauf** (J103): Ist der Platz noch frei, reserviert John ihn neu und bucht wie gewohnt, mit Bestätigung und Ablage. Ist er vergeben oder fehlt der Code, bekommt die MFA einen Hinweis und eine Statuszeile; bisher blieb so eine Antwort ohne jede Meldung liegen.

## 0.10.61 (2026-12-03)

- **Umgebrochene Zusage gilt als „nichts weiter“** (J39, J75): Bricht das Mailprogramm den vorbereiteten Satz um, sah John „Ihr Angebot“ als weiteren Text, zeigte „neuer Wunsch oder weitere Angaben – bitte lesen“ und legte die Mail nicht nach „Erledigt“. Gebucht wurde trotzdem richtig. Gilt für den neuen und den alten Satz.

## 0.10.60 (2026-12-03)

- **Johp: Werte im Sidecar zusätzlich** (johp P8): In der dritten Spalte steht unter dem Feldvergleich der Block „Werte im Sidecar“ mit den übernommenen Werten je Modell, so wie sie im Sidecar gespeichert sind. Im Browser gegen eine nachgestellte Schnittstelle geprüft.

## 0.10.59 (2026-12-03)

- **Johp-Testseite in drei Spalten** (johp P5, Befund „die navigation ist unerträglich“): links Dokumentenliste mit Zählung über alle gelesenen Dokumente, Mitte Seitenbild, rechts Feldvergleich; jede Spalte scrollt für sich. Tasten ↑/↓ oder J/K für das Dokument, ←/→ für die Seite; abweichende Lesungen der beiden Modelle sind markiert; Upload beginnt direkt nach der Dateiauswahl. Im Browser gegen eine nachgestellte Schnittstelle geprüft.
- **Johp: Anzeige „beide sicher“** (johp P7): je Dokument, ob beide Modelle dieselbe Person (Name, Vorname, Geburtsdatum) übernehmen, nur eines, verschiedene oder keine.

## 0.10.58 (2026-12-03)

Auf Freigabe des Verantwortlichen („dann bau mal was“). Entscheidungen in `johp/AGENTS.md` (P3, P4). Nur offline geprüft; die Seite selbst lief nicht gegen den echten Mailarbeitsplatz.

- **Johp-Testseite `/johp`:** PDFs hochladen (eine oder mehrere) oder direkt in den Testordner legen; John liest jedes Dokument mit NuExtract und Qwen, prüft jeden Wert gegen den Text und schreibt einen Sidecar `<id>.johp.json`. Die Seite zeigt Seitenbild und beide Lesungen nebeneinander; Schema „Ablage“ oder „Aufnahmebogen“ umschaltbar, „Neu lesen“, „Sidecar herunterladen“, „Liste leeren“. Testordner im Zustandsordner (`johp/`), Löschung nach 72 Stunden. Anmeldung wie `/johm/admin`. Der Installer meldet fehlende Programme (pdftotext, pdftoppm, pdfinfo, tesseract), installiert aber nichts nach.
- **`johp_api`** in `kalender.json`: Adresse von Ollama für Johp (z. B. `http://127.0.0.1:11434`), weil der Modellzugang des Mailarbeitsplatzes nur das Mailmodell durchlässt. Ohne Eintrag gilt `model_api`.

## 0.10.57 (2026-12-03)

- **Keine Links mehr in der Tabelle von Open WebUI** (J100, Kalender-Werkzeug 3.8): Ein Link aus der Tabelle öffnete Nextcloud in einem abgeschotteten Fenster ohne Sitzung; die Anmeldeseite blieb leer und Firefox hing. Die Links auf die Tagesansicht in Nextcloud stehen jetzt im Chattext unter der Tabelle („Nextcloud öffnen: …“). Links auf einzelne Einträge entfallen.
- Nur das Werkzeug in Open WebUI ändert sich; johm selbst muss nicht neu installiert werden.

## 0.10.56 (2026-12-03)

- **Telefon, SMS-Erinnerung und E-Mail sind keine Pflicht mehr** (J99, Kalender-Werkzeug 3.7 für Open WebUI): In der Tabelle reicht der Name; was eingegeben ist, wird weiter geprüft. Nach einem Eintrag aus der Tabelle kommt nur noch der Bestätigungsdialog. Beim Eintragen im Chat fragen die Dialoge weiter nach, dürfen aber leer bleiben. Im Kalender steht dann „Telefon: bitte nachreichen“ und „SMS-Erinnerung: offen“.
- Nur das Werkzeug in Open WebUI ändert sich; johm selbst muss nicht neu installiert werden.

## 0.10.55 (2026-12-02)

- **Kein Umladen des Modells mehr durch das Chatfeld** (J98): Das Einordnen einer Chatzeile nutzte eine kleinere Kontextgröße; Ollama lud das Modell dafür jedes Mal neu. Jetzt nutzen alle Aufrufe 32768.

## 0.10.54 (2026-12-02)

Auftrag „so machen wir das.“ Nur offline geprüft.

- **Chatfeld versteht mehr** (J98): Erkennt John keine Indikatorwörter, liest das Modell, was die MFA will (freie Plätze, gebuchter Termin, Nachrückliste, Antwortentwurf, Frage). „hat Dr. X am Dienstag noch was?“ sucht also im Kalender.
- **Denkmodus im Chatfeld** (J98): John denkt im Chat vor der Antwort nach; Schalter in `/admin`, Vorgabe an. Antworten dauern dadurch länger; die Zeit steht im Protokoll. Die Arbeit im Hintergrund bleibt ohne Denkmodus.

## 0.10.53 (2026-12-02)

- **Kalendertabelle in voller Höhe** (J96): Die Tabelle im Chat meldet Open WebUI ihre Höhe; kein kleiner Rahmen mit Bildlaufleiste mehr. **Werkzeug in Open WebUI ersetzen** (3.6); johm muss dafür nicht neu installiert werden.

## 0.10.52 (2026-12-02)

Auftrag „die sollten wir in der openwebui mit abfragen.“ Nur offline geprüft (Tabelle im Browser mit der Sandbox von Open WebUI).

- **Telefon, SMS-Erinnerung und E-Mail gleich beim Eintragen** (J97): Das Formular in der Kalendertabelle fragt Telefon und SMS-Erinnerung als Pflicht ab, E-Mail freiwillig. Trägt die MFA im Chat ohne diese Angaben ein, fragt Open WebUI sie per Dialog nach. Die E-Mail steht dann wie bei Johns Buchungen im Eintrag. **Werkzeug in Open WebUI ersetzen** (3.5) und johm neu installieren.

## 0.10.51 (2026-12-02)

- **„Eintragen“ in der Tabelle wirkt** (J96): Der Klick tat nichts, weil Open WebUI in eingebetteten Seiten keine Formulare zulässt. Jetzt ein Knopf ohne Formular; im Browser mit der Sandbox von Open WebUI geprüft. **Werkzeug in Open WebUI ersetzen** (3.4).

## 0.10.50 (2026-12-02)

Auftrag „dann bau, dass in dem grid direkt eingetragen werden kann.“ Nur offline geprüft.

- **Eintragen in der Tabelle** (J96): In der Kalendertabelle im Chat hat jede Zeile mit freien Plätzen Felder für Uhrzeit, Name und Telefon und den Knopf „Eintragen“. Der Auftrag geht an den Chat; John bucht nach der Bestätigung im Dialog. **Werkzeug in Open WebUI ersetzen** (3.3).

## 0.10.49 (2026-12-02)

- **Links sichtbar, egal was das Modell schreibt** (J95): Das Kalender-Werkzeug (3.2) zeigt die Plätze als Tabelle direkt im Chat an; jede Uhrzeit öffnet den Eintrag in Nextcloud in einem neuen Tab. Das Modell fasst nur noch zusammen. **Werkzeug in Open WebUI ersetzen.**

## 0.10.48 (2026-12-02)

Auftrag „schreibe fest und bau“. Nur offline geprüft.

- **Links auf Nextcloud im Chat-Werkzeug** (J95): Im Chat von Open WebUI ist jede Uhrzeit ein Link, der genau diesen Eintrag in der Nextcloud-Kalender-App zum Bearbeiten öffnet; jedes Datum öffnet den Tag. So trägt die MFA den Termin direkt ein. **Nach dem Update das Werkzeug in Open WebUI ersetzen** (Arbeitsbereich → Werkzeuge → Kalender-Werkzeug → Code aus `werkzeuge/johm_kalender_tool.py`).

## 0.10.47 (2026-12-02)

- **Sperrwörter nur aus `/admin`** (J94): Welche ganztägigen Einträge die Terminsuche sperren, legt allein die Praxis in `/admin` fest. Im Code steht keine Liste mehr; ohne Sperrwörter sperrt kein ganztägiger Eintrag. Bitte nach dem Update die Wörter eintragen (z. B. „Urlaub“, „Praxis zu“).

## 0.10.46 (2026-12-02)

Anweisung „baue um, nur eindeutige Sperrhinweise dürfen die terminsuche verhindern.“ Nur offline geprüft.

- **Ganztägige Hinweise sperren keine Plätze mehr** (J94): Ein ganztägiger Hinweis (etwa zu einem Zeitfenster) oder ein Name belegte bisher den ganzen Tag seines Kalenders; John fand dann dort keinen freien Platz. Jetzt sperrt ein ganztägiger Eintrag nur mit einem Sperrwort („Urlaub“, „Praxis zu“, „Fortbildung“ …). Die Liste steht in `/admin`.

## 0.10.45 (2026-12-02)

- **Chat nennt alle Plätze** (J93): Sucht John auf Anweisung der MFA, stehen im Chat alle gefundenen freien Plätze, eine Zeile je Tag mit Behandler, Raster und Uhrzeiten, nicht mehr nur fünf.

## 0.10.44 (2026-12-02)

Vorgabe „das muss aber gehen“. Nur offline geprüft.

- **Zusage nach Rückfrage** (J92): Hat die Patientin erst nachgefragt (unklar, an die MFA) und sagt dann zu, liest John die neue Antwort und bucht selbst.
- **„Buchen und bestätigen“** (J92): Antwortet eine Mail auf ein Angebot von John und ist die Reservierung noch offen, zeigt johm sie oben in „Passende Termine“. Ein Klick bucht den Termin; John bestätigt per Mail und legt die Antwort ab.
- **Zusage im Chat** (J92): Bei offener Reservierung schlägt John keine anderen Termine mehr vor, sondern verweist auf den Knopf.

## 0.10.43 (2026-12-02)

Freigabe „bauen“. Nur offline geprüft.

- **Chat-Suche** (J90): „finde alle termine“ und ähnliche Anweisungen suchen freie Plätze. Den gebuchten Termin der Person sucht John nur, wenn die MFA danach fragt („ihr Termin“, „gebucht“, „schon einen Termin“, „wann hat sie“ …).
- **Zeitraum aus der Mail** (J90): „vom 04.01. bis zum 10.01.“ gilt bei der Terminauskunft als ganze Woche, nicht als zwei Tage.

## 0.10.42 (2026-12-02)

- **Regelwerk (J89):** Vorgabe für `rules_path` ist jetzt `.Kollektive/Praxis/Praxis-Regelwerk`; Nextcloud legt die Kollektive eines Kontos im versteckten Ordner `.Kollektive` ab. Wer den Pfad in `/admin` nicht geändert hat, braucht nichts zu tun.
- **Regelwerk kurz nach dem Systemstart:** John liest das Regelwerk auch dann sofort, wenn der Server erst vor weniger als einer Minute gestartet wurde.

## 0.10.41 (2026-12-02)

Freigabe „dann bau bitte alles“. Nur offline geprüft.

- **Eine Nachrückliste `waitlist`** (J88): Neue Nachrücker gehen nur in die Liste aus `waitlist` der Planungsdaten (ein Schlüssel oder je Jahr). Mit Arztwunsch steht `X-VISITPLAN-PRACTITIONER` im Eintrag, ohne fehlt das Feld („Jeder Behandler“ im Formular). Die alten Listen je Behandler und je Jahr liest John nicht mehr; was er über die Adresse eines Eintrags schon verfolgt, läuft zu Ende. Den Arzt eines Eintrags liest John bei jedem Lesen aus dem Eintrag.
- **Regelwerk aus dem Kollektiv** (J89): Im Chat bekommt John die freigegebenen Regeln aus dem Nextcloud-Kollektiv, die zur Frage passen, und nennt Regel und Quelle; ohne passende Regel sagt er das. Einstellung `rules_path` in `/admin`.
- **Start und Abgleich** (J86): Beim Start lädt John zuerst die Kopien für die Suche, dann die für die Nummernsuche; der Abgleich liest einen geänderten Eintrag nur einmal.

## 0.10.40 (2026-12-02)

Auf eine Rückfrage der MFA im Chat, die mit „Text fehlt oder ist zu lang.“ abbrach. Nur offline geprüft.

- **Chat:** Eine Frage an John braucht keinen Antwortentwurf mehr; ein leeres Entwurfsfeld hielt die Frage bisher mit „Text fehlt oder ist zu lang.“ auf. Ein leerer früherer Chatbeitrag (etwa eine fehlgeschlagene Antwort) wird übergangen. Liefert das Modell nichts, sagt John das.
- **Meldungen** nennen, was fehlt oder zu lang ist (Frage der MFA, Antwortentwurf, früherer Chatbeitrag, Antwort von John, Antworttext, Empfänger), mit der Zeichenzahl.

## 0.10.39 (2026-12-02)

Auf eine Zeitmessung des Verantwortlichen: Nextcloud hält die Sitzung über 2 Minuten Pause, John meldet sich trotzdem neu an. Nur offline geprüft.

- **Protokoll zur Sitzung** (J80, J85): Jede `Nextcloud:`-Zeile sagt „mit Sitzung“ oder „ohne Sitzung“ und nennt die Namen der Cookies, die Nextcloud setzt (keine Werte). Damit wird sichtbar, wo John die Sitzung verliert.
- **Chat-Suche bricht nicht mehr ab**, wenn das Modell die Anweisung der MFA in unerwarteter Form liest; John sucht dann ohne Einschränkungen.

## 0.10.38 (2026-12-02)

Auf Frage und Freigabe des Verantwortlichen („bau j87“). Nur offline geprüft; das Vorablesen im Dienst selbst ist ungetestet.

- **Mails vorab lesen** (J87): Beim Aktualisieren der Liste liest das Sprachmodell Lesehilfe und Terminwünsche der Mails vorab; beim Öffnen sucht John nur noch im Kalender. Die MFA hat Vorrang, vorab wird nichts freigegeben, gebucht oder versandt. Ergebnisse acht Stunden im Arbeitsspeicher.

## 0.10.37 (2026-12-02)

Auf eine Zusage zu einem von Hand geschriebenen Angebot („Kein Terminanliegen erkannt“). Nur offline geprüft.

- **Zusage** (J84): „Ich bestätige den Termin am …“ ist jetzt ein Anliegen. Steht der Termin unter ihrem Namen im Kalender, zeigt John ihn und schlägt eine kurze Bestätigung vor; sonst den einen Termin zu dieser Zeit (ohne Vorwahl) oder die freien Plätze um die zugesagte Zeit.

## 0.10.36 (2026-12-02)

Auf zwei Mails ohne Namen im Absender (Anweisung des Verantwortlichen). Nur offline geprüft.

- **Name aus Gruß und Unterschrift** (J83): Das Modell liest Vor- und Nachname aus Gruß oder Unterschrift; er zählt nur, wenn er so im eigenen Text steht. Sonst liest John die Zeile nach der Grußformel selbst. Gesucht wird damit wie mit dem Anzeigenamen: bisheriger Termin bei Verlegung und Absage, bestehende Termine bei Auskunft.

## 0.10.35 (2026-12-02)

Auf Protokoll, htop und eine Zeitmessung des Verantwortlichen. Nur offline geprüft.

- **Kalenderkopie nur einmal laden** (J78): Öffnete die MFA mehrere Mails kurz nacheinander, luden zwei Suchen dieselbe Kopie gleichzeitig. Jetzt wartet die zweite auf die erste.
- **Kalenderkopie beim Start und dauerhaft** (J82): geladen beim Dienststart und nachts ab 3 Uhr, nicht mehr bei der ersten Mail und nicht mehr mit dem Modell verworfen; aktuell gehalten durch den Abgleich aus J81, jetzt auch für Sperrkalender und gelöschte Einträge.
- **Sitzungs-Cookie** (J85): Nextcloud prüft das App-Passwort nicht mehr bei jeder Anfrage (gemessen 0,61 s ohne, 0,07 s mit Sitzung). Bei Ablehnung einmal ohne Cookie wiederholt.

## 0.10.34 (2026-12-02)

Auf das Zugriffsprotokoll des Nextcloud-Servers (Freigabe „baue j81“). Nur offline geprüft.

- **Hintergrund fragt nur bei Änderungen** (J81): Ein Abruf der Sync-Tokens aller Kalender und Nachrücklisten je Runde ersetzt eine Abfrage je Kalender und Liste; mehrere Postfächer gleichen denselben Stand nur einmal ab, und eine gefundene Absage gilt in jedem Postfach. Der Hinweis auf die Nachrückliste pro Mail kostet keine Anfrage mehr.

## 0.10.33 (2026-12-02)

Auf htop des Nextcloud-Servers und Anweisung des Verantwortlichen („erweitere das Log“). Nur offline geprüft.

- **Nextcloud-Protokoll** (J80): Jede Anfrage an Nextcloud steht mit Art, Zeitraum, Status, Größe, Dauer und Auslöser im Protokoll; dazu je Postfach eine Zeile pro Hintergrundrunde und alle zehn Minuten eine Summe nach Auslöser. Nur Metadaten.

## 0.10.32 (2026-12-02)

Auf Protokoll und htop des Verantwortlichen. Nur offline geprüft.

- **Kalenderkopie nur einmal laden** (J78): Derselbe Kalender wurde mehrfach geladen. Ursache: 0.10.30 verwarf die Kopie bei jedem leeren Suchfenster, und Postfächer mit anderem Suchzeitraum ersetzten sich gegenseitig die Kopie. Jetzt gibt es je Zeitraum eine Kopie, ein leeres Fenster ist kein Grund zum Neuladen, und direkt nachgelesen wird nur nach dem Jahresfilter.
- **Verlegung per Link** (J54): Der bisherige Termin wird über den Code im Betreff und das Journal gefunden, nicht mehr nur über den Namen im Kalendertitel. Vorher hieß es bei einem Titel ohne passenden Namen „Bisheriger Termin im Kalender nicht gefunden“.

## 0.10.31 (2026-12-02)

Auf das Zeitprotokoll des Verantwortlichen. Nur offline geprüft.

- **Telefonnummernsuche aus der Kopie** (J66, J78): Bei Mails ohne Nummer suchte John die Nummer in 9 Zeitabschnitten über 18 Monate bei jedem Kalender (rund 40 Sekunden). Der Zeitraum wird jetzt einmal in die Kalenderkopie geladen; danach kostet die Suche keine Anfrage mehr.

## 0.10.30 (2026-12-02)

Fehlerbehebung auf Befund des Verantwortlichen („das muss Johm finden!“). Nur offline geprüft.

- **Jahreskalender** (J77): Ein Kalender gilt nur dann als Jahreskalender, wenn das Jahr in `/admin` eingetragen ist. Zuvor konnten die Arztkalender aus einer Jahreszahl im Pfad als falsches Jahr gelten und fielen aus der Suche (Dezember 2026 ohne Plätze).
- **Selbstprüfung:** Findet eine Suche im Fenster gar keinen Eintrag, obwohl Jahresfilter oder Kalenderkopie beteiligt waren, liest John alle Kalender direkt bei Nextcloud nach.

## 0.10.29 (2026-12-02)

Fehlerbehebung auf Befund des Verantwortlichen („Kein Doppeltermin frei“, „der cached nicht wirklich“). Nur offline geprüft.

- **Jahreskalender** (J77): Das Jahr eines Kalenders kommt nur noch aus `/admin` oder als eigenes Wort im Kürzel, nie aus dem Pfad. Zufällige Zeichen im Pfad konnten einen Kalender als falsches Jahr erscheinen lassen; er fiel dann aus jeder Suche.
- **Kalenderkopie** (J78): Vorgabe „an“ statt „Probe“ (Probe fragt bei jeder Suche zusätzlich Nextcloud). Die Kopie umfasst nur den Suchzeitraum; scheitert das Laden, sucht John zehn Minuten direkt.

## 0.10.28 (2026-12-02)

Auf Anweisung des Verantwortlichen („Die Nextcloud-Operationen müssen wesentlich schneller werden“). Nur offline geprüft.

- **Kalenderkopie im Arbeitsspeicher** (J78): Beim ersten Bedarf lädt John je Kalender den Zeitraum einmal von Nextcloud (Serien rechnet Nextcloud dabei einmal aus) und sucht danach lokal. Senden und Reservieren lesen die gewählten Plätze weiter direkt bei Nextcloud. Eigene Änderungen und von Nextcloud gemeldete Änderungen werden einzeln nachgelesen. Die Kopie liegt nur im Arbeitsspeicher und wird mit dem Modell verworfen.
- **Einstellung „Kalenderkopie“** in `/admin`: „Probe“ (Vorgabe; Nextcloud zählt, Abweichungen ins Protokoll), „an“ (schnell), „aus“.
- **Hintergrundprüfung** alle 2 Minuten (einstellbar 1–15) statt alle 30 Sekunden.

## 0.10.27 (2026-12-02)

Auf Anweisung des Verantwortlichen („die Nextcloud-Operationen müssen wesentlich schneller werden“). Nur offline geprüft.

- **Suchzeitraum** (J77): nie länger als in `/admin` bzw. von der MFA gewählt; ein Wunschdatum, die früheste Schwangerschaftswoche oder ein Datum der MFA verschieben nur den Beginn.
- **Jahreskalender** (J77): Nextcloud wird nur nach den Kalendern gefragt, deren Jahr das Fenster berührt; das Jahr steht in `/admin` (neue Spalte) oder als Jahreszahl in Pfad oder Name. Kalender ohne Jahr immer.
- **Zeitprotokoll** (J77): je Suche und Senden eine Zeile mit Schritten, Millisekunden und Zahl der Nextcloud-Anfragen; keine Inhalte.

## 0.10.26 (2026-12-02)

Auf Anweisung des Verantwortlichen nach externer Begutachtung („dann bau mal alles“). Nur offline geprüft.

- **Freie Absagemail abgesichert** (J76): Sofort frei nur, wenn die Absenderadresse die im Termin hinterlegte ist und der Name passt; Termine ohne Adresse (von Hand) wie bisher. Passt nur der Name, schickt John einen Bestätigungslink an die hinterlegte Adresse; erst die Antwort von dort gibt frei (gültig bis Terminbeginn). Bestätigungen mit Datum und Uhrzeit gehen nur an die hinterlegte Adresse; ohne Adresse im Termin keine, die MFA antwortet.

## 0.10.25 (2026-12-02)

Auf Befund des Verantwortlichen. Nur offline geprüft.

- **Derselbe Platz für zwei Wünsche** (J79): Ein Platz, der schon gewählt ist, auch als Hälfte eines Doppeltermins, lässt sich für einen weiteren Wunsch nicht mehr wählen; der Browser sagt es sofort, der Server prüft es noch einmal, bevor er den Kalender anfasst. Bisher scheiterte das Senden mit „Termin inzwischen belegt“.
- **Meldungen beim Reservieren** nennen Termin und Grund (anderes Angebot mit Code, belegt oder umbenannt, nicht mehr zu finden).

## 0.10.24 (2026-12-01)

Auf Befund des Verantwortlichen („das wirkt unhöflich“). Nur offline geprüft.

- **Höfliche vorbereitete Mails** (J75): Jede Mail, die ein Link für die Patientin vorbereitet (Zusage, keiner passt, Absage, Verlegung, früherer Termin, Nachrückliste), hat Anrede, einen freundlichen Satz, Gruß und, wo bekannt, ihren Namen. „Keiner dieser Termine passt“ trägt den Betreff „Rückmeldung zu den Terminvorschlägen“ statt „Terminabsage“. Antworten auf ältere Angebote werden weiter erkannt.

## 0.10.23 (2026-12-01)

Auf Befund des Verantwortlichen. Nur offline geprüft.

- **Anlass im Angebot** (J74): Nach einer Suche über alle Raster stand „Alle freien Plätze“ in der Terminzeile der Mail an die Patientin. Jetzt steht dort die Terminart des Rasters, sonst „Termin“.

## 0.10.22 (2026-12-01)

Auf Befund des Verantwortlichen („kostet irre viel Zeit“, „auch das Senden“). Nur offline geprüft.

- **Suche nur einmal** (J73): Chat, „Passende Termine“, „Antwort vorschlagen“ und Senden teilen sich zwei Minuten lang dieselbe Suche, statt den Kalender jeweils neu zu lesen. Beim Senden wird nur der gewählte Platz frisch gelesen und wie bisher nur unverändert reserviert.
- Lesehilfe und Terminwünsche einer Mail gelten fünfzehn Minuten statt 90 Sekunden; das Modell liest dieselbe Mail nicht ein zweites Mal.

## 0.10.21 (2026-12-01)

Fehlerbehebung auf Befund des Verantwortlichen („was verhindert die Buchung?“). Nur offline geprüft.

- **Senden nach einer Suche der MFA ohne Terminart** (J46): Ein gezeigter Platz in einem Raster außerhalb der Terminarten (z. B. „sSchw:“) scheiterte beim Senden mit „Termin inzwischen belegt“, obwohl er frei war. Beim Reservieren zählen jetzt dieselben Raster als frei wie bei der Suche.

## 0.10.20 (2026-12-01)

Auf Anweisung des Verantwortlichen („die Mailadressen müssen auch in den Termin“). Nur offline geprüft.

- **Mailadresse im Termin** (J72): Gebuchte Termine in Rasterkalendern bekommen die Zeile „E-Mail:“ mit der Adresse, an die das Angebot ging (VisitPlan hatte sie schon). Absage, Verspätung, Terminauskunft und Verlegung erkennen den Termin auch an der Absenderadresse; genau ein Treffer gilt als sicher. Beim Freigeben verschwindet die Zeile.

## 0.10.19 (2026-12-01)

Auf Befund des Verantwortlichen (Telefonnummer stand in der Mail, der Entwurf fragte trotzdem). Nur offline geprüft.

- **Nummer in der Anfrage** (J71): Steht genau eine Telefonnummer in der Mail, fragt kein Entwurf mehr danach. Bei der Buchung kommt sie immer in den Termin, wenn die Antwort keine andere nennt, auch wenn die Patientin sie im Link gelöscht hat, und vor einer Nummer aus früheren Terminen. SMS bleibt offen und wird in der Bestätigung erfragt; ein „nein“ in der Antwort bleibt „nein“.
- In der vorbereiteten Antwortmail der Angebotslinks steht die Nummer aus der Anfrage schon in der Zeile „Telefon:“ (änderbar); „SMS-Erinnerung“ bleibt auf „nein“ vorbelegt.
- **Infolink** (J70): Der Link steht am Ende auf einer eigenen Zeile, ohne Punkt dahinter.

## 0.10.18 (2026-12-01)

Auf Anweisung des Verantwortlichen („bau auch gleich“). Nur offline geprüft.

- **Infolink Schwangerschaft** (J70): Bei Schwangerschaft und einer Frage zu Verhalten, Ernährung oder Sport steht im Entwurf statt des allgemeinen Satzes ein Satz mit dem Link aus `/admin` (vorgesehen: Netzwerk Gesund ins Leben). John wählt nie selbst einen Link und beantwortet die Frage nicht.

## 0.10.17 (2026-12-01)

Auf Befund des Verantwortlichen („nicht wirklich optimal oder?“). Nur offline geprüft.

- **Schwangerschaft ohne Terminart für Schwangere** (J69): Die Zeile mit Woche, errechnetem Termin und frühester Woche steht jetzt immer. John schlägt nichts von sich aus vor, sucht aber auf Anweisung der MFA, nie vor der frühesten Woche (Vorgabe SSW 6+1).
- **Rückruf:** Eine Periodenangabe wie „02.11.26-08.11.26“ galt als Telefonnummer; daneben ging die Nummer der Signatur verloren. Zahlen mit einem Datum darin zählen nicht mehr als Nummer (auch für J38 und J67).

## 0.10.16 (2026-12-01)

Auf Befund und Anweisung des Verantwortlichen („das geht bestimmt besser“, „dann bau bitte“). Nur offline geprüft.

- **Schwangerschaft** (J69, ändert J4): Ist in den Einstellungen eine Terminart „Schwangerschaft“ bestimmt, sucht John bei einer Schwangerschaft nur in deren Rastern, von sich aus bei bekannter letzter Periode, sonst auf Anweisung der MFA. Nie vor der frühesten Woche (Vorgabe SSW 6+1); Zeitfenster bis SSW 8+0, beides in `/admin`.
- Die MFA sieht Schwangerschaftswoche, errechneten Termin und Zeitfenster mit dem Beleg aus der Mail. Diese Angaben stehen nie in einer Mail an die Patientin.
- Bei einem positiven Test oder der Bitte um Feststellung ist „Doppeltermin“ vorbelegt.
- „Rückruf erbeten“ mit der Nummer aus der Mail oder dem Kalender. Medizinische Fragen beantwortet John nie; der Entwurf bekommt einen festen Satz (`medical_reply`).
- Ohne Terminart für Schwangere bleibt es bei J4.

## 0.10.15 (2026-12-01)

Auf Anweisung des Verantwortlichen („der angelegte Termin muss auch noch ein Update bekommen“). Nur offline geprüft.

- **Übersehene Nummer nachtragen** (J68): Ein gebuchter, noch bevorstehender Termin mit „Telefon: bitte nachreichen“ bekommt die Nummer aus der Antwortmail, wenn sie dort in den vorbereiteten Zeilen stand (J67), bei einem Doppeltermin in beiden Hälften. Je Termin einmal, nur ohne vorhandene Nummer. Die Patientin bekommt die Bestätigung wie bei einer nachgereichten Nummer, die MFA einen Hinweis.

## 0.10.14 (2026-12-01)

Auf Befund des Verantwortlichen („das muss er abfangen“). Nur offline geprüft.

- **Nummer in der SMS-Zeile** (J67): Schreibt die Patientin ihre Nummer in die Zeile „SMS-Erinnerung (ja/nein): Ja - 0152 …“ statt in „Telefon:“, trägt John Nummer und „SMS-Erinnerung: ja“ ein. Bisher blieb es bei „bitte nachreichen“ und „offen“. Ebenso gilt eine Nummer mit Zusatz in der Telefonzeile („0151 … (Handy)“). Genau eine Nummer muss es sein; Datum und Uhrzeit zählen nicht.
- Liest das Modell eine frei geschriebene Antwort ohne Nummer, gelten die ausgefüllten Formularzeilen.

## 0.10.13 (2026-12-01)

Auf Anweisung des Verantwortlichen („bau alles offene“). Nur offline geprüft.

- **Bekannte Telefonnummer nicht noch einmal erfragen** (J66): Steht für die Person schon eine Nummer im Kalender – aus Terminen dieser Mailadresse, der VisitPlan-Vorlage mit dieser Adresse, sonst aus Einträgen mit Vor- und Nachnamen; zwölf Monate zurück, sechs voraus; nur bei genau einer Nummer –, entfällt der Telefonabsatz im Antwortentwurf und im Angebot. Bei der Buchung übernimmt John die Nummer in den neuen Termin, „SMS-Erinnerung: ja“ nur, wenn sie dort schon „ja“ war. Die Bestätigung nennt die letzten drei Ziffern und wie man eine andere Nummer angibt.
- **Installierter Commit wird vermerkt** (J40): Das Installationsskript trägt den Commit, aus dem es gebaut wurde; die Installation legt ihn als `COMMIT` ins Release-Verzeichnis und nennt ihn in der Schlussmeldung.

## 0.10.12 (2026-12-01)

Auf Anweisung des Verantwortlichen („die Antwort kann bei eindeutigem Termin vorformuliert werden.“). Nur offline geprüft.

- **Terminauskunft mit fertiger Antwort** (J65): Bei einem eindeutigen Treffer steht die Antwort gleich im Antwortfeld – Anrede, „Ihr nächster Termin bei uns ist am Donnerstag, 10.12.2026, 09:45 Uhr (…).“, Gruß –, in der Sprache der Mail und ohne Modellaufruf. Wählt die MFA einen anderen Treffer, wechselt der Text mit, solange sie ihn nicht geändert hat. Die MFA sendet.

## 0.10.11 (2026-12-01)

Auf Anweisung des Verantwortlichen („bau mal bitte.“). Nur offline geprüft.

- **Terminauskunft** (J65): „Wann ist mein nächster Termin – der 10.12. oder der 17.12.?“ zeigt der MFA die gebuchten Termine der Person zur Auswahl statt freier Plätze; ein sicherer Treffer ist vorgewählt, Teiltreffer sind gekennzeichnet. Im Chat erkennt das Modell, ob die MFA einen bestehenden Termin sucht („finde den vorhandenen Termin am …“) oder freie Plätze. Der Antwortentwurf nennt nur den gewählten Termin; die MFA sendet.

## 0.10.10 (2026-12-01)

Auf Anweisung des Verantwortlichen („bau bitte...“). Nur offline geprüft.

- **Doppeltermin** (J64): zwei direkt aufeinanderfolgende freie Plätze derselben Terminart, beim selben Behandler und im selben Kalender, angeboten als ein Termin mit Beginn und Ende („Dienstag, 12.01.2027, 09:00–09:30 Uhr“). Auslöser: ein Zusatz aus der Mail mit einem Wort aus der neuen Einstellung `double_extras` (z. B. Brustultraschall), der Schalter „Doppeltermin“ je Wunsch oder „Doppeltermin“ im Chat. Reservieren, Buchen, Absagen und Freigeben immer für beide Plätze; lässt sich der zweite nicht reservieren, wird der erste wieder frei. Keine Nachrückliste für Doppeltermine. Ändert J36 Teil 2.

## 0.10.9 (2026-12-01)

Auf Anweisung des Verantwortlichen („bau eine aktuelle fassung von johm“). Nur offline geprüft.

- **Verspätung per Mail** (J63): „Ich stehe im Stau“, „I'm stuck in traffic, is it okay if I arrive a little late?“ und Ähnliches sind nie eine Absage. John findet den Termin wie bei einer Absage, schon beim Eingang, und markiert ihn beim sicheren Treffer: Zeile „Verspätung gemeldet per Mail um … – Termin bleibt“ und Farbe `late_color` (Standard orange, auf `/johm/admin`), bei VisitPlan nur die Zeile in der Anmerkung. Die MFA bekommt einen Hinweis („VERSPÄTUNG: Termin heute 13:15 … bitte entscheiden und antworten“) und eine Statuszeile; ohne sicheren Treffer einen Knopf „Verspätung vermerken“. Keine automatische Antwort. Die Farbe verschwindet am Folgetag; wird der Platz frei, gehen Zeile und Farbe mit.
- Englische Tage („today“, „tomorrow“) und 12-Stunden-Uhrzeiten („1:15 PM“) werden jetzt auch bei Absagen gelesen.

## 0.10.8 (2026-12-01)

Auf Anweisung des Verantwortlichen („das muss sicher funktionieren. und auch jetzt, nachgebucht werden.“). Nur offline geprüft.

- **Zusage per Link scheitert nie am Namen** (J62): Fehlt der Name in Formular, Angebot und Absender, bucht John mit dem Namen, unter dem er reserviert hat, bittet in der Bestätigung um den Namen und sagt es der MFA. Bisher gingen solche Zusagen auf „unklar“, und der Platz blieb reserviert.
- **Hängengebliebene Zusagen werden nachgebucht** (J62): Ein Angebot auf „manuell“ mit rechtzeitiger, eindeutiger Zusage per Link und unveränderter Reservierung nimmt John einmal wieder auf und bucht es.
- **Statuszeile nennt den Grund**, wenn John nicht bucht (Kalendereintrag geändert, zwei Termine bestätigt, Antwort unklar).

## 0.10.7 (2026-12-01)

Auf Anweisung des Verantwortlichen („j58 ist zu bauen“). Nur offline geprüft.

- **Freie Antworten auf Johns Mails** (J58): Schreibt die Patientin statt des Links frei zurück („den früheren nehme ich gern“, „bitte nehmen Sie mich von der Liste“, „gern per Mail“), liest das Modell die Antwort und nennt genau eine Handlung mit wörtlichem Beleg aus ihrem eigenen Text. Ausgeführt wird wie beim Link, mit denselben Prüfungen und derselben Antwort. Gilt für Angebote an Nachrücker (annehmen, behalten, austragen), Mails zur Nachrückliste (Zustimmung per Mail oder SMS, austragen) und Antworten auf die Buchungsbestätigung (neu: verlegen, und austragen bei einem Nachrückwunsch). Unklares, mehrere Anliegen oder ein „ja gerne“ ohne Bezug auf Mail oder SMS: keine Handlung, Hinweis und Statuszeile für die MFA.
- John merkt sich dafür die Kennungen seiner Mails zur Nachrückliste und an Nachrücker (`john_mail`, ohne Inhalt); eine Antwort auf den Nachtrag mit den Links (J54) gilt wie eine auf die Buchungsbestätigung.

## 0.10.6 (2026-12-01)

Auf Anweisung des Verantwortlichen („bau mal bitte“). Nur offline geprüft.

- **Zusatzleistung als Vermerk im Termin** (J36 Teil 2): „inklusive Ultraschall“ und Ähnliches erkennt John nur mit wörtlichem Beleg aus der Mail. Die MFA sieht den Zusatz und ein vorbelegtes Feld „Vermerk im Termin“; der Vermerk steht in der Reservierung, nach der Buchung in der Anmerkung, auf der Nachrückliste und beim Nachrücken im neuen Termin. Die Patientin liest „Ihren Wunsch „…“ haben wir im Termin vermerkt.“, ohne Kostenhinweis.
- **Nachrückliste nur, wo sie passt** (J61): Ein Wunschzeitraum nach der Suchgrenze heißt jetzt „nicht durchsucht“ statt „kein passender Platz“, und die Nachrückliste wird nicht empfohlen; ebenso, wenn im Zeitraum noch keine Sprechzeiten angelegt sind. Liegt der Wunsch später, beginnt die Suche dort.
- Beim Ja eines Nachrückers entfernt John aus der Anmerkung des Platzes nur „Reserviert bis …“.

## 0.10.5 (2026-12-01)

- **Statuszeile auch für Antworten auf Angebote** (J60): Über der Mail steht, was John mit der Antwort getan hat, z. B. „John: Angebot abgelehnt: 2 Reservierungen aufgehoben · neuer Wunsch … – bitte lesen“ oder „1 Termin gebucht (Bestätigung gesendet)“; ebenso für Absage und Verlegung per Link und nachgereichte Telefonnummern. Noch nicht verarbeitete Antworten zeigen „Reservierung noch aktiv“.

## 0.10.4 (2026-12-01)

- **Wer nicht kommen kann, hat abgesagt** (J59): „ist mir dazwischengekommen“, „kann nicht“ und Ähnliches machen aus einer Verlegung eine Absage, die sofort gilt, und einen neuen Wunsch; der alte Tag ist nie der Wunsch. Jede freigegebene Absage wird der Patientin bestätigt, bei weiteren Anliegen mit Hinweis auf das Team (ändert J41). Über jeder Mail steht in johm, was John getan hat („John: Termin … abgesagt und im Kalender freigegeben · Absage bestätigt · weitere Anliegen offen“).
- **Von der Nachrückliste per Klick** (J57): Jede Mail zur Nachrückliste hat den Link „Nicht mehr auf die Nachrückliste“. John trägt aus, gibt einen festgehaltenen Platz frei, antwortet und legt ab. Einträge werden beobachtet, bis ihr spätestes Datum vorbei ist.

## 0.10.3 (2026-12-01)

- **Lokale Verarbeitung und Datenschutzhinweise in Johns Mails** (J56): Nach der Grußformel steht jetzt, dass John die Daten nur lokal auf den Rechnern der Praxis verarbeitet, nennt die Rechtsgrundlage (Art. 6 Abs. 1 lit. b und a DSGVO) und verlinkt die Datenschutzhinweise der Praxis (neue Einstellung `privacy_url`).

## 0.10.2 (2026-12-01)

Auf Anweisung des Verantwortlichen („bau J38“). Nur offline geprüft.

- **Nachgereichte Telefonnummer** (J38): Eine Antwort auf die Buchungsbestätigung, die nur eine Nummer oder „keine SMS“ enthält, trägt John ohne Sprachmodell in den Termin ein: Telefon, SMS-Erinnerung ja (Festnetz: nur Telefon, Vermerk im Termin), „keine SMS“ bestellt ab. Eine andere Nummer im Termin wird nie überschrieben. Die Buchungsbestätigung fragt jetzt ausdrücklich nach der Mobilnummer und nennt die Verwendung. Danach Ablage nach „Erledigt“ (J39).
- **Fehler behoben (J51):** Der Link „bestätigen – und gern früher“ trug `[OK+NR …]` im Betreff; Mailprogramme machten daraus `[OK NR …]`, und John erkannte die Zusage nicht. Jetzt steht ein Leerzeichen im Betreff, und John liest beide Schreibweisen. Bereits so beantwortete Angebote werden nach der Installation gebucht, wenn die Frist noch läuft.
- Nachrückliste: Die Meldung, wenn in VisitPlan noch keine Liste besteht, sagt jetzt, dass VisitPlan eine Liste erst mit dem ersten Nachrücker anlegt, und was zu tun ist.

## 0.10.1 (2026-12-01)

- **Absage: ganzer Mailkontext, keine Knöpfe für Teiltreffer** (J55): Nennt die Absage keinen Tag, nimmt John den Termin, den er für diese Adresse gebucht hat, sonst den einen Termin aus dem zitierten Verlauf. Einträge, bei denen ohne Tag nur ein Teil des Namens passt, erscheinen nur noch als Hinweis ohne „Freigeben“ (vorher konnten Termine anderer Patientinnen angeboten werden).
- **Mehrere Zeitfenster und Ausnahmetage in einem Terminwunsch** (J36, Teil 1): „Mo 8.45–18 h, Di 13.30–18 h …, am 8.1. nicht, am 27.1. erst ab 11 Uhr“ ergibt Vorschläge statt „manuell“. Jedes Fenster und jeder Ausnahmetag wird im Code geprüft; Ausnahmetage gelten auch für die Ausweichtermine.

## 0.10.0 (2026-12-01)

Auf Anweisung des Verantwortlichen („bau was offen ist“). Nur offline geprüft.

- **Absagen oder verlegen per Klick** (J54): Die Buchungsbestätigung hat je Termin „Termin absagen“ und „Anderen Termin wünschen“. Absagen gibt den Platz ohne Sprachmodell sofort frei, auch nachts und am Wochenende, bestätigt mit KI-Hinweis und meldet kurzfristige Lücken hervorgehoben. Verlegen geht vorbereitet an die MFA. Schon versendete Bestätigungen bekommen einmalig einen Nachtrag, wenn `followup_links` eingeschaltet ist.
- **Nachrückliste sichtbar** (J52): Statuszeile je Wunsch („empfohlen“, „möglich“, „steht schon drauf“, „nicht möglich – Grund“), Fakten für den Chat, „auf die Nachrückliste“ als Anweisung im Chat, Fachgebiet auch für Chat und Entwurf.
- **Zusage und Nachrückwunsch mit einem Klick** (J51): zweiter Link je Termin im Angebot; bucht und trägt bis zum Tag vor dem Termin in die Nachrückliste ein, mit `X-VISITPLAN-HOLDS`.
- **Angebot an Nachrücker per Mail** (J53): „Möchten Sie früher kommen?“ mit [Früheren Termin annehmen] und [Bisherigen Termin behalten]; jede Antwort endet mit „Für Sie gilt jetzt: …“. Das gleichzeitige Angebot am selben Tag wartet auf den Zustand `held` in VisitPlan.
- VisitPlan-Einträge: `X-VISITPLAN-FREED` bleibt beim Buchen stehen (Abstimmung mit VisitPlan).

## 0.9.0 (2026-11-30)

Auf Anweisung des Verantwortlichen („1. Freigabe … 3. bitte qualifizierten Fehler anzeigen“). Nur offline gegen eine nachgestellte Nextcloud geprüft.

- **Auf die Nachrückliste aus johm** (J48): Knopf je Terminwunsch, hervorgehoben bei ausdrücklichem Wunsch (mit Beleg), wenn nichts frei ist oder der erste freie Platz mehr als 14 Tage nach dem Wunschbeginn liegt. Die MFA bestätigt Terminart, Behandler, Zeitraum, Dringlichkeit und Namen; beim Senden entsteht der Eintrag in der Liste von VisitPlan, die Antwort bekommt einen Absatz mit Einwilligungslink. Einwilligung und Austragen per Maillink, gebuchter Termin kürzt den Eintrag. Jeder Fehler mit Ursache und Abhilfe. Neue Einstellung `visitplan_types`.
- Einwilligung: Es gilt, was in den Zeilen steht („nein“ bleibt „nein“), Austragen auch nach der Zustimmung, und nach einem kurzen Ausfall von Nextcloud wird die Antwort erneut verarbeitet.
- **Datum und Uhrzeit der Mail** in der Kopfzeile (J49).
- **Raster im Tooltip** eines Platzes (J50).
- Meldungen aus dem Versand („Versandstatus unklar“) erscheinen jetzt im Wortlaut statt als „Ungültige Daten.“.

## 0.8.2 (2026-11-30)

- **Fehler behoben: Wochenangaben** (J5): „nächste Woche (oder danach)“ an einem Montag wurde zu morgen bis in sieben Tagen. Jetzt rechnet der Code die Kalenderwoche aus („diese“, „nächste“, „kommende“, „übernächste Woche“), und „oder danach“ lässt das Ende offen.

## 0.8.1 (2026-11-30)

Auf Anweisung des Verantwortlichen („so bauen wir das bitte“).

- **Erledigte Antworten legt John selbst ab** (J39): Eine Zusage auf ein Angebot, die gebucht und bestätigt ist, und eine Absage auf die Buchungsbestätigung, die freigegeben und beantwortet ist, verschiebt John nach „Erledigt“ (gelesen, Markierung `$Johm`). Nur wenn nichts weiter in der Mail steht, kein Anhang dabei ist und nichts an die MFA ging.

## 0.8.0 (2026-11-30)

Auf Anweisung des Verantwortlichen („dann bau“). Nur offline gegen nachgestellte Einträge geprüft.

- **VisitPlan-Kalender neben den Raster-Kalendern** (J44): Einträge von VisitPlan (`X-VISITPLAN-KIND:slot`) liest John als Raster „<Kürzel>:“ und schreibt sie über die Vorlage: reservieren mit „Reserviert bis …“, buchen, freigeben. Nach einer Absage per Mail stehen Zeitpunkt und Name in `X-VISITPLAN-FREED` und `X-VISITPLAN-FREED-BY`. Einstellung: VisitPlan-Kalender auswählen, Kürzel als freie Raster mit Doppelpunkt eintragen und Terminarten zuordnen, Behandler über den Kalender.

## 0.7.4 (2026-11-30)

Auf Anweisung des Verantwortlichen. Nur offline geprüft.

- **PDF anzeigen** (J47): Im Feld „PDF-Anhänge · Text und OCR“ öffnet ein Link je PDF das Original in einem neuen Browser-Tab, direkt aus dem Postfach, ohne Kopie auf dem Server.

## 0.7.3 (2026-11-30)

Auf Anweisung des Verantwortlichen („sofort“). Nur offline geprüft.

- **Suche der MFA ohne Rücksicht auf Terminart oder Arzt** (J46): „ohne Rücksicht auf Arzt oder Art“, „egal welche Terminart“, „alle Raster“ und Ähnliches zeigen jedes freie Raster des Zeitraums, auch solche außerhalb der Terminarten und trotz erkannter Dringlichkeit, mit dem Raster im Vorschlag und der kürzesten Bestätigungsfrist. Die Vorgabe der MFA ersetzt jeden Filter aus der Mail; ohne genannte Terminart zählt jedes freie Raster. „find alle Termine“ startet jetzt die Kalendersuche.

## 0.7.2 (2026-11-30)

Fehlerbehebung, am echten System gefunden.

- **Mailarbeitsplatz ohne Zugriff auf seine Datenbanken seit 0.6.0:** Das Drop-in setzte zusätzlich `StateDirectory=johm-kalender` für die Einstellungsseite. systemd hängt das an den Zustandsordner des Mailarbeitsplatzes an, `STATE_DIRECTORY` enthielt zwei Pfade, und Entwürfe, Transfers und Kalenderprüfung scheiterten (`OperationalError`, `FileNotFoundError`). Das Drop-in setzt keinen eigenen Zustandsordner mehr. Die Einstellungen aus `/johm/admin` liegen jetzt als `johm-einstellungen.json` im Zustandsordner des Mailarbeitsplatzes; eine schon gespeicherte `/var/lib/johm-kalender/einstellungen.json` übernimmt das Installationsskript einmal. Die Installationsprüfung liest die Einstellungen am neuen Ort.

## 0.7.1 (2026-11-30)

Auf Anweisung des Verantwortlichen. Nur offline geprüft.

- **Frei gewordener Platz bleibt sichtbar** (J45, Raster-Kalender): Nach einer Absage per Mail bekommt der freie Platz die Farbe aus `freed_color` (Standard `lightskyblue`) und die Notiz „Abgesagt per Mail am … von <Name>“. Wird er wieder belegt, ob durch John oder in der Kalender-App, verschwinden Notiz und Farbe, spätestens nach zwei Minuten. VisitPlan-Einträge bleiben unberührt.

## 0.7.0 (2026-11-30)

Auf Anweisung des Verantwortlichen („einchecken und bauen bitte“). Nur offline mit erfundenen Mails geprüft, nicht am echten System.

- **Abgesagt ist abgesagt** (J41): Eine freie Mail, die einen Termin absagt, liest John schon beim Eingang. Einen sicher gefundenen Termin (Tag aus der Mail, Uhrzeit falls genannt, genau ein Eintrag mit Vor- und Nachnamen) setzt er sofort auf sein Raster zurück und vermerkt „Abgesagt per Mail am …“. Die MFA bekommt einen Hinweis, am selben Tag mit „HEUTE frei“. Ist die Absage das einzige Anliegen einer deutschsprachigen Mail ohne Anhang, bekommt die Patientin eine kurze Bestätigung, und die Mail geht nach „Erledigt“. Sonst bleibt sie im Posteingang. Ist der Treffer nicht sicher, zeigt die Anzeige den Termin mit einem Knopf „Freigeben“ statt einer Platzsuche. Ein abgesagter Termin erscheint nie mehr als Wunsch.
- **Absage mit Bitte um einen neuen Termin** (J37): Die Absage wird nach J41 freigegeben. Der neue Wunsch bekommt den Anlass des bisherigen Termins, und der Grund der Absage macht keinen Akuttermin.
- **Fachgebiet der Praxis** (J42): neue Einstellung `fachgebiet` auf `/johm/admin`, als ein Satz Kontext für die Lesehilfe.
- **KI-Hinweis** (J43): Jede Mail, die John ohne Klick der MFA verschickt (Buchungs- und Absagebestätigungen), endet vor der Grußformel mit „Diese Nachricht hat John, der KI-Assistent der Praxis, geschrieben. Bei Fragen erreichen Sie unser Team wie gewohnt.“ Absagebestätigungen sagen zusätzlich: „Weitere Anliegen werden ggf. durch das Team der Praxis bearbeitet.“
- Anleitung zur Installation aus git (J40): alles als root (`sudo -i`).

## 0.6.0 (2026-11-29)

Auf Anweisung des Verantwortlichen. Offline und mit nachgestellter Oberfläche geprüft, nicht an der echten Nextcloud.

- **Einstellungsseite `/johm/admin`** (J35) für alle, die ein Postfach mit Kalender bearbeiten, und für Administratoren von Open WebUI: Kalender aus Nextcloud auswählen, Raster, Terminarten, Behandler, Fristen, freie Tage, Empfänger fürs Weiterleiten. Prüfen gegen Nextcloud vor dem Speichern. Die Werte liegen in `/var/lib/johm-kalender/einstellungen.json` über `kalender.json`.
- Installationsskript: `StateDirectory=johm-kalender` im Drop-in des Mailarbeitsplatzes.

## 0.5.2 (2026-11-27)

- **Termine aus dem Chat entfernen** (J34): Kalender-Werkzeug 3.1 mit `termin_entfernen`, Bestätigungsdialog, neuer Aufruf `POST /intern/kalender/entfernen`. Nur offline geprüft.

## 0.5.1 (2026-11-27)

- **Eintragen aus dem Chat in jedes freie Raster** (J33): Bisher nur in die Raster aus `free_titles`; ein freies Schwangeren-Raster galt als belegt. Die Liste freier Zeiten nennt jetzt das Raster mit.

## 0.5.0 (2026-11-27)

Auf Anweisung des Verantwortlichen. Offline geprüft, nicht an einem echten Open WebUI.

- **Termine aus dem Chat eintragen** (J33): Kalender-Werkzeug 3.0 mit `termin_eintragen`, Bestätigungsdialog in Open WebUI, neuer Aufruf `POST /intern/kalender/eintragen` im Mailarbeitsplatz.

## 0.4.1 (2026-11-27)

- **Kalender-Werkzeug für Open WebUI 2.0** (J23): Filter nach Ärztin oder Arzt, Zeitangaben wie „übernächste Woche“ werden im Werkzeug umgerechnet, kompakte Ausgabe je Tag. Der Mailarbeitsplatz liefert dafür strukturierte Zeilen und das heutige Datum. Nicht an einem echten Open WebUI erprobt.

## 0.4.0 (2026-11-27)

Auf Anweisung des Verantwortlichen. Offline und mit nachgestellter Oberfläche geprüft.

- **Weiterleiten im Mailarbeitsplatz** an beliebige Adressen, mit der Originalmail samt Anhängen (J32). Neuer optionaler Konfigurationsschlüssel `forward_recipients` für Empfänger als Knöpfe.

## 0.3.0 (2026-11-27)

Auf Anweisung des Verantwortlichen. Nur offline geprüft.

- **Absage als Antwort auf die Buchungsbestätigung** gibt den Termin selbstständig frei, bestätigt der Patientin die Absage und meldet sie der MFA (J31). Verschieben, Rückfragen und Unklares bleiben bei der MFA.
- **Gebuchte Termine bleiben im Journal bis zum Tag nach dem Termin** statt sieben Tage (J22), mit der Kennung der Bestätigungsmail.

## 0.2.0 (2026-11-27)

Auf Anweisung des Verantwortlichen. Nur offline und mit nachgestellter Oberfläche geprüft.

- **Verlegung gibt den bisherigen Termin beim Senden des Angebots frei** statt erst bei der Bestätigung (J9 geändert). Die MFA wählt den Termin aus den Treffern oder „keinen freigeben“. Das Angebot nennt der Patientin die Freigabe. Endet das Angebot ohne Buchung, bekommt die MFA einen Hinweis.
- **Bisheriger Termin ohne Datum:** Suche über sechs Monate nach dem Namen der Patientin (J28). Sie greift auch, wenn am genannten Tag nichts passt.
- **Farben aus Nextcloud** an den Plätzen der Wochenansicht (J29); **dringende Anliegen** in der Farbe der Akut-Raster (J30).
- **Installationsskript:** Die Meldung des ersten, zu frühen Versuchs der Startprüfung entfällt.
- Namensteile zählen bei der Suche nach dem bisherigen Termin nur noch als ganze Wörter.

## 0.1.0 (2026-11-27)

Erste Fassung im Repository. Sie fasst die Arbeit vom 2026-11-26 und 2026-11-27 zusammen. Geprüft
mit Offline-Tests und nachgestellten Daten; was am echten System bestätigt ist, steht in `AGENTS.md`
Abschnitt 6.

### Erkennung

- **Terminanliegen nach Bedeutung** (J3): Der Leseschritt meldet das Anliegen in jeder Sprache, auch ohne das Wort „Termin“ und als kurze Antwort in einem laufenden Vorgang. Bisher entschied ein Stichwortmuster, ob das Modell überhaupt gefragt wurde.
- **Zeitwünsche** (J5): Wochentag, Datum, Zeitraum, Uhrzeitfenster, „vormittags“/„nachmittags“, bevorzugter oder fester Wochentag, Ärztin oder Arzt.
- **Abgelehnte Angebote** gelten als fortbestehender Terminwunsch; die abgelehnten Plätze werden nicht erneut vorgeschlagen (J22).
- **Verlegungen** bearbeitet John selbst, mit Suche des bisherigen Termins (J9). Absagen bleiben bei der MFA.
- **Dringlichkeit** als neues Lesemerkmal mit wörtlichem Beleg; wählt die Akut-Terminart (J17). Das Installationsskript ergänzt das Merkmal in einer vorhandenen Lesehilfe.
- Die Terminerkennung arbeitet mit festem JSON-Schema und wird je Mail 90 Sekunden gemerkt (J19).

### Suche und Vorschläge

- **Reihenfolge nach Nähe zum Wunsch**, auch bei den Ausweichterminen (J6).
- **Ärztin oder Arzt über das Raster** statt über den Kalender (J7).
- **Ohne genannten Anlass** gibt es Vorschläge aus allen freien Rastern (J8).
- **Länge eines Platzes** kommt aus dem Kalendereintrag; der feste Wert `slot_minutes` gilt nicht mehr als Bedingung.
- **Feiertage** sind ausgenommen (J18).
- **Suche der MFA im Chat** mit Ärztin, Zeitraum, Wochentag, Tageszeit, Terminart; auch jenseits des Suchzeitraums, höchstens drei Monate je Abfrage (J16).
- **Wochenansicht** statt langer Liste, vollständig bis 400 Plätze (J20).

### Angebot und Bestätigung

- **Mail-Link** je Termin und „Keiner dieser Termine passt“; Auswertung ohne Modell (J12). Das Angebot geht dafür zusätzlich als HTML-Fassung hinaus.
- **Freie Antworten** liest das Modell, der Code prüft nach; Unklares geht sofort an die MFA (J12).
- **Bestätigte Verlegung** gibt den bisherigen Termin frei und sagt es der Patientin in der Buchungsbestätigung (J9).
- **Angebotstext** ohne Codes und Befehlszeilen, mit Wochentag und Grußformel (J15).
- **Antwortentwurf** sagt keine Termine mehr zu und richtet sich nach dem geprüften Kalenderstand (J13).
- **Anrede** ohne Platzhalter (J14).

### Kalender

- **Reservierung lesbar** mit Name, Anlass und Frist im Titel (J11).
- **Absage** durch ein Wort im Titel des Kalendereintrags (J10).
- **Verlauf** jedes Statuswechsels im Journal und Hinweise für die MFA (J22).

### Betrieb

- **Keine Praxisdaten mehr im Code** (J2); neue Schlüssel `hosts`, `fax_address`, `doctors`, `extra_holidays`, optional `model`, `model_api`, je Terminart `urgent` und `hold_hours`.
- **Eine Kontextgröße** für alle Modellaufrufe (J19). Anlass: Das Modell wurde bei jedem Wechsel neu geladen, Aufrufe liefen in die Zeitgrenze.
- **Übersetzung fester Texte** mit Schema, zweitem Versuch und englischem Ersatz (J24). Anlass: Eine arabische Mail brachte die ganze Kalendersuche zum Abbruch.
- **Fehlermeldungen** nennen Modell oder Kalender als Ursache (J25).
- **Kalender-Werkzeug für den Chat**, nur lesend (J23).
- **Bedienung:** Enter sendet, Statuszeile bleibt sichtbar und zeigt aktive Reservierungen (J26).
- **Alte Fassungen** werden bei der Installation bis auf drei entfernt (J27).

### Behobene Fehler aus der Entstehung

- Das Aufräumen des Verlaufs lief bei jedem Öffnen des Journals und konnte die Datenbank kurz sperren.
- Eine Suche der MFA behielt den Wochentag aus der Mail.
- Raster ohne Leerzeichen nach dem Doppelpunkt wurden bei Absage und Freigabe nicht erkannt.
- Plätze zweier Ärztinnen im selben Zeitfenster wurden derselben zugerechnet.
