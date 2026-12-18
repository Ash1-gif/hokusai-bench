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
- `intel-npu-compiler` (2025.1) liefert `libnpu_driver_compiler.so`. Er ist eventuell zu alt für die NPU von Panther Lake. Dann mit `NPU_COMPILER_TYPE=PLUGIN` den Compiler aus dem OpenVINO-Plugin nutzen.
- Danach prüfen:

```bash
experiments/npu/.venv/bin/python -I -c "import openvino as ov; print(ov.Core().available_devices)"
```

  Erwartet: `NPU` steht in der Liste.

## Modell

Die NPU braucht symmetrische INT4-Gewichte. `OpenVINO/Qwen3-1.7B-int4-ov` ist asymmetrisch (INT4_ASYM, Gruppen von 128) und passt darum nicht. Selbst exportieren, mit eigenen Werkzeugen nur in der venv:

```bash
uv pip install --python experiments/npu/.venv/bin/python "optimum-intel[openvino]"
experiments/npu/.venv/bin/optimum-cli export openvino -m Qwen/Qwen3-1.7B \
    --weight-format int4 --sym --ratio 1.0 --group-size -1 ~/llm-bench/npu/qwen3-1.7b-int4-sym-ov
```

Für den Vergleich mit Vulkan dient dasselbe Modell als GGUF: `~/llm-bench/models/qwen3-1.7b/Qwen3-1.7B-Q4_K_M.gguf`. Die Quantisierung ist nicht identisch (INT4 pro Kanal gegen Q4_K_M). Das muss in der Auswertung stehen.

## Messung

```bash
experiments/npu/.venv/bin/python -I experiments/npu/npu_vs_vulkan.py \
    --ov-model ~/llm-bench/npu/qwen3-1.7b-int4-sym-ov \
    --gguf ~/llm-bench/models/qwen3-1.7b/Qwen3-1.7B-Q4_K_M.gguf
```

- Läuft nur im Akkubetrieb, außer mit `--allow-ac` (dann ohne Strommessung).
- Zuerst wird 30 s der Leerlauf gemessen. Pro Gerät folgen 3 Wiederholungen mit rund 500 Prompt-Tokens und 256 Antwort-Tokens.
- Die Leistung kommt aus `BAT1` (`current_now` × `voltage_now`) und wird alle 0,25 s gelesen. Das Laden des Modells und das Kompilieren für die NPU zählen nicht zur Messung.
- Ausgabe pro Gerät: Prompt t/s, Antwort t/s, W gesamt, W über Leerlauf und Joule pro Antwort-Token. Rohdaten stehen in `experiments/npu/result.json`.

## Ergebnis

Noch offen. Erst messen, wenn die Treiber installiert sind.
