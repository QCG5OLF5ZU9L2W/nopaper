# Änderungen – johp (John am Papier)

Neueste Fassung zuerst. Die Nummern P1 ff. verweisen auf die Entscheidungen in `AGENTS.md`.

## Entschieden, nicht gebaut

- **P23 erweitert** (2026-12-05): die Regel „genau eine Person“ gilt für jedes Merkmal und jede Kombination; gesucht wird von streng nach locker, gelockert um höchstens ein Merkmal; ausgewertet im Arbeitsspeicher (E88 in der `AGENTS.md` des Repositorys).
- **Genau eine Person im Stamm ist sicher** (P23, 2026-12-05): passt genau eine Person – über Nachname und Geburtsdatum, Vorname und Geburtsdatum, Name ohne Geburtsdatum oder ein von beiden Lesern gleich gelesenes Geburtsdatum allein –, gilt die Zuordnung als sicher; keine oder mehrere bleiben offen. Nur der Nachname allein ergibt höchstens einen Vorschlag. Jeder Weg wird einzeln gezählt.
- **Abgleich mit dem Spiegel auf der Testseite** (P18, 2026-12-04): Suche nach Name und Geburtsdatum im gemeinsamen Spiegel (E87); Stufen „Stamm bestätigt“, „mehrere im Stamm“, „nicht im Stamm“; Werte aus dem Stamm nur in der Anzeige, im Sidecar nur Stufe und Zahl. Speicherung noch zu bestätigen (4.16).
- **Ablage ins Praxisarchiv als Versuch** (P17, 2026-12-04): Übergabeordner mit Begleitdatei, Ablage-Skript auf einem Windows-Rechner der Praxis, Quittung und Rückprüfung; zuerst mit Testdokument und Testpatient (4.14–4.16).
- **Dokumentarten der Praxis** (P16, 2026-12-03): `ctg` und `intern` neu, weitere vorgeschlagen; Stichworte und Barcode machen die Dokumentart sicher; interne Dokumente (QM) werden als „kein Patientendokument“ aussortiert.
- **Bestätigung über zwei Seiten** (P15, 2026-12-03): ein Wert, der auf zwei verschiedenen Seiten gleich gelesen wird, zählt wie im Text belegt; zuerst über seitenweise Texterkennung. Trennen zusammengehöriger Dokumente offen (4.11).
- **Name ohne Geburtsdatum** (P14, 2026-12-03): steht kein Geburtsdatum auf dem Dokument, sucht Johp im AIS nach Nachname und Vorname; genau ein Treffer führt zur automatischen Ablage, mehrere oder keiner zur manuellen. Bis dahin eigene Stufe „Name ohne Geburtsdatum“.
- **Abgleich mit dem Patientenstamm im AIS** (P13, 2026-12-03): auch verworfene Lesungen dienen als Suchbegriff; genau ein passender Patient ergibt die Stufe „Stamm bestätigt“ mit den Werten aus dem Stamm, Ähnliches nur als Vorschlag. Zugang zum AIS noch offen (4.10).
- **Sichere Identifikation = Name, Vorname, Geburtsdatum** (P6, 2026-12-03); alles andere ist Zusatz.
- **Rahmen der Testseite** (P4, 2026-12-03): neben `/johm`, Schemata „Ablage“ und „Aufnahmebogen“ umschaltbar, NuExtract und Qwen nebeneinander, Testordner wird nach 72 Stunden geleert.
- **Testseite `johp`** (P3, 2026-12-03): Dokumente hochladen, in einem Testordner lesen, Sidecar mit den gelesenen Daten schreiben, Werte zur Kontrolle anzeigen. Entwurf in Abschnitt 3.9; drei Fragen vor dem Bau offen.
- **Johp als drittes Vorhaben der John-Familie** (P1, 2026-12-02): John am Papier neben johm und johv, eigenes Verzeichnis `johp/`.
- **Erste Aufgabe: Patientendaten mit NuExtract lesen** (P2, 2026-12-02), damit Dokumente im Archiv der richtigen Person zugeordnet abgelegt werden können. Pflichtenheft mit Vorschlägen und offenen Punkten in `AGENTS.md`; kein Code.

## 0.1.0 – mit johm 0.10.58 (2026-12-03)

Auf Freigabe des Verantwortlichen („dann bau mal was“). Nur offline geprüft.

- **Testseite `/johp`** (P3, P4): hochladen, lesen mit NuExtract und Qwen nebeneinander, Prüfung gegen den Text, Sidecar `johp-sidecar/1`, Schema „Ablage“ oder „Aufnahmebogen“, Testordner mit Löschung nach 72 Stunden. Einzelheiten in `AGENTS.md` Abschnitt 5.

## 0.2.0 – mit johm 0.10.59 (2026-12-03)

- **Navigation in drei Spalten** (P5): Liste mit Zählung, Seitenbild, Feldvergleich; Tasten ↑/↓, J/K, ←/→; abweichende Lesungen markiert; Upload direkt nach der Dateiauswahl.
- **Anzeige „beide sicher“** (P7): Stufe je Dokument (beide sicher, nur ein Modell, Widerspruch, keine Person) in Liste, Detail und Zählung.

## 0.3.0 – mit johm 0.10.60 (2026-12-03)

- **Werte im Sidecar zusätzlich** (P8): Block unter dem Feldvergleich mit den übernommenen Werten je Modell, wie im Sidecar gespeichert.

## 0.4.0 – mit johm 0.10.63 (2026-12-03)

- **Handschrift** (P9): Qwen liest mit `johp_qwen_bild` Seitenbild und Text; ein Wert, der nicht im Text steht, wird übernommen, wenn beide Modelle ihn am Bild gleich lesen (`ZWEI_BILDLESUNGEN`); solche Personen sind nie „beide sicher“.
- **Erfolgsquote** (P10): Urteile „stimmt“/„falsch“ je Dokument (Tasten S/F), Quote und 95-%-Bereich je Stufe; die Urteile bleiben über die Löschung hinaus, ohne Inhalte.

## 0.5.0 – mit johm 0.10.64 (2026-12-03)

- **Barcode zuerst** (P11): PDF417 der Blankoformularbedruckung wird gelesen; liefert er Name, Vorname und Geburtsdatum, ist das die oberste Stufe „Barcode“, die Modelle werden dagegen abgeglichen. Braucht `python3-zxing-cpp` und `python3-pil`.
- **Personalienfeld als Ausschnitt** (P12): beide Leser bekommen immer einen vergrößerten Ausschnitt oben links von Seite 1 (400 dpi), ohne Schwarzweiß-Aufbereitung.

## 0.5.1 – mit johm 0.10.65 (2026-12-03)

- **Alle neu lesen**: ein Knopf liest alle Dokumente im Testordner mit der aktuellen Fassung neu, ohne sie neu hochzuladen.

## 0.5.2 – mit johm 0.10.68 (2026-12-03)

- **Geburtsdatum nicht mehr fälschlich als Datum des Schreibens verworfen**: die Regel prüft nur noch ganze Wörter („den“, „vom“, „Datum“ …); ein Name auf „-den“ vor dem Geburtsdatum löste sie aus.
- **Anzeige „am Bild gelesen“** statt „zwei Bildlesungen (Handschrift?)“.

## 0.5.3 – mit johm 0.10.69 (2026-12-03)

- **Barcode von Muster 6 und 10 gelesen**: dort steht vor dem Namen die Anforderungs-Ident; bisher wurde der Barcode deshalb als „ohne Person“ verworfen.

## 0.5.4 – mit johm 0.10.71 (2026-12-03)

- **Namensvorsatz kein Widerspruch mehr**: „von Muster“ und „Muster“ mit gleichem Vorname und Geburtsdatum sind dieselbe Person; übernommen wird die volle Form. Barcode von Muster 6/10 mit Vorsatzwort.

## 0.5.5 – mit johm 0.10.72 (2026-12-03)

- **Bewertung je Modell** (P10a): ✓/✗ für NuExtract und Qwen einzeln, bei jedem gelesenen Dokument, auch bei Fehlern; Tabelle „Lesung je Modell“; Tasten S, N, Q.
- Kleinigkeiten: Bereich in der Statistik bricht nicht mehr um, weniger Leerraum im Barcode-Block.

## 0.5.6 – mit johm 0.10.73 (2026-12-03)

- **Barcode in Stufen**: 300, 400, 600 dpi, je mit lokaler und globaler Binarisierung; findet Codes, die bei 300 dpi verloren gingen.

## 0.6.0 – mit johm 0.10.80 (2026-12-04)

Freigabe „bau mal so um, dass man die Daten aus dem Spiegel erkennt“. Nur offline geprüft.

- **Abgleich mit dem Spiegel auf der Testseite** (P18): Für jede übernommene Person (Barcode, beide sicher, am Bild gelesen, nur ein Modell) sucht Johp im gemeinsamen Spiegel genau nach Geburtsdatum, Kern des Nachnamens und Vorname. Stufen „Stamm bestätigt“, „Stamm: ähnlich“ (nur der erste Vorname stimmt), „Stamm: mehrere“, „nicht im Stamm“, „Stamm nicht erreichbar“.
- **Anzeige:** eigener, farbig abgesetzter Block „Daten aus dem Spiegel“ mit Stand des Spiegels; bei genau einem Treffer die gelesenen Werte neben denen aus dem Stamm, dazu Ablageschlüssel, zuletzt da und Behandler. Stufe als Marke in der Liste und als Zahl in der Zählung.
- **Knopf „Stamm abgleichen“:** gleicht alle gelesenen Dokumente ab, ohne sie neu zu lesen.
- **Sidecar:** nur der Block `stamm` mit Stufe, Zahl der Treffer, Suchweg und Stand – keine Werte aus dem Spiegel (E87 Punkt 5).
- **Einrichtung:** Kennwort des Benutzers `spiegel_johp` in `/etc/nopaper-mail/spiegel-johp.pw` (root, 0600); Abschnitt `spiegel` in `kalender.json` wie bei johm. Fehlt eines davon, bleibt die Seite wie bisher.
- **Zugang:** Ohne eigene Kennwortdatei liest Johp den Spiegel mit dem Zugang von johm (gleicher Dienst, gleicher Rechner). Fehlende Spaltenrechte und eine abgelehnte Anmeldung werden auf der Seite benannt.

## 0.6.1 – mit johm 0.10.81 (2026-12-05)

- **Einheitliche Spalten:** Der Spiegel-Block und der Feldvergleich darunter haben dieselbe Spaltenteilung. Überschrift „Stamm: Leserechte fehlen“ bzw. „Stamm: Anmeldung abgelehnt“, wenn der Spiegel erreichbar ist, aber nicht gelesen werden darf.
- **Erster Lauf gegen den echten Spiegel (2026-12-05):** Abgleich läuft mit dem Zugang von johm, nachdem dessen Benutzer die Spalten `patid_ext`, `namensvorsatz` und `versichertennummer` lesen darf.

## 0.7.0 – mit johm 0.10.82 (2026-12-05)

Freigabe „kann man so machen“ nach dem ersten Lauf gegen den Spiegel. Nur offline geprüft.

- **Suche mit allen Lesungen** (P19): je Leser und Person, was an Nachname, Vorname und Geburtsdatum gelesen wurde, auch verworfen oder nur am Bild gelesen. Gesucht wird nach jedem gelesenen Geburtsdatum; passt darüber niemand, nach dem Nachnamen.
- **Widerspruch:** Lesen die Modelle verschiedene Personen und passt genau eine Person im Stamm vollständig zu einer Lesung, gilt „Stamm bestätigt“ mit dem Vermerk „Modelle uneins“.
- **Teilangaben:** Geburtsdatum und ein Namensteil gelesen, der andere gar nicht, genau eine Person im Stamm: neue Stufe „Stamm ergänzt“; die Seite zeigt, was aus dem Stamm ergänzt ist. Nie automatisch.
- **Vorschläge:** In allen nicht eindeutigen Fällen bis zu fünf Personen aus dem Stamm mit Ablageschlüssel, Name, Geburtsdatum, zuletzt da, Behandler; abweichende Angaben sind markiert. Neue Stufe „Stamm: Vorschläge“.
- **Namensvorsatz am Ende** („Erika von“) gilt beim Personenvergleich wie am Anfang.
- **Entschieden, nicht gebaut:** Zuordnung von Hand und Ablage danach (P20).

## 0.8.0 – mit johm 0.10.83 (2026-12-05)

Freigabe „machen wir so. schreibe fest und bau“. Nur offline geprüft.

- **Erster Lauf mit 0.10.82 am Bestand von 228 Dokumenten** (nur Zahlen): „Stamm bestätigt“ 179 (vorher 159), „ähnlich“ 4, „ergänzt“ 0, „mehrere“ 1, „Vorschläge“ 22, „nicht im Stamm“ 10, nicht gesucht 12. Befund des Verantwortlichen: Die Vorschläge sind praktisch alle derselbe Fall – Name gelesen, kein Geburtsdatum auf dem Dokument.
- **Name ohne Geburtsdatum** (P21, setzt P14 um): kein Geburtsdatum gelesen, Nachname und Vorname stimmen genau mit einer Lesung überein (auch einer verworfenen), genau eine Person im Stamm trägt diesen Namen → eigene Stufe „Stamm bestätigt (ohne Geb.-Datum)“. Mehrere Namensgleiche, nur der erste Vorname oder ein gelesenes, abweichendes Geburtsdatum bleiben Vorschläge.
- **Spalte „passt“:** Jeder Vorschlag nennt im Klartext, was übereinstimmt, abweicht oder nicht gelesen wurde.
- **Umlaute in der Namenssuche:** „Mueller“ und „Müller“ finden einander.
- **Doppelvorname** (P22): Ein ganzer Teil des Vornamens genügt für „teilweise passend“, gleich an welcher Stelle („Lena“ bei „Anna-Lena“ im Stamm).
- **Reihenfolge festgelegt:** jetzt nur Anzeige, danach Entscheidungsauswahl, dann halbautomatisch.

## 0.8.1 – mit johm 0.10.84 (2026-12-06)

Freigabe „1. nehmen wir. bitte dokumentier und wir ändern nur das.“ Nur offline geprüft (64 Tests).

- **Eingang über den Testordner** (P24): beschrieben, was es schon gab – PDFs, die direkt im Testordner liegen, werden übernommen und gelesen.
- **Sicherer gemacht:** Eine Datei wird erst zehn Sekunden nach der letzten Änderung übernommen. Eine nicht lesbare, falsche oder zu große Datei hält die anderen nicht mehr auf und wird nach 72 Stunden gelöscht. Das Protokoll nennt die Zahl übernommener und liegen gebliebener Dateien.

## 0.9.0 – mit johm 0.10.85 (2026-12-06)

Freigabe „bau mal, mich würden die verbesserung interessieren“. Nur offline geprüft (71 Tests).

- **Genau eine Person im Stamm ist sicher** (P23): gezählt wird von streng nach locker, gelockert um höchstens ein Merkmal. Neue Stufen „ein Merkmal weicht ab“, „nur ein Merkmal“ und „ein Merkmal, eines weicht ab“; „ähnlich“, „ergänzt“ und „ohne Geburtsdatum“ gelten jetzt als sicher, der Hinweis „bitte prüfen“ entfällt dort.
- **Ähnliche Schreibweise** zählt als passend (ein bis zwei Zeichen), ebenso ein ganzer Teil eines Doppelnamens beim Nachnamen.
- **Ein Merkmal allein** trägt nur, wenn beide Leser es gleich gelesen haben; sonst Vorschlag.
- **Stamm im Arbeitsspeicher** (E88): einmal je Abgleich geladen, danach in jedem Fall verworfen; Dienst ohne Auslagerung und ohne Speicherabbild.
- **Zählung:** „sicher zugeordnet n von m“ und jede Stufe einzeln.
- Weiterhin nur Anzeige; zugeordnet oder abgelegt wird nichts.
