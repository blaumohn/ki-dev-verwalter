"""Tests für ./aufgabe ohne ki-dev und ohne Netz: echtes git, bd als Attrappe.

Aufruf: python3 -m unittest discover tests
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "aufgabe"
BD = """#!/bin/sh
case "$*" in
  *"config show"*)
    [ -n "$BD_OHNE_GRENZEN" ] && { echo '{}'; exit 0; }
    echo '{"lint.max-chars.description": 1, "lint.max-chars.design": 1,'
    echo ' "lint.max-chars.acceptance_criteria": 1, "lint.max-chars.notes": 1}' ;;
  *lint*) echo '{"results": []}' ;;
  create*) pwd -P > "$HOME/bd-pwd"; echo '{"id": "x-1"}' ;;
  *) echo "bd-Attrappe: $*" >&2; exit 1 ;;
esac
"""


class Aufgabe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.data, self.repo = self.tmp / "daten", self.tmp / "ziel-repo"
        (self.tmp / "bin").mkdir()
        (self.tmp / "bin/bd").write_text(BD)
        (self.tmp / "bin/bd").chmod(0o755)
        self.env = {
            "PATH": f"{self.tmp / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.tmp),
            "KI_DEV_VERWALTER_DATEN": str(self.data),
            "KI_DEV_REPO": str(self.tmp / "kein-ki-dev"),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        self.repo.mkdir()
        self.git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "datei.txt").write_text("x\n")
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-q", "-m", "Anfang")

    def git(self, cwd, *argv):
        done = subprocess.run(["git", "-C", str(cwd), *argv], env=self.env,
                              text=True, capture_output=True, check=True)
        return done.stdout

    def run_task(self, *argv, **env):
        return subprocess.run([str(SCRIPT), *argv], env={**self.env, **env},
                              text=True, capture_output=True)

    def ok(self, *argv, **env):
        done = self.run_task(*argv, **env)
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        return done.stdout

    def halt(self, *argv, **env):
        done = self.run_task(*argv, **env)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("HALT:", done.stderr)
        return done.stderr

    def create(self, **env):
        return self.ok("auftrag-anlegen", "probe", self.repo, "ki-dev-ziel-probe",
                       **env)

    def test_auftrag_anlegen(self):
        out = self.create()
        folder = self.data / "probe"
        self.assertIn("Zielzweig ki-dev-ziel-probe neu ab", out)
        self.assertNotIn("Fehlt im Ziel-Repo", out)
        self.assertIn("ki-dev-ziel-probe", (folder / "stand.md").read_text())
        self.assertTrue((folder / "ziel/datei.txt").is_file())
        self.assertTrue((folder / "vorlage-bau/.ki-dev/config.toml").is_file())
        last = (self.data / "auftraege.md").read_text().splitlines()[-1]
        self.assertTrue(last.startswith("| probe | "), last)
        self.assertEqual(self.git(self.data, "status", "--short"), "")
        self.assertEqual(self.git(self.repo, "status", "--short"), "")
        self.assertEqual(self.git(self.repo, "branch", "--show-current"), "main\n")
        self.assertIn("Einrichtung vollständig",
                      self.ok("einrichtung-pruefen", "probe", self.repo))

    def test_fehlendes_im_hauptordner_wird_genannt(self):
        out = self.create(BD_OHNE_GRENZEN="1")
        self.assertIn("Fehlt im Ziel-Repo", out)
        self.assertIn("lint.max-chars.design fehlt", out)
        err = self.halt("einrichtung-pruefen", "probe", self.repo,
                        BD_OHNE_GRENZEN="1")
        self.assertIn("erst den Menschen fragen", err)

    def test_auftrag_anlegen_haelt_an(self):
        self.create()
        self.assertIn("besteht schon", self.halt(
            "auftrag-anlegen", "probe", self.repo, "ki-dev-ziel-probe"))
        self.assertIn("kein Hauptordner", self.halt(
            "auftrag-anlegen", "zwei", self.tmp, "ki-dev-ziel-zwei"))
        self.assertIn("geschützt", self.halt(
            "auftrag-anlegen", "zwei", self.repo, "main"))
        self.assertIn("Kleinbuchstaben", self.halt(
            "auftrag-anlegen", "Zwei-2", self.repo, "ki-dev-ziel-zwei"))
        self.assertFalse((self.data / "zwei").exists())
        self.assertNotIn("zwei", self.git(self.repo, "branch", "--list"))

    def test_zweig_schon_ausgecheckt(self):
        self.git(self.repo, "checkout", "-q", "-b", "arbeit")
        err = self.halt("auftrag-anlegen", "probe", self.repo, "arbeit")
        self.assertIn("Arbeitsbaum", err)
        self.assertFalse((self.data / "probe").exists())

    def test_einlesen_zeigt_regeln_und_stand(self):
        self.create()
        out = self.ok("einlesen", "probe")
        for name in ("regeln.md", "handgriffe.md", "auftraege.md",
                     "probe/stand.md"):
            self.assertIn(f"##### {name}", out)
        self.assertIn("stand.md fehlt", self.halt("einlesen", "fehlt"))

    def test_lauf_ohne_ki_dev(self):
        self.create()
        lauf = "probe-ix1-1"
        out = self.ok("profil-anlegen", "probe", lauf, "bd-1", "ki-dev-ziel-probe")
        profile = self.data / "probe/profil-ix1.toml"
        self.assertEqual(out.splitlines()[0], str(profile))
        self.assertIn(f'workdir = "{self.data}/probe/bau-ix1"', profile.read_text())
        self.assertIn("nicht gesichert", self.halt(
            "lauf-starten", "--trocken", "probe", lauf, "bd-1"))
        self.ok("stand-sichern", "probe", "Vor Start")
        self.ok("bau-anlegen", "probe", lauf)
        build = self.data / "probe/bau-ix1"
        self.assertTrue((build / ".ki-dev/config.toml").is_file())
        self.assertEqual(self.git(build, "status", "--short"), "")
        out = self.ok("lauf-starten", "--trocken", "probe", lauf, "bd-1")
        self.assertIn(f"-f implement start --profile {profile} --run-id {lauf} bd-1",
                      out)
        self.ok("bau-entfernen", "probe", lauf)
        self.assertFalse(build.exists())

    def test_befund_melden_ohne_ki_dev_repo(self):
        text = self.tmp / "befund.md"
        text.write_text("Befund\n")
        self.assertIn("KI_DEV_REPO", self.halt("befund-melden", "Titel", text))

    def befund(self):
        text = self.tmp / "befund.md"
        text.write_text("Befund\n")
        return "befund-melden", "Titel", text

    def bd_lief_in(self):
        return Path((self.tmp / "bd-pwd").read_text().strip())

    def test_befund_melden_mit_repo(self):
        (self.repo / ".beads").mkdir()
        out = self.ok(*self.befund(), "--repo", self.repo)
        self.assertEqual(out, "x-1\n")
        self.assertEqual(self.bd_lief_in(), self.repo)

    def test_befund_melden_ohne_repo_nach_ki_dev(self):
        out = self.ok(*self.befund(), KI_DEV_REPO=str(self.repo))
        self.assertEqual(out, "x-1\n")
        self.assertEqual(self.bd_lief_in(), self.repo)

    def test_befund_melden_repo_ohne_git(self):
        folder = self.tmp / "ohne-git"
        (folder / ".beads").mkdir(parents=True)
        err = self.halt(*self.befund(), "--repo", folder)
        self.assertIn(str(folder), err)
        self.assertFalse((self.tmp / "bd-pwd").exists())

    def test_befund_melden_repo_ohne_beads(self):
        err = self.halt(*self.befund(), "--repo", self.repo)
        self.assertIn(str(self.repo), err)
        self.assertFalse((self.tmp / "bd-pwd").exists())


if __name__ == "__main__":
    unittest.main()
