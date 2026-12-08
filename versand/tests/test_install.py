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
        r = self.lauf(OEFFENTLICHE_URL="", PRAXISNAME="", WEITERLEITUNG="", PROXY_IP="")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(lies(konf), vorher)
        proto = lies(self.proto)
        self.assertNotIn("runuser", proto)
        self.assertIn("ufw allow from 192.0.2.1", proto)

    def test_firewall_aus(self):
        r = self.lauf(FIREWALL="0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("ufw", lies(self.proto))

    def test_falsche_url_bricht_vor_aenderungen_ab(self):
        r = self.lauf(OEFFENTLICHE_URL="http://abholung.example.org")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(list(self.alle_dateien()), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
