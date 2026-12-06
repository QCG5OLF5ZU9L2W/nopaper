# AGENTS.md – johp (John am Papier)

Diese Datei hält fest, **was** John am Papier tun soll und **welche Entscheidungen gefallen sind**.
Abweichungen nur nach Rücksprache mit dem Projektverantwortlichen. Für das ganze Repository gilt die
`AGENTS.md` im Wurzelverzeichnis, vor allem Abschnitt 2 (Rahmenbedingungen) und 9 (Sicherheit und
Datenschutz), dazu die Grundsätze in `VORHABEN.md` Abschnitt 2.

Stand: 2026-12-02. **Nichts gebaut.** Pflichtenheft auf Grundlage der Angaben des Verantwortlichen
(P1, P2); alles in Abschnitt 3 ist Vorschlag, bis es als Entscheidung in Abschnitt 2 steht.

---

## 1. Ziel

Gegenstück zu Mail (`johm`) und Telefon (`johv`) für gescannte Schreiben: John liest auf einem
Dokument, **um welche Patientin oder welchen Patienten es geht**, damit das Dokument im Archiv der
richtigen Person zugeordnet abgelegt werden kann. Das setzt Punkt 16 k der Wurzel-`AGENTS.md` um
(„Patientenzuordnung gescannter Schreiben – eigenes Vorhaben außerhalb von nopaper“) und ist die
Grundlage für V-2 in `VORHABEN.md` (Eingangsbefunde vorsortieren).

Johp bereitet vor, ein Mensch entscheidet (VORHABEN Grundsatz 1). **Die schlimmste Fehlerart ist
ein Dokument bei der falschen Person.** Ein leeres Feld ist immer besser als ein falsches.

## 2. Entscheidungen

| # | Entscheidung |
|---|---|
| P1 | **Johp ist das dritte Vorhaben der John-Familie** (entschieden 2026-12-02): John am Papier, neben John am Mail (`johm`) und am Telefon (`johv`). Eigenes Verzeichnis `johp/`, eigene Entscheidungen (P1 ff.), eigene Tests. |
| P2 | **Erste Aufgabe: Patientendaten mit NuExtract aus dem Dokument lesen** (entschieden 2026-12-02: „via nuextract die Patientendaten auf dem Dokumenten [auslesen], damit diese dann zur Ablage in einem Archiv verwendet werden können“). Gelesen wird mit `numind/nuextract3` über das lokale Ollama, wie im Rechnungsweg von nopaper (E28). Die Ablage selbst ist ein späterer Schritt (3.7). |
| P3 | **Erste Ausbaustufe: Testseite `johp`** (entschieden 2026-12-03: „wir bauen eine unterseite johp – in der seite lesen wir die Dokumente ein und bauen eine Sidecar der die Daten enthält. es gibt temp eine Dokumenten liste mit einen lokalen Ordner in dem ich testen kann. Ich kann dann ein oder mehr dokumente hochladen und ich bekomme die exfiltration angezeigt, sodass ich das kontrollieren kann“). (1) Eine eigene Unterseite `johp` im Browser. (2) Ein oder mehrere Dokumente hochladen; sie liegen vorübergehend in einem lokalen Testordner und erscheinen in einer Dokumentenliste. (3) Johp liest jedes Dokument und schreibt einen **Sidecar mit den gelesenen Daten** daneben. (4) Die Seite zeigt die gelesenen Daten je Dokument an, damit der Verantwortliche sie gegen das Papier kontrollieren kann. Die Testseite ist ein Werkzeug zum Prüfen und Messen (3.8); sie schreibt nichts nach paperless und legt nichts ab. Einzelheiten und offene Fragen: 3.9. **Nicht gebaut.** |
| P4 | **Rahmen der Testseite** (entschieden 2026-12-03 auf die Fragen in 3.9): (1) **Ort:** Unterseite neben `/johm` im Mailarbeitsplatz auf `llm`, Anmeldung über Open WebUI wie `/johm/admin` (J35). (2) **Felder:** beide Schemata, auf der Seite umschaltbar – „Ablage“ (Kern nach 3.2) und „Aufnahmebogen“ (erweitertes Schema vom 2026-12-03). (3) **Modelle:** NuExtract und Qwen lesen dasselbe Dokument, die Werte stehen nebeneinander. (4) **Testordner:** Dokument und Sidecar werden **nach 72 Stunden** automatisch gelöscht. **Nicht gebaut.** |
| P5 | **Navigation der Testseite in drei Spalten** (Befund des Verantwortlichen vom 2026-12-03: „die navigation ist unerträglich“; gewählt: drei Spalten, dazu Tasten, Abweichungen, kompakter Upload, Zählung; **gebaut in johm 0.10.59**). Links die Dokumentenliste mit einer Zählung über alle gelesenen Dokumente (je Leser: belegt, leer, verworfen, nur Modell, Fehler; Zahl der abweichenden Felder), in der Mitte das Seitenbild, rechts der Feldvergleich; jede Spalte scrollt für sich, die Seite selbst nicht. Tasten ↑/↓ oder J/K wechseln das Dokument, ←/→ die Seite. Felder, in denen beide Leser einen Wert gelesen haben und die Werte verschieden sind, sind farbig markiert („Lesungen weichen ab“; gleiches Datum in anderer Schreibweise und Umlaut-Schreibweisen zählen nicht als Abweichung). Hochladen als schmale Leiste oben; der Upload beginnt direkt nach der Dateiauswahl. Nach dem Löschen öffnet sich das nächste Dokument. |
| P6 | **Sichere Identifikation für die Ablage: Name, Vorname und Geburtsdatum** (entschieden 2026-12-03: „eine sichere identifkation für die Ablage ist Name, Vorname und Geburtsdatum. Alles andere ist Luxus. bei dokumenten wo das sicher erkannt wird ist die Wahrscheinlichkeit > 98 % das die zuordnung passt“; beantwortet 4.1). Eine Person gilt für die Ablage als erkannt, wenn Nachname, Vorname und Geburtsdatum alle drei die Prüfung nach 3.4 bestehen; so ist es seit dem Bau (`werte.patient`). Versichertennummer und Patientennummer sind Zusatz und nie Voraussetzung. Die Angabe „> 98 %“ ist die Einschätzung des Verantwortlichen aus den ersten Testläufen (rund 15 Dokumente, ein Fehler) und noch keine Messung; belastbar wird sie erst mit deutlich mehr Dokumenten (für „Fehler höchstens 2 %“ mit 95 % Sicherheit rund 150 fehlerfreie). |
| P7 | **Anzeige „beide sicher“** (Wunsch des Verantwortlichen vom 2026-12-03: „die anzeige wäre ein traum. wo beide modelle sicher sind passt es für mich aus dem was ich gesehen habe“; **gebaut in johm 0.10.59**). Je Dokument eine Stufe aus den übernommenen Personen (P6) der beiden Leser: **beide sicher** (beide übernehmen dieselbe Person; Name und Vorname nach Groß-/Kleinschreibung und Umlaut-Schreibweise, Geburtsdatum genau), **nur ein Modell** (eines übernimmt eine Person, das andere keine oder hatte einen Fehler), **Widerspruch** (beide übernehmen verschiedene Personen), **keine Person**. Angezeigt in der Liste, im Detail und in der Zählung. Die Stufe ist eine Anzeige für die Testseite; ob „beide sicher“ später ohne Blick eines Menschen abgelegt werden darf, ist nicht entschieden (3.7) und setzt eine Messung voraus. |
| P8 | **Werte im Sidecar zusätzlich anzeigen** (Wunsch des Verantwortlichen vom 2026-12-03: „in der dritte spalte lasse die werte drin, welche die modelle exfiltriert haben“ – „nur die sidecar werte zusätzlich“; **gebaut in johm 0.10.60**). Unter dem Feldvergleich steht in der dritten Spalte der Block „Werte im Sidecar“: je Leser die übernommenen Werte (`werte`) genau so, wie sie im Sidecar stehen, mit Schlüssel (z. B. `patient.geburtsdatum`) und `null` für leer; Datum im gespeicherten Format JJJJ-MM-TT. Der Feldvergleich darüber bleibt unverändert. |
| P9 | **Handschrift: zwei Bildlesungen, Qwen liest Bild und Text** (Frage des Verantwortlichen vom 2026-12-03 „handschriften?“, „warum das modell nicht das große was wir eh benutzen?“, Freigabe „dann bau die handschrifterkennung bitte mit ein“; **gebaut in johm 0.10.63**; setzt den Vorschlag `PATIENT_NUR_BILD` aus 3.4 um). Anlass: Tesseract liest Handschrift kaum; handschriftliche Namen und Daten standen deshalb nie im Text und wurden immer verworfen. (1) **Qwen am Bild:** Ist `johp_qwen_bild` gesetzt, bekommt Qwen die Seitenbilder **und** den Text der Texterkennung in einem Aufruf (Lesart `bild+text`). Auf `llm` ist das `qwen3.8:27b`: Laut `ollama show` kann es Bilder lesen (Capabilities `vision`, eigener Bild-Encoder), es ist ohnehin geladen, und es kommt kein weiteres Modell auf die Karte (E83). (2) **Regel:** Haben beide Leser das Bild gesehen, wird jeder Wert, der nicht im Text steht, gegen die Bildlesung des anderen Lesers geprüft. Lesen beide denselben Wert (Daten in jeder Schreibweise, Namen nach Groß-/Kleinschreibung und Umlaut-Schreibweise), wird er übernommen, Status „zwei Bildlesungen“, Code `ZWEI_BILDLESUNGEN`. Die übrigen Prüfungen gelten weiter (Datum plausibel, Prüfziffer der Versichertennummer, Format). (3) **Nie „sicher“:** Stammt ein Teil von Name, Vorname oder Geburtsdatum nur aus zwei Bildlesungen, trägt die Person die Markierung `aus_bild`, und das Dokument bekommt die eigene Stufe „zwei Bildlesungen – bitte prüfen“ (gelb), nie „beide sicher“ (P7). **Grenze:** Zwei Modelle können dieselbe Ziffer gleich falsch lesen (1 und 7, 3 und 8). |
| P10 | **Erfolgsquote je Stufe** (Auftrag des Verantwortlichen vom 2026-12-03: „gib mir ein statistische zahl, mit wie hoch der erfolg mit den dokumenten ist, wo sich beide modelle bei der erkennung sicher sind“; **gebaut in johm 0.10.63**). Je Dokument mit übernommener Person (Stufen „beide sicher“, „zwei Bildlesungen“, „nur ein Modell“) zwei Knöpfe „✓ stimmt“ und „✗ falsch“, auch als Tasten S und F; nochmal klicken nimmt das Urteil zurück. Die Zählung zeigt je Stufe „richtig/geprüft“, die Quote und den exakten 95-%-Bereich nach Clopper-Pearson. **Die Urteile bleiben über die 72-Stunden-Löschung hinaus** in `bewertungen.json` im Testordner: je Dokument nur SHA-256 des PDF, Stufe, Schema, Urteil und Zeit, keine Namen oder Inhalte. Nach „Neu lesen“ fragt die Seite erneut; ein neues Urteil ersetzt das alte. Die Zahl misst die Zuordnung der Person (P6), nicht die übrigen Felder. |
| P11 | **Barcode zuerst** (Hinweis des Verantwortlichen vom 2026-12-03: „oft ist der Barcode auch vorhanden“, Freigabe „dann bau mal bitte“; **gebaut in johm 0.10.64**). Formulare aus der Blankoformularbedruckung (KBV, Technisches Handbuch BFB) tragen einen PDF417-Code. Der Standardbarcode Typ 1 (Typ 3 mit denselben ersten Feldern) enthält, durch TAB getrennt: Formularcode, Ergänzung, Version, **Nachname, Vorname, Geburtsdatum** (JJJJMMTT), Versicherungsschutz Ende, Kostenträgerkennung, Versicherten-ID, Versichertenart, Personengruppe, DMP, BSNR, LANR, Ausstellungsdatum; Zeichensatz ISO 8859-15. Johp sucht auf den ersten zwei Seiten (300 dpi, Graustufen) mit zxing-cpp (Paket `python3-zxing-cpp`, dazu `python3-pil`). Liefert der Code Name, Vorname und ein vollständiges, plausibles Geburtsdatum, bekommt das Dokument die oberste Stufe **„Barcode“**; die Lesungen der Modelle werden nur noch dagegen abgeglichen („dieselbe Person“/„andere Person“). Der gekürzte Typ 2 (ohne Namen) und Teilangaben beim Geburtsdatum (JJJJ0000) ergeben keine Person (Hinweis `BARCODE_OHNE_PERSON`). Fehlt zxing-cpp, liest Johp ohne Barcode (Hinweis `BARCODE_NICHT_PRUEFBAR`, der Installer meldet es). Probe auf `llm` am 2026-12-03: Muster 06 und 39 erkannt, etwa 8 % der Testdokumente; nicht jedes Muster trägt einen Barcode. Die Stufe zählt in der Erfolgsquote (P10) eigens. |
| P12 | **Personalienfeld als Ausschnitt, immer** (Befund des Verantwortlichen vom 2026-12-03: Nadeldruck auf Durchschlägen, „lässt sich das verbessern?“; „immer mit“; **gebaut in johm 0.10.64**). Beide Leser bekommen zusätzlich zu den Seitenbildern einen vergrößerten Ausschnitt oben links von Seite 1 (55 % der Breite, 35 % der Höhe, 400 dpi), dort steht auf allen KV-Mustern und vielen anderen Formularen das Personalienfeld; die Anweisung nennt den Ausschnitt. **Keine Schwarzweiß-Aufbereitung:** In der Probe vom 2026-12-03 (Skript `pf-probe.py`) las Qwen ein Nadeldruck-Formular im Ausschnitt vollständig, auf der ganzen Seite nicht; nach Rotausblendung mit harter Schwelle las es gar nichts mehr, der blasse Druck war weg. Werte aus dem Ausschnitt, die nicht im Text stehen, zählen wie jede Bildlesung nur, wenn beide Leser sie gleich lesen (P9). Im Sidecar `"ausschnitt": true`. |
| P13 | **Abgleich mit dem Patientenstamm im AIS, auch mit verworfenen Lesungen** (entschieden 2026-12-03: Vorschlag des Verantwortlichen „die 8 wo nur qwen die Person identifiziert hat, können bestimmt über eine query identifiziert werden“; Befund: richtig gelesener Name mit `NICHT_IM_TEXT`, „würde für eine validierung in der query reichen“; „wir suchen im AIS, wie das später“; **nicht gebaut**). (1) **Verworfen heißt nicht weggeworfen:** Verworfene Lesungen werden nie direkt Ablagewerte, bleiben aber als Kandidaten (`gelesen` je Feld im Sidecar) und dürfen als Suchbegriff dienen. (2) **Abfrage** im AIS nach dem Geburtsdatum, sonst nach dem Nachnamen, beim gekürzten Barcode (Typ 2) nach der Versichertennummer; nur lesend. (3) **Genau ein Patient**, bei dem Nachname, Vorname und Geburtsdatum je mit mindestens einer Lesung übereinstimmen (Vergleich wie `vergleichswert`, keine Unschärfe): neue Stufe „Stamm bestätigt“, übernommen werden die Werte **aus dem Stamm**. (4) **Nur ähnlich** (ein Zeichen Abstand): Vorschlag zum Bestätigen, nie automatisch. (5) **Mehrere oder keiner:** bleibt „bitte prüfen“. (6) Der Abgleich gilt auch für die Stufen Barcode, beide sicher und am Bild gelesen als zusätzliche Absicherung. **Offen:** Zugang zum AIS (Schnittstelle, Datenbank lesend, Export) – siehe 4.3, 4.10. |
| P14 | **Name ohne Geburtsdatum: Abgleich im AIS, automatisch nur bei genau einem Treffer** (entschieden 2026-12-03: Befund des Verantwortlichen, Name und Vorname von beiden Modellen richtig gelesen, das Geburtsdatum steht nicht auf dem Dokument; „wir arbeiten ja an einer automatisierten ablage. mehrere treffer führen zu einer manuellen ablage.“; **nicht gebaut**, hängt an P13). (1) Stehen Nachname und Vorname fest (im Text belegt, am Bild gelesen oder aus dem Barcode) und fehlt das Geburtsdatum auf dem Dokument, sucht Johp im AIS genau (wie `vergleichswert`, keine Unschärfe) nach Nachname und Vorname. (2) **Genau ein Treffer:** automatische Ablage, Stufe „Stamm bestätigt“; das Geburtsdatum kommt aus dem Stamm, im Sidecar als solches gekennzeichnet (nicht gelesen, nachgeschlagen). Das ergänzt P6 bewusst: zwei Angaben vom Dokument, die dritte aus dem AIS. (3) **Mehrere Treffer:** manuelle Ablage, ohne weitere Merkmale zur Unterscheidung. (4) **Kein Treffer:** manuelle Ablage. (5) Bis P13 gebaut ist, zählt die Seite solche Dokumente als eigene Stufe **„Name ohne Geburtsdatum“** statt „keine Person“; sie gelten nicht als zugeordnet. |
| P15 | **Bestätigung über zwei Seiten** (entschieden 2026-12-03: Hinweis des Verantwortlichen, „manchmal zwei zusammengehörige Dokumente in einem PDF, auf beiden steht der Name richtig drauf. kann man das benutzen?“; „das passt“; **nicht gebaut**). Heute schon: Die Person setzt sich aus allen Seiten zusammen, Texterkennung über alle Seiten, Modelle sehen bis zu drei Seitenbilder. Neu: Ein Wert (Nachname, Vorname, Geburtsdatum), der auf **zwei verschiedenen Seiten** gleich gelesen wird, zählt wie im Text belegt, denn zwei Drucke (etwa Nadeldruck auf dem Formular, Laserdruck im Befund) sind unabhängige Quellen; ein Lesefehler müsste auf beiden gleich ausfallen. Damit kann „am Bild gelesen“ zu „beide sicher“ werden. Umsetzung zuerst billig: Tesseract sucht den gelesenen Wert **seitenweise** (Text je Seite merken); reicht das nicht, liest Qwen die Seiten einzeln (ein Aufruf je Seite mehr). Im Sidecar je Wert die Seiten, auf denen er gefunden wurde. Stehen auf den Seiten **verschiedene Personen**, bleibt es bei `MEHRERE_PATIENTEN` und manueller Ablage (4.4). |
| P13a | **Namensvorsatz bei der Suche im AIS** (Vorgabe des Verantwortlichen vom 2026-12-03: „aber bei der suche im AIS beachten“; Ergänzung zu P13 und P14, **nicht gebaut**). Ein Modell liest „von Muster“, das andere „Muster“; im AIS kann der Vorsatz im Nachnamen stehen oder in einem eigenen Feld (Vorsatzwort, Namenszusatz, Titel wie auf der eGK). Johp sucht deshalb mit dem **Kern des Nachnamens** (ohne Vorsatz, Zusatz und Titel, wie `namenskern` in johm 0.10.71) und vergleicht die Treffer ebenso; Vorname und Geburtsdatum bzw. bei P14 der Vorname müssen gleich sein. Bei P14 (ohne Geburtsdatum) zählen Treffer, die sich nur im Vorsatz unterscheiden („von Muster, Erika“ und „Muster, Erika“), als **mehrere Treffer**, also manuelle Ablage. Welche Felder das AIS dafür hat, gehört zu 4.10. |
| P16 | **Dokumentarten der Praxis, sicher über Stichworte; Aussortieren ohne Patientenbezug** (Befunde des Verantwortlichen vom 2026-12-03: CTG-Ausdruck „Diagramm Fetalmonitoring“ – „das sollte als dokumentenart sicher erkannt werden“; QM-Formular „Wareneingangskontrolle“ der eigenen Praxis – „das darf er aussortieren“; **nicht gebaut**). (1) **Neue Dokumentarten** neben den bisherigen: entschieden `ctg` und `intern` (Dokumente der eigenen Praxis, etwa aus dem QM-Handbuch); vorgeschlagen, noch zu bestätigen (4.12): `ultraschall`, `zytologie`, `histologie`, `mammographie`, `mutterpass`, `krebsfrueherkennung`. (2) **Stichwortregeln im Code:** Ein eindeutiges Stichwort im Text oder ein Barcode-Formularcode macht die Dokumentart **belegt** statt nur Modellangabe, zum Beispiel „Fetalmonitoring“, „Kardiotokogramm“, „CTG“ als Überschrift → `ctg`; „Qualitätsmanagement-Handbuch“ im Kopf → `intern`; Barcode 06 → `ueberweisung`, 39 → `krebsfrueherkennung`. Widerspricht ein Modell, gilt die Regel; die Abweichung wird angezeigt. (3) **Aussortieren:** Dokumente der Art `intern` (Stichwort oder eigene Praxis als Absender ohne Patientin) bekommen die Stufe **„aussortiert – kein Patientendokument“**: keine Zuordnung, keine Kontrolle nötig, eigene Zahl in der Zählung, getrennt von „keine Person“. Ihr Ziel in der Ablage ist offen (4.12). |
| P16a | **CTG gehört zur Patientin** (Klarstellung des Verantwortlichen vom 2026-12-03: „das CTG wird aber der Pat. zugeordnet“; **nicht gebaut**). Die Stichwortregel aus P16 setzt nur die Dokumentart; die Zuordnung zur Patientin läuft beim CTG wie bei jedem Patientendokument (P6, P11–P15). Aussortiert wird nur die Art `intern`. Steht auf dem CTG-Ausdruck kein Geburtsdatum (oft nur Name und Schwangerschaftswoche), greift P14 (Abgleich im AIS nach Nachname und Vorname). |
| P17 | **Ablage ins Praxisarchiv über Übergabeordner und Ablage-Skript – als Versuch** (entschieden 2026-12-04: „Ich denke das ist nen Versuch wert. P17 klingt gut.“; **nicht gebaut**; ersetzt für das Ziel die Annahmen zu paperless in 3.5 und 3.7). (1) **Ziel** ist das Praxisarchiv der Praxis; zugeordnet wird über `patid_ext` aus dem Spiegel (E87 Punkt 3). (2) **Johp spricht nie selbst mit dem Archiv.** Johp legt das PDF und eine Begleitdatei in einen Übergabeordner; ein kleines Skript auf einem Windows-Rechner der Praxis mit Archiv-Client (kein Agent, kein Modell) liest beides, legt über die Programmierschnittstelle des Archivs ab und schreibt eine Quittung zurück (abgelegt mit Archiv-Kennung, oder Fehler mit Grund). Johp zeigt die Quittung an und räumt erst nach Erfolg auf. (3) **Übergeben wird nur,** was eine Person der Stufe Barcode oder beide sicher hat **und** im Spiegel genau einen Treffer (P13, P18). Alles andere bleibt Handarbeit. (4) **Begleitdatei:** Ablageschlüssel, zur Gegenprobe Nachname, Vorname und Geburtsdatum (das Skript vergleicht sie vor der Ablage mit dem Stamm des Archivs und legt bei Abweichung nicht ab), Dokumentdatum, Kennung des Dokuments in johp, Stufe der Lesung; später Dokumentart, Absender und Betreff (P16). (5) **Rückprüfung:** Nach der Ablage wird im Archiv nachgesehen, ob das Dokument in der richtigen Akte liegt; vorher wird nichts gelöscht. (6) **Zwei Stufen im Versuch,** beide mit Testdokument und Testpatient: erst die einfache Ablage (nur Datei und Ablageschlüssel), dann die Ablage mit gefüllten Feldern (Kategorie, Datum, Bemerkung, Freitexte). (7) Namen der Schnittstelle, Rechner, Pfade und Befunde aus dem Archiv stehen im privaten Repository der Praxis, nicht hier. **Offen:** siehe 4.14–4.16. |
| P18 | **Abgleich mit dem Spiegel zuerst auf der Testseite ansehen** (Vorgabe des Verantwortlichen vom 2026-12-04: „Wir müssen jetzt noch das sidecar mit den Daten aus dem Spiegel anreichern“, „Das würde ich mir auf johp erstmal ansehen wollen“; **nicht gebaut**; setzt P13, P13a und P14 mit dem Spiegel als Quelle um, E87). (1) **Suche** je Dokument mit übernommener Person: genau nach Kern des Nachnamens, Vorname und Geburtsdatum (wie `namenskern`, keine Unschärfe); ohne Geburtsdatum nach Nachname und Vorname (P14); als gelöscht markierte Personen sind nie ein Treffer. (2) **Stufen des Abgleichs:** „Stamm bestätigt“ (genau ein Treffer), „mehrere im Stamm“, „nicht im Stamm“ (heißt nach E87 Punkt 8 nie „unbekannte Person“), „Stamm nicht erreichbar“. (3) **Anzeige** in der dritten Spalte unter dem Feldvergleich: Stufe, Stand des Spiegels und bei genau einem Treffer die Werte aus dem Stamm neben den gelesenen (Nachname, Vorname, Geburtsdatum, Ablageschlüssel, zuletzt da, Behandler); bei mehreren Treffern nur deren Zahl und ob sich die Versichertennummern unterscheiden. In der Liste und in der Zählung je Stufe eine Zahl. (4) **Vorschlag zur Speicherung, vom Verantwortlichen (zugleich DSB) zu bestätigen:** E87 Punkt 5 verbietet Kopien aus dem Spiegel auf der Platte. Der Sidecar bekommt deshalb nur einen Block `stamm` **ohne Werte** (Stufe, Zahl der Treffer, Suchweg, Stand des Spiegels, Zeit); die Werte aus dem Stamm holt die Seite beim Öffnen des Dokuments und hält sie nur im Arbeitsspeicher. Ob der Ablageschlüssel für P17 in Sidecar oder Begleitdatei stehen darf, ist 4.16. (5) **Zugang** wie bei johm (J110): eigener nur lesender Benutzer für johp mit genau den Spalten, die die Anzeige braucht; Zugangsdaten als systemd-Credential; Protokoll nur Stufe, Zahl und Dauer. (6) **Messung am Spiegel vom 2026-12-04** (nur Anteile): Über Nachname, Vorname und Geburtsdatum sind 98,7 % der Personen im Stamm eindeutig; die übrigen 1,3 % sind Paare mit gleichem Namen und Geburtsdatum, davon nach den Versichertennummern die wenigsten zwei verschiedene Personen, die meisten vermutlich doppelt angelegt. Zwei Treffer heißen deshalb: bei verschiedenen Versichertennummern Handarbeit, sonst Hinweis „vermutlich doppelt angelegt“. |
| P19 | **Der Stamm hilft, wo die Lesung nicht reicht: Widerspruch, Teilangaben, Vorschläge** (Befunde des Verantwortlichen vom 2026-12-05 am ersten Lauf gegen den Spiegel: „die patientin unterscheidet sich nur durch ein ‚von‘. wäre aber Vorname Nachname Geb. Datum sicher zu identifizieren.“ – „da sind einige von drin, wo entweder nachname oder vorname und geb. Datum vorhanden sind. bei eindeutigen Treffern im Stamm könnten die … zugeordnet werden.“ – „aus dem stamm sollten dann aber vorschläge kommen, wie zu verorten sein könnte. das würde unglaublich beschleunigen“; Freigabe „kann man so machen“; gebaut in johm 0.10.82; setzt P13 um und **ändert P13 Punkt 3 und P18 Punkt 1 bis 3**). (1) **Namensvorsatz auch am Ende:** Beim Personenvergleich wird ein Vorsatzwort auch am Ende eines Namens ignoriert („Erika von“ = „Erika“; Schreibweise „Nachname, Vorname von“). (2) **Suchbegriffe sind alle Lesungen,** auch verworfene und nur am Bild gelesene (P13 Punkt 1): je Leser und Person Nachname, Vorname, Geburtsdatum, soweit gelesen. Der Barcode geht allem vor. (3) **Suche** im Spiegel nach jedem gelesenen Geburtsdatum (höchstens vier); nur wenn darüber niemand passt und ein Leser Nachname und Vorname hat, eine zweite Suche nach dem Nachnamen. Verglichen wird im Code wie bisher (Namenskern, keine Unschärfe); jede Angabe darf aus einer anderen Lesung stammen. (4) **Stufen:** „Stamm bestätigt“ – genau eine Person, bei der Geburtsdatum, Nachname und Vorname mit einer Lesung übereinstimmen, auch wenn die Modelle uneins waren oder die Werte verworfen wurden (mit Vermerk). „Stamm ergänzt“ – genau eine Person passt zu Geburtsdatum und einem Namensteil, und der andere Namensteil wurde gar nicht gelesen; die Seite zeigt, was gelesen und was aus dem Stamm ergänzt ist. „Stamm: Vorschläge“ – es gibt passende Personen, aber keine Entscheidung (mehrere Teiltreffer, ein gelesener Namensteil weicht ab, oder Name passt bei abweichendem Geburtsdatum). „Stamm: mehrere“ – mehrere Personen passen vollständig. (5) **Vorschläge:** In allen nicht eindeutigen Fällen zeigt die Seite bis zu fünf Personen aus dem Stamm, die beste zuerst (alles passt, dann Geburtsdatum mit einem Namensteil, dann Name bei abweichendem Geburtsdatum), je mit Ablageschlüssel, Name, Geburtsdatum, zuletzt da, Behandler und der Markierung, was übereinstimmt. (6) **„Stamm ergänzt“ und Vorschläge sind nie eine automatische Zuordnung:** Hinweis des Bearbeiters an den Verantwortlichen – ein falsch gelesenes Geburtsdatum kann zufällig eine andere Person mit gleichem Vornamen treffen, und der Stamm hat nur den Tagesstand. Ob „Stamm ergänzt“ für die Ablage ohne Mensch taugt, zeigen die Bewertungen auf der Testseite. (7) **Speicherung** unverändert (P18 Punkt 4, E87 Punkt 5): Vorschläge und Werte nur in der Anzeige und im Arbeitsspeicher; im Sidecar Stufe, Zahl, Suchweg, Stand und der Vermerk. **Nicht gebaut:** Name ohne jedes Geburtsdatum (P14). |
| P20 | **Zuordnung von Hand und Ablage danach** (Vorgabe des Verantwortlichen vom 2026-12-05 zur Grenze „Auswählen und Festhalten eines Vorschlags wird noch nicht gebaut“: „kann man so machen, müsste aber später in der manuellen nachbearbeitung auch wieder möglich sein. Nach der manuellen zuordnung müssen die dann aber auch abeglegt werden können.“; **entschieden, nicht gebaut**; ergänzt P17, P19). (1) In der Nachbearbeitung wählt ein Mensch einen Vorschlag aus dem Stamm oder sucht die Person selbst; die Wahl wird am Dokument festgehalten (wer, wann, welcher Vorschlag). (2) Ein von Hand zugeordnetes Dokument geht denselben Weg ins Praxisarchiv wie ein automatisch zugeordnetes (P17): Übergabeordner, Begleitdatei, Quittung, Rückprüfung. P17 Punkt 3 („übergeben wird nur, was … genau einen Treffer hat“) gilt damit für die Übergabe ohne Mensch; die Zuordnung von Hand ist der zweite Zugang. (3) Voraussetzung ist die Entscheidung zu 4.16: Mit der Wahl steht der Ablageschlüssel am Dokument. |
| P21 | **Name ohne Geburtsdatum aus dem Spiegel (P14 gebaut, erweitert) und der Grund jedes Vorschlags im Klartext** (Befund des Verantwortlichen vom 2026-12-05 an den 22 Vorschlägen des ersten Laufs: „das wäre wohl auch ein treffer.“ – Nachname von beiden Modellen am Bild gleich gelesen, Vorname von beiden verworfen, beide ohne Unterschied zum Stamm; Freigabe „machen wir so. schreibe fest und bau, die neuen befunde sind alle praktisch gleich“; gebaut in johm 0.10.83; setzt P14 mit dem Spiegel als Quelle um und **ändert P14 Punkt 1 und 2 sowie P19 Punkt 4**). (1) **Bedingung:** Kein Leser hat ein Geburtsdatum gelesen; Nachname und Vorname stimmen mit einer Lesung genau überein (Namenskern, keine Unschärfe, nicht nur der erste Vorname); im ganzen Stamm passt **genau eine** Person zu diesem Namen. (2) **Auch verworfene Lesungen zählen** (wie P19 Punkt 2) – das geht über P14 Punkt 1 hinaus, das feststehende Namen verlangte: Der Stamm ist hier die Bestätigung. (3) **Eigene Stufe „Stamm bestätigt (ohne Geb.-Datum)“,** nicht „Stamm bestätigt“: Sie wird getrennt gezählt und bewertet. Hinweis des Bearbeiters an den Verantwortlichen: Ein Schreiben für eine Namensgleiche, die keine Patientin ist, träfe die eine Person im Stamm; mit Geburtsdatum kann das nicht geschehen. Ob die Stufe für die Ablage ohne Mensch gilt (P14 Punkt 2), entscheidet sich an den Bewertungen. (4) **Weiter nur Vorschlag:** ein gelesenes, aber abweichendes Geburtsdatum; mehrere Personen mit dem Namen; nur der erste Vorname stimmt; die Namenssuche hat ihre Obergrenze erreicht. (5) **Umlaute:** Die Namenssuche fragt den Nachnamen auch in der anderen Schreibweise ab (ü/ue, ä/ae, ö/oe, ß/ss), damit „Mueller“ und „Müller“ einander finden und eine zweite Person nicht übersehen wird. (6) **Spalte „passt“** in der Vorschlagstabelle: je Vorschlag im Klartext, was übereinstimmt, abweicht oder nicht gelesen wurde (Anlass: Die Farben allein wurden missverstanden). |
| P22 | **Doppelvorname: Ein ganzer Teil des Vornamens genügt für „teilweise“** (Befund des Verantwortlichen vom 2026-12-05: „Vorname ein doppelname mit bindestrich …, der im Formular nicht auftaucht. dort steht nur ein teil des vornamens. beide modelle haben den nachnamen sicher, beim vornamen streiten die. im Stamm ist aber genau ein Treffer.“; Freigabe „so machen wir das.“; gebaut in johm 0.10.83; ändert P18 und P19, wo „nur der erste Vorname“ stand). Ein gelesener Vorname passt teilweise, wenn er ein ganzer Teil des Vornamens im Stamm ist, gleich an welcher Stelle, oder umgekehrt („Lena“ bei „Anna-Lena“); Bruchstücke eines Worts („Len“) und ein abweichender zweiter Teil („Anna Paula“) zählen nicht. Folge: mit Geburtsdatum und genau einer Person „Stamm: ähnlich“ mit dem Hinweis „nur ein Teil des Vornamens stimmt“; ohne Geburtsdatum ein Vorschlag. Es genügt, wenn eine der Lesungen passt. Reine Anzeige (Nachtrag 05:15). |
| P23 | **Genau eine Person im Stamm ist sicher: 0 – 1 – n** (Vorgabe des Verantwortlichen, zugleich DSB, vom 2026-12-05 an vier Befunden der Testseite: „bei solchen fällen ist die Zuordnung, wenn nur eine Person im stamm steht aber trotzdem 100% und die sind zu archivieren“ – „aus meiner sicht auch ein treffer, weil genau eine Person existiert“ – „geburtsdatum und n=1 wären auch 100%, wenn das Geburtsdatum von beiden modellen sicher ist“ – „0 > 1 < n“; **entschieden, nicht gebaut**; ändert P19, P21, P22 und den Nachtrag zur Reihenfolge vom 2026-12-05, 05:15, Punkt 3). **Regel:** Für jede Suche im Stamm zählt die Zahl der passenden Personen. **0** = nicht im Stamm (weiter nie „unbekannte Person“, E87 Punkt 8). **Genau 1** = sicher zugeordnet. **Mehr als 1** = nicht eindeutig, es wird nichts zugeordnet. **Was als passend zählt** (jeweils nicht gelöschte Personen): (1) Nachname und Geburtsdatum stimmen, vom Vornamen stimmt ein ganzer Teil oder er fehlt im Stamm bzw. auf dem Dokument (bisher „ähnlich“, P22). (2) Vorname und Geburtsdatum stimmen, der Nachname weicht ab (bisher „Vorschlag“). (3) Nachname und Vorname stimmen, kein Geburtsdatum gelesen (P21, unverändert). (4) Nur das Geburtsdatum stimmt, **wenn beide Leser dasselbe Geburtsdatum gelesen haben**; liest nur ein Leser ein Geburtsdatum oder lesen sie verschiedene, bleibt es ein Vorschlag. (5) Nur der Nachname stimmt (Vorname falsch gelesen, kein Geburtsdatum; Befund vom selben Tag, bisher „nicht im Stamm“): **Vorschlag, nie sicher**; höchstens fünf Personen, die mit dem ähnlichsten Vornamen zuerst; gibt es mehr als fünf mit diesem Nachnamen und keinen ähnlichen Vornamen, bleibt es bei „nicht im Stamm“. **Folgen:** Die sicheren Stufen gelten als zuordenbar ohne Auswahl durch einen Menschen und sind abzulegen, sobald die Ablage (P17) gebaut ist; bis dahin bleibt alles Anzeige. Der Hinweis „bitte prüfen“ entfällt bei ihnen; beide Schreibweisen (gelesen und Stamm) bleiben nebeneinander sichtbar. **Jeder Weg behält in der Zählung eine eigene Zahl** (Vorname teilweise, Nachname weicht ab, ohne Geburtsdatum, nur Geburtsdatum), bei (4) getrennt nach „kein Name gelesen“ und „gelesener Name passt nicht“, damit ein Fehlgriff auffällt und die Bewertung (4.19) je Weg möglich ist. **Messung am Spiegel vom selben Tag** (nur Anteile; die Zahlen stehen im privaten Repository): eindeutig über Vorname und Geburtsdatum 97,6 % der Personen, über Nachname und Geburtsdatum 98,4 %, über den vollen Namen mit Geburtsdatum 98,7 %; über das Geburtsdatum allein 36 %. Wer nicht eindeutig ist, fällt unter „mehr als 1“. **Einwand der Umsetzung, vom Verantwortlichen gehört und hingenommen:** Die Regel ist genau dann richtig, wenn die Person auf dem Dokument im Stamm steht. Steht sie nicht darin (seit der letzten Befüllung neu, fehlgeleitete Post, Geburtsdatum einer anderen Person auf dem Schreiben), kann zufällig genau eine fremde Person passen; bei (2) selten, bei (4) deutlich häufiger, weil dort ein gelesener Name übergangen wird. Deshalb die getrennte Zählung. **Grenzen:** Personen ohne Geburtsdatum im Stamm erreicht nur Weg (3). Ein von beiden Lesern gleich falsch gelesenes Geburtsdatum bleibt möglich. Nichts davon am echten Bestand gesehen. |
| P24 | **Dokumente ohne die Webseite übergeben: Der Testordner ist der Eingangsordner** (Frage des Verantwortlichen vom 2026-12-06: „kann ich johp ohne über das webinterface zu gehen, dateien geben die er testen soll?“ – „1. nehmen wir. bitte dokumentier und wir ändern nur das.“; **gebaut in johp 0.8.1 mit johm 0.10.84**). **Befund:** Diesen Eingang gab es schon seit der ersten Fassung, er war nur nicht beschrieben: Der Hintergrunddienst übernimmt alle 30 Sekunden jedes PDF, das direkt im Testordner liegt (`johp` im Zustandsordner des Mailarbeitsplatzes, üblicherweise `/var/lib/nopaper-mail/johp`), gibt ihm Kennung und Begleitdatei und liest es wie ein hochgeladenes Dokument. Ein eigener zweiter Ordner wird deshalb nicht gebaut. **Regeln:** (1) nur Dateien mit der Endung `.pdf`, Schema „Ablage“, dieselbe Größengrenze wie beim Hochladen (25 MB), Löschung nach 72 Stunden (P4). (2) Der Ordner gehört dem Dienst und ist nur für ihn und root zugänglich; wer Dateien hineinlegt, tut das als root, und die Dateien müssen für den Dienst lesbar sein. (3) **Neu:** Eine Datei wird erst übernommen, wenn sie zehn Sekunden lang nicht mehr geändert wurde, damit keine halb kopierte Datei gelesen wird. (4) **Neu:** Eine Datei, die nicht lesbar, kein PDF oder zu groß ist, bleibt liegen und hält die übrigen nicht auf; bisher brachte eine nicht lesbare Datei den ganzen Hintergrunddienst zum Stehen. (5) **Neu:** Was liegen bleibt, wird nach 72 Stunden ebenfalls gelöscht; im Testordner bleibt nichts länger. (6) Das Protokoll nennt nur Zahlen („n übernommen, m nicht übernommen“), keine Dateinamen. (7) Der ursprüngliche Dateiname steht wie beim Hochladen in der Begleitdatei und auf der Testseite; Dateinamen sollten deshalb keine Patientennamen tragen. **Grenzen:** Welches Schema gilt, lässt sich auf diesem Weg nicht wählen. Auf der Testseite gibt es keine Anzeige für liegen gebliebene Dateien. Nur offline geprüft. |

## 3. Entwurf (noch nicht entschieden)

### 3.1 Wo Johp läuft und wie es ausgelöst wird

**Vorschlag: nach dem Muster „erst paperless“ (nopaper E61).** Der Scanner liefert an paperless;
ein Arbeitsablauf in paperless oder ein Mensch setzt den Auslöser-Tag von Johp (Name z. B. `topat`).
Johp holt das Original über die API, liest es, schreibt die Ergebnisse als Felder zurück und
entfernt den Tag. Johp hält keinen eigenen Bestand (VORHABEN Grundsatz 5); Arbeitsdateien leben nur
während eines Durchlaufs.

**Eigener Auslöser, nicht der von nopaper.** nopaper ist buchhaltungsneutral, öffentlich und liest
bewusst keine Personendaten (E13, E66 Punkt 2; der NuExtract-Prompt von nopaper schließt sie aus).
Die Patientenzuordnung ist ein anderer Zweck. Getrennte Auslöser, Felder und Protokolle halten das
auseinander. Johp nutzt aber die Bausteine von nopaper: den paperless-Client, Texterkennung und
Seitenbilder sowie den Aufruf von NuExtract.

**Abzuwägen (offen, 4.5):** Als eigener Dienst holt Johp das Original ein zweites Mal und erzeugt
Texterkennung und Seitenbilder erneut. Als zusätzlicher Schritt im Lauf von nopaper wäre das
gespart, aber Patientendaten lägen dann im Code und in der Konfiguration von nopaper.

### 3.2 Was gelesen wird (Datenminimierung)

| Gruppe | Angaben | Zweck |
|---|---|---|
| **Kern** | Nachname, Vorname, Geburtsdatum | Zuordnung zur Person |
| Zusatz (je nach Entscheidung 4.1) | Versichertennummer der eGK (10 Zeichen), Patientennummer der Praxis, falls auf Rückläufern gedruckt | sichere Zuordnung |
| Ablage (keine Patientendaten) | Dokumentart, Dokumentdatum, Absender (Einrichtung, nicht Ärztin oder Arzt als Person) | Einordnen im Archiv |

**Nie gelesen:** Diagnosen, Befundinhalte, Medikation, Laborwerte, Anschrift und Telefon der
Patientin, Angehörige, Arbeitgeber. Das gilt für Schema, Anweisung und Ausgabe gleichermaßen. Was
das Modell trotzdem liefert, verwirft der Code, ohne es irgendwo abzulegen.

Vorschlag Dokumentarten: `arztbrief`, `entlassbrief`, `befund`, `laborbefund`, `ueberweisung`,
`bescheinigung` (Formular, AU, Atteste), `kostentraeger` (Schreiben von Krankenkasse oder
Versicherung), `anfrage` (z. B. Rentenversicherung, Gutachten), `sonstiges`. Die endgültige Liste
richtet sich nach dem Archiv (4.2).

### 3.3 Lesen mit NuExtract

Bild-Modus wie bei nopaper (E28, E30): die ersten Seiten als Bild, dazu der Text der
Texterkennung für die Prüfung. Schema-Entwurf:

```json
{
  "dokumentart": ["arztbrief", "entlassbrief", "befund", "laborbefund", "ueberweisung",
                  "bescheinigung", "kostentraeger", "anfrage", "sonstiges"],
  "dokumentdatum": "date",
  "absender": "verbatim-string",
  "patienten": [{
    "nachname": "verbatim-string",
    "vorname": "verbatim-string",
    "geburtsdatum": "date",
    "versichertennummer": "verbatim-string",
    "patientennummer": "verbatim-string"
  }]
}
```

**`patienten` ist bewusst eine Liste.** Das Modell soll jede Person nennen, um die es im Dokument
geht. Ob das genau eine ist, entscheidet der Code (3.4), nicht das Modell.

Kern der Anweisung: Die Patientin ist die Person, **über die** das Dokument spricht („Patient/in“,
„Name, Vorname, geb.“, Betreff „Ihre Patientin …“, Kopf eines Laborbefunds), nicht die Empfängerin
(die Praxis und ihre Ärztinnen und Ärzte), nicht die Absenderin, nicht Angehörige,
Erziehungsberechtigte oder Versicherungsnehmer. Namen genau wie gedruckt. Keine Diagnosen, Befunde
oder sonstigen Inhalte übernehmen.

### 3.4 Prüfung im Code

Anweisungen an das Modell sind keine Sicherung (johm Abschnitt 5). Johp übernimmt eine Person nur,
wenn alle Regeln erfüllt sind:

| Code | Regel |
|---|---|
| `PATIENT_NAME_NICHT_IM_TEXT` | Nach- und Vorname stehen wörtlich im Text der Texterkennung (Groß- und Kleinschreibung, ß/ss und Umlaut-Schreibweisen gleich; **nicht unscharf** wie beim Rechnungssteller, weil ein ähnlicher Name ein anderer Mensch sein kann). |
| `GEBURTSDATUM_NICHT_IM_TEXT` | Das Datum steht im Text in einer üblichen Schreibweise (TT.MM.JJJJ, TT.MM.JJ, mit oder ohne führende Null). |
| `GEBURTSDATUM_UNPLAUSIBEL` | gültiges Datum, nicht in der Zukunft, nicht vor 1900, nicht nach dem Dokumentdatum. |
| `GEBURTSDATUM_IST_DOKUMENTDATUM` | Das Datum ist im Text nur als Datum des Schreibens, Eingangs oder einer Untersuchung bezeichnet (Gegenstück zu nopaper E66 Punkt 2). |
| `VERSICHERTENNUMMER_FORMAT` | ein Buchstabe und neun Ziffern, Prüfziffer nach dem Verfahren des GKV-Spitzenverbands; sonst verworfen. |
| `MEHRERE_PATIENTEN` | mehr als eine verschiedene Person besteht die Regeln (z. B. Sammelbefund, Mutter und Kind) ⇒ **keine** Person wird übernommen. |
| `KEIN_PATIENT` | keine Person besteht die Regeln. |
| `PATIENT_NUR_BILD` | Name oder Geburtsdatum steht nicht im Text (Handschrift, schlechter Scan), aber zwei verschiedene Bildmodelle lesen unabhängig denselben Wert (Muster nopaper E64/E66 Punkt 3) ⇒ übernommen **mit Prüf-Tag**. |

Was eine Regel nicht besteht, bleibt leer. Das Dokument bekommt den Prüf-Tag, außer bei
`KEIN_PATIENT` für Dokumentarten, die keine Patientin haben müssen (z. B. Rundschreiben; Liste
offen).

### 3.5 Ausgabe in paperless

Felder mit dem Präfix „Erkannt: “ (nopaper E35), vom Verantwortlichen von Hand angelegt (nopaper
E40). Johp legt nichts an und schreibt nur Felder, die eingerichtet sind:

| Schlüssel | Feld (Vorschlag) | Typ |
|---|---|---|
| `patient_name` | Erkannt: Patient | Text, „Nachname, Vorname“ |
| `patient_geburtsdatum` | Erkannt: Geburtsdatum | Datum |
| `patient_versichertennummer` | Erkannt: Versichertennummer | Text |
| `patient_nummer` | Erkannt: Patientennummer | Text |
| `dokumentart` | Erkannt: Dokumentart | Auswahl |
| `absender` | Erkannt: Absender | Text |

Dazu der Prüf-Tag (eigener Tag von Johp). Titel, Korrespondent, Dokumenttyp und Dokumentdatum
bleiben in der ersten Stufe unverändert (vgl. nopaper 16 e). Volltext und Rechnungsfelder fasst
Johp nicht an; das bleibt nopaper. **Johp ergänzt nur und ersetzt nichts:** Es schreibt nur in leere
Felder und hängt Tags an. Steht in einem Feld schon ein Wert, auch ein eigener aus einem früheren
Lauf, bleibt er stehen. Weicht der neue Wert ab, setzt Johp den Prüf-Tag (`PATIENT_ABWEICHEND`).

### 3.6 Datenschutz

- **Protokolle** nur mit paperless-ID, Codes, Laufzeit; nie Name, Geburtsdatum, Nummern, Absender, Text (Wurzel-`AGENTS.md` Abschnitt 9).
- **Sichtbarkeit:** Die Felder stehen am Dokument und sind für jeden sichtbar, der das Dokument sieht. Neu sind sie als Daten nicht, durchsuchbar und filterbar werden sie aber erst durch Johp. Die Rechte in paperless sind deshalb vorher zu prüfen (4.6).
- **Netz:** nur localhost (Ollama) und der paperless-Host, durchgesetzt wie bei nopaper (E47).
- **Tests nur mit erfundenen Dokumenten** und erfundenen Personen; Soll-Dateien vom Papier, nicht aus der Texterkennung (nopaper E46). Keine Bilder echter Schreiben im Chat.

### 3.7 Zweiter Schritt: Zuordnung und Ablage (nicht Teil der ersten Aufgabe)

Zur Abgrenzung skizziert, damit die erste Stufe dafür taugt:
- **Abgleich mit dem Patientenstamm**, nur lesend. Als sicher gilt nur ein **genauer** Treffer auf Name **und** Geburtsdatum (zusätzlich Versichertennummer, wenn gelesen). Ähnliche Treffer sind nur Vorschläge.
- **Ablage erst nach Bestätigung** durch die MFA, mit Anzeige genau dessen, was abgelegt wird (VORHABEN Grundsatz 4, Muster johm J33). Ob sichere Treffer später ohne Klick abgelegt werden dürfen, wird erst nach einer Messung entschieden.
- Ziel und Weg hängen am Archiv (4.2) und an der Schnittstelle der Praxissoftware (VORHABEN Abschnitt 5).

### 3.8 Messung vor dem Betrieb

Testsatz aus 30–50 **erfundenen** Schreiben der wichtigsten Dokumentarten, mit Soll-Werten. Gemessen
wird je Feld: richtig, leer, falsch. **Ziel für „falsch“ beim Kern ist null**; die Quote „leer“
sagt, wie viel Handarbeit bleibt. Werkzeug nach dem Vorbild von `nopaper test`.

### 3.9 Testseite `johp` (P3, Entwurf)

**Ablauf.** Hochladen (ein oder mehrere PDF) → Datei kommt in den Testordner → Johp liest sie
(Texterkennung, Modellaufruf, Prüfung nach 3.4) → Sidecar neben der Datei → die Liste zeigt je
Dokument Status und gelesene Werte. Ein Dokument nach dem anderen, wie bei nopaper; die Seite zeigt,
was noch wartet.

**Anzeige je Dokument (Vorschlag):** links das Seitenbild, rechts jedes Feld mit Wert und Ergebnis
der Prüfung (im Text belegt / nicht belegt / verworfen mit Code). Dazu Modell, Lesart (Text oder
Bild) und Dauer. Leere Felder werden als leer gezeigt, nicht ausgeblendet, damit sichtbar ist, was
fehlt.

**Sidecar (Vorschlag):** JSON-Datei `<name>.johp.json` neben dem Dokument im Testordner, Kennung
`johp-sidecar/1`: `datei`, `sha256`, `seiten`, `zeit`, `modell`, `extraktor` (`nuextract3` oder
`qwen`), `lesart` (`text`|`bild`), `werte` (wie gelesen, nach der Prüfung), `pruefung` (je Feld
Ergebnis und Code), `hinweise`. Kein CII; der Sidecar von nopaper ist eine Buchungshilfe, dieser
hier nicht.

**Testordner.** Nur für die Testseite, mit Rechten nur für den Dienst. Liegen dort echte Schreiben,
gelten sie als Gesundheitsdaten: Vorschlag ist ein Knopf „Liste leeren“ und automatisches Löschen
von Dokument und Sidecar nach einer festen Frist (z. B. 24 Stunden). Protokolle wie in 3.6, nur
Dateiname, Codes und Dauer.

**Vergleich der Modelle (Vorschlag).** Weil der Verantwortliche NuExtract und Qwen gegenüberstellen
will (Frage vom 2026-12-03), kann die Seite dasselbe Dokument wahlweise mit beiden lesen und die
Werte nebeneinander zeigen. Für Qwen geht das Schema über `format` an Ollama; Pflichtfelder dürfen
dort leer sein (`null`), sonst erfindet das Modell Werte.

**Offen vor dem Bau:**
1. **Wo die Seite läuft:** als Unterseite des Mailarbeitsplatzes neben `/johm` (Anmeldung über
   Open WebUI wie `/johm/admin`, J35; Rechner `llm` mit Grafikkarte) oder als eigener kleiner
   Dienst. Der Mailarbeitsplatz selbst liegt nicht im Repository (johm Abschnitt 7, Punkt 1).
2. **Welche Felder:** nur der Kern nach 3.2 oder das erweiterte Schema vom 2026-12-03 (Anschrift,
   Kontakt, Krankenkasse, Schwangerschaft, Allergien, Medikamente, Notfallkontakt). Das erweiterte
   Schema passt zu einem Aufnahmebogen, nicht zur Ablage, und enthält Angaben, die 3.2 ausschließt.
3. **Testordner:** Pfad, Löschfrist, ob echte Schreiben hinein dürfen.

**Beantwortet am 2026-12-03 (P4):** Ort neben `/johm`; beide Schemata umschaltbar; NuExtract und
Qwen nebeneinander; Löschung nach 72 Stunden. Für das Schema „Aufnahmebogen“ gilt der Ausschluss in
3.2 nicht; es bleibt auf die Testseite beschränkt, bis über seinen Einsatz entschieden ist.

## 4. Offene Punkte

1. **Umfang der Angaben (3.2):** Reichen Name und Geburtsdatum, oder gehören Versichertennummer und Patientennummer dazu? Steht auf Rückläufern (z. B. Laborbefunden) eine Patientennummer aus VisitPlan?
2. **Archiv:** Was ist „das Archiv“: paperless selbst (z. B. Speicherpfad oder Tag je Person), die Patientenakte in VisitPlan oder etwas Drittes? Davon hängen Dokumentarten, Felder und der zweite Schritt ab.
3. **Patientenstamm:** Gibt es einen lesenden Zugang zu VisitPlan (Schnittstelle, Export) für den Abgleich (3.7)?
4. **Mutter und Kind, Sammelbefunde:** Wie wird ein Dokument abgelegt, das zwei Personen betrifft (Neugeborenes, Mutterschaft, Partneruntersuchung)? Vorschlag bis dahin: `MEHRERE_PATIENTEN`, Handarbeit.
5. **Eigener Dienst oder Schritt in nopaper (3.1)**, und auf welchem Rechner (nopaper-VM nur mit CPU oder `llm` mit Grafikkarte). Auf CPU braucht NuExtract im Bild-Modus rund drei Minuten je Dokument (nopaper Abschnitt 12, Punkt 14).
6. **Rechte in paperless:** Wer sieht Dokumente und Felder? Braucht Johp einen eigenen API-Benutzer?
7. **Rechnungen mit Patientenbezug** (z. B. Laborrechnungen je Patientin): Läuft Johp auch auf Dokumenten, die nopaper als Rechnung verarbeitet? Vorschlag: zuerst nicht.
8. **Namen der Tags und Felder** in paperless.
9. **Später:** Fax- und PDF-Anhänge aus johm (johm Abschnitt 7, Punkt 7) über denselben Leser.
10. **Zugang zum AIS für P13** (Nachtrag 2026-12-03 zu 4.3): Die Quelle ist das AIS, entschieden; wie Johp dort sucht, wird später geklärt („wie das später“). Zu klären: Schnittstelle oder lesender Datenbankzugang, Felder (Nachname, Vorname, Geburtsdatum, Versichertennummer, Patientennummer), wo die Abfrage läuft (auf `llm` oder in der Praxis), und dass keine Stammdaten in Protokolle gelangen.
11. **Zusammengehörige Dokumente in einem PDF (P15):** Werden sie als eine Datei abgelegt (reicht für die Zuordnung), oder sollen sie später in einzelne Dokumente getrennt werden (Dokumentgrenzen erkennen, PDF aufteilen)? Das Zweite wäre ein eigenes Vorhaben.
12. **Dokumentarten (P16):** Welche der vorgeschlagenen Arten kommen in der Praxis vor, fehlen welche? Wohin gehen aussortierte interne Dokumente (QM-Ordner in paperless, nicht ablegen, zurück an die Praxis)? Name und Anschrift der eigenen Praxis als Einstellung für die Regel „eigene Praxis als Absender“.
10. **Patientenstamm aus dem Spiegel (Nachtrag 2026-12-04, E87):** Stammdaten liest johp nur aus dem gemeinsamen Spiegel (`patient`, Schlüssel `patid_ext` = Ablageschlüssel im Praxisarchiv), nicht live aus dem AIS oder dem Praxisarchiv. Das beantwortet Punkt 3 für das Lesen und ist die Quelle für den Abgleich nach P13/P14 (PR #124). Welche Spalten johp braucht und wie ein Treffer ohne Tagesstand behandelt wird, ist beim Entwurf des Abgleichs zu entscheiden.
14. **Versuch zur Ablage (P17):** Gibt es einen Testpatienten, auf den abgelegt werden darf? Was bedeuten die beiden Kennzahlen der einfachen Ablage (Dokumenttyp, Archiv)? Entsteht bei der Ablage über die Schnittstelle derselbe Eintrag in der Kartei wie bei der Ablage von Hand? Unter welchem Benutzer meldet sich das Skript an, und läuft es ohne geöffneten Client?
15. **Übergabeordner (P17):** Wo liegt er (Vorschlag: auf dem Server, auf den der Scanner schreibt, nicht auf `llm`), wer darf lesen und schreiben, wie lange bleiben Dokument, Begleitdatei und Quittung liegen?
16. **Ablageschlüssel auf der Platte (P17, P18, E87 Punkt 5):** Für die Übergabe muss der Ablageschlüssel in einer Datei stehen. Entscheidung des DSB: als Ausnahme erlaubt (nur der Schlüssel, nur bis zur Quittung), oder schlägt das Ablage-Skript den Schlüssel selbst im Spiegel nach, sodass johp ihn nie speichert?
17. **Hinweis zur Zählung in diesem Abschnitt:** Der Nachtrag zu E87 steht nach dem Zusammenführen mit P13–P16 hinter Punkt 12 und ist damit Punkt 13; sein Text ist unverändert.
18. **Zuordnung von Hand (P20):** Wo wird die Wahl festgehalten (Sidecar auf `llm`, Begleitdatei im Übergabeordner oder nur im Arbeitsspeicher bis zur Übergabe)? Wer darf zuordnen? Wie wird eine falsche Zuordnung vor der Ablage zurückgenommen? Hängt an 4.16.
19. **Taugt „Stamm ergänzt“ für die Ablage ohne Mensch (P19 Punkt 6)?** Erst nach Bewertungen auf der Testseite zu entscheiden.

## 5. Stand des Baus

**Testseite gebaut mit johm 0.10.58** (Freigabe vom 2026-12-03: „dann bau mal was“), nach P3 und P4.
Nur offline geprüft (`python3 johm/tests/test_johp.py`, 17 Tests); die Seite lief noch nicht im
echten Mailarbeitsplatz.

- **Dateien:** `johm/quelle/johp.py` (Lesen, Prüfen, Sidecar, Testordner), `johp_web.py` (Seite und
  Schnittstelle), `johp.html`, `johp.js`, `johp.css`; eingebunden in `desk.py` mit drei Zeilen,
  ausgeliefert mit dem Installer von johm.
- **Aufruf:** `https://<Host des Mailarbeitsplatzes>/johp/`. Zugang wie `/johm/admin` (J35).
- **Testordner:** `johp/` im Zustandsordner des Mailarbeitsplatzes (Rechte 0700). Je Dokument
  `<id>.pdf`, `<id>.meta.json` (Dateiname, Zeit, Schema, Größe, SHA-256), `<id>.johp.json`
  (Sidecar). PDFs, die root direkt in den Ordner legt, werden übernommen (Schema Ablage). Nach
  72 Stunden gelöscht; „Liste leeren“ löscht sofort.
- **Lesen:** Text der PDF mit `pdftotext`; bei Scans Texterkennung mit `pdftoppm` und `tesseract -l deu`,
  falls vorhanden, sonst Hinweis `KEIN_TEXT_ZUR_PRUEFUNG`. Seitenbilder (170 dpi, erste Seiten plus
  letzte, höchstens drei) für NuExtract. Qwen liest den Text mit dem Schema in `format`, Felder
  dürfen `null` sein. Ein Dokument nach dem anderen.
- **Modelle** (optional in `kalender.json`, sonst Vorgabe): `johp_nuextract` (Vorgabe
  `numind/nuextract3`), `johp_nuextract_eingabe` (`bild` oder `text`, Vorgabe `bild`), `johp_qwen`
  (Vorgabe: das Modell des Mailarbeitsplatzes), `johp_qwen_bild` (leer; gesetzt liest Qwen die
  Seitenbilder mit diesem Modell). Beide gehen an `model_api` des Mailarbeitsplatzes, oder an
  `johp_api`, wenn gesetzt (nur `http://127.0.0.1:<Port>` oder `localhost`). Anlass (2026-12-03): Der
  Modellzugang auf Port 11435 antwortet auf NuExtract mit „Unbekanntes Chatmodell“; Ollama selbst
  läuft auf 11434. Kontext für jeden Aufruf 32768 wie im Mailarbeitsplatz (J19), damit Ollama das
  Modell nicht neu lädt.
- **Prüfung** nach 3.4: Namen und Wörter wörtlich (ganze Wörter, Umlaut-Schreibweisen gleich, nicht
  unscharf), Daten in üblicher Schreibweise im Text, Geburtsdatum plausibel und nicht nur als Datum
  des Schreibens bezeichnet, Versichertennummer mit Prüfziffer, Telefon/PLZ als Ziffernfolge,
  E-Mail wörtlich. Auswahlfelder und Allergien/Medikamente sind „nur Modell, nicht geprüft“.
  Ablage: genau eine Person mit Name, Vorname und Geburtsdatum, sonst `KEIN_PATIENT` bzw.
  `MEHRERE_PATIENTEN`. Aufnahmebogen: `PFLICHTANGABE_FEHLT_…`.
- **Sidecar `johp-sidecar/1`:** Datei, SHA-256, Seiten, Zeit, Schema, Textquelle, Hinweise, je Leser
  Modell, Lesart, Dauer, Fehler, Rohantwort, übernommene Werte, Felder mit Status und Code.
- **Protokoll:** nur Kennung, Codes und Dauer.

**Vor dem ersten Lauf zu prüfen:** ob NuExtract unter dem eingestellten Namen im Ollama von `llm`
geladen ist und ob das Gateway an `model_api` die Rollen `template` und `instructions` durchreicht;
ob `pdftotext`, `pdftoppm`, `pdfinfo` und `tesseract` auf `llm` vorhanden sind (der Installer meldet
fehlende); ob der Reverse-Proxy `/johp/` an den Mailarbeitsplatz weitergibt wie `/johm/`.
**Prüfziffer der Versichertennummer** nur an erfundenen Beispielen geprüft.

**Nachtrag 2026-12-03 (johm 0.10.59, P5, P6, P7):** Dazu je Dokument die Stufe `person` (P7). Testseite in drei Spalten mit Tasten, Markierung
abweichender Lesungen und Zählung über alle Dokumente; `liste` liefert dazu je Dokument `zaehlung`
und `abweichungen`, `dokument` die abweichenden Felder. Offener Punkt 4.1 ist mit P6 beantwortet.

**Nachtrag 2026-12-03 (johm 0.10.60, P8):** Block „Werte im Sidecar“ in der dritten Spalte.

**Nachtrag 2026-12-03 (johm 0.10.63, P9, P10):** Handschrift über zwei Bildlesungen; Qwen liest mit
`johp_qwen_bild` Bild und Text. Einstellung auf `llm`: `"johp_qwen_bild": "qwen3.8:27b"` in
`kalender.json`. Erfolgsquote je Stufe mit Urteilen „stimmt“/„falsch“ (Datei `bewertungen.json`).

**Nachtrag 2026-12-03 (johm 0.10.64, P11, P12):** Barcode der Blankoformularbedruckung als oberste
Stufe; Sidecar mit `barcode` (Muster, Version, Seite, Nachname, Vorname, Geburtsdatum,
Versichertennummer mit `vnr_gueltig`, Kostenträgerkennung, Ausstellungsdatum) und `ausschnitt`.
Auf `llm` vorher: `apt install python3-zxing-cpp python3-pil`. Noch offen: Prüfziffer der
Kostenträgerkennung (IK); Test mit den KBV-Beispielmustern (`Muster.zip`); weiche Aufbereitung
(Rotkanal in Graustufen) nur, wenn ein Lauf über viele Dokumente einen Gewinn zeigt.

**Nachtrag 2026-12-03 (johm 0.10.65):** Knopf „Alle neu lesen“ über der Liste (Wunsch des
Verantwortlichen: „kann man nicht einfach neu lesen? wegwerfen und neu laden klingt ziemlich
aufwändig“). Verwirft alle Sidecars im Testordner; jedes Dokument wird mit seinem Schema neu
gelesen. Die 72-Stunden-Frist zählt weiter ab dem Hochladen; Urteile in der Statistik bleiben.

**Nachtrag 2026-12-03 (johm 0.10.68):** Auswertung der neu gelesenen Dokumente durch den
Verantwortlichen (34 mit Qwen am Bild): 18 beide sicher, 8 zwei Bildlesungen, 3 ohne Person,
5 verworfen. Vier davon zu Recht (die Modelle lesen Name oder Datum verschieden), eines zu Unrecht:
Die Regel „Datum des Schreibens“ (3.4, `GEBURTSDATUM_IST_DOKUMENTDATUM`) prüfte die Wörter vor dem
Datum ohne Wortgrenze, ein Name auf „-den“ galt als „den“. Jetzt nur ganze Wörter. Die Stufe
„zwei Bildlesungen“ heißt in der Anzeige „am Bild gelesen“ (Befund: meist Druck, den die
Texterkennung nicht schafft, nicht Handschrift); Codes und Sidecar bleiben gleich.

**Nachtrag 2026-12-03 (johm 0.10.69, Korrektur zu P11):** Die Annahme in P11, Typ 3 habe immer
dieselben ersten Felder wie Typ 1, stimmt nicht für jedes Muster. Muster 6 (und ähnlich 10) hat an
Feld 04 die Anforderungs-Ident, der Nachname steht an Feld 05; nach der Kostenträgerkennung folgen
Kostenträgername und WOP, die Versicherten-ID steht an Feld 12 (Handbuch BFB 3.4.1, 3.8.1).
Befund des Verantwortlichen: zwei Muster 06 mit Barcode, beide `BARCODE_OHNE_PERSON`. Johp sucht den
Namen jetzt dort, wo zwei Buchstabenfelder direkt vor einem achtstelligen Datum stehen (nur ab Feld
04, 05 oder 06); Kostenträgerkennung und Versicherten-ID werden in den folgenden Feldern an ihrer
Form erkannt. Im Sidecar zeigt `aufbau`, welcher Aufbau gefunden wurde.

**Nachtrag 2026-12-03 (johm 0.10.71, Namensvorsatz):** Befund des Verantwortlichen: Widerspruch,
weil NuExtract „von“ wegließ und Qwen es mitlas („Qwen hat recht“). Beim Vergleich zweier Personen
(P7, Barcode-Abgleich P11) zählt jetzt der Kern des Nachnamens und Vornamens ohne führende
Namensvorsätze, Namenszusätze und Titel (`VORSATZ`: von, vom, zu, van, de, der, ten, Freiherr, Graf,
Dr., Prof. …); Vorname und Geburtsdatum müssen weiter gleich sein. Übernommen wird die volle Form.
Der Abgleich zweier Bildlesungen (P9) bleibt streng. Im Barcode von Muster 6 und 10 werden
Namenszusatz und Vorsatzwort (eigene Felder) vor den Nachnamen gesetzt. Für die Suche im AIS
(P13, P14) gilt dasselbe: siehe dort.

**Nachtrag 2026-12-03 (johm 0.10.72, P10a Bewertung je Modell):** Vorgabe des Verantwortlichen:
„die bewertung macht so wenig sinn“, „günstiger ist Qwen, NuExtract einzeln zu bewerten“, „die
Fehler sollten bewertbar werden“. Bewertet wird jetzt die Lesung **je Modell** (✓/✗ neben dem
Modellnamen, „beide ✓“; Tasten S beide stimmen, N NuExtract falsch, Q Qwen falsch), und zwar bei
**jedem** gelesenen Dokument, auch bei Widerspruch und ohne Person (✗ = Person übersehen oder falsch
gelesen, ✓ = richtig, auch „keine Person, wo keine ist“). Die Seite zeigt eine zweite Tabelle
„Lesung je Modell“ mit Quote und 95-%-Bereich. Die Quote je Stufe (P10) wird daraus abgeleitet: Es
zählen die Modelle, deren Person übernommen wurde (beim Barcode die mit derselben Person); „falsch“
geht vor. `bewertungen.json` speichert je Dokument zusätzlich `leser` (Urteil je Modell), weiter
ohne Inhalte; alte Urteile gelten für die Modelle mit übernommener Person.

**Nachtrag 2026-12-03 (johm 0.10.73, Barcode in Stufen):** Befund des Verantwortlichen: Barcode auf
Seite 2 sichtbar, nicht erkannt. Suchlauf auf `llm` über 214 Dokumente ohne erkannten Barcode
(`bc-suche.py`): 7 hatten doch einen; 2 davon waren die Muster 06 vor 0.10.69 (Zerlegung), 5 wurden
erst mit 400 oder 600 dpi bzw. mit globaler statt lokaler Binarisierung von zxing gelesen. Johp sucht
jetzt in Stufen: 300, 400, 600 dpi, je mit beiden Binarisierungen, Schluss beim ersten lesbaren Code;
etwa 2 s je Dokument ohne Barcode. Im Sidecar zusätzlich `dpi`.

**Nachtrag 2026-12-04 (johm 0.10.80, P18 gebaut):** Freigabe des Verantwortlichen: „bau mal so um, dass man
die Daten aus dem Spiegel erkennt“. Modul `johm/quelle/johp_stamm.py`. Gesucht wird nach dem Lesen und beim
Öffnen eines Dokuments, für die Stufen Barcode, beide sicher, am Bild gelesen und nur ein Modell; bei
Widerspruch und ohne Person nicht. Abfrage im Spiegel nur nach dem Geburtsdatum (ohne gelöschte), der
Vergleich von Nachname (mit und ohne Namensvorsatz) und Vorname geschieht im Code mit `namenskern`.
Zusätzliche Stufe **„Stamm: ähnlich“**, wenn nur der erste Vorname übereinstimmt („Erika“ gelesen,
„Erika Maria“ im Stamm): nie automatisch, bitte prüfen. Bei mehreren Treffern nur die Zahl und ob sich die
Versichertennummern unterscheiden. Liefert der Barcode eine gültige Versichertennummer, zeigt die Seite,
ob sie mit dem Stamm übereinstimmt. **Speicherung wie in P18 Punkt 4 vorgeschlagen:** Sidecar-Block
`stamm` = Stufe, Zahl der Treffer, Suchweg, Stand des Spiegels; die Werte hält das Modul zehn Minuten im
Arbeitsspeicher. Der Block wird beim Öffnen und über den Knopf „Stamm abgleichen“ nachgetragen, auch für
Dokumente, die vor dieser Fassung gelesen wurden; „Stamm nicht erreichbar“ überschreibt nie eine frühere
Stufe. Anzeige: Block „Daten aus dem Spiegel“ mit eigener Farbe, Spalten „gelesen (Dokument)“ und
„Spiegel (Stamm)“. Protokoll: Kennung, Stufe, Zahl, Dauer. Tests: 48, nur erfundene Personen.
**Nicht gebaut:** P14 (Name ohne Geburtsdatum), die Suche mit verworfenen Lesungen (P13 Punkt 1), die
Ablage (P17). **Vor dem ersten Lauf:** Kennwort für `spiegel_johp` setzen und in
`/etc/nopaper-mail/spiegel-johp.pw` ablegen; prüfen, ob der Benutzer vom Rechner `llm` aus zugelassen ist
und die Spalten lesen darf, die die Abfrage nennt (`patid_ext`, `nachname`, `vorname`, `namensvorsatz`,
`geburtsdatum`, `versichertennummer`, `behandler`, `letzter_besuch`, `geloescht`, `stand`).

**Nachtrag 2026-12-04, 22:40 (johm 0.10.80, Zugang zum Spiegel):** Hinweis des Verantwortlichen zu den
Einrichtungsschritten für einen eigenen Benutzer: „Das hat Johm schon erledigt. guck mal da nach.“ johm liest
den Spiegel auf demselben Rechner und im selben Dienst mit dem Benutzer aus `spiegel.benutzer` (Vorgabe
`spiegel_johm`) und dem Credential `spiegel-johm` (J110). Johp nimmt deshalb den eigenen Benutzer
`spiegel_johp` nur, wenn `/etc/nopaper-mail/spiegel-johp.pw` vorhanden ist, und sonst den Zugang von johm.
Das ergänzt P18 Punkt 5; ob es bei einem gemeinsamen Zugang bleibt oder johp nach E87 Punkt 4 einen eigenen
bekommt, entscheidet der Verantwortliche. Für die Abfrage braucht der Benutzer in `patient` zusätzlich zu den
Spalten, die johm liest, `patid_ext`, `namensvorsatz` und `versichertennummer`. Fehlen sie, zeigt die Seite
„Der Benutzer darf im Spiegel nicht alle nötigen Spalten lesen“ statt „nicht erreichbar“; eine abgelehnte
Anmeldung wird ebenfalls benannt. Tests: 50.

**Nachtrag 2026-12-05 (johm 0.10.82, P19 gebaut):** `johp_stamm.lesungen` sammelt je Leser die Felder
`…nachname`, `…vorname`, `…geburtsdatum` (übernommen, sonst gelesen; das Geburtsdatum nur, wenn es sich als
Datum lesen lässt) und die übernommene Person; höchstens acht Lesungen. `passt` vergleicht je Angabe mit
„ja“, „teil“ (nur erster Vorname), „nein“, „fehlt“ (nicht gelesen). Rangfolge der Kandidaten: Geburtsdatum
und beide Namen, dann Geburtsdatum und ein Namensteil, dann Name bei abweichendem Geburtsdatum. Die zweite
Suche nach dem Nachnamen nimmt das längste Wort des gelesenen Nachnamens (`LIKE`), verglichen wird danach im
Code; sie findet deshalb „Mueller“ nicht, wenn im Stamm „Müller“ steht. Gesucht wird nicht, wenn weder ein
Geburtsdatum noch Nachname und Vorname gelesen wurden. Sidecar-Block `stamm` zusätzlich mit `hinweis`
(„uneins“, „verworfen“). Erster Lauf gegen den echten Spiegel am 2026-12-05 mit dem Stand von 0.10.80:
„Stamm bestätigt“ wird angezeigt. Tests: 56. Die neuen Stufen sind am echten Bestand noch nicht gesehen.

**Nachtrag 2026-12-05 (johm 0.10.83, P21 gebaut):** Stufe im Code `name`, Suchweg `name`. Die Bedingung ist
genau: ein einziger Kandidat aus der Namenssuche, bei dem Nachname und Vorname „ja“ sind und das Geburtsdatum
„fehlt“ (kein Leser hat eines gelesen), und keine der Abfragen hat ihre Obergrenze von 200 Zeilen erreicht.
Ein zweiter Kandidat, bei dem nur der erste Vorname stimmt, verhindert die Stufe ebenfalls. Die Namenssuche
läuft je Lesung mit bis zu drei Schreibweisen des längsten Worts im Nachnamen. Zahlen des ersten Laufs mit
0.10.82 stehen im Changelog (0.8.0). Tests: 61. P14 Punkt 5 (eigene Zählstufe „Name ohne Geburtsdatum“ bei
der Lese-Stufe) ist damit nicht gebaut, sondern durch die Stamm-Stufe ersetzt. Am echten Bestand noch nicht gesehen.

**Nachtrag 2026-12-05, 05:15 (Reihenfolge für P19 bis P21, Vorgabe des Verantwortlichen):** „jetzt nur
darstellung. für die korrektur später als entscheidungsauswahl. dann halbautomatisch. immer noch besser als
manuell.“ (1) **Jetzt:** Die Stufen aus dem Stamm – bestätigt, ohne Geburtsdatum, ergänzt, Vorschläge – sind
reine Anzeige auf der Testseite; nichts wird zugeordnet oder abgelegt. (2) **Danach Entscheidungsauswahl**
(P20): In der Nachbearbeitung wählt ein Mensch mit einem Klick unter den Vorschlägen aus dem Stamm oder
bestätigt den einen. (3) **Dann halbautomatisch:** Johp bereitet die Zuordnung vor, ein Mensch gibt sie frei;
erst danach die Ablage (P17). Eine Zuordnung ganz ohne Mensch ist damit für diese Stufen nicht entschieden;
P21 Punkt 3 und 4.19 bleiben offen, bis Bewertungen vorliegen.

**Nachtrag 2026-12-05, 18:10 (P23, Vorgabe des Verantwortlichen):** Für alle Stufen mit genau einer passenden Person im Stamm gilt die Zuordnung als sicher; Punkt 3 des Nachtrags von 05:15 („eine Zuordnung ganz ohne Mensch ist … nicht entschieden“) gilt für diese Stufen nicht mehr. Entscheidungsauswahl (P20) und halbautomatische Freigabe bleiben für „mehr als 1“, für Vorschläge und für „nicht im Stamm“. Noch nichts gebaut.

**Nachtrag 2026-12-05, 18:25 (P23 erweitert, Vorgaben des Verantwortlichen):** „die regel ist aber immer noch: ein eineindeutiger Treffer im Stamm ermöglicht die zuordnung des dokuments zu patienten. nur wenn die Treffermenge <> 1 ist, müsste zur manuellen prüfung“ – zu Weg 5: „ist in der Regel identisch mit 4. nur andere variable“. Damit gilt die Regel **für jedes Merkmal und jede Kombination**; Weg 5 aus P23 (nur Nachname) ist kein Vorschlag mehr, sondern wie Weg 4 sicher bei genau einer Person, ebenso der Vorname allein. **Womit gesucht wird** (Vorschlag der Umsetzung, vom Verantwortlichen als „vermutlich sicherer“ angenommen): von streng nach locker. (1) Mit allen sicher gelesenen Merkmalen (Nachname, Vorname, Geburtsdatum); genau eine Person ⇒ zugeordnet. (2) Bei null Personen wird **genau ein** Merkmal weggelassen, jedes der Reihe nach; passt über alle Varianten zusammen genau eine Person ⇒ zugeordnet (aus drei Merkmalen werden zwei, aus zweien eines). (3) Weiter wird nicht gelockert: Finden zwei von drei gelesenen Merkmalen niemanden, ist das Dokument „nicht im Stamm“ und geht zur manuellen Prüfung, auch wenn ein einzelnes Merkmal genau eine Person träfe. (4) „Sicher gelesen“ heißt wie in P23 Weg 4: beide Leser gleich, oder ein Leser und der andere hat nichts gelesen; widersprechen sich die Leser in einem Merkmal, zählt es als nicht gelesen. (5) Ähnliche Schreibweise (ein oder zwei Zeichen Unterschied, Umlaut-Schreibweisen, ganzer Teil eines Doppelnamens) zählt als passend. **Auswertung im Arbeitsspeicher** (E88): Johp lädt für einen Abgleich Ablageschlüssel, Nachname, Vorname, Namensvorsatz, Geburtsdatum und Versichertennummer aller nicht gelöschten Personen und zählt dort; Behandler und letzter Besuch werden nur für die Treffer nachgelesen. **Zählung:** je Weg eine eigene Zahl, zusätzlich getrennt, ob ein weggelassenes Merkmal nicht gelesen war oder gelesen war und nicht passte. **Messung am Spiegel** (Anteile; Zahlen im privaten Repository): eindeutig über den Nachnamen allein 47,7 % der Personen, über das Geburtsdatum allein 36,4 %, über den Vornamen allein 15,1 %. **Einwand der Umsetzung, gehört:** Ein einmaliger Nachname trifft bei Schreiben für Angehörige, die nicht im Stamm stehen, die falsche Person; unterscheiden kann sie nur der gelesene Vorname. Die getrennte Zählung macht solche Fälle sichtbar. Noch nichts gebaut.

**Nachtrag 2026-12-05, 19:10 (P23 und E88 gebaut, johp 0.9.0 mit johm 0.10.85; Freigabe „bau mal, mich würden die verbesserung interessieren“):** Nur offline mit erfundenen Personen geprüft (71 Tests). **Stufen** (alle mit genau einer Person, alle sicher): `bestaetigt` (drei Merkmale genau), `aehnlich` (drei Merkmale, eines nur als ganzer Teil oder in ähnlicher Schreibweise), `name` (Nachname und Vorname, kein Geburtsdatum gelesen), `ergaenzt` (Geburtsdatum und ein Name, der andere nicht gelesen), `abweichend` (zwei Merkmale passen, das dritte ist gelesen und passt nicht), `einzeln` (nur ein Merkmal gelesen), `einzeln_abweichend` (zwei gelesen, eines passt). Nicht sicher: `mehrere`, `vorschlag`, `keiner`. Im Sidecar steht der Weg als z. B. `vorname+geburtsdatum-nachname`. **Abweichung von Punkt (4) des Nachtrags von 18:25, zur Erhaltung von P19:** Widersprechen sich die Leser in einem Merkmal, zählt es nicht als „nicht gelesen“; es passt, wenn eine der Lesungen zur Person passt (der Stamm entscheidet zwischen den Lesungen, wie seit P19). Passen dadurch zwei Personen, ist es „mehrere“. **Ein Merkmal allein** (`einzeln`, `einzeln_abweichend`) trägt nur, wenn zwei Leser einen Wert gelesen haben, der zur Person passt, oder der Barcode; sonst „Vorschlag“. **Ähnliche Schreibweise:** ein Zeichen Unterschied bei Namen bis fünf Zeichen, sonst zwei; unter vier Zeichen nie. **Folge, die zu prüfen ist:** Passen Nachname und Vorname auf genau eine Person und weicht das gelesene Geburtsdatum ab, ist das jetzt `abweichend` und sicher; bisher waren das Vorschläge (am Bestand vom Morgen etliche der 15, mit 14 bis 16 Jahren Abstand). **Kopie (E88):** geladen werden sechs Spalten aller nicht gelöschten Personen; Behandler und letzter Besuch werden nur für die angezeigten Personen nachgelesen; verworfen am Ende jedes Abgleichs, nach einem Fehler und vom Zeitgeber nach zehn Minuten; aus einer geleerten Kopie wird nie „nicht im Stamm“, sondern „Stamm nicht erreichbar“. Der Dienst läuft mit `MemorySwapMax=0` und `LimitCORE=0`. Die Obergrenze von 200 Zeilen und die Abfragen je Dokument entfallen. **Zählung auf der Seite:** zuerst „sicher zugeordnet n von m“, dann jede Stufe einzeln. **Weiter nur Anzeige:** Es wird nichts zugeordnet oder abgelegt (P17, P20). Am echten Bestand noch nicht gesehen.
