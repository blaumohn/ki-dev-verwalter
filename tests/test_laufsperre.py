"""Tests: aufgabe erkennt Läufe an der Laufsperre von ki-dev (verwalter-xkr).

Die Sperre hält ein eigener Prozess mit echtem fcntl.flock, ohne ki-dev.
Aufruf: python3 -m unittest discover tests
"""

import json
import os
import subprocess
import tempfile
import time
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
# lauf-status fragt ki-dev nach dem Stand: Attrappe gibt {} aus, Code 0
KI_DEV = "#!/bin/sh\necho '{}'\nexit 0\n"
# Halter: öffnet mit "a", hält flock(LOCK_EX), meldet „bereit“, wartet auf stdin-Ende
HALTER = """import fcntl, sys
f = open(sys.argv[1], "a")
fcntl.flock(f, fcntl.LOCK_EX)
print("bereit", flush=True)
sys.stdin.read()
"""
LAUF = "probe-ix1-1"


class Laufsperre(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.data, self.repo = self.tmp / "daten", self.tmp / "ziel-repo"
        self.runs = self.tmp / ".local/state/ki-dev/runs/ziel-repo-12345678"
        (self.tmp / "bin").mkdir()
        (self.tmp / "bin/bd").write_text(BD)
        (self.tmp / "bin/bd").chmod(0o755)
        (self.tmp / ".local/bin").mkdir(parents=True)
        (self.tmp / ".local/bin/ki-dev").write_text(KI_DEV)
        (self.tmp / ".local/bin/ki-dev").chmod(0o755)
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
        return done.stderr

    def lauf(self, name=LAUF):
        """Profil, gesicherter Stand und Bau wie in test_lauf_ohne_ki_dev."""
        self.ok("profil-anlegen", "probe", name, "bd-1", "ki-dev-ziel-probe")
        self.ok("stand-sichern", "probe", f"Vor {name}")
        self.ok("bau-anlegen", "probe", name)

    def halter(self, run_id):
        """Eigener Prozess hält .<run_id>.lock mit fcntl.flock(LOCK_EX)."""
        self.runs.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            ["python3", "-c", HALTER, str(self.runs / f".{run_id}.lock")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
        self.addCleanup(self.ende, proc)
        self.assertEqual(proc.stdout.readline(), "bereit\n")
        return proc

    def ende(self, proc, kill=False):
        if proc.poll() is None:
            if kill:
                proc.kill()
            else:
                proc.stdin.close()
        proc.wait()
        for stream in (proc.stdin, proc.stdout):
            if not stream.closed:
                stream.close()

    def attrappe(self):
        """Shell, deren Befehlstext alle vier alten pgrep-Muster trifft."""
        text = (f"sleep 60; : ki_dev.cli {self.data}/probe/profil-ix1.toml "
                f"--run-id {LAUF} {self.data}/probe/bau-ix1")
        proc = subprocess.Popen(["sh", "-c", text])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)

    def status(self, name=LAUF):
        """Die Prozesszeile; danach folgt die Karte Lauf-Schleife (b0p)."""
        lines = self.ok("lauf-status", "probe", name).splitlines()
        found = [line for line in lines if line in ("Prozess läuft", "kein Prozess")]
        self.assertEqual(len(found), 1, lines)
        return found[0]

    def starten(self, name=LAUF):
        return self.run_task("lauf-starten", "--trocken", "probe", name, "bd-1")

    # AC1
    def test_lauf_status_folgt_der_sperre(self):
        self.lauf()
        self.assertEqual(self.status(), "kein Prozess")
        proc = self.halter(LAUF)
        self.assertEqual(self.status(), "Prozess läuft")
        self.halter("probe-ix1-12")  # andere ID mit gleichem Anfang
        self.ende(proc)
        self.assertEqual(self.status(), "kein Prozess")

    def test_lauf_status_endet_mit_karte(self):
        self.lauf()
        out = self.ok("lauf-status", "probe", LAUF)
        head = "\n##### karten/lauf-schleife.md\n"
        self.assertIn(head, out)
        card = (SCRIPT.parent / "karten/lauf-schleife.md").read_text()
        self.assertTrue(out.endswith(head + card + "\n"), out[-200:])
        self.assertLess(out.index("kein Prozess\n"), out.index(head))

    # AC2
    def test_lauf_starten_haelt_bei_lauf_mit_gleichem_praefix(self):
        self.lauf()
        proc = self.halter("probe-ix2-1")
        err = self.halt("lauf-starten", "--trocken", "probe", LAUF, "bd-1")
        self.assertIn("Auftrag probe hat schon einen Lauf", err)
        self.ende(proc)
        self.assertIn(f"--run-id {LAUF} bd-1", self.ok(
            "lauf-starten", "--trocken", "probe", LAUF, "bd-1"))

    def test_lauf_starten_andere_sperren_halten_nicht(self):
        self.lauf()
        for run_id in ("probe-x", "probe-ix2", "probe-ax2-1", "proben-ix2-1",
                       "andere-ix1-1", "version-fix"):
            self.halter(run_id)
        done = self.starten()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("hat schon einen Lauf", done.stderr)

    # AC3
    def test_bau_entfernen_haelt_bei_lauf_mit_gleichem_kuerzel(self):
        self.lauf()
        proc = self.halter("probe-ix1-3")
        self.assertIn("ein Lauf benutzt diesen Bau",
                      self.halt("bau-entfernen", "probe", LAUF))
        self.assertTrue((self.data / "probe/bau-ix1").is_dir())
        self.ende(proc)
        self.ok("bau-entfernen", "probe", LAUF)
        self.assertFalse((self.data / "probe/bau-ix1").exists())

    # AC4
    def test_bau_entfernen_anderes_kuerzel_haelt_nicht(self):
        self.lauf()
        for run_id in ("probe-ix12-1", "probe-ix2-1", "andere-ix1-1", "probe-ix1"):
            self.halter(run_id)
        self.ok("bau-entfernen", "probe", LAUF)
        self.assertFalse((self.data / "probe/bau-ix1").exists())

    # AC5, AC8
    def test_laeufe_listet_jede_gehaltene_sperre(self):
        self.assertEqual(self.ok("laeufe"), "nichts läuft\n")
        for run_id in ("probe-ix1-1", "version-fix", "usage"):
            self.halter(run_id)
        (self.runs / ".frei-ix1-1.lock").write_text("")
        other = self.runs.parent / "anderes-repo-87654321"
        other.mkdir()
        self.runs, saved = other, self.runs
        self.halter("zweit-mx3-2")
        self.runs = saved
        lines = self.ok("laeufe").splitlines()
        self.assertEqual(lines, ["probe-ix1-1", "version-fix", "zweit-mx3-2"])

    # AC8
    def test_usage_lock_ist_kein_lauf(self):
        self.lauf()
        self.halter("usage")
        self.assertEqual(self.ok("laeufe"), "nichts läuft\n")
        self.assertEqual(self.status(), "kein Prozess")
        self.assertEqual(self.starten().returncode, 0)
        self.ok("bau-entfernen", "probe", LAUF)

    # AC7
    def test_befehlstext_ist_kein_lauf(self):
        self.lauf()
        self.attrappe()
        self.assertEqual(self.ok("laeufe"), "nichts läuft\n")
        self.assertEqual(self.status(), "kein Prozess")
        done = self.starten()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.ok("bau-entfernen", "probe", LAUF)
        self.assertFalse((self.data / "probe/bau-ix1").exists())

    # AC9
    def test_pruefen_legt_keine_sperre_an(self):
        self.lauf()
        self.runs.mkdir(parents=True)
        (self.runs / ".usage.lock").write_text("")
        before = sorted(p.name for p in self.runs.iterdir())
        self.ok("laeufe")
        self.status()
        self.assertEqual(self.starten().returncode, 0)
        self.ok("bau-entfernen", "probe", LAUF)
        self.assertEqual(sorted(p.name for p in self.runs.iterdir()), before)
        self.assertEqual(list(self.runs.parent.iterdir()), [self.runs])

    # AC10
    def test_sperre_ohne_halter_ist_kein_lauf(self):
        self.lauf()
        beendet = self.halter("probe-ix2-1")
        self.ende(beendet)
        abgestuerzt = self.halter("probe-ix1-2")
        self.ende(abgestuerzt, kill=True)
        self.assertEqual(abgestuerzt.returncode, -9)
        for run_id in ("probe-ix2-1", "probe-ix1-2"):
            self.assertTrue((self.runs / f".{run_id}.lock").is_file())
        self.assertEqual(self.ok("laeufe"), "nichts läuft\n")
        self.assertEqual(self.status("probe-ix1-2"), "kein Prozess")
        done = self.starten()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.ok("bau-entfernen", "probe", LAUF)
        self.assertFalse((self.data / "probe/bau-ix1").exists())


class XdgStateHome(unittest.TestCase):
    """Ort der Laufdaten wie ki-dev: XDG_STATE_HOME nur, wenn absolut (8ur)."""

    REPO = "ziel-repo-12345678"

    def setUp(self):
        base = Laufsperre("run")
        self.addCleanup(base.doCleanups)
        base.setUp()
        self.base = base
        self.tmp, self.env = base.tmp, base.env
        self.home_runs = self.tmp / ".local/state/ki-dev/runs" / self.REPO
        state = tempfile.TemporaryDirectory()  # außerhalb von HOME
        self.addCleanup(state.cleanup)
        self.state = Path(state.name).resolve()
        self.xdg_runs = self.state / "ki-dev/runs" / self.REPO

    def setze(self, wert):
        """XDG_STATE_HOME je Fall ausdrücklich; None heißt ungesetzt."""
        self.env.pop("XDG_STATE_HOME", None)
        if wert is not None:
            self.env["XDG_STATE_HOME"] = wert

    def halter(self, runs, run_id):
        self.base.runs = runs
        return self.base.halter(run_id)

    def aufgabe(self, *argv):
        """Im Temp-Verzeichnis, damit ein relativer Wert dort hinzeigt."""
        done = subprocess.run([str(SCRIPT), *argv], env=self.env, cwd=self.tmp,
                              text=True, capture_output=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        return done.stdout

    def messwert(self, runs, prozent, mtime):
        quota = runs / "lauf-ix1-1/quota"
        quota.mkdir(parents=True)
        datei = quota / "m.json"
        datei.write_text(json.dumps(
            {"used_percent": prozent, "resets_at": time.time() + 3600}))
        os.utime(datei, (mtime, mtime))

    def nur_home(self, wert):
        self.setze(wert)
        self.halter(self.home_runs, "home-ix1-1")
        (self.tmp / "state").mkdir(exist_ok=True)
        self.halter(self.tmp / "state/ki-dev/runs" / self.REPO, "relativ-ix1-1")
        self.assertEqual(self.aufgabe("laeufe"), "home-ix1-1\n")

    # AC1
    def test_relativ_gilt_als_nicht_gesetzt(self):
        self.nur_home("state")

    # AC2, AC3
    def test_absolut_liest_unter_xdg_state_home(self):
        self.setze(str(self.state))
        self.halter(self.home_runs, "home-ix1-1")
        self.assertEqual(self.aufgabe("laeufe"), "nichts läuft\n")
        self.halter(self.xdg_runs, "xdg-ix1-1")
        self.assertEqual(self.aufgabe("laeufe"), "xdg-ix1-1\n")

    # AC4
    def test_absolut_kontingent_aus_xdg_state_home(self):
        self.setze(str(self.state))
        jetzt = time.time()
        self.messwert(self.xdg_runs, 42, jetzt - 60)
        self.messwert(self.home_runs, 13, jetzt)  # jünger, aber falscher Ort
        self.assertIn("42 % belegt", self.aufgabe("kontingent"))

    # AC5
    def test_ungesetzt_wie_bisher(self):
        self.nur_home(None)

    # AC6
    def test_leer_gilt_als_nicht_gesetzt(self):
        self.nur_home("")


if __name__ == "__main__":
    unittest.main()
