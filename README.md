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

## Stand: Übergang

Das Skript `./aufgabe` überbrückt Handgriffe, die ki-dev noch nicht
selbst trägt. Jeder davon soll in ki-dev eingebaut werden und fällt dann
hier weg. Die Regeln und Handgriffe in diesem Repo stammen aus dem
täglichen Betrieb; sie zeigen, wo ki-dev in der Verwendung noch hakt.

| Aufgabe im Skript | Weg |
|---|---|
| `lauf-starten`, `lauf-status`, `lauf-zeile` | rufen `ki-dev -f <ablauf> start` und `status` auf |
| `einrichtung-pruefen`, `vorgang-pruefen` | rufen `bd` auf |
| `vorgang-pruefen`, `lauf-starten` (nur implement) | rufen `python -m ki_dev.source_citations` der aktiven ki-dev-Installation auf (Quellenverweise) |
| `profil-anlegen`, `bau-anlegen`, `bau-entfernen` | eigene Arbeit: Profil aus `muster/`, Arbeitskopie mit `git worktree` |
| `kontingent`, `laeufe` | noch an ki-dev vorbei: lesen dessen Laufdaten und die Prozessliste |

## Voraussetzungen

- ki-dev, eingerichtet unter `~/.local/bin/ki-dev`; seine Einrichtung
  bringt bd (Beads) in der Fassung mit, die `lint.max-chars` kennt
- ein bd-Speicher im Ziel-Repo (`bd init`)
- git, Python ab 3.11, Claude Code (`claude`)

## Anfangen

```sh
git clone <dieses Repo> ki-dev-verwalter   # neben den Ordner ki-dev
cd ki-dev-verwalter
./aufgabe                                  # alle Aufgaben und die Reihenfolge eines Laufs
./aufgabe auftrag-anlegen NAME /pfad/zum/ziel-repo ki-dev-ziel-NAME
./aufgabe verwalter-starten NAME
```

`auftrag-anlegen` legt den Auftragsordner mit `stand.md`, den Zielzweig
und einen Arbeitsbaum an. Den Hauptordner des Ziel-Repos ändert es
nicht; was dort fehlt, nennt es am Ende. Das Ziel-Repo braucht einen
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

`verwalter-starten` startet Claude Code in diesem Ordner, ohne
Unter-Agenten. Der Verwalter liest zuerst Regeln und Stand
(`./aufgabe einlesen NAME`) und ändert nichts, bis du bestätigst.

## Wo Vorgänge liegen

Ein Vorgang liegt im bd des Repos, dessen Dateien er ändert, ein Befund
im bd des Repos seiner Ursache. Statt einer Kopie steht in einem zweiten
bd höchstens ein Verweis mit voller ID.

```sh
./aufgabe befund-melden TITEL DATEI --repo /pfad/zum/repo   # ohne --repo: ki-dev
```

Gewartet wird über die Repo-Grenze mit der Abhängigkeit
`external:<projekt>:<fähigkeit>`. Einrichtung und Schritte:
[laeufe.md](laeufe.md), Abschnitt Ablage.

## Was wo liegt

| Ort | Inhalt |
|---|---|
| `aufgabe` | das Skript; ohne Argument zeigt es alle Aufgaben |
| `regeln.md` | Regeln für jeden Verwalter |
| `laeufe.md`, `handgriffe.md` | Urteile und Handgriffe aus dem Betrieb |
| `muster/` | Profile je Ablauf: `materialize`, `implement`, `investigate` |
| `vorlage/` | Anfang für Datenordner, `stand.md` und Bau |
| `.local/var/verwalter/` | Datenordner: Aufträge und Stand, **privat** |

Der Datenordner ist ein eigenes Git-Repo und steht in `.gitignore`: Er
wird nie mit diesem Repo hochgeladen. Je Auftrag enthält er einen Ordner
mit `stand.md`, Profilen und den Arbeitsbäumen des Ziel-Repos. Anderer
Ort: `KI_DEV_VERWALTER_DATEN=/pfad`, zum Beispiel
`$XDG_STATE_HOME/ki-dev-verwalter`. Liegt ki-dev nicht im Nachbarordner:
`KI_DEV_REPO=/pfad/zu/ki-dev` (nur für `befund-melden`
ohne `--repo` und für `transkript`).

Die Regeln nennen Vorgänge von ki-dev mit Kurzkennung (`→ xwn7`) und
Vorgaben mit Datum (`Mensch 2.12.`).

## Tests

```sh
python3 -m unittest discover tests
```

Die Tests brauchen weder ki-dev noch Netz; bd ersetzt eine Attrappe.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
