# Neue, schwerere Aufträge (v0.2.6)

Anlass: Ein Windows-Test (qwen3-8b, quick) bestand 11 von 15 Aufträgen, die meisten mit 100 Punkten. Die Punkte
trennten Modelle kaum. Neu, alle in `quick`:

| Auftrag | Prüfer | Schwierigkeit |
|---|---|---|
| `code.dungeon_keys` | 12 versteckte Tests | BFS über Zustand (Feld + Schlüssel), Eingabeprüfung, 80×80 in < 1 s |
| `logic.smithy` | Zahlen nach `ANTWORT:` | Wochentage, Ausschuss jedes 10. Stück, Abbruch genau beim Ziel (15, 66) |
| `tools.bulk_order` | Szenario, Optimum 7 Aufrufe | Lager + Preise für 2 Artikel, Mengengrenze 3 zwingt zum Aufteilen, Summe 150 |
| `follow.quest_log` | 8 prüfbare Regeln | festes Format, Stichpunkt-Längen, Pflicht- und Verbotswörter |

Geprüft mit Musterlösungen (Code: richtige Lösung 12/12, naive BFS ohne Schlüssel 5/12) und echten Läufen:
qwen3-1.7b 8 / 0 / 40 / 88 Punkte, gpt-oss-20b 100 / 100 / Zeitlimit / 100 (Denk-Schleife; seitdem
`max_tokens_reasoning = 4096` für `tools.bulk_order`).

Bewusst nicht dabei: 32K-Kontext. Der Runner startet den Server mit dem größten Kontext aller Aufträge einer
Sitzung; 32K würde auf Karten mit wenig VRAM alle anderen Aufträge verlangsamen. Erst sinnvoll, wenn der
Kontext pro Auftrag gewählt wird.
