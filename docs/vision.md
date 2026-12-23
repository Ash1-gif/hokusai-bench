# Vision: kleine lokale Modelle, die auf gewöhnlichen PCs etwas zustande bringen

Stand: 23. Dezember 2026. Die Richtung kommt vom Nutzer. Volta selbst ist noch nicht gebaut, zum Kern gibt es einen Prototyp: [lens.md](lens.md).

## Das Ziel

Hokusai wird ein allgemeiner Harness mit MCP-Unterstützung, nicht eine Werkstatt für eine bestimmte Art von Projekt. Der Prüfstein: ohne Internet, auf dem eigenen Laptop, die eigene App reparieren. Man sagt in einem Satz, was nicht stimmt, und bekommt eine geprüfte Reparatur.

Ein kleines Modell kann ein großes Projekt nicht überblicken. Darum bekommt es keine freie Hand und viele Werkzeuge, sondern kleine Fragen mit den passenden Belegen. Die Arbeit davor macht Code.

## Die Grundsätze

- **Alles hängt zusammen (Ontologie).** Ergebnisse, Eingaben, Läufe, Funktionen, Beschwerden und Reparaturen sind Objekte mit Verbindungen. Von einem falschen Ergebnis führt ein Weg zurück zur Ursache.
- **Code weiß nicht, was ein Fehler ist.** Er kann aber nachweisen, was woran beteiligt war und was eine Änderung bewirkt. Ob das Ergebnis gewünscht ist, sagt die Beschwerde des Nutzers.
- **Erst ausprobieren, dann vorschlagen.** Jede Reparatur läuft in der Sandbox, bevor der Nutzer sie sieht. Geändert wird nur nach Zustimmung, und es lässt sich zurücknehmen.
- **Keine Arbeit im Leerlauf.** Der PC ist aus oder beschäftigt. Gerechnet wird, wenn eine Aufgabe kommt.
- **Keine Mühe für den Nutzer.** Er muss den Fehler nicht vorführen und nichts mitschreiben.
- **Schwache Laptops zählen.** Ein Modell zur Zeit, wenig Speicher.

## Offen

- MCP-Werkzeuge in dieselbe Karte aufnehmen: Jeder Aufruf eines Werkzeugs wäre ein Objekt mit Eingabe und Ergebnis.
- Andere Sprachen als Python, Programme mit Fenster und Spiele.

# Beispiel: Vibe-Coding eines Spiels

Stand 22. Dezember 2026. Nur ein Beispiel für das, was mit dem Harness möglich sein soll. Nichts davon ist gebaut.

## Der Satz, an dem wir uns messen

„Bau mir ein Low-Poly-3D-Spiel, in dem Katzen über einen Parcours springen. Erst mal nur eine Demo.“
Am Ende steht ein Spiel, das im Browser startet. Alles lief auf dem eigenen Laptop.

Ollama und LM Studio lassen ein Modell reden. Hokusai lässt es etwas fertig bauen, sieht nach, ob es stimmt, und bessert nach. Das ist der Grund, die App zu benutzen. Hokusai ist eine eigenständige App, vom Anspruch her neben Claude Code, LM Studio und Ollama.

## Der Ablauf

1. **Volta plant.** Aus dem Satz wird eine kurze Liste: Spielregeln, benötigte Objekte, Reihenfolge.
2. **Euler baut.** Volta ruft Euler als Werkzeug auf: „eine Katze, Low Poly“.
3. **Ein Prüfer sieht nach.** Er bekommt nur das Bild und die Frage „Was ist das?“, nicht den Auftrag. Sagt er „Hund“, geht die Beschwerde an Euler zurück.
4. **Euler bessert nach.** Nur das Beanstandete ändert sich (gibt es schon).
5. **Volta schreibt das Spiel** und lädt die fertigen Objekte als GLB.
6. **Code prüft das Spiel.** Startet es, gibt es Fehler, lässt sich die Figur bewegen? Fehler gehen zurück an Volta.

## Regeln für den Loop

- **Höchstens drei Runden pro Objekt.** Danach gilt der beste Versuch, und der Nutzer entscheidet. Kein endloses Kreisen.
- **Code prüft zuerst, das Bildmodell danach.** Schwebende Teile und Abstürze erkennt Code sicher und sofort. „Süß“ kann ein kleines Modell nicht verlässlich beurteilen, das bleibt beim Nutzer.
- **Der Nutzer sieht zu und darf eingreifen:** jede Runde erscheint als Bild, mit einem Satz, was beanstandet wurde.
- **Aufrufe ohne Markierung** (`<|tool_call|>` fehlt) nimmt Volta an, für alle Modelle. Der Benchmark nicht.

## Speicher

Nie zwei Modelle gleichzeitig. Zwei Wege, gemessen wird, welcher besser ist:

- **Ein Modell für alles.** Kein Wechsel, braucht aber ein Modell, das plant, programmiert und Bilder versteht.
- **Wechseln.** In unseren Läufen luden qwen3.5-9b, qwen3-4b und das Bildmodell qwen3-vl-8b in etwa 2 Sekunden, wenn die Datei noch im Arbeitsspeicher lag, sonst dauerte es bei qwen3.5-9b 9 Sekunden. Bei gptoss waren es rund 9, bei qwen3.6-35b 13 Sekunden. Bei kleinen Modellen ist Wechseln also bezahlbar. Danach muss der Gesprächsverlauf neu gelesen werden, das kostet zusätzlich.
- Darum bündeln: erst alle Objekte bauen, dann einmal wechseln und alle Bilder prüfen.

## Der schmale erste Weg

Ein Satz, eine Katze, eine Plattform-Demo im Browser. Eine feste Spielvorlage (Laufen, Springen, Ziel) kommt von uns, das Modell füllt Parcours, Regeln und Objekte. Erst wenn das zuverlässig klappt, schreibt das Modell mehr vom Spiel selbst.

Offen: Modellwahl für 16 GB, Bibliothek für das Spiel (three.js läge nahe, neue Abhängigkeit nur nach Rückfrage), Sandbox für den Spielcode.

## Name

„hokus.ai“ liest sich wie Hokusai, die Adresse ist aber schon vergeben (geprüft am 22. Dezember). Vor der Umbenennung Marken und freie Adressen prüfen.
