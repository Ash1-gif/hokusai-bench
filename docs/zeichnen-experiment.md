# Experiment: Warum zeichnen lokale Modelle schlecht – Pixel gegen 3D über MCP

Stand 2026-12-21. Code: `experiments/pixel/formats.py`, `experiments/blender/`. Rohdaten: `formats.jsonl`, `results.jsonl`.

## Teil 1 · Pixel-Raster (16×16-Wassermonster, wie `pixel.water_monster` v2)

Fünf Varianten, je 3 Seeds, Temperatur 0,6, Denken aus (außer `think`). Prüfer wie im Benchmark (`pixel.grade_grid`).

| Variante | Idee | qwen3.6-35b-a3b | gptoss |
|---|---|---|---|
| dense | wie bisher, 16 Zeichen ohne Leerzeichen | 92 · 94 · 70, Größe 3/3 richtig | 62 · 46 · 53, **Größe 0/3 richtig** (14–17 Zeichen) |
| spaced | ein Leerzeichen zwischen den Pixeln | 81 · 86 · 0 (leer) | 94 · 70 · 14, **Größe 3/3 richtig** |
| half | nur linke Hälfte, wir spiegeln | 67 · 94 · 98 | 27 · 27 · 68 (Form am linken Rand, zerfällt beim Spiegeln) |
| grammar | GBNF erzwingt 16×16 aus der Palette | wie dense (hielt das Format schon) | **geht nicht**: Harmony-Format von gpt-oss verträgt keine Grammatik (HTTP 500) |
| think | dense mit Denken | 12 000 Tokens gedacht, **keine Antwort** (470 s) | > 7 600 Tokens gedacht, abgebrochen |

### Befunde

1. **Tokenisierung erklärt die Größenfehler.** Eine Zeile `...KDDDDDDDDDK...` ist für gptoss, qwen und gemma dieselbe Folge von 8 Tokens ungleicher Breite: `'...' 'K' 'DD' 'DD' 'DD' 'DD' 'DK' '...'`. Das Modell sieht keine einzelnen Pixel und muss Zeichen in Tokens zählen. Mit Leerzeichen ist jedes Pixel genau ein Token. Bei gptoss: Größe 0/3 richtig → 3/3 richtig. qwen trifft die Größe auch ohne Hilfe.
2. **Das Hauptproblem ist das Motiv, nicht das Format.** Von 18 Bildern zeigt höchstens eins ein Wesen mit Gesicht (qwen half-43). Der Rest: Münze, Tablet, Flasche, Quadrat, Ellipse, leere Fläche. Ohne Rückmeldung legt das Modell Text-Zeilen ab, die Form entsteht nie als Bild vor seinen Augen.
3. **Der Raster-Prüfer belohnt Regeln, nicht das Motiv.** Eine Münze bekam 92 Punkte, ein Tablet 94, ein leeres Quadrat 70. Die Punkte von `pixel.water_monster` sagen darum fast nichts über Zeichenkönnen. (Betrifft auch #6.)
4. **Denken schadet.** Beide Modelle zählen im Denken Zeichen für Zeichen und laufen ins Token-Limit, ohne Bild.
5. **Grammatik hilft nur dort, wo das Format das Problem ist**, und nicht bei gpt-oss über den Chat-Endpunkt.
6. **Halbes Bild spiegeln** hilft qwen (Symmetrie geschenkt), verwirrt gptoss (zeichnet die Figur an den linken Rand statt an die Mitte).

## Teil 2 · 3D in Blender über MCP

**Stand: abgebrochen nach 1 von 24 Versuchen.** Am 2026-12-21 war der Arbeitsspeicher samt Swap (8 GB) voll. Der Kernel beendete um 22:05 Spotify und um 22:09 orca-ide, danach wurde der Rechner neu gestartet.

**Korrektur:** Ollama war nicht die Ursache. `ollama invoked oom-killer` nennt nur den Prozess, der gerade Speicher anforderte; um 22:05 war es `irqbalance`. Ollama hatte kein Modell installiert (`total blobs: 0`) und belegte höchstens 359 MB. Belegt haben den Speicher:

- qwen3.6-35b: laut llama.cpp 21,6 GB geplant, nur 17,9 GB GPU-Speicher frei.
- Prompt-Cache von llama-server: 2,1 GB beim Beginn des zweiten Versuchs, Grenze 8 GB. `run.py` hatte `--cache-ram 0` nicht gesetzt, der Benchmark setzt es.
- Zwei Blender-Prozesse mit zusammen etwa 1,7 GB (RAM und Swap). Einer gehörte zum laufenden Versuch, der andere (1,6 GB) lief schon vor dem llama-server; Herkunft unklar.
- Browser, Spotify, orca-ide und Desktop.

`bench run` prüft den freien Speicher vor dem Laden (`ram_need_mb`), `run.py` umging diese Prüfung. Jetzt nutzt `run.py` dieselbe Schätzung plus 1 GB für Blender, überspringt zu große Modelle und schaltet den Prompt-Cache ab.

Erster Versuch, qwen3.6-35b-a3b, Schneemann, schmale Werkzeuge, mit `look` (nur Text, kein Vision): **70 Punkte**, 23 Züge, 0 Fehler, 2× `look`, abgegeben, 101 s. Drei weiße Kugeln, Augen, Karottennase nach vorn, Hut, Arme: klar ein Schneemann (`experiments/blender/work/…/final-iso.png`). Einziger Fehler: Der Kopf schwebt 10 cm über dem Bauch, obwohl die Objektliste von `look` Unter- und Oberkante nennt. Zum Vergleich: Kein einziges Pixelbild aus Teil 1 war als Monster erkennbar.

Prüfer-Korrekturen nach diesem Lauf: Die Lücke im Stapel kostet einzeln Punkte, statt auch Augen und Nase zu entwerten. Ein Zylinder (Hut) zählt nicht mehr als Kugel. Werkzeug-Doku: `size` gilt vor der Drehung.

Aufbau: Blender 5.2 headless in einer Sandbox (`unshare -rn`, eigenes HOME, `--factory-startup`), gesteuert über einen eigenen MCP-Server (`experiments/blender/blender_mcp.py`). Werkbank `raw` = `run_bpy(code)`, `narrow` = Grundformen (`add_shape`, `transform`, `set_color`, `boolean`, `parent`, `delete`). `look` rendert (Workbench, 0,6 s) und gibt Bild und Objektliste zurück; Modelle mit Vision (gemma4) bekommen das Bild, die anderen nur die Liste. Prüfer liest den Szenengraph (`experiments/blender/grade.py`), getestet an Hand-Szenen: guter Schneemann 100, schwebende Nase −10, Kugeln nebeneinander 5, gute Truhe 100, geschlossene Kiste ohne Schloss 55.

## Nächste Schritte

1. Blender-Lauf wiederholen, vorher Browser, Spotify und offene Blender-Fenster schließen (Ollama muss nicht gestoppt werden). Danach erst Truhe, `raw` gegen `narrow`, gemma4 mit Bild-Rückmeldung, dann `look` aus.
2. Benchmark und Run: Die Speicherprüfung gibt es schon. Ergänzen: (behoben am 2026-12-21: `gpu_pool_mb` zählte unter Linux auch belegten GPU-Speicher als frei, die Prüfung übersah darum bereits geladene Modelle.) Geladene Modelle anderer Server (Ollama, LM Studio) beim Namen nennen und den Speicher auch während des Laufs beobachten.
3. Pixel-Aufträge: Leerzeichen-Format (ein Token pro Pixel) übernehmen, Denken für Raster-Aufträge begrenzen, Prüfer um Motiv-Merkmale erweitern (Augenpaar, Füllung, Form), damit eine Münze keine 92 Punkte bekommt.
4. Rückkanal fürs Pixelzeichnen testen: Leinwand-Werkzeuge mit Render für Vision-Modelle und eine ASCII-Ansicht mit Zeilen- und Spaltennummern für die anderen.
