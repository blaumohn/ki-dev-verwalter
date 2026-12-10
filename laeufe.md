# Läufe: Urteile

Gilt für alle Verwalter (regeln.md, Regel 9). Handgriffe in handgriffe.md. Höchstens 3 000 Zeichen (`wc -m`); nur Geltendes. Voll heißt falsch geschnitten: teilen, nicht kürzen (Mensch 2.12.).

## Urteile

- Pause des Menschen („kein neuer Lauf bis Bescheid“): auch kein Fortsetzen und kein Neustart nach rotem Ende; ein laufender Lauf endet regulär, außer der Mensch sagt Stopp (Mensch 3.12.).
- Wartet ein Lauf auf eine fremde Anfragegrenze (etwa GitHub 60 je Stunde), ist das ein Fehler im Verfahren: Ursache klären und beheben, nicht abwarten. Tests ohne Netz, aus lokalem Cache oder lokalen Repos (Mensch 3.12., 4.12.).
- Transkripte: `ki-dev session utterances` nicht verwenden (in Entwicklung, kann falsch liegen); direkt in den Dateien suchen und Fundstellen dort prüfen (Mensch 3.12.).
- Den Ist-Stand eines Themas erklärt der Verwalter selbst, mit Verweisen auf Programmtext; Fable nur für Rat (Mensch 3.12.).

## Ablage

- Ein Vorgang liegt im bd des Repos, dessen Dateien er ändert; ein Befund im bd des Repos, in dem seine Ursache liegt.
- Befund melden: `./aufgabe befund-melden TITEL DATEI --repo REPO`; ohne `--repo` ins ki-dev-Repo.
- Keinen Vorgang in ein zweites bd kopieren; dort steht höchstens ein Verweis mit voller ID (das Präfix nennt das Repo, etwa `ki-dev-ablauf-gi1u`).
- Warten über die Repo-Grenze als external-Abhängigkeit: im wartenden Repo `bd config set external_projects.<projekt> <pfad>` (Projektname klein geschrieben), dann `bd dep add <id> external:<projekt>:<fähigkeit>`. Im anderen Repo bekommt der liefernde Vorgang das Label `export:<fähigkeit>`; nach dem Schließen dort `bd ship <fähigkeit>`.
