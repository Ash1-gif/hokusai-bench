# Darwin: Modell passend zum PC

Darwin sucht zu einem Modell die Version (Quantisierung), die Aufteilung auf Grafikspeicher und RAM und die Startoptionen.

## Quantisierung ohne Messung wählen

`bench darwin <repo oder lokaler Name> [--wish fast|balanced|strong] [--json]`

- `quantpeek.py` liest von Hugging Face nur den Kopf jeder GGUF-Datei (einige MB, dann je Version wenige 100 KB). Dort stehen alle Tensoren mit ihrer Größe. Das Modell selbst wird nicht geladen. Ergebnisse liegen in `<data_dir>/quantpeek/`.
- **Verlust:** Ein Bit weniger pro Gewicht macht den Rundungsfehler etwa viermal so groß. Der Fehlerwert ist das Mittel von 4^-Bits über alle Gewichte, mal 35 ergibt die erwartete KL-Divergenz.
- **Aufteilung:** Auf die Karte kommt zuerst, was jedes Token braucht, dann so viele Experten wie passen, der Rest in den RAM.
- **Tempo:** gelesene Bytes pro Token, geteilt durch das Tempo des jeweiligen Speichers. Eine Zahl in Token/s erscheint nur, wenn eine Version des Modells auf diesem PC gemessen ist.
- **Wahl:** kleinste Zeit × e^(Gewicht × Verlust), nur unter Versionen, die höchstens 90 % des Speichers brauchen.

### Prüfung (2026-12-24, Qwen3.6 35B A3B, Bezug Q4_K_XL, `quant.kld`-Text)

| Version | Fehlerwert | KLD gemessen | Faktor | gleiches Top-Token |
|---|---|---|---|---|
| Q4_K_S | 0,0018 | 0,066 | 37 | 90 % |
| IQ4_XS | 0,0061 | 0,236 | 39 | 81 % |
| Q3_K_XL | 0,0095 | 0,284 | 30 | 80 % |

Grenzen: drei Versionen eines Modells, deutscher Prosatext, 5120 Token, und der Bezug ist selbst quantisiert. Die Reihenfolge ist damit gestützt, die absoluten Werte sind Schätzungen. Unterhalb von 3 Bit ist nichts gemessen. Der Verlust vergleicht nur Versionen desselben Modells, nie zwei verschiedene Modelle.

## Grafikspeicher und RAM

Passt ein Modell nicht auf die Karte, misst `tuning.tune` mehrere Reserven (`-fitt`) und Blockgrößen (`-ub`), dann Lademodus, KV-Typ und Threads. Gespeichert werden nur Reserve und Blockgröße, keine Schichtzahlen: Der Server teilt bei jedem Start neu auf, passend zum gerade freien Grafikspeicher.

### Messung (2026-12-24, GTX 1660 Super 6 GB, i7-10700, 16 GB DDR4, gpt-oss-20b mit 12,1 GB, Vulkan)

| Reserve auf der Karte | Blockgröße | Lesen t/s | Antwort t/s | Arbeitsschritt |
|---|---|---|---|---|
| 1024 MiB (llama.cpp allein) | 512 | 431 | 20,8 | 21,8 s |
| 512 MiB | 512 | 443 | 21,7 | 21,0 s |
| 2048 MiB | 512 | 405 | 18,6 | 23,9 s |
| 1024 MiB | 2048 | 663 | 17,4 | 20,9 s |
| 1024 MiB, KV q8_0 | 2048 | 659 | 17,9 | 20,5 s |

Ein Arbeitsschritt sind 4096 gelesene und 256 geschriebene Token. Gewinn gegenüber llama.cpp allein: 6 %, je Einstellung nur ein Durchlauf. Die große Blockgröße liest 54 % schneller, schreibt aber 16 % langsamer. Mehr Reserve kostet Tempo, die Zahl der Threads ändert kaum etwas. Die Suche misst darum nur noch drei Aufteilungen und eine Thread-Zahl.

Ein ganzer Durchgang von Darwin auf demselben PC danach: gpt-oss-20b gewinnt mit 23,1 t/s gegen qwen3-4b mit 71,2 t/s, weil es in unseren Tests stärker und schnell genug ist. Beste Einstellung ist 512 MiB Reserve mit Blockgröße 2048: 19,8 statt 21,9 Sekunden je Arbeitsschritt (10 %), Lesen 429 auf 667 t/s, Schreiben 20,7 auf 18,6 t/s. Etwa 9 Minuten, das meiste davon Laden von der Festplatte.

## In der App

Seite „Optimize“ (`app/ui/darwin.js`, `darwin.css`), gespeist von `bench darwin --json` (`darwin.compete`):

1. Hardware mit einem freundlichen Satz (je nach RAM, VRAM, Kernen).
2. Wettbewerb: pro Modell die beste lokale Version, höchstens sechs. Vorhandene Messungen werden mit Datum übernommen, der Rest wird kurz gemessen. Es gewinnt das stärkste Modell, das schnell genug ist (Mindesttempo je Wunsch: 30, 15 oder 5 Token/s). Die Stärke ist die Reihenfolge `RANKED` aus unseren eigenen Tests, Darwin misst selbst keine Qualität.
3. Quantisierung: dieselbe Welle, mit weniger Bits gröber. Ein Download wird nur empfohlen, wenn er sich klar lohnt.
4. Speicher: gemeinsamer Speicher als ein Becken (andere Programme, Modell, Chat, frei), eigene Grafikkarte als zwei Becken mit den gemessenen Aufteilungen. GB auf der Karte sind geschätzt.
5. Startoptionen, dann das Ergebnis. „Use it in Volta“ speichert die Wahl in `<data_dir>/darwin.json`.

Während der Messung zeigen zwei Anzeigen den echten RAM und die echte CPU-Last (Linux je Kern, Windows gesamt, macOS keine CPU-Anzeige).
