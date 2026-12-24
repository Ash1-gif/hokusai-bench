# Bestiarium

> Seit dem 24.12.2026 entfernt (Seite in der App, `bench bestiarium`, `bestiarium.py`). Es war ein Versuch. Die Erkenntnisse unten gelten weiter für Baukasten und Jury. Der alte Code steht im Git-Verlauf bis `70c578e`.

Eigenes Monster-Lexikon. Lokale Modelle erfinden neue, eigene Monster und zeichnen sie. Die Sammlung wächst mit jedem Lauf und wiederholt sich nicht. Keine Namen oder Designs aus bestehenden Spielen: Das steht im Prompt, und Namen werden gegen die Sammlung geprüft.

## Ablauf

1. **Erfinder** (lokales Modell) schreibt einen Steckbrief als JSON (Schema in `bestiarium.py`): Name, Typ, Grundtier, Lebensraum, Aussehen, Erkennungsmerkmal, Haupt- und Akzentfarbe (Palettenzeichen), kurze Geschichte.
   - Den **Typ** wählt Atelier: einer der am wenigsten besetzten von 15 Typen. So verteilt sich die Sammlung.
   - Ein **Grundtier** kommt als Anstoß aus einer Liste, bevorzugt noch nicht genutzt für diesen Typ. Der Erfinder darf es ersetzen.
   - Der Erfinder sieht die letzten 60 Namen und 40 Tier-Typ-Paare und soll sie meiden.
   - **Neuheits-Prüfung:** Name schon vergeben oder Tier-Typ-Paar schon da → neuer Versuch mit neuem Seed (höchstens 4).
   - Temperatur 1,0, Seed zufällig und gespeichert (`--seed` macht die Ideen wiederholbar).
2. **Künstler** (lokales Modell, auch dasselbe) zeichnet den Steckbrief über den Atelier-MCP-Server. Rahmen-Prompt und Prüfer kommen vom Benchmark-Auftrag `canvas.monster_frei`; die Auftragszeile wird durch den Steckbrief ersetzt, die Typfarben durch die Farben aus dem Steckbrief.
3. **Bild-Jury** (lokales Bildmodell, wie beim Benchmark): prüft zuletzt, ob das Bild zum Steckbrief passt. Eine Schätzung, getrennt von den Prüfer-Punkten; urteilt die Jury über ihr eigenes Bild, steht das dabei. `--no-jury` schaltet sie ab. Statt einer freien Note gibt es eine **Checkliste** (Jury-Version 3, Spalte `jury_version`; ältere Urteile werden nie gemischt, `bench bestiarium jury` bewertet sie neu):
   - **Tier (4 Punkte):** Die Jury sieht das Bild ohne Steckbrief und wählt aus sechs Tieren (das richtige und fünf andere, je Monster fest ausgelost). Ob die Wahl stimmt, prüft der Code. Raten trifft mit 1/6.
   - **Merkmal (3):** Ist das Erkennungsmerkmal als großes Teil zu sehen? · **Farben (1):** Ist die Hauptfarbe vorherrschend? · **Sauber (2):** klarer Umriss, Gesicht erkennbar.
   - Die Punkte rechnet der Code zusammen. „Erkennbar“ heißt: Tier blind richtig gewählt.
   **Zweiter Versuch:** Gibt die Jury unter 5 von 10, zeichnet der Künstler das Monster einmal neu und bekommt dabei das Urteil der Jury als Hinweis (was sie sah, was fehlt). Danach urteilt die Jury über das neue Bild. Das bessere Bild bleibt, bei Gleichstand das erste. Gespeichert werden die Zahl der Versuche (`retries`) und die Jury-Punkte des ersten Bildes (`first_jury_points`); App und Seite zeigen „2nd try · vorher X/10“. Künstler und Jury werden nacheinander geladen. `--no-retry` schaltet das ab.
4. Nie zwei Modelle gleichzeitig: Erst erfindet der Erfinder alle Monster, dann wird er entladen, dann zeichnet der Künstler. Ist es dasselbe Modell, bleibt es geladen.

## Speicher

SQLite (Standardbibliothek) in `<data_dir>/bestiarium.db`, Tabelle `monsters`: Steckbrief, Erfinder und Seed, Künstler, Punkte, Prüfer-Details, Notiz, Raster, PNG und Zeitleiste (für eine spätere Wiedergabe wie beim Duell).

## Befehle

```bash
bench bestiarium new --inventor gptoss --artist qwen3.6-35b-a3b --count 3
bench bestiarium list            # --json für die App
bench bestiarium page            # alle Monster als HTML-Seite im Browser
bench bestiarium jury            # Jury für alle Bilder ohne Urteil (oder: jury 2 3)
bench bestiarium improve --artist gptoss   # schwache Bilder neu zeichnen (Jury-Urteil als Hinweis)
bench bestiarium remove 7
```

In der App: Seite **Bestiary**. Erfinder und Künstler wählen, „Discover“. Beim Zeichnen ist die Leinwand live zu sehen. Die Karten öffnen den Steckbrief.

## Live-Leinwand

Der MCP-Server schreibt bei jeder Änderung den Zustand nach `<data_dir>/easel/state.json` (wie die Live-Staffelei). Die App fragt den Pfad einmal ab (`bench canvas --where`) und liest die Datei alle 300 ms über den Tauri-Befehl `easel_state`, der nur diese Datei liest. So erscheint die Leinwand live im Bestiarium und während eines Benchmarks (Suite D).

## Nächste Schritte

- **Benchmark-Ideen-Bank:** Ein eingefrorener, versionierter Satz von Steckbriefen (Datei mit Hash) als Auftrag `canvas.bestiarium`. Jede Sitzung zieht per festem Seed Steckbriefe daraus: abwechslungsreich, aber reproduzierbar und vergleichbar. Steckbriefe aus der eigenen Sammlung lassen sich in eine neue Version der Bank übernehmen.
- **Live-Link:** Leinwand-Schritte gedrosselt (höchstens 2 pro Sekunde) an den Server der Freunde senden, dort live anzeigen.
- Zeitleiste der Monster im Steckbrief abspielen.
- Die ersten drei Monster (gptoss zeichnet selbst): Prüfer 96–99 Punkte, Jury nur 0–3 von 10. Der Raster-Prüfer misst Form und Farben, nicht ob das Motiv passt. Die Teile von `build_creature` reichen für viele Steckbriefe nicht (keine Flügel, Schalen, Federn). Darum gibt es jetzt mehr Teile (Geisterkörper, Schnabel, große Flügel, Federohren, Fühler, Schneckenhaus, Kristalle, Heiligenschein, Maske, Feder- und langer Schwanz), und der Künstler darf danach mit Formen-Werkzeugen nachzeichnen.
- Erster echter Durchlauf des zweiten Versuchs (gptoss, 5 Bilder unter 5/10): 2 besser (Schnurro 2→3 mit Schneckenhaus, Lumin 0→2), 3 nicht. gptoss wählt für eine Eule weiter spitze Ohren statt Schnabel und Flügel. Der Hinweis hilft wenig.
- Gegenprobe mit qwen3.6-35b-a3b als Künstler (dieselben 5 Monster): nur Lumin 2→3, sonst gleich oder schlechter. Das Modell ist also nicht die Grenze.
- Lumin hatte einen Widerspruch im Steckbrief („weiße Federn“, Hauptfarbe Blau). Der Künstler folgte der Farbe, die Jury zog ab. Seitdem prüft `color_fix` beim Erfinden: Nennt das Aussehen Farben und passt keine der beiden gewählten Farben dazu, wird die erste genannte Farbe zur Hauptfarbe.
- Jury-Gegenprobe: Eine von Hand gebaute Baukasten-Eule (Schnabel, große Flügel, Federohren) bekommt 2/10, auch beim schlichten Auftrag „eine Eule“. Grenzen sind darum (1) die Teile: Gesicht und Schnabel sind für Vögel zu klein, eine Eule braucht große Augenringe und einen Gesichtsschleier; (2) die Jury: Ein 8B-Bildmodell auf 32×32 Pixeln ist streng und grob. Nächster Schritt: Eichbilder für die Jury (klar erkennbare Referenz-Sprites mit bekanntem Motiv), damit ihre Skala überprüfbar wird, und Tier-Gesichter (Eulengesicht, Schnauzen) im Baukasten.
- 3D- und SVG-Varianten eines Monsters.

## Jury-Eichung (2026-12-05)

Warum die Jury so gebaut ist, wie sie ist:

1. **Bildaufbereitung.** Das 32×32-Sprite wurde mit harten Pixelblöcken auf 384 px vergrößert. Damit hielt das Bildmodell (qwen3-vl-8b) eine klare Eule für „Bär, Fuchs“. Gemessen an 10 Sprites, Frage „welches Tier?“ ohne Steckbrief, gesuchtes Tier unter den ersten drei: harte Blöcke 384 px 1/10, 224 px 2/10, weich 256 px 2/10, **weich 384 px 5/10**, weich 448 px 4/10, weich 576 px 3/10. Seitdem weich auf 384 px (gilt auch für die Benchmark-Jury, dort `JURY_VERSION = 2`).
2. **Freie Note 0–10 zu streng.** Die Jury beschrieb Toxibock fast wörtlich wie im Steckbrief und gab 3/10 („keine giftigen Blüten zu sehen“). Feinheiten kann ein 32×32-Sprite nicht zeigen.
3. **Selbstvergleich zu nachsichtig.** Mit einer Checkliste, in der die Jury ihre eigene Vermutung mit dem Grundtier vergleicht, bekam Schnurro (Schnecke) „Tier passt“ nach dem Raten „Drache, Schildkröte, Schlange“. Darum jetzt Wahl aus sechs, geprüft vom Code.
4. **Gegenprobe Baukasten:** Mit Eulenaugen, Gesichtsschleier, Federohren, Schnabel und angelegten Flügeln wählt die Jury blind „Eule“, mit Nadelschnabel und Flügeln „Kolibri“. Der Maulwurf (Rüsselnase) wird noch nicht erkannt.
5. **Baukasten-Fehler bei kleinen Eulen:** gptoss wählte die Eulenteile, aber Schnabel in Weiß auf weißem Körper und Augen, die sich berührten. Jetzt: Ein Schnabel ohne Kontrast zum Gesicht wird orange (mit Hinweis), Eulenaugen halten Abstand, der Schnabel liegt über den Augenringen, `eyes=owl` hebt `body.size s` auf `m`.
6. **Ergebnis (gptoss erfindet und zeichnet, Jury v3):** Lumin (Eule) 3→7, Glitzerm (Kolibri) 6→10, beide blind erkannt. Frosten (Schildkröte) 10. Säugetiere (Otter, Hirsch, Maulwurf, Gürteltier, Faultier) und die Schnecke werden noch nicht blind erkannt. Nächster Schritt: Gesichter und Körper für Säugetiere (Schnauzen, Geweih, Panzerplatten, lange Arme).
7. **Säugetiere (Gegenprobe):** Neue Teile Geweih, Panzerbänder, lange Arme, Grabkrallen, Schnurrhaare. Von Hand gebaute Sprites für Hirsch, Gürteltier, Faultier, Maulwurf und Otter wählt die Jury blind trotzdem nicht richtig (Hirsch → Käfer, Otter → Kolibri). Die Grenze ist hier das 8B-Bildmodell bei 32×32 Pixeln, nicht der Künstler. Die Teile bleiben, weil die Bilder für Menschen lesbarer werden. Möglich als Nächstes: größere Jury (z. B. Qwen3-VL 30B), 48×48-Leinwand fürs Bestiarium, oder Tier-Wahl aus weniger ähnlichen Tieren.
8. **48×48 fürs Bestiarium (2026-12-05).** Das Bestiarium zeichnet jetzt auf 48×48 (`bestiarium.SIZE`). Die Benchmark-Aufträge bleiben bei 32×32. Augen, Mund und Wangen wachsen mit der Leinwand; bei 32×32 bleibt jedes Bild pixelgleich, nur die Panzerbänder sind jetzt gebogen. Die Jury-Fragen nennen die echte Bildgröße, darum bleibt die Jury-Version 3. Ältere Monster bleiben 32×32. Neue Teile, jeweils gegen die blinde Jury erprobt:
   - `extra: branch`: Ast oben, `arms: long_arms` greifen hinauf (Faultier hängt). Faultier 1/4 → 5/5.
   - `extra: mound`: Erdhügel verdeckt den Unterkörper, Krallen liegen darauf (Maulwurf).
   - `snout: pointed`: lange, spitze Schnauze mit dunkler Nasenspitze (Gürteltier, Maulwurf, Spitzmaus).
   - `pattern: bands` biegt sich an den Seiten nach unten, dazu Kerben zwischen den Bändern: Das liest sich als Panzer, nicht als Streifen.
   - Was nicht half: Gürteltier mit spitzen Ohren wirkt wie eine Katze („katzenartig“, 1/4), ohne Ohren wie ein Ball (0/4). Ein blauer Maulwurf wird zum Frosch.

   **Gegenprobe**, von Hand gebaut, 48×48, blind aus je sechs Tieren in fünf verschiedenen Auswahl-Sätzen: Hirsch 4/5, Gürteltier 4/5 (rund, braun, runde Ohren, spitze Schnauze, Bänder), Faultier 5/5, Maulwurf 3/5 (lila, spitze Schnauze, Krallen, Hügel), Otter 4/5. Säugetiere zusammen **20/25**, vorher bei 32×32: 0/5. Kontrolle: Eule 5/5, Kolibri 5/5. Eine schlichte, von Hand gebaute Schildkröte ohne Panzermuster: 2/5. Der Künstler-Prompt nennt pro Säugetier die Teile, die gewirkt haben. Offen: echte Läufe (gptoss erfindet und zeichnet) auf 48×48 messen.
9. **Echte Läufe auf 48×48 (gptoss erfindet und zeichnet, 2026-12-05).** Lauf 1 (Seed 48): 0 von 5 blind erkannt. Ursache war der Erfinder: Waschbär mit Schnabel und Flügeln, Biene mit Schnabel; der Künstler wählte für das Gürteltier weder Bänder noch spitze Schnauze. Dazu verloren alle Bilder die Augen-Punkte, weil der Prüfer die mitgewachsenen Augen nicht als Paar fand (behoben, Toleranz wächst mit der Leinwand). Danach Erfinder-Regel: keine Körperteile, die das Grundtier nicht hat (`foreign_parts`), solche Steckbriefe werden neu erfunden. Lauf 2 (Seed 49, andere Tiere, darum kein direkter Vergleich): 2 von 5 erkannt (Koi 10/10, Eule 10/10); Igel → Waschbär, Chamäleon → Igel, Rabe ohne Schnabel und Flügel gezeichnet → Waschbär (auch nach zweitem Versuch). Prüfer-Punkte jetzt 96–100. Offen: Der Künstler übernimmt die Teile des Grundtiers nicht zuverlässig (Rabe als Bär).
