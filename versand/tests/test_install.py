#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline-Tests fuer versand/install.sh: Funktionen werden einzeln in einer Bash geladen, Dateien in ein
Testverzeichnis geschrieben. Kein Netz, kein root noetig, nichts ausserhalb des Testverzeichnisses."""
import hashlib
import json
import os
import stat
import subprocess
import tempfile
import unittest
import zipfile

HIER = os.path.dirname(os.path.abspath(__file__))
INSTALL = os.path.join(HIER, "..", "install.sh")

# Felder von models.Configuration in Gokapi 2.2.4 (JSON-Namen)
GOKAPI_FELDER = {
    "Authentication", "Port", "ServerUrl", "RedirectUrl", "PublicName", "DataDir", "DatabaseUrl",
    "ConfigVersion", "MaxFileSizeMB", "MaxMemory", "ChunkSize", "MaxParallelUploads", "Encryption",
    "UseSsl", "PicturesAlwaysLocal", "SaveIp", "IncludeFilename",
}
GOKAPI_AUTH = {
    "Method", "SaltAdmin", "SaltFiles", "Username", "HeaderKey", "OauthProvider", "OAuthClientId",
    "OAuthClientSecret", "OauthGroupScope", "OAuthRecheckInterval", "OAuthGroups", "OnlyRegisteredUsers",
}


def lies(pfad, modus="r"):
    with open(pfad, modus, **({} if "b" in modus else {"encoding": "utf-8"})) as f:
        return f.read()


def schreibe(pfad, text):
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text)


def bash(skript, umgebung=None, wurzel=None):
    env = dict(os.environ)
    env.update(umgebung or {})
    if wurzel:
        env["VERSAND_WURZEL"] = wurzel
    return subprocess.run(["bash", "-c", f'set -euo pipefail; . "{INSTALL}"; {skript}'],
                          capture_output=True, text=True, env=env)


class System(unittest.TestCase):
    def pruefe(self, inhalt):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write(inhalt)
        try:
            return bash("pruefe_system", {"VERSAND_OS_RELEASE": f.name})
        finally:
            os.unlink(f.name)

    def test_ubuntu_2604(self):
        self.assertEqual(self.pruefe('ID=ubuntu\nVERSION_ID="26.04"\n').returncode, 0)

    def test_punktfassung(self):
        self.assertEqual(self.pruefe('ID=ubuntu\nVERSION_ID="26.04.1"\n').returncode, 0)

    def test_andere_fassung(self):
        r = self.pruefe('ID=ubuntu\nVERSION_ID="24.04"\n')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("26.04", r.stderr)

    def test_debian(self):
        self.assertNotEqual(self.pruefe('ID=debian\nVERSION_ID="13"\n').returncode, 0)


class Eingaben(unittest.TestCase):
    def test_url_nur_https(self):
        self.assertEqual(bash('pruefe_url X "https://abholung.example.org/"').returncode, 0)
        self.assertNotEqual(bash('pruefe_url X "http://abholung.example.org/"').returncode, 0)
        self.assertNotEqual(bash('pruefe_url X "https://a b"').returncode, 0)

    def test_ip(self):
        self.assertEqual(bash("pruefe_ip 192.0.2.1").returncode, 0)
        self.assertEqual(bash("pruefe_ip 2001:db8::1").returncode, 0)
        self.assertNotEqual(bash("pruefe_ip opnsense.intern").returncode, 0)

    def test_schraegstrich(self):
        r = bash('mit_schraegstrich https://a.example.org; mit_schraegstrich https://a.example.org/')
        self.assertEqual(r.stdout.split(), ["https://a.example.org/", "https://a.example.org/"])


class Dateien(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.env = {
            "OEFFENTLICHE_URL": "https://abholung.example.org", "PRAXISNAME": 'Praxis "Muster" & Co',
            "WEITERLEITUNG": "https://www.example.org/", "PROXY_IP": "192.0.2.1", "PORT": "53842",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_konfiguration(self):
        pfad = os.path.join(self.d, "config.json")
        r = bash(f'schreibe_konfiguration "{pfad}"', self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(stat.S_IMODE(os.stat(pfad).st_mode), 0o600)
        k = json.loads(lies(pfad))
        self.assertEqual(set(k), GOKAPI_FELDER)
        self.assertEqual(set(k["Authentication"]), GOKAPI_AUTH)
        self.assertEqual(k["ServerUrl"], "https://abholung.example.org/")
        self.assertEqual(k["PublicName"], 'Praxis "Muster" & Co')
        self.assertEqual(k["Port"], ":53842")
        self.assertEqual(k["ConfigVersion"], 22)
        self.assertEqual(k["DataDir"], "/var/lib/versanddienst/data")
        self.assertEqual(k["DatabaseUrl"], "sqlite:///var/lib/versanddienst/data/gokapi.sqlite")
        self.assertEqual(k["Encryption"]["Level"], 0)
        self.assertIs(k["SaveIp"], False)
        self.assertIs(k["IncludeFilename"], False)
        self.assertIs(k["UseSsl"], False)
        self.assertEqual(k["Authentication"]["Method"], 0)
        a, b = k["Authentication"]["SaltAdmin"], k["Authentication"]["SaltFiles"]
        self.assertEqual((len(a), len(b)), (30, 30))
        self.assertNotEqual(a, b)

    def test_konfiguration_nie_ueberschreiben(self):
        pfad = os.path.join(self.d, "config.json")
        schreibe(pfad, "{}")
        r = bash(f'schreibe_konfiguration "{pfad}"', self.env)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(lies(pfad), "{}")

    def test_salz_jedes_mal_neu(self):
        salze = set()
        for i in range(2):
            pfad = os.path.join(self.d, f"c{i}.json")
            bash(f'schreibe_konfiguration "{pfad}"', self.env)
            salze.add(json.loads(lies(pfad))["Authentication"]["SaltFiles"])
        self.assertEqual(len(salze), 2)

    def test_umgebung(self):
        pfad = os.path.join(self.d, "umgebung")
        r = bash(f'schreibe_umgebung "{pfad}"', self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        zeilen = dict(z.split("=", 1) for z in lies(pfad).splitlines() if z and not z.startswith("#"))
        self.assertEqual(zeilen["GOKAPI_TRUSTED_PROXIES"], "192.0.2.1")
        self.assertEqual(zeilen["GOKAPI_LENGTH_ID"], "32")
        self.assertEqual(zeilen["GOKAPI_MIN_LENGTH_PASSWORD"], "8")
        self.assertEqual(zeilen["GOKAPI_CONFIG_DIR"], "/var/lib/versanddienst/config")
        self.assertEqual(zeilen["GOKAPI_DATA_DIR"], "/var/lib/versanddienst/data")

    def test_unit(self):
        pfad = os.path.join(self.d, "versanddienst.service")
        r = bash(f'schreibe_unit "{pfad}"', self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        u = lies(pfad)
        for zeile in ("User=versanddienst", "IPAddressDeny=any", "IPAddressAllow=127.0.0.1 ::1 192.0.2.1",
                      "MemorySwapMax=0", "LimitCORE=0", "NoNewPrivileges=yes", "ProtectSystem=strict",
                      "ReadWritePaths=/var/lib/versanddienst", "PrivateTmp=yes", "CapabilityBoundingSet=",
                      "ExecStart=/opt/versanddienst/gokapi", "EnvironmentFile=/var/lib/versanddienst/umgebung",
                      "WorkingDirectory=/var/lib/versanddienst"):
            self.assertIn(zeile + "\n", u)
        self.assertNotIn("--deployment-password", u)
        # Gokapi 2.2.4 liest /proc/stat und /proc/meminfo; ohne sie stuerzt es beim Start ab
        self.assertNotIn("\nProcSubset=", u)

    def test_unit_systemd_analyze(self):
        if subprocess.run(["which", "systemd-analyze"], capture_output=True).returncode:
            self.skipTest("systemd-analyze fehlt")
        pfad = os.path.join(self.d, "versanddienst.service")
        bash(f'schreibe_unit "{pfad}"', self.env)
        r = subprocess.run(["systemd-analyze", "verify", "--man=no", pfad], capture_output=True, text=True)
        # Benutzer und Programm gibt es im Test nicht; unbekannte oder falsch geschriebene Schluessel duerfen
        # aber nicht auftauchen.
        self.assertNotIn("Unknown key", r.stderr)
        self.assertNotIn("Failed to parse", r.stderr)


class Herunterladen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def archiv(self, name="gokapi-linux_amd64", inhalt=b"\x7fELF-gokapi"):
        z = os.path.join(self.d, "g.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("README.md", "Gokapi")
            f.writestr(name, inhalt)
        return z, hashlib.sha256(lies(z, "rb")).hexdigest()

    def test_richtige_pruefsumme(self):
        z, h = self.archiv()
        ziel = os.path.join(self.d, "prog")
        r = bash(f'hole_gokapi "file://{z}" {h} "{ziel}"')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(ziel, "gokapi")).st_mode), 0o755)

    def test_falsche_pruefsumme(self):
        z, _ = self.archiv()
        ziel = os.path.join(self.d, "prog")
        r = bash(f'hole_gokapi "file://{z}" {"0" * 64} "{ziel}"')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Pruefsumme", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(ziel, "gokapi")))

    def test_ohne_pruefsumme(self):
        z, _ = self.archiv()
        r = bash(f'hole_gokapi "file://{z}" "" "{self.d}/prog"')
        self.assertNotEqual(r.returncode, 0)

    def test_name_mit_fassung_und_unterordner(self):
        z, h = self.archiv("gokapi-2.2.4_linux-amd64/gokapi-2.2.4_linux-amd64")
        ziel = os.path.join(self.d, "prog")
        r = bash(f'hole_gokapi "file://{z}" {h} "{ziel}"')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(lies(os.path.join(ziel, "gokapi"), "rb"), b"\x7fELF-gokapi")

    def test_archiv_ohne_programm(self):
        z, h = self.archiv("gokapi.txt", b"kein Programm")
        r = bash(f'hole_gokapi "file://{z}" {h} "{self.d}/prog"')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("kein Programm", r.stderr)

    def test_keine_resten_im_tmp(self):
        z, h = self.archiv()
        tmp = os.path.join(self.d, "tmp")
        os.mkdir(tmp)
        bash(f'hole_gokapi "file://{z}" {h} "{self.d}/prog"', {"TMPDIR": tmp})
        bash(f'hole_gokapi "file://{z}" {"0" * 64} "{self.d}/prog2"', {"TMPDIR": tmp})
        self.assertEqual(os.listdir(tmp), [])

    def test_release_datei(self):
        # Namen wie im Release v2.2.4 auf GitHub
        self.assertEqual(bash("release_datei 2.2.4 amd64").stdout.strip(), "gokapi-2.2.4_linux-amd64.zip")
        self.assertEqual(bash("release_datei 2.2.4 arm64").stdout.strip(), "gokapi-2.2.4_linux-arm64.zip")

    def test_github_sha256(self):
        antwort = json.dumps({"assets": [
            {"name": "gokapi-2.2.4_linux-arm64.zip", "digest": "sha256:" + "a" * 64},
            {"name": "gokapi-2.2.4_linux-amd64.zip", "digest": "sha256:" + "b" * 64},
            {"name": "gokapi-cli-1.1.3_linux-amd64.zip", "digest": "sha256:" + "c" * 64},
        ]})
        r = bash(f"curl() {{ printf '%s' '{antwort}'; }}; github_sha256 2.2.4 gokapi-2.2.4_linux-amd64.zip")
        self.assertEqual(r.stdout.strip(), "b" * 64)

    def test_github_ohne_digest(self):
        antwort = json.dumps({"assets": [{"name": "gokapi-2.2.4_linux-amd64.zip"}]})
        r = bash(f"curl() {{ printf '%s' '{antwort}'; }}; github_sha256 2.2.4 gokapi-2.2.4_linux-amd64.zip")
        self.assertEqual(r.stdout.strip(), "")


STUBS = r"""
apt-get() { :; }
sleep() { :; }
chown() { :; }
systemctl() { echo "systemctl $*" >> "$PROTO"; }
useradd() { echo "useradd $*" >> "$PROTO"; }
id() { return 1; }
ufw() { echo "ufw $*" >> "$PROTO"; }
runuser() { echo "runuser $*" >> "$PROTO"; }
install() { local a=(); while [[ $# -gt 0 ]]; do case $1 in -o|-g) shift 2;; *) a+=("$1"); shift;; esac; done
            command install "${a[@]}"; }
curl() { local out=""; while [[ $# -gt 0 ]]; do [[ $1 == -o ]] && { out=$2; shift; }; shift; done
         cp "$ZIP" "$out"; }
passwort_abfragen() { ADMIN_PASSWORT=Testpasswort-sehr-lang; }
"""


def lato_ordner(basis):
    o = os.path.join(basis, "lato")
    os.makedirs(o, exist_ok=True)
    for n in ("Lato-Regular.ttf", "Lato-Bold.ttf"):
        schreibe(os.path.join(o, n), "\x00\x01\x00\x00 Testschrift " + n)
    return o


class Ablauf(unittest.TestCase):
    """main() mit Platzhaltern fuer Paketverwaltung, systemd, Benutzer und Netz in einem Testverzeichnis."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.w = os.path.join(self.tmp.name, "wurzel")
        os.makedirs(os.path.join(self.w, "etc/systemd/system"))
        osr = os.path.join(self.tmp.name, "os-release")
        schreibe(osr, 'ID=ubuntu\nVERSION_ID="26.04"\n')
        self.zip = os.path.join(self.tmp.name, "g.zip")
        with zipfile.ZipFile(self.zip, "w") as f:
            f.writestr("gokapi-2.2.4_linux-amd64", b"\x7fELF")
        self.proto = os.path.join(self.tmp.name, "proto")
        self.env = {
            "VERSAND_OS_RELEASE": osr, "ZIP": self.zip, "PROTO": self.proto,
            "GOKAPI_SHA256": hashlib.sha256(lies(self.zip, "rb")).hexdigest(),
            "OEFFENTLICHE_URL": "https://abholung.example.org", "PRAXISNAME": "Praxis Muster",
            "WEITERLEITUNG": "https://www.example.org/", "PROXY_IP": "192.0.2.1",
            "FUSS_NAME": "Praxis Muster & Partner", "IMPRESSUM_URL": "https://www.example.org/impressum/",
            "FARBE": "#c7dfa5", "VERSAND_LATO_DIR": lato_ordner(self.tmp.name),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def lauf(self, **mehr):
        env = dict(self.env, **mehr)
        if os.geteuid() != 0:
            self.skipTest("main() prueft auf root")
        return bash(STUBS + "main", env, wurzel=self.w)

    def alle_dateien(self):
        for wurzel, _, dateien in os.walk(self.w):
            for d in dateien:
                p = os.path.join(wurzel, d)
                if not os.path.islink(p):
                    yield p

    def test_erster_und_zweiter_lauf(self):
        r = self.lauf()
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        konf = os.path.join(self.w, "var/lib/versanddienst/config/config.json")
        unit = os.path.join(self.w, "etc/systemd/system/versanddienst.service")
        umg = os.path.join(self.w, "var/lib/versanddienst/umgebung")
        for p in (konf, unit, umg, os.path.join(self.w, "opt/versanddienst/2.2.4/gokapi")):
            self.assertTrue(os.path.exists(p), p)
        self.assertTrue(os.path.islink(os.path.join(self.w, "opt/versanddienst/gokapi")))
        self.assertEqual(stat.S_IMODE(os.stat(konf).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(umg).st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(os.stat(unit).st_mode), 0o644)
        proto = lies(self.proto)
        self.assertIn("--deployment-password", proto)
        self.assertIn("systemctl restart versanddienst.service", proto)
        self.assertIn("ufw allow from 192.0.2.1 to any port 53842 proto tcp", proto)
        # Das Passwort steht in keiner Datei
        for p in self.alle_dateien():
            self.assertNotIn(b"Testpasswort-sehr-lang", lies(p, "rb"), p)
        vorher = lies(konf)

        # Zweiter Lauf: Konfiguration bleibt, kein neues Konto, OPNsense-Adresse aus der Umgebung
        os.unlink(self.proto)
        custom = os.path.join(self.w, "var/lib/versanddienst/custom")
        js_vorher = lies(os.path.join(custom, "public.js"))
        r = self.lauf(OEFFENTLICHE_URL="", PRAXISNAME="", WEITERLEITUNG="", PROXY_IP="",
                      FUSS_NAME="", IMPRESSUM_URL="", FARBE="")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(lies(konf), vorher)
        self.assertEqual(json.loads(vorher)["PublicName"], "Praxis Muster & Partner")   # Name aus der Fusszeile
        # Aussehen aus aussehen.json, ohne zu fragen; Link des Namens = Website aus dem ersten Lauf
        self.assertEqual(lies(os.path.join(custom, "public.js")), js_vorher)
        self.assertIn('"url": "https://www.example.org/"', js_vorher)
        self.assertEqual(sorted(os.listdir(custom)), ["Lato-Bold.ttf", "Lato-Regular.ttf", "custom.css", "public.js", "version.txt"])
        proto = lies(self.proto)
        self.assertNotIn("runuser", proto)
        self.assertIn("ufw allow from 192.0.2.1", proto)

    def test_aktualisierung_im_lauf(self):
        r = self.lauf()
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        for p in ("etc/apt/apt.conf.d/20auto-upgrades", "etc/apt/apt.conf.d/52versanddienst-unattended-upgrades",
                  "usr/local/sbin/versanddienst-pruefen", "etc/systemd/system/versanddienst-pruefen.service",
                  "etc/systemd/system/versanddienst-pruefen.timer", "etc/update-motd.d/90-versanddienst"):
            self.assertTrue(os.path.exists(os.path.join(self.w, p)), p)
        self.assertIn("systemctl enable --now versanddienst-pruefen.timer", lies(self.proto))
        # abschalten: eigene Dateien weg, Zeitgeber aus, 20auto-upgrades bleibt
        os.unlink(self.proto)
        r = self.lauf(AKTUALISIEREN="0", OEFFENTLICHE_URL="", PRAXISNAME="", WEITERLEITUNG="", PROXY_IP="",
                      FUSS_NAME="", IMPRESSUM_URL="", FARBE="")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        for p in ("etc/apt/apt.conf.d/52versanddienst-unattended-upgrades", "usr/local/sbin/versanddienst-pruefen",
                  "etc/systemd/system/versanddienst-pruefen.timer", "etc/update-motd.d/90-versanddienst"):
            self.assertFalse(os.path.exists(os.path.join(self.w, p)), p)
        self.assertIn("systemctl disable --now versanddienst-pruefen.timer", lies(self.proto))

    def test_falsche_uhrzeit_bricht_vor_aenderungen_ab(self):
        r = self.lauf(NEUSTART_UM="3 Uhr")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(list(self.alle_dateien()), [])

    def test_firewall_aus(self):
        r = self.lauf(FIREWALL="0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("ufw", lies(self.proto))

    def test_falsche_url_bricht_vor_aenderungen_ab(self):
        r = self.lauf(OEFFENTLICHE_URL="http://abholung.example.org")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(list(self.alle_dateien()), [])




class Aktualisierung(unittest.TestCase):
    """V16: Ubuntu-Pakete taeglich, Neustart nur wenn noetig, Gokapi nur melden."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_uhrzeit(self):
        for gut in ("03:30", "00:00", "23:59"):
            self.assertEqual(bash(f"pruefe_uhrzeit {gut}").returncode, 0, gut)
        for schlecht in ("3:30", "24:00", "03:60", "nachts", ""):
            self.assertNotEqual(bash(f"pruefe_uhrzeit '{schlecht}'").returncode, 0, schlecht)

    def test_apt_dateien(self):
        r = bash(f'NEUSTART_UM=04:10; schreibe_apt_aktualisierung "{self.t}/apt"')
        self.assertEqual(r.returncode, 0, r.stderr)
        auto = lies(os.path.join(self.t, "apt/20auto-upgrades"))
        self.assertIn('APT::Periodic::Unattended-Upgrade "1";', auto)
        self.assertIn('APT::Periodic::Update-Package-Lists "1";', auto)
        uu = lies(os.path.join(self.t, "apt/52versanddienst-unattended-upgrades"))
        self.assertIn("#clear Unattended-Upgrade::Allowed-Origins;", uu)
        for q in ('"${distro_id}:${distro_codename}";', '"${distro_id}:${distro_codename}-security";',
                  '"${distro_id}:${distro_codename}-updates";'):
            self.assertIn(q, uu)                                   # wird von unattended-upgrades ersetzt, nicht von bash
        self.assertNotIn("proposed", uu)
        self.assertNotIn("backports", uu)
        self.assertIn('Unattended-Upgrade::Automatic-Reboot "true";', uu)
        self.assertIn('Unattended-Upgrade::Automatic-Reboot-Time "04:10";', uu)
        self.assertIn('Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";', uu)

    def test_apt_syntax(self):
        if subprocess.run(["which", "apt-config"], capture_output=True).returncode:
            self.skipTest("apt-config fehlt")
        bash(f'schreibe_apt_aktualisierung "{self.t}/apt"')
        for n in ("20auto-upgrades", "52versanddienst-unattended-upgrades"):
            r = subprocess.run(["apt-config", "-c", os.path.join(self.t, "apt", n), "dump"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, n + r.stderr)
        r = subprocess.run(["apt-config", "-c", os.path.join(self.t, "apt/52versanddienst-unattended-upgrades"), "dump",
                            "Unattended-Upgrade::Automatic-Reboot-Time"], capture_output=True, text=True)
        self.assertIn('"03:30"', r.stdout)

    def pruefen(self, antwort=None, fassung="2.2.4"):
        prog, daten, binr = (os.path.join(self.t, n) for n in ("opt", "daten", "bin"))
        for o in (os.path.join(prog, fassung), daten, binr):
            os.makedirs(o, exist_ok=True)
        schreibe(os.path.join(prog, fassung, "gokapi"), "x")
        if not os.path.islink(os.path.join(prog, "gokapi")):
            os.symlink(os.path.join(prog, fassung, "gokapi"), os.path.join(prog, "gokapi"))
        self.log = os.path.join(self.t, "log")
        schreibe(os.path.join(binr, "logger"), f'#!/bin/sh\necho "$@" >> "{self.log}"\n')
        os.chmod(os.path.join(binr, "logger"), 0o755)
        skript = os.path.join(self.t, "versanddienst-pruefen")
        bash(f'schreibe_pruefen "{skript}"')
        api = os.path.join(self.t, "latest.json")
        if antwort is not None:
            schreibe(api, antwort)
        env = dict(os.environ, VERSAND_PROG=prog, VERSAND_DATEN=daten, VERSAND_GITHUB_API="file://" + api,
                   PATH=binr + os.pathsep + os.environ["PATH"])
        r = subprocess.run([skript], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return os.path.join(daten, "gokapi-neu"), (lies(self.log) if os.path.exists(self.log) else "")

    def test_neuere_fassung_wird_gemeldet(self):
        datei, log = self.pruefen(json.dumps({"tag_name": "v2.3.0"}))
        inhalt = lies(datei)
        self.assertIn("installiert=2.2.4", inhalt)
        self.assertIn("neu=2.3.0", inhalt)
        self.assertIn("GOKAPI_FASSUNG=2.3.0", log)
        self.assertIn("user.warning", log)

    def test_gleiche_fassung(self):
        datei, log = self.pruefen(json.dumps({"tag_name": "v2.2.4"}))
        self.assertFalse(os.path.exists(datei))
        self.assertIn("aktuell", log)

    def test_aeltere_fassung_bei_github(self):
        datei, _ = self.pruefen(json.dumps({"tag_name": "v2.2.10"}), fassung="2.10.0")
        self.assertFalse(os.path.exists(datei))

    def test_zweistellige_teile_richtig_verglichen(self):
        datei, _ = self.pruefen(json.dumps({"tag_name": "v2.2.10"}))
        self.assertIn("neu=2.2.10", lies(datei))

    def test_hinweis_verschwindet_nach_dem_einspielen(self):
        datei, _ = self.pruefen(json.dumps({"tag_name": "v2.3.0"}))
        self.assertTrue(os.path.exists(datei))
        datei, _ = self.pruefen(json.dumps({"tag_name": "v2.2.4"}))
        self.assertFalse(os.path.exists(datei))

    def test_ohne_netz_kein_fehler(self):
        datei, log = self.pruefen(None)                       # Datei fehlt: wie keine Verbindung
        self.assertFalse(os.path.exists(datei))
        self.assertIn("GitHub nicht erreichbar", log)

    def test_unsinnige_antwort(self):
        datei, log = self.pruefen("<html>rate limit</html>")
        self.assertFalse(os.path.exists(datei))
        self.assertIn("keine Fassung", log)

    def test_laedt_nichts_und_fuehrt_nichts_aus(self):
        bash(f'schreibe_pruefen "{self.t}/p"')
        text = lies(os.path.join(self.t, "p"))
        self.assertNotIn("install.sh\" ", text)
        self.assertNotIn("bash install", text.replace("sudo -E bash install.sh", ""))
        self.assertNotIn("releases/download", text)
        self.assertEqual(text.count("curl "), 1)

    def test_units(self):
        r = bash(f'DATEN_IM_DIENST=/var/lib/versanddienst; schreibe_pruef_units "{self.t}/versanddienst-pruefen"')
        self.assertEqual(r.returncode, 0, r.stderr)
        timer = lies(os.path.join(self.t, "versanddienst-pruefen.timer"))
        self.assertIn("OnCalendar=*-*-* 07:15", timer)
        self.assertIn("Persistent=true", timer)
        dienst = lies(os.path.join(self.t, "versanddienst-pruefen.service"))
        self.assertIn("ReadWritePaths=/var/lib/versanddienst", dienst)
        self.assertIn("ProtectSystem=strict", dienst)
        if subprocess.run(["which", "systemd-analyze"], capture_output=True).returncode == 0:
            for n in ("versanddienst-pruefen.service", "versanddienst-pruefen.timer"):
                r = subprocess.run(["systemd-analyze", "verify", "--man=no", os.path.join(self.t, n)],
                                   capture_output=True, text=True)
                fehler = [z for z in r.stderr.splitlines() if "versanddienst-pruefen" in z and "not executable" not in z
                          and "not found" not in z.lower()]
                self.assertEqual(fehler, [], r.stderr)

    def test_motd(self):
        daten = os.path.join(self.t, "daten")
        os.makedirs(daten)
        motd = os.path.join(self.t, "90-versanddienst")
        bash(f'DATEN_IM_DIENST="{daten}"; NEUSTART_UM=03:30; schreibe_motd "{motd}"')
        self.assertEqual(subprocess.run(["sh", motd], capture_output=True, text=True).returncode, 0)
        ohne = subprocess.run(["sh", motd], capture_output=True, text=True).stdout
        self.assertNotIn("Gokapi", ohne)
        schreibe(os.path.join(daten, "gokapi-neu"), "installiert=2.2.4\nneu=2.3.0\ngeprueft=2026-12-08T19:00:00+01:00\n")
        mit = subprocess.run(["sh", motd], capture_output=True, text=True).stdout
        self.assertIn("Gokapi 2.3.0 ist erschienen (eingespielt: 2.2.4)", mit)
        self.assertIn("GOKAPI_FASSUNG=2.3.0 sudo -E bash install.sh", mit)


class Aussehen(unittest.TestCase):
    """V11–V15: custom.css, public.js, Lato, version.txt und aussehen.json."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.custom = os.path.join(self.tmp.name, "custom")
        os.makedirs(self.custom)
        self.gemerkt = os.path.join(self.tmp.name, "aussehen.json")
        self.env = {"FUSS_NAME": 'Praxis Dr. Muster & Dr. "Beispiel" </script>', "FUSS_URL": "https://www.example.org/",
                    "IMPRESSUM_URL": "https://www.example.org/impressum/", "FARBE": "#C7DFA5",
                    "VERSAND_LATO_DIR": lato_ordner(self.tmp.name)}

    def tearDown(self):
        self.tmp.cleanup()

    def schreiben(self, **mehr):
        env = dict(self.env, **mehr)
        return bash(STUBS + f'schreibe_aussehen "{self.custom}" "{self.gemerkt}"', env)

    def test_dateien_und_farben(self):
        r = self.schreiben()
        self.assertEqual(r.returncode, 0, r.stderr)
        css = lies(os.path.join(self.custom, "custom.css"))
        self.assertIn("radial-gradient(ellipse at center,#EEF5E4 0%,#EEF5E4 22%,#C7DFA5 100%)", css)   # Mockup V13
        self.assertIn('src:url("Lato-Regular.ttf")', css)
        self.assertNotIn("googleapis", css + lies(os.path.join(self.custom, "public.js")))               # V15
        self.assertTrue(css.count("html.vo") >= 8)                       # nur oeffentliche Seiten (Marke aus public.js)
        self.assertIn("html.vo header{display:none !important}", css)          # 0.2.1: kein Kopf wie im Mockup
        self.assertIn("max-width:460px !important", css)
        self.assertTrue(lies(os.path.join(self.custom, "version.txt")).strip().isdigit())
        self.assertEqual(json.loads(lies(self.gemerkt))["name"], self.env["FUSS_NAME"])
        for n in ("custom.css", "public.js", "version.txt", "Lato-Regular.ttf"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.custom, n)).st_mode), 0o644, n)

    def test_kontrast_der_abgeleiteten_farben(self):
        self.schreiben()
        css = lies(os.path.join(self.custom, "custom.css"))
        import re
        knopf = re.search(r"\.btn-primary,html\.vo \.btn-outline-light\{background:(#[0-9A-F]{6})", css).group(1)
        schrift = re.search(r"html\.vo body\{[^}]*;color:(#[0-9A-F]{6})", css).group(1)

        def lum(h):
            k = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            k = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in k]
            return 0.2126 * k[0] + 0.7152 * k[1] + 0.0722 * k[2]
        kontrast = lambda a, b: (max(lum(a), lum(b)) + 0.05) / (min(lum(a), lum(b)) + 0.05)
        self.assertGreaterEqual(kontrast(knopf, "#FFFFFF"), 4.5, knopf)
        self.assertGreaterEqual(kontrast(schrift, "#C7DFA5"), 4.5, schrift)          # Rand des Verlaufs
        self.assertGreaterEqual(kontrast(schrift, "#FFFFFF"), 4.5, schrift)

    def test_fremde_datei_bleibt_erhalten(self):
        schreibe(os.path.join(self.custom, "public.js"), "// von Hand\n")
        self.schreiben()
        alt = [n for n in os.listdir(self.custom) if n.startswith("public.js.vorher-")]
        self.assertEqual(len(alt), 1)
        self.assertEqual(lies(os.path.join(self.custom, alt[0])), "// von Hand\n")
        self.schreiben()                                                    # eigene Datei: keine weitere Sicherung
        self.assertEqual(len([n for n in os.listdir(self.custom) if n.startswith("public.js.vorher-")]), 1)

    def test_eingaben(self):
        for falsch in ("C7DFA5", "#C7DFA", "#GGGGGG", "grün"):
            self.assertNotEqual(bash(f'pruefe_farbe "{falsch}"').returncode, 0, falsch)
        self.assertEqual(bash('pruefe_farbe "#c7dfa5"').returncode, 0)
        self.assertNotEqual(bash('pruefe_name ""').returncode, 0)
        self.assertNotEqual(bash('pruefe_name "' + "x" * 121 + '"').returncode, 0)
        self.assertNotEqual(bash("pruefe_name $'zwei\\nZeilen'").returncode, 0)

    def test_favicon(self):
        import struct
        import zlib
        def png(b, h):
            kopf = struct.pack(">IIBBBBB", b, h, 8, 2, 0, 0, 0)
            return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + kopf + struct.pack(">I", zlib.crc32(b"IHDR" + kopf))
        gut, falsch = os.path.join(self.tmp.name, "gut.png"), os.path.join(self.tmp.name, "klein.png")
        with open(gut, "wb") as f:
            f.write(png(512, 512))
        with open(falsch, "wb") as f:
            f.write(png(64, 64))
        self.assertEqual(bash(f'pruefe_favicon "{gut}"').returncode, 0)
        self.assertNotEqual(bash(f'pruefe_favicon "{falsch}"').returncode, 0)
        r = self.schreiben(FAVICON_DATEI=gut)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.custom, "favicon.png")))

    def test_seitentitel(self):
        konf = os.path.join(self.tmp.name, "config.json")
        schreibe(konf, json.dumps({"PublicName": "Alter Name", "Port": ":53842", "Authentication": {"Method": 0}}))
        os.chmod(konf, 0o600)
        r = bash(f'setze_seitentitel "{konf}"', self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        neu = json.loads(lies(konf))
        self.assertEqual(neu, {"PublicName": self.env["FUSS_NAME"], "Port": ":53842", "Authentication": {"Method": 0}})
        self.assertEqual(stat.S_IMODE(os.stat(konf).st_mode), 0o600)
        vorher = os.stat(konf).st_mtime_ns
        bash(f'setze_seitentitel "{konf}"', self.env)                       # gleicher Name: Datei unberuehrt
        self.assertEqual(os.stat(konf).st_mtime_ns, vorher)

    def test_gemerkte_werte(self):
        self.schreiben()
        r = bash(f'DATEN="{self.tmp.name}"; aussehen_werte; printf "%s|%s|%s|%s" "$FUSS_NAME" "$FUSS_URL" "$IMPRESSUM_URL" "$FARBE"',
                 {"FUSS_NAME": "", "FUSS_URL": "", "IMPRESSUM_URL": "", "FARBE": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, self.env["FUSS_NAME"] + "|https://www.example.org/|https://www.example.org/impressum/|#C7DFA5")

    def test_public_js_im_browser(self):
        """Fusszeile und deutsche Texte auf einer Seite wie html_download_password.tmpl von Gokapi 2.2.4."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright fehlt")
        self.schreiben()
        js = lies(os.path.join(self.custom, "public.js"))
        seite = """<!doctype html><html lang="en"><head><title>Praxis: Password required</title></head>
<body class="d-flex h-100 text-center text-white bg-dark"><main><div class="card"><div class="card-body">
<h4 class="card-title">Password required</h4><input type="password" id="passwordFile" placeholder="Enter password">
<span style="color:red"> Incorrect password!</span><br><button type="submit" class="btn btn-outline-light">Continue</button>
</div></div><script>""" + js.replace("</", "<\\/") + """</script></main>
<footer class="mt-auto text-white-50"><p> Powered by <a href="https://github.com/Forceu/Gokapi">Gokapi v2.2.4</a></p></footer>
</body></html>"""
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/pw-browsers")
        with sync_playwright() as p:
            b = p.chromium.launch()
            s = b.new_page()
            s.set_content(seite)
            fuss = s.locator("footer")
            self.assertEqual(" ".join(fuss.inner_text().split()), self.env["FUSS_NAME"] + " · Impressum und Datenschutz · mit Gokapi")
            links = fuss.locator("a")
            self.assertEqual(links.nth(0).get_attribute("href"), "https://www.example.org/")
            self.assertEqual(links.nth(1).get_attribute("href"), "https://www.example.org/impressum/")
            self.assertEqual(links.nth(0).get_attribute("rel"), "noopener noreferrer")
            self.assertEqual(s.locator("h4").inner_text(), "Ihre Dokumente")
            self.assertEqual(s.locator("button").inner_text(), "Weiter")
            self.assertIn("Code falsch", s.locator("main span").inner_text())
            self.assertEqual(s.locator("#passwordFile").get_attribute("placeholder"), "Code eingeben")
            # 0.2.1: Layout wie im Mockup – Einleitung, Label „Code“, Hinweis; nur einmal, auch bei erneutem Lauf
            self.assertIn("persönlichen Code", s.locator(".vo-text").inner_text())
            self.assertEqual(s.locator("label.vo-label").get_attribute("for"), "passwordFile")
            self.assertEqual(s.locator(".vo-hinweis").count(), 1)
            s.evaluate("document.dispatchEvent(new Event('DOMContentLoaded'))")
            self.assertEqual(s.locator(".vo-text").count(), 1)
            self.assertEqual(s.evaluate("document.documentElement.className + '|' + document.documentElement.lang + '|' + document.title"),
                             "vo|de|Praxis: Code erforderlich")
            self.assertEqual(s.locator("script").count(), 1)                 # der Name kam als Text, nicht als HTML
            b.close()


if __name__ == "__main__":
    unittest.main(verbosity=1)
