#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Versanddienst (Gokapi) – Installation auf Ubuntu 26.04 LTS, amd64 oder arm64.
# Entscheidungen: versand/AGENTS.md (V1–V10, Abschnitt 5 und Nachtraege), Betrieb: versand/BETRIEB.md.
#
#   sudo bash install.sh
#
# Erster Lauf: fragt Adresse, Namen, IP der OPNsense und das Passwort des Administrators ab, schreibt die
# Konfiguration selbst (der Einrichtungs-Assistent von Gokapi ist beim ersten Start ohne Anmeldung offen und
# wird so nie gestartet), legt das Konto an und startet den Dienst.
# Weitere Laeufe: aktualisieren nur Programm und Dienst; Konfiguration, Konto und Pakete bleiben.
#
# Optional vorab setzen (sonst wird gefragt):
#   OEFFENTLICHE_URL=https://abholung.praxis.de/   Adresse, unter der die OPNsense die Abholseite zeigt
#   PRAXISNAME="Praxis Muster"                     erscheint im Seitentitel
#   WEITERLEITUNG=https://www.praxis.de/           Ziel der Startseite ohne gueltigen Link
#   PROXY_IP=192.0.2.1                             Adresse, mit der die OPNsense die VM erreicht
#   SSH_VON=192.0.2.0/24                           wer per SSH auf die VM darf (Standard: alle)
#   ADMIN_NAME=admin
#   GOKAPI_FASSUNG=2.2.4   GOKAPI_SHA256=<hex>      feste Pruefsumme statt der von GitHub angegebenen
#   PORT=53842   MAX_DATEI_MB=2048   FIREWALL=1    (0 = ufw nicht anfassen)
#   PASSWORT_NEU=1                                  Passwort des Administrators bei einer Aktualisierung neu setzen
set -euo pipefail

VERSION_INSTALLER=0.1.2
GOKAPI_FASSUNG="${GOKAPI_FASSUNG:-2.2.4}"
GOKAPI_SHA256="${GOKAPI_SHA256:-}"
PORT="${PORT:-53842}"
MAX_DATEI_MB="${MAX_DATEI_MB:-2048}"
FIREWALL="${FIREWALL:-1}"
ADMIN_NAME="${ADMIN_NAME:-admin}"
PASSWORT_NEU="${PASSWORT_NEU:-0}"
OEFFENTLICHE_URL="${OEFFENTLICHE_URL:-}"
PRAXISNAME="${PRAXISNAME:-}"
WEITERLEITUNG="${WEITERLEITUNG:-}"
PROXY_IP="${PROXY_IP:-}"
SSH_VON="${SSH_VON:-}"

# Pfade (fuer Tests ueber VERSAND_WURZEL in ein Verzeichnis umlenkbar)
WURZEL="${VERSAND_WURZEL:-}"
OS_RELEASE="${VERSAND_OS_RELEASE:-/etc/os-release}"
PROG="$WURZEL/opt/versanddienst"
DATEN="$WURZEL/var/lib/versanddienst"
UNIT="$WURZEL/etc/systemd/system/versanddienst.service"
BENUTZER=versanddienst

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'FEHLER: %s\n' "$*" >&2; exit 1; }

# --- Pruefungen ------------------------------------------------------------------------------------

pruefe_system() {
  [[ -r "$OS_RELEASE" ]] || die "$OS_RELEASE fehlt"
  local ID="" VERSION_ID=""
  # shellcheck disable=SC1090
  . "$OS_RELEASE"
  [[ "$ID" == ubuntu ]] || die "nur fuer Ubuntu gedacht (gefunden: ${ID:-unbekannt})"
  [[ "$VERSION_ID" == 26.04* ]] || die "nur fuer Ubuntu 26.04 LTS gedacht (gefunden: $VERSION_ID)"
}

architektur() {
  case "$(uname -m)" in
    x86_64) echo amd64 ;;
    aarch64|arm64) echo arm64 ;;
    *) die "Architektur $(uname -m) wird nicht unterstuetzt" ;;
  esac
}

pruefe_url() {  # $1 Name, $2 Wert
  [[ "$2" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?(/.*)?$ ]] || die "$1 muss mit https:// beginnen: $2"
}

pruefe_ip() {
  [[ "$1" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ || "$1" =~ ^[0-9A-Fa-f:]+$ ]] || die "keine IP-Adresse: $1"
}

mit_schraegstrich() { [[ "$1" == */ ]] && echo "$1" || echo "$1/"; }

frage() {  # $1 Variablenname, $2 Text
  local wert="${!1}"
  if [[ -z "$wert" ]]; then
    [[ -t 0 ]] || die "$1 ist nicht gesetzt und es gibt kein Terminal zum Fragen"
    read -r -p "$2: " wert
  fi
  printf -v "$1" '%s' "$wert"
}

# --- Herunterladen und pruefen --------------------------------------------------------------------

release_datei() { echo "gokapi-${1}_linux-${2}.zip"; }  # $1 Fassung, $2 Architektur, z. B. gokapi-2.2.4_linux-amd64.zip

github_sha256() {  # $1 Fassung, $2 Dateiname – SHA-256, die GitHub zur Release-Datei angibt
  curl -fsSL --proto '=https' "https://api.github.com/repos/Forceu/Gokapi/releases/tags/v$1" \
    | python3 -c '
import json, sys
name = sys.argv[1]
for a in json.load(sys.stdin).get("assets", []):
    if a.get("name") == name and str(a.get("digest", "")).startswith("sha256:"):
        print(a["digest"].split(":", 1)[1]); break
' "$2"
}

hole_gokapi() {  # $1 Quelle (URL), $2 erwartete SHA-256, $3 Zielverzeichnis – legt $3/gokapi ab
  local quelle="$1" soll="$2" ziel="$3" tmp ist
  [[ "$soll" =~ ^[0-9a-f]{64}$ ]] || die "keine gueltige SHA-256 fuer Gokapi (GOKAPI_SHA256 setzen)"
  tmp="$(mktemp -d)"
  if ! curl -fsSL --proto '=https,file' -o "$tmp/gokapi.zip" "$quelle"; then
    rm -rf "$tmp"; die "Herunterladen fehlgeschlagen: $quelle"
  fi
  ist="$(sha256sum "$tmp/gokapi.zip" | cut -d' ' -f1)"
  if [[ "$ist" != "$soll" ]]; then
    rm -rf "$tmp"; die "Pruefsumme stimmt nicht (erwartet $soll, erhalten $ist)"
  fi
  unzip -q -o "$tmp/gokapi.zip" -d "$tmp/x"
  local bin
  # Das Programm am Inhalt erkennen (ELF), nicht am Namen: der Name im Archiv ist je Fassung verschieden.
  local f
  bin=""
  while IFS= read -r -d '' f; do
    if [[ "$(head -c 4 "$f" | od -An -tx1 | tr -d ' \n')" == 7f454c46 ]]; then bin="$f"; break; fi
  done < <(find "$tmp/x" -maxdepth 3 -type f -name 'gokapi*' -print0 | sort -z)
  if [[ -z "$bin" ]]; then rm -rf "$tmp"; die "im Archiv liegt kein Programm gokapi"; fi
  mkdir -p "$ziel"
  install -m 0755 "$bin" "$ziel/gokapi"
  rm -rf "$tmp"
}

# --- Dateien erzeugen ------------------------------------------------------------------------------

schreibe_konfiguration() {  # $1 Datei – nur beim ersten Lauf
  local datei="$1"
  ( umask 077
  KONF_URL="$(mit_schraegstrich "$OEFFENTLICHE_URL")" KONF_NAME="$PRAXISNAME" KONF_WEITER="$WEITERLEITUNG" \
  KONF_PORT="$PORT" KONF_DATEN="$DATEN_IM_DIENST/data" KONF_ADMIN="$ADMIN_NAME" KONF_MAX="$MAX_DATEI_MB" \
  python3 - "$datei" <<'PY'
import json, os, secrets, string, sys
abc = string.ascii_letters + string.digits
salz = lambda: "".join(secrets.choice(abc) for _ in range(30))
e = os.environ
konf = {
    "Authentication": {
        "Method": 0, "SaltAdmin": salz(), "SaltFiles": salz(), "Username": e["KONF_ADMIN"],
        "HeaderKey": "", "OauthProvider": "", "OAuthClientId": "", "OAuthClientSecret": "",
        "OauthGroupScope": "", "OAuthRecheckInterval": 12, "OAuthGroups": [], "OnlyRegisteredUsers": False,
    },
    "Port": ":" + e["KONF_PORT"],
    "ServerUrl": e["KONF_URL"],
    "RedirectUrl": e["KONF_WEITER"],
    "PublicName": e["KONF_NAME"],
    "DataDir": e["KONF_DATEN"],
    "DatabaseUrl": "sqlite://" + e["KONF_DATEN"] + "/gokapi.sqlite",
    "ConfigVersion": 22,          # Gokapi 2.2.4; neuere Fassungen heben die Konfiguration selbst an
    "MaxFileSizeMB": int(e["KONF_MAX"]),
    "MaxMemory": 50,
    "ChunkSize": 45,
    "MaxParallelUploads": 4,
    "Encryption": {"Level": 0, "Cipher": None, "Salt": "", "Checksum": "", "ChecksumSalt": ""},
    "UseSsl": False,              # TLS macht Caddy auf der OPNsense
    "PicturesAlwaysLocal": False,
    "SaveIp": False,              # V9: keine IP-Adressen im Protokoll
    "IncludeFilename": False,     # kein Dateiname in der URL
}
with open(sys.argv[1], "x", encoding="utf-8") as f:
    json.dump(konf, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY
  )
}

schreibe_umgebung() {  # $1 Datei – Einstellungen ueber Umgebungsvariablen
  cat > "$1" <<EOF
# Versanddienst – vom Installer geschrieben, wird bei jedem Lauf ersetzt
GOKAPI_CONFIG_DIR=$DATEN_IM_DIENST/config
GOKAPI_DATA_DIR=$DATEN_IM_DIENST/data
GOKAPI_PORT=$PORT
GOKAPI_TRUSTED_PROXIES=$PROXY_IP
GOKAPI_LENGTH_ID=32
GOKAPI_MIN_LENGTH_PASSWORD=8
GOKAPI_MAX_FILESIZE=$MAX_DATEI_MB
TZ=Europe/Berlin
EOF
}

schreibe_unit() {  # $1 Datei
  local erlaubt="127.0.0.1 ::1 $PROXY_IP"
  cat > "$1" <<EOF
# Versanddienst (Gokapi) – vom Installer $VERSION_INSTALLER geschrieben, wird bei jedem Lauf ersetzt
[Unit]
Description=Versanddienst (Gokapi)
After=network-online.target
Wants=network-online.target

[Service]
User=$BENUTZER
Group=$BENUTZER
WorkingDirectory=$DATEN_IM_DIENST
EnvironmentFile=$DATEN_IM_DIENST/umgebung
ExecStart=$PROG_IM_DIENST/gokapi
Restart=on-failure
RestartSec=5
UMask=0077

# Nur die OPNsense und localhost; Gokapi braucht keine Verbindung nach aussen (Nachtrag 08:30 (c))
IPAddressDeny=any
IPAddressAllow=$erlaubt
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX

# Keine Auslagerung, keine Speicherabbilder (wie E88)
MemorySwapMax=0
LimitCORE=0

NoNewPrivileges=yes
CapabilityBoundingSet=
AmbientCapabilities=
ProtectSystem=strict
ReadWritePaths=$DATEN_IM_DIENST
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
ProtectProc=invisible
# Kein ProcSubset=pid: Gokapi liest /proc/stat und /proc/meminfo und stuerzt ohne sie ab (Installer 0.1.2)
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
SystemCallFilter=~@privileged

[Install]
WantedBy=multi-user.target
EOF
}

# --- Ablauf ----------------------------------------------------------------------------------------

passwort_abfragen() {
  local a b
  [[ -t 0 ]] || die "Das Passwort des Administrators wird nur am Terminal abgefragt"
  while :; do
    read -r -s -p "Passwort fuer den Administrator \"$ADMIN_NAME\" (mindestens 12 Zeichen): " a; echo
    read -r -s -p "Wiederholen: " b; echo
    [[ "$a" == "$b" ]] || { echo "Die Eingaben sind verschieden."; continue; }
    [[ ${#a} -ge 12 ]] || { echo "Zu kurz."; continue; }
    break
  done
  ADMIN_PASSWORT="$a"
}

passwort_setzen() {
  # Gokapi nimmt das Passwort nur als Argument an; es steht damit kurz in der Prozessliste der VM.
  ( cd "$DATEN" && runuser -u "$BENUTZER" -- bash -c 'set -a; . ./umgebung; set +a; exec "$0" --deployment-password "$1"' \
      "$PROG/gokapi" "$ADMIN_PASSWORT" >/dev/null ) \
    || die "Konto konnte nicht angelegt werden"
  unset ADMIN_PASSWORT
}

firewall() {
  [[ "$FIREWALL" == 1 ]] || { log "Firewall wird nicht angefasst (FIREWALL=0)"; return; }
  command -v ufw >/dev/null || apt-get install -y ufw
  log "Firewall: SSH von ${SSH_VON:-ueberall}, Port $PORT nur von $PROXY_IP"
  ufw default deny incoming >/dev/null
  ufw default allow outgoing >/dev/null
  if [[ -n "$SSH_VON" ]]; then ufw allow from "$SSH_VON" to any port 22 proto tcp >/dev/null
  else ufw allow 22/tcp >/dev/null; fi
  ufw allow from "$PROXY_IP" to any port "$PORT" proto tcp >/dev/null
  ufw --force enable >/dev/null
}

main() {
  [[ $EUID -eq 0 ]] || die "bitte als root ausfuehren (sudo bash install.sh)"
  pruefe_system
  local arch datei quelle soll erster=0
  arch="$(architektur)"
  [[ -f "$DATEN/config/config.json" ]] || erster=1

  if [[ $erster == 1 ]]; then
    frage OEFFENTLICHE_URL "Oeffentliche Adresse der Abholseite (https://…)"
    frage PRAXISNAME "Name der Praxis (Seitentitel)"
    frage WEITERLEITUNG "Website der Praxis (Ziel der Startseite, https://…)"
    frage PROXY_IP "IP-Adresse, mit der die OPNsense diese VM erreicht"
    pruefe_url OEFFENTLICHE_URL "$OEFFENTLICHE_URL"
    pruefe_url WEITERLEITUNG "$WEITERLEITUNG"
    passwort_abfragen
  else
    # Bei einer Aktualisierung die OPNsense-Adresse aus der bisherigen Umgebung nehmen
    [[ -n "$PROXY_IP" ]] || PROXY_IP="$(sed -n 's/^GOKAPI_TRUSTED_PROXIES=//p' "$DATEN/umgebung" 2>/dev/null || true)"
    frage PROXY_IP "IP-Adresse, mit der die OPNsense diese VM erreicht"
    [[ "$PASSWORT_NEU" == 1 ]] && passwort_abfragen
  fi
  pruefe_ip "$PROXY_IP"
  [[ "$PORT" =~ ^[0-9]+$ ]] || die "PORT ist keine Zahl"

  log "Pakete"
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ca-certificates curl unzip python3 >/dev/null

  log "Gokapi $GOKAPI_FASSUNG ($arch)"
  datei="$(release_datei "$GOKAPI_FASSUNG" "$arch")"
  quelle="https://github.com/Forceu/Gokapi/releases/download/v$GOKAPI_FASSUNG/$datei"
  soll="$GOKAPI_SHA256"
  if [[ -z "$soll" ]]; then
    soll="$(github_sha256 "$GOKAPI_FASSUNG" "$datei" || true)"
    [[ -n "$soll" ]] || die "GitHub nennt keine Pruefsumme fuer $datei – bitte GOKAPI_SHA256 setzen"
  fi
  echo "SHA-256: $soll"
  hole_gokapi "$quelle" "$soll" "$PROG/$GOKAPI_FASSUNG"
  ln -sfn "$PROG/$GOKAPI_FASSUNG/gokapi" "$PROG/gokapi"

  log "Benutzer und Verzeichnisse"
  id "$BENUTZER" >/dev/null 2>&1 || useradd --system --home-dir "$DATEN" --shell /usr/sbin/nologin "$BENUTZER"
  install -d -m 0700 -o "$BENUTZER" -g "$BENUTZER" "$DATEN" "$DATEN/config" "$DATEN/data"
  install -d -m 0755 -o root -g root "$DATEN/custom"     # Aussehen: custom.css, public.js, favicon.png
  schreibe_umgebung "$DATEN/umgebung"
  chown root:"$BENUTZER" "$DATEN/umgebung"; chmod 0640 "$DATEN/umgebung"

  if [[ $erster == 1 ]]; then
    log "Konfiguration"
    schreibe_konfiguration "$DATEN/config/config.json"
    chown "$BENUTZER:$BENUTZER" "$DATEN/config/config.json"
  fi
  [[ -n "${ADMIN_PASSWORT:-}" ]] && { log "Konto des Administrators"; passwort_setzen; }

  log "Dienst"
  schreibe_unit "$UNIT"
  systemctl daemon-reload
  systemctl enable versanddienst.service >/dev/null 2>&1
  systemctl restart versanddienst.service
  firewall

  sleep 2
  if systemctl is-active --quiet versanddienst.service; then
    log "Fertig. Gokapi $GOKAPI_FASSUNG laeuft auf Port $PORT."
  else
    die "Der Dienst laeuft nicht: journalctl -u versanddienst -n 50"
  fi
  cat <<EOF

Naechste Schritte (versand/BETRIEB.md):
  1. Caddy auf der OPNsense: $OEFFENTLICHE_URL -> diese VM, Port $PORT, Pfadregeln aus BETRIEB.md.
  2. Verwaltung nur ueber einen Tunnel:  ssh -L $PORT:127.0.0.1:$PORT <diese VM>
     dann http://127.0.0.1:$PORT/admin – dort einen API-Schluessel nur mit "Upload" fuer johm anlegen.
EOF
}

# In der VM laufen Programm und Daten an den echten Pfaden; Tests lenken nur die Dateien um.
PROG_IM_DIENST=/opt/versanddienst
DATEN_IM_DIENST=/var/lib/versanddienst

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
