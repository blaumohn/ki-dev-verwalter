# Kontingent und bd

Gilt für alle Verwalter (regeln.md, Regel 9). Wer eine Zeile ändert, committet sofort. Höchstens 3 000 Zeichen (`wc -m`); nur Geltendes. Voll heißt falsch geschnitten: teilen, nicht kürzen.

## Kontingent

- Quelle: jüngste `quota/*.json` unter `$XDG_STATE_HOME/ki-dev/runs/*/`, ersatzweise `~/.local/state/ki-dev/runs/*/`; anzeigen mit `./aufgabe kontingent`.
- Claude: neue Läufe nur unter 70 % im 5-Stunden-Fenster; bei Knappheit nach Zusage des Menschen.
- Kosten je Lauf: Grenze etwa das Doppelte der Erwartung aus ähnlichen Läufen, Schätzung im Profilkopf. Grenze erreicht: erst Schnitt oder Entwurf prüfen, nicht erhöhen.

## bd von ki-dev

- Jeder Auftrag legt Vorgänge an und schreibt Notizen. Fremde Vorgänge nur nach Zuweisung des Menschen ändern.
