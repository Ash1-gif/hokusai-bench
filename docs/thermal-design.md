# Wärme und Takt auf dem Testlaptop (Experiment, getrennt vom Kern)

Runde 1 bis 3 und die PL1-Messungen stehen in [npu-experiment.md](npu-experiment.md). Runde 4 (Quants unter Dauerlast, parallele Anfragen) folgt dort. Score und Bericht bleiben unverändert.

## Runde 5: Takt pro Phase (2026-12-18)

**Hypothese H1:** Decode hängt kaum am GPU-Takt, Prefill stark. Wenn das stimmt, verschwendet Decode bei hohem Takt Wärme, die man für Prefill aufheben könnte.

### Aufbau

- Skript: `experiments/thermal/clock_phase.py`. Rohdaten: `experiments/thermal/result-clock-phase.json` und `result-clock-phase-retest.json` (nicht im Git).
- Modell: Qwen3.6-35B-A3B UD-Q4_K_S, Flags aus dem Tuning (`-lm none --n-cpu-moe 0`), `-ngl 99 -fa on`. llama-bench aus llama.cpp b12977 (Vulkan).
- Phasen getrennt: Prefill `-p 2048 -n 0`, Decode `-p 0 -n 256`.
- Takt-Obergrenze über den xe-Treiber: `/sys/class/drm/card1/device/tile0/gt0/freq0/max_freq`. Original 2500 MHz, `min_freq` 900 MHz. Für die Messung mit `chmod o+w` freigegeben. Das Skript hat am Ende 2500 MHz zurückgesetzt und den Wert geprüft.
- Stufen 1000, 1400, 1800, 2200, 2500 MHz. Zwei Runden, die zweite in umgekehrter Reihenfolge der Stufen und der Phasen.
- Jeder Test startet kühl: unter 60 °C und MMIO-PL1 = 35 W. Davor 10 s Leerlauf ohne geladenes Modell (Median 4,3 W) als Bezug für „J über Leerlauf“.
- Messfenster: nur die gemessenen Wiederholungen von llama-bench (15–23 s). Laden des Modells und Aufwärmlauf (10–18 s) zählen nicht. Das Fenster endet mit der Ergebniszeile (Ausgabe zeilengepuffert über `stdbuf -oL`) und beginnt um die Summe von `samples_ns` früher.
- Anzahl Wiederholungen je Stufe so gewählt, dass Aufwärmlauf und Messung unter rund 25 s bleiben: Prefill 3 (1000 MHz) bis 8 (2500 MHz), Decode 2–3.
- Telemetrie alle 0,25 s: `act_freq`, Drossel-Gründe, MMIO-PL1, `coretemp`, RAPL des ganzen Chips.
- Am Netzteil, Profil `performance`. Keine Downloads und keine Aufträge mit Code-Ausführung während der Messung.
- **Lage des Laptops:** Runde 1 und der erste Test von Runde 2 (Decode 2500 MHz) liefen flach auf dem Tisch, ab 14:16 stand der Laptop erhöht. Der Test Prefill 2500 MHz in Runde 2 fiel genau in das Anheben (siehe unten).

### Ergebnis (Median aus zwei Runden)

| Takt | Prefill t/s | Prefill W | Prefill J/Token (über Leerlauf) | Decode t/s | Decode W | Decode J/Token (über Leerlauf) |
|---|---|---|---|---|---|---|
| 1000 | 372 | 15,5 | 0,042 (0,028) | 26,2 | 17,8 | 0,68 (0,52) |
| 1400 | 519 | 19,1 | 0,037 (0,028) | 30,1 | 20,2 | 0,67 (0,51) |
| 1800 | 643 | 25,9 | 0,040 (0,033) | 32,1 | 22,5 | 0,70 (0,58) |
| 2200 | 764 | 32,3 | 0,042 (0,037) | 33,3 | 26,5 | 0,80 (0,67) |
| 2500 | 836* | 40,3 | 0,048 (0,044) | 34,0 | 30,8 | 0,91 (0,77) |

\* Prefill 2500 MHz ohne Drossel: Runde 1 840 t/s, Nachmessung 1 832 t/s. Mit kurzer Drossel `pl1`: Runde 2 792 t/s (während des Anhebens, `act_freq` zeitweise 1000 MHz), Nachmessung 2 799 t/s (`pl1` in 24 % der Messpunkte, `act_freq` bis 1700 MHz).

- Die Takt-Grenze hielt in allen Tests: `act_freq` lag auf der Stufe (Decode bei 1000 MHz kurz 900 = `min_freq`).
- Zwischen den Runden weichen t/s um höchstens 2,5 % ab (außer dem gestörten Test). Erhöht lag die Chip-Leistung teils etwas niedriger (z. B. Prefill 1800 MHz: 27,2 W flach, 24,6 W erhöht). Möglich ist weniger Leckstrom bei kühlerem Chip. Erhöht kühlte der Chip zwischen den Tests in 5–20 s statt 15–45 s unter 60 °C.

### Auswertung

**Prefill** wächst fast mit dem Takt: 2,5-facher Takt ergibt 2,25-fache t/s. Die Leistung steigt stärker (2,6-fach). J/Token gesamt bleibt mit 0,037–0,048 in einem engen Band, über dem Leerlauf steigt der Wert von 0,028 auf 0,044.

**Decode** wächst nur unterhalb von 1800 MHz deutlich mit dem Takt:

| Schritt | Decode t/s | Leistung |
|---|---|---|
| 1000 → 1400 | +14,7 % | +13,7 % |
| 1400 → 1800 | +6,5 % | +11,4 % |
| 1800 → 2200 | **+3,7 %** | +17,6 % |
| 2200 → 2500 (300 MHz) | +2,4 % (auf 400 MHz hochgerechnet +3,2 %) | +16,4 % |

- **Knick der Decode-Kurve: 1800 MHz.** Ab dort bringen +400 MHz weniger als 5 % t/s. Beide Runden zeigen das einzeln: +4,0 % und +3,4 % für 1800 → 2200.
- Decode bei 1800 statt 2500 MHz: −5,8 % t/s, −27 % Chip-Leistung (22,5 statt 30,8 W), −22 % J/Token.
- Zum Vergleich Prefill bei 1800 statt 2500 MHz: −23 % t/s bei −36 % Leistung. Beim Prefill kostet ein niedriger Takt also echtes Tempo.

**Zu H1:**
- Bestätigt: Prefill hängt stark am Takt, Decode oberhalb von 1800 MHz kaum. Oberhalb des Knicks wird beim Decode vor allem Wärme erzeugt.
- Genauer als die Hypothese: Unterhalb von 1800 MHz hängt auch Decode am Takt (+25 % von 1000 auf 1800 MHz). „Kaum“ gilt nur oberhalb des Knicks.
- Noch nicht gezeigt: dass die gesparte Wärme dem Prefill später nützt. Gemessen sind nur einzelne Phasen aus kühlem Zustand.
- Prefill mit 2500 MHz zieht rund 40 W, also deutlich über dem MSR-PL1 von 25 W. Selbst aus kühlem Zustand greift `pl1` bei Prefill mit 2500 MHz teils schon nach etwa 20 s (Nachmessung 2). Das Turbo-Guthaben ist beim Prefill also schnell verbraucht. Ein Tempomat, der Decode am Knick hält, schont genau dieses Guthaben.
- Im Dauerbetrieb fällt der Takt ohnehin auf 1400–1650 MHz (PL1-Messungen in npu-experiment.md), also unter den Knick. Ein Nutzen ist daher vor allem bei Last mit Pausen zu erwarten (Agenten-Schritte, Chat), weniger bei Dauerlast.

### Vorbehalte

- Die Erwärmung in °C/s streut stark und ist teils negativ: `coretemp` liefert nur ganze Grad, die Fenster sind kurz. Die Leistung in W ist das verlässlichere Maß.
- Nur ein Modell (MoE, 3B aktiv) und Decode ohne Kontext (`-p 0`). Bei langem Kontext hat Decode mehr Rechenanteil und reagiert vermutlich stärker auf den Takt.
- Leerlauf ohne geladenes Modell, Werte zwischen 3,4 und 6,4 W.

### Parameter für einen späteren Tempomat-Prototyp

- Decode: Obergrenze 1800 MHz.
- Prefill: voller Takt (2500 MHz).
- Nächster Test: Dauerbetrieb wie bei `sustain`, einmal mit vollem Takt, einmal mit Tempomat. Vergleich: Gesamt-t/s, Prefill-t/s nach 2–4 min, Zeitpunkt, an dem MMIO-PL1 fällt, und J/Token.

## Stand und nächste Schritte (2026-12-18, pausiert)

**Tempomat-Test: bereit, noch nicht gestartet.**
- Skript: `experiments/thermal/tempomat.py`. Kurzer Test mit Qwen3-1.7B und einer Ersatzdatei für `max_freq` lief durch.
- Varianten: A 2500 MHz durchgehend · B 2500 MHz bis zum ersten Token, Decode 1800 MHz, Pause 2500 MHz · C wie B mit Decode 1400 MHz.
- Feste Liste (Seed 7): 20 Anfragen, 2000–2080 Prompt-Token, 300 Antwort-Token, Pausen 15–45 s. Jede Variante startet kühl. Runde 1 A→B→C, Runde 2 C→B→A. Laptop erhöht. Dauer etwa 90 min.
- Start (vorher `sudo chmod o+w …/max_freq` und `sudo chmod o+r …/intel-rapl:0/energy_uj`):
  `systemd-inhibit --what=sleep:idle experiments/npu/.venv/bin/python -I -u experiments/thermal/tempomat.py`

**Quants unter Dauerlast (`sustain`): nur Q4_K_S fertig.**
- Q4_K_S, Laptop erhöht, 4 min Dauerlast: 27,4 t/s gesamt, erste 30 s 32,0, letzte 60 s 27,7 · 0,96 J/Token (0,78 über Leerlauf) · Chip 26,2 W.
- Erhöht bleibt MMIO-PL1 die ganzen 4 min bei 35 W, Temperatur 71–76 °C (flach: 81–88 °C, MMIO-PL1 fiel auf 22 W). Der Takt pendelt trotzdem bei 1800–1850 MHz: Erhöht begrenzt das MSR-PL1 von 25 W, nicht die Temperatur.
- Nur das Log ist erhalten, keine Einzelwerte pro Antwort: `experiments/npu/result-sustain-elevated-q4ks.log`. `sustain` speichert inzwischen nach jedem Quant (`result-sustain-<label>-partial.json`).
- Nachholen: IQ4_XS und Q3_K_XL mit `--ppl` (Dateien liegen unter `~/llm-bench/models/qwen3.6-35b-a3b-ud-iq4_xs/` und `…-ud-q3_k_xl/`), Laptop erhöht.

**Danach:** `parallel` (`-np 1 2 4`), dann der Plan „Energie pro gelöster Aufgabe“ (RAPL-Logger, Zeiten pro Auftrag in runs.jsonl, `cache_n`, Denk-Token über `/tokenize`).
