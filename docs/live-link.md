# Live-Link (Freunde testen, Betreiber sieht live zu)

Stand 2026-12-04. Opt-in, aus bis zum Verbinden. Server: https://bench.akca.dev (Coolify).

## Ablauf

1. Betreiber startet den Server (`server/`, Coolify, siehe `server/README.md`) und erzeugt unter `/admin`
   einen Einladungslink `https://<domain>/j/<code>`.
2. Freund fügt den Link in der App ein (Leaderboard → Live link → Connect) oder `bench live join <link> --name <Name>`.
   Der Kern bekommt ein eigenes Geräte-Token, gespeichert in `<data_dir>/live.json` (nur dieser Benutzer).
3. Jeder lange Befehl sendet ab dann: Zustand (Download mit Bytes/Rate, Messung mit Modell/Auftrag/Fortschritt,
   Jury, PC-Score), Hardware-Profil, jede fertige `runs.jsonl`-Zeile, PC-Score, am Ende `report*.html`
   und `summary.csv` bzw. `score.json`.
4. `/admin` zeigt alle PCs, fragt alle 2 s ab.

## Entscheidungen

- **Server nur Standardbibliothek** (http.server + sqlite3): keine Abhängigkeit, ein Container mit Volume `/data`.
  Polling statt SSE, reicht für eine Handvoll Freunde.
- **Kern bleibt ohne neue Abhängigkeit**: `atelier/live.py` nutzt httpx. Hintergrund-Thread, Bündel pro Sekunde,
  Wiederholung bei Fehlern; ein Ausfall des Servers bremst oder bricht keine Messung.
- **Abgleich statt Verlust**: Beim Start (auch `--resume`) und am Ende einer Sitzung geht die ganze `runs.jsonl`
  noch einmal raus; der Server speichert jede Zeile nur einmal (Schlüssel `attempt_key` + Zeitstempel).
- **Datenschutz**: `live.clean()` entfernt Pfade (nur Dateiname bleibt), Benutzername, Hostname und Felder wie
  `token`/`key`/`secret`. Hochgeladene Berichte: Home-Pfad wird ersetzt. Server schreibt kein Zugriffslog (keine IPs).
  `--offline` sperrt den Live-Link. Berichte werden im Admin mit `CSP: sandbox` ausgeliefert (Modell-Ausgaben).
- Ein Einladungslink kann von mehreren Freunden genutzt werden; Widerruf sperrt neue Verbindungen, verbundene PCs
  senden weiter (Gerät im Admin löschen beendet das: 401, der Kern hört still auf).

## Download-Fehler Windows (gleiche Version)

Die Schnellset-Warteschlange lief im Fenster (JS startet das nächste Modell nach dem Ende des vorigen).
WebView2 drosselt Hintergrundfenster; `backgroundThrottling` von Tauri wirkt unter Windows nicht.
Jetzt: `bench models pull id1 id2 …` lädt die ganze Warteschlange in einem Kern-Prozess. Zusätzlich
`atelier/power.py`: Prozess ohne Power-Throttling (EcoQoS aus) und `SetThreadExecutionState`, damit der PC
während Download/Messung nicht schläft. Auf Windows noch nicht getestet.

## Gruppenlinks (v0.2.6)

Zwei Link-Arten im Admin: **Gruppenlink** (`max_devices = 0`, beliebig viele PCs, Dashboard gruppiert danach)
und **persönlicher Link** (`max_devices = 1`, danach 409). Ältere Links gelten als Gruppenlinks.
