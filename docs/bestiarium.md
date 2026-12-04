# Bestiarium

Eigenes Monster-Lexikon. Lokale Modelle erfinden neue, eigene Monster und zeichnen sie. Die Sammlung wächst mit jedem Lauf und wiederholt sich nicht. Keine Namen oder Designs aus bestehenden Spielen: Das steht im Prompt, und Namen werden gegen die Sammlung geprüft.

## Ablauf

1. **Erfinder** (lokales Modell) schreibt einen Steckbrief als JSON (Schema in `bestiarium.py`): Name, Typ, Grundtier, Lebensraum, Aussehen, Erkennungsmerkmal, Haupt- und Akzentfarbe (Palettenzeichen), kurze Geschichte.
   - Den **Typ** wählt Atelier: einer der am wenigsten besetzten von 15 Typen. So verteilt sich die Sammlung.
   - Ein **Grundtier** kommt als Anstoß aus einer Liste, bevorzugt noch nicht genutzt für diesen Typ. Der Erfinder darf es ersetzen.
   - Der Erfinder sieht die letzten 60 Namen und 40 Tier-Typ-Paare und soll sie meiden.
   - **Neuheits-Prüfung:** Name schon vergeben oder Tier-Typ-Paar schon da → neuer Versuch mit neuem Seed (höchstens 4).
   - Temperatur 1,0, Seed zufällig und gespeichert (`--seed` macht die Ideen wiederholbar).
2. **Künstler** (lokales Modell, auch dasselbe) zeichnet den Steckbrief über den Atelier-MCP-Server. Rahmen-Prompt und Prüfer kommen vom Benchmark-Auftrag `canvas.monster_frei`; die Auftragszeile wird durch den Steckbrief ersetzt, die Typfarben durch die Farben aus dem Steckbrief.
3. Nie zwei Modelle gleichzeitig: Erst erfindet der Erfinder alle Monster, dann wird er entladen, dann zeichnet der Künstler. Ist es dasselbe Modell, bleibt es geladen.

## Speicher

SQLite (Standardbibliothek) in `<data_dir>/bestiarium.db`, Tabelle `monsters`: Steckbrief, Erfinder und Seed, Künstler, Punkte, Prüfer-Details, Notiz, Raster, PNG und Zeitleiste (für eine spätere Wiedergabe wie beim Duell).

## Befehle

```bash
bench bestiarium new --inventor gptoss --artist qwen3.6-35b-a3b --count 3
bench bestiarium list            # --json für die App
bench bestiarium remove 7
```

In der App: Seite **Bestiary**. Erfinder und Künstler wählen, „Discover“. Beim Zeichnen ist die Leinwand live zu sehen. Die Karten öffnen den Steckbrief.

## Live-Leinwand

Der MCP-Server schreibt bei jeder Änderung den Zustand nach `<data_dir>/easel/state.json` (wie die Live-Staffelei). Die App fragt den Pfad einmal ab (`bench canvas --where`) und liest die Datei alle 300 ms über den Tauri-Befehl `easel_state`, der nur diese Datei liest. So erscheint die Leinwand live im Bestiarium und während eines Benchmarks (Suite D).

## Nächste Schritte

- **Benchmark-Ideen-Bank:** Ein eingefrorener, versionierter Satz von Steckbriefen (Datei mit Hash) als Auftrag `canvas.bestiarium`. Jede Sitzung zieht per festem Seed Steckbriefe daraus: abwechslungsreich, aber reproduzierbar und vergleichbar. Steckbriefe aus der eigenen Sammlung lassen sich in eine neue Version der Bank übernehmen.
- **Live-Link:** Leinwand-Schritte gedrosselt (höchstens 2 pro Sekunde) an den Server der Freunde senden, dort live anzeigen.
- Zeitleiste der Monster im Steckbrief abspielen.
- Bild-Jury auch für Bestiarium-Bilder (passt das Bild zum Steckbrief?).
- 3D- und SVG-Varianten eines Monsters.
