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

**App:** open the [latest release](https://github.com/Script-hpp/hokusai-bench/releases) and download the installer for your system:

| System | File |
|---|---|
| Windows | `Hokusai.Bench_<version>_x64-setup.exe` (or the `.msi`) |
| macOS | `Hokusai.Bench_<version>_aarch64.dmg` (Apple Silicon) |
| Linux | `.AppImage` (any distro), `.deb` (Ubuntu, Debian), `.rpm` (Fedora) |

The builds are not code-signed yet, so your system warns you the first time:
- **Windows:** "Windows protected your PC" → *More info* → *Run anyway*.
- **macOS:** right-click the app → *Open* → *Open*.
- **Linux AppImage:** `chmod +x Hokusai*.AppImage`, then start it.

Code signing costs money and is planned for later. Until then, download installers only from the release page of
this repository. GitHub shows a SHA-256 checksum next to every file; you can compare it with your download
(`sha256sum <file>` on Linux, `shasum -a 256 <file>` on macOS, `Get-FileHash <file>` in PowerShell).

## Using the app, step by step

You need no AI knowledge. Plan about 10 GB of free disk space for the quick set, and plug in your charger.

### 1. My PC: what does your machine have?

The app scans your PC when it starts: device, processor, memory, graphics and power. The first time, it offers to
**install the AI engine** (llama.cpp, about 100 MB). Click it once; the app picks Vulkan, Metal or CPU for you.

![My PC page: hardware cards and PC score](docs/images/app-pc.png)

The **PC score** at the bottom is your result: how fast this PC runs local AI. 100 points ≈ an answer speed of
10 tokens/s. Classes you have not measured show "not measured", never 0.

### 2. Models: download the test models

Open **Models**. Every PC tests with exactly the same files, so scores stay comparable.

- Click **Download quick set** to get one model per size class that fits your PC.
- The **Fits your PC?** column tells you before downloading: *Yes*, *Tight* (runs, but slowly) or *Too big*.
- The RAM and VRAM chips at the top show what your PC has free right now.
- Downloads are checked by SHA-256. *Check all files* re-checks everything later.

![Models page: benchmark models by size class](docs/images/app-models.png)

Want to try another model? **Browse Hugging Face** searches for GGUF models. *Download* picks the best version for
your PC; *Versions* lets you choose a quantization yourself. These models get their own points, shown apart from the
PC score.

![Browse Hugging Face: search results](docs/images/app-hf.png)

Downloads are faster with a free Hugging Face token (*Add Hugging Face token* on the right). It is optional.

### 3. Measure the PC score

Back on **My PC**, choose *Quick set* and click **Measure**. Before it starts, the app checks your PC: charger
plugged in, free memory, other apps running. It can close heavy apps (browsers, games, video calls) for you.
Don't use the PC while it measures. It takes a few minutes per model.

### 4. Benchmark: which model is good at what?

Open **Benchmark**.

1. **What to test:** leave all areas on, or pick a few (speed, quality, tool use, pixel art, 3D scenes, vector design).
2. **Depth:** *Quick* (1 repetition, about 10 minutes per model on a fast laptop, longer on slower PCs) or *Full* (3 repetitions, all tasks; takes much longer).
3. **Models:** tick the models you want to compare. They run one after another, never two at once.
4. Click **Start benchmark**.

The first time a model runs, the app tunes its settings once for your PC. That adds a few minutes.

![Benchmark page: areas, depth and models](docs/images/app-run.png)

A big progress bar shows which model and task is running. You can **Stop** at any time: every finished task is
saved. With *Rate pictures* on, a local vision model looks at the drawings at the end (an estimate, shown next to the
points, never mixed into them).

### 5. Gallery: look at the results

Every run appears in **Gallery**. Click **Open report** to see the *vernissage* in your browser.

![Gallery page: list of runs](docs/images/app-gallery.png)

The report shows one overall score per model (0–100), the points per area, every drawing, 3D scene and icon the
models made, and a table of all tasks. Hover over anything to see how the points were made. English and German are
one click apart.

![Vernissage report: overall score and works](docs/images/app-report.png)

### 6. Live link: share your run with a friend

Got an invite link? Open **Leaderboard**, paste the link, enter a name and click **Connect**. From then on your
downloads, progress and results are sent live to your friend's server, so they can watch along.

![Leaderboard page: live link form](docs/images/app-live.png)

Sent: hardware (CPU, GPU, RAM), model names, progress, results and reports. Never: your user name, host name, file
paths or keys. Click **Disconnect** to stop sending.

### If something goes wrong

| Message | What to do |
|---|---|
| "Not enough free memory … skipped" | Close other apps and start again. The app skips models that would make your PC run out of memory. |
| A model shows *Too big* | It needs more RAM than your PC has. Pick a smaller class. |
| "not supported" in the report | The model lacks that ability (for example images). It is not counted as 0. |
| Windows or macOS blocks the app | See the install notes above; the builds are not signed yet. |

## Command line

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
| `bench run` | Artist benchmark: `--suite quick\|standard\|full\|A,B,…\|quick:E,F` (standard: all tasks, 1 repetition, one thinking mode), `--models`, `--offline` |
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

The live server for the live link is in [server/](server/) (one Python file, standard library only). Run your own
with Docker and set `ADMIN_TOKEN` to a long random value.

## License

[MIT](LICENSE). Model files are downloaded from Hugging Face and keep their own licenses; llama.cpp is MIT-licensed.
