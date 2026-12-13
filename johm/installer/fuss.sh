(cd "$base"; sha256sum -c "$tmp/original.sha256") || { echo "Installierte Johm-Version weicht ab. Installation beendet."; exit 1; }
if ! /usr/bin/python3 -c 'import icalendar' 2>/dev/null; then apt-get install -y python3-icalendar; fi
# Johp-Testseite: liest PDFs mit poppler-utils und, bei Scans, Tesseract. Nichts wird nachinstalliert (neue Abhängigkeit nur nach Rücksprache).
for prog in pdftotext pdftoppm pdfinfo tesseract; do command -v "$prog" >/dev/null || echo "Hinweis Johp: $prog fehlt (Paket poppler-utils bzw. tesseract-ocr-deu); die Testseite liest dann eingeschränkt."; done
/usr/bin/python3 -c 'import zxingcpp, PIL' 2>/dev/null || echo "Hinweis Johp: python3-zxing-cpp oder python3-pil fehlt; Barcodes der Formulare (P11) werden nicht gelesen."
command -v qpdf >/dev/null || echo "Hinweis versand V17: qpdf fehlt (apt install qpdf); ohne qpdf stellt „Versenden“ nichts bereit (die PDF muss verschlüsselt sein)."
/usr/bin/python3 -c 'import pymysql' 2>/dev/null || echo "Hinweis J110: python3-pymysql fehlt; letzter Besuch und Behandler aus dem Spiegel werden nicht angezeigt."
if [[ ! -e "$conf/lesehilfe.json" ]]; then install -m 0600 "$tmp/lesehilfe.json" "$conf/lesehilfe.json"; fi
ln -s "$conf/lesehilfe.json" "$tmp/reading-rules"
(cd / && CREDENTIALS_DIRECTORY="$tmp" PYTHONPATH="$tmp:$base" /usr/bin/python3 -B -c 'import reading;reading.rules()')
if [[ ! -e "$cfg" ]]; then install -m 600 "$tmp/calendar.example.json" "$cfg"; fi
# Values that earlier versions carried in the code move into the configuration once.
/usr/bin/python3 - "$cfg" "$base" "$conf/lesehilfe.json" "$tmp/lesehilfe.json" <<'PY_MIGRATE'
import ast, json, re, sys
from pathlib import Path
path, base = Path(sys.argv[1]), Path(sys.argv[2])
# Reading signals that are new in this version join the practice's own list. Existing entries stay as they are.
own_path, shipped = Path(sys.argv[3]), json.loads(Path(sys.argv[4]).read_text())
own = json.loads(own_path.read_text())
missing = [signal for signal in shipped["signals"] if signal["id"] not in {row.get("id") for row in own["signals"]}]
if missing:
    own["signals"].extend(missing)
    fresh = own_path.with_name(own_path.name + ".new")
    fresh.write_text(json.dumps(own, ensure_ascii=False, indent=2) + "\n")
    fresh.chmod(0o600)
    fresh.replace(own_path)
    print("Lesehilfe ergänzt:", ", ".join(signal["label"] for signal in missing))
cfg = json.loads(path.read_text())
def literal(file, name):
    try:
        found = re.search(r"(?m)^" + name + r"\s*=\s*(.+)$", (base / file).read_text())
        return ast.literal_eval(found.group(1)) if found else None
    except (OSError, ValueError, SyntaxError):
        return None
added = []
if "hosts" not in cfg:
    hosts = literal("desk.py", "HOSTS")
    if isinstance(hosts, (set, list, tuple)) and hosts and all(isinstance(h, str) for h in hosts):
        cfg["hosts"] = sorted(hosts); added.append("hosts")
if "fax_address" not in cfg:
    fax = literal("mail.py", "FAX_ADDRESS")
    if isinstance(fax, str):
        cfg["fax_address"] = fax; added.append("fax_address")
if added:
    new = path.with_name(path.name + ".new")
    new.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    new.chmod(0o600)
    new.replace(path)
    print("Konfiguration ergänzt aus der bisherigen Installation:", ", ".join(added))
if not cfg.get("doctors"):
    print("Hinweis: In der Konfiguration fehlt der Abschnitt doctors. Ohne ihn kann John keine Ärztin und keinen Arzt zuordnen.")
PY_MIGRATE
pass=$(/usr/bin/python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["password_file"])' "$cfg")
[[ "$pass" =~ ^/etc/nopaper-mail/[[:alnum:]_.-]+\.pass$ && ! -L "$pass" ]] || { echo "Passwortdatei muss unter /etc/nopaper-mail liegen."; exit 1; }
if [[ ! -e "$pass" ]]; then
  read -rsp 'Nextcloud-Passwort für den konfigurierten Benutzer: ' secret; echo
  [[ -n "$secret" ]] || exit 1
  (set -C; printf '%s\n' "$secret" >"$pass"); unset secret
fi
chatkey=$conf/chat-tool.key
if [[ ! -e "$chatkey" ]]; then (set -C; /usr/bin/python3 -c 'import secrets;print(secrets.token_urlsafe(32))' >"$chatkey"); fi
# Settings from /johm/admin lie in the desk's own state directory (0.7.2). Never add a second StateDirectory=:
# STATE_DIRECTORY then holds two paths and the desk loses its databases.
state_name=$(systemctl show "$service" --property=StateDirectory --value | tr ' ' '\n' | grep -vx 'johm-kalender' | head -n1 || true)
[[ "$state_name" =~ ^[A-Za-z0-9._/-]+$ && "$state_name" != *..* ]] || { echo "Zustandsordner des Mailarbeitsplatzes unklar."; exit 1; }
state_dir=/var/lib/$state_name
# Settings saved by 0.6.0 to 0.7.1 in their own directory move over once.
if [[ -f /var/lib/johm-kalender/einstellungen.json && ! -e "$state_dir/johm-einstellungen.json" && -d "$state_dir" && $mode == --install ]]; then
  install -m 0600 -o "$(stat -c %U "$state_dir")" -g "$(stat -c %G "$state_dir")" /var/lib/johm-kalender/einstellungen.json "$state_dir/johm-einstellungen.json"
  echo "Einstellungen aus /var/lib/johm-kalender übernommen."
fi
STATE_DIRECTORY="$state_dir" PYTHONPATH="$base" /usr/bin/python3 "$tmp/probe.py" "$cfg"
PYTHONPATH="$tmp:$base" /usr/bin/python3 -c 'import desk;desk.make_app()'
if [[ $mode == --check ]]; then echo "Leseprüfung erfolgreich. Kalenderkonfiguration: $cfg"; exit 0; fi
release="$target/$(sha256sum "$0" | cut -c1-24)"
install -d -o root -g root -m 0755 "$target" "$release" "$(dirname "$drop")"
for file in lesehilfe.json reading.py wording.py mail.py appointments.py caldav_slots.py desk.py outbound.py admin.py anhaenge.py nachruecker.py regelwerk.py richtlinien.py stamm.py archiv.py archiv_web.py versand.py archiv_chat.py archiv_kartei.py anruf.py anruf_termine.py neue_mail.py neuemail.js archiv.html archiv.js zeitleiste.js wochen.js archiv.css app.js index.html admin.html admin.js style.css; do install -m 0644 "$tmp/$file" "$release/$file"; done
# Johp-Testseite (johp/AGENTS.md P3, P4).
for file in johp.py johp_web.py johp_stamm.py johp.html johp.js johp.css; do install -m 0644 "$tmp/$file" "$release/$file"; done
# J40: which commit of main this release comes from.
printf '%s\n' "$JOHM_COMMIT" > "$release/COMMIT"; chmod 0644 "$release/COMMIT"
# Check the installed files with the actual service identity before stopping the running desk.
desk_user=$(systemctl show "$service" --property=User --value)
desk_group=$(systemctl show "$service" --property=Group --value)
[[ -n "$desk_user" ]] || { echo "Dienstbenutzer fehlt. Aktiver Arbeitsplatz läuft weiter."; exit 1; }
check_as=(runuser -u "$desk_user")
if [[ -n "$desk_group" ]]; then check_as+=(-g "$desk_group"); fi
if ! (cd / && "${check_as[@]}" -- /usr/bin/python3 -I -B - "$release" "$base" <<'PY_CHECK'
import sys
from pathlib import Path
release, base = sys.argv[1:]
sys.path[:0] = [release, base]
for name in ("reading.py","wording.py","mail.py","desk.py", "appointments.py", "caldav_slots.py", "outbound.py", "admin.py", "anhaenge.py", "nachruecker.py", "regelwerk.py", "richtlinien.py", "stamm.py", "archiv.py", "archiv_web.py", "versand.py", "archiv_chat.py", "archiv_kartei.py", "anruf.py", "anruf_termine.py", "neue_mail.py", "neuemail.js", "archiv.html", "archiv.js", "zeitleiste.js", "wochen.js", "archiv.css", "index.html", "admin.html", "admin.js", "style.css", "app.js"):
    (Path(release) / name).read_bytes()
for name in ("johp.py", "johp_web.py", "johp_stamm.py", "johp.html", "johp.js", "johp.css"):
    (Path(release) / name).read_bytes()
import desk
desk.make_app()
import anruf_termine  # J140: erst beim Aufruf geladen, deshalb hier ausdrücklich
PY_CHECK
); then
  namei -l "$release/desk.py" >&2
  echo "Zugriffsprüfung als $desk_user fehlgeschlagen. Laufender Dienst wurde nicht umgeschaltet." >&2
  exit 1
fi
install -d -m 0755 "$(dirname "$worker_drop")"
if [[ -f "$worker_drop" ]]; then cp "$worker_drop" "$tmp/previous-worker"; fi
# run_boxes must see the same mail.py as the interactive desk.
install -m 0644 "$base/run_boxes.py" "$release/run_boxes.py"
cat >"$tmp/worker" <<EOF
# managed by johm-kalender
[Service]
LoadCredential=nc-config:$cfg
Environment=PYTHONPATH=$base
ExecStart=
ExecStart=/usr/bin/python3 $release/run_boxes.py %i
EOF
# J110: password of the mirror's read-only user, only when the file exists (E87).
spiegel_cred=""
if [[ -f "$conf/spiegel-johm.pw" ]]; then spiegel_cred="LoadCredential=spiegel-johm:$conf/spiegel-johm.pw"; fi
# Johp P18: eigener lesender Benutzer für den Abgleich auf der Testseite, ebenfalls nur wenn die Datei existiert.
spiegel_johp_cred=""
if [[ -f "$conf/spiegel-johp.pw" ]]; then spiegel_johp_cred="LoadCredential=spiegel-johp:$conf/spiegel-johp.pw"; elif [[ -f "$conf/spiegel-johm.pw" ]]; then echo "Hinweis P18: $conf/spiegel-johp.pw fehlt; die Testseite Johp liest den Spiegel mit dem Zugang von johm."; else echo "Hinweis P18: kein Kennwort für den Spiegel hinterlegt; die Testseite Johp gleicht nicht ab."; fi
# J127: Token von johm für den Archiv-Dienst, nur wenn die Datei existiert.
archiv_cred=""
if [[ -f "$conf/archiv-johm.token" ]]; then archiv_cred="LoadCredential=archiv-johm:$conf/archiv-johm.token"; else echo "Hinweis J127: $conf/archiv-johm.token fehlt; die Seite Archiv zeigt „Archiv nicht eingerichtet“."; fi
# J130: API-Schlüssel von johm für den Versanddienst (Gokapi, nur „Upload“), nur wenn die Datei existiert.
versand_cred=""
if [[ -f "$conf/versand-johm.key" ]]; then versand_cred="LoadCredential=versand-johm:$conf/versand-johm.key"; else echo "Hinweis J130: $conf/versand-johm.key fehlt; „Versenden“ auf der Seite Archiv meldet „Versand nicht eingerichtet“."; fi
# J136: Kennwort des AMI-Benutzers der Telefonanlage für den Anruf-Tab, nur wenn die Datei existiert.
anruf_cred=""
if [[ -f "$conf/anruf-ami.pw" ]]; then anruf_cred="LoadCredential=anruf-ami:$conf/anruf-ami.pw"; else echo "Hinweis J136: $conf/anruf-ami.pw fehlt; der Anruf-Tab zeigt „Telefonanlage nicht eingerichtet“."; fi
if [[ -f "$drop" ]]; then cp "$drop" "$tmp/previous"; fi
cat >"$tmp/drop" <<EOF
# managed by johm-kalender
[Service]
LoadCredential=reading-rules:$conf/lesehilfe.json
LoadCredential=nc-config:$cfg
LoadCredential=nc-pass:$pass
LoadCredential=chat-key:$chatkey
$spiegel_cred
$spiegel_johp_cred
$archiv_cred
$versand_cred
$anruf_cred
# E88: die Kopie des Stamms im Arbeitsspeicher darf nie auf die Platte (keine Auslagerung, kein Speicherabbild).
MemorySwapMax=0
LimitCORE=0
Environment=PYTHONPATH=$base
ExecStart=
ExecStart=/usr/bin/python3 $release/desk.py
EOF
apparmor_gs ein
apparmor_qpdf ein
install -m 0644 "$tmp/drop" "$drop.new"
install -m 0644 "$tmp/worker" "$worker_drop.new"
mv -f "$worker_drop.new" "$worker_drop"
mv -f "$drop.new" "$drop"
if ! (systemctl daemon-reload && systemctl restart "$service" && curl --noproxy '*' --retry 10 --retry-connrefused --retry-delay 1 -fs --max-time 3 http://127.0.0.1:3301/johm >/dev/null && systemctl is-active --quiet "$service"); then
  journalctl -u "$service" -n 16 --no-pager >&2 || true
  if [[ -f "$tmp/previous-worker" ]]; then install -m 0644 "$tmp/previous-worker" "$worker_drop"; else rm -f "$worker_drop"; fi
  if [[ -f "$tmp/previous" ]]; then install -m 0644 "$tmp/previous" "$drop"; else rm -f "$drop"; fi
  systemctl daemon-reload; systemctl restart "$service"
  echo "Startprüfung fehlgeschlagen. Vorherige Dienstkonfiguration wieder eingesetzt."; exit 1
fi
# Keep this release and the two before it. Every installation used to leave its directory behind.
find "$target" -mindepth 1 -maxdepth 1 -type d ! -name "$(basename "$release")" -printf '%T@ %p\n' | sort -rn | tail -n +3 | cut -d' ' -f2- | xargs -r rm -rf --
echo "Johm-Kalender aktiv (Commit $JOHM_COMMIT, vermerkt in $release/COMMIT). Modus und Postfächer stehen in $cfg."
echo "Schlüssel für das Kalender-Werkzeug im Chat: $chatkey"
