# Runtime, Agent-Images, Modellserver

Gilt für alle Verwalter (regeln.md, Regel 9). Wer eine Zeile ändert, committet sofort. Höchstens 3 000 Zeichen (`wc -m`); nur Geltendes. Voll heißt falsch geschnitten: teilen, nicht kürzen.

## Runtime (`~/.local/bin/ki-dev`, `~/.local/share/ki-dev`)

- Besitzer: der Mensch, bis er einen Auftrag benennt. Nur der Besitzer baut neu.
- Vor jedem Start: `pgrep -fl 'setup-runtime|agent-container build'` leer.
- Aktive Runtime nicht aufschreiben, sondern abfragen: `readlink ~/.local/share/ki-dev/current`.

## Agent-Images

- Standard-Image: bauen nur der Besitzer der Runtime.
- Abgeleitete Images je Auftrag hier eintragen: Name, Grundlage, Besitzer, Wahl über `KI_DEV_AGENT_IMAGE`. Nach neuem Standard-Image neu bauen.
