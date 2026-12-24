[Deutsch](README.md)

# ki-dev-verwalter

**A thin layer on top of [ki-dev](https://github.com/blaumohn/ki-dev):**
an AI agent (Claude Code) works as the manager ("Verwalter"). It writes
issues and profiles, starts ki-dev runs, answers halts and checks the
result. The code is written by ki-dev, not by the manager.

<pre>
 Human       sets goals and rules, accepts the work, pushes
    │
 Manager     this repo: rules and the script ./aufgabe
    │
 ki-dev      one run per issue: flow, gates, limits, handoffs
</pre>

Everything the manager does, a human can do as well: run `ki-dev …` on
the command line. The manager only takes over the repetition.

The rules, the script's commands and its messages are in German.

## Glossary

The German terms below appear in the rules and in the script.

- **Vorgang** (issue): an entry in bd (Beads) with description, design
  and acceptance criteria. A run works on exactly one issue.
- **Halt**: ki-dev stops a run and waits for an answer. A task of the
  script also ends with `HALT:` when a check fails.
- **Auftrag** (job): a folder in the data folder for one target repo,
  with `stand.md`, profiles and worktrees. Its name is the prefix of its
  runs.
- **Lauf** (run): one ki-dev run for one issue, named
  `<präfix>-<m|i|r…>-<n>`; the letter names the flow.
- **Bau** (build): a worktree (`git worktree`) with branch `bau-<k>` off
  the target branch, in which a run works.
- **Zielzweig** (target branch): the branch in the target repo that
  receives the results of the runs.
- **Profil** (profile): a TOML file per run, created from `muster/`:
  models, limits, tests.
- **Ablauf** (flow): the kind of a ki-dev run with its own steps:
  `materialize`, `implement` or `investigate`.

## Status: transitional

The script `./aufgabe` bridges steps that ki-dev does not yet carry
itself. Each of them is meant to move into ki-dev and will then be
removed here. The rules and handling notes in this repo come from daily
use; they show where ki-dev still gets in the way.

| Task in the script | How |
|---|---|
| `auftrag-anlegen` | own work: job folder, target branch and worktree via `git worktree` (see Getting started) |
| `verwalter-starten` | starts `claude --model <opus> --effort <aufwand>` with the values from `modelle.toml`, sub-agents blocked |
| `einlesen` | prints rules, one line per card naming the task that shows it, and state; before that, warnings for files at 85 % of their limit or more, also for the job's `abweichungen.md` and `betrieb.md`, never stops because of lengths |
| `lauf-starten`, `lauf-status`, `lauf-zeile` | call `ki-dev -f <flow> start` and `status`; `lauf-starten` (also with `--trocken`) and `lauf-status` then show the card Lauf-Schleife; for implement, `lauf-starten` halts if the build's HEAD is not on the target branch; like `bau-anlegen`, it halts (any flow) below 2 GiB of free space (run folder or order folder; the message names fstrim as the first way out) |
| `einrichtung-pruefen`, `vorgang-pruefen` | call `bd` |
| `vorgang-pruefen`, `lauf-starten` (implement only) | call `python -m ki_dev.source_citations` of the active ki-dev installation (source citations) |
| `vorgang-pruefen REPO VORGANG ABLAUF`, `lauf-starten` | check the form of acceptance_criteria with `ki_dev.review_decision.criteria_form_problems` and the flow's `criteria_markers` of the active runtime; flow without markers: no check; runtime not callable: only the notice „Kriterienform ungeprüft“ |
| `profil-anlegen`, `bau-anlegen`, `bau-entfernen` | own work: profile from `muster/`, working copy via `git worktree`, `bau-anlegen` halts below 2 GiB of free space (message names fstrim); `profil-anlegen` then shows the card ki-dev führt; `bau-entfernen` halts on work missing from the target branch, except with `--verworfen PATCHDATEI` (only on the human's word): then every open commit must appear as a `From <sha>` line of `git format-patch` in the patch file, which lies under the job folder, not under the build |
| `kontingent` | reads the latest quota reading from the ki-dev run data (`$XDG_STATE_HOME/ki-dev/runs/*/*/quota/*.json`, fallback `~/.local/state/ki-dev/runs/*/*/quota/*.json`) |
| `laeufe` | reads the run locks (`runs/*/.<run>.lock`, held by a live process) and calls `ki-dev build-status` for the build lock |
| `offen` | own work: lists the open questions to the human from `stand.md` of all jobs, each with job and fallback choice; exits with 1 if a question lacks its fallback choice |
| `bereit` | own work, before a question to the human: `bereit A` lists from `ki-dev runs` the job's runs that are halted and not waiting for the human, and finished runs whose build `A/bau-<k>` still exists (read the result, `bau-entfernen`); a question under “Wartet auf den Menschen” applies to a run if it contains its ID; runs whose `last` is older than 12 hours (`KI_DEV_VERWALTER_BEREIT_STUNDEN` overrides the limit, positive integer) only appear in the count line “N ältere Läufe ausgeblendet” without exit 1, a run without a readable `last` appears; exits with 1 if there are ready runs; halts if `ki-dev runs` cannot be queried |
| `stand-sichern` | own work: checks lengths (warns from 85 % of the limit, stops above 100 %; only warns for `abweichungen.md` and `betrieb.md`), prints the character count of the job folder (`*.md` and `profil-*.toml` directly in it), warns about questions removed from „Wartet auf den Menschen“ since the last commit, commits in the data folder |
| `befund-melden` | calls `bd create` with label `verwalter-befund` in the bd of `--repo` or ki-dev; each `--quelle` (required, repeatable) ends up in `metadata.handoff.source_refs` |
| `transkript` | calls `ki-dev session transcript`, stored in `<job>/daten/sitzungen` |

## Requirements

- ki-dev from GitHub `main` as of 22 Dec 2026 (for `ki-dev build-status`
  and the run locks), set up at `~/.local/bin/ki-dev`
- bd (Beads) comes with the ki-dev setup, in the version that knows
  `lint.max-chars`
- a bd store in the target repo (`bd init`)
- `.ki-dev/config.toml` in the target repo, checked in or via
  `vorlage-bau` in the job folder (created by `auftrag-anlegen`)
- git, Python 3.11 or later, Claude Code (`claude`)
- Linux or macOS: `aufgabe` uses `fcntl`, Windows does not work
- Cost: a run may cost up to `max_claude_cost_usd` of its pattern in
  `muster/` (materialize and implement 15 USD, investigate 10 USD), plus
  Claude quota

The limits and `[[tests]]` in `muster/implement.toml` are examples from
ki-dev; adapt them per target repo.

## Getting started

```sh
git clone <this repo> ki-dev-verwalter   # next to the ki-dev folder
cd ki-dev-verwalter
./aufgabe                                # all tasks and the order of a run
./aufgabe auftrag-anlegen NAME /path/to/target-repo ki-dev-ziel-NAME
./aufgabe verwalter-starten NAME
```

`auftrag-anlegen` creates the job folder with `stand.md`, the target
branch off HEAD of the main folder if it is missing (`main`, `master`
and `dev` are blocked), and the worktree `<job>/ziel`. If
`.ki-dev/config.toml` is missing there, it copies `vorlage/bau` to
`<job>/vorlage-bau` and adds `.ki-dev/` to `.git/info/exclude` of the
target repo. It does not change files in the main folder; it lists what
is missing there. The target repo needs a bd store
and, in `.beads/config.yaml`, length limits for the fields of an issue:

```yaml
lint:
    max-chars:
        description: 4000
        design: 4000
        acceptance_criteria: 2000
        notes: 600
```

Questions to the human live in `<job>/stand.md` under
„## Wartet auf den Menschen“, one item „- …“ per question. In the same
item, usually as an indented continuation line, the fallback choice
follows the marker „Ohne Antwort:“: what the manager does if no answer
comes. `./aufgabe offen` lists all questions of all jobs in one place.

```markdown
## Wartet auf den Menschen

- Soll der Zielzweig neu ab main beginnen?
  Ohne Antwort: Der Verwalter arbeitet auf dem bestehenden Zielzweig weiter.
```

`verwalter-starten` starts Claude Code in this folder, without
sub-agents. The manager first reads rules and state
(`./aufgabe einlesen NAME`) and changes nothing until you confirm.

Every task except `verwalter-starten`, inside a Claude session, first
checks model and effort of that session. If they differ from `opus` and
`aufwand` in `modelle.toml`, the task ends with `HALT:`.

Switching models: change the line `opus` (or `fable`, `aufwand`) in
`modelle.toml`. The script, new profiles from `muster/` and the tests read
the names from there; existing profiles stay as they are.

## Where issues live

An issue lives in the bd of the repo whose files it changes, a finding in
the bd of the repo where its cause lies. Instead of a copy, a second bd
holds at most a reference with the full ID.

```sh
./aufgabe befund-melden TITLE FILE --quelle SOURCE --repo /path/to/repo   # without --repo: ki-dev; --quelle → metadata.handoff.source_refs
```

Waiting across repos uses the dependency
`external:<project>:<capability>`. Setup and steps (in German):
[laeufe.md](laeufe.md), section Ablage.

## What lives where

| Place | Content |
|---|---|
| `aufgabe` | the script; without arguments it lists all tasks |
| `modelle.toml` | single source of the model names (`opus`, `fable`) and the effort for manager and templates |
| `regeln.md` | rules for every manager |
| `karten/` | rule sections from `regeln.md` that are read one at a time; one limit per card; `./aufgabe` prints each in its step |
| `laeufe.md`, `handgriffe.md` | judgements and handling notes from use |
| `muster/` | profiles per flow: `materialize`, `implement`, `investigate` |
| `vorlage/` | starting point for the data folder, `stand.md` and builds |
| `.local/var/verwalter/` | data folder: jobs and state, **private** |
| `.beads/` | bd setup: `config.yaml` (length limits), hooks, `metadata.json` (database name, `project_id`); the issues themselves are not checked in |

The data folder is a Git repo of its own and listed in `.gitignore`: it
is never pushed with this repo. Per job it holds a folder with
`stand.md`, profiles and the worktrees of the target repo. Other
location: `KI_DEV_VERWALTER_DATEN=/path`, for example
`$XDG_STATE_HOME/ki-dev-verwalter`. If ki-dev is not in the neighbouring
folder: `KI_DEV_REPO=/path/to/ki-dev` (only for `befund-melden`
without `--repo` and for `transkript`). For the session check, the
script looks for the session's raw file under `CLAUDE_CONFIG_DIR`
(default `~/.claude`) and waits for it up to
`KI_DEV_VERWALTER_SITZUNG_WARTEN` seconds (default 15).

Short ids (`→ xwn7`) point to issues in the bd of ki-dev or of this
repo. This bd data is not published. Decisions of the human are cited
by date (`Mensch 2.12.`).

## Tests

```sh
python3 -m unittest discover tests
```

The tests need neither ki-dev nor network access; bd is replaced by a stub.

## License

MIT, see [LICENSE](LICENSE).
