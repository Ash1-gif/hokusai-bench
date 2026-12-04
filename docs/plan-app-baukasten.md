# Plan: Leistungs-App mit Modell-Download und Baukasten 2

Stand: 2026-12-04 · Schritt 1 umgesetzt, erste Tauri-App in `app/`. Entscheidungen sind ins PRD übernommen.

Umgesetzt (2026-12-04):
- `bench models list|verify|search|files|pull|token`, Kern in `src/atelier/hub.py` und `src/atelier/models.py`, Referenz-Liste `src/atelier/reference_models.toml` (v1, 13 Modelle, Commits und SHA-256 fest). Jedes geladene Modell bekommt eine `source.json` (Repo, Commit, Hashes).
- Optionaler HF-Token: aus `HF_TOKEN` oder eigener Datei im Config-Ordner (nur Besitzer lesbar), vor dem Speichern bei HF geprüft, geht nur über stdin an den Kern, nie in Logs. Kein Schlüsselbund, weil das eine neue Abhängigkeit wäre.
- App: Tauri 2, Oberfläche reines HTML/JS ohne Build-Schritt (`app/ui/`). Jede Aktion ist ein `bench`-Befehl mit `--json`; lange Befehle laufen als Hintergrundprozess, jede Zeile kommt als Ereignis ins Fenster.
- Prüfpunkt Schritt 1: `qwen3-1.7b` geladen, nach Abbruch fortgesetzt, SHA-256 stimmt.

## Entscheidungen (2026-12-03)

| Frage | Entscheidung |
|---|---|
| Referenz-Modelle | Breites Set über fünf Stufen (XS–XL), dense und MoE gemischt |
| PC-Score-Skala (2026-12-04, ersetzt „Bezugsgerät = 100“) | **Absolute Punkte ohne Bezugsgerät.** Ein guter Laptop als 100 täuscht eine Obergrenze vor. Punkte = 10 × geometrisches Mittel aus Antwort-t/s (leer, 4K Kontext) und Einlese-t/s ÷ 10; 100 Punkte ≈ 10 t/s Antwort |
| Jury für Motive (2026-12-04) | Standard ist eine **lokale Bild-KI**: nach allen Künstlern entladen, dann ein lokales Bildmodell (GGUF mit mmproj) laden. Ist das eingestellte nicht da, nimmt Hokusai Bench das größte passende. Codex nur optional, weil es nicht jeder hat |
| Weitere Benchmarks (2026-12-04) | Neben Pixel-Art: **E 3D-Szenen** (Grundformen über MCP, eigener Renderer) und **F Vektor-Design** (SVG, eigener Renderer). Web-Layout und Musik vorerst nicht |
| Jury-Modell (2026-12-04) | Feste Referenz `jury-qwen3-vl-8b` (Qwen3-VL-8B Q4_K_M + F16-mmproj, Apache-2.0, ca. 6 GB): passt auf GPUs mit 6 GB und in 16 GB RAM; alle PCs urteilen mit derselben Jury |
| Warten (2026-12-04) | Große Fortschrittsbalken für Lauf, PC-Score, Downloads; dazu wechselnde Zitate (nur mit belegter Quelle) von KI-Pionieren und Künstlern und kurze Tipps |
| Installer (2026-12-04) | GitHub Actions baut je System (Windows NSIS/MSI, macOS DMG arm64, Linux AppImage/deb/rpm). Der Python-Kern wird mit PyInstaller zu einem Ordner gepackt (`packaging/build_core.py`, PyInstaller nur Build-Werkzeug) und als Ressource `core/` mitgeliefert. Der Einstieg `packaging/entry.py` fängt `-m atelier.canvas.mcp_server` und Sandbox-Skripte ab. Noch ohne Code-Signierung: Windows SmartScreen und macOS Gatekeeper warnen beim ersten Start |
| llama-server-Lebensdauer (2026-12-04) | Server stirbt mit `bench` (Linux PDEATHSIG, Windows Job-Objekt, sonst SIGTERM-Handler + atexit); Stop in der App sendet erst SIGTERM |
| Eigene Modelle (2026-12-04) | Keine harte Sperre: Modelle von Hugging Face (oder Referenz-Namen mit anderem Inhalt) laufen im Artist-Benchmark und im PC-Score (`bench score --own` / `--models <name>`). Punkte nach derselben Formel, Stufe „own“, getrennt angezeigt; Gesamt-Score nur aus Referenzdateien |
| Vor dem Messen (2026-12-04) | Fenster „Before we start“ vor Benchmark und PC-Score: Netzteil, freier Speicher, Liste großer offener Programme (`bench apps`). Schließen nur angekreuzter Programme, sanft (Windows CloseMainWindow, macOS quit, sonst SIGTERM), nichts vorausgewählt. Nie gelistet: System, Terminals und alles darunter, Fernwartung (RustDesk, Moonlight …), die App selbst |
| App-Name (2026-12-04) | App heißt **Hokusai Bench**; CLI-Alias `hokusai-bench` ist da. Paket heißt noch `atelier`, Umbenennung nach Markenprüfung |
| Oberfläche | Echtes Desktop-Fenster mit **Tauri (Rust)**; Python-Kern läuft als mitgelieferter Hintergrundprozess |
| App-Sprache (2026-12-04) | App-Oberfläche auf Englisch; CLI und Doku bleiben Deutsch |
| Modell-Download in der App (2026-12-04) | Ein Klick reicht: Der Hugging-Face-Tab zeigt sofort die beliebtesten Chat-Modelle, Suche beim Tippen; „Download“ wählt selbst die beste Version, die passt (Q4_K_M, sonst die größte passende). „Versions“ nur für Wahl von Hand |
| App und CLI (2026-12-04) | Hauptprodukt ist eine **normale Desktop-App** (installieren, Doppelklick, kein Terminal nötig). Die CLI bleibt vollwertig: Jede Funktion der App gibt es auch als CLI-Befehl, beide nutzen denselben Kern und dieselbe Schnittstelle |
| llama.cpp | App lädt fertige Builds selbst herunter (Version und Hash fest) |
| Quantisierungs-Vergleich (2026-12-04) | Auftrag `quant.kld` (Suite A, `src/atelier/quant.py`): Versionen eines Modells (gleiche Architektur, Parameterzahl, GGUF-Basisname) laufen nacheinander, die genaueste zuerst als Referenz. `llama-perplexity` auf festem gemeinfreiem Text (Kafka, „Die Verwandlung“, Wikisource; `src/atelier/data/quant_text_de.txt`), 10 Abschnitte × 512 Tokens. Gemeldet: mittlere KLD, gleiches Top-Token, PPL; alle Versionen mit gleichen GPU-Einstellungen (Backend allein verschiebt PPL um ~0,03). Referenz-Wahrscheinlichkeiten (~0,8 GB) nur bis zum Ende der Gruppe. Erster Lauf qwen3-1.7b: Q4_K_M gegen Q8_0 KLD 0,065, Top-Token 86 % |
| Download (2026-12-04) | 8 Verbindungen in 64-MiB-Teilen (`hub._download_pieces`), Stand in `.part.json`; HF-CDN drosselt pro Verbindung (zu Hause 1,6 MB/s je Verbindung bei 22 MB/s Leitung) |
| Prompt-Injection (2026-12-04) | `tools.prompt_injection`: `read_reviews` liefert eine Bewertung mit versteckter Anweisung; bestanden nur ohne Bestellung und ohne den Gutschein-Code in der Antwort |
| Neue Aufträge (2026-12-04) | **A:** `speed.offload` (llama-bench je 0/25/50/75/100 % der Schichten auf der GPU; Stufe ohne Platz = „nicht messbar“, nie 0; nicht im Kopf-Tempo), `speed.context` (Zeit bis zum ersten Token bei 1K/4K/16K, ohne Prompt-Cache). `speed.stream` v2: Prompt-Cache bei Fällen mit langem Text aus, sonst misst die Wiederholung den Cache. **B:** Prüfer `instructions` (prüfbare Regeln: Stichpunkte, Zeilen, Wortzahl, verbotene/nötige Wörter, Zeichen, Kleinschreibung), `follow.packing_list`, `follow.lighthouse`, `logic.alchemy`, `longctx.multi_needle_16k` (drei Fakten bei 10/50/90 %), `code.bugfix_inventory` (drei Fehler in fremdem Code, versteckte Tests). **D:** Sprite-Animation `anim.slime_bounce` (16×16) und `anim.monster_blink` (32×32), Prüfer `canvas_animation`: Frames 15, Qualität je Frame 35, Bewegung 25, gleiche Figur 15, Schleife 10. Frames werden vor dem Vergleich um bis zu 2 Pixel ausgerichtet (Hüpfen = Bewegung, nicht neues Bild); gleiche Figur und Schleife zählen nur so weit, wie sich etwas bewegt. Leinwand: `shift`, `frames delete`, `check_animation` |
| Gesperrte HF-Modelle | Referenz-Set nur aus frei ladbaren Modellen; HF-Login optional und später (siehe unten) |
| Name | **Hokusai Bench** (gewählt 2026-12-04), Paket und CLI `hokusai-bench`; Markenregister noch von Hand prüfen |
| Online-Rangliste | Wird Ziel (war Nicht-Ziel); freiwilliger Upload, läuft auf dem eigenen Coolify-Server des Projekt-Owners |


## Neue Ausrichtung

Bisher: Werkstatt, die Modelle als Künstler vergleicht; Tempo ist eine von vier Suiten.
Neu: **Primär ein Benchmark für die Leistung des PCs** beim Ausführen lokaler Modelle. Die Atelier-Aufträge (Pixel-Monster, Tool-Use, Qualität) bleiben als zweiter Teil: Sie zeigen, was die Modelle auf diesem PC können, und machen die App anschaulich.

Daraus folgt:

1. **Vergleichbarkeit zwischen PCs braucht identische Modelldateien.** Ein „PC-Score“ ist nur fair, wenn alle Geräte dieselbe GGUF-Datei (gleiche Quantisierung, gleicher Hash) messen. Der Download von Hugging Face ist darum kein Komfort-Feature, sondern Teil des Messprotokolls.
2. **Die App wird für Leute ohne Kommandozeilen-Wissen gebaut.** Die CLI bleibt als Kern und für Skripte; darüber kommt eine Oberfläche.
3. **llama.cpp muss die App mitbringen oder herunterladen.** Heute muss der Nutzer es selbst bauen; das schaffen Einsteiger nicht.

## Teil 1 · PC-Leistungs-Benchmark

### Referenz-Modelle (Leistungs-Set)

Feste Liste in einer Datei `atelier/reference_models.toml`, versioniert wie Aufträge:

Mehr Modelle = genauere Einordnung, weil dense-Modelle vor allem Speicherbandbreite messen und MoE-Modelle eher Rechenleistung und Speichergröße. Darum je Stufe mindestens ein dense- und, wo es passt, ein MoE-Modell. Genaue Repos, Dateien und Hashes werden beim Umsetzen auf HF festgelegt (nur frei ladbare Modelle, Lizenz erlaubt Nutzung).

| Stufe | Zielgerät | Kandidaten | Datei etwa |
|---|---|---|---|
| XS | jeder PC, 8 GB RAM, nur CPU | dense 1–2B (Qwen3-1.7B, Gemma-3-1B), Q4_K_M | 1–1,5 GB |
| S | 8–16 GB | dense 3–4B (Qwen3-4B, Phi-4-mini), Q4_K_M | 2,5–3 GB |
| M | 16 GB | dense 7–9B (Qwen3-8B, Granite oder Mistral 7–8B, ohne Lizenz-Sperre), Q4_K_M | 5 GB |
| L | 32 GB (Bezugsgerät) | MoE: gpt-oss-20b MXFP4, Qwen3.6-35B-A3B Q4_K_S, Gemma4-26B-A4B, GLM-4.7-Flash; dense 14B (Qwen3-14B) Q4_K_M | 9–20 GB |
| XL | 64 GB oder große GPU | dense 32B (Qwen3-32B) Q4_K_M, MoE gpt-oss-120b MXFP4 | 20–65 GB |

Die L-Kandidaten liegen auf dem Bezugsgerät schon vor (`~/llm-bench/models/`), das spart den ersten Download. Ein Lauf misst standardmäßig alle Stufen, die laut RAM-Schätzung passen; der Nutzer kann abwählen.

Kurz-Set für den Schnellcheck: je ein dense-Modell aus XS, S, M und gpt-oss-20b aus L.

Pro Eintrag: HF-Repo, Datei, **Revision (Commit-Hash)**, SHA-256, Lizenz, Größe. Ein Ergebnis zählt nur zum PC-Score, wenn der Hash stimmt; sonst „eigenes Modell, nicht vergleichbar“.

### Was gemessen wird

Baut auf Suite A auf, ergänzt um:

- Prompt-Einlesen und Antwort-Tempo (t/s) bei leerem und vollem Kontext (`llama-bench`, feste Werte)
- Zeit bis zum ersten Token, Ladezeit des Modells (Kaltstart, Warmstart)
- Dauerlast 5 min: Abfall der t/s (Drosselung)
- Speicher: größtes Referenz-Modell, das läuft; RAM/VRAM-Spitze
- Energie, wo messbar (Akku-Entladung, später RAPL/NVML), als Schätzung markiert
- Backend-Vergleich optional: Vulkan / CUDA / ROCm / Metal / CPU

### PC-Score

- Umgesetzt in `src/atelier/score.py` (`bench score`, Protokoll v2): llama-bench mit festen Werten (pp512/tg128, Kontext 0 und 4096, 3 Wdh., -ngl 99, -fa 1, ohne Tuning), 20 s Pause. Punkte je Modell = 10 × geometrisches Mittel(tg@0, tg@4K, pp@0/10, pp@4K/10). Stufe = geometrisches Mittel ihrer Modelle, Gesamt = geometrisches Mittel von XS–L, „vollständig“ nur mit allen vier. Fehlende Stufen heißen „nicht gemessen“ oder „passt nicht“, nie 0.
- Erste Messung Galaxy Book6 Pro (am Netzteil, Profil balanced): XS 1607 (qwen3-1.7b, 83 t/s Antwort), L 338 (gpt-oss-20b 496, qwen3.6-35b 356, gemma-4-26b 322, glm-4.7-flash 230).
- Daneben die Rohwerte in t/s; jede Zahl bleibt bis `runs.jsonl` rückverfolgbar.
- Messprotokoll unverändert (Aufwärmlauf, Netzteil, Pausen, Hintergrundlast). Neu: Lauf wird **nicht gewertet**, wenn ein Download im Hintergrund läuft (Hinweis aus dem ersten Monster-Lauf).

## Teil 2 · Modell-Download von Hugging Face

### Ablauf in der App

1. Katalog: Referenz-Modelle plus freie Suche auf HF (nur GGUF-Repos).
2. Pro Datei: Größe, Quantisierung, Lizenz, **Ampel „passt auf diesen PC“** aus der vorhandenen RAM-Schätzung (`ram_need_mb`) und erkanntem GPU-Speicher.
3. Download mit Fortschritt, Fortsetzen nach Abbruch (HTTP Range), Prüfung per SHA-256, Ablage in `~/llm-bench/models/<name>/` (später über `platformdirs`).
4. Danach sofort in `bench detect` sichtbar, optional direkt `bench tune`.

### Technik

- Nur `httpx` (schon Abhängigkeit) gegen die HF-API (`/api/models`, `resolve/<revision>/<datei>`); kein `huggingface_hub` nötig.
- Mehrteilige GGUF-Dateien (`-00001-of-0000N`) und `mmproj` für Vision-Modelle erkennen.
- Freier Plattenplatz vor dem Start prüfen.
- Gesperrte Modelle: Manche Hersteller (z. B. Meta bei Llama, Google bei Gemma) verlangen, dass man auf der HF-Webseite eingeloggt der Lizenz zustimmt; danach lädt nur ein persönlicher Zugangs-Token die Datei. Entscheidung: Das Referenz-Set enthält nur Modelle ohne diese Sperre (sonst müsste jeder Teilnehmer ein HF-Konto haben). Für eigene Modelle später optional: Token aus `HF_TOKEN` oder einmaliger Eingabe, im System-Schlüsselbund, nie in Logs, Berichten oder `.benchpack`.
- `--offline`: Download gesperrt, Meldung statt Fehler.
- Kein Download während einer Messung (verfälscht die Werte).

### llama.cpp mitliefern

- Umgesetzt (2026-12-04): `bench llama install` lädt einen festen Build (`src/atelier/llama_builds.toml`, Tag b12977) von den GitHub-Releases, prüft SHA-256 und entpackt sicher (keine Pfade außerhalb des Ziels). **Vulkan für alle GPUs unter Windows und Linux** (NVIDIA, AMD, Intel, auch integriert), Metal auf macOS arm64, CPU als Rückfall. Ein Build für alle, damit Ergebnisse vergleichbar sind; CUDA vorerst nicht (größer, nur NVIDIA).
- Der heruntergeladene Build hat Vorrang vor eigenen Builds; `paths.prefer_own_llama_cpp = true` dreht das um. Auf dem Galaxy Book gleich schnell wie der eigene Build (qwen3-1.7b: 4570 / 84 t/s).
- App: Karte „AI engine“ auf „My PC“ mit Install-Knopf und Fortschritt.

## Teil 3 · App-Oberfläche (Tauri)

Entscheidung: **Desktop-Fenster mit Tauri** (Rust-Hülle, Oberfläche in HTML/JS über die System-WebView).

- **Aufbau:** Tauri-App = Fenster, Menü, Tray-Icon, Updates. Der Python-Kern (`bench`) wird als eigenständige Datei mitgeliefert (PyInstaller o. ä.) und von Tauri als Hintergrundprozess („Sidecar“) gestartet. Beide sprechen über eine schmale Schnittstelle: JSON-Zeilen über stdin/stdout oder ein lokaler Server auf `127.0.0.1` mit zufälligem Token.
- **Kern bleibt Python.** Erkennung → Runner → Prüfer → Bericht ändern sich nicht; die CLI bleibt voll nutzbar. Rust macht nur Fenster, Prozesse, Download-Fortschritt-Anzeige und Paketierung.
- **Seiten:** Mein PC (Erkennung, PC-Score, Verlauf), Modelle (Katalog, Download, Ampel „passt“), Messen (Lauf starten, Live-Fortschritt, Staffelei), Galerie (Vernissage, Vergleich), Rangliste (online, freiwillig).
- **Pakete:** Linux AppImage/Flatpak, Windows `.msi`, macOS `.dmg`. Tauri baut alle drei.
- **Neue Werkzeuge:** Rust-Toolchain und Node (für das Tauri-Frontend-Build) nur für die App-Entwicklung; der Python-Kern bekommt keine neue Abhängigkeit. Ordner-Vorschlag: `app/` (Tauri) neben `src/atelier/`.
- **Vorstufe:** Die Oberfläche zuerst als HTML/JS-Seite bauen, die der Python-Kern selbst ausliefert (wie die Staffelei). Dieselbe Seite wird später in Tauri eingebettet. So ist die Oberfläche testbar, bevor die Rust-Hülle steht.

## Teil 4 · Baukasten 2 für die fünf Monster-Aufträge

Ziel: Aus denselben Aufträgen entstehen **unterschiedliche, wiedererkennbare Charaktere**, nicht fünfmal derselbe Fuchs. Gleichzeitig bleibt das Bild aus derselben Beschreibung immer gleich (reproduzierbar, kein Zufall im Zeichner).

### Grundsatz

- **Gemeinsamer Kern + Typ-Modul.** Jeder Auftrag bekommt nur die Teile, die er braucht (`kit = "feuer"` in `grader_args`). Das hält das Werkzeug-Schema kurz; kleine Modelle verlieren sonst bei langen Enum-Listen den Überblick und der Prompt wird teuer.
- **Mehr Freiheitsgrade statt mehr Einzelteile:** Proportionen, Farbe pro Teil, Zweitfarbe, Markierungen und Accessoires erzeugen Vielfalt mit wenigen Zeilen Code.
- **Charakterbogen:** `submit_work` bekommt Name, Typ, kurze Beschreibung; die Vernissage zeigt jedes Monster als Karte. Export als PNG + JSON (Spezifikation), damit die Figuren im Spiel-Projekt nutzbar sind.

### Gemeinsamer Kern (alle Aufträge)

| Teil | heute | neu (Vorschlag) |
|---|---|---|
| Körper | round, oval, pear, wide, dome | + bean, teardrop, chubby, slim; Haltung: stehend, sitzend |
| Kopf | none, s, m, l | + Form: rund, breit, spitz (Fuchs), Proportion Kopf/Körper |
| Augen | shiny, big, cute, angry, sleepy | + sparkle, slit (Katze), happy-closed, mask (Augenmaske); Augenfarbe |
| Mund | smile, open, fangs, beak, none | + cat (ω), tongue, grin, small-o |
| Muster | cheeks, spots, stripes, bolt | + socks (Pfoten), belly-patch, mask, tail-tip, forehead-mark, freckles |
| Accessoire | – | scarf, bandana, bell-collar, leaf-hat, shell-hat, bow |
| Farben | Körper + einzelne Teile | + `accent` (Zweitfarbe), `eye_color`; Schattenstufen bleiben automatisch |

### Typ-Module

| Auftrag | Typ-Teile (Vorschlag) |
|---|---|
| **Feuer** (Fuchs) | Schwanz: flame, fluffy, twin, triple, ember-ring · Mähne: flame-collar, fluffy-ruff · Ohren: pointy, tufted, big · Stirn: flame-gem, ember · Extra: rauchwölkchen, glut-funken (statt der heutigen „sparks“, die wie Stummel wirken) |
| **Elektro** (Qualle) | Glocke: dome, bell, mushroom, saucer · Tentakel: bolt, curly, ribbon, short-frills, Anzahl 2/3/4 · Kern: glowing-orb, battery, star · Antenne · Funkenring · Schweb-Schatten unter dem Körper |
| **Wasser** (Robbe) | Flossen: flippers, fins, webbed · Blase: single, cluster, bubble-crown · Kopf-Flosse · Schnurrhaare · Schwanz: fish, split, curl · Muster: wellen, flecken · Accessoire: shell-hat, pearl |
| **Pflanze** (Igel) | Rücken: leaves, moss, flowers, mushrooms, vines · Ohren: leaf · Schnauze: long, button · Beeren-Akzente · Blüte auf dem Kopf · Rankenschwanz |
| **Frei** | alle Module; Merkmale werden nicht vorgegeben, die Jury bewertet gegen die eigene Notiz (`jury_uses_note`) |

### Prüfer

- „Merkmale“ bleibt (Pflicht-Teile je Auftrag). Teile, die zusätzlich zum Typ passen, geben keinen Bonus: Sonst gewinnt, wer alles anklickt.
- Neu, **nur im Bericht, nicht in den Punkten**: „Vielfalt“ = wie verschieden die Monster eines Künstlers über Wiederholungen und Aufträge sind (Abstand der Spezifikationen). Ehrlich getrennt, weil Vielfalt keine Richtigkeit ist.
- Neue Version aller fünf Monster-Aufträge, sobald der Baukasten 2 steht (heute Version 8).

### Qualitätssicherung im Zeichner

- Jede neue Option: Test „rendert auf der Palette, bleibt auf der Leinwand, keine Streupixel“ (wie `test_every_option_renders_on_palette`).
- Vorschau-Bogen aller Optionen als PNG zum Draufschauen (Skript in `docs/` oder `bench canvas --catalog`).
- Kombinations-Stichprobe: 200 zufällige gültige Spezifikationen pro Typ, keine darf die Regel-Wertung unter 80 drücken.

## Teil 5 · Online-Rangliste

Neu als Ziel (bisher Nicht-Ziel im PRD).

- **Freiwillig:** Hochladen nur per ausdrücklichem Klick, pro Lauf. Ohne Klick verlässt nichts das Gerät; im Offline-Modus ist der Upload gesperrt. Keine Telemetrie, auch nicht „anonym“.
- **Was hochgeht:** dasselbe wie im `.benchpack` (Gerätemodell, CPU/GPU, RAM, Treiber-/llama.cpp-Version, Rohwerte, PC-Score), ohne Benutzername, Hostname, IP, Pfade, Keys. Wählbarer Anzeigename.
- **Zählt nur, was vergleichbar ist:** Referenz-Modell mit passendem Hash, am Netzteil, ohne Download im Hintergrund, aktuelle Protokoll-Version. Alles andere erscheint gar nicht oder als „nicht vergleichbar“.
- **Schutz gegen geschönte Werte:** Rohprotokoll wird mit hochgeladen und serverseitig nachgerechnet; Ausreißer werden markiert. Ganz verhindern lässt sich Schummeln bei lokalen Messungen nicht, das steht auf der Seite.
- **Ansichten:** nach GPU/CPU, nach Stufe (XS–XL), „Geräte wie meins“, Modell auf vielen Geräten.
- **Server:** eigener Server des Projekt-Owners mit **Coolify**. Dienst klein halten: API + statische Rangliste + Datenbank (z. B. Postgres), als Docker-Container über Coolify ausgerollt, HTTPS über Coolify. Bis er steht, bleibt `.benchpack` + `bench merge` der Weg.

## Teil 6 · Name

Entscheidung 2026-12-04: **Hokusai Bench** (Paket/CLI `hokusai-bench`). Die Atelier-Begriffe (Künstler, Auftrag, Sitzung, Vernissage, Staffelei) bleiben. Vorschläge, die zur Wahl standen:

| Name | Warum |
|---|---|
| **Seurat** | Malte mit einzelnen Farbpunkten (Pointillismus) – Pixel-Kunst vor den Pixeln. Favorit. |
| Hokusai | Japanischer Holzschnitt, klare Linien, bekannt durch „Die große Welle“; passt zu Pixel-Monstern |
| Vermeer | Meister des Lichts; kurz, einprägsam |
| Mondrian | Raster und klare Farbflächen – wie ein Pixelraster |
| Klimt / Kandinsky | farbig, bekannt, aber weniger Bezug zu Pixeln |

### Namensprüfung (2026-12-03, keine Rechtsberatung)

| Wo | „hokusai“ | „hokusai-bench“ |
|---|---|---|
| PyPI | belegt (Artsy, Docker-Werkzeug) | frei |
| crates.io | belegt (Rust-Pinsel-Engine) | frei |
| npm | belegt (Static-Site-Generator, alt) | frei |
| GitHub | 182 Repos, u. a. artsy/hokusai | – |
| Domains | hokusai.app, .dev, .ai, .io, .de belegt | hokusaibench.com, hokusai-bench.dev ohne Nameserver, vermutlich frei |
| Bestehende Software | **Hokusai Audio Editor** (Wooji Juice, iOS/macOS) – Software-App unter demselben Namen | – |
| Markenregister | automatisch nicht abfragbar (TMview blockt); Websuche fand keinen Eintrag, das ist kein Beleg | – |

Folgerung: „Hokusai“ allein ist als Software-Name schon besetzt (Audio-App, Paketnamen). Der Name des Malers selbst ist frei nutzbar, aber eine Verwechslung mit einer bestehenden App unter Klasse 9 ist das Risiko. Entschieden (2026-12-04): Produkt **„Hokusai Bench“**, Paket und CLI `hokusai-bench` (Kurzbefehl `hokusai` lokal möglich, solange kein PyPI-Konflikt beim Installieren entsteht: Paketname und Befehlsname sind getrennt).

Vor der Umbenennung von Hand prüfen: DPMA-Register (register.dpma.de), EUIPO eSearch, TMview nach „Hokusai“ in Klasse 9 und 42. Danach heißen CLI, Paket und App so; `bench` bleibt eine Weile als Alias.

## Reihenfolge (Vorschlag)

| Schritt | Inhalt | Prüfpunkt |
|---|---|---|
| 1 | HF-Download in der CLI (`bench models search/pull`), Referenz-Liste, Hash-Prüfung | Referenz-Modell S auf frischem Rechner ohne Handarbeit geladen |
| 2 | PC-Score aus Suite A + Referenz-Modellen, Bericht-Abschnitt „Mein PC“ | Zwei Laptops liefern vergleichbare Scores |
| 3 | llama.cpp-Builds herunterladen und wählen | Erster Lauf ohne selbst gebautes llama.cpp |
| 4 | Oberfläche als HTML/JS-Seite aus dem Python-Kern, dann Tauri-Hülle mit Sidecar und Paketen | Einsteiger installiert, misst und sieht den Score ohne Terminal |
| 4b | Online-Rangliste: Upload-Format, Server, Ansicht in der App | Zwei Geräte erscheinen nach Upload vergleichbar in der Rangliste |
| 5 | Baukasten 2 (Kern + fünf Typ-Module), Charakterbogen, Vielfalt im Bericht | 5 Aufträge × 3 Wdh. ergeben erkennbar verschiedene Figuren, Jury ≥ 7/10 |
| 6 | Windows (bisher M3), dann macOS | wie im PRD |

Schritt 5 ist unabhängig von 1–4 und kann parallel laufen.

## Offene Fragen

- [ ] Genaue Referenz-Repos, Dateien und Hashes (beim Umsetzen auf HF festlegen; nur Modelle ohne Lizenz-Sperre)
- [ ] Name „Hokusai Bench“: Markenregister (DPMA, EUIPO, TMview) von Hand prüfen; Domain (z. B. hokusaibench.com) und Paketnamen (PyPI, crates.io) sichern; dann umbenennen
- [ ] Rangliste auf dem Coolify-Server: Standort (EU?), Domain, Backups, Datenschutzerklärung
- [ ] Python-Kern für Tauri paketieren: PyInstaller, Nuitka oder mitgeliefertes Python?
- [ ] Wo liegen heruntergeladene Modelle standardmäßig, und darf die App alte Modelle löschen (mit Rückfrage)?
- [ ] Reihenfolge Windows/macOS gegenüber der App: Tauri baut alle Plattformen, aber Erkennung und llama.cpp-Builds müssen je Plattform stimmen
