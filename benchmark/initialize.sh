#!/usr/bin/env bash
# llm-bench.sh – Lokale LLMs auf Fedora (Intel Arc / Vulkan) nach Tokens/s vergleichen
#
# Nutzung:
#   chmod +x llm-bench.sh
#   ./llm-bench.sh setup      # Abhängigkeiten installieren + llama.cpp mit Vulkan bauen
#   ./llm-bench.sh download   # Modelle aus der Liste unten herunterladen
#   ./llm-bench.sh bench      # Benchmark laufen lassen -> results/*.md
#   ./llm-bench.sh all        # alles nacheinander
#
# Tipp: Netzteil anstecken und vorher `powerprofilesctl set performance`.

set -euo pipefail

WORKDIR="${WORKDIR:-$HOME/llm-bench}"
LLAMA_DIR="$WORKDIR/llama.cpp"
MODEL_DIR="$WORKDIR/models"
RESULT_DIR="$WORKDIR/results"
BENCH_BIN="$LLAMA_DIR/build/bin/llama-bench"

# ---------------------------------------------------------------------------
# Modell-Liste:  "Kurzname|HuggingFace-Repo|Dateimuster|Extra-Argumente für llama-bench"
# Muster passt nicht? Auf huggingface.co im Repo unter "Files" nachsehen und anpassen.
# Zeilen mit # davor werden übersprungen.
#
# -ncmoe N  = MoE-Experten der ersten N Schichten in den normalen RAM legen.
#             Spart GPU-Speicher. Mehrere Werte (z. B. 4,8) = alle durchmessen.
#             Bricht ein Modell mit Speicherfehler ab: Zahl erhöhen.
# ---------------------------------------------------------------------------
MODELS=(
  "qwen3.6-35b-a3b|unsloth/Qwen3.6-35B-A3B-GGUF|*UD-Q4_K_XL*.gguf|-ncmoe 4,8"
  "gpt-oss-20b|ggml-org/gpt-oss-20b-GGUF|*mxfp4*.gguf|"
  "nemotron-3.5-bolt-74b-a9b-24gb|nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-GGUF|*.gguf|-ncmoe 6,10"
  # Dichtes Vergleichsmodell (deutlich langsamer, zum Vergleich interessant):
  # "qwen3.8-27b|unsloth/Qwen3.8-27B-GGUF|*Q4_K_M*.gguf|"
)

# Benchmark-Parameter
PROMPT_TOKENS="512,4096"   # Prompt-Einlesen (pp)
GEN_TOKENS="128"           # Generierung (tg)
DEPTHS="0,8192"            # 8192 ~ Kontext mit vielen MCP-Tool-Beschreibungen
REPS="3"                   # Wiederholungen pro Messung

log() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

setup() {
  log "Installiere Abhängigkeiten (sudo nötig)"
  sudo dnf install -y git cmake gcc-c++ ninja-build \
    vulkan-headers vulkan-loader-devel vulkan-tools glslc \
    mesa-vulkan-drivers libcurl-devel python3-pip

  log "Vulkan-Gerät prüfen"
  vulkaninfo --summary 2>/dev/null | grep -E "deviceName|driverName" || \
    echo "WARNUNG: vulkaninfo zeigt kein Gerät – Mesa-Treiber prüfen."

  log "HuggingFace-CLI installieren"
  pip install --user -U "huggingface_hub[cli]"

  log "llama.cpp holen und mit Vulkan bauen"
  mkdir -p "$WORKDIR"
  if [[ -d "$LLAMA_DIR/.git" ]]; then
    git -C "$LLAMA_DIR" pull --ff-only
  else
    git clone --depth 1 https://github.com/ggml-org/llama.cpp "$LLAMA_DIR"
  fi
  cmake -S "$LLAMA_DIR" -B "$LLAMA_DIR/build" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON
  cmake --build "$LLAMA_DIR/build" -j "$(nproc)"

  log "Fertig: $BENCH_BIN"
  "$LLAMA_DIR/build/bin/llama-cli" --list-devices || true
}

hf_cmd() {
  if command -v hf >/dev/null; then echo hf
  elif command -v huggingface-cli >/dev/null; then echo huggingface-cli
  else echo "FEHLER: hf-CLI fehlt – erst './llm-bench.sh setup'." >&2; exit 1
  fi
}

# Erste passende GGUF-Datei eines Modells finden (bei Split-Dateien Teil 1, kein mmproj)
model_file() {
  local name="$1" files
  files="$(find "$MODEL_DIR/$name" -type f -name '*.gguf' ! -iname '*mmproj*' 2>/dev/null | sort)"
  grep -m1 -- '-00001-of-' <<<"$files" || head -n1 <<<"$files"
}

download() {
  local hf; hf="$(hf_cmd)"
  mkdir -p "$MODEL_DIR"
  for entry in "${MODELS[@]}"; do
    [[ "$entry" =~ ^[[:space:]]*# ]] && continue
    IFS='|' read -r name repo pattern _ <<<"$entry"
    log "Lade $name ($repo, Muster $pattern)"
    "$hf" download "$repo" --include "$pattern" --exclude "*mmproj*" \
      --local-dir "$MODEL_DIR/$name" || echo "WARNUNG: Download von $name fehlgeschlagen."
    local f; f="$(model_file "$name")"
    if [[ -z "$f" ]]; then
      echo "WARNUNG: Keine .gguf für $name gefunden – Muster in MODELS anpassen."
    else
      echo "OK: $f ($(du -h "$f" | cut -f1))"
    fi
  done
  log "Plattenplatz in $MODEL_DIR: $(du -sh "$MODEL_DIR" | cut -f1)"
}

bench() {
  [[ -x "$BENCH_BIN" ]] || { echo "FEHLER: llama-bench fehlt – erst setup." >&2; exit 1; }
  mkdir -p "$RESULT_DIR"
  local out="$RESULT_DIR/bench-$(date +%Y%m%d-%H%M).md"

  {
    echo "# LLM-Benchmark $(date '+%Y-%m-%d %H:%M')"
    echo
    echo "- Host: $(cat /sys/devices/virtual/dmi/id/product_name 2>/dev/null || hostname)"
    echo "- CPU: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs)"
    echo "- RAM: $(free -h | awk '/Mem:/ {print $2}')"
    echo "- Power-Profil: $(powerprofilesctl get 2>/dev/null || echo unbekannt)"
    echo "- Akku/Netz: $(cat /sys/class/power_supply/A*/online 2>/dev/null | head -n1 | sed 's/1/Netzteil/;s/0/Akku/')"
    echo "- llama.cpp: $(git -C "$LLAMA_DIR" rev-parse --short HEAD)"
    echo
    echo "pp = Prompt einlesen, tg = Generierung (das ist die 'Tokens/s' beim Antworten)."
    echo "d8192 = mit 8K Tokens schon im Kontext (realistisch für MCP-Agenten)."
    echo
  } >"$out"

  for entry in "${MODELS[@]}"; do
    [[ "$entry" =~ ^[[:space:]]*# ]] && continue
    IFS='|' read -r name _ _ extra <<<"$entry"
    local f; f="$(model_file "$name")"
    if [[ -z "$f" ]]; then echo "Überspringe $name (keine Datei)"; continue; fi
    local -a extra_args=()
    read -r -a extra_args <<<"${extra:-}"

    log "Benchmark: $name ${extra:+(Extra: $extra)}"
    echo "## $name ${extra:+(\`$extra\`)}" >>"$out"
    echo >>"$out"
    if "$BENCH_BIN" -m "$f" -ngl 99 -fa 1 "${extra_args[@]}" \
         -p "$PROMPT_TOKENS" -n "$GEN_TOKENS" -d "$DEPTHS" -r "$REPS" -o md \
         2>"$RESULT_DIR/$name.stderr.log" | tee -a "$out"; then
      :
    else
      echo "FEHLER bei $name – siehe $RESULT_DIR/$name.stderr.log" | tee -a "$out"
      echo "(Speicher zu knapp? Andere Programme schließen oder -ngl verringern.)" | tee -a "$out"
    fi
    echo >>"$out"
    sleep 20   # kurz abkühlen lassen, damit Messungen vergleichbar bleiben
  done

  log "Ergebnisse: $out"
}

case "${1:-}" in
  setup)    setup ;;
  download) download ;;
  bench)    bench ;;
  all)      setup; download; bench ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac