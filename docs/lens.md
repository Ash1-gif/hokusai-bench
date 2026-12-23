# Lens: ein Programm weiß, wie seine Ergebnisse entstanden sind

Stand: 23. Dezember 2026. Prototyp in `experiments/lens/`, Messungen in `experiments/bugmap/`, Rohergebnisse auf dem Messrechner dort unter `results/` (nicht im Git). Gehört zu [vision.md](vision.md).

## Die Idee

Du sagst: „Ada hat 12,50 € bezahlt, nicht 12,05 €.“ Lens kennt den Weg, auf dem die Abrechnung entstanden ist, und geht ihn rückwärts: welche Datei, welcher Lauf, welche Funktion, welcher Wert. Ein kleines Modell muss nur noch kleine Fragen zu wenigen Stellen beantworten. Jede Reparatur wird in einer Sandbox ausprobiert, bevor du sie siehst.

## Ausprobieren

Aus dem Ordner des Repositorys, mit einem kleinen Beispielprogramm:

```bash
lens() { .venv/bin/python experiments/lens/lens.py --project experiments/lens/demo/kasse_kaputt "$@"; }
lens run app.py                                 # einmal starten, Lens merkt sich alles
lens map                                        # anklickbare Karte im Browser
lens fix "Ada hat 12,50 Euro bezahlt, nicht 12,05."   # lädt ein Modell, dauert knapp 2 Minuten, fragt vor jeder Änderung
lens undo                                       # letzte Reparatur zurücknehmen
```

Weitere Befehle: `why <Ding>` zeigt die Herkunft, `check` findet nach Änderungen am Code heraus, welche Ergebnisse jetzt anders aussehen und welche Änderung schuld ist. Beide brauchen kein Modell. `mcp` startet einen MCP-Server, über den andere Agenten die Karte befragen und Änderungen gefahrlos ausprobieren können.

## Die Karte (Ontologie)

| Objekt | Was es ist |
|---|---|
| Ding, Fassung | etwas, das man ansehen kann (Datei, Ausgabe), und wie es zu einer Zeit aussah |
| Lauf | ein Start des Programms |
| Eingabe | eine gelesene Datei, mit genauem Stand |
| Code, Funktion | der damalige Stand, mit echten Werten eines Aufrufs |
| Beschwerde, Reparatur | was der Nutzer sagte, und was darum geändert wurde |

Jede Verbindung nennt den Lauf, aus dem sie stammt. Es gibt also keine Vermutungen in der Karte. Gespeichert wird in `.lens/` im Projekt, nichts verlässt den Rechner.

## Zwei Wege zur Ursache

1. **Es war früher richtig.** Lens stellt das Ding mit altem und neuem Code her und probiert Änderungen aus, bis die kleinste übrig bleibt, die den Unterschied macht. Dafür braucht es kein Modell.
2. **Es war nie richtig.** Lens stellt das Ding noch einmal her und zeichnet dabei jeden Aufruf mit echten Werten auf. Das Modell beurteilt jede beteiligte Funktion einzeln, schlägt für die verdächtigsten kleine Reparaturen vor, und jede läuft in der Sandbox. Am Ende wählt es danach, was die Beschwerde erledigt.

## Gemessen

Testprogramm: der Hokusai-Kern selbst mit 144 bekannten Ergebnissen. In jeden Fall wurde automatisch ein kleiner Fehler eingebaut (vertauschtes Vorzeichen, falsche Zahl, fehlendes „nicht“), dazu ein Beschwerdesatz in Alltagssprache. „Ganz repariert“ heißt: alle 144 Ergebnisse sind wieder richtig. Entwickelt wurde an einer Hälfte der Fehler, die Zahlen hier stammen von der anderen, vorher unberührten Hälfte. Ein Versuch pro Fehler.

Diese Prüfung ist aber zu großzügig: Manche Reparatur macht alle 144 Ergebnisse richtig und den Code trotzdem falsch, zum Beispiel indem sie eine Prüfung abschaltet. Darum wurden die bestandenen Reparaturen hinterher noch von Hand mit der ursprünglichen Zeile verglichen („echt“).

| 14 Fehler, qwen3.5-9b | Alle Ergebnisse richtig | davon echt | Sekunden pro Fehler |
|---|---|---|---|
| Lens | 5 | 4 | 311 |
| üblicher Agent (suchen, lesen, ändern, ausführen) | 4 | 3 | 230 |

**Das ist ein Gleichstand, kein Sieg.** Bei 14 Fehlern ist ein Unterschied von einem Zufall, und Lens ist langsamer. Bei Lens stand die kaputte Funktion in 10 von 14 Fällen unter den ersten fünf, und in 8 Fällen war eine Reparatur unter den ausprobierten, die alles richtig macht; in drei davon wählte das Modell am Ende eine andere.

| Dieselben ersten 8 Fehler | Alle Ergebnisse richtig | davon echt | Sekunden pro Fehler |
|---|---|---|---|
| Lens mit Ornith 1.5 9B | 5 | 3 | 366 |
| Lens mit qwen3.5-9b | 2 | 1 | 335 |
| üblicher Agent mit qwen3.5-9b | 2 | 1 | 248 |

Ornith sieht mit Lens am besten aus. Es sind nur 8 Fehler, und Ornith als üblicher Agent wurde nicht gemessen. Ob der Vorsprung am Modell oder an Lens liegt, ist darum offen.

**Agent mit der Karte als Werkzeug** (qwen3.5-9b): 0 von 4, danach war die Zeit um. Der übliche Agent schaffte dieselben 4 auch nicht, Lens einen davon. Die Hoffnung, dass die Mischung einfach besser ist, hat sich bisher also nicht bestätigt.

**Weg 1 ohne Modell** hat sich an echter Git-Geschichte bewährt: Bei 10 Änderungen am Code sahen 9 von 144 Ergebnissen anders aus. Lens nannte für jedes die kleinste Ursache, eine bis drei Änderungen, in 19 bis 66 Sekunden. Bei 21 Änderungen dauerte es bis zu 3 Minuten; dort wurden 12 der 23 veränderten Ergebnisse geprüft, der Lauf wurde dann aus Zeitgründen beendet.

**Drei echte Beispiele mit `fix` und qwen3.5-9b:**

- WG-Kasse, 12,05 € statt 12,50 €: richtig repariert, 97 Sekunden.
- Sprungspiel, Figur fällt durch den Boden: falscher Vorschlag. Die Figur fällt danach immer noch, nur ein Bild im Film sieht anders aus.
- Logo, dem das N fehlt (ein früherer echter Fehler in Hokusai): nicht gelöst. Die echte Reparatur braucht zwei Änderungen zugleich, Lens probiert nur eine Zeile. Mit Weg 1 wird die Ursache dagegen gefunden, sobald ein Stand vorliegt, der noch oder wieder stimmt.

## Grenzen

- Nur Python und nur Linux (Sandbox `bwrap`).
- Das Programm muss einmal unter Lens gelaufen sein und ohne Klicken und Tippen wieder laufen können. Programme mit Fenster und Spiele, die man steuern muss, gehen noch nicht.
- Reparaturen ändern eine Zeile. Fehlende Funktionen oder größere Umbauten gehen nicht.
- Was von Uhrzeit oder Zufall abhängt, meldet Lens als „unklar“.
- Ein Vorschlag kann falsch sein, darum fragt Lens vor jeder Änderung.
