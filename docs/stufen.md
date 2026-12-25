# Stufen und Varianten der Aufträge

Stand: 22. Dezember 2026. Tests und Ergebnis-Seite geprüft, neue Werkzeug-Aufträge mit drei Modellen je einmal geprüft.

- **Leicht** (`level = "easy"`): Mindestens vier Modelle haben den Auftrag in der heutigen Version bearbeitet, und jedes kam auf mindestens 95 Punkte. Solche Aufträge zählen nur als bestanden oder nicht und fließen nicht in die Punkte ein. Hat ein Bereich nur leichte Aufträge, gelten deren Punkte. Am 22. Dezember aus allen gespeicherten Läufen neu bestimmt, leicht sind noch `json.monsters`, `longctx.needle_8k` und `tools.single`. Die übrigen früher leichten trennen schwache Modelle ab.
- **Mittel** (Standard) und **schwer** (`level = "hard"`) zählen gleich viel. „Schwer“ ist bisher nur eine Kennzeichnung für Aufträge, an denen die meisten Modelle scheitern.
- **Ältere Läufe** ohne Stufe bekommen sie aus den heutigen Auftragsdateien, damit alle Läufe gleich gerechnet werden. Ihre Punkte ändern sich dadurch, die Rohdaten nicht.
- **Varianten** (`tasks/variants.py`): Versuch 1 ist der Auftrag aus der Datei, Versuch 2 und 3 haben andere Zahlen. Die Lösung wird berechnet. Bisher nur für die vier Logik-Aufträge, deren Version darum auf 2 steht.

- **Neue Werkzeug-Aufträge**, je ein Versuch, Stufen darum vorläufig:

| Auftrag | qwen3.5-9b | gptoss | phi-4-mini | Stufe |
|---|---|---|---|---|
| `tools.ask_back` (Angabe fehlt, nachfragen) | 100 | 100 | 100 | mittel (qwen3-4b: 0) |
| `tools.outdated_note` (Notiz stimmt nicht mehr) | 100 | 100 | 0 | mittel |
| `tools.budget` (Restgold ausrechnen, höchstens 3 Stück pro Bestellung) | 97,5 | 40 | 0 | mittel |
| `tools.stock_value` (zehn Abfragen, dann vergleichen) | 93,3 | Fehler | 0 | mittel |

  `ask_back` und `outdated_note` gehören zur kurzen Stufe. `stock_value` ist seitdem Version 2: Fünf Aufrufe des Taschenrechners kosten keine Punkte mehr, die Werte oben stammen aus Version 1 (phi-4-mini: Version 2). Bei gptoss konnte llama.cpp die Antwort nicht lesen („does not match the expected peg-native format“). Solche Fehler nennt das Ergebnis jetzt, sie zählen nicht als 0 Punkte.

## phi-4-mini und Werkzeuge

- Die Chat-Vorlage in der GGUF-Datei liest Werkzeuge nur aus der System-Nachricht, llama.cpp übergibt sie getrennt. Das Modell sah sie nie und galt als „ohne Werkzeuge“. `atelier/templates/phi-4-mini.jinja` ersetzt sie, erkannt an der Vorlage selbst. Von den Modellen auf diesem PC ist nur phi-4-mini betroffen.
- Ergebnis: Werkzeuge gehen, aber schlecht, 2 von 11 Aufträgen gelöst. Das Modell schreibt den Aufruf meist richtig als JSON, lässt aber die Markierung `<|tool_call|>` weg, dann ist es nur Text. Geprüft an den rohen Token, der Server verschluckt nichts.
- Entschieden am 22. Dezember: Der Benchmark nimmt Aufrufe ohne Markierung nicht an, er misst das Modell ohne Hilfe. Volta soll sie später annehmen, für alle Modelle.

## Schwere Aufträge für 3D und Vektor (22. Dezember)

Erster Versuch mit gptoss: Burg 39, Tempel 45, Zug 19, Uhr 45, Balkendiagramm 94 (bestanden). Die Bilder passen zu den Urteilen, es fehlen wirklich Teile. Andere Modelle stehen aus.

Haus und Rakete schaffte jedes Modell, in 3D entschied damit allein der Schneemann. Neu, Stufe „schwer“:

- `scene.castle`, `scene.temple`, `scene.train`: viele gleiche Teile, die zueinander passen müssen. Beziehungen zählen 60 von 100 Punkten, bestanden ab 90. Eine falsche Beziehung genügt also zum Durchfallen. Neue Prüfungen in `scene3d.py`: `grid` (Reihen mit gleichen Abständen), `each` (jedes Teil hat seinen Partner), `carried` (Dach liegt auf allen Säulen), `apart` (nichts steckt ineinander).
- `svg.clock` (4:40, der Stundenzeiger steht zwischen 4 und 5) und `svg.bar_chart` (Höhen im Verhältnis der Zahlen): Geometrie wird nachgemessen, nicht geschätzt.
- Die 3D-Bilder zeichneten Säulen vor das Dach darüber und ließen die Rückseite flacher Dächer weg. Behoben, Bilder älterer Läufe bleiben, wie sie sind.

## Fehler in Prüfern (22. Dezember, beim Ansehen der Bilder gefunden)

- `svg.logo_nova` gab 100 Punkte, obwohl keine Bohne zu erkennen war. Neu geprüft werden Rand, Mitte und Lage der Schrift, dazu eine braune Bohne mit Kerbe. Das abgeschnittene „N“ in zwei Bildern war dagegen unser Fehler: Der Zeichner verstand `x="50%"` nicht und setzte still 0 ein, also den linken Rand statt der Mitte. Behoben. Texte müssen jetzt in allen Vektor-Aufträgen im Bild liegen.
- Unvollständige Vektor-Bilder bekamen fast immer genau 60 Punkte. Jetzt gibt es je nach erfülltem Anteil 25 bis 60, bestanden ist es weiterhin nicht. Wegen dieser Änderungen haben alle Vektor-Aufträge eine neue Version.
- `logic.smithy` brach bei sechs gespeicherten Versuchen am Längenlimit ab. Version 3 erlaubt 4096 statt 1536 Tokens.

## „Your call“

Vor jedem Auftrag kann der Nutzer tippen, ob das Modell ihn schafft. Am Ende steht, wie oft er richtig lag. So hat das Warten einen Reiz, und man lernt sein Modell kennen. Die Tipps zählen nie zu den Punkten und werden nicht gespeichert.

Weitere Ideen, noch nicht gebaut:

- **Werkstatt-Wand:** Jedes fertige Bild erscheint während des Laufs sofort als gerahmter Druck.
- **Blindes Duell:** Zwei Bilder ohne Namen, der Nutzer wählt das schönere, danach wird aufgedeckt, wer es war. Ergibt nebenbei eine Rangliste nach Geschmack, getrennt von den Punkten.
- **Holzschnitt pro Lauf:** Aus den Ergebnissen entsteht ein eigenes Bild: Wellen aus dem Tempo, der Fuji aus den Punkten, die Sonne aus der Uhrzeit. Zum Teilen.
- **Charakter statt Zahl:** ein Satz pro Modell, aus Messwerten abgeleitet, zum Beispiel „schnell, zeichnet gern, erfindet manchmal Antworten“.

## Rangliste

- Zwei Modelle teilen sich einen Rang („level“), wenn ihr Abstand auf den gemeinsamen Aufträgen im Zufall liegt (gepaarter Vergleich, t-Verteilung, 95 %). Verglichen werden nur identische Aufträge (gleicher Hash), ohne die leichten. Dieselbe Regel gilt für den Ergebnis-Satz nach einem Lauf. Tempo ist gemessen, dort zählt jeder Unterschied.
- Pro Modell zählt der Lauf mit den meisten Bereichen, bei Gleichstand der neueste. Ein kurzer Teil-Lauf verdrängt also keinen vollen mehr.
- Nur teilweise getestete Modelle stehen darunter ohne Rang. Übersprungene Aufträge stehen als Zahl dabei.

## Laufzeit

Die Anzeige nannte für Wave 45 Minuten, das war falsch geschätzt. Drei gespeicherte Läufe mit gptoss, qwen3.6-35b-a3b und qwen3-vl-8b brauchten 14 bis 17 Minuten ohne Laden und Bild-Jury. Der volle Lauf am 22. Dezember brauchte mit Tempo-Messung 20 Minuten (phi-4-mini), 16 (qwen3-4b) und 48 (qwen3.5-9b). Die App nennt jetzt 30 Minuten. Kürzen ist damit nicht nötig.

Offen: neue Werkzeug-Aufträge mit weiteren Modellen, schwere 3D-Aufträge, Varianten für die übrigen Bereiche.
