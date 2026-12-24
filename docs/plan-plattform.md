# Plan: Hokusai als Plattform – Volta, Kepler und Euler

Stand 2026-12-21. Ersetzt nicht [plan-app-baukasten.md](plan-app-baukasten.md), sondern baut darauf auf.
Wärme- und NPU-Experimente ruhen. Blender läuft weiter und hat Vorrang: Es ist die Grundlage von Euler.

## Philosophie

- **Where art meets science.** Hokusai ist die Kunst, Volta, Kepler und Euler sind die Wissenschaft darunter.
- Vorbild ist Hokusais Zeichenlehrbuch von 1812: Figuren aus Kreisen und Linien. So baut auch Euler, vom Einfachen zum Ganzen.
- **Gemessen statt geraten:** jede Zahl ist belegt, Schwächen werden gezeigt.
- **Lokal und offen:** läuft auf dem eigenen Laptop, ohne Konto, Open Source.
- **Wenige Dinge, dafür richtig gut.** Lieber streichen als halb fertig ausliefern.
- Jeder Name ehrt eine Person. Die App erzählt ihre Geschichte, ohne zu stören (siehe Teil D).

## Entscheidungen (2026-12-21)

- **Ziel:** Aus der App wird ein professionelles Werkzeug für Leute an der Uni (Studierende, Mitarbeitende), die es selbst installieren. Keine offizielle Einführung durch die Uni, kein Rechenzentrum, keine Freigabe nötig.
- **Einsatz:** Nur auf eigenen Laptops. Kein zentraler Server, keine Konten, keine Kontingente.
- **Open Source, dauerhaft.** Kein Bezahlmodell, keine geschlossene Version.
- **Kreativ-Suiten müssen verlässlich sein**, vor allem Blender (3D), dazu SVG und Leinwand. Bisher gab es dort Deckeneffekte, schwaches Pixelzeichnen und eine unzuverlässige Jury.
- **Design wird komplett erneuert:** ruhig, aufgeräumt, professionell. UI-Framework: **Svelte**.
- **Lizenz: Apache-2.0.**
- **Kein Apple-Developer-Konto.** macOS-Builds bleiben unnotarisiert; die Doku erklärt den ersten Start (Rechtsklick → Öffnen bzw. Systemeinstellungen → Datenschutz & Sicherheit → „Trotzdem öffnen“).
- **Eine Plattform, eine App, drei Teile** mit gemeinsamem Kern:
  - **Hokusai Volta** (bisher Run): lokaler KI-Harness (Modelle verwalten, chatten, lokale API), Alternative zu Ollama und LM Studio.
  - **Hokusai Kepler** (bisher Bench): der bestehende Benchmark, bleibt vollständig erhalten.
  - **Hokusai Euler** (kurz „Kento“ genannt): Design-Studio für 3D-Game-Assets, gebaut mit Blender.
  - CLI bleibt `run` und `bench`, jeder Name bekommt eine erklärende Unterzeile. In diesem Dokument meinen Run und Bench weiter dieselben Teile. Vor der Umbenennung im Code Markenregister prüfen (Volta und Kepler hießen auch Nvidia-Generationen).
- **Reihenfolge:** Erst dieser Gesamtplan, dann programmieren.

## Warum Hokusai statt Ollama oder LM Studio

Das große Ziel steht in [vision.md](vision.md): kleine lokale Modelle reparieren auf dem eigenen Laptop die eigene App. Der Prototyp dazu mit Messwerten: [lens.md](lens.md).

Was beide nicht bieten und was wir schon zur Hälfte haben:

1. **Gemessene statt geratene Einstellungen.** Bench misst auf genau diesem Laptop, welche Einstellung am schnellsten läuft (ngl, KV-Quantisierung, Threads, Kontext, mmap). Run startet jedes Modell mit diesem Profil. Ollama und LM Studio raten nach Faustregeln.
2. **Ehrliche Auskunft vor dem Download.** „Passt auf deinen Laptop: ~14 Token/s, 6,1 GB RAM.“ Die Zahl ist gemessen oder sichtbar als Schätzung markiert.
3. **Pakete zum Teilen.** Eine kleine Datei `.hokusai` mit Modell, System-Prompt, Werkzeugen und Einstellungen. Wer sie öffnet, hat dieselbe Umgebung, z. B. eine Lerngruppe oder ein Tutorium. Kein Server nötig.
4. **Werkzeuge eingebaut.** MCP-Werkzeuge (vorhanden: `mcp_bridge.py`, Leinwand) direkt im Chat.
5. **Offen und offline.** Keine Telemetrie, kein Konto, `--offline` erzwingt nur localhost.

## Architektur

```
Tauri-App (Englisch)                Fremde Programme (VS Code, Obsidian, Open WebUI …)
   │  bench … --json                      │  OpenAI-API / Ollama-API
   ▼                                      ▼
┌──────────────────────── Python-Kern (atelier → hokusai) ─────────────────────────┐
│  Run-Dienst  `hokusai serve`  (127.0.0.1, zufälliger Key, ein Modell zur Zeit)   │
│    Router/Proxy ─► Modellwechsel bei Bedarf ─► llama-server (fester Build)       │
│    Profil-Speicher ◄── Bench-Ergebnisse (tuning.py, score.py)                    │
│  Bench  `hokusai bench …`  (Runner → Grader → Bericht, wie bisher)               │
│  Gemeinsam: detect/, models.py, hub.py, llamacpp.py, server.py, tuning.py        │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- **Engine bleibt llama.cpp.** Run ist ein Dienst, der llama-server startet, stoppt und weiterleitet, genau wie Ollama. Die Regel „kein eigener Inferenz-Server“ bleibt gültig.
- **Ein Modell zur Zeit** (harte Regel bleibt). Wechsel bei Anfrage, Entladen nach Leerlauf (einstellbar, Standard 5 min).
- **Run-Dienst in Python**, nur Standardbibliothek (`asyncio`) plus httpx. Kein FastAPI. Der Proxy-Aufwand ist neben der Inferenz vernachlässigbar. Neu prüfen, falls Messungen etwas anderes zeigen.
- **Bench und Run teilen sich den Dienst.** Läuft ein Bench, pausiert Run und meldet „besetzt“ (sonst wären zwei Modelle geladen, und die Messung wäre verfälscht).
- **App:** neue Tabs Chat und Models, dazu Bench wie bisher. Die App startet `hokusai serve` als Hintergrundprozess und beendet ihn mit.

## Teil B · Bench aussagekräftig machen

Die Unit-Tests laufen (132 grün). Das Problem ist die **Aussagekraft der Aufträge**. Belege aus den offenen Issues:

| Problem | Issues | Lösung |
|---|---|---|
| Messfehler | #11, #2, #12, #5, #4, #3 | einzeln beheben, je mit Regressionstest |
| Deckeneffekt: alle 99–100 Punkte | #6, #7 | Schwierigkeitsstufen, Aufträge mit Luft nach oben |
| Keine Unsicherheit bei n=1 | #8 | mehr Aufträge pro Suite, Bootstrap-Intervalle, „gleichauf“-Markierung |
| Prüfer und Jury ungeprüft | #1, #9, #14 | Referenzantworten pro Auftrag, Jury-Eichsatz |
| Kreativ-Suiten schwach (Pixel 30–90, Teile 96–100, 3D gesättigt) | #6, #7, #10 | Blender-Suite, siehe B5 |

### B1 · Messfehler (zuerst)

#11 (pp bei ngl 0), #2 (Perplexity gemma4), #12 (Vulkan-Tempo), danach die Bericht-Bugs #5, #4, #3.
Jeder Fix bekommt einen Test mit einem echten Log-Ausschnitt als Fixture.

### B2 · Prüfer prüfen

- Pro Auftrag mindestens eine **gute** und eine **schlechte** Referenzantwort in `tests/golden/<auftrag>/`. Ein pytest stellt sicher: gut ≥ Schwelle, schlecht < Schwelle. Ein Prüfer ohne Referenzantworten gilt als unfertig.
- **Jury-Eichsatz:** 20–30 Bilder und Animationen mit bekannter Note. Jury-Abweichung wird gemessen und im Bericht angezeigt. Die Jury bewertet nie ein eigenes Werk (#9).

### B3 · Trennschärfe

- Jede Suite bekommt Stufen (leicht / mittel / schwer). Ziel: Das beste Referenzmodell schafft schwer nicht voll, das kleinste schafft leicht.
- **Varianten aus Seeds:** Aufträge werden aus Vorlagen mit festem Seed erzeugt (andere Zahlen, Namen, Anordnungen). Das gibt mehr Aufträge pro Suite und schützt davor, dass Modelle Lösungen auswendig kennen. Version und Hash gelten pro Vorlage und Seed.
- **Statistik:** Rangliste mit 95-%-Bootstrap-Intervall. Überlappende Intervalle zeigt der Bericht als „gleichauf“.
- **Plausibilitätstest:** In derselben Familie muss das größere Modell bei Qualität vorn liegen (z. B. Qwen 8B vor 1.7B). Wenn nicht, ist der Auftrag verdächtig und wird markiert.

### B4 · Echte Tests in CI

- Ein kleines Modell (≤ 200 MB) läuft in GitHub Actions auf Linux, Windows und macOS durch `bench run --suite quick`. Dieser Smoke-Test fängt Pfad-, Encoding- und Start-Fehler, bevor Nutzer sie sehen.
- Unit-Tests ebenfalls auf allen drei Systemen (bisher nur Linux lokal).

### B5 · Kreativ-Suiten: Blender, SVG, Leinwand (hohe Priorität)

Grundlage ist das Experiment in [blender-experiment.md](blender-experiment.md) (#10). Es wird vom Experiment zur festen Suite G, sobald die Ergebnisse tragen.

- **Erst das Experiment fertig auswerten:** rohes `bpy` gegen schmale Werkzeuge, mit und ohne `look`-Rückmeldung. Daraus folgen die Stufen der Suite (z. B. leicht = schmale Werkzeuge mit Rückmeldung, schwer = rohes `bpy` ohne Rückmeldung).
- **Prüfer liest den Szenengraph** direkt aus Blender (Objekte, Bounding-Boxes, Materialien, Eltern-Kind). Die Jury hilft nur beim Augenschein und zählt nicht in die Punkte.
- **Blender verlässlich einbinden:**
  - Blender finden (Pfad, Version) auf Windows, macOS und Linux. Mindestversion festlegen.
  - Headless-Start mit `--factory-startup`, Zeit- und Speicherlimit, sauberer Abbruch ohne Zombie-Prozesse.
  - Klare Meldung, wenn Blender fehlt oder zu alt ist: „nicht unterstützt“, nie 0 Punkte.
  - Optional: Blender-Download aus der App heraus, wie bei llama.cpp mit festem Build und SHA-256.
- **Tests:** Szenen mit bekanntem Ergebnis (gut, schlecht, schwebend, fehlendes Objekt) als Fixtures, dazu ein CI-Lauf mit echtem headless Blender unter Linux.
- **SVG und Leinwand:** offene Prüfer-Bugs (#1, #6) beheben. Jeder Auftrag bekommt Referenzantworten (B2). Suite E wird durch Blender abgelöst oder als „leicht“ eingestuft.

## Teil R · Hokusai Run

### R1 · Dienst und API
- `hokusai serve`: OpenAI-kompatibel (`/v1/chat/completions`, `/v1/completions`, `/v1/embeddings`, `/v1/models`), Streaming, Modellwechsel, Leerlauf-Entladen.
- Startet jedes Modell mit dem gemessenen Profil, sonst mit `tuning.py`-Schätzung (markiert).
- CLI: `hokusai run <modell>` (Chat im Terminal), `hokusai ps`, `hokusai stop`.

### R2 · App: Chat und Modelle
- Chat-Tab: Verläufe lokal, Markdown und Code, Bilder für Vision-Modelle, Tempo live.
- Models-Tab: Bibliothek mit „passt / knapp / passt nicht“ für diesen Laptop, Download (vorhanden), Import aus Ollama- und LM-Studio-Ordnern (Ollama-Erkennung vorhanden).
- Ein Klick „Diesen Laptop vermessen“: kurzer Bench (≈ 5 min), der die Profile füllt.

### R3 · Anbindung
- Ollama-kompatible Endpunkte (`/api/chat`, `/api/generate`, `/api/tags`), damit vorhandene Werkzeuge ohne Änderung funktionieren.
- MCP-Werkzeuge im Chat, mit Freigabe pro Werkzeug.

### R4 · Pakete zum Teilen
- Format `.hokusai` (TOML + optional Dateien): Modell (Hub-ID + Hash), System-Prompt, Werkzeuge, Einstellungen, Mindest-Hardware.
- Öffnen per Doppelklick, Prüfung „läuft auf deinem Laptop?“ vor dem Download.
- Keine ausführbaren Inhalte im Paket, nur Daten.

Später, nicht in diesem Plan: Dokumente befragen (RAG über Vorlesungs-PDFs), Sprache.

## Teil K · Hokusai Euler (Studio und Motor)

Eigener Teil neben Run und Bench. Euler nutzt Run zum Laden der Modelle und Bench zum Messen, beide funktionieren auch ohne Euler. Ohne Blender ist Euler „nicht unterstützt“, der Rest läuft weiter.

**Studio (sichtbar):**
- Auftrag eingeben, Stil und Stufe wählen. 3D-Vorschau zum Drehen, mehrere Entwürfe nebeneinander, Live-Ansicht beim Bauen.
- Ändern per Satz („Dach höher, Tür rot“), Verlauf mit Zurück, Asset-Bibliothek mit Protokoll und Export.
- Start nur mit 3D. SVG, Sprites und Leinwand bleiben in Bench.

**Motor (unter der Haube):**

- **Ziel (2026-12-21):** bestes Ergebnis für den Nutzer, auch wenn unser Code viel hilft. Fernziel ist eine Pipeline für Spiel-Assets aller Art: Ein Satz als Auftrag (Beispiel: „süße Katze“) ergibt ein brauchbares 3D-Modell, kein 2D-Bild und kein anderes Motiv.
- **Erste Messlatte:** im Schnitt mindestens 90 Punkte auf den Testaufträgen Tisch, Leuchtturm und Schubkarre, nichts schwebt.
- **Aufteilung:** Euler erzeugt pro Modell ein Profil (Quantisierung, Sampling, Prompt, Werkzeug-Schema, Ablauf). Bench misst es gegen das nackte Modell. Run lädt fertige Profile nur, per Schalter abstellbar, und enthält selbst keine Qualitäts-Logik.
- **Ehrlich:** „nackt“ und „mit Euler“ stehen getrennt in der Rangliste, nie gemischt.
- **K1 · Modell passend machen:** Quantisierungen mit `quant.kld` und echten Aufträgen vergleichen, Speicherbedarf aus gemessenen Läufen, beste passende Quantisierung pro Laptop empfehlen.
- **K2 · Werkzeuge und Prompts:** eindeutige Werkzeug-Schemas (Blender: `size` gegen `radius` und `diameter`), konkrete Rückmeldung statt nur Objektliste. **Relative Platzierung** (`place_on(kopf, bauch)`), damit unser Code rechnet und nichts schwebt.
- **K2b · Beispiel-Bibliothek:** geprüfte gute Lösungen speichern und bei ähnlichen Aufträgen zeigen. Lösungen der Testaufträge kommen nie hinein.
- **K2c · Automatische Prompt-Suche:** Prompts und Werkzeug-Texte variieren, auf Entwicklungsaufträgen messen, Bestes behalten.
- **K3 · Ablauf:** bauen, prüfen, reparieren, abgeben. Mehrere Entwürfe, Denk-Budget. Prüfhinweise nur aus allgemeinen Regeln, nie aus dem Grader.
- **K4 · Training (LoRA mit Unsloth):** nur falls K1 bis K3 nicht reichen, Kosten vorher klären.
- **Asset-Pipeline (nach der ersten Messlatte):** Auftrag → Steckbrief (Motiv, Stil, Stufe, Teile, Maße) → Bau in Blender → Prüfung → Reparatur → Export als GLB.
  - **Allgemeine Basis statt Vorlagen pro Motiv.** Wenige Bauweisen, aus denen das Modell wählt und die es kombiniert: Grundformen mit Boolean (Möbel, Kisten, Maschinen), Drehkörper (Vasen, Türme, Flaschen), Profile und Extrusion (Waffen, Schilder, Zäune), weiche Formen mit Metaballs oder Skin-Modifier (Figuren, Tiere, Pflanzen), Wiederholung und Raster (Gebäude, modulare Level-Teile), Streuung (Gras, Steine, Laub).
  - **Komplexitätsstufen,** im Auftrag wählbar. Startwerte in Dreiecken, nach ersten Messungen anpassen: **S1 Minimal** bis 300 · **S2 Low Poly** bis 1 500 (Standard) · **S3 Mittel** bis 8 000 · **S4 Detailliert** bis 30 000. Die Stufe steuert Bauteile, Rundung und Details schon beim Bau, nicht nur ein nachträgliches Ausdünnen. Flache Schattierung ist eine Stilwahl, unabhängig von der Stufe.
  - Prüfung in drei Teilen: Geometrie (3D, geschlossen, nichts schwebt, Maße und Ursprung passen), Stufe (Dreiecksgrenze eingehalten) und Motiv (Jury sieht Renders aus mehreren Winkeln und muss das Motiv blind erkennen). Ob es gefällt, entscheidet der Nutzer.
  - Eigene Entwicklungs- und Testaufträge aus jeder Klasse: Gegenstand, Möbel, Gebäude, Fahrzeug, Pflanze, Figur oder Tier. Ausgewiesen wird die Punktzahl pro Klasse und Stufe, kein Durchschnitt, der Schwächen versteckt.
  - Gegenprobe: ein lokales Bild-zu-3D-Modell, falls Hardware und Lizenz passen.
  - Assets entstehen nur lokal, mit Protokoll (Modell, Prompt, Seed) als Nachweis.
- **Abnahme:** Entwicklungs- und Testaufträge getrennt, eine Änderung pro Test, mindestens 5 Seeds, Zeit und Tokens mitmessen. Übernommen wird nur, was auf Testaufträgen klar gewinnt und keine andere Suite verschlechtert.
- **Reihenfolge:** Messfehler #2, dann K1, K2 mit relativer Platzierung, K2b, K2c, K3, Messlatte prüfen, Asset-Pipeline, danach Entscheidung über K4.

## Teil D · Design erneuern

Bisher: eine Seite mit ~2100 Zeilen Vanilla-JS, HTML und CSS (`app/ui/`). Für Chat, Models und Bench reicht das nicht mehr.

- **Leitbild:** ruhig und aufgeräumt, viel Weißraum, ein Akzent statt bunter Flächen. Hell und Dunkel gleichwertig. Vorbilder für die Sorgfalt: Linear, Raycast, Arc. Hokusai nur als feiner Akzent (z. B. Indigo der Welle im Logo), kein Japan-Kitsch.
- **Design-System zuerst:** Tokens für Farben, Abstände, Schrift, Radien und Schatten. Dazu wenige Bausteine: Button, Input, Karte, Tabelle, Fortschritt, Toast, Dialog, Seitenleiste.
- **Akzentfarbe:** Preußischblau, das Blau der „Großen Welle“. In Hell und Dunkel auf Kontrast prüfen.
- **Symbole** aus Kreisen und Linien: Batterie für Volta, Umlaufbahn für Kepler, Polyeder für Euler. Keine Porträts.
- **Namen erklären, ohne zu nerven:** nie als Popup, nie als Pflicht-Tour.
  - Unter jedem Tab-Titel steht dauerhaft die Funktion, z. B. „Euler · Create 3D game assets“.
  - Beim ersten Besuch folgt eine Zeile zur Person mit „Why Euler?“. Nach dem Schließen oder dem dritten Besuch verschwindet sie, ein kleines Info-Symbol neben dem Titel bleibt.
  - Klick öffnet eine Karte: Symbol, drei Sätze zur Person, ein Satz zum Bezug, Quelle.
  - Leere Ansichten und Ladezeiten dürfen eine Tatsache zur Person zeigen, höchstens eine pro Sitzung. Alle drei Geschichten stehen gesammelt unter Settings → About.
- **Aufbau der App:** Seitenleiste mit Chat · Models · Euler · Bench · Gallery · Settings. Der Run-Status (geladenes Modell, Token/s, RAM) steht immer sichtbar unten.
- **Vernissage zieht mit um:** gleiches Design-System wie die App statt Pixelschrift und Holzrahmen. Werke groß wie Drucke mit Museumsschild (Titel, Künstler, Punkte, Mängel), Tabellen und Rohdaten darunter. Bleibt eine einzelne Offline-Datei, Deutsch und Englisch, alle bisherigen Angaben bleiben erhalten. Sprites weiter scharf auf hellem Grund.
- **Entwurf:** `docs/design/entwurf.html`, erzeugt mit `docs/design/build.py`.
- **Bench beantwortet zuerst eine Frage:** „Welches Modell soll ich nehmen?“ Überschrift nennt die Antwort, darunter eine Zeile pro Modell mit Bild, Urteil in Worten, einem Balken und einer Zahl. Klick zeigt Einzelwerte, „Show every attempt“ alle Versuche mit Streuung. Zu wenige Versuche bekommen keinen Rang. „Gleichauf“ bleibt sichtbar.
- **Technik:** Svelte im `app/`-Ordner. Node-Abhängigkeiten nur dort, der Python-Kern bleibt unberührt.
- **Vorgehen:** erst klickbare Entwürfe von Chat, Models, Euler und Bench, abstimmen, dann bauen. Bench zieht als Erstes um, ohne Funktionsverlust. Keine neue Ansicht im alten Stil.



## Teil P · Professionell und Open Source

Laptops an der Uni: meist Windows und macOS, oft nur integrierte GPU, 8–16 GB RAM, keine Lust auf Terminal.

- **Open Source sauber aufsetzen:** Lizenz Apache-2.0, `CONTRIBUTING.md`, Issue-Vorlagen, Verhaltenskodex. Vor dem Öffentlichmachen die Git-Historie auf Geheimnisse prüfen (Tokens, Live-Link-Server, persönliche Pfade).
- **Signierte Installer.** Ohne Signatur warnen SmartScreen und Gatekeeper, das schreckt die meisten ab. Windows: SignPath Foundation (kostenlos für Open Source, Repo muss öffentlich sein). macOS: ohne Notarisierung (entschieden), Anleitung für den ersten Start.
- **Auto-Update** über das Tauri-Updater-Plugin, signierte Update-Dateien aus GitHub Releases.
- **Installation ohne Adminrechte** (Windows per-user, macOS in `~/Applications`).
- **Schwache Hardware zuerst:** Referenz-Set und Voreinstellungen für 8 GB RAM ohne dGPU testen. Klare Meldung statt Absturz, wenn ein Modell nicht passt.
- **Umbenennung** `atelier` → `hokusai` (Paket, CLI, Datenordner mit Migration). Davor die Markenprüfung abschließen (siehe plan-app-baukasten.md, Teil 6).
- **Rechtliches:** Lizenz festlegen, Datenschutzerklärung (keine Daten verlassen den Laptop, außer Downloads und dem, was man Volta erlaubt), Lizenzhinweise der Modelle beim Download anzeigen.
- **Doku:** Einsteiger-Anleitung mit Screenshots, FAQ „Warum ist mein Laptop langsam?“, Seite zu Paketen.
- **Fehlerberichte:** keine Telemetrie. Stattdessen ein Knopf „Diagnose exportieren“, der eine bereinigte Datei erzeugt (ohne Pfade, Hostnamen, Benutzernamen).
- **Barrierefreiheit:** Tastaturbedienung, Kontraste, Screenreader-Labels.
- **Sprache:** App bleibt Englisch (Konvention). Deutsch als zweite Sprache prüfen, weil viele Nutzer deutschsprachig sind.

## Reihenfolge

1. **K1, K2** Blender-Tests und Euler-Motor bis zur Messlatte. Vorrang vor allem anderen.
2. **D** Design-System und klickbare Entwürfe, parallel zu Schritt 1.
3. **B1, B2, B5** Bench-Messfehler, geprüfte Prüfer, Blender-Suite. Danach Bench ins neue Design.
4. **R1, R2** Run-Dienst, Chat und Models im neuen Design.
5. **K** Euler-Studio: zuerst Gegenstände, Möbel, Gebäude, dann Fahrzeuge und Pflanzen, zuletzt Figuren und Tiere.
6. **B4** CI-Smoke-Test auf drei Systemen (mit headless Blender unter Linux).
7. **P** Repo öffentlich, Lizenz, Signierung, Auto-Update, Umbenennung. Ab hier verteilbar an eine erste Testgruppe (Freunde, Kommilitonen).
8. **B3** Trennschärfe (Stufen, Seeds, Statistik).
9. **R3, R4** Ollama-API, MCP im Chat, Pakete.
10. Öffentliche Rangliste (plan-app-baukasten.md, Teil 5).

## Offene Fragen

- Wann wird das Repo öffentlich? Erst nach P oder schon früher, damit andere mitmachen können?
- Historische Angaben (Lehrbuch 1812, Preußischblau, Texte zu den Personen) vor der Veröffentlichung mit Quellen belegen.
