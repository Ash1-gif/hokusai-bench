// Hokusai Bench app UI. Every action calls the `bench` CLI through the Rust shell.
"use strict";

const T = window.__TAURI__;
const invoke = T.core.invoke;
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const TIERS = {
  XS: "Runs on any PC",
  S: "For PCs with 8–16 GB RAM",
  M: "For PCs with 16 GB RAM",
  L: "For PCs with 32 GB RAM",
  XL: "For 64 GB RAM or a large GPU",
  jury: "Picture jury: rates drawings after a run (an estimate, not part of the PC score)",
};
const FIT = { ok: "Yes", tight: "Tight", too_big: "Too big", unknown: "Unknown" };

const state = { score: undefined, profile: null, reference: null, token: null, jobs: {}, hfResults: [], hfQuery: "", hfRepo: null, hfLoaded: false };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const gb = bytes => (bytes / 2 ** 30).toFixed(1) + " GB";
const mbs = bytes => (bytes / 2 ** 20).toFixed(1) + " MB/s";
const badge = (cls, text, title = "") => `<span class="badge ${esc(cls)}" ${title ? `title="${esc(title)}"` : ""}>${esc(text)}</span>`;

function fitBadge(fit) {
  const need = (fit.need_mb / 1024).toFixed(0), have = fit.ram_mb ? (fit.ram_mb / 1024).toFixed(0) : "?";
  const tip = {
    ok: `Needs about ${need} GB RAM, you have ${have} GB.`,
    tight: `Needs about ${need} GB RAM, you have ${have} GB. It may run, but slowly.`,
    too_big: `Needs about ${need} GB RAM, you have ${have} GB.`,
    unknown: "Could not read the RAM size of this PC.",
  }[fit.level];
  return badge(fit.level, FIT[fit.level], tip);
}

let toastTimer;
function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (err ? " err" : "");
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), err ? 7000 : 3500);
}

const bench = args => invoke("bench_json", { args });

// -- Navigation ----------------------------------------------------------------------------
function show(page) {
  $$(".nav").forEach(b => b.classList.toggle("active", b.dataset.page === page));
  $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + page));
  if (page === "models" && !state.reference) loadReference();
  if (page === "gallery") loadGallery();
  if (page === "run") renderRunModels();
}
$$(".nav").forEach(b => b.addEventListener("click", () => show(b.dataset.page)));
document.addEventListener("click", e => {
  const a = e.target.closest("[data-goto]");
  if (a) { e.preventDefault(); show(a.dataset.goto); }
});
$$(".tab").forEach(b => b.addEventListener("click", () => {
  $$(".tab").forEach(x => x.classList.toggle("active", x === b));
  $$(".tabpage").forEach(p => p.classList.toggle("active", p.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "hf" && !state.hfLoaded) searchHF("");
}));

// -- Memory (RAM / VRAM) -------------------------------------------------------------------
const gbm = mb => (mb == null ? "?" : (mb / 1024).toFixed(1) + " GB");

function memoryChips(mem) {
  if (!mem) return "";
  const ram = `<span class="memchip"><b>RAM</b> ${gbm(mem.ram_total_mb)}<span class="muted"> · ${gbm(mem.ram_available_mb)} free</span></span>`;
  const vram = mem.unified
    ? `<span class="memchip" title="This PC has no separate graphics memory. The GPU uses system RAM, so RAM is what limits model size."><b>VRAM</b> <span class="muted">none · graphics shares RAM</span></span>`
    : mem.gpus.map(g => `<span class="memchip"><b>VRAM</b> ${gbm(g.vram_total_mb)}${g.vram_free_mb != null ? `<span class="muted"> · ${gbm(g.vram_free_mb)} free</span>` : ""}<span class="muted"> · ${esc(g.name)}</span></span>`).join("");
  return ram + vram;
}

function renderMemory() {
  const mem = state.reference?.memory || state.profile?.memory;
  $("#mem").innerHTML = mem ? `<span class="muted small">Your PC</span>${memoryChips(mem)}` : "";
}

// -- Waiting: progress bar with quotes ----------------------------------------------------------
// Only quotes with a known source (book, essay, letter, show). Translations from German/Japanese.
const QUOTES = [
  ["We can only see a short distance ahead, but we can see plenty there that needs to be done.", "Alan Turing, 1950"],
  ["Machines take me by surprise with great frequency.", "Alan Turing, 1950"],
  ["Instead of trying to produce a programme to simulate the adult mind, why not rather try to produce one which simulates the child's?", "Alan Turing, 1950"],
  ["The Analytical Engine has no pretensions whatever to originate anything. It can do whatever we know how to order it to perform.", "Ada Lovelace, 1843"],
  ["The question of whether a computer can think is no more interesting than the question of whether a submarine can swim.", "Edsger W. Dijkstra, 1984"],
  ["The best way to predict the future is to invent it.", "Alan Kay, 1971"],
  ["From the age of six I had a mania for drawing the shapes of things.", "Katsushika Hokusai, 1834"],
  ["Until the age of seventy, nothing I drew was worthy of notice.", "Katsushika Hokusai, 1834"],
  ["Art does not reproduce the visible; rather, it makes visible.", "Paul Klee, 1920"],
  ["I am always doing what I can't do yet, in order to learn how to do it.", "Vincent van Gogh, 1885"],
  ["We don't make mistakes, just happy accidents.", "Bob Ross, The Joy of Painting"],
];
const TIPS = [
  "Only one model is loaded at a time, so even big models get the whole memory.",
  "Every finished task is saved right away. If you stop, you lose nothing.",
  "The picture jury runs last, after all models are unloaded.",
  "Plugged in and nothing else running: that gives the fairest numbers.",
];
let quoteIx = Math.floor(Math.random() * QUOTES.length);
function quoteHTML() {
  const [q, who] = QUOTES[quoteIx % QUOTES.length];
  return `<blockquote class="quote"><p>“${esc(q)}”</p><cite>${esc(who)}</cite></blockquote>`;
}
setInterval(() => {
  quoteIx++;
  for (const el of $$(".wait .quote")) el.outerHTML = quoteHTML();
}, 14000);

/** Big progress box. pct: 0–100 or null (unknown, animated). */
function waitHTML(title, pct, detail, extra = "") {
  const bar = pct == null ? `<div class="bar big busy"><i></i></div>`
    : `<div class="bar big"><i style="width:${Math.max(2, Math.min(100, pct)).toFixed(1)}%"></i></div>`;
  return `<div class="wait">
    <div class="wait-head"><strong>${title}</strong>${pct != null ? `<span class="pct">${Math.round(pct)} %</span>` : ""}</div>
    ${bar}<div class="muted small">${detail || ""}</div>${extra}
    ${quoteHTML()}
    <div class="tip muted small">Tip: ${esc(TIPS[quoteIx % TIPS.length])}</div></div>`;
}
const fmtTime = s => s < 60 ? `${Math.max(1, Math.round(s))} s` : `${Math.round(s / 60)} min`;

// -- My PC ---------------------------------------------------------------------------------
async function loadProfile() {
  $("#pc-cards").innerHTML = `<div class="muted">Scanning hardware …</div>`;
  try {
    const [res] = await bench(["detect", "--json", "-"]);
    state.profile = res.profile;
    renderProfile();
    renderRunModels();
    renderMemory();
    if (state.score === undefined) loadScore();
  } catch (e) {
    $("#pc-cards").innerHTML = `<div class="panel">${esc(e)}</div>`;
  }
}

function renderProfile() {
  const p = state.profile, hw = p.hardware, pw = p.power, ll = p.llama_cpp;
  const mem = p.memory || { gpus: [], unified: true };
  const dev = ll?.devices?.[0];
  const power = pw.on_ac_power === true ? "Plugged in" : pw.on_ac_power === false ? "On battery" : "Unknown";
  const cards = [
    ["Device", hw.device_model || "–", hw.vendor || ""],
    ["Processor", hw.cpu || "–", hw.cpu_threads ? `${hw.cpu_threads} threads` : ""],
    ["Memory (RAM)", mem.ram_total_mb ? gbm(mem.ram_total_mb) : "–", mem.ram_available_mb ? `${gbm(mem.ram_available_mb)} free right now` : ""],
    ["Graphics", dev ? dev.name : (mem.gpus[0]?.name || osGpu(hw) || "Unknown until the AI engine is installed"),
      mem.unified ? "No own VRAM · shares system RAM"
        : mem.gpus.map(g => `${gbm(g.vram_total_mb)} VRAM` + (g.vram_free_mb != null ? `, ${gbm(g.vram_free_mb)} free` : "")).join(" · ")],
    ["AI engine (llama.cpp)", ll ? (ll.backend === "CPU" ? "CPU only" : ll.backend) : "Not installed",
      ll ? (ll.managed ? "Installed by Hokusai Bench" : "Your own build") + ` · ${ll.version || "?"}` : "", "llama"],
    ["Power", power, pw.power_profile ? `Profile: ${pw.power_profile}` : ""],
  ];
  $("#pc-cards").innerHTML = cards.map(([l, v, s, kind]) =>
    `<div class="card ${kind || ""}"><div class="label">${esc(l)}</div><div class="value">${esc(v)}</div><div class="sub">${esc(s)}</div>
      ${kind === "llama" ? llamaAction(ll) : ""}</div>`).join("");

  const models = p.models || [];
  $("#pc-models").innerHTML = models.length ? `<table>
    <tr><th>Name</th><th>Architecture</th><th>Parameters</th><th>Quantization</th><th>File size</th><th>Images</th></tr>
    ${models.map(m => `<tr><td><strong>${esc(m.name)}</strong></td><td>${esc(m.architecture || "–")}</td>
      <td class="num">${m.params ? (m.params / 1e9).toFixed(1) + " B" : "–"}${m.active_params ? ` <span class="muted">(${(m.active_params / 1e9).toFixed(1)} active)</span>` : ""}</td>
      <td>${esc(m.quant || "–")}</td><td class="num">${gb(m.file_size)}</td><td>${m.mmproj ? "✓" : "–"}</td></tr>`).join("")}
  </table>` : `<p class="muted">No models yet. Get some under <a href="#" data-goto="models">Models</a>.</p>`;
}
$("#pc-refresh").addEventListener("click", loadProfile);

function osGpu(hw) {
  const g = (hw.gpus_sysfs || []).find(x => x.name || x.vendor);
  return g ? (g.name || `${g.vendor} graphics`) : "";
}

function llamaAction(ll) {
  const job = state.jobs["llama"];
  if (job) return progressCell(job);
  if (ll?.managed) return "";
  const why = ll ? "Same engine as every other PC, so results compare fairly."
    : "Needed to run models. About 40 MB, uses your graphics card through Vulkan (Metal on Mac).";
  return `<button id="llama-install" class="small ${ll ? "" : "primary"}" title="${esc(why)}">${ll ? "Use standard engine" : "Install engine"}</button>`;
}
$("#pc-cards").addEventListener("click", e => {
  if (!e.target.closest("#llama-install")) return;
  if (busy("run") || busy("score")) return toast("Wait until the measurement is done.", true);
  startJob("llama", "AI engine", ["llama", "--json", "install"], ({ json }) => {
    const j = state.jobs.llama;
    if (!json || !j) return;
    if (json.event === "start") { j.total = json.size; j.text = `${gb(json.size)} · starting`; }
    if (json.event === "progress") { j.done = json.done; j.total = json.total; j.text = `${gb(json.done)} of ${gb(json.total)}`; }
    if (json.event === "unpack") j.text = "unpacking …";
    if (json.event === "error") j.error = (json.source ? json.source + ": " : "") + json.message;
    renderJobs(); renderProfile();
  }, ({ code }, j) => {
    if (code === 0) { toast("AI engine installed."); loadProfile(); }
    else { toast(j?.error || "Install failed.", true); renderProfile(); }
  });
  renderProfile();
});

// The core writes device warnings in German (score.json, runs.jsonl); the app shows them in English.
const WARNINGS_EN = [
  [/^Akkubetrieb: Messung nicht vergleichbar$/, () => "On battery: measurement not comparable"],
  [/^Hohe CPU-Last im Hintergrund \((.+) %\)$/, m => `High CPU load in the background (${m[1]} %)`],
  [/^Laufender Download im Hintergrund \((.+) Mbit\/s\)$/, m => `Download running in the background (${m[1]} Mbit/s)`],
  [/^Energieprofil '(.+)':/, m => `Power profile '${m[1]}': speeds may be lower (choose 'performance' for full measurements)`],
];
function warningEn(w) {
  for (const [re, f] of WARNINGS_EN) { const m = String(w).match(re); if (m) return f(m); }
  return w;
}

// -- PC score ------------------------------------------------------------------------------
const TIER_OFF = { too_big: "doesn't fit", not_measured: "not measured", incomplete: "incomplete" };

async function loadScore() {
  try {
    const [s] = await bench(["score", "--last", "--json"]);
    state.score = s.empty ? null : s;
  } catch { state.score = null; }
  renderScore();
}

function renderScore(progress, pct = null) {
  const box = $("#score-body"), s = state.score;
  if (progress) { box.innerHTML = waitHTML("Measuring this PC", pct, progress); return; }
  if (!s) {
    box.innerHTML = `<div class="score-note muted">No score yet. Download the quick set under
      <a href="#" data-goto="models">Models</a>, then press <strong>Measure</strong>. Takes a few minutes; plug in your charger.</div>`;
    return;
  }
  const answer = t => {
    const v = Object.values(s.models).filter(m => m.tier === t && m.answer_tps).map(m => m.answer_tps);
    return v.length ? `answers ~${Math.round(v.reduce((a, b) => a + b) / v.length)} tokens/s` : "";
  };
  const tiers = Object.entries(s.tiers).map(([t, v]) => v.score
    ? `<div class="tiercard" title="${esc(TIERS[t])}"><div class="t">${t}</div><div class="v">${Math.round(v.score)}</div><div class="s">${answer(t)}</div></div>`
    : `<div class="tiercard off"><div class="t">${t}</div><div class="v">${TIER_OFF[v.status] || "–"}</div><div class="s">${esc(TIERS[t])}</div></div>`).join("");
  const total = s.overall
    ? `<div class="score-total"><small>Overall</small><div class="big">${Math.round(s.overall)}</div><small>${s.complete ? "all classes" : "partial: " + s.missing_tiers.join(", ") + " missing"}</small></div>`
    : `<div class="score-total"><small>Overall</small><div class="big">–</div><small>nothing measured</small></div>`;
  const own = Object.entries(s.models || {}).filter(([, m]) => m.tier === "own");
  const ownHTML = own.length ? `<div class="own-scores"><h3>Your own models</h3>
    <p class="muted small">Same formula, shown apart: other PCs have different files, so these don't count toward the overall score.</p>
    <div class="score-row">${own.map(([id, m]) => `<div class="tiercard own" title="${esc(id)}"><div class="t">${esc(id)}</div>
      <div class="v">${m.score ? Math.round(m.score) : "–"}</div><div class="s">${m.answer_tps ? `answers ~${Math.round(m.answer_tps)} tokens/s` : "incomplete"}</div></div>`).join("")}</div></div>` : "";
  const warn = s.comparable === false ? `<div class="score-note warn">Not comparable: ${esc((s.warnings || []).map(warningEn).join("; "))}</div>` : "";
  box.innerHTML = `<div class="score-row">${total}${tiers}</div>${ownHTML}${warn}
    <div class="score-note muted small">Measured ${esc((s.created || "").replace("T", " "))}. 100 points ≈ an answer speed of 10 tokens/s.
      XS–XL are model size classes, from small models to very large ones.</div>`;
}

$("#score-start").addEventListener("click", () => {
  if (busy("pull:")) return toast("Wait for downloads to finish first: they skew the results.", true);
  preflight("PC score", startScore);
});
function startScore() {
  if (busy("pull:")) return toast("Wait for downloads to finish first: they skew the results.", true);
  const args = ["score", "--json"];
  if ($("#score-scope").value === "quick") args.push("--quick");
  if ($("#score-scope").value === "own") args.push("--own");
  $("#score-start").hidden = true;
  $("#score-stop").hidden = false;
  renderScore("Checking model files …");
  let plan = [];
  startJob("score", "PC score", args, ({ json }) => {
    const j = state.jobs.score;
    if (!json || !j) return;
    if (json.event === "plan") {
      plan = json.models;
      if (!plan.length) renderScore("No benchmark models downloaded yet. Get the quick set under Models first.");
    }
    // 4 measurements per model; each result moves the bar
    const pct = () => j.total ? 100 * j.done / j.total : null;
    if (json.event === "model") {
      j.total = json.count * 4; j.done = json.index * 4; j.text = `${json.id} (${json.index + 1}/${json.count})`;
      j.model = `<strong>${esc(json.id)}</strong> (${json.index + 1} of ${json.count})`;
      renderScore(`Loading ${j.model} …`, pct());
    }
    if (json.event === "result") {
      j.done++;
      renderScore(`${j.model}: ${json.case.startsWith("tg") ? "answers" : "reads"} at <strong>${Math.round(json.tps)} tokens/s</strong>`, pct());
    }
    if (json.event === "cooldown") renderScore(`Short pause so the PC cools down (${json.seconds} s) …`, pct());
    if (json.event === "score") { state.score = json; }
    if (json.event === "error") j.error = (json.source ? json.source + ": " : "") + json.message;
    renderJobs();
  }, ({ code, cancelled }, j) => {
    $("#score-start").hidden = false;
    $("#score-stop").hidden = true;
    if (cancelled) toast("PC score stopped.");
    else if (code !== 0) toast(j?.error || "PC score failed.", true);
    renderScore();
  });
}
$("#score-stop").addEventListener("click", () => invoke("bench_cancel", { job: "score" }));

// -- Before a measurement: plug in, close other apps ---------------------------------------
let skipPreflight = false;

async function preflight(what, start) {
  if (skipPreflight) return start();
  const dlg = $("#prep");
  const pw = state.profile?.power || {};
  $("#prep-title").textContent = `Before the ${what.toLowerCase()} starts`;
  $("#prep-power").innerHTML = pw.on_ac_power === false
    ? `<span class="warn">⚠ On battery.</span> Plug in your charger, laptops slow down on battery.`
    : pw.on_ac_power === true ? `✓ Plugged in.` : `Plug in your charger if this is a laptop.`;
  $("#prep-apps").innerHTML = `<div class="muted small">Looking for open apps …</div>`;
  $("#prep-close").hidden = true;
  dlg.showModal();
  let apps = [];
  try {
    const [res] = await bench(["apps", "--json"]);
    apps = res.apps || [];
    const free = res.memory?.ram_available_mb;
    $("#prep-free").textContent = free ? `${gbm(free)} of memory free right now.` : "";
  } catch { /* the list is optional */ }
  $("#prep-apps").innerHTML = apps.length
    ? `<p class="small">These apps use memory or CPU and can lower your numbers. Tick the ones Hokusai Bench may close for you.
        They close like with their own close button, so they can still ask you to save.</p>
       <div class="prep-list">${apps.map(a => `<label class="prep-app"><input type="checkbox" value="${esc(a.name)}">
         <span class="name">${esc(a.label || a.name)}</span><span class="muted small">${a.rss_mb >= 1024 ? gbm(a.rss_mb) : a.rss_mb + " MB"}</span></label>`).join("")}</div>
       <button type="button" id="prep-all" class="link small">Select all</button>`
    : `<p class="small">✓ No other big apps open.</p>`;
  const sync = () => {
    const n = $$("#prep-apps input:checked").length;
    $("#prep-close").hidden = !n;
    $("#prep-close").textContent = `Close ${n} app${n === 1 ? "" : "s"} and start`;
  };
  $("#prep-apps").onchange = sync;
  $("#prep-apps").onclick = e => { if (e.target.id === "prep-all") { $$("#prep-apps input").forEach(i => i.checked = true); sync(); } };
  $("#prep-start").onclick = () => { skipPreflight = $("#prep-skip").checked; dlg.close(); start(); };
  $("#prep-cancel").onclick = () => dlg.close();
  $("#prep-close").onclick = async () => {
    const names = $$("#prep-apps input:checked").map(i => i.value);
    $("#prep-close").disabled = true;
    $("#prep-close").textContent = "Closing …";
    try {
      const [res] = await bench(["apps", "--json", "--close", ...names]);
      const failed = (res.results || []).filter(r => !r.ok).map(r => r.name);
      if (failed.length) toast(`Could not close: ${failed.join(", ")}`, true);
    } catch (e) { toast(String(e), true); }
    await new Promise(r => setTimeout(r, 3000)); // give the apps a moment to quit and free memory
    $("#prep-close").disabled = false;
    skipPreflight = $("#prep-skip").checked;
    dlg.close();
    start();
  };
}

// -- Background jobs -----------------------------------------------------------------------
const handlers = {};

async function startJob(job, label, args, onLine, onExit) {
  if (state.jobs[job]) return toast(`${label} is already running`);
  state.jobs[job] = { label, done: 0, total: 0, text: "starting …" };
  handlers[job] = { onLine, onExit };
  renderJobs();
  try {
    await invoke("bench_start", { job, args });
  } catch (e) {
    delete state.jobs[job];
    renderJobs();
    toast(String(e), true);
  }
}

function renderJobs() {
  $("#jobs").innerHTML = Object.values(state.jobs).map(j => {
    const pct = j.total ? Math.min(100, (100 * j.done) / j.total) : 0;
    return `<div class="job"><div>${esc(j.label)}</div><div class="muted">${esc(j.text)}</div>
      ${j.total ? `<div class="bar"><i style="width:${pct.toFixed(1)}%"></i></div>` : ""}</div>`;
  }).join("");
}

const busy = prefix => Object.keys(state.jobs).some(k => k.startsWith(prefix));

T.event.listen("bench://line", ({ payload }) => handlers[payload.job]?.onLine?.(payload));
T.event.listen("bench://exit", ({ payload }) => {
  const h = handlers[payload.job];
  const job = state.jobs[payload.job];
  delete state.jobs[payload.job];
  delete handlers[payload.job];
  renderJobs();
  h?.onExit?.(payload, job);
});

// -- Downloads (shared by both tabs) -----------------------------------------------------
const pullJob = key => "pull:" + key;

function progressCell(job) {
  const pct = job.total ? (100 * job.done) / job.total : 0;
  return `<div class="progress"><div class="bar"><i style="width:${pct.toFixed(1)}%"></i></div>
    <small>${esc(job.text)}</small></div>`;
}

function rerenderModels() {
  renderReference();
  renderHFResults();
  renderFiles();
}

const QUICK = "quick";

/** Job that shows a reference model's progress: its own download or the quick-set queue. */
function refJob(id) {
  const own = state.jobs[pullJob(id)];
  if (own) return { job: own, key: pullJob(id) };
  const q = state.jobs[pullJob(QUICK)];
  if (!q?.queue?.includes(id)) return null;
  if (q.current === id) return { job: q, key: pullJob(QUICK) };
  return { job: { done: 0, total: 0, text: q.finished?.includes(id) ? "done ✓" : "queued" }, key: pullJob(QUICK) };
}

/** Download a benchmark model (by id) or a Hugging Face repo (optionally one file).
 *  queue: several reference ids in one core process (quick set). */
function pull(key, label, args, onDone, queue) {
  if (busy("run") || busy("score")) return toast("Downloads are paused while a measurement runs (they skew the results).", true);
  const job = pullJob(key);
  startJob(job, label, ["models", "--json", "pull", ...args], ({ json }) => {
    const j = state.jobs[job];
    if (!json || !j) return;
    if (queue && !j.queue) { j.queue = queue; j.finished = []; }
    if (json.event === "item") { j.current = json.source; j.done = 0; j.total = 0; j.text = "starting …"; }
    if (json.event === "result" && j.finished) j.finished.push(json.source);
    if (json.event === "start") {
      j.total = json.size;
      j.text = `${gb(json.size)} · starting`;
    }
    if (json.event === "progress" && json.phase === "download") {
      j.done = json.done; j.total = json.total;
      j.text = `${gb(json.done)} of ${gb(json.total)} · ${mbs(json.rate)}`;
    }
    if (json.event === "progress" && json.phase === "hash") j.text = "checking file …";
    if (json.event === "error") j.error = (json.source ? json.source + ": " : "") + json.message;
    renderJobs();
    rerenderModels();
  }, ({ code, cancelled }, j) => {
    if (cancelled) toast(`${label}: stopped. Downloading again resumes where it stopped.`);
    else if (code === 0) { toast(`${label}: downloaded and verified.`); loadProfile(); }
    else toast(`${label}: ${j?.error || "download failed."}`, true);
    loadReference();
    rerenderModels();
    onDone?.(code);
  });
  rerenderModels();
}

document.addEventListener("click", e => {
  const b = e.target.closest("[data-cancel]");
  if (b) invoke("bench_cancel", { job: b.dataset.cancel });
});
const cancelBtn = job => `<button class="small" data-cancel="${esc(job)}" title="Stop (resumes later)">✕</button>`;

// -- Models: benchmark models --------------------------------------------------------------
async function loadReference(verify = false) {
  $("#ref-note").textContent = verify ? "Checking files, this can take a minute for large models …" : "";
  try {
    const lines = await bench(["models", "--json", verify ? "verify" : "list"]);
    const ref = lines.find(l => l.event === "reference");
    state.reference = ref;
    state.token = ref.token;
    renderReference();
    renderToken();
    renderMemory();
  } catch (e) {
    toast(String(e), true);
  }
  $("#ref-note").textContent = "";
}

function quickTodo() {
  return (state.reference?.models || []).filter(m => m.quick && m.status !== "ok" && m.fit.level !== "too_big");
}

function renderReference() {
  const ref = state.reference;
  if (!ref) return;
  const todo = quickTodo();
  const qb = $("#ref-quick");
  qb.disabled = !todo.length;
  qb.textContent = todo.length
    ? `Download quick set (${todo.length} ${todo.length === 1 ? "model" : "models"} · ${gb(todo.reduce((s, m) => s + m.size, 0))})`
    : "Quick set ready ✓";

  let html = `<table class="ref"><tr><th>Model</th><th>Download</th><th>Fits your PC?</th><th></th></tr>`;
  for (const tier of Object.keys(TIERS)) {
    const rows = ref.models.filter(m => m.tier === tier);
    if (!rows.length) continue;
    html += `<tr class="group"><td colspan="4"><span class="tier">${tier}</span> ${esc(TIERS[tier])}</td></tr>`;
    for (const m of rows) {
      const rj = refJob(m.id);
      let act;
      if (rj) act = `<div class="row-act">${progressCell(rj.job)}${cancelBtn(rj.key)}</div>`;
      else if (m.status === "ok") act = badge("ok", "Ready ✓", m.tier === "jury"
        ? "Downloaded and verified. Rates pictures after each benchmark." : "Downloaded and verified. Counts toward the PC score.");
      else if (m.status === "unverified")
        act = `<button class="small" data-verify title="This file is already on your PC. Check it once so it counts toward the PC score.">Found · check it</button>`;
      else {
        const other = m.status === "different"
          ? `<span class="muted small" title="A file with this name is on your PC, but it's a different version. You can still benchmark it as your own model; it just doesn't count toward the overall PC score.">other version found</span>` : "";
        act = `<div class="row-act">${other}<button class="small ${m.fit.level === "too_big" ? "" : "primary"}" data-pull="${esc(m.id)}">Download</button></div>`;
      }
      const kindText = { moe: "Mixture of experts", vision: "Vision model + image encoder" }[m.kind] || "Dense";
      html += `<tr><td><strong>${esc(m.id)}</strong>${m.quick ? " " + badge("ref", "Quick set", "One model per class plus the jury. Enough for a first PC score.") : ""}
          <div class="muted small">${kindText} · ${esc(m.license)} license</div></td>
        <td class="num">${gb(m.size)}</td>
        <td>${fitBadge(m.fit)}</td>
        <td class="act">${act}</td></tr>`;
    }
  }
  $("#ref-table").innerHTML = html + "</table>";
}

$("#ref-table").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.pull) {
    const m = state.reference.models.find(x => x.id === b.dataset.pull);
    if (m.fit.level === "too_big" && !confirm(`${m.id} is probably too big for this PC. Download anyway?`)) return;
    pull(m.id, m.id, [m.id]);
  }
  if ("verify" in b.dataset) loadReference(true);
});
$("#ref-check").addEventListener("click", () => {
  if (busy("run") || busy("score")) return toast("Wait until the measurement is done.", true);
  const wait = $("#ref-wait");
  const t0 = Date.now();
  let plan = { files: 0, bytes: 0 }, doneBytes = 0, fileIx = 0, cur = { done: 0, total: 0, file: "" };
  wait.hidden = false;
  wait.innerHTML = waitHTML("Checking files", null, "Looking for benchmark model files …");
  $("#ref-check").disabled = true;
  const show = () => {
    const done = doneBytes + cur.done;
    const pct = plan.bytes ? 100 * done / plan.bytes : null;
    const secs = (Date.now() - t0) / 1000;
    const left = done > 0 && plan.bytes > done ? ` · ${fmtTime(secs / done * (plan.bytes - done))} left` : "";
    wait.innerHTML = waitHTML("Checking files", pct,
      `File ${fileIx} of ${plan.files}: ${esc(cur.file)} · ${gb(done)} of ${gb(plan.bytes)}${left}`);
  };
  startJob("verify", "Checking files", ["models", "--json", "verify", "--all"], ({ json }) => {
    const j = state.jobs.verify;
    if (!json || !j) return;
    if (json.event === "verify_plan") { plan = json; j.total = json.bytes; }
    if (json.event === "hash") { doneBytes += cur.total; cur = { done: 0, total: 0, file: json.file }; fileIx++; }
    if (json.event === "progress" && json.phase === "hash") { cur.done = json.done; cur.total = json.total; }
    if (json.event === "reference") { state.reference = json; renderReference(); }
    j.done = doneBytes + cur.done;
    j.text = plan.files ? `file ${fileIx} of ${plan.files}` : "starting …";
    renderJobs();
    if (json.event !== "reference") show();
  }, ({ code }) => {
    wait.hidden = true;
    $("#ref-check").disabled = false;
    if (code !== 0) return toast("Check failed.", true);
    const rows = state.reference?.models || [];
    const ok = rows.filter(m => m.status === "ok").length, bad = rows.filter(m => m.status === "different").length;
    toast(`Checked: ${ok} file${ok === 1 ? "" : "s"} OK` + (bad ? `, ${bad} other version (measured as your own model)` : "") + ".");
  });
});
$("#ref-quick").addEventListener("click", () => {
  const todo = quickTodo().filter(m => !state.jobs[pullJob(m.id)]);
  if (!todo.length) return;
  // One core process downloads the whole queue, one model after the other (full bandwidth, resumable).
  // The window must not drive the queue: Windows throttles it in the background and the queue stalled.
  const ids = todo.map(m => m.id);
  pull(QUICK, `Quick set (${ids.length})`, ids, null, ids);
});

// -- Hugging Face token (optional) -----------------------------------------------------------
function renderToken() {
  const st = state.token;
  const fromEnv = st?.source === "env";
  $("#token-text").hidden = false;
  $("#token-text").textContent = !st?.set ? "" : fromEnv ? "Hugging Face token active (HF_TOKEN)" : "Hugging Face token active ✓";
  const edit = $("#token-edit");
  edit.hidden = fromEnv;
  edit.textContent = st?.set ? "Remove" : "Add Hugging Face token for faster downloads";
  edit.dataset.mode = st?.set ? "remove" : "add";
  $("#token-form").hidden = true;
}

$("#token-edit").addEventListener("click", async () => {
  if ($("#token-edit").dataset.mode === "remove") {
    try {
      const [st] = await bench(["models", "--json", "token", "--remove"]);
      state.token = st;
      renderToken();
      toast("Token removed.");
    } catch (e) { toast(String(e), true); }
    return;
  }
  $("#token-form").hidden = false;
  $("#token-edit").hidden = true;
  $("#token-text").hidden = true;
  $("#token-input").focus();
});
$("#token-cancel").addEventListener("click", () => {
  $("#token-input").value = "";
  renderToken();
});
$("#token-form").addEventListener("submit", async e => {
  e.preventDefault();
  const input = $("#token-input");
  if (!input.value.trim()) return;
  try {
    state.token = await invoke("set_hf_token", { token: input.value });
    input.value = "";
    renderToken();
    toast("Token checked and saved.");
  } catch (err) {
    toast(String(err), true);
  }
});

// -- Models: browse Hugging Face -----------------------------------------------------------
let searchSeq = 0;
async function searchHF(q) {
  const seq = ++searchSeq;
  state.hfLoaded = true;
  $("#hf-results").innerHTML = `<div class="muted">${q ? "Searching …" : "Loading popular models …"}</div>`;
  try {
    const [res] = await bench(["models", "--json", "search", ...q.split(/\s+/).filter(Boolean), "--limit", "30"]);
    if (seq !== searchSeq) return; // a newer search is on its way
    state.hfResults = res.results;
    state.hfQuery = q;
    renderHFResults();
  } catch (err) {
    if (seq === searchSeq) $("#hf-results").innerHTML = `<div class="muted">${esc(err)}</div>`;
  }
}

let searchTimer;
$("#hf-query").addEventListener("input", e => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => searchHF(e.target.value.trim()), 350);
});
$("#hf-form").addEventListener("submit", e => {
  e.preventDefault();
  clearTimeout(searchTimer);
  searchHF($("#hf-query").value.trim());
});

function renderHFResults() {
  const box = $("#hf-results");
  if (!state.hfLoaded) return;
  const res = state.hfResults;
  if (!res.length) { box.innerHTML = `<div class="muted">No models found.</div>`; return; }
  const head = state.hfQuery ? "" : `<div class="muted small">Most downloaded</div>`;
  box.innerHTML = head + res.map(r => {
    const job = state.jobs[pullJob(r.repo)];
    const locked = r.gated && !state.token?.set;
    const sel = state.hfRepo?.repo === r.repo ? " sel" : "";
    const act = job ? `${progressCell(job)}${cancelBtn(pullJob(r.repo))}`
      : `<button class="small ghost" data-versions="${esc(r.repo)}" title="Pick a specific version (quantization)">Versions</button>
      <button class="small primary" data-get="${esc(r.repo)}" ${locked ? "disabled" : ""}
        title="${locked ? "Needs a Hugging Face token and an accepted license" : "Picks the best version that fits your PC"}">Download</button>`;
    const [owner, name] = r.repo.split("/");
    return `<div class="item${sel}">
      <div><div class="name">${esc(name.replace(/[-_.]?gguf$/i, ""))} <span class="owner">by ${esc(owner)}</span></div>
      <div class="meta">${r.downloads.toLocaleString("en-US")} downloads · ${esc(r.license || "license unknown")}
        ${r.pipeline === "image-text-to-text" ? " · understands images" : ""}${r.gated ? " · " + badge("different", "login needed") : ""}</div></div>
      <div class="row-act">${act}</div></div>`;
  }).join("");
}

$("#hf-results").addEventListener("click", async e => {
  const get = e.target.closest("[data-get]");
  if (get) {
    const repo = get.dataset.get;
    pull(repo, repo.split("/").pop(), [repo]);
    return;
  }
  const ver = e.target.closest("[data-versions]");
  if (!ver) return;
  const repo = ver.dataset.versions;
  state.hfRepo = { repo, loading: true };
  renderHFResults();
  renderFiles();
  try {
    const [info] = await bench(["models", "--json", "files", repo]);
    if (state.hfRepo?.repo === repo) state.hfRepo = info;
  } catch (err) {
    state.hfRepo = { repo, error: String(err) };
  }
  renderFiles();
});

/** Same choice as `bench models pull` without --file: Q4_K_M if it fits, else the largest that fits. */
function recommended(models) {
  const q4 = models.find(f => (f.quant || "").toUpperCase() === "Q4_K_M" && f.fit.level === "ok");
  if (q4) return q4;
  const sensible = models.filter(f => !["F32", "F16", "BF16"].includes((f.quant || "").toUpperCase()));
  const ok = (sensible.length ? sensible : models).filter(f => f.fit.level === "ok");
  return ok.length ? ok[ok.length - 1] : (sensible[0] || models[0]);
}

function renderFiles() {
  const box = $("#hf-files");
  const info = state.hfRepo;
  if (!info) {
    box.innerHTML = `<div class="hint muted small">Click <strong>Download</strong> to get the best version for your PC,
      or <strong>Versions</strong> to pick one yourself. Smaller versions are faster, larger ones are more accurate.</div>`;
    return;
  }
  if (info.loading) { box.innerHTML = `<div class="muted">Loading versions of ${esc(info.repo)} …</div>`; return; }
  if (info.error) { box.innerHTML = `<div class="muted">${esc(info.error)}</div>`; return; }
  const models = info.files.filter(f => f.kind === "model");
  const locked = info.gated && !state.token?.set;
  const rec = recommended(models);
  box.innerHTML = `<div class="muted small">${esc(info.repo)} · ${esc(info.license || "license unknown")}</div>` +
    (models.length ? [rec, ...models.filter(f => f !== rec)].map(f => {
      const key = info.repo + "|" + f.name;
      const job = state.jobs[pullJob(key)];
      const isRec = f === rec;
      return `<div class="item${isRec ? " rec" : ""}"><div><div class="name">${esc(f.quant || f.name.split("/").pop())}${isRec ? " " + badge("ref", "Recommended", "Best balance of quality and speed that fits your PC") : ""}</div>
        <div class="meta">${esc(f.name.split("/").pop())}${f.parts.length > 1 ? ` · ${f.parts.length} parts` : ""}</div></div>
        <div class="row-act">${fitBadge(f.fit)}<span class="num">${gb(f.size)}</span>
        ${job ? progressCell(job) + cancelBtn(pullJob(key))
          : `<button class="small primary" data-file="${esc(f.name)}" ${locked ? "disabled" : ""}>Download</button>`}</div></div>`;
    }).join("") : `<div class="muted">No GGUF model file in this repo.</div>`);
}

$("#hf-files").addEventListener("click", e => {
  const b = e.target.closest("[data-file]");
  if (!b) return;
  const info = state.hfRepo, file = b.dataset.file;
  pull(info.repo + "|" + file, `${info.repo.split("/").pop()} ${file.split("/").pop()}`,
    [info.repo, "--file", file, "--revision", info.revision]);
});

// -- Benchmark -----------------------------------------------------------------------------
function renderRunModels() {
  const models = state.profile?.models || [];
  const box = $("#run-models");
  const chosen = new Set($$("input:checked", box).map(i => i.value));
  box.innerHTML = models.length ? models.map(m => `<label class="chip ${chosen.has(m.name) ? "on" : ""}">
    <input type="checkbox" value="${esc(m.name)}" ${chosen.has(m.name) ? "checked" : ""}>${esc(m.name)}
    <span class="muted small">${gb(m.file_size)}</span></label>`).join("")
    : `<span class="muted">No models found.</span>`;
}
$("#run-models").addEventListener("change", e => e.target.closest(".chip")?.classList.toggle("on", e.target.checked));
$("#run-suites").addEventListener("change", e => e.target.closest(".chip")?.classList.toggle("on", e.target.checked));

$("#run-start").addEventListener("click", () => {
  if (!$$("#run-models input:checked").length) return toast("Pick at least one model.", true);
  if (!$$("#run-suites input:checked").length) return toast("Pick at least one test.", true);
  if (busy("pull:")) return toast("Wait for downloads to finish first: they skew the results.", true);
  preflight("Benchmark", startRun);
});
function startRun() {
  const models = $$("#run-models input:checked").map(i => i.value);
  if (!models.length) return toast("Pick at least one model.", true);
  if (busy("pull:")) return toast("Wait for downloads to finish first: they skew the results.", true);
  const suites = $$("#run-suites input:checked").map(i => i.value);
  if (!suites.length) return toast("Pick at least one test.", true);
  const depth = $("#run-suite").value;
  const all = suites.length === 6;
  const suiteArg = depth === "full" ? (all ? "full" : suites.join(","))
    : (all ? depth : depth + ":" + suites.join(","));
  const args = ["run", "--suite", suiteArg, "--models", models.join(","), "-y", "--no-open"];
  if (!$("#run-jury").checked) args.push("--no-jury");
  const log = $("#run-log");
  log.textContent = `$ bench ${args.join(" ")}\n`;
  $("#run-start").hidden = true;
  $("#run-stop").hidden = false;
  $("#run-state").textContent = "running …";
  const wait = $("#run-wait");
  const t0 = Date.now();
  const last = [];
  wait.hidden = false;
  wait.innerHTML = waitHTML("Getting ready", null, "Checking models and memory …");
  const showRun = (j, title, detail) => {
    const pct = j.total ? 100 * j.done / j.total : null;
    const left = j.done && j.total > j.done ? ` · about ${fmtTime((Date.now() - t0) / 1000 / j.done * (j.total - j.done))} left` : "";
    const list = last.length ? `<ul class="recent">${last.map(r => `<li>${r}</li>`).join("")}</ul>` : "";
    wait.innerHTML = waitHTML(title, pct, detail + left, list);
  };
  startJob("run", "Benchmark", args, ({ text, json }) => {
    const j = state.jobs.run;
    if (json?.event === "run_progress" && j) {
      if (json.phase === "jury") {
        j.text = "picture jury"; j.done = json.done; j.total = json.total;
        showRun(j, "Picture jury", `A vision model looks at picture ${json.done + 1} of ${json.total} …`);
      } else if (json.phase === "model") {
        j.done = json.done; j.total = json.total; j.text = json.model;
        showRun(j, `Artist ${json.index + 1} of ${json.count}: ${esc(json.model)}`, "Loading the model …");
      } else {
        j.done = json.done; j.total = json.total; j.text = `${json.done}/${json.total} tasks`;
        const mark = json.status !== "ok" ? `<span class="muted">${json.status === "unsupported" ? "not supported" : esc(json.status)}</span>`
          : json.score == null ? `<span class="muted">measured</span>`
          : `<b class="${json.passed ? "ok" : "warn"}">${Math.round(json.score)} pts</b>`;
        last.unshift(`${esc(json.task)} ${mark}`);
        last.splice(4);
        showRun(j, esc(json.model), `${json.done} of ${json.total} tasks done`);
      }
      renderJobs();
      return;
    }
    const atEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
    log.textContent += text + "\n";
    if (atEnd) log.scrollTop = log.scrollHeight;
  }, ({ code, cancelled }) => {
    wait.hidden = true;
    $("#run-start").hidden = false;
    $("#run-stop").hidden = true;
    $("#run-state").textContent = cancelled ? "stopped (finished attempts are saved)" : code === 0 ? "done" : `exited with code ${code}`;
    if (code === 0) { toast("Benchmark done. The report is in the gallery."); loadGallery(); }
  });
}
$("#run-stop").addEventListener("click", () => invoke("bench_cancel", { job: "run" }));

// -- Gallery -------------------------------------------------------------------------------
async function loadGallery() {
  const runs = await invoke("list_runs");
  $("#gallery-list").innerHTML = runs.length ? runs.map(r => `<div class="item">
      <div><div class="name">${r.is_score ? "PC score" : "Run"} ${esc(r.name)}</div><div class="meta">${r.is_score ? "Speed of this PC" : r.has_report ? "Report ready" : "No report yet"}</div></div>
      ${r.has_report ? `<button class="small" data-open="${esc(r.path)}">Open report</button>` : ""}
    </div>`).join("") : `<div class="muted">No runs yet.</div>`;
}
$("#gallery-refresh").addEventListener("click", loadGallery);
$("#gallery-list").addEventListener("click", e => {
  const b = e.target.closest("[data-open]");
  if (b) invoke("open_report", { path: b.dataset.open }).catch(err => toast(String(err), true));
});

// -- Start ---------------------------------------------------------------------------------
invoke("app_info").then(i => {
  const el = $("#core-info");
  el.textContent = `Version ${i.version}`;
  el.title = `Core: ${i.bench}\nWorking folder: ${i.workdir}`;
});
renderFiles();
loadProfile();

// -- Live link (invite from a friend's server) ------------------------------------------------
function renderLive(st) {
  $("#live-off").hidden = !!st?.active;
  $("#live-on").hidden = !st?.active;
  if (st?.active) $("#live-text").textContent =
    `Connected to ${new URL(st.server).host} as “${st.name}”. Progress and results are sent live.`;
}
async function loadLive() {
  try { renderLive((await invoke("bench_json", { args: ["live", "--json", "status"] })).at(-1)); } catch { renderLive(null); }
}
$("#live-join").addEventListener("click", async () => {
  const link = $("#live-link").value.trim(), name = $("#live-name").value.trim();
  if (!link) return toast("Paste the invite link first.", true);
  const b = $("#live-join");
  b.disabled = true; b.textContent = "Connecting …";
  try {
    const st = (await invoke("bench_json", { args: ["live", "--json", "join", link, ...(name ? ["--name", name] : [])] })).at(-1);
    renderLive(st);
    toast("Connected. Your progress is now shared live.");
  } catch (e) { toast(String(e), true); }
  b.disabled = false; b.textContent = "Connect";
});
$("#live-leave").addEventListener("click", async () => {
  try { renderLive((await invoke("bench_json", { args: ["live", "--json", "leave"] })).at(-1)); toast("Disconnected. Nothing is sent any more."); }
  catch (e) { toast(String(e), true); }
});
loadLive();
