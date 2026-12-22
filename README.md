<p align="center">
  <img src="docs/images/hero.webp" width="100%" alt="Hokusai. A fire engine gains detail as a slider moves from Ripple to The Great Wave, from 7 parts to 105, while the slider itself grows into a breaking wave.">
</p>

<p align="center">
  <b>Local AI on your own laptop. Measured, not guessed. Yours, not rented.</b>
</p>

<p align="center">
  <a href="https://github.com/Script-hpp/hokusai-bench/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/Script-hpp/hokusai-bench?style=flat-square&color=0b4a7a"></a>
  <img alt="Windows, macOS, Linux" src="https://img.shields.io/badge/Windows%20·%20macOS%20·%20Linux-0b4a7a?style=flat-square">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-0b4a7a?style=flat-square"></a>
  <img alt="No telemetry" src="https://img.shields.io/badge/telemetry-none-0b4a7a?style=flat-square">
</p>

<p align="center">
  <a href="#install"><b>Install</b></a> ·
  <a href="docs/guide.md"><b>Guide</b></a> ·
  <a href="#kepler-which-model-is-good-at-what"><b>Kepler</b></a> ·
  <a href="#euler-one-sentence-in-a-3d-object-out"><b>Euler</b></a> ·
  <a href="#roadmap"><b>Roadmap</b></a>
</p>

---

Hokusai painted one mountain from thirty-six places. We take the same AI models and look at them from many laptops. Then we put them to work.

| | | Status |
|---|---|---|
| **Kepler** | **Measures.** How fast is AI on your PC, and which model is good at what? | **Ready to install** as Hokusai Bench |
| **Euler** | **Builds.** One sentence in, a 3D game object out, made in Blender by a local model. | Prototype in this repo |
| **Volta** | **Runs.** Starts every model with the settings measured on your machine. | Planned |

One app for all three. Each part is named after a scientist, because Hokusai is where art meets science.

## Euler: one sentence in, a 3D object out

![Ten templates: robot, sailing ship, crystals, mushroom, submarine, barrel, campfire, igloo, potion and market stall](docs/images/euler-templates.png)

*Ten new starting points for Euler, built by Claude from basic shapes. A local model adapts such templates to your sentence.*

- **Works with small models.** They are weak at inventing objects and good at adapting them. So Euler finds the closest template first, then the model changes colours, proportions and parts.
- **Change it by talking.** "The tip is too sharp, make it round." The model edits those parts, and the rest is meant to stay as it is.
- **Four levels of detail:** Ripple, Wave, Surge and The Great Wave. The title picture shows the real parts and triangle counts.
- **Honest about its limits.** Our tests are still small, and Euler is not in the app yet. The code and raw results are in [experiments/blender](experiments/blender).

## Kepler: which model is good at what?

Models are the *artists*, tasks are *commissions*, and the report is a *vernissage*: a gallery of everything they made. The [guide](docs/guide.md#5-gallery-look-at-the-results) shows one.

| Suite | What the artists have to do |
|---|---|
| **A · Speed** | Read and answer, with empty and with full context |
| **B · Quality** | Logic, JSON, code checked by hidden tests, long texts, images |
| **C · Tool use** | Single calls, chains, parallel calls, recovering from errors |
| **D · Pixel art** | Draw on a pixel canvas over MCP |
| **E · 3D scenes** | Build a snowman, a house, a rocket. Nothing may float |
| **F · Vector design** | Icons and logos as SVG, still legible at 32 px |

Code does the grading. Tests a model writes for itself never count. A local vision model adds its opinion on the pictures, shown next to the points and never mixed into them.

### And how fast is your PC?

The **PC score** uses the same model files, checked by SHA-256, and the same settings everywhere. **100 points ≈ 10 tokens per second**, with no upper limit.

Measured on a Samsung Galaxy Book6 Pro (Intel Arc B390, 32 GB shared memory, plugged in, balanced power profile):

| Class | Points | Models |
|---|---|---|
| XS | **1607** | qwen3-1.7b answers at 83 tokens/s |
| L | **338** | gpt-oss-20b 496 · qwen3.6-35b-a3b 356 · gemma-4-26b-a4b 322 · glm-4.7-flash 230 |

Classes S and M are not measured on it yet, so the overall score is still partial. Settings matter: on this laptop, one flag moved prompt speed from 376 to 812 tokens/s.

## Install

Get the installer from the [latest release](https://github.com/Script-hpp/hokusai-bench/releases/latest). It contains Kepler, still under the name Hokusai Bench.

| System | File |
|---|---|
| **Windows** | `Hokusai.Bench_<version>_x64-setup.exe` or `.msi` |
| **macOS** (Apple Silicon) | `Hokusai.Bench_<version>_aarch64.dmg` |
| **Linux** | `.AppImage`, `.deb` or `.rpm` |

Then: **Install engine → Download quick set → Measure.** Plan about 10 GB of disk space and plug in your charger. The [guide](docs/guide.md) shows every step with pictures.

<details>
<summary><b>Your system warns you at the first start?</b></summary>

The builds are not code-signed yet.

- **Windows:** "Windows protected your PC" → *More info* → *Run anyway*.
- **macOS:** right-click the app → *Open* → *Open*.
- **Linux AppImage:** `chmod +x Hokusai*.AppImage`, then start it.

Download installers only from the release page of this repository. GitHub shows a SHA-256 checksum next to every file. Compare it with `sha256sum <file>` on Linux, `shasum -a 256 <file>` on macOS or `Get-FileHash <file>` in PowerShell.

</details>

## What we promise

- **Fair.** One pinned llama.cpp build, fixed files, temperature and seed. Power, free memory and background load are recorded with every run.
- **Honest.** "Not supported" is never 0 points. Estimates and aborted runs are labelled. Every number leads back to its raw log.
- **Private.** No telemetry, no account. `--offline` allows only localhost. Results leave your PC only if you connect a live link yourself.
- **Safe.** Code written by a model runs in a sandbox with time and memory limits, on Linux also without network. Only one model is loaded at a time.

## Command line

Everything the app does is also a command.

```bash
uv tool install .            # or: pipx install .
bench llama install          # pinned llama.cpp build (Vulkan, Metal or CPU)
bench models pull qwen3-1.7b # a reference model
bench score --quick          # PC score
bench run --suite quick      # benchmark, opens the vernissage at the end
```

<details>
<summary><b>All important commands</b></summary>

| Command | What it does |
|---|---|
| `bench detect` | Hardware, memory, llama.cpp, models found |
| `bench llama [install]` | Download and verify the pinned llama.cpp build |
| `bench models list / pull / search / verify` | Reference set, Hugging Face search, downloads, SHA-256 checks |
| `bench score` | PC score with the reference models |
| `bench run` | Benchmark: `--suite quick\|standard\|full\|A,B,…\|quick:E,F`, `--models`, `--offline` |
| `bench duel` | Two artists, same commission, played back side by side |
| `bench jury <run>` | Rate the pictures of a run with the local vision model |
| `bench report <run …>` | Build the vernissage from one or more runs |
| `bench canvas` / `bench mcp` | Live easel in the browser / the MCP workbench for your own agents |

CLI output and most docs are in German. The app is in English.

</details>

## Roadmap

- [x] PC score, suites A to F, automatic graders and a local vision jury
- [x] Desktop app with installers for Windows, macOS and Linux
- [ ] **Euler in the app:** live building, change by sentence, export as GLB
- [ ] **A sharper Kepler:** harder commissions, visible uncertainty, a Blender suite
- [ ] **Volta:** chat and a local API with the settings measured on your PC
- [ ] Public leaderboard, opt-in and without personal data
- [ ] Bring your own agent, tests on more graphics cards, code signing

## Build with us

A task is a small TOML file plus a grading function. An agent is one adapter file. You don't have to touch the core.

```bash
uv venv && uv pip install -e ".[dev]"
.venv/bin/python -m pytest -q              # unit tests, no model needed
cd app && npm install && npx tauri dev     # the app, using the repo's .venv
```

Your results from another laptop help too, above all from Windows and small graphics cards. Read on (in German): [requirements](docs/PRD.md), [platform plan](docs/plan-plattform.md), [Blender experiment](docs/blender-experiment.md). The server for live links is in [server/](server/), one Python file with no dependencies. Run it with Docker and set `ADMIN_TOKEN` to a long random value.

## License

[MIT](LICENSE). Model files come from Hugging Face and keep their own licenses. llama.cpp is MIT-licensed.
