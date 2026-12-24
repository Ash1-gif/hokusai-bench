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

## Starten (`start.py`)

- „Run“ startet das Programm des Projekts mit Ausgabe und Eingabezeile in der App. Unter Linux läuft es in derselben Sandbox wie Voltas Befehle: ohne Netz, Schreiben nur im Projekt. Programme mit eigenem Fenster (tkinter, pygame und ähnliche) bekommen zusätzlich Zugang zum Bildschirm. Ohne Sandbox (Windows, macOS) laufen sie mit den Rechten des Nutzers.
- Webseiten öffnen im Browser des Nutzers, nicht im App-Fenster: Code eines Modells soll nicht in die Nähe der App-Befehle kommen. Der kleine Server lauscht nur auf 127.0.0.1 und verlangt einen zufälligen Schlüssel.
- „Let Volta fix it“ schickt nach einem Fehler das Ende der Ausgabe als Auftrag.
- Programme mit eigenem Webserver (Flask, FastAPI und ähnliche) startet Volta noch nicht.

## Dokumente (`docs.py`, `app/ui/markdown.js`)

- Markdown-Dateien erscheinen lesbar neben dem Chat, mit Umschalter auf den Quelltext. Schreibt Volta eine, öffnet sie sich von selbst und wird bei jeder Änderung aktualisiert. „Docs“ zeigt alle Dokumente des Projekts.
- Eigener kleiner Umsetzer ohne Bibliothek. Text wird nur als Text eingesetzt, HTML aus Dokumenten wird verworfen. Bilder nur aus dem Projekt, aus dem Internet wird nichts geladen. Weblinks öffnen im Browser.
- Gelesen wird über einen eigenen kurzen Aufruf (`bench volta <projekt> --docs | --read | --link`), darum geht es auch während eines Auftrags.

## Nachrichten während eines Auftrags

Während Volta arbeitet, bleibt das Textfeld offen. Eine Nachricht geht in den laufenden Auftrag: Denkt das Modell gerade nur nach, beginnt es mit der Nachricht neu zu denken. Sonst liest es sie nach dem aktuellen Schritt. Bis dahin ist die Blase nur umrandet. Endet der Auftrag vorher, kommt der Text zurück ins Feld. Mit leerem Feld ist der Knopf „Stop“.

## Vorschläge für den nächsten Auftrag

Am Ende einer Antwort schreibt das Modell eine Zeile `NEXT: … | … | …` mit zwei oder drei kurzen Nachrichten, die der Nutzer als Nächstes schicken könnte. Bei einer Rückfrage sind es mögliche Antworten. Volta nimmt die Zeile aus der Antwort und die App zeigt sie als Knöpfe. Es gibt dafür keinen zweiten Aufruf des Modells. Fehlt die Zeile, fehlen die Knöpfe.

## Denken

Vier Stufen pro Schritt, gewählt mit dem Wellen-Schieber aus Euler: Still (aus), Ripple (1000 Token, Standard), Wave (2500), The Great Wave (6000, mit Warnung vor zu langem Denken). Beim Arbeiten bewegt sich die Welle und zeigt Token und Token pro Sekunde, laufend gezählt. Die Zeile am Ende eines Auftrags nutzt die Messung des Servers. llama.cpp beendet das Denken beim Limit (`thinking_budget_tokens`). Vorher gab es kein Limit. gpt-oss kann nur weniger oder mehr denken, Modelle ohne Denken zeigen keine Auswahl (`thinks` aus der Chat-Vorlage). „Answer now“ beendet das Denken für den Rest des Auftrags. Wiederholt ein Modell dieselbe Stelle viermal, macht Volta das selbst.

Dauert ein Auftrag länger als eine Minute, schlägt Volta über dem Textfeld eine Pause vor, auch bei geschlossener Welle (strecken, nach 3 Minuten Tee oder Katze, nach 8 Minuten ein Spaziergang), höchstens alle 2 Minuten eine neue. Wartet Volta auf eine Antwort des Nutzers, kommt kein Vorschlag.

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
