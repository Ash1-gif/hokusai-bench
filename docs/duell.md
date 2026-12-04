# Duell

Zwei Künstler bekommen denselben Bild-Auftrag. Die Seite spielt beide Läufe nebeneinander ab, auf einer gemeinsamen Uhr.

## Warum Aufnahme statt live

Auf einer GPU läuft immer nur ein Modell (harte Regel: nie zwei Modelle gleichzeitig laden). Zwei Modelle parallel würden sich außerdem Speicher und Rechenzeit teilen, und die Zeiten wären nicht mehr vergleichbar. Darum:

1. **Aufnahme beim Lauf:** Jeder MCP-Auftrag (Suiten D und E) schreibt eine Zeitleiste:
   - Der MCP-Server hängt bei jeder Änderung der Leinwand oder der 3D-Bühne eine Zeile an `timeline.jsonl` an (Raster, Palette, letzter Befehl, Frame). Höchstens 600 Zeilen.
   - Die Bridge schreibt in `turns.jsonl`, wann das Modell zu denken beginnt (`think`) und wann seine Antwort da ist (`act`).
   - Der Runner legt beides als `works/<künstler>__<auftrag>__<denken>__<versuch>.timeline.json` ab, auch nach einem Zeitlimit. Die Zeiten sind Sekunden ab Start des Versuchs. In `runs.jsonl` steht der Pfad im Feld `timeline`.
2. **Wiedergabe:** `bench duel` baut eine eigenständige HTML-Seite. Beide Zeitleisten laufen auf derselben Uhr (1×, 4×, 16×, 64×, Schieberegler). Wer auf diesem PC schneller ist, ist zuerst fertig. Am Ende steht das abgegebene Werk.

Mit mehreren Ergebnisordnern lassen sich auch Läufe verschiedener PCs gegeneinander abspielen (z. B. vom Live-Link). Dann misst die Uhr Modell und Hardware zusammen. Die Seite nennt darum das Gerät.

## Fair und ehrlich

- Gezeigt wird immer der **erste Versuch**, nicht der beste. Sonst wäre das Duell ausgesucht.
- Ohne Angabe bekommen beide Seiten denselben Denk-Modus (zuerst „aus“, wie bei `standard`).
- **Blind:** Bis zur Wahl heißen die Seiten „Künstler A“ und „Künstler B“. Erst danach erscheinen Namen, Punkte und Bild-Jury.
- Die Wahl bleibt im Browser (`localStorage`) und zählt **nicht** in die Punkte.
- Ältere Läufe ohne Aufnahme: Die Seite zeigt „keine Aufnahme“ und am Ende das Werk.

## Befehle

```bash
bench duel                                         # mögliche Duelle im neuesten Lauf
bench duel --task canvas.monster_feuer --models gptoss@on,gptoss@off
bench duel lauf1 lauf2 --task scene.rocket --models 1:qwen3,2:qwen3   # zwei PCs
```

`--names` zeigt die Namen sofort, `--json` gibt den Pfad für die App aus.

## Offen

- Link in der Vernissage (in der App: Galerie → „Duel“).
- Stimmen über den Live-Link sammeln (Publikumswahl, Elo), getrennt von den Punkten.
- Suite F (SVG) hat keine Zwischenschritte. Dort erscheint nur das Endbild.
