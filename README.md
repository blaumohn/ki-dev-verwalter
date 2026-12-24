[English](README.en.md)

# ki-dev-verwalter

**Eine dünne Schicht über [ki-dev](https://github.com/blaumohn/ki-dev):**
Ein KI-Agent (Claude Code) arbeitet als Verwalter. Er schreibt Vorgänge
und Profile, startet ki-dev-Läufe, beantwortet Halte und prüft das
Ergebnis. Den Code schreibt ki-dev, nicht der Verwalter.

<pre>
 Mensch      setzt Ziele und Regeln, nimmt ab, lädt hoch
    │
 Verwalter   dieses Repo: Regeln und das Skript ./aufgabe
    │
 ki-dev      ein Lauf je Vorgang: Ablauf, Tore, Grenzen, Übergaben
</pre>

Alles, was der Verwalter tut, kann auch ein Mensch tun: `ki-dev …` in
der Befehlszeile ausführen. Der Verwalter nimmt nur die Wiederholung ab.

## Glossar

- **Vorgang**: ein Eintrag in bd (Beads) mit Beschreibung, Entwurf und
  Abnahmekriterien. Ein Lauf arbeitet genau einen Vorgang ab.
- **Halt**: ki-dev hält einen Lauf an und wartet auf eine Antwort.
  Auch eine Aufgabe des Skripts endet mit `HALT:`, wenn eine Prüfung
  fehlschlägt.
- **Auftrag**: ein Ordner im Datenordner für ein Ziel-Repo, mit
  `stand.md`, Profilen und Arbeitsbäumen. Sein Name ist der Präfix
  seiner Läufe.
- **Lauf**: ein ki-dev-Lauf für einen Vorgang, benannt
  `<präfix>-<m|i|r…>-<n>`; der Buchstabe nennt den Ablauf.
- **Bau**: ein Arbeitsbaum (`git worktree`) mit Branch `bau-<k>` ab dem
  Zielzweig, in dem ein Lauf arbeitet.
- **Zielzweig**: der Branch im Ziel-Repo, in den die Ergebnisse der
  Läufe kommen.
- **Profil**: eine TOML-Datei je Lauf, angelegt aus `muster/`: Modelle,
  Grenzen, Tests.
- **Ablauf**: die Art eines ki-dev-Laufs mit eigenen Schritten:
  `materialize`, `implement` oder `investigate`.

## Stand: Übergang

Das Skript `./aufgabe` überbrückt Handgriffe, die ki-dev noch nicht
selbst trägt. Jeder davon soll in ki-dev eingebaut werden und fällt dann
hier weg. Die Regeln und Handgriffe in diesem Repo stammen aus dem
täglichen Betrieb; sie zeigen, wo ki-dev in der Verwendung noch hakt.

| Aufgabe im Skript | Weg |
|---|---|
| `auftrag-anlegen` | eigene Arbeit: Auftragsordner, Zielzweig und Arbeitsbaum mit `git worktree` (siehe Anfangen) |
| `verwalter-starten` | startet `claude --model <opus> --effort <aufwand>` mit den Werten aus `modelle.toml`, Unter-Agenten gesperrt |
| `einlesen` | gibt Regeln, je Karte eine Zeile mit der Aufgabe, die sie zeigt, und Stand aus; davor Warnungen für Dateien ab 85 % ihrer Grenze, auch für `abweichungen.md` und `betrieb.md` des Auftrags, hält nie wegen Längen |
| `lauf-starten`, `lauf-status`, `lauf-zeile` | rufen `ki-dev -f <ablauf> start` und `status` auf; `lauf-starten` (auch mit `--trocken`) und `lauf-status` zeigen danach die Karte Lauf-Schleife; `lauf-starten` hält bei implement, wenn HEAD des Baus nicht auf dem Zielzweig liegt; wie `bau-anlegen` hält es (bei jedem Ablauf) unter 2 GiB freiem Platz (Laufordner oder Auftragsordner; die Meldung nennt fstrim als ersten Ausweg) |
| `einrichtung-pruefen`, `vorgang-pruefen` | rufen `bd` auf |
| `vorgang-pruefen`, `lauf-starten` (nur implement) | rufen `python -m ki_dev.source_citations` der aktiven ki-dev-Installation auf (Quellenverweise) |
| `vorgang-pruefen REPO VORGANG ABLAUF`, `lauf-starten` | prüfen die Form von acceptance_criteria mit `ki_dev.review_decision.criteria_form_problems` und den `criteria_markers` des Ablaufs der aktiven Runtime; Ablauf ohne Marken: keine Prüfung; Runtime nicht aufrufbar: nur Hinweis „Kriterienform ungeprüft“ |
| `profil-anlegen`, `bau-anlegen`, `bau-entfernen` | eigene Arbeit: Profil aus `muster/`, Arbeitskopie mit `git worktree`, `bau-anlegen` hält unter 2 GiB freiem Platz (Meldung nennt fstrim); `profil-anlegen` zeigt danach die Karte ki-dev führt; `bau-entfernen` hält bei Arbeit, die dem Zielzweig fehlt, außer mit `--verworfen PATCHDATEI` (nur nach Wort des Menschen): dann muss jeder offene Commit als `From <sha>`-Zeile von `git format-patch` in der Patchdatei stehen, die unter dem Auftragsordner, nicht unter dem Bau liegt |
| `kontingent` | liest den jüngsten Kontingent-Messwert aus den ki-dev-Laufdaten (`$XDG_STATE_HOME/ki-dev/runs/*/*/quota/*.json`, ersatzweise `~/.local/state/ki-dev/runs/*/*/quota/*.json`) |
| `laeufe` | liest die Laufsperren (`runs/*/.<lauf>.lock`, gehalten von einem lebenden Prozess) und ruft `ki-dev build-status` für die Bausperre auf |
| `offen` | eigene Arbeit: listet die offenen Fragen an den Menschen aus `stand.md` aller Aufträge, je mit Auftrag und Ersatzwahl; endet mit Exit 1, wenn einer Frage die Ersatzwahl fehlt |
| `bereit` | eigene Arbeit, vor einer Frage an den Menschen: `bereit A` nennt aus `ki-dev runs` die Läufe des Auftrags, die halten und nicht auf den Menschen warten, und fertige Läufe, deren Bau `A/bau-<k>` noch besteht (Ergebnis lesen, `bau-entfernen`); eine Frage unter „Wartet auf den Menschen“ gilt für einen Lauf, wenn sie seine ID enthält; Läufe, deren `last` älter als 12 Stunden ist (`KI_DEV_VERWALTER_BEREIT_STUNDEN` überschreibt die Grenze, positive ganze Zahl), erscheinen nur in der Zählzeile „N ältere Läufe ausgeblendet“ ohne Exit 1, ein Lauf ohne lesbares `last` erscheint; endet mit Exit 1, wenn es bereite Läufe gibt; hält, wenn `ki-dev runs` nicht abfragbar ist |
| `stand-sichern` | eigene Arbeit: prüft Längen (warnt ab 85 % der Grenze, hält über 100 %; für `abweichungen.md` und `betrieb.md` nur Warnung), nennt die Zeichenzahl des Auftragsordners (`*.md` und `profil-*.toml` direkt darin), warnt vor Fragen, die seit dem letzten Commit aus „Wartet auf den Menschen“ verschwunden sind, committet im Datenordner |
| `befund-melden` | ruft `bd create` mit Label `verwalter-befund` im bd von `--repo` oder ki-dev auf; jede `--quelle` (Pflicht, wiederholbar) landet in `metadata.handoff.source_refs` |
| `transkript` | ruft `ki-dev session transcript` auf, Ablage in `<Auftrag>/daten/sitzungen` |

## Voraussetzungen

- ki-dev von GitHub `main` ab 22.12.2026 (für `ki-dev build-status`
  und die Laufsperren), eingerichtet unter `~/.local/bin/ki-dev`
- bd (Beads) kommt mit der ki-dev-Einrichtung, in der Fassung, die
  `lint.max-chars` kennt
- ein bd-Speicher im Ziel-Repo (`bd init`)
- `.ki-dev/config.toml` im Ziel-Repo, eingecheckt oder über
  `vorlage-bau` im Auftragsordner (legt `auftrag-anlegen` an)
- git, Python ab 3.11, Claude Code (`claude`)
- Linux oder macOS: `aufgabe` nutzt `fcntl`, Windows geht nicht
- Kosten: ein Lauf darf bis `max_claude_cost_usd` aus seinem Muster in
  `muster/` kosten (materialize und implement 15 USD, investigate
  10 USD), dazu Claude-Kontingent

Die Grenzwerte und `[[tests]]` in `muster/implement.toml` sind Beispiele
aus ki-dev; sie sind je Ziel-Repo anzupassen.

## Anfangen

```sh
git clone <dieses Repo> ki-dev-verwalter   # neben den Ordner ki-dev
cd ki-dev-verwalter
./aufgabe                                  # alle Aufgaben und die Reihenfolge eines Laufs
./aufgabe auftrag-anlegen NAME /pfad/zum/ziel-repo ki-dev-ziel-NAME
./aufgabe verwalter-starten NAME
```

`auftrag-anlegen` legt den Auftragsordner mit `stand.md` an, dazu den
Zielzweig ab HEAD des Hauptordners, wenn er fehlt (`main`, `master` und
`dev` sind gesperrt), und den Arbeitsbaum `<Auftrag>/ziel`. Fehlt dort
`.ki-dev/config.toml`, kopiert es `vorlage/bau` nach
`<Auftrag>/vorlage-bau` und trägt `.ki-dev/` in `.git/info/exclude` des
Ziel-Repos ein. Dateien im Hauptordner ändert es nicht; was dort fehlt,
nennt es am Ende. Das Ziel-Repo braucht einen
bd-Speicher und in `.beads/config.yaml` Längengrenzen für die Felder
eines Vorgangs:

```yaml
lint:
    max-chars:
        description: 4000
        design: 4000
        acceptance_criteria: 2000
        notes: 600
```

Fragen an den Menschen stehen in `<Auftrag>/stand.md` unter
„## Wartet auf den Menschen“, je Frage ein Punkt „- …“. Im selben Punkt,
üblich als eingerückte Folgezeile, steht hinter „Ohne Antwort:“ die
Ersatzwahl: was der Verwalter tut, wenn keine Antwort kommt.
`./aufgabe offen` listet alle Fragen aller Aufträge an einer Stelle.

```markdown
## Wartet auf den Menschen

- Soll der Zielzweig neu ab main beginnen?
  Ohne Antwort: Der Verwalter arbeitet auf dem bestehenden Zielzweig weiter.
```

`verwalter-starten` startet Claude Code in diesem Ordner, ohne
Unter-Agenten. Der Verwalter liest zuerst Regeln und Stand
(`./aufgabe einlesen NAME`) und ändert nichts, bis du bestätigst.

Jede Aufgabe außer `verwalter-starten` prüft in einer Claude-Sitzung
zuerst Modell und Stärke dieser Sitzung. Weichen sie von `opus` und `aufwand`
in `modelle.toml` ab, endet sie mit `HALT:`.

Modellwechsel: in `modelle.toml` die Zeile `opus` (oder `fable`, `aufwand`)
ändern. Skript, neue Profile aus `muster/` und Tests lesen die Namen von
dort; bestehende Profile bleiben, wie sie sind.

## Wo Vorgänge liegen

Ein Vorgang liegt im bd des Repos, dessen Dateien er ändert, ein Befund
im bd des Repos seiner Ursache. Statt einer Kopie steht in einem zweiten
bd höchstens ein Verweis mit voller ID.

```sh
./aufgabe befund-melden TITEL DATEI --quelle QUELLE --repo /pfad/zum/repo   # ohne --repo: ki-dev; --quelle → metadata.handoff.source_refs
```

Gewartet wird über die Repo-Grenze mit der Abhängigkeit
`external:<projekt>:<fähigkeit>`. Einrichtung und Schritte:
[laeufe.md](laeufe.md), Abschnitt Ablage.

## Was wo liegt

| Ort | Inhalt |
|---|---|
| `aufgabe` | das Skript; ohne Argument zeigt es alle Aufgaben |
| `modelle.toml` | einzige Quelle der Modellnamen (`opus`, `fable`) und des Aufwands für Verwalter und Muster |
| `regeln.md` | Regeln für jeden Verwalter |
| `karten/` | Regelabschnitte aus `regeln.md`, die einzeln gelesen werden; je Karte eine Grenze; gibt `./aufgabe` in ihrem Schritt aus |
| `laeufe.md`, `handgriffe.md` | Urteile und Handgriffe aus dem Betrieb |
| `muster/` | Profile je Ablauf: `materialize`, `implement`, `investigate` |
| `vorlage/` | Anfang für Datenordner, `stand.md` und Bau |
| `.local/var/verwalter/` | Datenordner: Aufträge und Stand, **privat** |
| `.beads/` | Einrichtung von bd: `config.yaml` (Längengrenzen), Hooks, `metadata.json` (Datenbankname, `project_id`); die Vorgänge selbst sind nicht eingecheckt |

Der Datenordner ist ein eigenes Git-Repo und steht in `.gitignore`: Er
wird nie mit diesem Repo hochgeladen. Je Auftrag enthält er einen Ordner
mit `stand.md`, Profilen und den Arbeitsbäumen des Ziel-Repos. Anderer
Ort: `KI_DEV_VERWALTER_DATEN=/pfad`, zum Beispiel
`$XDG_STATE_HOME/ki-dev-verwalter`. Liegt ki-dev nicht im Nachbarordner:
`KI_DEV_REPO=/pfad/zu/ki-dev` (nur für `befund-melden`
ohne `--repo` und für `transkript`). Die Rohdatei der Sitzung für die
Sitzungsprüfung sucht das Skript unter `CLAUDE_CONFIG_DIR` (Standard
`~/.claude`) und wartet auf sie bis zu `KI_DEV_VERWALTER_SITZUNG_WARTEN`
Sekunden (Standard 15).

Kurzkennungen (`→ xwn7`) zeigen auf Vorgänge im bd von ki-dev oder
dieses Repos. Diese bd-Daten werden nicht veröffentlicht. Vorgaben des
Menschen sind mit Datum genannt (`Mensch 2.12.`).

## Tests

```sh
python3 -m unittest discover tests
```

Die Tests brauchen weder ki-dev noch Netz; bd ersetzt eine Attrappe.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
