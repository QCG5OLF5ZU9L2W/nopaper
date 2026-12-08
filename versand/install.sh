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
# Aussehen der oeffentlichen Seiten (V11–V15; beim ersten Lauf mit 0.2.0 gefragt, dann in aussehen.json gemerkt):
#   FUSS_NAME="Praxis Muster"                      Name in der Fusszeile, verlinkt auf FUSS_URL
#   FUSS_URL=https://www.praxis.de/                Website der Praxis
#   IMPRESSUM_URL=https://www.praxis.de/impressum/ Impressum und Datenschutz
#   FARBE=#336699                                  Farbe der Praxis fuer den Verlauf zur Mitte
#   FAVICON_DATEI=/root/favicon.png                optional: PNG 512 x 512
#   AUSSEHEN_NEU=1                                 gemerkte Werte verwerfen und neu fragen
# Taegliche Aktualisierung (V16):
#   AKTUALISIEREN=1                                0 = nichts einrichten bzw. eigene Dateien wieder entfernen
#   NEUSTART_UM=03:30                              Neustart nach Updates, nur wenn noetig
set -euo pipefail

VERSION_INSTALLER=0.3.0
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
FUSS_NAME="${FUSS_NAME:-}"
FUSS_URL="${FUSS_URL:-}"
IMPRESSUM_URL="${IMPRESSUM_URL:-}"
FARBE="${FARBE:-}"
FAVICON_DATEI="${FAVICON_DATEI:-}"
AUSSEHEN_NEU="${AUSSEHEN_NEU:-0}"
LATO_DIR="${VERSAND_LATO_DIR:-/usr/share/fonts/truetype/lato}"
AKTUALISIEREN="${AKTUALISIEREN:-1}"
NEUSTART_UM="${NEUSTART_UM:-03:30}"

# Pfade (fuer Tests ueber VERSAND_WURZEL in ein Verzeichnis umlenkbar)
WURZEL="${VERSAND_WURZEL:-}"
OS_RELEASE="${VERSAND_OS_RELEASE:-/etc/os-release}"
PROG="$WURZEL/opt/versanddienst"
DATEN="$WURZEL/var/lib/versanddienst"
UNIT="$WURZEL/etc/systemd/system/versanddienst.service"
BENUTZER=versanddienst
APT_KONF="$WURZEL/etc/apt/apt.conf.d"
PRUEFEN="$WURZEL/usr/local/sbin/versanddienst-pruefen"
PRUEF_UNIT="$WURZEL/etc/systemd/system/versanddienst-pruefen"   # .service und .timer
MOTD="$WURZEL/etc/update-motd.d/90-versanddienst"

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

# --- Aussehen der oeffentlichen Seiten (V11–V15) ----------------------------------------------------

pruefe_farbe() { [[ "$1" =~ ^#[0-9A-Fa-f]{6}$ ]] || die "FARBE muss die Form #RRGGBB haben: $1"; }

pruefe_name() {  # $1 Text – eine Zeile, 1 bis 120 Zeichen, keine Steuerzeichen
  [[ -n "$1" && ${#1} -le 120 && "$1" != *[[:cntrl:]]* ]] || die "FUSS_NAME: eine Zeile, hoechstens 120 Zeichen"
}

aussehen_werte() {  # gemerkte Werte aus aussehen.json, fehlende fragen
  local gemerkt="$DATEN/aussehen.json" name url imp farbe
  if [[ -f "$gemerkt" && "$AUSSEHEN_NEU" != 1 ]]; then
    { IFS= read -r -d '' name; IFS= read -r -d '' url; IFS= read -r -d '' imp; IFS= read -r -d '' farbe; } < <(python3 - "$gemerkt" <<'PY'
import json, sys
w = json.load(open(sys.argv[1], encoding="utf-8"))
for k in ("name", "url", "impressum", "farbe"):
    sys.stdout.write(str(w.get(k, "")) + "\0")
PY
) || true
    [[ -n "$FUSS_NAME" ]] || FUSS_NAME="$name"
    [[ -n "$FUSS_URL" ]] || FUSS_URL="$url"
    [[ -n "$IMPRESSUM_URL" ]] || IMPRESSUM_URL="$imp"
    [[ -n "$FARBE" ]] || FARBE="$farbe"
  fi
  if [[ -z "$FUSS_URL" && -n "$WEITERLEITUNG" ]]; then FUSS_URL="$WEITERLEITUNG"; fi
  frage FUSS_NAME "Name der Praxis in der Fusszeile (verlinkt auf die Website)"
  frage FUSS_URL "Website der Praxis fuer den Link in der Fusszeile (https://…)"
  frage IMPRESSUM_URL "Adresse von Impressum und Datenschutz (https://…)"
  frage FARBE "Farbe der Praxis fuer den Hintergrund (#RRGGBB)"
  pruefe_name "$FUSS_NAME"
  pruefe_url FUSS_URL "$FUSS_URL"
  pruefe_url IMPRESSUM_URL "$IMPRESSUM_URL"
  pruefe_farbe "$FARBE"
  if [[ -n "$FAVICON_DATEI" ]]; then pruefe_favicon "$FAVICON_DATEI"; fi
}

pruefe_favicon() {  # $1 Datei – PNG, 512 x 512 (Gokapi custom/favicon.png)
  python3 - "$1" <<'PY' || die "FAVICON_DATEI muss ein PNG mit 512 x 512 Pixeln sein: $1"
import struct, sys
k = open(sys.argv[1], "rb").read(24)
assert k[:8] == b"\x89PNG\r\n\x1a\n" and k[12:16] == b"IHDR" and struct.unpack(">II", k[16:24]) == (512, 512)
PY
}

setze_seitentitel() {  # $1 config.json – PublicName (Seitentitel, Vorschau in Messengern) = Name aus der Fusszeile
  [[ -f "$1" ]] || return 0
  A_NAME="$FUSS_NAME" python3 - "$1" <<'PY'
import json, os, sys
pfad, name = sys.argv[1], os.environ["A_NAME"]
with open(pfad, encoding="utf-8") as f:
    konf = json.load(f)
if konf.get("PublicName") == name:
    sys.exit(0)
konf["PublicName"] = name
modus = os.stat(pfad).st_mode & 0o777
with open(pfad + ".neu", "w", encoding="utf-8") as f:
    json.dump(konf, f, indent=2, ensure_ascii=False)
    f.write("\n")
os.chmod(pfad + ".neu", modus)
os.replace(pfad + ".neu", pfad)
print("Seitentitel: " + name)
PY
}

schreibe_aussehen() {  # $1 custom-Ordner, $2 aussehen.json – custom.css, public.js, Lato, version.txt, Favicon
  local ordner="$1" gemerkt="$2" f
  for f in Lato-Regular.ttf Lato-Bold.ttf; do
    [[ -f "$LATO_DIR/$f" ]] || die "$LATO_DIR/$f fehlt (Paket fonts-lato)"
    install -m 0644 -o root -g root "$LATO_DIR/$f" "$ordner/$f"
  done
  if [[ -n "$FAVICON_DATEI" ]]; then install -m 0644 -o root -g root "$FAVICON_DATEI" "$ordner/favicon.png"; fi
  A_NAME="$FUSS_NAME" A_URL="$FUSS_URL" A_IMP="$IMPRESSUM_URL" A_FARBE="$FARBE" python3 - "$ordner" "$gemerkt" <<'PY'
import colorsys, hashlib, json, os, sys, time
ordner, gemerkt = sys.argv[1], sys.argv[2]
e = os.environ
werte = {"name": e["A_NAME"], "url": e["A_URL"], "impressum": e["A_IMP"], "farbe": e["A_FARBE"].upper()}
MARKE = "versanddienst: vom Installer geschrieben"

def rgb(h): return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
def hexa(t): return "#%02X%02X%02X" % tuple(max(0, min(255, round(x))) for x in t)
r, g, b = rgb(werte["farbe"])
hell = hexa(c + 0.7 * (255 - c) for c in (r, g, b))                 # sehr helle Fassung fuer die Mitte (V13)
hu, _l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
ton = lambda l, sat: hexa(x * 255 for x in colorsys.hls_to_rgb(hu, l, min(1.0, sat)))
knopf, schrift, text2, rand = ton(0.27, max(s, 0.45)), ton(0.14, max(s, 0.35)), ton(0.24, max(s * 0.5, 0.2)), ton(0.70, max(s * 0.6, 0.25))

css = f"""/* {MARKE} (versand/AGENTS.md V13, V15) – Aenderungen gehen beim naechsten Lauf verloren */
@font-face{{font-family:"Lato";src:url("Lato-Regular.ttf") format("truetype");font-weight:400;font-style:normal;font-display:swap}}
@font-face{{font-family:"Lato";src:url("Lato-Bold.ttf") format("truetype");font-weight:700;font-style:normal;font-display:swap}}
html.vo body{{background:radial-gradient(ellipse at center,{hell} 0%,{hell} 22%,{werte["farbe"]} 100%) fixed !important;color:{schrift} !important;font-family:"Lato",system-ui,sans-serif}}
html.vo body::after{{box-shadow:none}}
html.vo .card,html.vo .file-card{{background:rgba(255,255,255,.86) !important;border:1px solid {rand} !important;border-radius:14px;box-shadow:0 10px 30px rgba(0,0,0,.10) !important;color:{schrift} !important}}
html.vo .card-body{{background:transparent !important;color:{schrift} !important}}
html.vo .card-title,html.vo .filename-text,html.vo .text-white{{color:{schrift} !important}}
html.vo .dark-list-item{{background:#fff !important;border-color:{rand} !important;color:{text2} !important}}
html.vo .icon-container{{background:{hell};color:{knopf}}}
html.vo .btn-primary,html.vo .btn-outline-light{{background:{knopf} !important;border-color:{knopf} !important;color:#fff !important}}
html.vo .form-control{{border-color:{rand};color:{schrift};background:#fff}}
html.vo footer,html.vo .text-white-50{{color:{text2} !important}}
/* Layout wie im Mockup (0.2.1): ohne Kopf, Karte mittig, 460 px, linksbuendig */
html.vo header{{display:none !important}}
html.vo main{{margin:auto 0 !important;width:100%;display:flex;justify-content:center}}
html.vo main .row,html.vo main .col{{width:100%;max-width:460px;margin:0 auto;padding:0}}
html.vo .card,html.vo .file-card{{width:100% !important;max-width:460px !important;margin:0 auto}}
html.vo .card-body{{text-align:left;padding:36px 40px !important}}
html.vo .card-body form{{display:flex;flex-direction:column;gap:14px}}
html.vo .card-body form br,html.vo .card-title+br{{display:none}}
html.vo .card-title{{font-size:26px;font-weight:700;margin:0 0 12px}}
html.vo .vo-text{{margin:0 0 4px;font-size:16px;line-height:1.5;color:{text2}}}
html.vo .vo-label{{display:block;font-size:14px;font-weight:700;margin:0 0 6px;color:{schrift}}}
html.vo .vo-hinweis{{margin:18px 0 0;font-size:13px;line-height:1.45;color:{text2}}}
html.vo .form-control{{height:46px;font-size:18px;border-radius:8px}}
html.vo .card-body .btn{{width:100%;min-height:48px;font-size:17px;font-weight:700;border-radius:8px}}
html.vo footer{{padding:16px 0 4px}}
@media (max-width:520px){{html.vo .card-body{{padding:28px 22px !important}}}}
html.vo footer{{text-align:center}}
html.vo footer a{{color:{schrift};text-decoration:underline}}
html.vo footer .klein{{font-size:.8em}}
"""

TEXTE = {
    "Password required": "Ihre Dokumente",
    "Continue": "Weiter",
    "Incorrect password!": "Code falsch. Bitte erneut eingeben.",
    "Download": "Dokumente herunterladen",
    "Size": "Größe",
    "File not found": "Nicht mehr verfügbar",
    "The link may have expired or the file has been downloaded too many times.":
        "Der Link ist abgelaufen oder wurde schon genutzt. Bitte wenden Sie sich an die Praxis.",
}
js = f"""// {MARKE} (versand/AGENTS.md V11, V12) – Aenderungen gehen beim naechsten Lauf verloren
(function () {{
  "use strict";
  var W = {json.dumps(werte, ensure_ascii=True)};
  var TEXTE = {json.dumps(TEXTE, ensure_ascii=True)};
  document.documentElement.classList.add("vo");
  document.documentElement.lang = "de";
  function link(text, url, klasse) {{
    var a = document.createElement("a");
    a.href = url; a.textContent = text; a.target = "_blank"; a.rel = "noopener noreferrer";
    if (klasse) a.className = klasse;
    return a;
  }}
  function fuss() {{
    var f = document.querySelector("footer");
    if (!f) return;
    var p = document.createElement("p"), klein = document.createElement("span");
    klein.className = "klein";
    klein.append("mit ", link("Gokapi", "https://github.com/Forceu/Gokapi"));
    p.append(link(W.name, W.url), " \\u00b7 ", link("Impressum und Datenschutz", W.impressum), " \\u00b7 ", klein);
    f.replaceChildren(p);
  }}
  function texte() {{
    var gang = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), n, t;
    while ((n = gang.nextNode())) {{
      if (n.parentNode && n.parentNode.closest && n.parentNode.closest("footer")) continue;
      t = n.nodeValue.trim();
      if (t && Object.prototype.hasOwnProperty.call(TEXTE, t)) n.nodeValue = n.nodeValue.replace(t, TEXTE[t]);
    }}
    var feld = document.getElementById("passwordFile");
    if (feld) {{ feld.placeholder = "Code eingeben"; feld.setAttribute("aria-label", "Code"); feld.autocomplete = "off"; }}
    document.title = document.title.replace("Password required", "Code erforderlich");
  }}
  function absatz(klasse, text) {{ var p = document.createElement("p"); p.className = klasse; p.textContent = text; return p; }}
  function passwortseite() {{
    var feld = document.getElementById("passwordFile");
    if (!feld || document.querySelector(".vo-text")) return;
    var titel = document.querySelector(".card-title"), karte = document.querySelector(".card-body");
    if (titel) titel.after(absatz("vo-text", "Bitte geben Sie Ihren pers\u00f6nlichen Code ein, den Sie von der Praxis erhalten haben."));
    var label = document.createElement("label");
    label.className = "vo-label"; label.htmlFor = "passwordFile"; label.textContent = "Code";
    feld.before(label);
    if (karte) karte.append(absatz("vo-hinweis", "Der Link l\u00e4sst sich nur so oft \u00f6ffnen, wie die Praxis angegeben hat, und gilt nur bis zum genannten Datum."));
  }}
  function los() {{ texte(); passwortseite(); fuss(); }}
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", los); else los();
}})();
"""

def sichern(pfad):
    # Eine Datei, die nicht vom Installer stammt, bleibt als .vorher-<Zeit> erhalten.
    if os.path.exists(pfad) and MARKE not in open(pfad, encoding="utf-8", errors="replace").read(400):
        os.replace(pfad, pfad + ".vorher-" + time.strftime("%Y%m%d%H%M%S"))

for name, inhalt in (("custom.css", css), ("public.js", js)):
    ziel = os.path.join(ordner, name)
    sichern(ziel)
    with open(ziel + ".neu", "w", encoding="utf-8") as f:
        f.write(inhalt)
    os.chmod(ziel + ".neu", 0o644)
    os.replace(ziel + ".neu", ziel)
fav = os.path.join(ordner, "favicon.png")
teile = css + js + (hashlib.sha256(open(fav, "rb").read()).hexdigest() if os.path.exists(fav) else "")
with open(os.path.join(ordner, "version.txt"), "w") as f:              # Gokapi braucht eine ganze Zahl
    f.write(str(int(hashlib.sha256(teile.encode()).hexdigest()[:7], 16)) + "\n")
os.chmod(os.path.join(ordner, "version.txt"), 0o644)
with open(gemerkt + ".neu", "w", encoding="utf-8") as f:
    json.dump(werte, f, ensure_ascii=False, indent=2)
    f.write("\n")
os.chmod(gemerkt + ".neu", 0o644)
os.replace(gemerkt + ".neu", gemerkt)
PY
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

# --- Taegliche Aktualisierung (V16) ----------------------------------------------------------------

pruefe_uhrzeit() { [[ "$1" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]] || die "NEUSTART_UM muss die Form HH:MM haben: $1"; }

schreibe_apt_aktualisierung() {  # $1 Verzeichnis apt.conf.d – Ubuntu-Pakete taeglich, Neustart nur wenn noetig
  install -d -m 0755 "$1"
  cat > "$1/20auto-upgrades" <<APTEOF
// Versanddienst V16 – vom Installer $VERSION_INSTALLER geschrieben, wird bei jedem Lauf ersetzt
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
APTEOF
  cat > "$1/52versanddienst-unattended-upgrades" <<APTEOF
// Versanddienst V16 – vom Installer $VERSION_INSTALLER geschrieben, wird bei jedem Lauf ersetzt.
// Ergaenzt 50unattended-upgrades von Ubuntu: nur die Quellen der eigenen Fassung, Neustart nachts nur wenn noetig.
#clear Unattended-Upgrade::Allowed-Origins;
Unattended-Upgrade::Allowed-Origins {
        "\${distro_id}:\${distro_codename}";
        "\${distro_id}:\${distro_codename}-security";
        "\${distro_id}:\${distro_codename}-updates";
};
Unattended-Upgrade::DevRelease "false";
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
Unattended-Upgrade::Remove-New-Unused-Dependencies "true";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-WithUsers "true";
Unattended-Upgrade::Automatic-Reboot-Time "$NEUSTART_UM";
Unattended-Upgrade::SyslogEnable "true";
Dpkg::Options {
        "--force-confdef";
        "--force-confold";
};
APTEOF
  chmod 0644 "$1/20auto-upgrades" "$1/52versanddienst-unattended-upgrades"
}

schreibe_pruefen() {  # $1 Skript – vergleicht die eingespielte Gokapi-Fassung mit der neuesten bei GitHub, laedt nichts
  install -d -m 0755 "$(dirname "$1")"
  cat > "$1" <<'PRUEFEOF'
#!/usr/bin/env bash
# Versanddienst V16 (3): meldet eine neuere Gokapi-Fassung. Laedt nichts herunter und fuehrt nichts aus.
# Vom Installer geschrieben, wird bei jedem Lauf ersetzt. Protokoll: journalctl -t versanddienst-pruefen
set -uo pipefail
PROG="${VERSAND_PROG:-/opt/versanddienst}"
DATEN="${VERSAND_DATEN:-/var/lib/versanddienst}"
API="${VERSAND_GITHUB_API:-https://api.github.com/repos/Forceu/Gokapi/releases/latest}"
melde() { logger -t versanddienst-pruefen -p "user.$1" -- "$2"; }

ziel="$(readlink "$PROG/gokapi" 2>/dev/null || true)"            # /opt/versanddienst/<Fassung>/gokapi
ist="$(basename "$(dirname "$ziel")")"
[[ "$ist" =~ ^[0-9]+(\.[0-9]+)*$ ]] || { melde warning "eingespielte Gokapi-Fassung nicht erkennbar"; exit 0; }

antwort="$(curl -fsS --max-time 30 --proto '=https,file' -H 'Accept: application/vnd.github+json' "$API" 2>/dev/null)" \
  || { melde notice "GitHub nicht erreichbar – Gokapi $ist nicht geprueft"; exit 0; }
neu="$(printf '%s' "$antwort" | python3 -c 'import json,sys
try: print(str(json.load(sys.stdin).get("tag_name","")).lstrip("v"))
except Exception: pass')"
[[ "$neu" =~ ^[0-9]+(\.[0-9]+)*$ ]] || { melde notice "keine Fassung in der Antwort von GitHub – Gokapi $ist nicht geprueft"; exit 0; }

if [[ "$neu" != "$ist" && "$(printf '%s\n%s\n' "$ist" "$neu" | sort -V | tail -n1)" == "$neu" ]]; then
  printf 'installiert=%s\nneu=%s\ngeprueft=%s\n' "$ist" "$neu" "$(date -Iseconds)" > "$DATEN/gokapi-neu.tmp"
  mv -f "$DATEN/gokapi-neu.tmp" "$DATEN/gokapi-neu"
  melde warning "Gokapi $neu ist neuer als die eingespielte $ist – einspielen: GOKAPI_FASSUNG=$neu sudo -E bash install.sh"
else
  rm -f "$DATEN/gokapi-neu"
  melde info "Gokapi $ist ist aktuell (GitHub: $neu)"
fi
exit 0
PRUEFEOF
  chmod 0755 "$1"
}

schreibe_pruef_units() {  # $1 Pfad ohne Endung – .service (einmal) und .timer (taeglich)
  cat > "$1.service" <<UNITEOF
# Versanddienst V16 – vom Installer $VERSION_INSTALLER geschrieben, wird bei jedem Lauf ersetzt
[Unit]
Description=Versanddienst: neuere Gokapi-Fassung melden
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/versanddienst-pruefen
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ReadWritePaths=$DATEN_IM_DIENST
UNITEOF
  cat > "$1.timer" <<UNITEOF
# Versanddienst V16 – vom Installer $VERSION_INSTALLER geschrieben, wird bei jedem Lauf ersetzt
[Unit]
Description=Versanddienst: taeglich nach neuer Gokapi-Fassung sehen

[Timer]
OnCalendar=*-*-* 07:15
RandomizedDelaySec=30min
Persistent=true

[Install]
WantedBy=timers.target
UNITEOF
  chmod 0644 "$1.service" "$1.timer"
}

schreibe_motd() {  # $1 Datei – Hinweise bei der Anmeldung per SSH
  install -d -m 0755 "$(dirname "$1")"
  cat > "$1" <<MOTDEOF
#!/bin/sh
# Versanddienst V16 – vom Installer $VERSION_INSTALLER geschrieben, wird bei jedem Lauf ersetzt
D=$DATEN_IM_DIENST
if [ -r "\$D/gokapi-neu" ]; then
  ist=\$(sed -n 's/^installiert=//p' "\$D/gokapi-neu"); neu=\$(sed -n 's/^neu=//p' "\$D/gokapi-neu")
  echo ""
  echo "Versanddienst: Gokapi \$neu ist erschienen (eingespielt: \$ist). Erst Aenderungen lesen, dann:"
  echo "  GOKAPI_FASSUNG=\$neu sudo -E bash install.sh     (Pruefsumme: versand/BETRIEB.md)"
fi
if [ -f /var/run/reboot-required ]; then
  echo "Versanddienst: Neustart nach Updates noetig – erfolgt automatisch um $NEUSTART_UM."
fi
L=/var/log/unattended-upgrades/unattended-upgrades.log
if [ -r "\$L" ]; then
  z=\$(grep -E 'INFO (All upgrades installed|No packages found)|ERROR' "\$L" | tail -n 1 | cut -c1-160)
  [ -n "\$z" ] && echo "Versanddienst: letzte Ubuntu-Aktualisierung: \$z"
fi
exit 0
MOTDEOF
  chmod 0755 "$1"
}

aktualisierung_einrichten() {
  if [[ "$AKTUALISIEREN" != 1 ]]; then
    log "Taegliche Aktualisierung aus (AKTUALISIEREN=0) – eigene Dateien werden entfernt"
    systemctl disable --now versanddienst-pruefen.timer >/dev/null 2>&1 || true
    rm -f -- "$APT_KONF/52versanddienst-unattended-upgrades" "$PRUEFEN" "$PRUEF_UNIT.service" "$PRUEF_UNIT.timer" "$MOTD"
    # 20auto-upgrades gehoert Ubuntu (Paket unattended-upgrades) und bleibt
    return
  fi
  log "Taegliche Aktualisierung (V16): Ubuntu-Pakete, Neustart um $NEUSTART_UM wenn noetig, Gokapi nur melden"
  schreibe_apt_aktualisierung "$APT_KONF"
  schreibe_pruefen "$PRUEFEN"
  schreibe_pruef_units "$PRUEF_UNIT"
  schreibe_motd "$MOTD"
  systemctl daemon-reload
  systemctl enable --now apt-daily.timer apt-daily-upgrade.timer >/dev/null 2>&1 || true
  systemctl enable --now versanddienst-pruefen.timer >/dev/null 2>&1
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
  aussehen_werte
  [[ "$PORT" =~ ^[0-9]+$ ]] || die "PORT ist keine Zahl"
  pruefe_uhrzeit "$NEUSTART_UM"

  log "Pakete"
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ca-certificates curl unzip python3 fonts-lato unattended-upgrades >/dev/null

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
  log "Aussehen der Abholseite (V11–V15)"
  schreibe_aussehen "$DATEN/custom" "$DATEN/aussehen.json"
  schreibe_umgebung "$DATEN/umgebung"
  chown root:"$BENUTZER" "$DATEN/umgebung"; chmod 0640 "$DATEN/umgebung"

  if [[ $erster == 1 ]]; then
    log "Konfiguration"
    schreibe_konfiguration "$DATEN/config/config.json"
    chown "$BENUTZER:$BENUTZER" "$DATEN/config/config.json"
  fi
  setze_seitentitel "$DATEN/config/config.json"
  chown "$BENUTZER:$BENUTZER" "$DATEN/config/config.json"
  [[ -n "${ADMIN_PASSWORT:-}" ]] && { log "Konto des Administrators"; passwort_setzen; }

  log "Dienst"
  schreibe_unit "$UNIT"
  systemctl daemon-reload
  systemctl enable versanddienst.service >/dev/null 2>&1
  systemctl restart versanddienst.service
  firewall
  aktualisierung_einrichten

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
