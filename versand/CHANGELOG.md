# Änderungen – Versanddienst

Neueste Fassung zuerst. Die Nummern V1–V10 und die Nachträge verweisen auf `AGENTS.md`.

## 0.1.0 (2026-12-08)

- **Installer für Ubuntu 26.04 LTS** (`install.sh`): Gokapi 2.2.4 von GitHub mit Prüfung der SHA-256, eigener
  Systembenutzer, Daten unter `/var/lib/versanddienst`, `config.json` vom Installer (der Einrichtungs-Assistent ohne
  Anmeldung wird nie gestartet), Administratorkonto über `--deployment-password` mit verdeckt abgefragtem Passwort,
  Dienst `versanddienst.service` mit Härtung und Netzsperre (nur `localhost` und die OPNsense), ufw. Ein zweiter Lauf
  aktualisiert nur Programm und Dienst.
- **Betrieb** (`BETRIEB.md`): Pfadregeln für Caddy auf der OPNsense (öffentlich nur die Abholseite, `/api/*` nur von
  `llm`), Verwaltung über SSH-Tunnel, Aussehen über `custom/`, bewusste Grenzen.
- Tests: `python3 versand/tests/test_install.py` (24, offline). Nicht auf einer echten VM gelaufen.
