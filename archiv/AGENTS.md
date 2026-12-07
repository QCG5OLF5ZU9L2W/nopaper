# AGENTS.md – Archiv-Dienst

Diese Datei hält fest, **was** der Archiv-Dienst ist und **welche Entscheidungen gefallen sind**. Es gelten die
Regeln aus der `AGENTS.md` im Wurzelverzeichnis, vor allem „Erst dokumentieren, dann bauen“, Abschnitt 2
(Rahmenbedingungen) und Abschnitt 9 (Sicherheit und Datenschutz) sowie E87 und E88 (Spiegel der Stammdaten).

Stand: 2026-12-07. **Entschieden, nichts gebaut.** Entstanden aus johm J126 (Befundanforderung einer Patientin).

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

## 3. Schnittstelle (Kurzform, verbindlich ist `openapi.yaml`)

| Aufruf | Eingabe | Antwort |
|---|---|---|
| `GET /v1/status` | – | Dienst erreichbar, Praxisarchiv verbunden, Fassung |
| `POST /v1/DocumentReference/_search` | `patient`, `type`, `date` (mehrfach, `ge…`/`le…`), optional `_count` | `Bundle` mit `DocumentReference` |
| `GET /v1/Binary/{id}` | – | das Dokument, `application/pdf` (Seiten, die als Bild vorliegen, zu einem PDF zusammengefügt) |

`type` ist zunächst eine eigene, kleine Liste von Befundarten (`abstrich`); welche Kategorien und Beschreibungen des
Praxisarchivs dahinterstehen, legt der Dienst fest (privat dokumentiert).

## 4. Betrieb

- Windows-Rechner mit eingerichtetem Client des Praxisarchivs, 32-Bit-Python (die Bibliotheken des Clients sind 32 Bit).
- Als Windows-Dienst, ohne angemeldeten Benutzer und ohne Dialog. **Noch nicht geprüft**, ob die Anmeldung am Praxisarchiv dann gelingt (Test als geplante Aufgabe unter SYSTEM steht aus).
- HTTPS mit eigenem Zertifikat; der Dienst lauscht nur auf der Adresse im Netz der Nutzer.

## 5. Offen

1. **Port:** Vorschlag TCP 8443 (frei, außerhalb der dynamischen Ports und der Ausschlussbereiche von Windows).
2. **Zugang je Nutzer:** Schlüssel (`Authorization: Bearer …`) oder Client-Zertifikat. Vorschlag: Schlüssel, je Nutzer eigener, im Dienst nur als Hash gespeichert; Client-Zertifikat später, wenn ein Nutzer außerhalb des Praxisnetzes dazukommt.
3. **Beschreibung in der Trefferliste:** Die Beschreibung im Praxisarchiv enthält oft schon das Ergebnis. Vorschlag: standardmäßig nicht, nur mit eigenem Recht je Nutzer (`description`).
4. **Weitere Befundarten** außer `abstrich`.
5. Gültigkeit der Kennungen (Vorschlag 15 Minuten).
6. Ob ein Dokument mit mehreren Seiten als Bild immer zu einem PDF zusammengefügt wird oder auch als Bild abrufbar sein soll.
