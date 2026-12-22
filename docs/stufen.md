# Stufen und Varianten der Aufträge

Stand: 22. Dezember 2026. Tests und Ergebnis-Seite geprüft, neue Werkzeug-Aufträge noch nicht mit Modellen geeicht.

- **Leicht** (`level = "easy"`): In den gespeicherten Läufen kam jedes Modell auf mindestens 95 Punkte. Solche Aufträge zählen nur als bestanden oder nicht und fließen nicht in die Punkte ein. Hat ein Bereich nur leichte Aufträge, gelten deren Punkte. Sechs der neun wurden von höchstens drei Modellen bearbeitet, die Einstufung ist dort vorläufig.
- **Mittel** (Standard) und **schwer** (`level = "hard"`) zählen gleich viel. „Schwer“ ist bisher nur eine Kennzeichnung für Aufträge, an denen die meisten Modelle scheitern.
- **Ältere Läufe** ohne Stufe bekommen sie aus den heutigen Auftragsdateien, damit alle Läufe gleich gerechnet werden. Ihre Punkte ändern sich dadurch, die Rohdaten nicht.
- **Varianten** (`tasks/variants.py`): Versuch 1 ist der Auftrag aus der Datei, Versuch 2 und 3 haben andere Zahlen. Die Lösung wird berechnet. Bisher nur für die vier Logik-Aufträge, deren Version darum auf 2 steht.

- **Neue Werkzeug-Aufträge**, Stufe vorerst „mittel“, bis Modelle sie bearbeitet haben: `tools.budget` (Restgold ausrechnen), `tools.outdated_note` (Notiz des Nutzers stimmt nicht mehr), `tools.ask_back` (Angabe fehlt, nachfragen statt bestellen), `tools.stock_value` (zehn Abfragen, dann vergleichen). Die beiden mittleren gehören zur kurzen Stufe.

## Rangliste

- Zwei Modelle teilen sich einen Rang („level“), wenn ihr Abstand auf den gemeinsamen Aufträgen im Zufall liegt (gepaarter Vergleich, t-Verteilung, 95 %). Verglichen werden nur identische Aufträge (gleicher Hash), ohne die leichten. Dieselbe Regel gilt für den Ergebnis-Satz nach einem Lauf. Tempo ist gemessen, dort zählt jeder Unterschied.
- Pro Modell zählt der Lauf mit den meisten Bereichen, bei Gleichstand der neueste. Ein kurzer Teil-Lauf verdrängt also keinen vollen mehr.
- Nur teilweise getestete Modelle stehen darunter ohne Rang. Übersprungene Aufträge stehen als Zahl dabei.

## Laufzeit

Die Anzeige nannte für Wave 45 Minuten, das war falsch geschätzt. Drei gespeicherte Läufe mit gptoss, qwen3.6-35b-a3b und qwen3-vl-8b brauchten 14 bis 17 Minuten ohne Laden und Bild-Jury. Die App nennt jetzt 25 Minuten. Langsamere Modelle brauchen länger, qwen3.5-9b geschätzt etwa 30. Kürzen ist damit nicht nötig.

Offen: neue Aufträge mit einem kleinen und einem großen Modell eichen, schwere 3D-Aufträge, Varianten für die übrigen Bereiche.
