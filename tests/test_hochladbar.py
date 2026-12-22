"""Das Repo bleibt hochladbar: keine Heimatpfade, Adressen, Laufnamen, fremde Autoren.

Geprüft werden eingecheckte Dateien (Inhalt aus dem Arbeitsbaum) und die
Autorenadressen der Commits, nicht Commit-Nachrichten und nicht Committer.

Aufruf: python3 -m unittest tests.test_hochladbar
"""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOREPLY = "users.noreply.github.com"
ERLAUBTE_DOMAINS = {"example.invalid", "example.com", NOREPLY}
ERLAUBTE_ADRESSEN = {"noreply" + "@" + "github.com"}

# Muster zusammengesetzt, damit dieser Quelltext sie selbst nicht trifft
HEIMATPFAD = re.compile("/" + "(?:Users/|home/[a-z])")
MAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
LAUFNAME = re.compile(r"\b[a-z][a-z0-9]*-([imr][a-z0-9.]+)-[0-9]{1,3}\b")
PLATZHALTER = re.compile(r"[imr]x[0-9]+")


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args],
                          capture_output=True, text=True, check=True).stdout


def _mail_erlaubt(adresse):
    adresse = adresse.lower()
    domain = adresse.rpartition("@")[2]
    return domain in ERLAUBTE_DOMAINS or adresse in ERLAUBTE_ADRESSEN


def _pruefe_datei(name, text):
    befunde = []
    for nr, zeile in enumerate(text.splitlines(), 1):
        for m in HEIMATPFAD.finditer(zeile):
            befunde.append(f"{name}:{nr}: Heimatpfad: {m.group(0)}")
        for m in MAIL.finditer(zeile):
            if not _mail_erlaubt(m.group(0)):
                befunde.append(f"{name}:{nr}: Mailadresse: {m.group(0)}")
        for m in LAUFNAME.finditer(zeile):
            if not PLATZHALTER.fullmatch(m.group(1)):
                befunde.append(f"{name}:{nr}: Laufname: {m.group(0)}")
    return befunde


def pruefe(repo):
    """Befunde „Datei:Zeile: Art: Treffer“ bzw. „Commit <kurz-sha>: Art: Adresse“."""
    repo = Path(repo)
    befunde = []
    for name in _git(repo, "ls-files", "-z").split("\0"):
        if not name:
            continue
        pfad = repo / name
        if pfad.is_symlink() or not pfad.is_file():
            continue
        try:
            text = pfad.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        befunde += _pruefe_datei(name, text)
    hat_commit = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "-q", "HEAD"],
        capture_output=True).returncode == 0
    if hat_commit:
        for zeile in _git(repo, "log", "--format=%h %ae").splitlines():
            sha, _, adresse = zeile.partition(" ")
            if adresse.lower().rpartition("@")[2] != NOREPLY:
                befunde.append(f"Commit {sha}: Autorenadresse: {adresse}")
    return befunde


AUTOR = "1+probe" + "@" + NOREPLY
FREMD = "name" + "@" + "firma.de"


class EchtesRepo(unittest.TestCase):
    def test_echtes_repo_ohne_befund(self):
        ok = subprocess.run(["git", "-C", str(ROOT), "rev-parse",
                             "--is-inside-work-tree"], capture_output=True)
        if ok.returncode != 0:
            self.skipTest(f"{ROOT} ist kein Git-Arbeitsbaum")
        befunde = pruefe(ROOT)
        self.assertEqual(befunde, [], "\n" + "\n".join(befunde))

    def test_eigener_quelltext_ohne_befund(self):
        name = "tests/test_hochladbar.py"
        self.assertEqual(_pruefe_datei(name, Path(__file__).read_text("utf-8")), [])


class Faelle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.env = {**os.environ, "HOME": str(self.tmp),
                    "XDG_CONFIG_HOME": str(self.tmp / "config"),
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "probe", "GIT_COMMITTER_NAME": "probe"}
        self.git("init", "-q")

    def git(self, *args, autor=AUTOR, committer=AUTOR):
        env = {**self.env, "GIT_AUTHOR_EMAIL": autor,
               "GIT_COMMITTER_EMAIL": committer}
        return subprocess.run(["git", "-C", str(self.repo), *args], env=env,
                              capture_output=True, text=True, check=True).stdout

    def commit(self, dateien, nachricht="probe", **kw):
        for name, inhalt in dateien.items():
            pfad = self.repo / name
            pfad.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(inhalt, bytes):
                pfad.write_bytes(inhalt)
            else:
                pfad.write_text(inhalt, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", nachricht, **kw)
        return self.git("rev-parse", "--short", "HEAD").strip()

    def befunde_zu(self, inhalt):
        self.commit({"doc/notiz.md": "erste Zeile\n" + inhalt + "\n"})
        return pruefe(self.repo)

    def test_leeres_repo_ohne_befund(self):
        self.assertEqual(pruefe(self.repo), [])

    def test_heimatpfad_users(self):
        pfad = "/" + "Users/name/werk"
        self.assertEqual(self.befunde_zu(f"siehe {pfad}"),
                         ["doc/notiz.md:2: Heimatpfad: " + "/" + "Users/"])

    def test_heimatpfad_home(self):
        befunde = self.befunde_zu("/" + "home/name")
        self.assertEqual(befunde, ["doc/notiz.md:2: Heimatpfad: " + "/" + "home/n"])

    def test_fremde_mailadresse(self):
        self.assertEqual(self.befunde_zu(f"Kontakt {FREMD}."),
                         [f"doc/notiz.md:2: Mailadresse: {FREMD}"])

    def test_platzhalter_adressen_erlaubt(self):
        adressen = ["t@example.invalid", "a.b@example.com", "T@Example.COM",
                    "1+x@users.noreply.github.com", "noreply@github.com"]
        self.assertEqual(self.befunde_zu(" ".join(adressen)), [])

    def test_aehnliche_domains_sind_befunde(self):
        adressen = ["x@" + "example.com.evil.de", "x@" + "evilexample.com",
                    "x@" + "sub.example.com", "x@" + "sub.example.invalid",
                    "x@" + "github.com", "x@" + "noreply.github.com"]
        befunde = self.befunde_zu("\n".join(adressen))
        self.assertEqual(befunde, [f"doc/notiz.md:{nr}: Mailadresse: {a}"
                                   for nr, a in enumerate(adressen, 2)])

    def test_laufname_mit_echter_kennung(self):
        namen = ["probe-i" + "abc-2", "lauf-r" + "9q-1", "x-m" + "1.2-30"]
        befunde = self.befunde_zu("\n".join(f"siehe {n}" for n in namen))
        self.assertEqual(befunde, [f"doc/notiz.md:{nr}: Laufname: {n}"
                                   for nr, n in enumerate(namen, 2)])

    def test_erfundene_laufnamen_erlaubt(self):
        self.assertEqual(self.befunde_zu(
            "probe-ix1-1 zweit-mx3-2 home-ix1-1 lauf-rx42-100"), [])

    def test_ordner_mit_langer_zahl_kein_laufname(self):
        self.assertEqual(self.befunde_zu("ziel-repo-12345678 a-ixy-1234"), [])

    def test_fremder_autor_mit_kurz_sha(self):
        sha = self.commit({"a.txt": "a\n"}, autor=FREMD)
        self.assertEqual(pruefe(self.repo),
                         [f"Commit {sha}: Autorenadresse: {FREMD}"])

    def test_noreply_autor_mit_github_committer(self):
        self.commit({"a.txt": "a\n"}, committer="noreply" + "@" + "github.com")
        self.assertEqual(pruefe(self.repo), [])

    def test_commit_nachricht_mit_laufname_ohne_befund(self):
        lauf = "probe-i" + "abc-1"
        self.commit({"a.txt": "a\n"},
                    nachricht=f"Betreff {lauf}\n\nGenerated-by: ki-dev ({lauf})")
        self.assertEqual(pruefe(self.repo), [])

    def test_binaerdatei_uebersprungen(self):
        inhalt = b"\xff\xfe\x00" + b"/" + b"Users/name " + FREMD.encode()
        self.commit({"bild.bin": inhalt})
        self.assertEqual(pruefe(self.repo), [])

    def test_symlink_uebersprungen(self):
        ziel = self.tmp / "draussen.txt"
        ziel.write_text("/" + "Users/name\n", encoding="utf-8")
        (self.repo / "verweis").symlink_to(ziel)
        self.commit({})
        self.assertEqual(pruefe(self.repo), [])


if __name__ == "__main__":
    unittest.main()
