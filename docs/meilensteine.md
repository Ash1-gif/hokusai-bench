# Meilensteine: Stand der Umsetzung

Plan und Prüfpunkte: siehe [PRD.md](PRD.md), Abschnitt „Meilensteine“. Diese Datei hält fest, was gebaut ist, wie es geprüft wurde und was offen bleibt.

## M1 · Linux-Kern

**Umgesetzt**

- `bench detect`: Hardware (`/proc`, `/sys`, DMI), Stromzustand und Energieprofil, Hintergrundlast (CPU, Download), llama.cpp (Pfad, Commit, Backend, GPU-Speicher über `--list-devices`), Ollama, LM Studio und vLLM, laufende OpenAI-kompatible Server (andere HTTP-Dienste auf denselben Ports werden ignoriert), GGUF-Dateien (Header gelesen, ohne zu laden: Architektur, Parameter, aktive Parameter bei MoE, Quantisierung, Kontext, mmproj), mitgebrachte Agenten (nur Erkennung) und Blender.
- Fähigkeits-Prüfung pro Modell mit kleinen Testanfragen (unter 2000 Tokens): Tool-Calling, parallele Tool-Calls, JSON-Schema, Vision, Reasoning und ob es sich abschalten lässt, Kontext, Messwerte. Ergebnisse werden pro Modelldatei gecacht; `[models."name".capabilities]` in `bench.toml` überschreibt sie.
- Suite A: `llama-bench` (4096 Prompt, 128 Antwort, Kontext leer und 8192) vor dem Serverstart, dazu gestreamte Standardanfragen (kurz, 4K-Prompt, 600-Wörter-Antwort) mit TTFT; Dauerlast (5 min) in `full`.
- Suite B: Logik (2), JSON-Schema, Code (versteckte Tests in der Sandbox), Pixel-Raster, Vision (Sprite mit fehlendem Auge), langer Kontext (8K, 16K).
- Runner: llama-server auf `127.0.0.1` mit freiem Port und zufälligem API-Key, nie zwei Modelle gleichzeitig, Kontext-Rückfall bei Speichermangel, Aufwärmlauf, 20 s Pause, Zeitlimit, jeder Versuch sofort in `runs.jsonl` (`--resume`).
- Fehlende Fähigkeit = „nicht unterstützt“ (keine 0 Punkte), Zeitlimit = nicht gelöst (0 Punkte, gekennzeichnet), Serverfehler = Fehler (keine Punkte).
- `--offline`: blockiert alle Verbindungen außer localhost im Atelier-Prozess, überspringt Agenten, protokolliert blockierte Versuche im Bericht.
- Rohdaten: `profile.json`, `plan.json`, `artists.json`, `runs.jsonl`, `summary.csv`, `report.html`.

**Prüfpunkt** (Quick-Suite auf dem Galaxy Book für Qwen, gpt-oss und Gemma): siehe unten, Abschnitt „Prüfläufe“.

## M2 · Werkbank

**Umgesetzt**

- Pixel-Leinwand (`canvas/core.py`): reines Python mit Pillow; Raster als Text, Formen, Füllen, Spiegeln, Umriss, Ebenen, Frames, Export als PNG, Spritesheet und GIF, `check()` mit demselben Raster-Prüfer wie Suite B.
- Atelier-MCP-Server (`bench mcp`, stdio): alle Leinwand-Werkzeuge, `preview`, `export`, `check`, `submit_work` und die Schein-Tools der Suite C.
- Lokale Modelle zeichnen über MCP: Der eigene Agent-Loop startet den MCP-Server, liest dessen Werkzeuge und ruft sie auf (`mcp_bridge.py`). Auftrag `canvas.water_sprite` (Suite D, 16×16).
- Live-Staffelei (`bench canvas`): lokale Webseite, zeigt jede Änderung der Leinwand.
- Suite C: Einzelaufruf, Kette, parallel, Fehlerbehandlung, Zurückhaltung. Kennzahlen: gültige Aufrufe, richtige Argumente, gelöst, Aufrufe über dem Optimum.
- Auto-Tuning (`bench tune`, sonst automatisch beim ersten Lauf), in drei Stufen statt des vollen Rasters:
  1. GPU-Speichergrenze × MoE-Auslagerung (`-ncmoe 0,1,2,4`). Auf Intel-iGPUs mit Mesa (geteilter RAM) deckelt der Treiber den GPU-Speicher auf 75 % des RAM; `ANV_SYS_MEM_LIMIT=85|90` hebt das nur für llama-server/llama-bench an. Versucht wird das nur, wenn genug RAM frei ist (Modell + 1,5 GB Reserve). Hintergrund: Bei geteiltem RAM spart `-ncmoe` keinen echten Speicher, es umgeht nur die Grenze und kostet Tempo.
  2. Ladeart `-lm none` gegen `mmap`.
  3. KV-Cache `q8_0` gegen `f16`: q8_0 halbiert den Kontextspeicher und gewinnt, solange es höchstens 3 % langsamer ist.
  Ziel ist die Zeit für 4096 Prompt- plus 256 Antwort-Tokens; gespeichert pro Modelldatei, Gerät und llama.cpp-Version.
- Server-Kontext standardmäßig 16K; Aufträge mit mehr Bedarf (`ctx:N`) heben ihn automatisch an. Vor dem Laden warnt der Runner, wenn der freie RAM nicht für das Modell reicht.
- Vernissage-Design: Galeriewand mit gerahmten Sprites und Werkschildern, Pixel-Schrift (eigene 5×7-Schrift als SVG, ohne Schriftdateien), feste Palette, Rangliste, Tempo-Diagramme, Auftragstabelle, aufklappbare Antworten mit Tool-Protokoll, Messprotokoll mit Tuning und Fähigkeiten, heller und dunkler Modus.
- CLI-Banner in Pixel-Art.

**Prüfpunkt** (ein lokales Modell zeichnet ein 16×16-Sprite über MCP): siehe „Prüfläufe“.

## Prüfläufe

Gerät: Galaxy Book6 Pro (Intel Arc B390, geteilter RAM, 31 GB), llama.cpp ee46715 (Vulkan), Energieprofil `throughput-performance` (tuned), Netzteil. Am 3. Dezember 2026.

### M1 · Quick-Suite (`results/2026-12-03_15-35-34`)

| Künstler | Tuning (gewählt) | Prompt t/s | Antwort t/s | B · Qualität | C · Tool-Use |
|---|---|---|---|---|---|
| qwen3.6-35b-a3b | `-lm mmap -ncmoe 0`, KV f16 | 507 | 24,9 | 95 | 99 |
| gptoss | `-lm mmap -ncmoe 0`, KV f16 | 786 | 25,4 | 94 | 88 |
| gemma4-26b-a4b | `-lm none -ncmoe 0`, KV f16 | 562 | 20,3 | 93 | 99 |

Tempo: llama-bench, 4096 Prompt- und 128 Antwort-Tokens, leerer Kontext. Alle Aufträge liefen durch, keine Fehler.

- Prüfpunkt erfüllt: Die Quick-Suite läuft für alle drei Modelle.
- Offen: das PRD-Ziel „Auto-Tuning erreicht mindestens 90 % der Handwerte“ ist für Qwen nur im Tuning erreicht (771 / 32,0 t/s gegen 812 / 31,6 von Hand), nicht in der Messung kurz danach (507 / 24,9). Vermutet wird Speicherdruck: Nach dem Lauf waren rund 16 GB keinem Prozess zugeordnet, obwohl kein Modell geladen war. Der TTM-Seitenpool des GPU-Treibers ist es nicht (nur 22 MB); die Ursache ist ungeklärt.
- gpt-oss: parallele Tool-Calls 40 Punkte (zwei Aufrufe nacheinander); Fähigkeits-Prüfung sagt ebenfalls „nein“.
- Pixel-Raster (Text, Suite B): Qwen 77, gpt-oss 68, Gemma 58. Der Prüfer bewertet Form und Regeln, nicht ob es wie ein Monster aussieht (gpt-oss zeichnete ein Rechteck). Die Übereinstimmung mit menschlicher Bewertung (PRD: ≥ 80 % bei 20 Sprites) ist noch nicht gemessen.

### M2 · Zeichnen über MCP (`canvas.water_sprite`)

Erste Läufe (Auftrag v1, nur `draw_pixel_map` empfohlen) scheiterten bei allen Modellen:

- Qwen mit Denken: plant jedes Pixel einzeln im Denkteil (~8600 Tokens), Zeitlimit 420 s, nichts gezeichnet.
- Qwen ohne Denken: schickt ein leeres Raster, schreibt das Bild dann als Text in die Antwort.
- Gemma ohne Denken: Zeilen mit 14–18 statt 16 Zeichen, wiederholt denselben Aufruf bis zur Schrittgrenze.

Ursache: Die Modelle zählen Zeichen schlecht und kommen aus Wiederholungen nicht heraus. Änderungen an der Werkbank (gelten für alle Modelle gleich):

- `draw_pixel_map` nimmt auch einen Text mit Zeilenumbrüchen, füllt zu kurze Zeilen mit `.` auf, kürzt zu lange und meldet jede Anpassung. Hinweise bei leerem und bei unverändertem Raster.
- `check()` sagt, ob das Bild gut genug für `submit_work` ist.
- Agent-Loop: Der dritte identische Aufruf hintereinander wird nicht ausgeführt, sondern mit einem Hinweis abgelehnt. Hört ein Modell ohne `submit_work` auf, bekommt es höchstens zweimal dieselbe Erinnerung; die Zahl steht im Bericht.
- Auftrag v6: empfiehlt Formen-Werkzeuge (Ellipse, Pixel, Umriss, Spiegeln) statt Zeichen zählen, mit Koordinaten-Hinweis und Beispielwerten. 20 statt 15 Schritte.

Ergebnis mit Auftrag v6, ohne Denken, 1 Versuch:

| Künstler | Punkte | Schritte | Zeit | Ordner |
|---|---|---|---|---|
| gemma4-26b-a4b | 100 (abgegeben) | 9 | 31 s | `results/2026-12-03_16-46-34` |
| qwen3.6-35b-a3b | 100 (abgegeben) | 11 | 56 s | `results/2026-12-03_16-47-25` |

Prüfpunkt erfüllt: Beide zeichnen ein 16×16-Sprite über MCP, prüfen es mit `check()` und geben es mit `submit_work` ab. Einschränkung: Der Auftrag gibt Beispielwerte für die Körper-Ellipse vor, die beide Modelle fast übernehmen. Wie gut sie ohne diese Hilfe zeichnen, zeigt Suite D in M3.


## Offen und bekannte Grenzen

- Windows und macOS: Hardware-Erkennung nur rudimentär (`detect/other_os.py`); volle Unterstützung in M3 und M5.
- `bench export`/`bench merge` folgen in M3; `bench report a b …` kann schon mehrere Läufe in einer Galerie zeigen.
- `bench run --agent` (BYOA) folgt in M4.
- Offline-Nachweis gilt für den Atelier-Prozess. llama-server lädt nur lokale Dateien; die Code-Sandbox läuft unter Linux in einem eigenen Netzwerk-Namespace (`unshare -rn`).
- Stromverbrauch: Schätzung nur im Akkubetrieb (Akku-Entladung); RAPL ist auf diesem Gerät ohne root nicht lesbar.
- Reasoning bei gpt-oss lässt sich nicht abschalten; „Denken aus“ bedeutet dort niedrigste Stufe (`reasoning_effort=low`) und ist im Bericht als „nicht abschaltbar“ markiert.

## Modelle mit N-Gramm-Tabelle (Qwen4, 2026-12-06)

- Anlass: Qwen4-35B-A3B UD-Q2_K_XL (27,7 GB) auf dem Testlaptop (30,7 GB RAM, Arc B390, gemeinsamer Speicher). Build b12977 kennt die Architektur `qwen4exp`. Alles auf der GPU: llama-server wird beim Laden vom Kernel beendet (OOM). Mit Tabelle im RAM: lädt in 23 s, dann 4,4 und 1,2 t/s, RAM voll, wieder OOM.
- Ursache: `per_layer_token_embd` (N-Gramm-Tabelle) ist ein einzelner Tensor mit 10,7 GiB.
- Erkennung: `gguf.inspect` misst die Größe aus den Tensor-Offsets (`cpu_tensor_bytes`). Server, llama-bench und llama-perplexity bekommen dann `-ot per_layer_token_embd=CPU` (mmap, nur genutzte Zeilen werden gelesen). Modelle ohne Tabelle: Flags unverändert, alte Ergebnisse bleiben vergleichbar.
- „Passt auf deinen PC?“: Bei gemeinsamem Speicher gibt es kein „knapp“ mehr. GPU-Puffer lassen sich nicht auslagern, ein zu großes Modell läuft dort nicht langsam, sondern wird beendet. Zusätzlich 2 GB Reserve (`tuning.unified_reserve_mb`) für Desktop und Treiber. Ergebnis auf dem Testlaptop: qwen4 Q2_K_XL „zu groß“, qwen3.6-35b-a3b Q4 (22,4 GB) weiter „passt“.
- Startfehler durch SIGKILL ohne Log-Meldung heißt jetzt „vom System beendet, vermutlich zu wenig Arbeitsspeicher“.

### Nachtrag 2026-12-18: Lazy Mode statt `-lm none`

- Eigentliche Ursache des OOM: Das Auto-Tuning hatte für beide Qwen4-Quants `-lm none` gewählt (kurzer llama-bench, 32 statt 30 t/s). Lazy Mode (`-lzm`, ab b12977 vorhanden) braucht aber mmap. Mit `-lm none` liest llama.cpp die ganze Tabelle in Speicher, den der Kernel nicht freigeben kann.
- Jetzt: Modelle mit Tabelle bekommen immer `-ot per_layer_token_embd=CPU -lm mmap -lzm on`. `models.lazy_safe` entfernt `-lm`, `-lzm`, `--no-mmap` und `--mlock` aus Tuning-, Modell- und Zusatz-Flags. Das Tuning probiert nur noch mmap. `TUNING_VERSION = 3`: Alle Modelle werden einmal neu getunt, die alten Qwen4-Einträge mit `-lm none` werden nicht mehr genutzt. Modelle ohne Tabelle dürfen weiter `-lm none` nutzen.
- „Passt?“ und die RAM-Prüfung vor dem Laden zählen nur den GPU-Teil plus bei gemeinsamem Speicher eine Reserve für den Seiten-Cache der Tabelle: vorerst 3 GB (`tuning.page_cache_reserve_mb`), geschätzt. Testlaptop: IQ2_S, Q2_K_XL und IQ4_XS passen, Q4_K_M ist zu groß.
- Messung: `major_faults` in `runs.jsonl` zählt pro Versuch die Seiten, die llama-server von der SSD nachladen musste (Linux, Feld 12 von `/proc/<pid>/stat`). `artists.json` speichert zusätzlich `major_faults_load` (Seiten beim Laden) und `major_faults_work` (Seiten während der Aufträge); der Bericht zeigt `major_faults_work`. Mit diesen Zahlen soll die Reserve kalibriert werden.
- Qwen4 kommt erst nach einer echten Messung mit diesem Fix ins Referenz-Set.

## Werkbank-Erweiterung: Monster-Baukasten (nach M2)

Anlass: Freies Zeichnen mit Formen oder Pixelrastern ergab bei lokalen Modellen nur farbige Grundformen; eine Cloud-Jury (Codex, gpt-6.2-sol) gab höchstens 3/10 („Motiv nicht erkennbar“).

- `build_creature` (`canvas/creature.py`): Das Modell beschreibt ein Monster in einem Aufruf aus festen Teilen (Körperform, Kopf, Ohren, Augen, Mund, Schnauze, Bauch, Arme, Füße, Schwanz, Kamm, Muster, Extra) und Palettenfarben. Der Baukasten setzt die Teile in fester Tiefenreihenfolge zusammen, mit Licht von oben links (drei Tonstufen), inneren Umrissen und Außenumriss. Die Auswahl steht als Aufzählung im Werkzeug-Schema, llama.cpp erzwingt gültige Werte per Grammatik.
- Monster-Aufträge (`canvas.monster_*`, 32×32, Palette `monster`): nur `new_canvas`, `build_creature`, `check`, `submit_work`; Teile-Katalog und Stilbeschreibung im Auftrag; Leinwand startet in Auftragsgröße.
- Prüfer: Regeln (halb) plus Motiv (Typfarben, Farben, Augenpaar, Silhouette über eine Ellipse hinaus). Symmetrie bei diesen Aufträgen nur an der Silhouette, weil die Beleuchtung absichtlich unsymmetrisch ist.
- Prüfer ab Aufgaben-Version 7: Regeln 25, Motiv 35, Auftrags-Merkmale 40. Grund: `build_creature` zeichnet immer sauber, Regeln und Motiv waren fast geschenkt (erster gptoss-Lauf: 98). Merkmale = gewählte Teile im letzten `build_creature`-Aufruf passen zum Auftrag (`features` in `grader_args`, z. B. Fuchs: `ears=pointy`, `tail=flame`). Ohne `build_creature` gezeichnet: Merkmale „nicht prüfbar“, Regeln und Motiv auf 100 hochgerechnet.
- Zeichner (`canvas/creature.py`) überarbeitet, gilt ab Version 8 (Version 7 hatte noch den Farbfehler: ungesetzte Farben wurden zu N = Braun): Schatten folgt als Sichel dem rechten unteren Rand jedes Teils statt diagonal über das Gesicht; kleiner Glanzpunkt oben links. Schnauze ohne eigenen Umriss. Spitze Ohren bleiben auf der Leinwand und bekommen standardmäßig ein helleres Inneres. Flammen- und Buschschwanz stehen neben dem Körper statt hinter dem Kopf, Flamme als Tropfen mit Zungen.
- Bericht: Stufe auf der Karte heißt „vorläufig“, wenn nur ein Bereich getestet wurde. Kopfzeile nennt Künstler, deren Denken vom Wunsch abweicht (z. B. gptoss: nicht abschaltbar).
- Jury (`bench jury`): Bildmodell bewertet, ob das Motiv erkennbar ist (0–10), getrennt in `jury.jsonl`, nicht in der Rangliste. Lokal (Standard: Gemma mit mmproj) oder `--provider codex` (Cloud, nicht für Offline-Läufe).
- Erster Lauf mit gpt-oss (Baukasten v4): 3 von 5 bestanden (95–98 Punkte), vorher 0 von 5. Danach behoben: vergessene `new_canvas`, Übermalen mit `draw_pixels`, unpassende Teilwahl.

### Thread-Tuning für Läufe auf der CPU (2026-12-18)

- Anlass: Ohne `-t` nimmt llama.cpp hier 2 von 16 Threads (`n_threads = 2 / 16`, Core Ultra X7 358H). Mit GPU spielt das keine Rolle, ohne GPU bremst es stark.
- Stufe 4 im Tuning, nur wenn die CPU rechnet: kein GPU-Gerät in llama.cpp, oder MoE-Experten auf der CPU (`-ncmoe > 0`). Kandidaten: llama.cpp-Standard, Leistungskerne, halbe physische Kerne (nur ohne Hybrid-Info), physische Kerne, alle logischen CPUs. Alle mit 512 Prompt-Tokens, damit es auf langsamen CPUs schnell geht. Der Sieger landet als `-t N` in den Server- und llama-bench-Flags, im Bericht steht `-t N`.
- Kerne pro OS (`cpu_cores()`): Linux über `/sys/devices/system/cpu/*/topology` und `/sys/devices/cpu_core` (Intel-Hybrid), Windows über `GetLogicalProcessorInformationEx` (EfficiencyClass), macOS über `hw.physicalcpu` und `hw.perflevel0.physicalcpu`. Die Windows-Variante ist auf echter Hardware noch nicht geprüft.
- Ohne GPU wird `-ncmoe` nicht mehr durchprobiert (bewirkt dort nichts).
- Alte Tuning-Einträge ohne Thread-Angabe werden nur dort neu getunt, wo die CPU rechnet. PCs mit GPU und ohne Auslagerung behalten ihr Tuning.
