# Blender-Experiment: 3D über MCP statt selbst zeichnen

Stand: 2026-12-20 · Priorität hoch · Issue: #10

## Frage

Zeichnen Sprachmodelle über Blender (Code oder schmale Werkzeuge, mit Bild-Rückmeldung) bessere Werke als direkt auf der Pixel-Leinwand? Und trägt das (1) eine schwerere 3D-Suite und (2) eine Pipeline für Spiel-Assets (3D-Modell → orthografischer Render → Sprite)?

## Warum wir das erwarten

- Freies Pixelzeichnen: 30–90 Punkte. Aufträge aus benannten Teilen (SVG, 3D-Grundformen, `build_creature`): 96–100 Punkte. Die Modelle beschreiben gut, *was* wohin gehört, rastern aber schlecht.
- Gründe: Das Modell sieht sein Bild nicht (kein Rückkanal). Ein 2D-Raster wird als 1D-Text geschrieben, Nachbarschaft muss es rechnen. Pixel-Koordinatenlisten kommen im Training kaum vor, `bpy`-Code, SVG und Three.js dagegen oft. Und 32×32 ist auch für Menschen schwer.
- Bestiarium (`docs/bestiarium.md`): Nicht das Modell war die Grenze (qwen3.6-35b nicht besser als gptoss), sondern die Teile des Baukastens und die Jury.
- Suite E (eigene 3D-Bühne) ist gesättigt: alle Künstler 100 Punkte.

## Aufbau

| Achse | Werte |
|---|---|
| Aufträge | Schneemann (Vergleich mit Suite E) · Low-Poly-Feuer-Fuchs (Vergleich mit `canvas.monster_feuer`) · Schatztruhe mit offenem Deckel (Boolean, Material, Gelenk) |
| Künstler | gemma4-26b-a4b · qwen3.6-35b-a3b · gptoss · Obergrenze: Claude Code (BYOA) |
| Werkbank | (a) rohes `bpy` (b) schmale Tools: `add_shape`, `transform`, `material`, `boolean`, `parent`, `render` |
| Rückmeldung | ohne · mit `look` (Render als Bild zurück, nur für Modelle mit Vision bzw. als Text-Beschreibung des Szenengraphs) |

Pro Kombination 3 Wiederholungen, Temperatur 0,6, Seed 42, Zeitlimit 600 s.

## Messung

- **Prüfer (zählt):** Szenengraph direkt aus Blender lesen (Objekte, Typen, Bounding-Boxes, Materialfarben, Eltern-Kind). Regeln wie in `scene3d.py`: verlangte Objekte vorhanden, Beziehungen (steht auf, liegt in, zwischen), nichts schwebt, Proportionen im Rahmen.
- **Renders:** 4 feste Kamerawinkel, Eevee, 512 px. Ein orthografischer Render mit Toon-Shader und 32×32 Pixeln als Sprite.
- **Vergleich mit dem Baukasten:** Sprite aus Blender gegen das `build_creature`-Sprite desselben Steckbriefs. Jury `jury-qwen3-vl-8b` blind („welches Tier?“, Wahl aus sechs, wie in der Jury-Eichung), dazu Augenschein. Die Jury zählt nicht in die Punkte.
- **Kosten:** Zeit bis zur Abgabe, Anzahl der Tool-Aufrufe und Fehler, Tokens.

## Harte Regeln

- Blender läuft headless (`blender -b --factory-startup`) in einem eigenen Prozess, temporärer Ordner, Zeitlimit, unter Linux ohne Netzwerk. Modell-Code läuft nie in der offenen Blender-Sitzung des Nutzers.
- Gesperrt: Generierung (`generate_3d`, Bild/Video), Asset-Import (Poly Haven, Sketchfab, Poly Pizza), Cloud-Rendering. Gemessen wird nur die eigene Arbeit.
- Blender bleibt optional: ohne Blender gilt der Auftrag als „nicht unterstützt“, nicht 0 Punkte.
- Ergebnisse dieses Experiments nicht mit Suite E mischen (eigene Auftrags-IDs, eigene Versionen).

## Entscheidung danach

1. Blender-Suite ja/nein, und mit welcher Werkbank (roh, schmal oder beides als Stufen).
2. Schlägt die Sprite-Pipeline den Baukasten bei der blinden Jury?
3. Wenn ja: Bestiarium um 3D-Varianten erweitern (Monster als Modell + Sprite-Set mit mehreren Blickrichtungen).

## Ergebnisse

_Noch keine._
