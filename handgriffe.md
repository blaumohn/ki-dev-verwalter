# Handgriffe zu ki-dev-Läufen

Gilt für alle Verwalter (regeln.md, Regel 9); Urteile in laeufe.md. Höchstens 3 000 Zeichen (`wc -m`); nur Geltendes. Voll heißt falsch geschnitten: teilen, nicht kürzen.

- `resume` immer mit run_in_background, nie mit nohup (endet mit der Shell).
- Halt: Text unter `<Laufdaten>/inbox/`; Bedeutung der Antworten unter `[phase.hint.*]` in `…/site-packages/ki_dev/flow/<ablauf>.toml` nachlesen. Form `--answer '{"event": "correct"}'`; nach einer Änderung am Vorgang zusätzlich `--accept-beads <Hash aus der Fehlermeldung>`. Nach `escalation.changes_rounds_exhausted`: `{"event":"answer"}`; danach Status lesen, oft läuft der Lauf damit schon durch (gak-i84527-1), sonst `correct`.
- Ein angehaltener Lauf lässt sich nur mit seiner Startversion fortsetzen: `~/.local/share/ki-dev/versions/<ID>/venv/bin/ki-dev` (→ mloz.3.1).
- Container-Skript immer über `~/.local/share/ki-dev/current/agent-container/…`.
- Folgelauf auf demselben Bau: HEAD nach einem Lauf ist „ki-dev: Review-Arbeitsstand“ (auch bei hängendem Lauf; Laufdaten worktree-turns/op-*.json, Feld head). Arbeit als Patch sichern, Bau auf die Basis zurücksetzen; soll der Folgelauf sie nutzen: Patch nach .ki-dev/, im design „zuerst anwenden“ (gak-i845352-2). `resume` übernimmt keine geänderten Tests: neuer Lauf.
- Übergabe an den Umsetzer höchstens 5 000 Zeichen; die Korrekturübergabe hat etwa 1 700 mehr. Prüfliste kurz, längere Prüfungen als Skript-Datei (→ 98xd).
- Prüfskripte: neue Dateien des Umsetzers nur mit `git grep --untracked`; Probe am alten Code rot, Gegenprobe mit kurzer Handänderung, danach `git checkout`.
- materialize macht design oft zu lang: danach `./aufgabe vorgang-pruefen`, ganze Abschnitte wortgleich verschieben, Kriterien nie anfassen (→ xwn7).
- Legt der Umsetzer einen neuen Test an oder verlangt ein Kriterium einen Bericht oder vollen Lauf: dafür eine eigene Prüfung ins Profil. Sonst fordert der Prüfer sie mit erfundenem Namen per --preflight-args an, jede Antwort wird abgelehnt, der Lauf hängt (gak-i84554-1, gak-i845352-2).
- Nie `git worktree` im Container verlangen: Dort fehlen die anderen Arbeitsbäume, Aufräumen löscht ihre Einträge im Haupt-.git (gak-i84527-1, ziel). Vergleichsstand mit `git archive`. Wiederherstellen: Ordner `.git/worktrees/<name>` mit gitdir, commondir (`../..`), HEAD, dann `git -C <baum> reset -q`.
- Felder eines Vorgangs ergänzen: JSON in eine Datei (`bd show --json > f`) und mit Python lesen, nie über `echo` (zsh deutet `\n`, jq scheitert, das Feld wird leer überschrieben); danach Felder prüfen. Frühere Fassung: `bd history <id> --json`.
- Neue Vorgänge: Kriterien brauchen einen Fall mit `[error]` oder ein nummeriertes Kriterium `N. [error] entfällt: Grund` (sonst bricht der Start ab). Keine Angaben im Commit-Text verlangen: Den legt das Profil fest; Listen und Zahlen gehören in den Abschlussbericht.
- `approve` nach Änderung am Vorgang prüft erneut (run_bead_changed); ein zweites ohne Änderung übernimmt (gak-imtg2-1).
