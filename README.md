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
  <a href="#volta-a-coding-agent-that-shows-its-reasons"><b>Volta</b></a> ·
  <a href="#darwin-finds-the-model-that-fits-your-machine"><b>Darwin</b></a> ·
  <a href="#euler-one-sentence-in-a-3d-object-out"><b>Euler</b></a> ·
  <a href="#kepler-which-model-is-good-at-what"><b>Kepler</b></a> ·
  <a href="#install"><b>Install</b></a> ·
  <a href="docs/guide.md"><b>Guide</b></a>
</p>

---

Hokusai is a desktop app for AI models that run on your own machine. You give it a folder and an order, and a model on your laptop writes the code, runs it, repairs it and shows you why it did each step. There is no account, no key and no bill.

It has four parts. Each is named after a scientist, because Hokusai is where art meets science.

| | | |
|---|---|---|
| **Volta** | A coding agent for your project folder | from source, next release |
| **Darwin** | Finds the model and the settings that fit your PC | from source, next release |
| **Euler** | Builds 3D game objects in Blender from one sentence | in the installer |
| **Kepler** | Measures what your PC and your models can do | in the installer |

## Volta: a coding agent that shows its reasons

![Volta after an order. On the left the talk with the model, on the right a map in which each card is one step and each line means: this led to that](docs/images/volta.webp)

The picture shows a real order: *"Build a small todo program for the terminal in Rust. Save the todos as JSON with the crate serde_json. Write tests and run them. Then commit your work."* Qwen4 35B did it on a laptop without a dedicated graphics card, at 19 tokens per second, in four and a half minutes including the time to load the model. The first build failed. It read the error, fixed the line and ran the tests again.

An AI can tell you that it is done. The **map** lets you check. Every file it read, every change and every test is a card, and a line between two cards means that one led to the other. These links are recorded facts, the model does not write them. If something looks wrong, follow the lines up to the reason and undo just that change, or take the whole order back.

- **Real tools.** It searches, edits, runs builds and tests, and downloads packages when you allow it. Tested with Rust and Python so far.
- **Git built in.** See what changed, choose files, commit. Volta commits only when you ask, and it never pushes.
- **You stay in the talk.** Write to it while it works. It reads your message before the next step.
- **Quick to steer.** Type `@` to hand it a file, `/review` or `/test` for a ready-made order, and `/stats`, `/model` or `/mcp` for what you know from other agents. `/help` lists them all.
- **You see every tool call** in the talk, with its result below it.
- **It can look things up.** Stack Overflow, MDN, Wikipedia and the package registries, without an account. It shows you the search words first.
- **Sees screenshots.** Paste a picture of an error or a design. Models with a vision part look at it, on your PC.
- **Open to other tools.** Volta uses [MCP](https://modelcontextprotocol.io) servers, on your PC or on the web. It finds the ones your other programs already have, and asks before the first use of each.
- **You choose how long it thinks,** from Still to The Great Wave. Formulas in its answers are drawn properly, from LaTeX.
- **Locked in on Linux.** Commands see only your project and have no network unless you say yes. On Windows and macOS there is no such sandbox yet, so Volta tells you and asks before each command.

A 35B model on a laptop is not a large cloud model. It is good at small and medium orders and it gets lost in very large ones. That is why the map exists.

## Darwin: finds the model that fits your machine

![Six models race on a laptop. Each is a boat on its own wave, with its measured speed at the end](docs/images/darwin.webp)

Which model should you download? Which of its fifteen versions? How much of it belongs on the graphics card? Most tools leave that to you or to a rule of thumb. Darwin lets the models compete on your own PC and measures.

1. **The race.** Every model that fits runs on your machine. The strongest one that is fast enough for you wins, not simply the fastest.
2. **The version.** Darwin reads the file headers on Hugging Face, a few megabytes instead of 20 GB, and works out which quantization keeps the most precision in your memory. It can judge versions that nobody has tested. This is an estimate, and the app says so.
3. **The split.** With a graphics card of its own, a large model lives partly on the card and partly in main memory. Darwin tries the options and keeps the fastest.

| Measured with Darwin | Winner | One step of work* |
|---|---|---|
| Laptop, Intel Arc B390, 32 GB shared memory | Qwen4 35B, 28 tokens/s | 14.3 s, the defaults were already best |
| PC, GTX 1660 Super 6 GB, 16 GB memory | gpt-oss 20B, 23 tokens/s | 21.9 s before, 19.8 s after |

<sub>* Reading 4,096 tokens and writing 256. One run per setting. On the PC, reading became 56 % faster and writing 10 % slower.</sub>

## Euler: one sentence in, a 3D object out

![Ten templates: robot, sailing ship, crystals, mushroom, submarine, barrel, campfire, igloo, potion and market stall](docs/images/euler-templates.png)

*Ten of the starting points, made from basic shapes. A local model adapts them to your sentence.*

Small models are weak at inventing objects and good at adapting them. So Euler looks for the closest template first, then the model changes colours, proportions and parts. "The tip is too sharp, make it round" changes the tip and is meant to leave the rest alone. Four levels of detail go from Ripple to The Great Wave, and the title picture shows real parts and triangle counts. You need [Blender](https://www.blender.org) for it. The raw results of our tests, still a small number, are in [experiments/blender](experiments/blender).

## Kepler: which model is good at what?

![The Vernissage: pictures that local models drew, framed on a gallery wall with the name of the model below each](docs/images/vernissage.webp)

Kepler gives every model the same tasks and hangs the results in a gallery, the Vernissage. The pictures above were drawn by models with 4 and 9 billion parameters. Some are charming, some are odd, and nobody retouched them.

| Suite | What the models have to do |
|---|---|
| **Speed** | Read and answer, with empty and with full context |
| **Quality** | Logic, JSON, code checked by hidden tests, long texts, images |
| **Tool use** | Single calls, chains, parallel calls, recovering from errors |
| **Pixel art** | Draw on a canvas, pixel by pixel |
| **3D scenes** | Build a snowman, a house, a rocket. Nothing may float |
| **Vector design** | Icons and logos as SVG, still legible at 32 px |

Code does the grading. Tests that a model writes for itself never count. A local vision model adds its opinion on the pictures, shown next to the points and never mixed into them.

The **PC score** uses the same model files, checked by SHA-256, and the same settings everywhere. 100 points are about 10 tokens per second, with no upper limit.

## Install

Get the installer from the [latest release](https://github.com/Script-hpp/hokusai-bench/releases/latest). It contains Kepler and Euler, still under the name Hokusai Bench. For Volta and Darwin, [start the app from source](#build-with-us) until the next release.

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
- **Private.** No telemetry, no account. `--offline` allows only localhost. Results leave your PC only if you connect a live link yourself, and Volta goes online only after you allow it. MCP servers you connect are programs of others and follow their own rules.
- **Safe.** Code written by a model in the benchmark runs in a sandbox with time and memory limits, on Linux also without network. Only one model is loaded at a time.

## Command line

Most of what the app does is also a command.

```bash
uv tool install .            # or: pipx install .
bench llama install          # pinned llama.cpp build (Vulkan, Metal or CPU)
bench models pull qwen3-1.7b # a reference model
bench score --quick          # PC score
bench run --suite quick      # benchmark, opens the vernissage at the end
bench darwin                 # the race, the version and the settings
bench volta ~/my-project     # the coding agent in your terminal
bench serve                  # an OpenAI-compatible address for your editor, only on this PC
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

- [x] Kepler: six suites, automatic graders, PC score, installers for Windows, macOS and Linux
- [x] Euler in the app: build and change objects by sentence
- [x] Volta: agent with map, Git, sandbox on Linux
- [x] Darwin: model, version and memory split for your PC
- [ ] Release with Volta and Darwin, tested on Windows
- [x] `bench serve`: a local OpenAI-compatible API with your measured settings
- [x] Volta uses tools of local MCP servers
- [x] MCP over the web, and connecting servers in the app
- [ ] Signing in to MCP servers through the browser
- [ ] Volta calls Euler: one sentence becomes a small game
- [ ] Public leaderboard, opt-in and without personal data
- [ ] Code signing

## Build with us

A task is a small TOML file plus a grading function. An agent is one adapter file. You don't have to touch the core.

```bash
uv venv && uv pip install -e ".[dev]"
.venv/bin/python -m pytest -q              # unit tests, no model needed
cd app && npm install && npx tauri dev     # the app, using the repo's .venv
```

Your results from another laptop help too, above all from Windows and small graphics cards. Read on (in German): [requirements](docs/PRD.md), [platform plan](docs/plan-plattform.md), [Volta](docs/volta.md), [Darwin](docs/darwin.md), [Blender experiment](docs/blender-experiment.md). The server for live links is in [server/](server/), one Python file with no dependencies. Run it with Docker and set `ADMIN_TOKEN` to a long random value.

## License

[MIT](LICENSE). Model files come from Hugging Face and keep their own licenses. llama.cpp is MIT-licensed.
