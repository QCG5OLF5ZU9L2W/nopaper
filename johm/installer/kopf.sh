#!/usr/bin/env bash
# Johm Kalender • auf dem bestehenden Johm-Host mit sudo ausführen
set -euo pipefail
umask 077
[[ $EUID == 0 ]] || { echo "Bitte mit sudo ausführen."; exit 1; }
mode=${1:---install}
case "$mode" in --install|--check|--rollback) ;; *) echo "Optionen: --check | --install | --rollback"; exit 2;; esac
service=nopaper-mail-desk.service
conf=/etc/nopaper-mail
base=/usr/local/lib/nopaper-mail
target=/usr/local/lib/johm-kalender
drop=/etc/systemd/system/$service.d/65-johm-kalender.conf
worker_drop=/etc/systemd/system/nopaper-mail@.service.d/65-johm-sprache.conf
cfg=$conf/kalender.json
# J130 (31): Ubuntus AppArmor-Profil gs verbietet Ghostscript /dev/shm; erlaubt werden nur die RAM-Ordner von johm,
# als markierter Block in der Zusatzdatei, die das Profil einbindet. ein = Block setzen, aus = Block entfernen.
aa_gs=/etc/apparmor.d/gs
aa_local=/etc/apparmor.d/local/gs
aa_anfang='# johm J130 (31) – Anfang'
aa_ende='# johm J130 (31) – Ende'
apparmor_gs() {
  [[ -f "$aa_gs" ]] || return 0
  if ! grep -q 'local/gs' "$aa_gs"; then echo "Hinweis J130 (31): $aa_gs bindet local/gs nicht ein; Ghostscript kann in /dev/shm nicht schreiben, der Versand als PDF/A scheitert."; return 0; fi
  [[ $1 == aus && ! -f "$aa_local" ]] && return 0
  local neu
  neu=$(mktemp)
  if [[ -f "$aa_local" ]]; then awk -v a="$aa_anfang" -v e="$aa_ende" '$0==a{s=1;next} $0==e{s=0;next} !s' "$aa_local" >"$neu"; fi
  if [[ $1 == ein ]]; then printf '%s\nowner /dev/shm/johm-archiv-*/ r,\nowner /dev/shm/johm-archiv-*/** rwk,\n%s\n' "$aa_anfang" "$aa_ende" >>"$neu"; fi
  if [[ -f "$aa_local" ]] && cmp -s "$neu" "$aa_local"; then rm -f -- "$neu"; return 0; fi
  install -D -m 0644 "$neu" "$aa_local"
  rm -f -- "$neu"
  if command -v apparmor_parser >/dev/null && apparmor_parser -r "$aa_gs"; then echo "AppArmor: Ghostscript darf $([[ $1 == ein ]] && echo nur in /dev/shm/johm-archiv-* || echo nicht mehr in /dev/shm/johm-archiv-*) schreiben (J130 (31))."
  else echo "Hinweis J130 (31): Profil gs nicht neu geladen; bitte apparmor_parser -r $aa_gs ausführen."; fi
}
exec 9>/run/lock/johm-kalender-install.lock
flock -n 9 || { echo "Kalenderinstallation läuft bereits."; exit 1; }
if [[ -e "$drop" ]] && ! grep -qxF '# managed by johm-kalender' "$drop"; then echo "Fremdes Drop-in vorhanden."; exit 1; fi
if [[ -e "$worker_drop" ]] && ! grep -qxF '# managed by johm-kalender' "$worker_drop"; then echo "Fremdes Worker-Drop-in vorhanden."; exit 1; fi
if [[ $mode == --rollback ]]; then
  if [[ -f "$worker_drop" ]]; then rm -- "$worker_drop"; systemctl daemon-reload; fi
  if [[ -f "$drop" ]]; then rm -- "$drop"; systemctl daemon-reload; systemctl restart "$service"; fi
  apparmor_gs aus
  echo "Kalender-Erweiterung deaktiviert. Offene Reservierungen in Nextcloud bitte manuell betreuen."; exit 0
fi
[[ -d "$conf" && -f "$base/desk.py" ]] || { echo "Bestehender Johm-Mailarbeitsplatz fehlt."; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
