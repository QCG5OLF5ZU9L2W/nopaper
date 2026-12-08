# Änderungen – Versanddienst

Neueste Fassung zuerst. Die Nummern V1–V10 und die Nachträge verweisen auf `AGENTS.md`.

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
