# Hokusai Bench

**How well does local AI run on *your* PC, and which model should you actually use?**

Hokusai Bench answers both questions with one click. It downloads the same model files on every machine, runs the same tasks with the same settings, and grades the results automatically. Your numbers can be compared directly with anyone else's.

> Hokusai painted *Thirty-six Views of Mount Fuji*: one mountain, seen from many places.
> Hokusai Bench does the same with AI: the same models, measured on many PCs.

---

## The goal

Local AI is becoming practical on ordinary laptops, but the numbers people share are almost never comparable:

- "30 tokens/s" depends on settings most people never see (mmap, offloaded layers, context size, battery vs. plugged in). On our test laptop, one flag changed prompt speed from 376 to 812 tokens/s.
- Quality is usually judged by hand, or by vibes.
- Every benchmark assumes you already know what llama.cpp, quantization and GGUF are.

**Hokusai Bench is built to fix that.** The aim is an open, honest map of local AI performance: which hardware runs which models how fast, and which models are good at what. Anyone can add to it without knowing anything about AI.

## What you get

**PC score: how fast is this machine?**
- Fixed reference models in five size classes (XS to XL), every file checked by SHA-256, measured with a fixed protocol.
- Absolute points with no "reference PC = 100": **100 points ≈ 10 tokens/s answer speed**. A good laptop is not the ceiling.
- Missing classes are shown as "doesn't fit" or "not measured", never as 0.
- Any model you download from Hugging Face can be measured too. It gets points with the same formula, shown apart from the overall score, since other PCs have different files.

**Artist benchmark: which model is good at what?**

Models are the *artists*, tasks are *commissions*, and the report is a *vernissage*, a gallery of everything they made.

| Suite | What it tests |
|---|---|
| A · Speed | Reading and answering speed, with empty and with full context |
| B · Quality | Logic, JSON, code checked by hidden tests, long context, understanding images |
| C · Tool use | Calling tools correctly: single calls, chains, parallel calls, recovering from errors |
| D · Pixel art | Drawing on a pixel canvas over MCP |
| E · 3D scenes | Building scenes from basic shapes (snowman, house with tree, rocket); nothing may float |
| F · Vector design | Icons and logos as SVG, checked for validity, safety, colours and legibility at 32 px |

Every score is graded by code, not by hand, and tests a model writes itself never count. A local vision model then looks at every picture as a **jury**. It gives an estimate shown next to the points, never mixed into them.

**Desktop app for everyone**
- Install the app, click *Install engine* (llama.cpp with Vulkan, or Metal on Mac), click *Download quick set*, click *Measure*.
- It shows whether a model fits your RAM and VRAM before you download it.
- Big progress bars, plus quotes from Turing, Lovelace, Hokusai and friends while you wait.

## Real numbers

First PC score on a Samsung Galaxy Book6 Pro (Intel Arc B390, 32 GB shared memory, Vulkan, plugged in):

| Class | Points | Models |
|---|---|---|
| XS | **1607** | qwen3-1.7b answers at 83 tokens/s |
| L | **338** | gpt-oss-20b 496 · qwen3.6-35b-a3b 356 · gemma-4-26b-a4b 322 · glm-4.7-flash 230 |

The S and M classes are not measured yet, so the overall score is still partial.

## Principles

- **Fair:** one pinned llama.cpp build, pinned model files, fixed temperature and seed, a cool-down pause between models. The device state (power, free memory, background load) is recorded with every run.
- **Honest:** "not supported" is never 0 points. Estimates, aborts and skipped suites are labelled. Every number traces back to the raw log.
- **Local and private:** no telemetry. `--offline` allows only localhost. Logs and reports contain no keys, user names, host names, IP addresses or paths.
- **Safe:** model-written code runs in a sandbox (own process, temp folder, time and memory limits, no network on Linux). Only one model is loaded at a time, and it is unloaded when the app stops.
- **Cross-platform:** Windows, macOS and Linux, with integrated or dedicated GPUs. A model larger than the GPU's own memory is split between VRAM and RAM automatically.

## Install

**App:** download the installer for your system from the latest release (Windows `.exe`/`.msi`, macOS `.dmg`, Linux AppImage/`.deb`/`.rpm`). The builds are not code-signed yet. On Windows choose *More info → Run anyway*; on macOS right-click the app and choose *Open*.

**CLI** (same core, every app action is also a command):

```bash
uv tool install .            # or: pipx install .
bench llama install          # pinned llama.cpp build (Vulkan / Metal / CPU)
bench models pull qwen3-1.7b # a reference model
bench score --quick          # PC score
bench run --suite quick      # artist benchmark, opens the vernissage at the end
```

| Command | What it does |
|---|---|
| `bench detect` | Hardware, memory, llama.cpp, models found |
| `bench llama [install]` | Download and verify the pinned llama.cpp build |
| `bench models list / pull / search / verify` | Reference set, Hugging Face search, downloads, SHA-256 checks |
| `bench score` | PC score with the reference models |
| `bench run` | Artist benchmark: `--suite quick\|full\|A,B,…\|quick:E,F`, `--models`, `--offline` |
| `bench jury <run>` | Rate the pictures of a run with the local vision jury |
| `bench report <run …>` | Build the vernissage from one or more runs |
| `bench canvas` / `bench mcp` | Live easel in the browser / the MCP workbench for your own agents |

CLI output and the internal docs are in German; the app is in English.

## Roadmap

- [x] PC score with pinned reference models
- [x] Suites A–F with automatic graders and a local vision jury
- [x] Desktop app (Tauri) with model and engine downloads
- [x] Installers for Windows, macOS and Linux via GitHub Actions
- [ ] Testing on dedicated GPUs (6–12 GB VRAM)
- [ ] Online leaderboard (opt-in uploads, no personal data)
- [ ] Bring your own agent: Claude Code, Codex CLI, Gemini CLI and others solving the same commissions
- [ ] Code signing

## For developers

```bash
uv venv && uv pip install -e ".[dev]"
.venv/bin/python -m pytest -q              # unit tests, no model needed, < 5 s
cd app && npm install && npx tauri dev     # the app, using the repo's .venv
git tag v0.x.y && git push origin v0.x.y   # build installers (draft release)
```

Architecture: detection → runner → graders → report, connected only through files. A task is a small TOML file plus a grader function, and an agent is one adapter file. Requirements are in [docs/PRD.md](docs/PRD.md), the current plan is in [docs/plan-app-baukasten.md](docs/plan-app-baukasten.md) (both in German).
