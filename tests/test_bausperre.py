"""Tests: aufgabe erkennt Bauten an der Bausperre von ki-dev (verwalter-pe4).

Eine ki-dev-Attrappe beantwortet build-status nach dem Vertrag aus ki-dev
7f1c77b (0: kein Bau; 3: Zeile zum Bau; 2: No such command), ohne docker
und ohne echten Bau. Aufruf: python3 -m unittest discover tests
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
    echo '[{"key": "lint.max-chars.description", "value": "1", "source": "config.yaml"},'
    echo ' {"key": "lint.max-chars.design", "value": "1", "source": "config.yaml"},'
    echo ' {"key": "lint.max-chars.acceptance_criteria", "value": "1", "source": "config.yaml"},'
    echo ' {"key": "lint.max-chars.notes", "value": "1", "source": "config.yaml"},'
    echo ' {"key": "validation.max-chars", "value": "error", "source": "config.yaml"}]' ;;
  *lint*) echo '{"results": []}' ;;
  *) echo "bd-Attrappe: $*" >&2; exit 1 ;;
esac
"""
# build-status: Code aus $HOME/bau-code (fehlt: 0), Text aus $HOME/bau-text;
# bei 0 und 3 nach stdout, sonst nur nach stderr (wie typer); sonst {} mit 0
KI_DEV = """#!/bin/sh
if [ "$1" = build-status ]; then
  code=0
  [ -f "$HOME/bau-code" ] && code=$(cat "$HOME/bau-code")
  text=""
  [ -f "$HOME/bau-text" ] && text=$(cat "$HOME/bau-text")
  case "$code" in
    0|3) [ -n "$text" ] && printf '%s\\n' "$text" ;;
    *) [ -n "$text" ] && printf '%s\\n' "$text" >&2 ;;
  esac
  exit "$code"
fi
echo '{}'
exit 0
"""
# pgrep-Attrappe statt echter Shell mit setup-runtime im Befehlstext:
# Verwalter auf dem Host mit altem aufgabe würden sonst halten
PGREP = """#!/bin/sh
echo "$*" > "$HOME/pgrep-aufruf"
echo '4711 python3 setup-runtime x'
"""
BAU = "Image-Bau aus /pfad/repo, Commit abc1234, PID 4711, seit 10:00"
# alte Runtime ohne build-status: click-Fehler auf stderr, mehrzeilig, Code 2
ALT = ("Usage: ki-dev [OPTIONS] COMMAND [ARGS]...\n"
       "Try 'ki-dev --help' for help.\n\n"
       "Error: No such command 'build-status'.")
LAUF = "probe-ix1-1"


class Bausperre(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.data, self.repo = self.tmp / "daten", self.tmp / "ziel-repo"
        (self.tmp / "bin").mkdir()
        (self.tmp / "bin/bd").write_text(BD)
        (self.tmp / "bin/bd").chmod(0o755)
        self.ki_dev = self.tmp / ".local/bin/ki-dev"
        self.ki_dev.parent.mkdir(parents=True)
        self.ki_dev.write_text(KI_DEV)
        self.ki_dev.chmod(0o755)
        self.env = {
            "PATH": f"{self.tmp / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.tmp),
            "KI_DEV_VERWALTER_DATEN": str(self.data),
            "KI_DEV_REPO": str(self.tmp / "kein-ki-dev"),
            "KI_DEV_VERWALTER_FREI": str(10**15),  # wie test_aufgabe.py
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        self.repo.mkdir()
        self.git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "datei.txt").write_text("x\n")
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-q", "-m", "Anfang")
        self.ok("auftrag-anlegen", "probe", self.repo, "ki-dev-ziel-probe")
        self.ok("profil-anlegen", "probe", LAUF, "bd-1", "ki-dev-ziel-probe")
        self.ok("stand-sichern", "probe", f"Vor {LAUF}")
        self.ok("bau-anlegen", "probe", LAUF)

    def git(self, cwd, *argv):
        return subprocess.run(["git", "-C", str(cwd), *argv], env=self.env,
                              text=True, capture_output=True, check=True).stdout

    def run_task(self, *argv):
        return subprocess.run([str(SCRIPT), *argv], env=self.env,
                              text=True, capture_output=True, check=False)

    def ok(self, *argv):
        done = self.run_task(*argv)
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        return done.stdout

    def halt(self, *argv):
        done = self.run_task(*argv)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("HALT:", done.stderr)
        self.assertNotIn("start --profile", done.stdout)
        return done.stderr

    def bau(self, code, text=None):
        (self.tmp / "bau-code").write_text(f"{code}\n")
        if text is not None:
            (self.tmp / "bau-text").write_text(text + "\n")

    def pgrep(self):
        (self.tmp / "bin/pgrep").write_text(PGREP)
        (self.tmp / "bin/pgrep").chmod(0o755)

    def starten(self):
        return ("lauf-starten", "--trocken", "probe", LAUF, "bd-1")

    # AC1
    def test_lauf_starten_haelt_genau_bei_bau(self):
        self.bau(3, BAU)
        err = self.halt(*self.starten())
        self.assertIn("Runtime oder Image wird gerade gebaut", err)
        self.assertIn("Image-Bau aus /pfad/repo", err)
        self.bau(0, "kein Bau")
        self.assertIn("start --profile", self.ok(*self.starten()))

    # AC2
    def test_laeufe_zeigt_bauzeile(self):
        self.bau(3, BAU)
        self.assertEqual(self.ok("laeufe"), BAU + "\n")
        self.bau(0, "kein Bau")
        self.assertEqual(self.ok("laeufe"), "nichts läuft\n")

    # AC3, AC4
    def test_befehlstext_aendert_nichts_und_kein_pgrep(self):
        self.pgrep()
        self.bau(0, "kein Bau")
        self.assertEqual(self.ok("laeufe"), "nichts läuft\n")
        self.assertIn("start --profile", self.ok(*self.starten()))
        self.assertFalse((self.tmp / "pgrep-aufruf").exists())

    # AC5
    def test_alte_runtime_haelt(self):
        self.bau(2, ALT)
        err = self.halt(*self.starten())
        self.assertIn("Bausperre nicht abfragbar", err)
        self.assertIn("endete mit 2", err)
        self.assertIn("No such command", err)

    # AC6
    def test_ohne_startdatei_haelt(self):
        self.ki_dev.unlink()
        err = self.halt(*self.starten())
        self.assertIn("Bausperre nicht abfragbar", err)
        self.assertIn(str(self.ki_dev), err)

    # AC7
    def test_laeufe_nennt_nicht_abfragbar(self):
        self.bau(2, ALT)
        done = self.run_task("laeufe")
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("Bausperre nicht abfragbar", lines[0])
        self.assertIn("No such command", lines[0])
        self.assertNotIn("nichts läuft", done.stdout)


if __name__ == "__main__":
    unittest.main()
