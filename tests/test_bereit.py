"""Tests: aufgabe bereit zeigt startbare Läufe vor einer Frage (verwalter-34g),
alte Läufe nur in einer Zählzeile (verwalter-j2p).

Echtes Skript per subprocess, HOME im Tempordner, ki-dev-Attrappe, die bei
runs RUNS_JSON ausgibt und mit RUNS_EXIT endet; Laufsperre mit echtem
fcntl.flock wie in test_laufsperre.py.
Aufruf: python3 -m unittest discover tests
"""

import json
import os
import subprocess
import tempfile
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "aufgabe"
KI_DEV = """#!/bin/sh
case "$1" in
  runs) printf '%s\\n' "$RUNS_JSON"; exit "${RUNS_EXIT:-0}" ;;
  *) echo "ki-dev-Attrappe: $*" >&2; exit 2 ;;
esac
"""
HALTER = """import fcntl, sys
f = open(sys.argv[1], "a")
fcntl.flock(f, fcntl.LOCK_EX)
print("bereit", flush=True)
sys.stdin.read()
"""
A = "probe"
STAND = "# Stand\n\nnichts\n"
ALT = "1 ältere Läufe ausgeblendet (last älter als 12 h)"
HAELT = "probe-ix1-1: hält (stopped), bereit: Prüfung rot"
FRAGE = ("# Stand\n\n## Wartet auf den Menschen\n\n"
         "- Soll {run_id} weiterlaufen?\n  Ohne Antwort: weiter\n")


def iso(stamp):
    return datetime.fromtimestamp(stamp, UTC).isoformat()


def lauf(run_id, activity="halted", status="stopped", reason="Prüfung rot",
         last=None):
    return {"repo": "ziel", "run_id": run_id, "status": status,
            "activity": activity, "reason": reason,
            "last": iso(time.time() if last is None else last)}


class Bereit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.data = self.tmp / "daten"
        self.runs = self.tmp / ".local/state/ki-dev/runs/ziel-12345678"
        (self.tmp / ".local/bin").mkdir(parents=True)
        self.ki_dev = self.tmp / ".local/bin/ki-dev"
        self.ki_dev.write_text(KI_DEV)
        self.ki_dev.chmod(0o755)
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.tmp),
            "KI_DEV_VERWALTER_DATEN": str(self.data),
            "KI_DEV_REPO": str(self.tmp / "kein-ki-dev"),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        (self.data / A).mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.data)], env=self.env,
                       check=True, capture_output=True)
        self.stand(STAND)

    def stand(self, text):
        (self.data / A / "stand.md").write_text(text)

    def bereit(self, runs=(), unreadable=(), code=0, raw=None, **extra):
        document = {"runs": list(runs), "stale_halts": [],
                    "unreadable": list(unreadable), "totals": {}}
        env = dict(self.env, RUNS_EXIT=str(code), **extra,
                   RUNS_JSON=raw if raw is not None else json.dumps(document))
        return subprocess.run([str(SCRIPT), "bereit", A], env=env, text=True,
                              capture_output=True, check=False)

    def lines(self, done, code):
        self.assertEqual(done.returncode, code, done.stderr + done.stdout)
        self.assertNotIn("HALT", done.stderr)
        return done.stdout.splitlines()

    def halt(self, done):
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertNotIn("nichts bereit", done.stdout)
        self.assertIn("HALT: ki-dev runs nicht abfragbar", done.stderr)
        return done.stderr

    def bau(self, key, stamp):
        build = self.data / A / f"bau-{key}"
        build.mkdir()
        os.utime(build, (stamp, stamp))

    def halter(self, run_id):
        self.runs.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            ["python3", "-c", HALTER, str(self.runs / f".{run_id}.lock")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
        self.addCleanup(self.ende, proc)
        self.assertEqual(proc.stdout.readline(), "bereit\n")

    def ende(self, proc):
        if proc.poll() is None:
            proc.stdin.close()
        proc.wait()
        for stream in (proc.stdin, proc.stdout):
            if not stream.closed:
                stream.close()

    # AC1
    def test_haltender_lauf_ist_bereit(self):
        done = self.bereit([lauf("probe-ix1-1")])
        self.assertEqual(self.lines(done, 1),
                         ["probe-ix1-1: hält (stopped), bereit: Prüfung rot"])

    def test_grund_hoechstens_120_zeichen(self):
        done = self.bereit([lauf("probe-ix1-1", reason="x" * 200)])
        self.assertEqual(self.lines(done, 1),
                         ["probe-ix1-1: hält (stopped), bereit: " + "x" * 120])

    # AC2, AC3
    def test_frage_an_den_menschen_und_danach(self):
        self.stand(FRAGE.format(run_id="probe-ix1-1"))
        runs = [lauf("probe-ix1-1")]
        self.assertEqual(self.lines(self.bereit(runs), 0),
                         ["probe-ix1-1: wartet auf den Menschen", "nichts bereit"])
        self.stand(STAND)
        self.assertEqual(self.lines(self.bereit(runs), 1),
                         ["probe-ix1-1: hält (stopped), bereit: Prüfung rot"])

    # AC4
    def test_frage_mit_laengerer_id_trifft_nicht(self):
        self.stand(FRAGE.format(run_id="probe-ix1-12"))
        done = self.bereit([lauf("probe-ix1-1")])
        self.assertEqual(self.lines(done, 1),
                         ["probe-ix1-1: hält (stopped), bereit: Prüfung rot"])

    # AC5
    def test_fertiger_lauf_mit_altem_bau(self):
        now = time.time()
        self.bau("ix1", now - 3600)
        done = self.bereit([lauf("probe-ix1-1", "finished", "finished", last=now)])
        self.assertEqual(self.lines(done, 1), [
            "probe-ix1-1: fertig, Bau bau-ix1 besteht: Ergebnis lesen, bau-entfernen",
        ])

    def test_fertiger_lauf_mit_juengerem_bau(self):
        now = time.time()
        self.bau("ix1", now)
        done = self.bereit([lauf("probe-ix1-1", "finished", "finished",
                                 last=now - 3600)])
        self.assertEqual(self.lines(done, 0), ["nichts bereit"])

    # AC6, AC7, AC12
    def test_ohne_bau_und_laufend_keine_zeile(self):
        done = self.bereit([
            lauf("probe-ix1-1", "finished", "finished"),
            lauf("probe-rx2-3", "running", "running"),
        ])
        self.assertEqual(self.lines(done, 0), ["nichts bereit"])

    # AC12
    def test_ohne_laeufe_nichts_bereit(self):
        self.assertEqual(self.lines(self.bereit(), 0), ["nichts bereit"])

    # AC8
    def test_gehaltene_laufsperre(self):
        self.halter("probe-ix1-1")
        done = self.bereit([lauf("probe-ix1-1"), lauf("probe-rx2-1")])
        self.assertEqual(self.lines(done, 1),
                         ["probe-rx2-1: hält (stopped), bereit: Prüfung rot"])

    # AC9
    def test_andere_auftraege(self):
        done = self.bereit([lauf("andere-ix1-1"), lauf("probe2-ix1-1"),
                            lauf("xprobe-ix1-1"), lauf("probe-x1-1")])
        self.assertEqual(self.lines(done, 0), ["nichts bereit"])

    # AC10
    def test_hoechste_nummer_je_schluessel(self):
        done = self.bereit([
            lauf("probe-ix1-2", "running", "running"),
            lauf("probe-ix1-1"),
            lauf("probe-ix10-1", reason="a"),
            lauf("probe-ix1-10", reason="b"),
            lauf("probe-ix10-0"),
        ])
        self.assertEqual(self.lines(done, 1), [
            "probe-ix1-10: hält (stopped), bereit: b",
            "probe-ix10-1: hält (stopped), bereit: a",
        ])

    # AC11
    def test_unlesbarer_lauf(self):
        bad = {"repo": "ziel", "run_id": "probe-ix1-1", "message": "kaputt"}
        done = self.bereit(unreadable=[bad], code=1)
        self.assertEqual(self.lines(done, 0),
                         ["probe-ix1-1: unlesbar: kaputt", "nichts bereit"])
        done = self.bereit([lauf("probe-ix1-2")], [bad], code=1)
        self.assertEqual(self.lines(done, 1),
                         ["probe-ix1-2: hält (stopped), bereit: Prüfung rot"])

    # AC13
    def test_ohne_startdatei(self):
        self.ki_dev.unlink()
        self.assertIn("ki-dev-Startdatei fehlt", self.halt(self.bereit()))

    # AC14
    def test_ungueltiges_json(self):
        self.assertIn("kein gültiges JSON", self.halt(self.bereit(raw="{kaputt")))
        self.halt(self.bereit(raw="[]"))

    # AC15
    def test_exit_2(self):
        done = self.bereit(code=2, raw="Wurzel der Laufdaten fehlt: /x")
        self.assertIn("Wurzel der Laufdaten fehlt: /x", self.halt(done))

    # AC16
    def test_readme_zeilen(self):
        root = SCRIPT.parent
        for name, text in (("README.md", "wenn sie seine ID enthält"),
                           ("README.en.md", "if it contains its ID")):
            rows = [line for line in (root / name).read_text().splitlines()
                    if line.startswith("| `bereit` |")]
            self.assertEqual(len(rows), 1, name)
            self.assertIn(text, rows[0])

    # AC17
    def test_hilfe(self):
        done = subprocess.run([str(SCRIPT)], env=self.env, text=True,
                              capture_output=True, check=True)
        self.assertIn("./aufgabe bereit A", done.stdout)
        self.assertIn("bereit", done.stdout.split("AUFGABE", 1)[1])
        done = subprocess.run([str(SCRIPT), "bereit", "-h"], env=self.env,
                              text=True, capture_output=True, check=True)
        self.assertIn("bereit [-h] A", done.stdout)

    # verwalter-j2p: Läufe mit last älter als die Grenze nur gezählt

    def test_haltender_alter_lauf_ausgeblendet(self):  # AC1
        done = self.bereit([lauf("probe-ix1-1", last=time.time() - 13 * 3600)])
        self.assertEqual(self.lines(done, 0), ["nichts bereit", ALT])

    def test_alter_lauf_neben_bereitem(self):  # AC1, AC2
        now = time.time()
        done = self.bereit([lauf("probe-ix1-1", last=now - 3600),
                            lauf("probe-rx2-1", last=now - 13 * 3600)])
        self.assertEqual(self.lines(done, 1), [HAELT, ALT])

    def test_haltender_junger_lauf_bereit(self):  # AC2
        done = self.bereit([lauf("probe-ix1-1", last=time.time() - 3600)])
        self.assertEqual(self.lines(done, 1), [HAELT])

    def test_fertiger_alter_lauf_mit_bau(self):  # AC3
        now = time.time()
        self.bau("ix1", now - 14 * 3600)
        done = self.bereit([lauf("probe-ix1-1", "finished", "finished",
                                 last=now - 13 * 3600)])
        self.assertEqual(self.lines(done, 0), ["nichts bereit", ALT])

    def test_fertiger_alter_lauf_ohne_bau_nicht_gezaehlt(self):
        done = self.bereit([lauf("probe-ix1-1", "finished", "finished",
                                 last=time.time() - 13 * 3600)])
        self.assertEqual(self.lines(done, 0), ["nichts bereit"])

    def test_wartender_alter_lauf_ausgeblendet(self):
        self.stand(FRAGE.format(run_id="probe-ix1-1"))
        done = self.bereit([lauf("probe-ix1-1", last=time.time() - 13 * 3600)])
        self.assertEqual(self.lines(done, 0), ["nichts bereit", ALT])

    def test_variable_verschiebt_grenze(self):  # AC4
        runs = [lauf("probe-ix1-1", last=time.time() - 13 * 3600)]
        done = self.bereit(runs, KI_DEV_VERWALTER_BEREIT_STUNDEN="24")
        self.assertEqual(self.lines(done, 1), [HAELT])
        done = self.bereit(runs, KI_DEV_VERWALTER_BEREIT_STUNDEN="1")
        self.assertEqual(self.lines(done, 0), [
            "nichts bereit", "1 ältere Läufe ausgeblendet (last älter als 1 h)"])

    def test_ohne_lesbares_last(self):  # AC5
        for last in (None, "kaputt", 5):
            entry = lauf("probe-ix1-1")
            if last is None:
                del entry["last"]
            else:
                entry["last"] = last
            with self.subTest(last=last):
                done = self.bereit([entry])
                self.assertEqual(self.lines(done, 1), [HAELT])
        bad = {"repo": "ziel", "run_id": "probe-ix1-1", "message": "kaputt"}
        done = self.bereit(unreadable=[bad], code=1)
        self.assertEqual(self.lines(done, 0),
                         ["probe-ix1-1: unlesbar: kaputt", "nichts bereit"])

    def test_unlesbarer_alter_lauf_ausgeblendet(self):
        bad = {"repo": "ziel", "run_id": "probe-ix1-1", "message": "kaputt",
               "last": iso(time.time() - 13 * 3600)}
        done = self.bereit(unreadable=[bad], code=1)
        self.assertEqual(self.lines(done, 0), ["nichts bereit", ALT])

    def test_ungueltige_variable(self):  # AC6
        for value in ("0", "-3", "zwölf", "1.5", ""):
            with self.subTest(value=value):
                done = self.bereit([lauf("probe-ix1-1")],
                                   KI_DEV_VERWALTER_BEREIT_STUNDEN=value)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("HALT: KI_DEV_VERWALTER_BEREIT_STUNDEN", done.stderr)
                self.assertIn("KI_DEV_VERWALTER_BEREIT_STUNDEN", done.stderr)
                self.assertEqual(done.stdout, "")

    def test_readme_grenze(self):  # AC7
        root = SCRIPT.parent
        for name in ("README.md", "README.en.md"):
            rows = [line for line in (root / name).read_text().splitlines()
                    if line.startswith("| `bereit` |")]
            self.assertEqual(len(rows), 1, name)
            self.assertIn("12 ", rows[0])
            self.assertIn("KI_DEV_VERWALTER_BEREIT_STUNDEN", rows[0])


if __name__ == "__main__":
    unittest.main()
