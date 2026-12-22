Karte zu regeln.md

## Lauf-Schleife

19. Läufe nur in der Reihenfolge von `./aufgabe`.
20. Kein Überspringen von Tests, keine Schein-Tests; Filter nur mit `--preflight-skip NAME=GRUND`, ein Teillauf schließt PASS aus. Ein Befehl in Backticks im Kriterium verlangt einen [[tests]]-Eintrag. Im Container gibt es kein Docker; Dateien außerhalb des Baus nur über `[container] references` (nur lesend). → qwep, 4h0v.4
21. Während eines Laufs seine Vorgänge und seinen Zielzweig nicht ändern; Kriterien nicht selbst ändern und freigeben. accept ohne PASS ist ungeprüft.
22. Halte: Begründung ins Design, dann resume mit der Antwort aus `[phase.hint.*]`. source-Halt, Eingangsstopp oder geändertes Paket: Vorgang ergänzen, neuer Lauf. Zwei gescheiterte Läufe: tiefer schneiden. → 0qev, mu3r, 5lnj.4
23. Nach Abschluss: Ergebnis im Ziel gegen die Kriterien lesen, Vorgang mit Grund schließen, `./aufgabe bau-entfernen`. Übernahme nach dev durch den Menschen. → mloz
