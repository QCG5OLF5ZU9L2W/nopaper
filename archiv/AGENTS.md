# AGENTS.md – Archiv-Dienst

Diese Datei hält fest, **was** der Archiv-Dienst ist und **welche Entscheidungen gefallen sind**. Es gelten die
Regeln aus der `AGENTS.md` im Wurzelverzeichnis, vor allem „Erst dokumentieren, dann bauen“, Abschnitt 2
(Rahmenbedingungen) und Abschnitt 9 (Sicherheit und Datenschutz) sowie E87 und E88 (Spiegel der Stammdaten).

Stand: 2026-12-07. **Entschieden, nichts gebaut.** Entstanden aus johm J126 (Befundanforderung einer Patientin).

**Nachtrag 2026-12-07, 14:10:** Fassung 0.1.0 **gebaut** (Freigabe „merge && bau“). Weil der Dienst durchgehend herstellerspezifisch ist (Programmierschnittstelle, Tabellen, Zwischenspeicher), liegt der Code im privaten Repository der Praxis; diese Datei und `openapi.yaml` bleiben die verbindliche, herstellerneutrale Beschreibung. Offline getestet mit einem nachgebildeten Archiv; am echten Archiv noch nicht als Dienst gelaufen.

## 1. Ziel

Ein kleiner Dienst auf einem Rechner mit dem Client des Praxisarchivs. Er gibt Dokumente einer Person **nur lesend**
über eine **herstellerneutrale** Schnittstelle heraus. Alles, was zum Praxisarchiv eines bestimmten Herstellers gehört
(Programmierschnittstelle, Tabellen, Kategorien, Zwischenspeicher, Dateiformate), bleibt im Dienst. Die Nutzer
(johm, später etwa eine Web-App oder ein Nextcloud-Plugin) kennen nur die Schnittstelle.

Einzelheiten zum Praxisarchiv der Praxis (Hersteller, Klassen, Tabellen, Adressen, Messwerte) stehen im privaten
Repository der Praxis, nicht hier.

## 2. Entscheidungen

| # | Entscheidung |
|---|---|
| A1 | **Eigener Dienst mit eigener Schnittstelle** (Vorgabe des Verantwortlichen, zugleich DSB, vom 2026-12-07: „Der Dienst wird angesprochen und promotet die Methoden als abstrakte API nach außen. Das wäre mir lieber.“; johm J126 Punkt 9). Der Dienst wird aufgerufen; er holt keine Aufträge ab. |
| A2 | **Nur lesend.** Keine Ablage, keine Änderung, kein Löschen im Praxisarchiv über diese Schnittstelle. Die Ablage bleibt ein eigener Weg (johp P17). |
| A3 | **Mehrere, einzeln zugelassene Nutzer** („die API ist abstrakt und llm muss nicht alles machen. Am Ende steht vermutlich eine WebApp, die sich daran bedient, ggf. sogar nur ein Nextcloud Plugin.“; J126 Punkt 10). Je Nutzer eigener, einzeln widerrufbarer Zugang und eigene Freigabe in der Firewall; das Protokoll nennt den Nutzer. **Jeder neue Nutzer ist eine Entscheidung des DSB** (wie E87 Punkt 7). |
| A4 | **Modell: REST mit JSON, beschrieben in OpenAPI, Ressourcen und Felder nach FHIR R4** („1. und 2. machen sinn“ – „klingt einfach und sinnvoll“; J126 Punkt 11). Ressourcen `DocumentReference` und `Binary`, Suche als `POST /v1/DocumentReference/_search` mit Formularparametern im Körper, Antwort als `Bundle` (`searchset`). Kein voller FHIR-Server; der Schritt zu echtem FHIR (Profile, Codes) bleibt möglich. Beschreibung: `openapi.yaml`. Bedienbar mit `curl`. |
| A5 | **Der Schlüssel der Person steht nie in der URL**, nur im Körper der Anfrage (URLs landen in Protokollen von Proxys und Servern). Schlüssel ist `patid_ext` aus dem Spiegel (E87 Punkt 3). |
| A6 | **Kennungen sind undurchsichtig und kurzlebig.** Die `id` einer `DocumentReference` verrät keine Nummern des Praxisarchivs; sie gilt nur eine begrenzte Zeit, nur für den Nutzer, der gesucht hat, und liegt nur im Arbeitsspeicher des Dienstes. |
| A7 | **Kurzlebige Datei beim Holen** (Entscheidung des DSB vom 2026-12-07, J126 Punkt 6): Das Praxisarchiv gibt ein Dokument nur als Datei heraus. Der Dienst holt es in einen eigenen Ordner, liest es sofort ein und löscht die Datei, auch nach einem Fehler. |
| A8 | **Kopie im Zwischenspeicher des Clients löschen** (Entscheidung des DSB vom 2026-12-07, J126 Punkt 7): Der Client des Praxisarchivs legt beim Holen eine eigene Kopie ab und räumt nicht zuverlässig auf. Der Dienst löscht die Datei, die durch sein Holen dort entstanden oder geändert ist, auch nach einem Fehler. |
| A9 | **Datum ist das Datum der Ablage** (Befund vom 2026-12-07 an einer Testperson). Das Feld `date` heißt genau das; Suchen nach einem Zeitraum brauchen beim Nutzer einen Puffer nach hinten. |
| A10 | **Jeder Treffer wird von einem Menschen angesehen**, bevor er die Praxis verlässt: In derselben Kategorie liegen auch Dokumente ohne Bezug zur Person (Befund vom 2026-12-07). Der Dienst entscheidet nichts über die Herausgabe. |
| A11 | **Protokoll nur Metadaten:** Nutzer, Aufruf, Anzahl der Treffer, Größe, Dauer, Fehlercode. Nie Person, Beschreibung, Dateiname oder Inhalt. |
| A12 | **Je Anfrage verbinden und trennen.** Jede Verbindung zählt beim Praxisarchiv als Anmeldung; ein dauernd verbundener Dienst könnte einen Arbeitsplatz belegen. Aufrufe ins Praxisarchiv laufen nacheinander in einem Thread. |
| A13 | **Alle Dokumente der Person, nicht nur eine Befundart** (Vorgabe des Verantwortlichen vom 2026-12-07: „mach keinen Sinn: Befundarten: erst einmal nur `abstrich`.“). Die Suche liefert alle Dokumente einer Person; `type` (Art = Kategorie des Praxisarchivs) und `date` filtern nur. Welche Arten es gibt, nennt `GET /v1/types`. Eine fachliche Auswahl wie „Abstrich“ trifft der Nutzer (etwa johm über die Beschreibung). |
| A14 | **Wer zugelassen ist, bekommt alles** („wer zugriff hat, darf auch alles bekommen.“). Keine abgestuften Rechte je Feld: Jede `DocumentReference` enthält auch die Beschreibung aus dem Praxisarchiv (`description`, oft schon mit Ergebnis). Die Grenze ist die Zulassung des Nutzers (A3). |
| A15 | **Zugang mit Bearer-Token, die wir festlegen** („die Bearer Token legen wir fest.“). Je Nutzer ein eigenes Token, vom Betreiber vergeben und im Dienst nur als Hash hinterlegt; Widerruf durch Entfernen. |
| A16 | **Zertifikat wie beim Remotedesktop-Server der Praxis (Let's Encrypt)** („als Zertifikat nehmen wir das gleiche wie vom RDS.“). Der Dienst wird deshalb über einen Namen angesprochen, den das Zertifikat abdeckt, nicht über eine IP-Adresse; Erneuerung zusammen mit dem Zertifikat des RDS. Name und Ablage des Zertifikats stehen im privaten Repository. |
| A17 | **Keine Formate ändern, keine Daten verändern** („wir ändern keine Formate und manipulieren keine Daten!“). Jede Datei geht Byte für Byte so heraus, wie das Praxisarchiv sie liefert, mit ihrem eigenen Typ (`application/pdf`, `image/tiff`, `image/jpeg` …): kein Zusammenfügen von Seiten, keine Umwandlung, kein Drehen, kein Schwärzen. Besteht ein Dokument aus mehreren Dateien (z. B. eine Datei je Seite), hat die `DocumentReference` mehrere Anhänge. |
| A18 | **Port 443 und Laufzeit der Token** (Vorgaben des Verantwortlichen vom 2026-12-07: „Port: warum nicht 443?“ – „der Bearer Token sollten 12 Monate haben“). Der Dienst lauscht auf **TCP 443** (auf dem Rechner frei; vor dem Bau prüfen, dass auch keine Windows-HTTP-Reservierung auf 443 liegt). **Bearer-Token gelten 12 Monate** und werden danach neu vergeben; abgelaufene Token weist der Dienst ab (`TOKEN_ABGELAUFEN`). |
| A19 | **Arten so, wie sie im Praxisarchiv heißen** (Antwort des Verantwortlichen vom 2026-12-07 auf die Frage nach neutralen Namen: „die sind eh nicht vernünftig beschriftet.“). Keine eigene Benennung und keine Zuordnung: `GET /v1/types` und `type` in den Treffern geben Nummer und Namen der Kategorie unverändert weiter (folgt aus A17). |
| A20 | **Kennungen der Treffer: zufällig, gültig bis zum Ende des Tages** (Vorgabe des Verantwortlichen vom 2026-12-07: „Zufälliges Kennzeichen, nur kurz gültig aber länger gültig. die fangen an zu arbeiten, dann kommt ne pat. die will was und abends... ach ja da war was.“). Die `id` einer `DocumentReference` ist zufällig (A6), gilt nur für den Nutzer, der gesucht hat, und bis 24:00 Uhr des Tages der Suche (Zeit des Dienstes). Sie liegt nur im Arbeitsspeicher; nach einem Neustart des Dienstes muss neu gesucht werden. Danach `KENNUNG_ABGELAUFEN`. |
| A21 | **Aufräumen hält keine Antwort auf; Dauer je Schritt im Protokoll** (Befund des Verantwortlichen vom 2026-12-07 an der Seite „Archiv“ in johm: „die übertragung ist relativ langsam“; **entschieden, nicht gebaut**; ändert A8 in der Ausführung, nicht im Ziel). Messung an 0.1.0 von `llm` aus: jede Datei brauchte rund 5,3 s, unabhängig von der Größe (1440 B ebenso wie 2,9 MB), und weil der Dienst alles nacheinander abarbeitet, wartete die 19. Vorschau 88 s. Ursache: Nach dem Holen sah der Dienst bis zu 5 s lang alle 0,25 s im Zwischenspeicher des Clients nach einer Kopie (A8), und das Holen hinterlässt dort in der Regel keine; jeder Blick las zudem den ganzen Zwischenspeicher samt Altbestand. (1) Nach dem Holen sieht der Dienst **einmal** nach und löscht eine dabei entstandene Kopie sofort. (2) Eine zeitversetzt geschriebene Kopie räumt er **nach** der Antwort ab: der Stand vor dem Holen wird gemerkt, und solange keine Anfrage wartet, vergleicht der Dienst bis zu 30 s lang in Abständen und löscht, was durch das Holen entstanden ist. Eine neue Anfrage geht immer vor. A8 bleibt erfüllt: Der Dienst löscht weiterhin jede Kopie, die durch sein Holen entsteht, nur nicht mehr, während der Nutzer wartet. (3) Durchsucht wird nur der Unterordner des Zwischenspeichers, in den der Client für das Konto des Dienstes schreibt, nicht der ganze Ordner. (4) Das Protokoll nennt je Anfrage die Dauer der Schritte (Verbindung, Abfrage, Holen, Aufräumen) in Millisekunden, wie bisher ohne Person, Kennung oder Inhalt. Ob die Verbindung je Anfrage neu aufgebaut wird oder offen bleibt, wird erst nach dieser Messung entschieden. Ziel: eine Datei in der Zeit, die das Holen selbst braucht. (5) **Mit maximaler Parallelität** (Vorgabe des Verantwortlichen vom selben Tag: „bau mal“ – „mit maximaler parallelität.“; ändert A12 „ein Auftrag nach dem anderen“): mehrere Archiv-Threads, jeder mit eigener COM-Initialisierung und eigener Verbindung je Auftrag, holen aus einer gemeinsamen Warteschlange; Zahl in der Konfiguration (`parallel`, Vorgabe 6, höchstens 32). johm erzeugt passend bis zu sechs Vorschauen gleichzeitig. **Offen:** ob gleichzeitige Verbindungen beim Hersteller je Verbindung eine Lizenz belegen; zeigt der Client Lizenz- oder Anmeldefehler, wird `parallel` gesenkt. **Gebaut als 0.2.0** (Code im privaten Repository).
| A22 | **Alle Dokumente einer Person in einer Antwort** (Vorgabe des Verantwortlichen vom 2026-12-07 an der Seite „Archiv“ in johm: „ich hätte gerne alle objekte angezeigt“; **entschieden, nicht gebaut**; ändert die Grenze von `_count`). `_count` darf bis zur Grenze `max_treffer` des Dienstes gehen, deren Vorgabe von 50 auf 1000 steigt; `total` nennt weiter die Gesamtzahl. Darüber hinaus (sehr umfangreiche Akten) bleibt die Eingrenzung über Art und Zeitraum; ein Blättern im Dienst (`_offset`) wird erst gebaut, wenn das vorkommt. Jede Antwort vergibt Kennungen für alle enthaltenen Dateien (A20); die Grenze der gespeicherten Kennungen bleibt.

## 3. Schnittstelle (Kurzform, verbindlich ist `openapi.yaml`)

| Aufruf | Eingabe | Antwort |
|---|---|---|
| `GET /v1/status` | – | Dienst erreichbar, Praxisarchiv verbunden, Fassung |
| `GET /v1/types` | – | die Arten (Kategorien des Praxisarchivs, Nummer und Name unverändert, A19) |
| `POST /v1/DocumentReference/_search` | `patient`, optional `type` (mehrfach), `date` (mehrfach, `ge…`/`le…`), `_count` | `Bundle` mit `DocumentReference` (mit Beschreibung, A14) |
| `GET /v1/Binary/{id}` | – | eine Datei, unverändert und mit ihrem eigenen Typ (A17) |

## 4. Betrieb

- Windows-Rechner mit eingerichtetem Client des Praxisarchivs, 32-Bit-Python (die Bibliotheken des Clients sind 32 Bit), installiert in einem Ordner, den normale Benutzer nicht ändern können (eingerichtet am 2026-12-07); der Dienst startet `python.exe` mit vollem Pfad.
- Als Windows-Dienst, ohne angemeldeten Benutzer und ohne Dialog. **Geprüft am 2026-12-07** als geplante Aufgabe unter SYSTEM: Anmeldung am Praxisarchiv, Datenbankabfragen und Erreichbarkeit des Dokumentservers gelingen ohne angemeldeten Benutzer. Ebenso geprüft: das Holen einer Datei unter SYSTEM. Dabei lag die Kopie des Clients (A8) in einem anderen Unterordner seines Zwischenspeichers als beim angemeldeten Benutzer; der Dienst vergleicht deshalb den ganzen Zwischenspeicher vor und nach dem Holen.
- HTTPS mit dem Let's-Encrypt-Zertifikat des Remotedesktop-Servers (A16); der Dienst lauscht nur auf der Adresse im Netz der Nutzer.

## 5. Offen

1. Ablage des Zertifikats als PEM für den Dienst und Neustart nach der Erneuerung (über das bestehende Werkzeug der Erneuerung). Name und Auflösung bei den Nutzern sind geprüft (2026-12-07).

Erledigt am 2026-12-07: Zugang je Nutzer (A15), Beschreibung in der Trefferliste (A14), Befundarten (A13), Zusammenfügen von Bildseiten (entfällt, A17), Zertifikat (A16), Port und Laufzeit der Token (A18), Namen der Arten (A19), Gültigkeit der Kennungen (A20).
