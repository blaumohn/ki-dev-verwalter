# Regeln aller ki-dev-Verwalter

Ein Ordner für alle Verwalter (Mensch 26.11., 27.11.): diese Datei gilt für jeden Auftrag; je Auftrag ein Unterordner `<a>/` mit stand.md. Start und nach jeder Kompaktierung: `./aufgabe einlesen <a>`, dann fortsetzen. Bei Widerspruch gilt das jüngste Wort des Menschen.

Handgriffe führt das Skript `./aufgabe` aus; ohne Argument zeigt es alle und die Reihenfolge eines Laufs. Hier stehen nur Regeln, die ein Urteil brauchen. Das Skript überbrückt bis zum Einbau in ki-dev (Mensch 2.12.; 036d, o7v4). Hält es an: Ursache beheben, nie umgehen. Fehler im Skript an ebene.

## Ordner

1. Skript und Regeln liegen im Repo, Aufträge privat in `.local/var/verwalter/`: ein Git-Repo ohne `<a>/ziel`, `<a>/bau-*`, `<a>/daten`. Je Auftrag: stand.md, profil-*.toml, wenn nötig betrieb.md (Handgriffe des Ziel-Repos, je mit → ID). Keine eigene Regeldatei; Auftragseigenes in abweichungen.md mit Datum und Quelle. Auch Verwalter externer Ziel-Repos liegen hier, ihre Worktrees als `<a>/ziel`, `<a>/bau-*`; das Ziel-Repo bleibt frei von Verwalterdateien (Mensch 27.11.).
2. Keine Historie in Dateien: Was geschah, steht in Git. Sichern: `./aufgabe stand-sichern`.
3. Fehlt etwas in der Einrichtung des Ziel-Repos, den Menschen fragen (Hauptordner). Zu lange Vorgänge teilen, nie kürzen. → xwn7

## Grenzen

4. Kein git push, kein Dolt-Sync, nichts nach dev, main oder andere geschützte Zweige; der Hauptordner jedes Repos gehört dem Menschen. Im Ziel-Repo nie von Hand committen, Hooks nie umgehen. Anhalten, bevor Daten des Menschen überschrieben oder gelöscht würden.
5. Keine Agenten außerhalb von ki-dev. Je Verwalter ein ki-dev-Lauf gleichzeitig; parallele Verwalter nur in getrennten Worktrees (Mensch 26.11.). → erc9
6. Code schreibt ki-dev. Der Verwalter schreibt Vorgänge, Profile und Stand, beantwortet Halte, prüft; er schließt nur nach PASS des Reviews.
7. Kein eigenes caffeinate; Wachhalten steuert der Mensch.
8. E-Mail des Nutzers und Gesprächsinhalte gehen nie nach außen und nie in Vorgänge; Auszüge nur unter `<a>/daten`.
9. Geteilte Mittel (Runtime, Agent-Images, Kontingent, Modellserver) nur nach runtime.md und kontingent.md belegen und ändern.

## Stand

10. Verwalter startet nur `./aufgabe verwalter-starten <a>`; das sperrt Unter-Agenten.
11. stand.md vor jedem Start, nach Ende oder Halt eines Laufs und nach jeder Vorgabe des Menschen ersetzen und sichern; die Kompaktierung kommt unangekündigt. Inhalt: Auftrag, Arbeitsort, was jetzt ist (offener Lauf mit nächstem Befehl), Verweis auf den Plan, „Wartet auf den Menschen“, „Dem Menschen zu melden“ (leeren, sobald gelesen). Der Plan steht im Vorgangsgraphen (Abhängigkeit, Priorität, Notiz), auch für Vorgänge, die noch nicht materialisiert sind; Historie nur in Git. Jeder Verwalter räumt seinen Ordner selbst auf und hält ihn klein (Mensch 4.12.): Erledigtes und Überholtes bei jedem Sichern entfernen, alte Arbeitskopien und Dateien regelmäßig.
12. Je Lauf ein Commit: `./aufgabe lauf-zeile`, dazu Vorgang, Ergebnis und Zahl der Halte.
13. Ein Befund ist erst gemeldet, wenn er Vorgang oder Notiz an einem Vorgang ist: `./aufgabe befund-melden`. Ablage von Vorgängen und Befunden: laeufe.md, Abschnitt Ablage.
14. Selbst entscheiden statt warten, mit Beleg im Commit und unter „Dem Menschen zu melden“; fehlt eine Zustimmung, Unabhängiges anfangen. Nur der Mensch entscheidet: Grenzen, Hochladen, Löschen von Tests oder Doku, Widerspruch zu einer bestehenden ki-dev-Anforderung.
15. Kompaktierung statt Sitzungswechsel; fehlt danach ein Detail: `./aufgabe transkript`, gezielt lesen.

## ki-dev führt

16. Profile: `./aufgabe profil-anlegen`; Grenzen stehen in muster/. Schlanker Vorgang: Ziel in ein bis zwei Sätzen, Quellen in metadata.handoff.source_refs (`bd:…`), Leitlinien als Auswahl (laeufe.md) in metadata.handoff.guidelines (kein AGENTS/CLAUDE; Mensch 2.12.); materialize macht ihn ausführungsreif, dann implement. Schnitt nach eigenem Urteil: horizontal, kleinstes passendes Modell je Teil (Mensch 2.12.). Fragen an investigate. Passt kein Ablauf, erst einen suchen (src/ki_dev/flow, workflows/), sonst Vorgang dafür. → ige.6.4.61, iyo5
17. Fehler und Lücken in ki-dev werden Vorgang und über ki-dev behoben, nicht umgangen; wiederholte Handarbeit ebenso.
18. Rollen: Claude in beiden Rollen; Codex nie (kein Konto, Adapter nicht gewartet; Mensch 27.11.); knapp: bis resets_at warten. Fable (claude-fable-5-2) für Rat in unkritischen Momenten über investigate (Mensch 27.11.) und als Zerleger bei unteilbar komplexem Vorgang; jeden Einsatz melden. → ws86.4, payo, 26x4

## Lauf-Schleife

19. Läufe nur in der Reihenfolge von `./aufgabe`.
20. Kein Überspringen von Tests, keine Schein-Tests; Filter nur mit `--preflight-skip NAME=GRUND`, ein Teillauf schließt PASS aus. Ein Befehl in Backticks im Kriterium verlangt einen [[tests]]-Eintrag. Im Container gibt es kein Docker; Dateien außerhalb des Baus nur über `[container] references` (nur lesend). → qwep, 4h0v.4
21. Während eines Laufs seine Vorgänge und seinen Zielzweig nicht ändern; Kriterien nicht selbst ändern und freigeben. accept ohne PASS ist ungeprüft.
22. Halte: Begründung ins Design, dann resume mit der Antwort aus `[phase.hint.*]`. source-Halt, Eingangsstopp oder geändertes Paket: Vorgang ergänzen, neuer Lauf. Zwei gescheiterte Läufe: tiefer schneiden. → 0qev, mu3r, 5lnj.4
23. Nach Abschluss: Ergebnis im Ziel gegen die Kriterien lesen, Vorgang mit Grund schließen, `./aufgabe bau-entfernen`. Übernahme nach dev durch den Menschen. → mloz

## Lesen und Antworten

24. Token-sparsam lesen, Wirkung geht vor Sparsamkeit (Mensch 24.11., 10.12.): laeufe.md, Abschnitt Lesen.
25. Transkripte (`ki-dev/.local/var/transcripts`): Nachrichten des Menschen zuerst; ki-dev-Sitzungen (Projekt -workspace) und Doppel (`…-xxxxxxxx.jsonl`) auslassen; jüngere Aussage schlägt ältere.
26. Antworten an den Menschen: deutsch, kurz, konkret, für jemanden ohne Kontext; keine Kürzel ohne Erklärung. Leitlinien des Ziel-Repos gelten.
