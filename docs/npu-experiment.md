# NPU-Experiment (getrennt vom Kern)

Stand 2026-12-18. Ziel: kleine Modelle (1–3B) auf der NPU neben dem großen Modell auf der iGPU. Qwen4 bleibt auf Vulkan. Score und Bericht bleiben unverändert.

## Warum nicht für große Modelle

- NPU und iGPU teilen sich denselben LPDDR5X-Speicher. Die Antwortgeschwindigkeit hängt an der Speicherbandbreite, darum wird die NPU nicht schneller als Vulkan. Vorteil, falls vorhanden: weniger Strom.
- Das OpenVINO-Backend von llama.cpp rechnet die Gewichte auf der NPU auf 4 Bit um (nur Q8_0 und Q2_0 bleiben). Feste Tensorformen bedeuten kleinen Kontext. Ein 35B-MoE belegt fast den ganzen Speicher.

## Stand auf dem Testlaptop (Core Ultra X7 358H, Fedora 44)

- Kernel-Treiber `intel_vpu` ist geladen, `/dev/accel/accel0` ist für alle lesbar (`crw-rw-rw-`). Firmware `intel-npu-firmware` ist installiert.
- Es fehlt der Level-Zero-Treiber für den Benutzerbereich. OpenVINO 2026.5.1 (pip) sieht darum nur `['CPU']`.
- Das Fedora-Paket `openvino` ist 2025.1 und damit zu alt. OpenVINO kommt deshalb aus pip in eine eigene venv: `experiments/npu/.venv`, `openvino-genai==2026.5.1.0`, schon angelegt. Das Paket `atelier` bekommt keine neue Abhängigkeit.

## Pakete (selbst mit sudo ausführen)

```bash
sudo dnf install intel-npu-driver oneapi-level-zero intel-npu-compiler
```

- `intel-npu-driver` 1.32 (updates) liefert `libze_intel_npu.so` und braucht `oneapi-level-zero` (Loader).
- `intel-npu-compiler` (2025.1) liefert `libnpu_driver_compiler.so`. **Getestet: zu alt.** Beim Kompilieren meldet er `ZE_RESULT_ERROR_UNKNOWN … vclAllocatedExecutableCreate2`. `NPU_COMPILER_TYPE=PLUGIN` geht auch nicht, denn das pip-Paket enthält keinen Compiler.
- Lösung ohne Systemänderung: `libnpu_driver_compiler.so` aus Intels Paket 1.32.0 nehmen. Es steht auf GitHub unter `intel/linux-npu-driver`, Release `v1.32.0`, Datei `intel-driver-compiler-npu_…ubuntu24.04_amd64.deb`. Die Bibliothek nach `~/llm-bench/npu/driver-1.32.0/lib/` entpacken und mit `LD_LIBRARY_PATH=~/llm-bench/npu/driver-1.32.0/lib` starten. Danach kompiliert Qwen3-1.7B in 10 s, beim zweiten Mal aus dem Cache in 2 s.
- Herkunft der Bibliothek:
  - Paket: Intel linux-npu-driver v1.32.0 (Build 20260402-23905121947, für Ubuntu 24.04), veröffentlicht am 2026-04-03.
  - Download: `https://github.com/intel/linux-npu-driver/releases/download/v1.32.0/linux-npu-driver-v1.32.0.20260402-23905121947-ubuntu2404.tar.gz`
  - SHA-256 des Archivs: `20022aa0514d37c3bdc4c5203e273b917f3b3c0a5a66e22b727c2bac63e2a088`
  - Darin `intel-driver-compiler-npu_1.32.0.20260402-23905121947~ubuntu24.04_amd64.deb`, daraus `usr/lib/x86_64-linux-gnu/libnpu_driver_compiler.so`.
  - SHA-256 der Bibliothek: `8563258adc18c2fb272208573084fbac984811a8fad46c66fded15480ae778bb`
  - Signatur geprüft (2026-12-18): `gpg --verify intel-driver-compiler-npu_….deb.asc` meldet „Good signature from Jozef Wludzik (Linux NPU Driver Release) <jozef.wludzik@intel.com>“, signiert am 2026-04-02. Schlüssel-Fingerprint `EA26 7657 A608 300C 296B 8F8A D52C 9665 A407 7678`, geholt von keys.openpgp.org. Den Schlüssel nennen die Release-Notes von v1.32.0 im Abschnitt „GPG sign & Verify deb packages“ als offiziellen Schlüssel. Er ist in gpg nicht als vertrauenswürdig markiert („unknown“), und die Prüfung lief in einem eigenen GNUPGHOME.
  - OpenVINO meldet danach `NPU_COMPILER_VERSION` 458781, vorher 458754 mit dem Fedora-Paket.
- Danach prüfen:

```bash
experiments/npu/.venv/bin/python -I -c "import openvino as ov; print(ov.Core().available_devices)"
```

  Erwartet: `NPU` steht in der Liste.

## Modell

Die NPU braucht symmetrische INT4-Gewichte. Für den Export `torch==2.9.*` verwenden: In torch 2.16 fehlt `torch.jit.trace`. Außerdem `torchvision` entfernen, weil die Version nicht zu torch passt. `OpenVINO/Qwen3-1.7B-int4-ov` ist asymmetrisch (INT4_ASYM, Gruppen von 128) und passt darum nicht. Selbst exportieren, mit eigenen Werkzeugen nur in der venv:

```bash
uv pip install --python experiments/npu/.venv/bin/python "optimum-intel[openvino]"
experiments/npu/.venv/bin/optimum-cli export openvino -m Qwen/Qwen3-1.7B \
    --weight-format int4 --sym --ratio 1.0 --group-size -1 ~/llm-bench/npu/qwen3-1.7b-int4-sym-ov
```

Für den Vergleich mit Vulkan dient dasselbe Modell als GGUF: `~/llm-bench/models/qwen3-1.7b/Qwen3-1.7B-Q4_K_M.gguf`. Die Quantisierung ist nicht identisch (INT4 pro Kanal gegen Q4_K_M). Das muss in der Auswertung stehen.

## Messung

```bash
LD_LIBRARY_PATH=~/llm-bench/npu/driver-1.32.0/lib \
experiments/npu/.venv/bin/python -I experiments/npu/npu_vs_vulkan.py \
    --ov-model ~/llm-bench/npu/qwen3-1.7b-int4-sym-ov \
    --gguf ~/llm-bench/models/qwen3-1.7b/Qwen3-1.7B-Q4_K_M.gguf
```

- Läuft nur im Akkubetrieb, außer mit `--allow-ac` (dann ohne Strommessung).
- Zuerst wird 30 s der Leerlauf gemessen. Pro Gerät folgen 3 Wiederholungen mit rund 500 Prompt-Tokens und 256 Antwort-Tokens.
- Die Leistung kommt aus `BAT1` (`current_now` × `voltage_now`) und wird alle 0,25 s gelesen. Das Laden des Modells und das Kompilieren für die NPU zählen nicht zur Messung.
- Ausgabe pro Gerät: Prompt t/s, Antwort t/s, W gesamt, W über Leerlauf und Joule pro Antwort-Token. Rohdaten stehen in `experiments/npu/result.json`.

## Ergebnis (2026-12-18, Akkubetrieb, Leerlauf 7,6 W)

Qwen3-1.7B, 631 Prompt-Tokens, 256 Antwort-Tokens, je 3 Wiederholungen (Median):

| Gerät | Modell | Prompt t/s | Antwort t/s | W gesamt | W über Leerlauf | J pro Antwort-Token |
|---|---|---|---|---|---|---|
| NPU (OpenVINO 2026.5.1) | INT4 sym pro Kanal | 2260 | 59,5 | 20,9 | 13,3 | 0,24 |
| iGPU (llama.cpp Vulkan b12977) | Q4_K_M | 3116 | 71,0 | 38,1 | 30,5 | 0,45 |

- **Tempo:** Die NPU erreicht etwa 84 % der Antwortgeschwindigkeit von Vulkan und 73 % beim Prompt. Das passt zur gemeinsamen Speicherbandbreite.
- **Strom:** Die NPU braucht über dem Leerlauf nur etwa halb so viel Leistung. Das ergibt etwa 47 % weniger Energie pro Token.
- **Vorbehalt Strom:** Der Akkusensor (`current_now`) reagiert verzögert, und ein Versuch dauert nur rund 4 s. Der erste Vulkan-Versuch zeigt darum nur 22 W, die beiden folgenden 38 W. Bei der NPU steigt der Wert ebenso von 18,7 auf 21,9 W. Die Stromzahlen sind deshalb grob. Nächster Schritt: längere Antworten (z. B. 2048 Tokens) oder mehr Wiederholungen.
- **Vorbehalt Modell:** Die Quantisierung ist nicht gleich (INT4 pro Kanal gegen Q4_K_M), und die Antwortqualität wurde nicht verglichen.
- **Einordnung:** Die NPU eignet sich für ein kleines Modell, das neben dem großen Modell auf der iGPU läuft (z. B. Rate- oder Hilfsmodell), oder für Läufe im Akkubetrieb. Schneller als die iGPU ist sie nicht.

## Runde 2 (2026-12-18, Profil „performance“)

Skript: `experiments/npu/npu_suite.py` mit den Modi `energy`, `concurrent` und `ppl`. Rohdaten stehen in `experiments/npu/result-*.json` (nicht im Git).

### Energie über den Akku-Zähler

- Methode: Energie = Differenz von `charge_now` × `voltage_now` vorher/nachher. Dieser Laptop hat kein `energy_now`. Start und Ende liegen jeweils direkt nach einem Zählerschritt; ein Schritt sind 1 mAh, also etwa 58 J.
- Ablauf: Leerlauf 2 min. Danach NPU und Vulkan im Wechsel, 3 Paare, jede Messung rund 124 s mit Antworten direkt hintereinander (631 Prompt-Tokens, 256 Antwort-Tokens). Beide Modelle bleiben die ganze Zeit geladen, auch im Leerlauf.
- Leerlauf: 11,2 W. In der ersten Runde, ohne „performance“, waren es 7,6 W.

| Gerät | Antwort t/s | Prompt t/s | W gesamt (3 Läufe) | J pro Token über Leerlauf (3 Läufe) | Median |
|---|---|---|---|---|---|
| NPU, INT4 pro Kanal | 63,0 | 2306 | 45,4 · 29,2 · 38,9 | 0,59 · 0,32 · 0,48 | 0,48 |
| iGPU Vulkan, Q4_K_M | 74,7 | 2666 | 53,8 · 65,4 · 51,8 | 0,61 · 0,77 · 0,58 | 0,61 |

- Im Median braucht die NPU etwa 21 % weniger Energie pro Token. Die Messwerte überschneiden sich aber: Der höchste NPU-Wert (0,59) liegt über dem niedrigsten Vulkan-Wert (0,58).
- Der Vorteil aus Runde 1 (rund −47 %) bestätigt sich also nicht. Die kurzen Messungen über `current_now` waren zu optimistisch.
- Die NPU-Werte streuen stark, von 29 bis 45 W. Vermutlich trägt die CPU dazu bei: OpenVINO GenAI bereitet Tokens und Sampling auf der CPU vor, und im Profil „performance“ taktet die CPU hoch. Die CPU-Last ist noch nicht gemessen.

### Gleichzeitiger Betrieb

- iGPU: Qwen3.6-35B-A3B UD-Q4_K_S (19,5 GB), Flags aus dem Tuning: `-lm none --n-cpu-moe 0`, Kontext 8192. Ich habe Q4_K_S statt Q4_K_XL (20,8 GB) gewählt, weil nur 22 GB RAM frei waren und das NPU-Modell daneben Platz braucht.
- NPU: Qwen3-1.7B INT4 pro Kanal, antwortet ohne Pause.
- Gemessen auf Akku mit Profil „performance“, nicht am Netzteil. Je Messpunkt 5 Antworten, Median.

| | allein | gleichzeitig | Änderung |
|---|---|---|---|
| iGPU Antwort t/s | 27,7 (23,0–31,7) | 22,1 (21,6–24,6) | −20 % |
| iGPU Prompt t/s | 499 | 393 | −21 % |
| NPU Antwort t/s | 63,0 | 28,8 (21,7–49,9) | −54 % |

- Beide Modelle zusammen liefern rund 51 Token/s, die iGPU allein 28 Token/s.
- Die beiden bremsen sich deutlich, weil sie sich die Speicherbandbreite teilen. Die NPU verliert dabei mehr als die iGPU.
- Vorbehalt: Die Werte der iGPU allein streuen auf Akku stark (23–32 t/s). Für belastbare Zahlen sollte die Messung am Netzteil mit mehr Wiederholungen wiederholt werden.

### Qualität: Perplexität

- Text: `quant_text_de.txt` aus dem Bench. 10 Abschnitte zu je 512 Tokens, gewertet wird jeweils die zweite Hälfte, wie bei `llama-perplexity`.
- OpenVINO-Varianten habe ich mit derselben IR auf der CPU gerechnet (`OVModelForCausalLM`), nicht auf der NPU.
- Gegenprobe der Methode: OpenVINO INT8 (17,39) stimmt mit GGUF Q8_0 (17,37) überein.

| Variante | PPL | NPU Antwort t/s | NPU Prompt t/s |
|---|---|---|---|
| GGUF Q8_0 (Bezug) | 17,37 | – | – |
| OpenVINO INT8 | 17,39 | – | – |
| GGUF Q4_K_M | 17,80 | – | – |
| OpenVINO INT4 sym, Gruppen von 128 | 19,91 | 50,2 | 1419 |
| OpenVINO INT4 sym pro Kanal (Runde 1 und 2) | 28,68 | 62,7 | 2310 |

- INT4 pro Kanal kostet bei diesem kleinen Modell viel Qualität: Die Perplexität liegt 61 % über Q4_K_M. Die Tempo-Vergleiche oben treten also mit einem deutlich schlechteren Modell an.
- Gruppen von 128 laufen auch auf der NPU, sind näher an Q4_K_M (+12 %), aber 20 % langsamer.
- Die NPU rechnet intern mit FP16. Ob sie dabei eine andere Perplexität erreicht als die CPU, ist nicht gemessen.

### Zwischenfazit

- Als Begleiter neben der iGPU taugt die NPU nur mit Einschränkung, weil beide dieselbe Speicherbandbreite nutzen: Die iGPU verliert rund 20 %, die NPU mehr als die Hälfte.
- Der Stromvorteil ist kleiner als zuerst gemessen (etwa −21 % pro Token im Median) und streut stark.
- Für einen fairen Qualitätsvergleich sollte auf der NPU die Variante mit Gruppen von 128 laufen. Ihr Tempo- und Stromvorteil gegenüber Vulkan schrumpft dann weiter.

## Runde 3 (2026-12-18, am Netzteil, Profil „performance“)

NPU ab jetzt nur noch mit INT4, symmetrisch, Gruppen von 128 (`qwen3-1.7b-int4-sym-g128-ov`; PPL 19,9 statt 28,7). Neu: Telemetrie alle 0,25 s:
- iGPU-Takt `act_freq` und Drossel-Gründe `throttle/reason_*` unter `/sys/class/drm/card1/device/tile0/gt0/freq0`, ohne root lesbar,
- CPU-Last aus `/proc/stat`,
- CPU-Zeit des eigenen Prozesses (dort läuft OpenVINO),
- Temperatur des Prozessors (`coretemp`).

### Gleichzeitiger Betrieb mit Takt-Protokoll

iGPU: Qwen3.6-35B-A3B UD-Q4_K_S (`-lm none --n-cpu-moe 0`). NPU: Qwen3-1.7B INT4-128. Je Messpunkt 8 Antworten, Median.

| | allein | gleichzeitig | Änderung |
|---|---|---|---|
| iGPU Antwort t/s | 30,1 | 21,9 | −27 % |
| iGPU Prompt t/s | 511 | 363 | −29 % |
| NPU Antwort t/s | 49,7 | 18,0 | −64 % |
| iGPU-Takt `act_freq` (Median, wenn aktiv) | 1800 MHz | 1200 MHz | −33 % |
| Anteil der Messpunkte mit Drossel `pl1` | 83 % | 94 % | |
| CPU-Last gesamt | 5,6 % | 5,8 % | |
| Temperatur | 78 °C | 77 °C | |

- **Die Hypothese mit dem Leistungslimit bestätigt sich.** Schon allein läuft die iGPU fast immer an PL1, dem Dauer-Leistungslimit des Chips: Angefordert sind 2500 MHz (`cur_freq`), tatsächlich laufen 1800 MHz. Kommt die NPU dazu, fällt der Takt auf 1200 MHz. Das passt gut zum Tempoverlust von 27 %.
- Die Drossel kommt nicht von der Temperatur (`thermal` ist nie gesetzt), sondern vom Leistungslimit.
- Am Netzteil bremst der gleichzeitige Betrieb nicht weniger als auf Akku (Runde 2: −20 %). Einschränkung: Runde 2 lief mit dem NPU-Modell pro Kanal und weniger Wiederholungen. Das Netzteil hebt PL1 hier offenbar nicht an.
- Die Speicherbandbreite kann zusätzlich bremsen. Der Takt allein erklärt den Verlust aber schon fast ganz.
- Die NPU verliert im gleichzeitigen Betrieb fast zwei Drittel ihres Tempos.

### CPU-Last während der NPU-Läufe

- NPU allein: CPU gesamt 4,3 %, der OpenVINO-Prozess braucht 0,15 Kerne.
- OpenVINO belastet die CPU also kaum. Die starke Streuung der Strommessung in Runde 2 (29–45 W) kommt darum nicht von der CPU. Wahrscheinlicher ist der grobe Akku-Zähler.

### Energie am Netzteil (RAPL)

- Methode: Energie des ganzen Chips (CPU, iGPU und NPU) aus RAPL `intel-rapl:0/energy_uj`, Differenz vorher/nachher. Bildschirm, RAM-Module außerhalb des Pakets und SSD zählen nicht mit.
- RAPL war nur für diese Messung freigegeben (`chmod o+r`, danach `o-r`). Während der Freigabe liefen keine Aufträge mit Code-Ausführung.
- Bedingungen: am Netzteil, der Akku lud währenddessen. Leerlauf 2 min, dann 3 Paare NPU und Vulkan im Wechsel, je rund 2 min.
- Leerlauf des Chips: 5,9 W.

| Gerät | Antwort t/s | Chip-Leistung (3 Läufe) | J/Token über Leerlauf (3 Läufe) | J/Token gesamt | iGPU-Takt | Drossel `pl1` | Temperatur |
|---|---|---|---|---|---|---|---|
| NPU, INT4-128 | 49,6 | 20,1 · 19,6 · 19,8 W | 0,310 · 0,301 · 0,306 | 0,43 | iGPU fast ruhig | – | 68–70 °C |
| iGPU Vulkan, Q4_K_M | 72,9 | 26,4 · 25,5 · 25,6 W | 0,302 · 0,291 · 0,293 | 0,38 | 1550–1700 MHz | 81–83 % | 76 °C |

- **Energie pro Token: gleichauf.** Über dem Leerlauf brauchen beide etwa 0,30 J pro Token. Rechnet man den Leerlauf des Chips mit ein, schneidet Vulkan sogar besser ab (0,38 gegen 0,43 J), weil es schneller fertig ist. Die Messwerte streuen kaum (±0,5 W).
- Mit der fairen Qualitätsvariante (Gruppen von 128) hat die NPU also keinen Stromvorteil mehr. Die Vorteile aus Runde 1 (−47 %) und Runde 2 (−21 %) kamen vom ungenauen Akku-Zähler und von der schwächeren Variante pro Kanal.
- Die NPU-Läufe brauchen kaum CPU: 1,8–2,5 % gesamt, 0,14 Kerne für OpenVINO. Die NPU selbst samt Speicherzugriffen zieht also rund 14 W über dem Leerlauf.
- **Welches PL1 greift: das MSR-PL1 von 25 W.** Unter Vulkan liegt der Chip bei 25,5–26,4 W. Der kleine Überschuss kommt wahrscheinlich von kurzen Ausflügen über PL2. Das MMIO-PL1 von 35 W wird nicht erreicht. Gleichzeitig zeigt die iGPU in 82 % der Messpunkte die Drossel `pl1` und läuft mit 1550–1700 statt 2500 MHz.

### Leistungslimits und Profile (nur ausgelesen, nichts verstellt)

Gerät: Samsung Galaxy Book6 Pro (PRHK), BIOS PRHK.1.2.48.546 vom 2026-01-23.

| Quelle | PL1 (long_term) | Zeitfenster PL1 | PL2 (short_term) | PL4 (peak_power) |
|---|---|---|---|---|
| `intel-rapl:0` (MSR) | 25 W (Höchstwert 25 W) | 32 s | 80 W | 175 W |
| `intel-rapl-mmio:0` (MMIO) | 35 W (Höchstwert 25 W) | 32 s | 80 W | 175 W |

- Die Grenzwerte darf jeder lesen, nur `energy_uj` braucht root.
- MSR und MMIO melden für PL1 verschiedene Werte. Vermutlich greift der kleinere, also 25 W. Ob das stimmt, kann erst die RAPL-Messung zeigen (Paketleistung unter Last).
- `core`, `uncore` und `dram` haben keine eigenen Grenzen (`enabled=0`).
- Profile:
  - `samsung-galaxybook`: `performance` (zur Wahl: `low-power`, `quiet`, `balanced`, `performance`)
  - `SoC Power Slider` (Intel): `performance`
  - `/sys/firmware/acpi/platform_profile`: `performance`
  - tuned: `throughput-performance`; tuned-ppd ist aktiv, power-profiles-daemon nicht, `powerprofilesctl` ist nicht installiert.
- Samsung bietet über den Treiber `samsung_galaxybook` nur die Plattform-Profile oben an. Die Firmware-Attribute enthalten nur `power_on_lid_open` und `usb_charging`, kein Leistungslimit. Ob das BIOS-Menü mehr erlaubt, lässt sich vom System aus nicht lesen.
- Zur Hypothese: Die iGPU läuft schon allein in 83 % der Messpunkte mit Drossel `pl1` und bekommt 1800 statt 2500 MHz. Das spricht dafür, dass Qwen hier durch PL1 begrenzt ist, nicht durch die Speicherbandbreite. Ein Beweis fehlt noch: Dafür müsste man PL1 anheben und schauen, ob das Tempo steigt. Absichtlich nicht gemacht.
- Vorschlag für später: PL1 und den Anteil der Drossel-Gründe in das Geräteprotokoll jedes Laufs aufnehmen.

### PL1-Experiment, Messung 1: Ausgangswert bei MSR-PL1 25 W

Bedingungen: am Netzteil, Akku lädt (68 → 74 %). Profil `performance`. Qwen3.6-35B-A3B UD-Q4_K_S allein auf der iGPU (`-lm none --n-cpu-moe 0`).

- **Erster Versuch verworfen:** 60 s Leerlauf, danach nur 45 s Last. Ergebnis: 32,3 t/s, 2500 MHz, `pl1` nur in 0,6 % der Messpunkte, Chip bei 31,6 W. PL1 gilt für den Durchschnitt über ein Fenster von 32 s, und nach der Pause darf der Chip eine Weile mehr ziehen. Gemessen war also nur dieses Anfangsguthaben, nicht der Dauerbetrieb.
- **Dauerbetrieb:** 90 s Vorlast, die nicht zählt, danach 15 Antworten in 155 s.

| Wert | bei MSR-PL1 25 W |
|---|---|
| Antwort t/s (Median) | 27,3 (erste 6 Antworten rund 30, danach 24,6–27,6) |
| Prompt t/s | 480 |
| iGPU-Takt `act_freq` (Median) | 1450 MHz (angefordert 2500) |
| Drossel `pl1` | 99,8 % der Messpunkte |
| Temperatur | Median 81 °C, höchstens 88 °C |
| Chip-Leistung (RAPL) | 23,6 W, Leerlauf 5,4 W |
| J/Token gesamt / über Leerlauf | 0,95 / 0,73 |

- **Neuer Befund: Das MMIO-PL1 ändert sich während der Last.** Laut Protokoll sinkt es von 35 W auf 23,5 W und dann auf 22 W. Nach der Last steht es mindestens 50 s lang auf 22 W und später wieder auf 35 W. Das MSR-PL1 bleibt immer bei 25 W.
- Der Chip lag dabei bei 23,6 W, also unter den 25 W des MSR. Im Dauerbetrieb greift demnach das gesenkte MMIO-PL1 von 22 bis 23,5 W.
- Wer es senkt, ist offen. Infrage kommen thermald (läuft, das Journal zeigt keine Einträge dazu) oder die Firmware über Intel DTT (PCI-Gerät „DTT“). Weil die Senkung mit der Temperatur zusammenfällt (81–88 °C), steckt dahinter wohl eine Temperaturregelung über das Leistungslimit. Darum meldet die iGPU als Drossel-Grund `pl1` und nie `thermal`.
- Folge für die Hypothese: Begrenzt ist Qwen hier durch das Leistungslimit, und das senkt sich abhängig von der Temperatur. Ein höheres MSR-PL1 hilft im Dauerbetrieb vermutlich wenig, solange das MMIO-PL1 bei Hitze auf 22 W fällt.

### PL1-Experiment, Messung 2: MSR-PL1 35 W

Gleiche Methode: am Netzteil, Akku lädt (78 → 80 %), 60 s Leerlauf, 90 s Vorlast, 15 Antworten. Neu ist ein Verlauf in Abschnitten zu 15 s ab Beginn der Last (Vorlast eingeschlossen).

| Wert (Messfenster, 15 Antworten) | MSR-PL1 25 W | MSR-PL1 35 W |
|---|---|---|
| Antwort t/s (Median) | 27,3 | 28,1 |
| Prompt t/s | 480 | 437 |
| iGPU-Takt (Median) | 1450 MHz | 1450 MHz |
| Drossel `pl1` | 99,8 % | 100 % |
| MMIO-PL1 im Messfenster | 22–35 W | 22 W |
| Chip-Leistung | 23,6 W | 22,0 W |
| Temperatur Median / höchstens | 81 / 88 °C | 83 / 96 °C |
| J/Token gesamt / über Leerlauf | 0,95 / 0,73 | 0,90 / 0,65 |

Verlauf bei 35 W (Auszug):

| Zeit ab Lastbeginn | t/s | iGPU-Takt | MMIO-PL1 | Chip | Temperatur |
|---|---|---|---|---|---|
| 0–60 s | 32,7–32,9 | 2500 MHz | 35 W | 28–33 W | 66 → 86 °C |
| 60–75 s | 32,8 | 2500 MHz | 31 W (sinkt) | 33,6 W | 88 °C |
| 75–90 s | 30,7 | 1750 MHz | 22 W | 27 W | 88 °C |
| ab 90 s | 25–29 | 1400–1650 MHz | 22 W | 22 W | 81–86 °C |

- **Erste 30 s: 32,9 t/s, danach: 28,9 t/s.** Die Vermutung stimmt: 35 W helfen nur am Anfang.
- Etwa 63 s lang läuft die iGPU mit vollem Takt (2500 MHz) bei 33 W. Bei rund 88 °C sinkt das MMIO-PL1 auf 22 W, und Takt und Tempo fallen auf das Niveau der Messung bei 25 W.
- Im Dauerbetrieb gibt es praktisch keinen Unterschied (28,1 gegen 27,3 t/s, innerhalb der Streuung). Die Temperatur steigt dabei bis 96 °C (bei 25 W: 88 °C).
- Das MSR-PL1 bleibt bei 35 W stehen. thermald und die Firmware setzen es nicht zurück. Geregelt wird stattdessen über das MMIO-PL1: Unter Last fällt es auf 22 W, nach der Last steht es etwa 75 s später wieder auf 35 W.
- Folge: Im Dauerbetrieb ist Qwen auf diesem Laptop durch die Temperatur begrenzt, und das System regelt sie über das MMIO-PL1. Ein höheres MSR-PL1 bringt nur einen kurzen Schub. Darum ist der gleichzeitige Betrieb iGPU + NPU bei 35 W nicht wiederholt worden (35 W bringen keine deutlich höheren t/s).
