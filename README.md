# Atelier (Arbeitstitel)

Werkstatt mit Galerie für KI-Modelle: Lokale Modelle bekommen dieselben Aufträge und werden automatisch nach Tempo, Qualität und Tool-Nutzung bewertet. Das Ergebnis ist eine HTML-Galerie, die „Vernissage“.

Anforderungen: [docs/PRD.md](docs/PRD.md) · Stand und Bedienung: [docs/meilensteine.md](docs/meilensteine.md)

## Installation

```bash
uv tool install .          # oder: pipx install .
# Entwicklung:
uv venv && uv pip install -e ".[dev]"
```

Voraussetzung für lokale GGUF-Modelle: ein gebautes llama.cpp (`llama-server`, `llama-bench`). Gesucht wird im PATH und in `~/llm-bench/llama.cpp/build/bin`.

## Erster Lauf

```bash
bench detect                 # Hardware, Server, Modelle, Agenten
bench run --suite quick      # Tempo, Qualität, Tool-Use; öffnet am Ende den Bericht
bench run --resume           # nach Strg+C fortsetzen
```

## Befehle

| Befehl | Zweck |
|---|---|
| `bench detect` | Geräteprofil und gefundene Modelle anzeigen |
| `bench tune <modell>` | schnellste Startoptionen suchen (läuft sonst automatisch beim ersten `run`) |
| `bench run` | `--suite quick\|full\|A,B,C,D`, `--models`, `--reasoning on\|off\|both`, `--offline`, `--force`, `--no-tune` |
| `bench report [ordner …]` | Vernissage aus einem oder mehreren Läufen erzeugen |
| `bench canvas` | Live-Staffelei im Browser (zeigt, was gerade gezeichnet wird) |
| `bench mcp` | Atelier-MCP-Server (stdio) für Agenten starten |
| `bench tasks` | Aufträge auflisten; `--new datei.toml` legt eine Vorlage an |

`bench` ist ein Platzhalter; `atelier` funktioniert genauso.

## Konfiguration

Ohne Datei gelten Standardwerte. Optional `bench.toml` im aktuellen Ordner oder im Benutzer-Konfigordner:

```toml
[paths]
model_dirs = ["~/llm-bench/models"]

[protocol]
cooldown_s = 20

[weights]          # optionaler Projekt-Score
tools = 40
pixel = 30
speed = 20
code = 10

[models."gptoss".capabilities]
vision = false     # Erkennung überschreiben
```
