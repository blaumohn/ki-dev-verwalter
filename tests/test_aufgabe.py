"""Tests für ./aufgabe ohne ki-dev und ohne Netz: echtes git, bd als Attrappe.

Aufruf: python3 -m unittest discover tests
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "aufgabe"
# Erwartete Modellnamen aus der einzigen Quelle (uvy); abweichende erfunden
MODELLE = tomllib.loads((SCRIPT.parent / "modelle.toml").read_text())
OPUS, FABLE, AUFWAND = MODELLE["opus"], MODELLE["fable"], MODELLE["aufwand"]
FREMD = "erfundenes-modell-fremd"
ALT = "erfundenes-opus-alt"
BD = """#!/bin/sh
case "$*" in
  *"config show"*)
    [ -n "$BD_KAPUTT" ] && { echo 'kein JSON'; exit 0; }
    [ -n "$BD_OHNE_GRENZEN" ] && { echo '[]'; exit 0; }
    printf '['
    for f in description design acceptance_criteria notes; do
      printf '{"key": "lint.max-chars.%s", "value": "1", "source": "config.yaml"},' "$f"
    done
    if [ -z "$BD_OHNE_SCHALTER" ]; then
      printf '{"key": "validation.max-chars", "value": "%s", "source": "%s"},' \
        "${BD_SCHALTER_WERT:-error}" "${BD_SCHALTER_QUELLE:-config.yaml}"
    fi
    echo '{"key": "issue_prefix", "value": "x", "source": "config.yaml"}]' ;;
  *lint*) echo '{"results": []}' ;;
  *" show "*)
    [ -n "$BD_SHOW_KAPUTT" ] && { echo "bd-Attrappe: show gescheitert" >&2; exit 1; }
    if [ -n "$BD_SHOW" ]; then printf '%s\\n' "$BD_SHOW"
    else echo '[{"id": "bd-1", "metadata": {}}]'; fi ;;
  create*) pwd -P > "$HOME/bd-pwd"; printf '%s\\0' "$@" > "$HOME/bd-create"
    echo '{"id": "x-1"}' ;;
  *) echo "bd-Attrappe: $*" >&2; exit 1 ;;
esac
"""
# python neben der aufgelösten ki-dev-Startdatei: Spur, SC_JSON, SC_EXIT.
# Mit -I -c läuft der Code im echten Python gegen die site-packages der
# Attrappe (ohne -I, sonst gilt PYTHONPATH nicht); Spur in kf-aufruf (ik8).
PYTHON = """#!/bin/sh
if [ "$1" = -I ] && [ "$2" = -c ]; then
  shift
  printf '%s\\0' "$@" > "$HOME/kf-aufruf"
  PYTHONPATH="$(dirname "$0")/../lib/python3.12/site-packages" exec "@PY@" "$@"
fi
{ pwd -P; echo "$*"; } > "$HOME/sc-aufruf"
[ -n "$SC_JSON" ] || echo "Traceback (most recent call last): Absturz" >&2
printf '%s\\n' "$SC_JSON"
exit "${SC_EXIT:-0}"
"""
# ki-dev-Attrappe: build-status meldet „kein Bau“ mit Code 0, sonst Code 99
KI_DEV = """#!/bin/sh
[ "$1" = build-status ] && { echo "kein Bau"; exit 0; }
exit 99
"""
# claude-Attrappe: Argumente durch Nullzeichen getrennt, dazu der Aufwand
CLAUDE = """#!/bin/sh
printf '%s\\0' "$@" > "$HOME/claude-aufruf"
printf '%s' "$CLAUDE_CODE_EFFORT_LEVEL" > "$HOME/claude-aufwand"
printf '%s' "$ANTHROPIC_MODEL" > "$HOME/claude-modell-env"
exit 0
"""
# Ersatz für ki_dev.review_decision: merkt sich den Text, gibt KF_JSON zurück
# oder wirft mit KF_FEHLER ReviewContractError wie ki-dev bei Lücken
REVIEW_DECISION = """import json, os


class ReviewContractError(ValueError):
    pass


def criteria_form_problems(text, markers):
    with open(os.path.join(os.environ["HOME"], "kf-text"), "w",
              encoding="utf-8") as f:
        f.write(text)
    if os.environ.get("KF_FEHLER"):
        raise ReviewContractError(os.environ["KF_FEHLER"])
    return tuple(json.loads(os.environ.get("KF_JSON", "[]")))
"""
MARKEN = 'name = "implement"\ncriteria_markers = ["error"]\n'
LUECKE_ERROR = ('acceptance_criteria: kein Kriterium mit [error]; ohne solchen '
                'Fall ausdrücklich: "[error] entfällt: Grund"')
LUECKE_NUMMER = ('acceptance_criteria: nicht nummeriert; je Kriterium eine '
                 'Zeile "1. ...", auch bei nur einem')
TABLE = "[tool.ki-dev.source_citations]\nfiles = []\n"
LEER = '{"findings": [], "inventory": {"invalid": []}, "beads_read": true}'
TIERS = 'model_tiers = ["klein", "mittel", "groß"]\n'
BEFUND = ('{"findings": [{"place": "x-7 design", "rule": "ref-form", '
          '"match": "aufgabe#L9999", "use": "Zeile prüfen"}], '
          '"inventory": {"invalid": []}, "beads_read": true}')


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
            # Ersatzwert für den freien Platz: unabhängig von der Testmaschine
            "KI_DEV_VERWALTER_FREI": str(10**15),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        self.repo.mkdir()
        self.git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "datei.txt").write_text("x\n")
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-q", "-m", "Anfang")

    def ki_dev(self, materialize=None, implement=None):
        """~/.local/bin/ki-dev als Symlink auf venv/bin/ki-dev, python daneben;
        mit MATERIALIZE (Text) auch site-packages/ki_dev/flow/materialize.toml,
        mit IMPLEMENT ebenso implement.toml und ki_dev/review_decision.py."""
        venv = self.tmp / "ki-dev-inst/current/venv/bin"
        venv.mkdir(parents=True)
        package = venv.parent / "lib/python3.12/site-packages/ki_dev"
        (package / "flow").mkdir(parents=True)
        (package / "__init__.py").write_text("")
        (package / "review_decision.py").write_text(REVIEW_DECISION)
        for name, text in (("materialize", materialize), ("implement", implement)):
            if text is not None:
                (package / f"flow/{name}.toml").write_text(text)
        (venv / "ki-dev").write_text(KI_DEV)
        (venv / "python").write_text(PYTHON.replace("@PY@", sys.executable))
        for name in ("ki-dev", "python"):
            (venv / name).chmod(0o755)
        (self.tmp / ".local/bin").mkdir(parents=True)
        (self.tmp / ".local/bin/ki-dev").symlink_to(venv / "ki-dev")
        return venv / "python"

    def aufruf(self):
        file = self.tmp / "sc-aufruf"
        return file.read_text().splitlines() if file.exists() else None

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

    def test_schalter_nicht_gesetzt(self):
        out = self.create(BD_SCHALTER_WERT="none", BD_SCHALTER_QUELLE="default")
        lines = out.splitlines()
        head = lines.index(next(x for x in lines if "Fehlt im Ziel-Repo" in x))
        self.assertTrue(any("validation.max-chars steht nicht auf error" in x
                            for x in lines[head + 1:]), out)
        err = self.halt("einrichtung-pruefen", "probe", self.repo,
                        BD_SCHALTER_WERT="none", BD_SCHALTER_QUELLE="default")
        self.assertIn(f"{self.repo}/.beads/config.yaml: "
                      "validation.max-chars steht nicht auf error", err)
        self.assertIn("erst den Menschen fragen", err)

    def test_schalter_falscher_wert(self):
        self.create()
        err = self.halt("einrichtung-pruefen", "probe", self.repo,
                        BD_SCHALTER_WERT="warn")
        self.assertIn("bd config set validation.max-chars error", err)
        self.assertNotIn("warn", err)

    def test_schalter_unbekannt(self):
        self.create()
        err = self.halt("einrichtung-pruefen", "probe", self.repo,
                        BD_OHNE_SCHALTER="1")
        self.assertIn("validation.max-chars unbekannt: bd zu alt", err)
        self.assertIn("bd aktualisieren", err)

    def test_schalter_von_umgebung_ueberdeckt(self):
        self.create()
        err = self.halt("einrichtung-pruefen", "probe", self.repo,
                        BD_SCHALTER_QUELLE="env: BD_VALIDATION_MAX_CHARS")
        self.assertIn("Umgebungsvariable BD_VALIDATION_MAX_CHARS überdeckt", err)
        self.assertNotIn("env:", err)
        self.assertIn("Abhilfe: BD_VALIDATION_MAX_CHARS entfernen", err)
        self.assertLess(err.index("BD_VALIDATION_MAX_CHARS entfernen"),
                        err.index("bd config set validation.max-chars error"))

    def test_config_show_kein_json(self):
        self.create()
        err = self.halt("einrichtung-pruefen", "probe", self.repo, BD_KAPUTT="1")
        self.assertIn(f"{self.repo}: bd config show --json nicht lesbar", err)
        self.assertNotIn("Traceback", err)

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

    def test_einlesen_nennt_karten_direkt_nach_regeln(self):
        self.create()
        out = self.ok("einlesen", "probe")
        heads = ["##### regeln.md", "##### karten", "##### auftraege.md"]
        for head in heads:
            self.assertIn(head + "\n", out)
        places = [out.index(head + "\n") for head in heads]
        self.assertEqual(places, sorted(set(places)), places)
        block = out[places[1]:places[2]]
        self.assertIn("karten/ki-dev-fuehrt.md: ./aufgabe profil-anlegen\n", block)
        self.assertIn(
            "karten/lauf-schleife.md: ./aufgabe lauf-starten, lauf-status\n", block)
        self.assertNotIn("## ki-dev führt\n", out)
        self.assertNotIn("## Lauf-Schleife\n", out)

    def test_profil_anlegen_zeigt_karte(self):
        self.create()
        out = self.ok("profil-anlegen", "probe", "probe-ix1-1", "bd-1",
                      "ki-dev-ziel-probe")
        lines = out.splitlines()
        self.assertEqual(lines[0], str(self.data / "probe/profil-ix1.toml"))
        self.assertIn("##### karten/ki-dev-fuehrt.md\n", out)
        self.assertIn("## ki-dev führt", out)
        self.assertNotIn("## Lauf-Schleife", out)
        self.assertNotIn("karten/lauf-schleife.md", out)
        offen = [i for i, line in enumerate(lines) if line.startswith("noch offen:")]
        head = lines.index("##### karten/ki-dev-fuehrt.md")
        self.assertTrue(all(i < head for i in offen), out)
        # hält es, folgt keine Karte
        done = self.run_task("profil-anlegen", "probe", "probe-ix1-1", "bd-1",
                             "ki-dev-ziel-probe")
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("#####", done.stdout + done.stderr)

    def test_lauf_starten_trocken_zeigt_karte(self):
        self.create()
        lauf = "probe-ix1-1"
        self.ok("profil-anlegen", "probe", lauf, "bd-1", "ki-dev-ziel-probe")
        bin_dir = self.tmp / ".local/bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "ki-dev").write_text(
            "#!/bin/sh\n[ \"$1\" = build-status ] && echo 'kein Bau'\nexit 0\n")
        (bin_dir / "ki-dev").chmod(0o755)
        done = self.run_task("lauf-starten", "--trocken", "probe", lauf, "bd-1")
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("nicht gesichert", done.stderr)
        self.assertNotIn("#####", done.stdout + done.stderr)
        self.ok("stand-sichern", "probe", "Vor Start")
        self.ok("bau-anlegen", "probe", lauf)
        out = self.ok("lauf-starten", "--trocken", "probe", lauf, "bd-1")
        lines = out.splitlines()
        start = next(i for i, line in enumerate(lines) if "start --profile" in line)
        rest = [line for line in lines[start + 1:] if line]
        self.assertEqual(rest[0], "##### karten/lauf-schleife.md", out)
        self.assertIn("## Lauf-Schleife", out)
        self.assertNotIn("## ki-dev führt", out)
        # echter Start mit der Attrappe (Exit 0): Karte vor dem Ende
        out = self.ok("lauf-starten", "probe", lauf, "bd-1")
        card = (SCRIPT.parent / "karten/lauf-schleife.md").read_text()
        self.assertTrue(
            out.endswith("\n##### karten/lauf-schleife.md\n" + card + "\n"),
            out[-200:])
        self.assertNotIn("## ki-dev führt", out)
        self.assertTrue((self.data / f"probe/daten/{lauf}.out").is_file())

    def kopie_mit_karte(self, size):
        """Kopie von Skript und Regeln; karten/lauf-schleife.md genau SIZE Zeichen."""
        copy = self.tmp / "kopie"
        if copy.exists():
            shutil.rmtree(copy)
        copy.mkdir()
        root = SCRIPT.parent
        for name in ("aufgabe", "modelle.toml", "regeln.md", "laeufe.md",
                     "handgriffe.md"):
            shutil.copy2(root / name, copy / name)
        shutil.copytree(root / "karten", copy / "karten")
        card = copy / "karten/lauf-schleife.md"
        text = card.read_text()
        self.assertLess(len(text), size)
        card.write_text(text + "x" * (size - len(text)))
        self.assertEqual(len(card.read_text()), size)
        return copy

    def kopie_lauf(self, copy, *argv):
        return subprocess.run([str(copy / "aufgabe"), *argv], env=self.env,
                              text=True, capture_output=True)

    def aendere_probe(self, mark):
        """Etwas unter probe/ ändern, damit stand-sichern zu committen hat."""
        stand = self.data / "probe/stand.md"
        stand.write_text(stand.read_text() + f"\n{mark}\n")

    def karten_warnungen(self, out):
        return [line for line in out.splitlines() if line.startswith("WARNUNG:")
                and "karten/lauf-schleife.md" in line]

    def test_karte_ab_85_prozent_warnt(self):
        self.create()
        copy = self.kopie_mit_karte(1275)
        self.aendere_probe("Warnung 85")
        before = self.git(self.data, "rev-parse", "HEAD")
        done = self.kopie_lauf(copy, "stand-sichern", "probe", "Vor Start")
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        found = self.karten_warnungen(done.stdout)
        self.assertEqual(len(found), 1, done.stdout)
        self.assertIn("karten/lauf-schleife.md: 1275 von 1500 Zeichen (85 %)",
                      found[0])
        self.assertIn("schneiden statt kürzen (bd:p6b)", found[0])
        self.assertNotEqual(self.git(self.data, "rev-parse", "HEAD"), before)
        last = done.stdout.strip().splitlines()[-1]
        self.assertIn("Vor Start", last)
        done = self.kopie_lauf(copy, "einlesen", "probe")
        self.assertEqual(done.returncode, 0, done.stderr)
        found = self.karten_warnungen(done.stdout)
        self.assertEqual(len(found), 1, done.stdout)
        self.assertIn("1275 von 1500 Zeichen (85 %)", found[0])
        self.assertIn("schneiden statt kürzen (bd:p6b)", found[0])
        self.assertLess(done.stdout.index(found[0]), done.stdout.index("#####"))

    def test_karte_unter_85_prozent_warnt_nicht(self):
        self.create()
        copy = self.kopie_mit_karte(1274)
        self.aendere_probe("Warnung 84")
        before = self.git(self.data, "rev-parse", "HEAD")
        done = self.kopie_lauf(copy, "stand-sichern", "probe", "Vor Start")
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        self.assertEqual(self.karten_warnungen(done.stdout), [], done.stdout)
        self.assertNotEqual(self.git(self.data, "rev-parse", "HEAD"), before)
        done = self.kopie_lauf(copy, "einlesen", "probe")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.karten_warnungen(done.stdout), [], done.stdout)

    def test_einlesen_warnt_ueber_100_prozent_ohne_halt(self):
        self.create()
        copy = self.kopie_mit_karte(1600)
        done = self.kopie_lauf(copy, "einlesen", "probe")
        self.assertEqual(done.returncode, 0, done.stderr)
        found = self.karten_warnungen(done.stdout)
        self.assertEqual(len(found), 1, done.stdout)
        self.assertIn("1600 von 1500 Zeichen (106 %)", found[0])
        self.assertLess(done.stdout.index(found[0]), done.stdout.index("#####"))

    def test_stand_sichern_haelt_bei_zu_langer_karte(self):
        self.create()
        copy = self.tmp / "kopie"
        copy.mkdir()
        root = SCRIPT.parent
        for name in ("aufgabe", "modelle.toml", "regeln.md", "laeufe.md",
                     "handgriffe.md"):
            shutil.copy2(root / name, copy / name)
        shutil.copytree(root / "karten", copy / "karten")
        card = copy / "karten/lauf-schleife.md"
        card.write_text(card.read_text() + "x" * 1500)
        size = len(card.read_text())
        before = self.git(self.data, "rev-parse", "HEAD")
        done = subprocess.run([str(copy / "aufgabe"), "stand-sichern", "probe",
                               "Vor Start"], env=self.env, text=True,
                              capture_output=True)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn(f"karten/lauf-schleife.md: {size} von 1500 Zeichen",
                      done.stderr)
        self.assertEqual(self.git(self.data, "rev-parse", "HEAD"), before)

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
        bin_dir = self.tmp / ".local/bin"  # ohne ki-dev hält der Start (pe4)
        bin_dir.mkdir(parents=True)
        (bin_dir / "ki-dev").write_text(
            "#!/bin/sh\n[ \"$1\" = build-status ] && echo 'kein Bau'\nexit 0\n")
        (bin_dir / "ki-dev").chmod(0o755)
        out = self.ok("lauf-starten", "--trocken", "probe", lauf, "bd-1")
        self.assertIn(f"-f implement start --profile {profile} --run-id {lauf} bd-1",
                      out)
        self.ok("bau-entfernen", "probe", lauf)
        self.assertFalse(build.exists())

    def bau_mit_arbeit(self):
        """Bau bau-ix1 mit zwei Commits, die main fehlen (41r)."""
        self.create()
        self.ok("profil-anlegen", "probe", "probe-ix1-1", "bd-1",
                "ki-dev-ziel-probe")
        self.ok("stand-sichern", "probe", "Vor Start")
        self.ok("bau-anlegen", "probe", "probe-ix1-1")
        build = self.data / "probe/bau-ix1"
        for name in ("eins", "zwei"):
            (build / f"{name}.txt").write_text(f"{name}\n")
            self.git(build, "add", f"{name}.txt")
            self.git(build, "commit", "-q", "-m", name)
        open_ = self.git(self.repo, "cherry", "ki-dev-ziel-probe", "bau-ix1")
        shas = [line[2:] for line in open_.splitlines()]
        self.assertEqual(len(shas), 2)
        return build, shas

    def patch(self, path, revs):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.git(self.repo, "format-patch", "--stdout", *revs))
        return path

    def assert_bau_bleibt(self, build):
        self.assertTrue(build.is_dir())
        self.assertIn("bau-ix1", self.git(self.repo, "branch", "--list", "bau-ix1"))

    def test_bau_entfernen_verworfen_vollstaendig(self):
        build, shas = self.bau_mit_arbeit()
        patch = self.patch(self.data / "probe/daten/alt.patch",
                           ["ki-dev-ziel-probe..bau-ix1"])
        out = self.ok("bau-entfernen", "probe", "probe-ix1-1",
                      "--verworfen", str(patch))
        self.assertIn(f"verworfene Arbeit in {patch}", out)
        self.assertFalse(build.exists())
        self.assertEqual(self.git(self.repo, "branch", "--list", "bau-ix1"), "")
        self.assertTrue(patch.is_file())

    def test_bau_entfernen_ohne_verworfen_haelt(self):
        build, shas = self.bau_mit_arbeit()
        err = self.halt("bau-entfernen", "probe", "probe-ix1-1")
        self.assertIn("bau-ix1 hat Arbeit, die ki-dev-ziel-probe fehlt", err)
        for sha in shas:
            self.assertIn(f"+ {sha}", err)
        self.assert_bau_bleibt(build)

    def test_bau_entfernen_verworfen_unvollstaendig(self):
        build, shas = self.bau_mit_arbeit()
        first = next(s for s in shas
                     if self.git(self.repo, "log", "-1", "--format=%s", s) == "eins\n")
        second = next(s for s in shas if s != first)
        patch = self.patch(self.data / "probe/daten/teil.patch", ["-1", first])
        err = self.halt("bau-entfernen", "probe", "probe-ix1-1",
                        "--verworfen", str(patch))
        self.assertIn(f"{second} fehlt in {patch}", err)
        self.assertNotIn(f"{first} fehlt", err)
        self.assert_bau_bleibt(build)

    def test_bau_entfernen_verworfen_ausserhalb(self):
        build, shas = self.bau_mit_arbeit()
        patch = self.patch(self.tmp / "draussen/alt.patch",
                           ["ki-dev-ziel-probe..bau-ix1"])
        err = self.halt("bau-entfernen", "probe", "probe-ix1-1",
                        "--verworfen", str(patch))
        self.assertIn(str(patch), err)
        self.assertIn("nicht unter dem Auftragsordner", err)
        self.assert_bau_bleibt(build)

    def test_bau_entfernen_verworfen_unter_dem_bau(self):
        build, shas = self.bau_mit_arbeit()
        patch = self.patch(build / ".ki-dev/x.patch", ["ki-dev-ziel-probe..bau-ix1"])
        self.assertEqual(self.git(build, "status", "--short"), "")
        err = self.halt("bau-entfernen", "probe", "probe-ix1-1",
                        "--verworfen", str(patch))
        self.assertIn(f"{patch} liegt unter dem Bau", err)
        self.assert_bau_bleibt(build)
        self.assertTrue(patch.is_file())

    def test_bau_entfernen_verworfen_fehlt(self):
        build, shas = self.bau_mit_arbeit()
        patch = self.data / "probe/daten/fehlt.patch"
        err = self.halt("bau-entfernen", "probe", "probe-ix1-1",
                        "--verworfen", str(patch))
        self.assertIn(f"{patch} fehlt", err)
        self.assert_bau_bleibt(build)

    def test_bau_entfernen_verworfen_nicht_leer(self):
        build, shas = self.bau_mit_arbeit()
        patch = self.patch(self.data / "probe/daten/alt.patch",
                           ["ki-dev-ziel-probe..bau-ix1"])
        (build / "neu.txt").write_text("neu\n")
        err = self.halt("bau-entfernen", "probe", "probe-ix1-1",
                        "--verworfen", str(patch))
        self.assertIn(f"{build} ist nicht leer", err)
        self.assert_bau_bleibt(build)

    def test_vorgang_pruefen_ohne_tabelle(self):
        self.ki_dev()
        for content in (None, "[tool.anderes]\nx = 1\n"):
            if content:
                (self.repo / "pyproject.toml").write_text(content)
            done = self.run_task("vorgang-pruefen", self.repo, "bd-1")
            self.assertEqual(done.returncode, 0, done.stderr)
            lines = done.stderr.splitlines()
            self.assertEqual(len(lines), 1, done.stderr)
            self.assertIn("ohne tool.ki-dev.source_citations", lines[0])
            self.assertIsNone(self.aufruf())

    def test_vorgang_pruefen_mit_tabelle(self):
        python = self.ki_dev()
        (self.repo / "pyproject.toml").write_text(TABLE)
        self.ok("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER)
        where, args = self.aufruf()
        self.assertEqual(Path(where), self.repo)
        self.assertEqual(args, "-I -m ki_dev.source_citations --json")
        self.assertTrue(python.is_file())

    def test_vorgang_pruefen_befund(self):
        self.ki_dev()
        (self.repo / "pyproject.toml").write_text(TABLE)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=BEFUND,
                        SC_EXIT="1")
        self.assertIn("x-7 design", err)
        self.assertIn("aufgabe#L9999", err)

    def test_vorgang_pruefen_ungueltige_verweise(self):
        self.ki_dev()
        (self.repo / "pyproject.toml").write_text(TABLE)
        data = ('{"findings": [], "inventory": {"invalid": ["fehlt.md#L3"]}, '
                '"beads_read": true}')
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=data,
                        SC_EXIT="1")
        self.assertIn("ungültige Verweise", err)
        self.assertIn("fehlt.md#L3", err)

    def test_vorgang_pruefen_ohne_json(self):
        self.ki_dev()
        (self.repo / "pyproject.toml").write_text(TABLE)
        for code in ("1", "0", "2"):
            err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON="",
                            SC_EXIT=code)
            self.assertIn("gescheitert", err)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON="kein json")
        self.assertIn("gescheitert", err)

    def test_vorgang_pruefen_bd_nicht_lesbar(self):
        self.ki_dev()
        (self.repo / "pyproject.toml").write_text(TABLE)
        data = LEER.replace('"beads_read": true', '"beads_read": false')
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=data,
                        SC_EXIT="0")
        self.assertIn("bd nicht lesbar", err)

    def test_vorgang_pruefen_ohne_interpreter(self):
        python = self.ki_dev()
        python.unlink()
        (self.repo / "pyproject.toml").write_text(TABLE)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER)
        self.assertIn(str(python), err)

    def test_vorgang_pruefen_ohne_startdatei(self):
        (self.repo / "pyproject.toml").write_text(TABLE)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER)
        self.assertIn(str(self.tmp / ".local/bin/ki-dev"), err)

    def test_vorgang_pruefen_kaputtes_toml(self):
        self.ki_dev()
        (self.repo / "pyproject.toml").write_text("[tool.ki-dev\n")
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER)
        self.assertIn("kein gültiges TOML", err)
        self.assertIsNone(self.aufruf())

    def stufe(self, tier):
        return json.dumps([{"id": "bd-1", "metadata": {"handoff": {
            "model_tier": tier, "source_refs": ["aufgabe"]}}}], ensure_ascii=False)

    def test_vorgang_pruefen_stufe_unzulaessig(self):
        self.ki_dev(TIERS)
        (self.repo / "pyproject.toml").write_text(TABLE)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER,
                        BD_SHOW=self.stufe("gross"))
        self.assertIn("metadata.handoff.model_tier gross: erlaubt klein, mittel, "
                      "groß (Ablauf materialize)",
                      [line.removeprefix("HALT:").strip() for line in err.splitlines()])
        self.assertNotIn("ungeprüft", err)

    def test_vorgang_pruefen_stufe_kein_text(self):
        self.ki_dev(TIERS)
        for tier, shown in ((3, "3"), (None, "null")):
            err = self.halt("vorgang-pruefen", self.repo, "bd-1",
                            BD_SHOW=self.stufe(tier))
            self.assertIn(f"metadata.handoff.model_tier {shown}: erlaubt", err)

    def test_vorgang_pruefen_stufe_erlaubt(self):
        self.ki_dev(TIERS)
        (self.repo / "pyproject.toml").write_text(TABLE)
        done = self.run_task("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER,
                             BD_SHOW=self.stufe("groß"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("model_tier", done.stderr + done.stdout)

    def test_vorgang_pruefen_stufe_fehlt(self):
        self.ki_dev()  # ohne materialize.toml
        (self.repo / "pyproject.toml").write_text(TABLE)
        for show in (None, '[{"id": "bd-1"}]',
                     '[{"id": "bd-1", "metadata": {"handoff": {}}}]'):
            env = {"BD_SHOW": show} if show else {}
            done = self.run_task("vorgang-pruefen", self.repo, "bd-1",
                                 SC_JSON=LEER, **env)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn("model_tier", done.stderr + done.stdout)
            self.assertEqual(done.stderr, "")

    def test_vorgang_pruefen_stufe_ohne_ablauf(self):
        self.ki_dev()  # ohne materialize.toml
        (self.repo / "pyproject.toml").write_text(TABLE)
        done = self.run_task("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER,
                             BD_SHOW=self.stufe("gross"))
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stderr.splitlines()
        self.assertEqual(len(lines), 1, done.stderr)
        self.assertIn("Hinweis: model_tier ungeprüft", lines[0])
        self.assertIn("Ablauf materialize nicht gefunden", lines[0])
        self.assertNotIn("HALT", done.stderr)

    def test_vorgang_pruefen_stufe_ohne_startdatei(self):
        done = self.run_task("vorgang-pruefen", self.repo, "bd-1",
                             BD_SHOW=self.stufe("gross"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Hinweis: model_tier ungeprüft", done.stderr)
        self.assertIn(str(self.tmp / ".local/bin/ki-dev"), done.stderr)

    def test_vorgang_pruefen_stufe_ablauf_unbrauchbar(self):
        for text in ("model_tiers = [\n", "[flow]\nname = 'materialize'\n",
                     "model_tiers = []\n", "model_tiers = [1, 2]\n"):
            with self.subTest(text=text):
                shutil.rmtree(self.tmp / "ki-dev-inst", ignore_errors=True)
                shutil.rmtree(self.tmp / ".local", ignore_errors=True)
                self.ki_dev(text)
                (self.repo / "pyproject.toml").write_text(TABLE)
                done = self.run_task("vorgang-pruefen", self.repo, "bd-1",
                                     SC_JSON=LEER, BD_SHOW=self.stufe("gross"))
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("Hinweis: model_tier ungeprüft", done.stderr)
                self.assertIn("materialize.toml", done.stderr)
                self.assertNotIn("HALT", done.stderr)

    def test_vorgang_pruefen_stufe_in_tabelle(self):
        self.ki_dev('[flow]\nname = "materialize"\n[flow.handoff]\n'
                    'model_tiers = ["klein", "mittel", "groß"]\n')
        err = self.halt("vorgang-pruefen", self.repo, "bd-1",
                        BD_SHOW=self.stufe("gross"))
        self.assertIn("erlaubt klein, mittel, groß (Ablauf materialize)", err)

    def test_vorgang_pruefen_bd_show_scheitert(self):
        self.ki_dev(TIERS)
        (self.repo / "pyproject.toml").write_text(TABLE)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER,
                        BD_SHOW_KAPUTT="1")
        self.assertIn("bd --readonly show bd-1 --json", err)
        for show in ("kein json", "{}", "[]", "[1]"):
            err = self.halt("vorgang-pruefen", self.repo, "bd-1", SC_JSON=LEER,
                            BD_SHOW=show)
            self.assertIn("bd show bd-1 --json", err)

    def test_vorgang_pruefen_stufe_ohne_tabelle(self):
        self.ki_dev(TIERS)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1",
                        BD_SHOW=self.stufe("gross"))
        self.assertIn("ohne tool.ki-dev.source_citations", err)
        self.assertIn("metadata.handoff.model_tier gross: erlaubt klein, mittel, "
                      "groß (Ablauf materialize)", err)
        self.assertIsNone(self.aufruf())

    def kriterien(self, text):
        return json.dumps([{"id": "bd-1", "metadata": {},
                            "acceptance_criteria": text}], ensure_ascii=False)

    def kf_aufruf(self):
        file = self.tmp / "kf-aufruf"
        return file.read_text().split("\0")[:-1] if file.exists() else None

    def halt_zeilen(self, err):
        return [line.removeprefix("HALT:").strip() for line in err.splitlines()]

    def test_vorgang_pruefen_kriterien_ohne_error(self):
        self.ki_dev(implement=MARKEN)
        text = "1. Erstes\n2. Zweites"
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", "implement",
                        BD_SHOW=self.kriterien(text),
                        KF_JSON=json.dumps([LUECKE_ERROR]))
        self.assertIn(LUECKE_ERROR + " (Ablauf implement)", self.halt_zeilen(err))
        self.assertNotIn("Kriterienform ungeprüft", err)
        args = self.kf_aufruf()
        self.assertEqual(args[0], "-c")
        self.assertIn("from ki_dev.review_decision import ReviewContractError, "
                      "criteria_form_problems", args[1])
        self.assertEqual(args[2:], ["error"])
        self.assertEqual((self.tmp / "kf-text").read_text(), text)

    def test_vorgang_pruefen_kriterien_mit_error(self):
        self.ki_dev(implement=MARKEN)
        for text in ("1. Erstes\n2. [error] entfällt: Grund",
                     "1. Erstes\n2. [error] Fehlerfall gemeldet"):
            with self.subTest(text=text):
                done = self.run_task("vorgang-pruefen", self.repo, "bd-1",
                                     "implement", BD_SHOW=self.kriterien(text),
                                     KF_JSON="[]")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("acceptance_criteria", done.stderr + done.stdout)
                self.assertNotIn("Kriterienform", done.stderr)
                self.assertEqual((self.tmp / "kf-text").read_text(), text)

    def test_vorgang_pruefen_kriterien_nicht_nummeriert(self):
        self.ki_dev(implement=MARKEN)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", "implement",
                        BD_SHOW=self.kriterien("[error] ohne Nummer"),
                        KF_JSON=json.dumps([LUECKE_NUMMER]))
        self.assertIn(LUECKE_NUMMER + " (Ablauf implement)", self.halt_zeilen(err))

    def test_vorgang_pruefen_kriterien_nummerierung_luecke(self):
        """ReviewContractError der Runtime ist eine Lücke wie in ki-dev."""
        self.ki_dev(implement=MARKEN)
        luecke = ("acceptance_criteria: Nummerierung muss fortlaufend bei 1 "
                  "beginnen")
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", "implement",
                        BD_SHOW=self.kriterien("1. a\n3. [error] b"),
                        KF_FEHLER=luecke)
        self.assertIn(luecke + " (Ablauf implement)", self.halt_zeilen(err))
        self.assertNotIn("Kriterienform ungeprüft", err)

    def test_vorgang_pruefen_ohne_ablauf_keine_kriterienpruefung(self):
        self.ki_dev(implement=MARKEN)
        done = self.run_task("vorgang-pruefen", self.repo, "bd-1",
                             BD_SHOW=self.kriterien("ohne Nummer"),
                             KF_JSON=json.dumps([LUECKE_NUMMER]))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(self.kf_aufruf())
        self.assertNotIn("Kriterienform", done.stderr)

    def test_vorgang_pruefen_ablauf_ohne_marken(self):
        for implement in (None, 'name = "implement"\ncriteria_markers = []\n'):
            with self.subTest(implement=implement):
                shutil.rmtree(self.tmp / "ki-dev-inst", ignore_errors=True)
                shutil.rmtree(self.tmp / ".local", ignore_errors=True)
                self.ki_dev(materialize=TIERS, implement=implement)
                flow = "materialize" if implement is None else "implement"
                done = self.run_task("vorgang-pruefen", self.repo, "bd-1", flow,
                                     BD_SHOW=self.kriterien("ohne Nummer"),
                                     KF_JSON=json.dumps([LUECKE_NUMMER]))
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIsNone(self.kf_aufruf())
                self.assertNotIn("Kriterienform", done.stderr)

    def test_vorgang_pruefen_kriterien_runtime_nicht_aufrufbar(self):
        """[error] Interpreter, Funktion oder Startdatei fehlt: nur ein Hinweis."""
        def nur_hinweis(done, *parts):
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn("HALT", done.stderr)
            lines = [line for line in done.stderr.splitlines()
                     if "Kriterienform" in line]
            self.assertEqual(len(lines), 1, done.stderr)
            self.assertTrue(lines[0].startswith(
                "Hinweis: Kriterienform ungeprüft: "), lines[0])
            for part in parts:
                self.assertIn(part, lines[0])

        show = self.kriterien("1. ohne Marke")
        luecke = json.dumps([LUECKE_ERROR])
        nur_hinweis(self.run_task("vorgang-pruefen", self.repo, "bd-1",
                                  "implement", BD_SHOW=show, KF_JSON=luecke),
                    str(self.tmp / ".local/bin/ki-dev"))
        python = self.ki_dev(implement=MARKEN)
        nur_hinweis(self.run_task("vorgang-pruefen", self.repo, "bd-1",
                                  "implement", BD_SHOW=show, KF_JSON="kein json"),
                    "Exit 1")
        (python.parent.parent / "lib/python3.12/site-packages/ki_dev/"
         "review_decision.py").write_text("")
        nur_hinweis(self.run_task("vorgang-pruefen", self.repo, "bd-1",
                                  "implement", BD_SHOW=show, KF_JSON=luecke),
                    "criteria_form_problems")
        python.unlink()
        nur_hinweis(self.run_task("vorgang-pruefen", self.repo, "bd-1",
                                  "implement", BD_SHOW=show, KF_JSON=luecke),
                    f"ki-dev-Interpreter fehlt: {python}")

    def test_vorgang_pruefen_unbekannter_ablauf(self):
        """[error] Ein unbekannter ABLAUF hält mit den erlaubten Werten."""
        self.ki_dev(implement=MARKEN)
        err = self.halt("vorgang-pruefen", self.repo, "bd-1", "bauen")
        self.assertIn("ABLAUF bauen: erlaubt materialize, implement, investigate",
                      err)
        self.assertIsNone(self.kf_aufruf())

    def test_lauf_starten_implement_kriterien(self):
        lauf = "probe-ix5-1"
        self.lauf_mit_tabelle(lauf, implement=MARKEN)
        show = self.kriterien("1. Erstes")
        done = self.run_task("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                             SC_JSON=LEER, BD_SHOW=show,
                             KF_JSON=json.dumps([LUECKE_ERROR]))
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn(LUECKE_ERROR + " (Ablauf implement)",
                      self.halt_zeilen(done.stderr))
        self.assertNotIn("start --profile", done.stdout)
        out = self.ok("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                      SC_JSON=LEER, BD_SHOW=show, KF_JSON="[]")
        self.assertIn("-f implement start --profile", out)

    def lauf_mit_tabelle(self, lauf, implement=None):
        """Auftrag, Tabelle auf dem Zielzweig, Profil, Bau für LAUF."""
        self.ki_dev(implement=implement)
        self.create()
        ziel = self.data / "probe/ziel"
        (ziel / "pyproject.toml").write_text(TABLE)
        self.git(ziel, "add", "pyproject.toml")
        self.git(ziel, "commit", "-q", "-m", "Tabelle")
        self.ok("profil-anlegen", "probe", lauf, "bd-1", "ki-dev-ziel-probe")
        self.ok("stand-sichern", "probe", "Vor Start")
        self.ok("bau-anlegen", "probe", lauf)
        build = self.data / f"probe/bau-{lauf.split('-')[1]}"
        self.assertTrue((build / "pyproject.toml").is_file())
        self.assertEqual(self.git(build, "status", "--short"), "")
        return build

    def test_lauf_starten_implement_befund(self):
        build = self.lauf_mit_tabelle("probe-ix2-1")
        done = self.run_task("lauf-starten", "--trocken", "probe", "probe-ix2-1",
                             "bd-1", SC_JSON=BEFUND, SC_EXIT="1")
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("HALT:", done.stderr)
        self.assertIn("x-7 design", done.stderr)
        self.assertIn("aufgabe#L9999", done.stderr)
        self.assertNotIn("start --profile", done.stdout)
        self.assertEqual(Path(self.aufruf()[0]), build)

    def test_lauf_starten_materialize_ohne_quellenpruefung(self):
        lauf = "probe-mx2-1"
        self.lauf_mit_tabelle(lauf)
        out = self.ok("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                      SC_JSON=BEFUND, SC_EXIT="1")
        self.assertIn("-f materialize start --profile", out)
        self.assertIsNone(self.aufruf())

    def commit_in(self, folder, subject):
        (folder / "neu.txt").write_text(subject + "\n")
        self.git(folder, "add", "neu.txt")
        self.git(folder, "commit", "-q", "-m", subject)
        return self.git(folder, "log", "-1", "--format=%h").strip()

    def test_lauf_starten_haelt_bei_bau_ueber_zielzweig(self):
        lauf = "probe-ix3-1"
        build = self.lauf_mit_tabelle(lauf)
        commit = self.commit_in(build, "ki-dev: Review-Arbeitsstand")
        done = self.run_task("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                             SC_JSON=LEER)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        line = next(x for x in done.stderr.splitlines() if commit in x)
        self.assertIn("HALT:", done.stderr)
        for part in ("„ki-dev: Review-Arbeitsstand“", "ki-dev-ziel-probe",
                     "handgriffe.md", "Folgelauf auf demselben Bau"):
            self.assertIn(part, line)
        self.assertNotIn("start --profile", done.stdout)
        self.assertNotIn("#####", done.stdout + done.stderr)
        # ohne --trocken: ki-dev start wird nicht aufgerufen
        done = self.run_task("lauf-starten", "probe", lauf, "bd-1", SC_JSON=LEER)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn(commit, done.stderr)
        self.assertFalse((self.data / f"probe/daten/{lauf}.out").exists())

    def test_lauf_starten_zielzweig_weitergerueckt(self):
        lauf = "probe-ix3-1"
        self.lauf_mit_tabelle(lauf)
        self.commit_in(self.data / "probe/ziel", "Weiter auf dem Zielzweig")
        out = self.ok("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                      SC_JSON=LEER)
        self.assertIn("-f implement start --profile", out)

    def platz_zeilen(self, err, lauf_ordner):
        """Platzmeldung für beide Orte mit 1,9 GiB, danach fstrim als Ausweg."""
        runs = self.tmp / ".local/state/ki-dev/runs"
        self.assertIn(f"frei 1,9 GiB unter der Grenze 2 GiB (Laufordner {runs})",
                      err)
        self.assertIn("frei 1,9 GiB unter der Grenze 2 GiB "
                      f"(Auftragsordner {self.data / 'probe'})", err)
        self.assertIn("löscht nichts", err)
        self.assertLess(err.index("fstrim"), err.index("aufräumen"))
        self.assertLess(err.index("Auftragsordner"), err.index("fstrim"))
        self.assertNotIn("Traceback", err)

    def test_lauf_starten_haelt_unter_platzgrenze(self):
        lauf = "probe-mx4-1"
        self.lauf_mit_tabelle(lauf)
        knapp = str(2 * 1024**3 - 1)
        done = self.run_task("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                             KI_DEV_VERWALTER_FREI=knapp)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("HALT:", done.stderr)
        self.platz_zeilen(done.stderr, lauf)
        self.assertNotIn("start --profile", done.stdout)
        # ohne --trocken: ki-dev start wird nicht aufgerufen
        done = self.run_task("lauf-starten", "probe", lauf, "bd-1",
                             KI_DEV_VERWALTER_FREI=knapp)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.platz_zeilen(done.stderr, lauf)
        self.assertFalse((self.data / f"probe/daten/{lauf}.out").exists())

    def test_lauf_starten_genau_auf_platzgrenze(self):
        lauf = "probe-mx4-1"
        self.lauf_mit_tabelle(lauf)
        done = self.run_task("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                             KI_DEV_VERWALTER_FREI=str(2 * 1024**3))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("-f materialize start --profile", done.stdout)
        self.assertNotIn("Grenze 2 GiB", done.stderr)

    def test_bau_anlegen_haelt_unter_platzgrenze(self):
        self.create()
        lauf = "probe-ix4-1"
        self.ok("profil-anlegen", "probe", lauf, "bd-1", "ki-dev-ziel-probe")
        err = self.halt("bau-anlegen", "probe", lauf,
                        KI_DEV_VERWALTER_FREI=str(2 * 1024**3 - 1))
        self.platz_zeilen(err, lauf)
        self.assertFalse((self.data / "probe/bau-ix4").exists())
        self.assertNotIn("bau-ix4", self.git(self.repo, "worktree", "list"))

    def test_platz_ungueltiger_ersatzwert(self):
        lauf = "probe-mx4-1"
        self.lauf_mit_tabelle(lauf)
        for value in ("viel", "-1"):
            err = self.halt("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                            KI_DEV_VERWALTER_FREI=value)
            self.assertIn(f"KI_DEV_VERWALTER_FREI={value!r}: keine Zahl (Bytes)",
                          err)
            self.assertNotIn("Traceback", err)

    def test_platz_echte_messung_ohne_laufordner(self):
        """[real] shutil.disk_usage am nächsten vorhandenen Elternordner."""
        lauf = "probe-mx4-1"
        self.lauf_mit_tabelle(lauf)
        del self.env["KI_DEV_VERWALTER_FREI"]
        self.assertFalse((self.tmp / ".local/state").exists())
        done = self.run_task("lauf-starten", "--trocken", "probe", lauf, "bd-1")
        self.assertNotIn("Traceback", done.stdout + done.stderr)
        if done.returncode == 0:
            self.assertIn("-f materialize start --profile", done.stdout)
        else:
            self.assertIn("unter der Grenze 2 GiB", done.stderr)
            self.assertNotIn("start --profile", done.stdout)

    def ohne_basispruefung(self, lauf, flow):
        build = self.lauf_mit_tabelle(lauf)
        self.commit_in(build, "ki-dev: Review-Arbeitsstand")
        out = self.ok("lauf-starten", "--trocken", "probe", lauf, "bd-1")
        self.assertIn(f"-f {flow} start --profile", out)

    def test_lauf_starten_materialize_ohne_basispruefung(self):
        self.ohne_basispruefung("probe-mx3-1", "materialize")

    def test_lauf_starten_investigate_ohne_basispruefung(self):
        self.ohne_basispruefung("probe-rx3-1", "investigate")

    def test_lauf_starten_zielzweig_unbekannt(self):
        lauf = "probe-ix3-1"
        self.lauf_mit_tabelle(lauf)
        profile = self.data / "probe/profil-ix3.toml"
        text = profile.read_text()
        self.assertIn('"refs/heads/ki-dev-ziel-probe"', text)
        profile.write_text(text.replace('"refs/heads/ki-dev-ziel-probe"',
                                        '"refs/heads/ki-dev-ziel-fehlt"'))
        self.ok("stand-sichern", "probe", "Zweig geändert")
        err = self.halt("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                        SC_JSON=LEER)
        self.assertIn("ki-dev-ziel-fehlt", err)
        self.assertNotIn("Traceback", err)

    def test_befund_melden_ohne_ki_dev_repo(self):
        self.assertIn("KI_DEV_REPO", self.halt(*self.befund()))

    def befund(self, *quellen):
        text = self.tmp / "befund.md"
        text.write_text("Befund\n")
        flags = [x for q in (quellen or ("aufgabe",)) for x in ("--quelle", q)]
        return "befund-melden", "Titel", text, *flags

    def bd_lief_in(self):
        return Path((self.tmp / "bd-pwd").read_text().strip())

    def bd_metadata(self):
        args = (self.tmp / "bd-create").read_text().split("\0")[:-1]
        self.assertEqual(args.count("--metadata"), 1, args)
        return json.loads(args[args.index("--metadata") + 1])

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

    def test_befund_melden_ohne_quelle_haelt(self):
        (self.repo / ".beads").mkdir()
        text = self.tmp / "befund.md"
        text.write_text("Befund\n")
        err = self.halt("befund-melden", "Titel", text, "--repo", self.repo)
        self.assertIn("--quelle", err)
        self.assertFalse((self.tmp / "bd-pwd").exists())
        self.assertFalse((self.tmp / "bd-create").exists())

    def test_befund_melden_leere_quelle_haelt(self):
        (self.repo / ".beads").mkdir()
        for quellen in (("",), ("  \t",), ("aufgabe", " ")):
            with self.subTest(quellen=quellen):
                err = self.halt(*self.befund(*quellen), "--repo", self.repo)
                self.assertIn("--quelle", err)
                self.assertFalse((self.tmp / "bd-create").exists())

    def test_befund_melden_eine_quelle(self):
        (self.repo / ".beads").mkdir()
        out = self.ok(*self.befund("aufgabe"), "--repo", self.repo)
        self.assertEqual(out, "x-1\n")
        self.assertEqual(self.bd_metadata(),
                         {"handoff": {"source_refs": ["aufgabe"]}})

    def test_befund_melden_quellen_in_reihenfolge(self):
        out = self.ok(*self.befund("tests", "bd:ki-dev-1"),
                      KI_DEV_REPO=str(self.repo))
        self.assertEqual(out, "x-1\n")
        self.assertEqual(self.bd_lief_in(), self.repo)
        self.assertEqual(self.bd_metadata()["handoff"]["source_refs"],
                         ["tests", "bd:ki-dev-1"])

    def verwalter(self, **env):
        """verwalter-starten mit claude-Attrappe; gibt Argumente und Aufwand."""
        (self.tmp / "bin/claude").write_text(CLAUDE)
        (self.tmp / "bin/claude").chmod(0o755)
        self.create()
        self.ok("verwalter-starten", "probe", **env)
        args = (self.tmp / "claude-aufruf").read_text().split("\0")
        self.assertEqual(args.pop(), "")
        return args, (self.tmp / "claude-aufwand").read_text()

    def paar(self, args, flag, value):
        self.assertIn(flag, args)
        self.assertEqual(args[args.index(flag) + 1], value, args)

    def test_verwalter_starten_modell_und_aufwand(self):
        args, _ = self.verwalter()
        self.paar(args, "--model", OPUS)
        self.paar(args, "--effort", AUFWAND)
        self.assertIn("--disallowedTools=Agent,Workflow,Task", args)
        self.assertTrue(args[-1].startswith("Du bist der ki-dev-Verwalter probe"),
                        args[-1])

    def test_verwalter_starten_modell_aus_umgebung_zaehlt_nicht(self):
        args, _ = self.verwalter(ANTHROPIC_MODEL=FREMD)
        self.paar(args, "--model", OPUS)
        self.assertFalse(any(FREMD in arg for arg in args), args)
        self.assertEqual((self.tmp / "claude-modell-env").read_text(),
                         FREMD)

    def test_verwalter_starten_aufwand_aus_umgebung_zaehlt_nicht(self):
        args, effort = self.verwalter(CLAUDE_CODE_EFFORT_LEVEL="low")
        self.assertIn(effort, ("", AUFWAND))
        self.paar(args, "--effort", AUFWAND)

    def test_verwalter_starten_hilfe_nennt_modell_und_aufwand(self):
        for out in (self.ok("verwalter-starten", "--help"), self.ok()):
            flat = "".join(out.split())
            self.assertIn(OPUS, flat)
            self.assertIn(f"Aufwand{AUFWAND}", flat)

    def test_modellnamen_nur_in_modelle_toml(self):
        """Kein Modellname claude-<familie>-<zahl> außerhalb von modelle.toml (uvy)."""
        root = SCRIPT.parent
        muster = sorted((root / "muster").glob("*.toml"))
        karten = sorted((root / "karten").glob("*.md"))
        self.assertTrue(muster and karten)
        name = re.compile(r"claude-[a-z]+-[0-9]+")
        for file in (root / "aufgabe", root / "README.md", root / "README.en.md",
                     root / "regeln.md", root / "laeufe.md", root / "handgriffe.md",
                     *muster, *karten):
            self.assertEqual(name.findall(file.read_text()), [], file)
        self.assertTrue(name.search((root / "modelle.toml").read_text()))

    # Modellwechsel in einer Zeile (uvy): Kopie des Repos ohne Netz

    def kopie(self):
        """Skript, modelle.toml, Regeln, Karten und Muster in tmp/kopie."""
        copy = self.tmp / "kopie"
        if copy.exists():
            shutil.rmtree(copy)
        copy.mkdir()
        root = SCRIPT.parent
        for name in ("aufgabe", "modelle.toml", "regeln.md", "laeufe.md",
                     "handgriffe.md"):
            shutil.copy2(root / name, copy / name)
        for name in ("karten", "muster"):
            shutil.copytree(root / name, copy / name)
        return copy

    def in_kopie(self, copy, *argv, **env):
        return subprocess.run([str(copy / "aufgabe"), *argv],
                              env={**self.env, **env}, text=True,
                              capture_output=True)

    def test_modellwechsel_in_einer_zeile(self):
        self.create()  # mit dem Original: vorlage/ liegt nicht in der Kopie
        (self.tmp / "bin/claude").write_text(CLAUDE)
        (self.tmp / "bin/claude").chmod(0o755)
        copy = self.kopie()
        neu = "erfundenes-opus-neu"
        file = copy / "modelle.toml"
        before = file.read_text().splitlines(keepends=True)
        after = [f'opus = "{neu}"\n' if line.startswith("opus =") else line
                 for line in before]
        self.assertEqual(sum(a != b for a, b in zip(before, after)), 1)
        file.write_text("".join(after))

        done = self.in_kopie(copy, "verwalter-starten", "probe")
        self.assertEqual(done.returncode, 0, done.stderr)
        args = (self.tmp / "claude-aufruf").read_text().split("\0")
        self.paar(args, "--model", neu)
        self.assertFalse(any(OPUS in arg for arg in args), args)

        self.rohdatei(self.zeile(neu))
        done = self.in_kopie(copy, "einlesen", "probe", **self.sitzung())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.rohdatei(self.zeile(OPUS))
        done = self.in_kopie(copy, "einlesen", "probe", **self.sitzung())
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("HALT:", done.stderr)
        self.assertIn(f"Modell {OPUS}", done.stderr)
        self.assertIn(f"Soll {neu}", done.stderr)
        self.assertIn(str(file), done.stderr)

        for lauf, flow in (("probe-mx1-1", "materialize"),
                           ("probe-ix2-1", "implement"),
                           ("probe-rx3-1", "investigate")):
            with self.subTest(flow=flow):
                done = self.in_kopie(copy, "profil-anlegen", "probe", lauf,
                                     "bd-1", "ki-dev-ziel-probe")
                self.assertEqual(done.returncode, 0, done.stderr)
                profile = self.data / "probe" / f"profil-{lauf.split('-')[1]}.toml"
                text = profile.read_text()
                self.assertNotIn("<OPUS>", text)
                self.assertNotIn("<FABLE>", text)
                self.assertNotIn(OPUS, text)
                vorlage = tomllib.loads((copy / f"muster/{flow}.toml").read_text())
                data = tomllib.loads(text)
                rollen = [k for k, v in vorlage.items()
                          if isinstance(v, dict) and v.get("model") == "<OPUS>"]
                self.assertTrue(rollen, flow)
                for rolle in rollen:
                    self.assertEqual(data[rolle]["model"], neu, rolle)
                for k, v in vorlage.items():
                    if isinstance(v, dict) and v.get("model") == "<FABLE>":
                        self.assertEqual(data[k]["model"], FABLE, k)

    def test_modelle_toml_fehlt_oder_ungueltig_haelt(self):
        self.create()
        (self.tmp / "bin/claude").write_text(CLAUDE)
        (self.tmp / "bin/claude").chmod(0o755)
        alle = ("opus", "fable", "aufwand")
        werte = {"opus": '"erfunden-a"', "fable": '"erfunden-b"',
                 "aufwand": '"erfunden-c"'}
        faelle = [("fehlt", None, alle), ("kaputt", "opus = \n", alle)]
        for name in alle:
            for art, wert in (("ohne", None), ("leer", '"  "'), ("zahl", "1")):
                text = "".join(f"{k} = {wert if k == name else v}\n"
                               for k, v in werte.items()
                               if not (k == name and wert is None))
                faelle.append((f"{name} {art}", text, (name,)))
        aufgaben = ([], ["--help"], ["verwalter-starten", "probe"],
                    ["einlesen", "probe"],
                    ["profil-anlegen", "probe", "probe-ix1-1", "bd-1", "z"])
        for fall, text, genannt in faelle:
            copy = self.kopie()
            file = copy / "modelle.toml"
            if text is None:
                file.unlink()
            else:
                file.write_text(text)
            for argv in aufgaben:
                with self.subTest(fall=fall, argv=argv):
                    done = self.in_kopie(copy, *argv)
                    self.assertNotEqual(done.returncode, 0, done.stdout)
                    self.assertTrue(done.stderr.startswith("HALT:"), done.stderr)
                    self.assertIn(str(file), done.stderr)
                    for name in genannt:
                        self.assertIn(name, done.stderr)
                    self.assertNotIn("Traceback", done.stderr)
                    self.assertEqual(done.stdout, "")
        self.assertFalse((self.tmp / "claude-aufruf").exists())
        self.assertFalse((self.data / "probe/profil-ix1.toml").exists())

    # Sitzungsprüfung (ud5): erfundene Rohdatei, claude wird nicht gestartet

    SID = "0f0e0d0c-sitzung"

    def zeile(self, model, effort=AUFWAND, typ="assistant"):
        entry = {"type": typ, "requestedModel": model,
                 "message": {"model": model, "role": "assistant"}}
        if effort is not None:
            entry["effort"] = effort
        return json.dumps(entry)

    def rohdatei(self, *lines, vorne=""):
        path = self.tmp / ".claude/projects/x" / f"{self.SID}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(vorne + "".join(line + "\n" for line in lines))
        return path

    def sitzung(self, warten="0", **env):
        return {"CLAUDE_CODE_SESSION_ID": self.SID, "CLAUDECODE": "1",
                "KI_DEV_VERWALTER_SITZUNG_WARTEN": warten, **env}

    def test_sitzung_opus_high_laeuft(self):
        self.create()
        self.rohdatei(self.zeile(OPUS))
        out = self.ok("einlesen", "probe", **self.sitzung())
        self.assertIn("##### regeln.md", out)

    def test_sitzung_haiku_haelt(self):
        self.create()
        self.rohdatei(self.zeile(FREMD))
        done = self.run_task("einlesen", "probe", **self.sitzung())
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("HALT:", done.stderr)
        self.assertIn(FREMD, done.stderr)
        self.assertIn(OPUS, done.stderr)
        self.assertNotIn("#####", done.stdout + done.stderr)

    def test_sitzung_frueheres_opus_haelt(self):
        self.create()
        self.rohdatei(self.zeile(ALT))
        err = self.halt("einlesen", "probe", **self.sitzung())
        self.assertIn(f"Modell {ALT}", err)
        self.assertIn(f"Soll {OPUS}", err)

    def test_sitzung_staerke_medium_haelt(self):
        self.create()
        self.rohdatei(self.zeile(OPUS, "erfundene-staerke"))
        err = self.halt("einlesen", "probe", **self.sitzung())
        self.assertIn("erfundene-staerke", err)
        self.assertIn(f"Soll {OPUS}, {AUFWAND}", err)

    def test_sitzung_wechsel_wird_erkannt(self):
        self.create()
        self.rohdatei(self.zeile(OPUS), self.zeile("x", typ="user"),
                      self.zeile(FREMD))
        self.assertIn(FREMD,
                      self.halt("einlesen", "probe", **self.sitzung()))

    def test_sitzung_zeilentrenner_im_text(self):
        self.create()
        haiku = json.loads(self.zeile(FREMD))
        haiku["message"]["content"] = "a\u2028b\x85c"
        self.rohdatei(self.zeile(OPUS),
                      json.dumps(haiku, ensure_ascii=False))
        self.assertIn(FREMD,
                      self.halt("einlesen", "probe", **self.sitzung()))

    def test_sitzung_ungueltige_wartezeit(self):
        self.create()
        for value in ("x", "nan"):
            self.assertIn("KI_DEV_VERWALTER_SITZUNG_WARTEN", self.halt(
                "einlesen", "probe", **self.sitzung(value)))

    def test_sitzung_synthetic_zaehlt_nicht(self):
        self.create()
        self.rohdatei(self.zeile(OPUS),
                      self.zeile("<synthetic>", effort=None))
        self.ok("einlesen", "probe", **self.sitzung())

    def test_sitzung_lauf_starten_trocken_haelt(self):
        self.create()
        lauf = "probe-ix1-1"
        self.ok("profil-anlegen", "probe", lauf, "bd-1", "ki-dev-ziel-probe")
        self.ok("stand-sichern", "probe", "Vor Start")
        self.ok("bau-anlegen", "probe", lauf)
        self.rohdatei(self.zeile(FREMD))
        done = self.run_task("lauf-starten", "--trocken", "probe", lauf, "bd-1",
                             **self.sitzung())
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("HALT:", done.stderr)
        self.assertIn(FREMD, done.stderr)
        self.assertNotIn("start --profile", done.stdout + done.stderr)

    def test_sitzung_ohne_rohdatei_wartet_und_haelt(self):
        self.create()
        begin = time.monotonic()
        err = self.halt("einlesen", "probe", **self.sitzung("1"))
        self.assertGreaterEqual(time.monotonic() - begin, 1)
        self.assertIn(self.SID, err)

    def test_sitzung_ohne_echte_zeile_haelt(self):
        self.create()
        self.rohdatei(self.zeile("x", typ="user"),
                      self.zeile("<synthetic>", effort=None))
        self.assertIn("Modell der Sitzung nicht feststellbar",
                      self.halt("einlesen", "probe", **self.sitzung()))

    def test_sitzung_claudecode_ohne_id_haelt(self):
        self.create()
        self.assertIn("CLAUDE_CODE_SESSION_ID",
                      self.halt("einlesen", "probe", CLAUDECODE="1"))

    def test_sitzung_ohne_angaben_entfaellt_still(self):
        self.create()
        done = self.run_task("einlesen", "probe")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        self.assertIn("##### regeln.md", done.stdout)

    def test_sitzung_grosse_rohdatei_liest_nur_ende(self):
        self.create()
        fill = self.zeile(FREMD) + " " * 997 + "\n"
        path = self.rohdatei(self.zeile(OPUS),
                             vorne=fill * 300)
        self.assertGreater(path.stat().st_size, 256 * 1024)
        self.ok("einlesen", "probe", **self.sitzung())

    def test_sitzung_verwalter_starten_ohne_pruefung(self):
        self.rohdatei(self.zeile(FREMD))
        args, _ = self.verwalter(**self.sitzung())
        self.paar(args, "--model", OPUS)

    def test_sitzung_rohdatei_erscheint_spaeter(self):
        self.create()
        proc = subprocess.Popen(
            [str(SCRIPT), "einlesen", "probe"], text=True,
            env={**self.env, **self.sitzung("10")},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(0.5)
        self.rohdatei(self.zeile(OPUS))
        out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, err)
        self.assertIn("##### regeln.md", out)

    def test_sitzung_falsches_modell_haelt_ohne_warten(self):
        self.create()
        self.rohdatei(self.zeile(FREMD))
        begin = time.monotonic()
        self.halt("einlesen", "probe", **self.sitzung("10"))
        self.assertLess(time.monotonic() - begin, 5)


    # offene Fragen an den Menschen (0i6)
    def wartet(self, name, punkte):
        """Abschnitt „Wartet auf den Menschen“ in NAME/stand.md ersetzen."""
        file = self.data / name / "stand.md"
        head, rest = file.read_text().split("## Wartet auf den Menschen\n", 1)
        tail = rest[rest.index("\n## "):]
        file.write_text(f"{head}## Wartet auf den Menschen\n\n{punkte}{tail}")

    def zwei_auftraege(self):
        self.create()
        self.ok("auftrag-anlegen", "zweit", self.repo, "ki-dev-ziel-zweit")

    def test_offen_listet_fragen_beider_auftraege(self):
        self.zwei_auftraege()
        self.wartet("probe", "- Welche Datenbank?\n  Ohne Antwort: SQLite.\n"
                             "- Zielzweig neu\n  ab main?\n"
                             "  Ohne Antwort: bestehender Zweig.\n")
        self.wartet("zweit", "- Darf der Lauf nachts?   Ohne Antwort: nein.\n")
        self.assertEqual(self.ok("offen").splitlines(), [
            "probe: Welche Datenbank? | Ohne Antwort: SQLite.",
            "probe: Zielzweig neu ab main? | Ohne Antwort: bestehender Zweig.",
            "zweit: Darf der Lauf nachts? | Ohne Antwort: nein.",
        ])

    def test_offen_frage_ohne_ersatzwahl_endet_mit_fehler(self):
        self.zwei_auftraege()
        self.wartet("probe", "- Welche Datenbank?\n"
                             "- Wer prüft?\n  Ohne Antwort:\n"
                             "- Welcher Zweig?\n  Ohne Antwort: der alte.\n")
        self.wartet("zweit", "- Darf der Lauf nachts?\n  Ohne Antwort: nein.\n")
        done = self.run_task("offen")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("probe: Welche Datenbank?", done.stderr)
        self.assertIn("probe: Wer prüft?", done.stderr)
        self.assertNotIn("Welcher Zweig", done.stderr)
        for line in ("probe: Welche Datenbank?", "probe: Wer prüft?",
                     "probe: Welcher Zweig? | Ohne Antwort: der alte.",
                     "zweit: Darf der Lauf nachts? | Ohne Antwort: nein."):
            self.assertIn(line, done.stdout)

    def test_offen_ohne_abschnitt_oder_punkte(self):
        self.zwei_auftraege()
        file = self.data / "probe/stand.md"
        file.write_text(file.read_text().replace(
            "## Wartet auf den Menschen", "## Erledigt"))
        self.wartet("zweit", "Nichts offen.\n")
        self.assertEqual(self.ok("offen"), "")

    def test_offen_nach_auftrag_anlegen(self):
        self.create()
        self.assertEqual(self.ok("offen").splitlines(), [
            "probe: Auftrag in eigenen Worten. | Ohne Antwort: Der Verwalter "
            "startet nichts und fragt beim nächsten Start erneut.",
        ])

    def test_stand_sichern_warnt_bei_entfernter_frage(self):
        self.create()
        self.wartet("probe", "- Welche Datenbank?\n  Ohne Antwort: SQLite.\n"
                             "- Wer prüft?\n  Ohne Antwort: der Verwalter.\n")
        self.ok("stand-sichern", "probe", "zwei Fragen")
        self.wartet("probe", "- Wer prüft?\n  Ohne Antwort: der Verwalter.\n")
        out = self.ok("stand-sichern", "probe", "eine Frage weg")
        self.assertIn("WARNUNG: probe/stand.md: Frage seit dem letzten Commit "
                      "entfernt: Welche Datenbank? (bd:0i6)", out)
        self.assertNotIn("Wer prüft", out)
        self.assertEqual(self.git(self.data, "status", "--short"), "")
        self.assertIn("eine Frage weg", self.git(self.data, "log", "-1"))

    def test_stand_sichern_geaenderte_ersatzwahl_warnt_nicht(self):
        self.create()
        self.wartet("probe", "- Welche Datenbank?\n  Ohne Antwort: SQLite.\n")
        self.ok("stand-sichern", "probe", "Frage")
        self.wartet("probe", "- Welche  Datenbank?\n  Ohne Antwort: Postgres.\n")
        out = self.ok("stand-sichern", "probe", "andere Ersatzwahl")
        self.assertNotIn("Frage seit dem letzten Commit", out)
        self.assertEqual(self.git(self.data, "status", "--short"), "")

    def test_stand_sichern_neuer_auftrag_ohne_fragenwarnung(self):
        self.create()
        (self.data / "neu").mkdir()
        (self.data / "neu/stand.md").write_text(
            "# Stand neu\n\n## Wartet auf den Menschen\n\n- Was tun?\n")
        out = self.ok("stand-sichern", "neu", "neuer Auftrag")
        self.assertNotIn("Frage seit dem letzten Commit", out)
        self.assertEqual(self.git(self.data, "status", "--short"), "")
        self.assertIn("neu/stand.md",
                      self.git(self.data, "log", "-1", "--name-only").splitlines())

    def strenges_git(self):
        """git im PATH, das bei add -u unbekannte Pfadangaben wie Git 2.54
        mit Exit 128 ablehnt; alle anderen Aufrufe gehen ans echte git."""
        real = shutil.which("git")
        wrapper = self.tmp / "bin/git"
        wrapper.write_text(f"""#!/bin/sh
if [ "$1" = add ] && [ "$2" = -u ] && [ "$3" = -- ]; then
  for p in "$@"; do
    case "$p" in add|-u|--) continue ;; esac
    "{real}" ls-files --error-unmatch -- "$p" >/dev/null 2>&1 || {{
      echo "error: pathspec '$p' did not match any file(s) known to git" >&2
      exit 128
    }}
  done
fi
exec "{real}" "$@"
""")
        wrapper.chmod(0o755)

    def test_stand_sichern_neuer_auftrag_mit_strengem_git(self):
        self.create()
        self.strenges_git()
        (self.data / "neu").mkdir()
        (self.data / "neu/stand.md").write_text("# Stand neu\n")
        self.ok("stand-sichern", "neu", "neuer Auftrag")
        self.assertEqual(self.git(self.data, "status", "--short"), "")

    def test_stand_sichern_neuer_auftrag_nur_eigene_dateien(self):
        self.create()
        folder = self.data / "neu"
        folder.mkdir()
        for name in ("stand.md", "plan.md", "profil-x.toml", "notiz.txt"):
            (folder / name).write_text(f"{name}\n")
        self.ok("stand-sichern", "neu", "neuer Auftrag")
        committed = self.git(self.data, "log", "-1", "--name-only").splitlines()
        for name in ("stand.md", "plan.md", "profil-x.toml"):
            self.assertIn(f"neu/{name}", committed)
        self.assertEqual(self.git(self.data, "status", "--short"),
                         "?? neu/notiz.txt\n")

    def test_stand_sichern_aendert_und_loescht_eingecheckte(self):
        self.create()
        (self.data / "probe/alt.md").write_text("alt\n")
        self.git(self.data, "add", "probe/alt.md")
        self.git(self.data, "commit", "-q", "-m", "alt dazu")
        (self.data / "probe/alt.md").unlink()
        self.wartet("probe", "- Neue Frage?\n  Ohne Antwort: weiter.\n")
        self.ok("stand-sichern", "probe", "ändern und löschen")
        self.assertEqual(self.git(self.data, "status", "--short"), "")
        last = self.git(self.data, "show", "--name-status", "--format=", "HEAD")
        self.assertIn("D\tprobe/alt.md", last)
        self.assertIn("M\tprobe/stand.md", last)

    def test_stand_sichern_haelt_bei_zu_langem_neuen_stand(self):
        self.create()
        (self.data / "neu").mkdir()
        (self.data / "neu/stand.md").write_text("x" * 5001)
        done = self.run_task("stand-sichern", "neu", "zu lang")
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.git(self.data, "status", "--short"), "?? neu/\n")

    def alte_form(self):
        """stand.md in heutiger Form: Fragen ohne „Ohne Antwort:“, ohne Rang."""
        self.create()
        self.wartet("probe", "- Auftrag in eigenen Worten.\n- Zweig klären.\n")
        self.git(self.data, "commit", "-q", "-am", "alte Form")

    def test_stand_sichern_mit_alter_form(self):
        self.alte_form()
        self.wartet("probe", "- Zweig klären.\nHinweis ohne Punkt.\n")
        out = self.ok("stand-sichern", "probe", "alte Form weiter")
        self.assertIn("Frage seit dem letzten Commit entfernt: "
                      "Auftrag in eigenen Worten.", out)
        self.assertEqual(self.git(self.data, "status", "--short"), "")
        self.assertIn("alte Form weiter", self.git(self.data, "log", "-1"))

    def test_einlesen_mit_alter_form(self):
        self.alte_form()
        self.assertIn("- Zweig klären.", self.ok("einlesen", "probe"))
        self.assertEqual(self.run_task("offen").returncode, 1)

    def probe_datei(self, name, size):
        (self.data / "probe" / name).write_text("x" * size)

    def nur_warnungen(self, out):
        """Zeilen WARNUNG zu probe/abweichungen.md und probe/betrieb.md (60f)."""
        return [line for line in out.splitlines() if line.startswith("WARNUNG:")
                and ("probe/abweichungen.md" in line or "probe/betrieb.md" in line)]

    def stand_sichern_committet(self, text):
        before = self.git(self.data, "rev-parse", "HEAD")
        out = self.ok("stand-sichern", "probe", text)
        self.assertNotEqual(self.git(self.data, "rev-parse", "HEAD"), before)
        self.assertIn(text, out.strip().splitlines()[-1])
        return out

    def test_stand_sichern_warnt_fuer_abweichungen_ab_85_prozent(self):
        self.create()
        self.probe_datei("abweichungen.md", 4300)
        found = self.nur_warnungen(self.stand_sichern_committet("Abweichungen 86"))
        self.assertEqual(len(found), 1, found)
        self.assertIn("WARNUNG: probe/abweichungen.md: 4300 von 5000 Zeichen (86 %)",
                      found[0])

    def test_stand_sichern_warnt_fuer_betrieb_ab_85_prozent(self):
        self.create()
        self.probe_datei("betrieb.md", 4250)
        found = self.nur_warnungen(self.stand_sichern_committet("Betrieb 85"))
        self.assertEqual(len(found), 1, found)
        self.assertIn("WARNUNG: probe/betrieb.md: 4250 von 5000 Zeichen (85 %)",
                      found[0])

    def test_einlesen_warnt_fuer_abweichungen_und_betrieb(self):
        self.create()
        self.probe_datei("abweichungen.md", 4300)
        self.probe_datei("betrieb.md", 4300)
        out = self.ok("einlesen", "probe")
        found = self.nur_warnungen(out)
        self.assertEqual(len(found), 2, found)
        self.assertIn("WARNUNG: probe/abweichungen.md: 4300 von 5000", found[0])
        self.assertIn("WARNUNG: probe/betrieb.md: 4300 von 5000", found[1])
        for line in found:
            self.assertLess(out.index(line), out.index("#####"))

    def test_stand_sichern_warnt_ueber_100_prozent_ohne_halt(self):
        self.create()
        self.probe_datei("abweichungen.md", 7200)
        found = self.nur_warnungen(self.stand_sichern_committet("Abweichungen 144"))
        self.assertEqual(len(found), 1, found)
        self.assertIn("probe/abweichungen.md: 7200 von 5000 Zeichen (144 %)",
                      found[0])

    def test_einlesen_gibt_zu_langen_betrieb_ganz_aus(self):
        self.create()
        self.probe_datei("betrieb.md", 7200)
        out = self.ok("einlesen", "probe")
        self.assertIn("probe/betrieb.md: 7200 von 5000 Zeichen (144 %)", out)
        self.assertIn("##### probe/betrieb.md\n" + "x" * 7200 + "\n", out)

    def test_unter_85_prozent_keine_warnung_fuer_abweichungen_und_betrieb(self):
        self.create()
        self.probe_datei("abweichungen.md", 4249)
        self.probe_datei("betrieb.md", 4249)
        out = self.stand_sichern_committet("unter 85")
        self.assertEqual(self.nur_warnungen(out), [], out)
        out = self.ok("einlesen", "probe")
        self.assertEqual(self.nur_warnungen(out), [], out)

    def test_stand_sichern_nennt_zeichen_des_auftragsordners(self):
        self.create()
        folder = self.data / "probe"
        self.probe_datei("abweichungen.md", 4300)
        (folder / "profil-ix1.toml").write_text("[ki]\nname = 'ix1'\n")
        (folder / "notiz.txt").write_text("y" * 100)
        (folder / "unter").mkdir()
        (folder / "unter/tief.md").write_text("z" * 1000)
        size = sum(len(f.read_text()) for p in ("*.md", "profil-*.toml")
                   for f in folder.glob(p))
        out = self.stand_sichern_committet("Ordnergröße")
        lines = out.splitlines()
        line = f"Auftragsordner probe: {size} Zeichen"
        self.assertIn(line, lines)
        self.assertNotIn(f"Auftragsordner probe: {size + 1000} Zeichen", lines)
        self.assertEqual(lines.index(line), len(lines) - 2, out)
        self.assertLess(lines.index(self.nur_warnungen(out)[0]), lines.index(line))
        self.assertGreater(size, 4300 + len("[ki]\nname = 'ix1'\n"))

    def test_stand_sichern_haelt_bei_zu_langem_stand(self):
        self.create()
        stand = self.data / "probe/stand.md"
        stand.write_text(stand.read_text() + "x" * 5000)
        before = self.git(self.data, "rev-parse", "HEAD")
        err = self.halt("stand-sichern", "probe", "zu lang")
        self.assertIn("probe/stand.md:", err)
        self.assertEqual(self.git(self.data, "rev-parse", "HEAD"), before)

    def test_readme_nennt_nur_warnung_und_ordnergroesse(self):
        for name in ("README.md", "README.en.md"):
            lines = (SCRIPT.parent / name).read_text().splitlines()
            for task in ("einlesen", "stand-sichern"):
                row = next(l for l in lines if l.startswith(f"| `{task}` |"))
                self.assertIn("`abweichungen.md`", row, (name, task))
                self.assertIn("`betrieb.md`", row, (name, task))
            row = next(l for l in lines if l.startswith("| `stand-sichern` |"))
            self.assertIn("Auftragsordner" if name == "README.md" else "job folder",
                          row, name)

    def test_readme_nennt_verworfen(self):
        for name in ("README.md", "README.en.md"):
            lines = (SCRIPT.parent / name).read_text().splitlines()
            row = next(l for l in lines if "`bau-entfernen`" in l)
            self.assertIn("`--verworfen PATCHDATEI`", row, name)
            self.assertIn("`git format-patch`", row, name)

    def test_readme_nennt_offen_und_form(self):
        for name in ("README.md", "README.en.md"):
            text = (SCRIPT.parent / name).read_text()
            self.assertIn("| `offen` |", text, name)
            self.assertIn("Ohne Antwort:", text, name)


class MaterializeMuster(unittest.TestCase):
    def test_flow_limits_schwellen(self):
        with open(SCRIPT.parent / "muster/materialize.toml", "rb") as f:
            limits = tomllib.load(f)["flow_limits"]
        self.assertEqual(limits.get("named_files_justify"), 15)
        self.assertEqual(limits.get("named_files_split"), 21)
        self.assertEqual(limits.get("changes_rounds"), 2)

    def test_aufrufgrenze_traegt_korrekturrunden_und_cut(self):
        with open(SCRIPT.parent / "muster/materialize.toml", "rb") as f:
            muster = tomllib.load(f)
        self.assertIn("max_agent_calls", muster.get("limits", {}))
        self.assertIn("changes_rounds", muster.get("flow_limits", {}))
        runden = muster["flow_limits"]["changes_rounds"]
        untergrenze = 2 + 2 * runden + 4
        self.assertGreaterEqual(muster["limits"]["max_agent_calls"], untergrenze)


if __name__ == "__main__":
    unittest.main()
