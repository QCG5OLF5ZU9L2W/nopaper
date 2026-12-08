# Versanddienst – Betrieb

Gokapi 2.2.4 auf einer eigenen VM (Ubuntu 26.04 LTS) in der DMZ, davor Caddy auf der OPNsense.
Entscheidungen: `versand/AGENTS.md` (V1–V10, Abschnitt 5 und Nachträge).

## 1. Installation auf der VM

```
sudo bash install.sh
```

Der Installer fragt beim ersten Lauf: öffentliche Adresse der Abholseite, Name der Praxis, Website der Praxis (Ziel,
wenn jemand die Adresse ohne gültigen Link aufruft: `/` → `/index` → Website), die
IP-Adresse, mit der die OPNsense die VM erreicht, und das Passwort des Administrators (verdeckt, mindestens
12 Zeichen). Alles außer dem Passwort lässt sich vorab als Umgebungsvariable setzen (Kopf von `install.sh`).

Was er tut:

- Gokapi 2.2.4 von GitHub laden, SHA-256 prüfen (Angabe von GitHub oder `GOKAPI_SHA256`), nach
  `/opt/versanddienst/2.2.4/gokapi`, Verweis `/opt/versanddienst/gokapi`.
- Systembenutzer `versanddienst`, Daten in `/var/lib/versanddienst/{config,data}` (0700), Aussehen in
  `/var/lib/versanddienst/custom` (Abschnitt 4).
- `config.json` selbst schreiben (der Einrichtungs-Assistent von Gokapi ist beim ersten Start ohne Anmeldung offen
  und wird so nie gestartet): Verschlüsselung keine, `SaveIp` aus, kein Dateiname in der URL, TLS aus (macht die
  OPNsense).
- Konto des Administrators mit `--deployment-password` anlegen.
- Dienst `versanddienst.service` mit Härtung, Netzsperre (nur `localhost` und die OPNsense), ohne Auslagerung und
  Speicherabbilder.
- ufw: eingehend nur SSH (`SSH_VON`, sonst von überall) und der Port von Gokapi (Standard 53842) nur von der OPNsense.
  `FIREWALL=0` lässt ufw in Ruhe.

Ein zweiter Lauf aktualisiert Programm, Umgebung und Dienst; Konfiguration, Konto und Pakete bleiben. Andere Fassung:
`GOKAPI_FASSUNG=… GOKAPI_SHA256=… sudo -E bash install.sh`. Neues Passwort: `PASSWORT_NEU=1`.

## 2. Caddy auf der OPNsense

Ziel: `https://<öffentliche Adresse>` → `http://<VM>:53842`. Aus dem Internet nur die Abholseite, die API nur von
`llm`, alles andere gesperrt. Gokapi liest die echte Adresse der Patientin aus `X-Forwarded-For` (die OPNsense steht
in `GOKAPI_TRUSTED_PROXIES`), damit die Bremse gegen Raten je Person wirkt und nicht für alle zusammen.

Pfadregeln (in der Oberfläche von os-caddy als Handler je Pfad, für `/api/*` mit einer Zugriffsliste nur für `llm`):

| Pfad | Zugriff |
|---|---|
| `/`, `/index`, `/d`, `/d/*`, `/dh/*`, `/downloadFile`, `/error`, `/error-*` | alle |
| `/assets/*`, `/css/*`, `/js/*`, `/custom/*`, `/serviceworker/*`, `/main.wasm` | alle |
| `/favicon*`, `/site.webmanifest`, `/robots.txt` | alle |
| `/api/*` | nur `llm` |
| alles andere (`/admin`, `/login`, `/logout`, `/apiKeys`, `/users`, `/logs`, `/apidocumentation/*`, `/forgotpw`, `/publicUpload`, `/uploadChunk`, `/filerequests`, …) | gesperrt (403) |

Gleichwertig als Caddyfile (zum Vergleich mit der Oberfläche):

```
abholung.example.org {
    @oeffentlich path / /index /d /d/* /dh/* /downloadFile /error /error-* /assets/* /css/* /js/* /custom/* /serviceworker/* /main.wasm /favicon* /site.webmanifest /robots.txt
    @api_llm {
        path /api/*
        remote_ip 192.0.2.50
    }
    handle @oeffentlich {
        reverse_proxy 198.51.100.10:53842
    }
    handle @api_llm {
        reverse_proxy 198.51.100.10:53842
    }
    handle {
        respond 403
    }
}
```

`192.0.2.50` steht für `llm`, `198.51.100.10` für die VM.

**Wichtig:** `llm` steht bewusst nicht im Netz der VM und erreicht die OPNsense von außen. In die Access List für
`/api/*` gehört deshalb die **öffentliche Adresse des Anschlusses von `llm`** (feste IP), nicht seine interne Adresse.
Alle Rechner hinter diesem Anschluss kommen damit bis zur API; hochladen kann trotzdem nur, wer den API-Schlüssel hat.

## 3. Verwaltung

Nur über einen Tunnel auf die VM:

```
ssh -L 53842:127.0.0.1:53842 <VM>
```

Dann `http://127.0.0.1:53842/admin`. Einmalig: unter „API“ einen Schlüssel **nur mit „Upload“** für johm anlegen.
Der Schlüssel kommt auf `llm` als Credential für johm (wie das Token des Archiv-Dienstes), nie in Konfiguration oder
Protokoll.

## 4. Aussehen

Dateien nach `/var/lib/versanddienst/custom/` (root, lesbar für den Dienst), danach
`systemctl restart versanddienst`:

- `custom.css` – Farben, Schrift, Logo
- `public.js` – Texte der Abholseite auf Deutsch
- `favicon.png` – 512 × 512

Nach jeder Änderung die Zahl in `custom/version.txt` erhöhen, damit Browser die neue Fassung laden.

**Ab Installer 0.2.0** schreibt der Installer `custom.css`, `public.js`, `version.txt` und die Schrift Lato selbst (V11–V15).
Er fragt beim ersten Lauf mit 0.2.0 den Namen der Praxis für die Fußzeile, die Website, die Adresse von Impressum und
Datenschutz und die Farbe der Praxis (`#RRGGBB`) und merkt sie in `/var/lib/versanddienst/aussehen.json`; spätere Läufe
fragen nicht mehr (`AUSSEHEN_NEU=1` fragt neu). Favicon: `FAVICON_DATEI=/pfad/favicon.png` (PNG, 512 × 512). Von Hand
geänderte Dateien überschreibt der nächste Lauf; eine fremde `custom.css` oder `public.js` bleibt als `….vorher-<Zeit>`.
Das neue Aussehen gilt nur auf den öffentlichen Seiten (`public.js` setzt die Klasse `vo`), die Verwaltung bleibt dunkel.
Die Schrift liegt unter `/custom/Lato-*.ttf` derselben Adresse; Caddy muss `/custom/*` durchlassen (bei „alles offen außer
`/api/*` und `/login`“ der Fall).

## 4a. Tägliche Aktualisierung (V16, ab Installer 0.3.0)

- **Ubuntu:** `unattended-upgrades` spielt täglich alle Pakete aus `…-security` und `…-updates` der eigenen Fassung ein
  (`/etc/apt/apt.conf.d/20auto-upgrades`, `52versanddienst-unattended-upgrades`; Zeitgeber `apt-daily` und
  `apt-daily-upgrade` von Ubuntu). Keine fremden Quellen, kein Wechsel der Ubuntu-Fassung, alte Kernel werden entfernt.
- **Neustart:** nur wenn ein Update ihn verlangt (`/var/run/reboot-required`), um **03:30** (`NEUSTART_UM=HH:MM`).
  Die Abholseite ist dann ein bis zwei Minuten weg; Gokapi startet als Dienst wieder, Pakete bleiben.
- **Gokapi:** `versanddienst-pruefen.timer` fragt täglich gegen 07:15 bei GitHub die neueste Fassung ab und meldet eine
  neuere – im Protokoll und bei der Anmeldung per SSH, mit dem Befehl zum Einspielen. Es wird nichts heruntergeladen.
  Einspielen von Hand: Änderungen von Gokapi lesen, dann `GOKAPI_FASSUNG=<neu> sudo -E bash install.sh` (Prüfsumme wie
  in Abschnitt 1).
- **Nachsehen:**
  - `journalctl -t versanddienst-pruefen -n 20` – Ergebnis des Vergleichs mit GitHub
  - `less /var/log/unattended-upgrades/unattended-upgrades.log` – was Ubuntu eingespielt hat
  - `systemctl list-timers 'apt-daily*' versanddienst-pruefen.timer` – wann es das nächste Mal läuft
  - `sudo unattended-upgrade --dry-run --debug` – Probelauf ohne Änderung
- **Voraussetzung OPNsense:** ausgehend HTTPS von der VM zu den Spiegeln von Ubuntu (`archive.ubuntu.com`,
  `security.ubuntu.com` bzw. der eingetragene Spiegel) und zu `api.github.com`; ins Praxisnetz weiterhin nichts (V2).
- **Abschalten:** `AKTUALISIEREN=0 sudo -E bash install.sh` entfernt die eigenen Dateien und den Zeitgeber;
  `20auto-upgrades` gehört dem Ubuntu-Paket und bleibt.

## 5. Grenzen (bewusst)

- Sperre nach Fehlversuchen nur je IP-Adresse, Löschen nach Abruf oder Ablauf spätestens nach einer Stunde
  (V6/V7 gelockert).
- Dateien liegen unverschlüsselt auf der VM; Passwörter der Dateien in 2.2.4 als gesalzenes SHA-1. Schutz über die
  Verschlüsselung der VM bzw. ihres Wirts – offen.
- Kein TOTP bis zum Beitrag an Gokapi.
- Keine Sicherung der VM-Daten (V7): Pakete sind kurzlebig; neu aufsetzen = Installer erneut laufen lassen und den
  API-Schlüssel für johm neu anlegen.
