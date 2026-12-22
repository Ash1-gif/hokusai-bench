# Using Hokusai Bench, step by step

[Back to the README](../README.md)

You need no AI knowledge. Plan about 10 GB of free disk space for the quick set, and plug in your charger.

## 1. My PC: what does your machine have?

The app scans your PC when it starts: device, processor, memory, graphics and power. The first time, it offers to
**install the AI engine** (llama.cpp, about 100 MB). Click it once; the app picks Vulkan, Metal or CPU for you.

![My PC page: hardware cards and PC score](images/app-pc.png)

The **PC score** at the bottom is your result: how fast this PC runs local AI. 100 points ≈ an answer speed of
10 tokens/s. Classes you have not measured show "not measured", never 0.

## 2. Models: download the test models

Open **Models**. Every PC tests with exactly the same files, so scores stay comparable.

- Click **Download quick set** to get one model per size class that fits your PC.
- The **Fits your PC?** column tells you before downloading: *Yes*, *Tight* (runs, but slowly) or *Too big*.
- The RAM and VRAM chips at the top show what your PC has free right now.
- Downloads are checked by SHA-256. *Check all files* re-checks everything later.

![Models page: benchmark models by size class](images/app-models.png)

Want to try another model? **Browse Hugging Face** searches for GGUF models. *Download* picks the best version for
your PC; *Versions* lets you choose a quantization yourself. These models get their own points, shown apart from the
PC score.

![Browse Hugging Face: search results](images/app-hf.png)

Downloads are faster with a free Hugging Face token (*Add Hugging Face token* on the right). It is optional.

## 3. Measure the PC score

Back on **My PC**, choose *Quick set* and click **Measure**. Before it starts, the app checks your PC: charger
plugged in, free memory, other apps running. It can close heavy apps (browsers, games, video calls) for you.
Don't use the PC while it measures. It takes a few minutes per model.

## 4. Benchmark: which model is good at what?

Open **Benchmark**.

1. **What to test:** leave all areas on, or pick a few (speed, quality, tool use, pixel art, 3D scenes, vector design).
2. **Depth:** *Quick* (1 repetition, about 10 to 15 minutes per model on a fast laptop, longer on slower PCs) or *Full* (3 repetitions, all tasks; takes much longer).
3. **Models:** tick the models you want to compare. They run one after another, never two at once.
4. Click **Start benchmark**.

The first time a model runs, the app tunes its settings once for your PC. That adds a few minutes.

![Benchmark page: areas, depth and models](images/app-run.png)

A big progress bar shows which model and task is running. You can **Stop** at any time: every finished task is
saved. With *Rate pictures* on, a local vision model looks at the drawings at the end (an estimate, shown next to the
points, never mixed into them).

## 5. Gallery: look at the results

Every run appears in **Gallery**. Click **Open report** to see the *vernissage* in your browser.

![Gallery page: list of runs](images/app-gallery.png)

The report shows one overall score per model (0–100), the points per area, every drawing, 3D scene and icon the
models made, and a table of all tasks. Hover over anything to see how the points were made. English and German are
one click apart.

![Vernissage report: overall score and works](images/app-report.png)

## 6. Live link: share your run with a friend

Got an invite link? Open **Leaderboard**, paste the link, enter a name and click **Connect**. From then on your
downloads, progress and results are sent live to your friend's server, so they can watch along.

![Leaderboard page: live link form](images/app-live.png)

Sent: hardware (CPU, GPU, RAM), model names, progress, results and reports. Never: your user name, host name, file
paths or keys. Click **Disconnect** to stop sending.

## If something goes wrong

| Message | What to do |
|---|---|
| "Not enough free memory … skipped" | Close other apps and start again. The app skips models that would make your PC run out of memory. |
| A model shows *Too big* | It needs more RAM than your PC has. Pick a smaller class. |
| "not supported" in the report | The model lacks that ability (for example images). It is not counted as 0. |
| Windows or macOS blocks the app | See [Install](../README.md#install); the builds are not signed yet. |
