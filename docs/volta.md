# Volta: Agent für lokale Modelle

Stand: 24. Dezember 2026. Läuft im Terminal und in der App unter Volta, „Workspace“. Noch nicht veröffentlicht.

```bash
bench volta <Projektordner>                 # Gespräch, /undo nimmt die letzte Änderung zurück
bench volta <Projektordner> "Auftrag"       # ein Auftrag
bench volta --json                          # für die App: JSON-Zeilen auf stdin und stdout
.venv/bin/python docs/design/volta/build.py # Entwurf neu bauen: docs/design/volta/volta.html
```

## Bausteine

- `volta/tools.py`: Dateien auflisten, suchen, lesen, ändern, schreiben, Befehl ausführen. Alles bleibt im Projektordner.
- `volta/agent.py`: Ablauf, Freigaben, Rückgängig, Kürzen des Verlaufs, Verbindungen der Karte. Die Ereignisse stehen oben in der Datei.
- `volta/studio.py`: Modell laden (gleicher Weg wie Euler, mit gemessenen Einstellungen, falls vorhanden), App und Terminal.
- `app/ui/volta-app.js`: Startseite (neues Projekt, letzte Projekte, Ordner wählen), frühere Chats, Vorschläge, Verbindung zum Kern. Neue Projekte liegen in `~/Hokusai`.
- `app/ui/volta.js`, `volta.css`: zeichnet die Ereignisse. Der Entwurf nutzt genau diese Dateien mit einem festen Beispiel.

## Karte

- Von oben nach unten: Ursache oben, Wirkung darunter. Keine Linie läuft zurück. Vier feste Spalten waren der erste Versuch und wirkten durcheinander.
- Eine direkte Linie entfällt, wenn ein längerer Weg dasselbe sagt. Was zu nichts führte, steht in einer zugeklappten Karte.
- Verbindungen sind Tatsachen, keine Vermutung über die Gedanken des Modells. Regeln: oben in `agent.py`.

## Erklärung und Geschichten an der Karte

Zuerst steht in einfachen Worten, wozu die Karte da ist und wie man sie liest. Darunter als Beispiel kurze wahre Geschichten, in denen jemand von der Wirkung zur Ursache kam. Sie wechseln alle 40 Sekunden. Eigene Sinnsprüche klangen nach Werbung und sind wieder draußen. Nur Belegtes aufnehmen:

- 1846 Neptun: https://www.nasa.gov/history/175-years-ago-astronomers-discover-neptune-the-eighth-planet
- 1854 Cholera: https://www.londonmuseum.org.uk/collections/london-stories/john-snow-cholera-broad-street-pump/
- 1947 Motte: https://www.si.edu/object/log-book-computer-bug:nmah_334663
- 1964 Antenne: https://www.aps.org/funding-recognition/historic-sites/holmdel-horn-antenna
- 1994 Pentium: https://www.righto.com/2024/12/this-die-photo-of-pentium-shows.html
- 1996 Ariane 5: https://www-users.cse.umn.edu/%7Earnold/disasters/ariane5rep.html
- 1999 Mars-Sonde: https://sma.nasa.gov/docs/default-source/safety-messages/safetymessage-2009-08-01-themarsclimateorbitermishap.pdf

## Freigaben

- Jede Änderung und jeder Befehl fragt nach, „für diese Sitzung“ ist möglich.
- Linux mit `bwrap`: Befehle ohne Netz, schreibbar ist nur der Projektordner (ohne `.git`), der übrige Heimordner ist unsichtbar. Sonst fragt Volta bei jedem Befehl und sagt, dass er nicht abgeschottet ist.
- Rückgängig gilt für Änderungen von Volta. Dateien, die ein Befehl schreibt, werden genannt, aber nicht zurückgesetzt.

## Arbeitsspeicher

`keeper.py` schaut alle 2 Sekunden nach, für Volta und Euler:

- Ein Modell ohne Auftrag wird nach 10 Minuten entladen, bei unter 1,5 GB freiem Speicher schon nach 30 Sekunden. Einstellbar in `bench.toml` unter `[memory]` (`idle_minutes`, `low_mb`).
- Während eines Auftrags entlädt es nie. Wird der Speicher knapp, warnt es und nennt die größten Programme, schließt aber keines.
- Ein wartender Auftrag geht vor.

Laden (`loading.py`, nur Linux mit neuem Kernel): Am 24.12.2026 dauerte das Laden von Qwen4 35B-A3B zweimal 78 bis 90 statt 12 bis 17 Sekunden. Ein weiterer Hänger wurde aufgezeichnet: Dateicache und Grafikspeicher füllen zusammen den ganzen Arbeitsspeicher, dann lagert Linux das halb geladene Modell wieder aus (Grafikspeicher von 13 auf 4 GB), obwohl 13 GB Dateicache frei werden könnten. Warum das nur manchmal passiert, ist offen. Volta und Euler brechen einen solchen Ladevorgang nach frühestens 12 Sekunden ab, schaffen Platz und laden einmal neu. Im aufgezeichneten Fall dauerte das zusammen 46 Sekunden, noch mit späterem Abbruch. Messwerte jedes Ladevorgangs: `loads.jsonl` neben `server.log`.

## Geprüft

Ein echter Lauf an `experiments/lens/demo/kasse_kaputt`: richtige Zeile gefunden, geändert, Programm neu gestartet, 109 Sekunden mit Laden, Modell Qwen4 35B-A3B (IQ2_S). Ein zweiter Lauf mit Qwen3.6 35B-A3B (Q3_K_XL) über die App-Schnittstelle brauchte 152 Sekunden mit Laden. Das Modell änderte zuerst die Ausgabedatei statt des Programms, seitdem steht dazu eine Regel im System-Prompt. Freigabe, Rückgängig, Stopp und Entladen gingen. Ein leichtes Beispiel, kein Beleg für große Projekte. Windows ist ungetestet.

## Offen

API-Dienst (`bench serve`), Optimierer Darwin, MCP, Aufgabenliste.
