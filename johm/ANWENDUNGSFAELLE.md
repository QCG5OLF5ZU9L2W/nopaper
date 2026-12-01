# Was John in einer Arztpraxis tut – Anwendungsfälle

**Deutsch** | [English](USE-CASES.en.md)

Diese Seite beschreibt für Menschen, nicht für Programmierer, was der Assistent „John“ in einer
Arztpraxis übernimmt, was er nie tut und wo immer ein Mensch entscheidet. Die Regeln im Einzelnen
stehen als nummerierte Entscheidungen (J1, J2, …) in [`AGENTS.md`](AGENTS.md); jede Fallbeschreibung
verweist darauf. Maßgeblich ist der deutsche Text.

Alle Beispiele sind erfunden. Sie enthalten keine Daten echter Personen, Praxen oder Mails.

**Stand:** 1. Dezember 2026, Fassung 0.10.18. Entstanden in wenigen Tagen an einer Bezugsinstallation in
einer Arztpraxis. Am echten System bestätigt ist nur, was unten so markiert ist; alles
andere ist mit Offline-Tests und nachgestellten Daten geprüft.

---

## Worum es geht

In vielen Praxen kommen Terminwünsche, Absagen und Rückfragen per Mail, oft in mehreren Sprachen,
oft dann, wenn niemand am Telefon ist. Eine Medizinische Fachangestellte (MFA) liest jede Mail,
sucht im Kalender, schreibt zurück und trägt ein. John nimmt ihr das Suchen, Vorbereiten und die
eindeutigen Routinefälle ab – und lässt ihr alles, was eine Entscheidung braucht.

John ist eine Erweiterung eines Mailarbeitsplatzes. Er nutzt den Kalender der Praxis (Nextcloud,
wahlweise im Format der Praxissoftware VisitPlan) und ein Sprachmodell, das auf einem Rechner in der
Praxis läuft.

## Grundsätze

Diese Grundsätze gelten für jeden Fall. Sie sind vielleicht das Nützlichste an diesem Projekt für
andere.

1. **Alles bleibt in der Praxis.** Mailserver, Kalender und Sprachmodell laufen auf eigenen Rechnern.
   Kein Cloud-Dienst, keine Weitergabe. Es geht um Gesundheitsdaten (Art. 9 DSGVO).
2. **Die MFA entscheidet und sendet.** Kein Terminangebot geht ohne ihren Klick hinaus (J1). Selbst
   handelt John nur in eng beschriebenen, eindeutigen Fällen, die unten einzeln genannt sind.
3. **Das Modell liest, der Code prüft.** Was das Sprachmodell aus einer Mail liest, gilt nur mit
   einem **wörtlichen Beleg** aus dem eigenen Text der Person, nicht aus dem zitierten Verlauf
   (J36, J58). Daten, Uhrzeiten, Namen und Nummern prüft fester Code. Eine Anweisung an das Modell
   ist keine Sicherung.
4. **Der Kalender ist die Wahrheit.** John schreibt nur auf einen Eintrag, der seit dem Lesen
   unverändert ist (J21). Hat jemand inzwischen etwas geändert, lässt er es stehen und sagt es der MFA.
5. **Im Zweifel entscheidet ein Mensch.** Eine falsche Buchung ist schlimmer als eine Rückfrage.
6. **Die Patientin weiß immer, welcher Termin jetzt gilt** (J53). Jede Mail von John endet, wo nötig,
   mit „Für Sie gilt jetzt: …“.
7. **Offen über KI.** Jede Mail, die John selbst schreibt, sagt, dass sie vom KI-Assistenten stammt,
   dass die Daten nur lokal verarbeitet werden, nennt die Rechtsgrundlage und verlinkt die
   Datenschutzhinweise der Praxis (J43, J56).
8. **Kein Medizinprodukt.** Merkmale wie „dringend“ oder „schwanger“ sind Lesehilfen für die MFA,
   keine medizinische Einschätzung (Abschnitt 2 in `AGENTS.md`).
9. **Sparsam mit Daten.** Protokolle enthalten nur Codes und Ergebnisse, nie Mailtext, Namen oder
   Termine. Das Journal hält nur, was für den nächsten Schritt nötig ist, und löscht es danach.

## Was John nie tut

- keine medizinische Auskunft, keine Befunde, keine Beurteilung von Beschwerden;
- bei einer Schwangerschaft keinen Termin außerhalb des Rasters vorschlagen, das die Praxis dafür bestimmt hat, und nie vor der frühesten Woche; ohne ein solches Raster schlägt John nichts von sich aus vor und sucht nur, wenn die MFA ihn darum bittet (J4, J69);
- nicht über einen belegten Platz buchen und nicht überbuchen; Akutplätze bleiben für Akutfälle (J53);
- keine Termine anderer Personen nennen;
- keine Entscheidung treffen, die ein Mensch treffen muss – etwa, ob jemand später kommen darf.

---

## Die Fälle

Legende: **gebaut** – im Code und getestet; **bestätigt** – zusätzlich am echten System gesehen;
**entschieden** – beschlossen, noch nicht gebaut; **entworfen** – nur Entwurf.

### 1. Eine Patientin bittet um einen Termin – gebaut, teilweise bestätigt

*Beispiel:* „Ich bräuchte im Januar einen Termin zur Vorsorge, am liebsten dienstags nachmittags,
aber nicht am 12.“

- John erkennt das Anliegen in jeder Sprache, auch ohne das Wort „Termin“ (J3) – **bestätigt**.
- Er liest Zeitraum, Wochentage, Uhrzeiten und Ausnahmetage als Felder; Wochen und Daten rechnet der
  Code, nicht das Modell (J5, J36). Was sich nicht eindeutig abbilden lässt, bleibt bei der MFA.
- Er sucht freie Plätze: erst genau wie gewünscht, dann die nächstbesten (J6). Wessen Platz es ist,
  entscheidet das Raster im Kalender (J7); Feiertage zählen nicht (J18).
- Liegt der Wunsch hinter der Grenze, bis zu der John sucht, sagt er „nicht durchsucht“ statt „nichts
  frei“ (J61).
- Die MFA klickt Plätze an und sendet. Erst beim Senden werden sie im Kalender sichtbar reserviert
  („RESERVIERT für … bis …“, J11) – **bestätigt**.
- Wünscht die Patientin etwas zusätzlich („inklusive Ultraschall“), steht es als Vermerk im Termin, und
  sie liest im Angebot, dass ihr Wunsch vermerkt ist (J36).
- Braucht der Zusatz mehr Zeit, bietet John einen **Doppeltermin** an: zwei Plätze direkt hintereinander
  beim selben Behandler, für die Patientin ein Termin mit Beginn und Ende. Welche Zusätze das auslösen,
  legt die Praxis fest; die MFA kann den Doppeltermin auch selbst wählen oder abwählen (J64).

### 2. Die Patientin sagt zu – gebaut, Link bestätigt

- **Per Klick:** Jedes Angebot hat je Termin einen Link, der eine vorbereitete Mail öffnet. John wertet
  sie ohne Sprachmodell aus: Code im Betreff, nur von der Adresse, an die das Angebot ging (J12) –
  **bestätigt**.
- **In eigenen Worten** („Dienstag passt“): Das Modell ordnet zu, der Code lässt nur Termine dieses
  Angebots zu; Unklares geht sofort an die MFA (J12).
- Fehlt der Name, bucht John trotzdem, mit dem Namen der Reservierung, und bittet um den Namen (J62).
- John bucht, schickt eine Bestätigung mit Links zum Absagen und Verlegen (J54) und legt die erledigte
  Mail selbst nach „Erledigt“, wenn nichts weiter darin steht (J39).
- Über jeder Antwort sieht die MFA in einer Zeile, was John getan hat (J60).

### 3. Die Patientin passt keiner der Termine – gebaut, bestätigt

Über den Link „Keiner passt“ hebt John die Reservierungen auf; die Plätze werden derselben Person
nicht noch einmal vorgeschlagen (J12, J22) – **bestätigt**. Ein neuer Wunsch in der Mail bleibt für
die MFA.

### 4. Die Patientin sagt einen Termin ab – gebaut

- **Per Link** in der Bestätigung oder **als Antwort** darauf: Der Termin wird sofort frei, auch nachts
  und am Wochenende, die Patientin bekommt eine kurze Bestätigung (J31, J54).
- **In einer neuen Mail** („Ich muss meinen Termin am 15. absagen“): John sucht den Termin. Nur wenn
  genau ein Eintrag mit Vor- und Nachnamen passt, gibt er ihn selbst frei – schon beim Eingang, nicht
  erst, wenn jemand die Mail öffnet (J41, J55). Sonst zeigt er der MFA die Treffer mit einem Knopf.
- Der freie Platz bleibt im Kalender sichtbar markiert, bis er wieder belegt ist (J45).
- *Abwägung der Praxis:* Die Absenderadresse beweist nicht, wer schreibt. Eine falsche Freigabe heißt
  schlimmstenfalls, dass jemand in der Praxis steht; ein abgesagter Platz muss dagegen sofort neu
  vergeben werden können (J41).

### 5. Die Patientin möchte verlegen – gebaut, teilweise bestätigt

- Will sie ihren Termin behalten, bis ein neuer feststeht, bleibt er bestehen; John bereitet der MFA
  alles vor (J9, J54) – Lesen von Wunsch und bisherigem Termin **bestätigt**.
- Kann sie gar nicht kommen („ist mir etwas dazwischengekommen“), ist das eine Absage plus ein neuer
  Wunsch (J37, J59): Der Platz wird frei, der neue Termin ist ein eigenes Anliegen.

### 6. Nachrückliste: „gern früher, falls etwas frei wird“ – gebaut

- Die MFA setzt eine Person mit einem Klick auf die Nachrückliste der Praxissoftware (J48). Ob ihr
  freie Termine per Mail oder SMS angeboten werden dürfen, entscheidet die Person selbst über einen
  Link (Einwilligung).
- Beim Zusagen geht beides mit einem Klick: „Diesen Termin bestätigen – und gern früher“ (J51).
- Wird ein Platz frei und hält die Praxis ihn für sie fest, schickt John das Angebot: „Möchten Sie
  früher kommen? … Wenn Sie nichts tun, behalten Sie Ihren bisherigen Termin.“ Nimmt sie an, bucht er
  den früheren und gibt den späteren frei (J53).
- Austragen geht in jeder Mail dazu mit einem Klick (J57).

### 7. Antworten in eigenen Worten statt per Link – gebaut

„Den früheren nehme ich gern“, „bitte nehmen Sie mich von der Liste“, „Sie dürfen mir gern per Mail
Termine anbieten“: Das Modell nennt genau eine Handlung und muss sie wörtlich belegen. Dann geschieht
dasselbe wie beim Link. Ohne Beleg, bei Zögern oder mehreren Anliegen tut John nichts und sagt es der
MFA. Eine Einwilligung braucht eigene Worte – ein „ja gerne“ zu etwas anderem zählt nicht (J58).

### 8. Telefonnummer nachgereicht – gebaut

Antwortet die Patientin auf die Bestätigung nur mit ihrer Mobilnummer, trägt John sie ein und merkt
die SMS-Erinnerung vor. Eine deutsche Festnetznummer bekommt keine SMS, weil sie vorgelesen würde
(J38). Hat die Praxis ihre Nummer schon aus einem früheren Termin, fragt John nicht noch einmal, sondern
übernimmt sie in den neuen Termin – die SMS-Erinnerung nur, wenn sie früher schon zugestimmt hat (J66).
Versendet werden SMS bisher nicht.

### 9. Die Patientin kommt später – gebaut

*Beispiel:* „Mein Termin ist heute Vormittag, aber der Zug hat Verspätung. Ich komme etwa
zwanzig Minuten später – geht das noch?“

John findet den Termin, schon beim Eingang der Mail, markiert ihn mit einer Zeile und einer Farbe
und informiert die MFA hervorgehoben – wertet ihn aber **nie** als Absage und gibt nichts frei. Ist der
Termin nicht sicher zu finden, vermerkt die MFA ihn mit einem Klick. Ob die Person später kommen darf,
entscheidet die Praxis; John antwortet nicht selbst (J63).

### 10. Die Patientin fragt, wann ihr Termin ist – gebaut

*Beispiel:* „Wann ist mein nächster Kontrolltermin? War es der 10. oder der 17.?“

John sucht keine freien Plätze, sondern die gebuchten Termine dieser Person an den genannten Tagen (sonst
nach ihrem Namen) und zeigt sie der MFA zur Auswahl. Ist der Termin eindeutig, steht die Antwort schon
fertig im Antwortfeld; sie nennt nur diesen einen Termin, Termine anderer Personen erscheinen nie. Die MFA
prüft und sendet (J65).

### 11. Die MFA fragt John im Chat – gebaut, teilweise bestätigt

„Such Termine bei Dr. … nächste Woche vormittags“: Die Vorgabe der MFA ersetzt alles, was John aus der
Mail gelesen hat (J16, J46) – **bestätigt**. Aus dem Chat kann sie auch eintragen und entfernen, jeweils
erst nach einem Bestätigungsdialog (J33, J34).

### 12. Ein positiver Schwangerschaftstest – gebaut

*Beispiel:* „Ich hatte heute meinen ersten positiven Test, meine letzte Periode begann am 2. November. Wann
kann ich kommen, und muss ich beim Sport etwas beachten? Gern auch zurückrufen.“

Die MFA sieht, ohne zu rechnen: heute 4+1, errechneter Termin, frühester Termin bei 6+1 und das Zeitfenster für
die Erstuntersuchung, jeweils mit der Stelle aus der Mail. John schlägt nur Plätze im Raster vor, das die Praxis
für Schwangere bestimmt hat, nie vor der frühesten Woche, und setzt das Häkchen für einen Doppeltermin vor.
Die Bitte um Rückruf steht mit der Telefonnummer obenauf. Die Frage zum Sport beantwortet John nicht; der
Entwurf sagt nur, dass die Praxis die Fragen persönlich bespricht, und nennt, wenn die Praxis es eingestellt hat, einen Link auf allgemeine Informationen (J70). Woche und Termin erscheinen nie in einer
Mail an die Patientin (J69).

### 13. John am Telefon – entworfen, nichts gebaut

Gegenstück für Anrufe: annehmen, Anliegen aufschreiben, Plätze anbieten und reservieren; gebucht erst
nach Bestätigung, weiterleiten an die MFA, wenn John nicht weiterkommt. Fällt John aus, klingelt das
Telefon wie bisher. Entwurf und offene Fragen: [`../johv/AGENTS.md`](../johv/AGENTS.md).

---

## Was noch fehlt

- Der Mailarbeitsplatz, auf dem John aufsetzt, liegt noch nicht in diesem Repository (Abschnitt 7 in
  `AGENTS.md`). Allein ist diese Erweiterung nicht lauffähig.
- Fast alles ist nur offline geprüft. Ob das eingesetzte Modell echte Mails wie erwartet liest, ist
  nicht gemessen.
- SMS-Versand, Terminwünsche in Anhängen und Faxen, das Telefon: nicht gebaut.
- Weitere Ideen für ein lokales Sprachmodell in der Praxis: [`../VORHABEN.md`](../VORHABEN.md) (nichts
  davon entschieden).

## Mitmachen und nachnutzen

Der Code steht unter der GNU AGPL, Version 3 oder später. Wer ihn in einer anderen Praxis einsetzt,
ist selbst verantwortlich für Datenschutz, Informationspflichten und den KI-Hinweis; dieses Dokument
ist keine Rechtsberatung. Rückmeldungen und Verbesserungen sind willkommen – bitte nur mit erfundenen
Beispielen, nie mit echten Mails, Namen oder Bildschirmfotos aus dem Betrieb.
