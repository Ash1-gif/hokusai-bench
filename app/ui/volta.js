// Volta workspace. It only draws events; where they come from (the core, or the recorded demo) does not matter.
//   task {id, text} · say {text} · step {id, kind: look | change | check, title, sub, state: run | ok | bad | back, from: [ids], body, diff}
//   ask {id, text, diff} · idle {}
"use strict";
/** A button that opens a small list above or below it. The system's own drop-downs look foreign and cut the text off.
    items: [{value, name, short: text on the button, note, off, logo: name of a model, tag: a word on the right}] */
window.voltaMenu = (label, items, { below = false, change, short } = {}) => {
  const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  let value = items[0]?.value ?? "";
  const face = make("button", { type: "button", className: "eu-pickb", title: label }), list = make("div", { className: "vo-menu" + (below ? " below" : ""), hidden: true });
  const el = make("div", { className: "vo-pick" }, face, list);
  face.setAttribute("aria-haspopup", "listbox");
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", label);
  const open = yes => { list.hidden = !yes; face.setAttribute("aria-expanded", yes); if (yes) (list.querySelector(".on") ?? list.firstChild)?.focus(); };
  const paint = () => {
    const now = items.find(i => i.value === value);
    face.textContent = now ? now.short ?? now.name : short ?? label;
    list.replaceChildren(...items.map(i => {
      const b = make("button", { type: "button", className: "vo-item" + (i.value === value ? " on" : "") + (i.off ? " off" : ""), onclick: () => { const was = value; value = i.value; paint(); open(false); face.focus(); if (was !== value) change?.(value); } },
        ...(i.logo ? [window.makerLogo(i.logo)] : []), make("b", { textContent: i.name }), ...(i.note ? [make("small", { textContent: i.note })] : []), ...(i.tag ? [make("em", { textContent: i.tag })] : []));
      if (i.logo) { b.classList.add("logo"); b.title = i.logo; }
      b.setAttribute("role", "option");
      b.setAttribute("aria-selected", i.value === value);
      return b;
    }));
  };
  face.addEventListener("click", () => open(list.hidden));
  el.addEventListener("keydown", e => {
    if (list.hidden) return;
    const all = [...list.children], at = all.indexOf(document.activeElement);
    if (e.key === "Escape") { open(false); face.focus(); e.stopPropagation(); }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); all[(at + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]?.focus(); }
  });
  el.addEventListener("focusout", e => { if (!el.contains(e.relatedTarget)) open(false); });
  open(false); paint();
  return { el, get item() { return items.find(i => i.value === value); }, get value() { return value; }, set value(v) { value = v; paint(); },
    set(next, best) { items = next; if (!items.some(i => i.value === value)) value = best ?? items[0]?.value ?? ""; paint(); } };
};
window.voltaView = (root, { send, project = "", models = [], hints = [], actions = [], ask1 = async () => [], notes = false, start, ask = "What should change?" }) => {
  const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const ICON = { link: "M8 1.500a1.700 1.700 0 1 1 0 3.400a1.700 1.700 0 0 1 0-3.400zM8 11.100a1.700 1.700 0 1 1 0 3.400a1.700 1.700 0 0 1 0-3.400zM8 5v6", ask: "M2.500 3.500h11v7.500H7L4 13.500V11H2.500z", look: "M4 2h5l3 3v9H4zM9 2v3h3", change: "M3 13l.6-2.700L10.800 3a1.400 1.400 0 0 1 2.200 2.200L5.700 12.400z", check: "M2.500 3.500h11v9h-11zM5 6.500l2 1.700-2 1.700M8.500 10H11" };
  const NS = "http://www.w3.org/2000/svg";
  const icon = kind => { const s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path"); s.setAttribute("viewBox", "0 0 16 16"); s.setAttribute("class", "vo-ic"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", ICON[kind]); s.append(p); return s; };
  const diff = text => make("pre", { className: "vo-diff" }, ...text.split("\n").map(l => make("i", { className: l[0] === "+" ? "add" : l[0] === "-" ? "del" : "", textContent: l || " " })));
  const SAID = { ask: "You asked", look: "Read", change: "Changed", check: "Ran" };
  const said = n => n.kind === "look" && n.title[0] === "“" ? "Searched" : SAID[n.kind];

  // True stories of people who followed an effect back to its cause, each with what it has to do with the map.
  // Sources: docs/volta.md. Add only checked ones.
  const STORIES = [["1854", "London has cholera. John Snow puts the deaths on a map, and they gather around one water pump. A list of names would not have shown that."],
    ["1846", "Uranus strays from its path. Le Verrier works out what must be pulling on it, and so Neptune is found. Nobody had to see the cause first, the effect led there."],
    ["1947", "A computer at Harvard fails. The engineers follow the fault to one relay and find a moth in it. The wrong result alone would never have told them."],
    ["1964", "An antenna hisses. Is it the city? The pigeons inside? They check one cause after the other. In the end it is the afterglow of the Big Bang."],
    ["1994", "A maths professor gets wrong results from his new Pentium. The cause is a few missing numbers in one table, far away from the result."],
    ["1996", "Ariane 5 breaks up less than a minute into its first flight. The cause is a piece of software taken over from the older Ariane 4."],
    ["1999", "A Mars probe is lost. One program counted in pounds, the other one in newtons. The mistake was not in a program, it was in the connection between two."]];
  const nodes = new Map();
  let picked = null, busy = false, steps = null, words = null, starters = null, next = [];
  const opened = new Set();

  const title = make("h1", { textContent: project });
  const mapB = make("button", { type: "button", textContent: "Hide map" });
  const log = make("div", { className: "vo-log" });
  log.setAttribute("role", "log");
  const text = make("textarea", { rows: 1, maxLength: 4000, placeholder: ask });
  text.setAttribute("aria-label", "Message to Volta");
  const model = window.voltaMenu("Model", models.map(m => ({ value: m, name: m, thinks: "switch" })), { change: () => thinkable() });
  const mode = window.voltaMenu("What Volta may do", [{ value: "ask", name: "Asks first", note: "Shows you every change and command. You say yes or no." },
    { value: "edit", name: "Edits freely", note: "Changes files right away. You can undo each change. It still asks before it runs commands." }]);
  // How long it thinks before each step: the wave slider of Euler. While Volta works, the same water moves.
  const LEVELS = [, { n: "Still", s: "No thinking. Fastest, good for small, clear changes.", p: 1, v: "off" }, { n: "Ripple", s: "Thinks briefly. Right for most work.", p: 2, v: "short" },
    { n: "Wave", s: "Thinks longer. For harder problems.", p: 3, v: "long" }, { n: "The Great Wave", s: "Thinks as long as it can.", p: 4, v: "max" }];
  const wide = make("div", { className: "vo-pop eu-pop", id: "vo-pop", hidden: true, innerHTML: `<div><section><div class="eu-lv"><b id="vo-name"></b><span id="vo-sub"></span></div>
    <div id="vo-track" class="w-track"><input id="vo-level" class="w-level" type="range" min="1" max="4" step="0.01" value="2" aria-label="How long Volta thinks"></div>
    <p class="vo-warn" hidden>Only for hard problems. Each step can take minutes, and on easy tasks a small model can talk itself out of a right answer.</p></section></div>` });
  const chip = make("button", { type: "button", id: "vo-chip", title: "How long it thinks before each step", innerHTML: '<svg viewBox="0 0 26 16" aria-hidden="true"><path id="vo-ic"/></svg><span id="vo-cn"></span>' });
  const water = make("canvas", { id: "vo-wave", className: "w-wave" });
  water.setAttribute("aria-hidden", "true");
  const pop = yes => { wide.hidden = !yes; chip.setAttribute("aria-expanded", yes); wave.wake(); };
  chip.addEventListener("click", () => pop(wide.hidden));
  let wave = null, soon = 0, mine = false; // mine: the wave opened by itself because work began
  /** Not every model can think, and gpt-oss cannot stop. */
  const thinkable = () => {
    const can = model.item?.thinks ?? "switch";
    chip.hidden = can === "no";
    LEVELS[1].s = can === "effort" ? "Thinks as little as this model can." : "No thinking. Fastest, good for small, clear changes.";
    if (!busy) wave?.set(wave.level);
  };
  const go = make("button", { type: "submit", className: "primary", textContent: "Send" });
  const box = make("form", { className: "eu-box", id: "vo-box" }, water, wide, text, make("div", { className: "eu-row" }, chip, model.el, mode.el, go));
  const flow = make("div", { className: "vo-flow" }), info = make("div", { className: "vo-info", hidden: true });
  const lines = document.createElementNS(NS, "svg");
  flow.append(lines);
  const story = make("p", { className: "vo-story" });
  let told = Math.floor(Math.random() * STORIES.length);
  const tell = () => { const [year, words] = STORIES[told = (told + 1) % STORIES.length]; story.replaceChildren(make("span", {}, make("b", { textContent: `The same idea in ${year}. ` }), words)); };
  tell();
  const clock = setInterval(() => { if (!story.isConnected) return clearInterval(clock); if (root.offsetParent && !document.hidden && !story.matches(":hover")) tell(); }, 40000);
  // Empty: what the map is for, in plain words. Later: one line on how to read it.
  const none = make("div", { className: "vo-none" }, make("h2", { textContent: "Why is there a map?" }),
    make("p", { textContent: "An AI can tell you that it is done. Here you can check what it really did." }),
    make("ul", {}, ...[["look", "Each card is one step: a file it read, a change it made, or a test it ran."],
      ["link", "A line between two cards means: this led to that."],
      ["change", "Something looks wrong? Follow the lines up to the reason, and undo just that change."]].map(([k, t]) => make("li", {}, icon(k), t))));
  const how = make("p", { className: "vo-how", hidden: true, textContent: "Read it from top to bottom. A line means: this led to that. Click a card to see what happened there." });
  const tip = make("p", { className: "vo-tip", hidden: true }); // above the field, so it also shows when the wave is closed
  const st = make("div", { className: "vo-st" },
    make("div", { className: "vo-talk" }, log, make("div", { className: "vo-foot" }, tip, box)),
    make("div", { className: "vo-map" }, how, make("div", { className: "vo-sea" }, none, flow), story, info));
  root.replaceChildren(make("header", { className: "eu-top" }, title, make("div", { className: "actions" }, ...actions, mapB)), st);
  const warn = wide.querySelector(".vo-warn"), leveled = l => { warn.hidden = l !== 4 || busy; };
  wave = window.detailWave(l => { localStorage.setItem("volta wave", l); leveled(l); }, { id: "vo", levels: LEVELS });
  wave.set(Math.min(4, Math.max(1, +localStorage.getItem("volta wave") || 2)));
  leveled(wave.level);

  // -- running the program ----------------------------------------------------------------------
  // The best guess is one click, the others are in the menu beside it.
  const runB = make("button", { type: "button", className: "primary", hidden: true }), others = window.voltaMenu("Other files", [], { below: true, short: "More", change: v => { others.value = ""; start1(v); } });
  others.el.hidden = true;
  title.after(runB, others.el); others.el.classList.add("vo-others");
  const screen = make("pre", { className: "vo-out" }), state = make("span", {}), line = make("input", { type: "text", spellcheck: false, autocomplete: "off", placeholder: "Type here, then Enter" });
  line.setAttribute("aria-label", "Input for the program");
  const typeForm = make("form", { className: "vo-type", onsubmit: e => { e.preventDefault(); write(line.value + "\n"); send({ op: "type", text: line.value }); line.value = ""; } }, line, make("button", { type: "submit", textContent: "Enter" }));
  const runTitle = make("h2"), endB = make("button", { type: "button", textContent: "Stop", onclick: () => send({ op: "end" }) }), againB = make("button", { type: "button", textContent: "Run again", onclick: () => start1(ran) }),
    fixB = make("button", { type: "button", className: "primary", textContent: "Let Volta fix it", onclick: () => { if (busy) return; text.value = `${ran} stops with an error. Find the cause and repair it. This is the end of its output:\n\n${shown.trimEnd().slice(-1500)}`; box.requestSubmit(); } });
  const run = make("section", { className: "vo-run", hidden: true }, make("header", {}, runTitle, state, endB, againB, fixB, make("button", { type: "button", className: "ghost", textContent: "Close", onclick: () => { if (!endB.hidden) send({ op: "end" }); run.hidden = true; st.classList.remove("running"); draw(); follow(); } })), screen, typeForm);
  run.setAttribute("aria-label", "Running program");
  st.querySelector(".vo-map").append(run);
  let ran = "", shown = "", due = 0, rest = "";
  const start1 = name => send({ op: "start", name });
  runB.addEventListener("click", () => start1(runB.dataset.name));
  /** Plain text: colors and cursor moves of a terminal are dropped, "clear screen" clears. */
  function write(t) {
    t = rest + t;
    const cut = t.match(/\x1b(?:\[[0-9;?]*)?$/); // the piece ends inside a control code
    rest = cut ? cut[0] : "";
    if (cut) t = t.slice(0, cut.index);
    const wipe = Math.max(t.lastIndexOf("\x1b[2J"), t.lastIndexOf("\x1bc"), t.lastIndexOf("\x1b[3J"));
    if (wipe >= 0) { shown = ""; t = t.slice(wipe); }
    shown = (shown + t.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]|\x1bc|\x1b\][^\x07]*\x07/g, "").replace(/\r\n/g, "\n")).replace(/[^\n]*\r(?!$)/g, "").slice(-100000);
    if (!due) due = setTimeout(() => { due = 0; const low = screen.scrollHeight - screen.scrollTop - screen.clientHeight < 40; screen.textContent = shown; if (low) screen.scrollTop = screen.scrollHeight; }, 30);
  }

  // -- documents: Markdown files, shown beside the talk -----------------------------------------
  const isDoc = n => n.kind === "change" && /\.(md|markdown|mdx)$/i.test(n.title);
  const paper = make("div", { className: "vo-paper" }), page = make("article", { className: "md" }), raw = make("pre", { className: "vo-raw", hidden: true });
  paper.tabIndex = 0;
  paper.append(page, raw);
  const docMenu = window.voltaMenu("Documents", [], { below: true, change: v => openDoc(v) }), docsB = make("button", { type: "button", textContent: "Docs", hidden: true, title: "Read the Markdown files of this project", onclick: () => (doc.hidden ? openDoc(shownDoc || docs[0]?.name) : closeDoc()) });
  const rawB = make("button", { type: "button", textContent: "Source", onclick: () => { raw.hidden = !raw.hidden; page.hidden = !page.hidden; rawB.textContent = raw.hidden ? "Source" : "Preview"; } });
  const copyB = make("button", { type: "button", textContent: "Copy", onclick: async () => { try { await navigator.clipboard.writeText(raw.textContent); copyB.textContent = "Copied"; } catch { copyB.textContent = "Not possible"; } setTimeout(() => (copyB.textContent = "Copy"), 1500); } });
  const doc = make("section", { className: "vo-doc", hidden: true }, make("header", {}, docMenu.el, make("div", { className: "vo-docb" }, rawB, copyB, make("button", { type: "button", className: "ghost", textContent: "Close", onclick: () => closeDoc() }))), paper);
  doc.setAttribute("aria-label", "Document");
  st.querySelector(".vo-map").append(doc);
  others.el.after(docsB);
  let docs = [], shownDoc = "", asked = 0;
  const waved = new Set(); // closed by the user during this order: does not open by itself again
  const closeDoc = () => { waved.add(shownDoc); doc.hidden = true; draw(); follow(); };
  const inDocs = () => { docMenu.set(docs.map(d => ({ value: d.name, name: d.name })), shownDoc); docMenu.value = shownDoc; docsB.hidden = !docs.length; };
  const listDocs = async () => { try { docs = (await ask1(["--docs"])).find(e => e.event === "docs")?.items ?? []; } catch { docs = []; } inDocs(); };
  const problem = e => window.toast?.(String(e), true);
  /** quiet: refresh what is open, keep the place. */
  async function openDoc(name, quiet = false) {
    if (!name) return;
    const turn = ++asked;
    let e;
    try { e = (await ask1(["--read=" + name])).find(x => x.event === "doc"); } catch (err) { if (!quiet) problem(err); return; }
    if (!e || turn !== asked) return;
    const same = shownDoc === e.name && !doc.hidden, top = paper.scrollTop;
    shownDoc = e.name;
    page.replaceChildren(...window.markdown(e.text, { pictures: e.pictures, link: to => follow1(to, e.name) }));
    if (!page.firstChild) page.append(make("p", { className: "vo-blank", textContent: "This file is empty." }));
    raw.textContent = e.text;
    if (!docs.some(d => d.name === e.name)) docs = [{ name: e.name }, ...docs];
    st.classList.remove("nomap"); mapB.textContent = "Hide map";
    doc.hidden = false;
    paper.scrollTop = same ? top : 0;
    inDocs();
  }
  /** A link: a heading, another document, or the browser. */
  function follow1(to, from = "") {
    if (/^https?:/i.test(to)) return ask1(["--link=" + to]).catch(problem);
    const [file, spot] = to.split("#");
    const jump = () => { if (spot) [...page.querySelectorAll("[data-to]")].find(h => h.dataset.to === decodeURIComponent(spot).toLowerCase())?.scrollIntoView({ block: "start" }); };
    if (!file) return jump();
    if (!/\.(md|markdown|mdx)$/i.test(file)) return window.toast?.(`${file} is not a document. You find it in the project folder.`);
    const parts = file.startsWith("/") ? [] : from.split("/").slice(0, -1);
    for (const p of decodeURIComponent(file).split("/")) if (p === "..") parts.pop(); else if (p && p !== ".") parts.push(p);
    openDoc(parts.join("/")).then(jump);
  }
  const cardFor = new Map();
  /** A changed document gets a card in the talk. While Volta works, the document opens by itself. */
  function wrote(n) {
    if (n.state !== "ok" && n.state !== "back") return;
    if (n.state === "ok" && !cardFor.has(n.title)) {
      const c = make("button", { type: "button", className: "vo-doccard", onclick: () => openDoc(n.title) }, icon("look"), make("b", { textContent: n.title.split("/").at(-1) }), make("span", { textContent: "Document" }), make("em", { textContent: "Open" }));
      cardFor.set(n.title, c);
      add(c); steps = null;
    }
    setTimeout(() => { // an old conversation is played back at once, nothing opens for that
      if (!doc.hidden && shownDoc === n.title) openDoc(n.title, true);
      else if (busy && run.hidden && n.state === "ok" && !waved.has(n.title)) openDoc(n.title, true);
      if (!cardFor.wait) cardFor.wait = setTimeout(() => { cardFor.wait = 0; listDocs(); }, 300);
    }, 400);
  }

  const near = id => { // everything that led to a node, and everything that came from it
    const out = new Set([id]);
    const up = i => nodes.get(i)?.from.forEach(f => { if (!out.has(f)) { out.add(f); up(f); } });
    const down = i => nodes.forEach((n, k) => { if (n.from.includes(i) && !out.has(k)) { out.add(k); down(k); } });
    up(id); down(id);
    return out;
  };
  // The map flows from top to bottom: a cause always stands above what came of it, so no line runs back.
  // One block per order. Steps that led nowhere share one quiet card.
  function layout() {
    const led = new Set([...nodes.values()].flatMap(n => n.from));
    const blocks = [];
    for (const [id, n] of nodes) {
      if (n.kind === "ask") blocks.push({ id, rows: [[id]], aside: [], depth: new Map([[id, 0]]) });
      const b = blocks.at(-1);
      if (!b || n.kind === "ask") continue;
      if (n.kind === "look" && !led.has(id)) { b.aside.push(id); continue; }
      const d = 1 + Math.max(0, ...n.from.map(f => b.depth.get(f) ?? 0));
      b.depth.set(id, d);
    }
    const want = [];
    for (const b of blocks) {
      b.box ??= nodes.get(b.id).box ??= make("section", { className: "vo-block" });
      const ids = [...b.depth.keys()].slice(1);
      for (const i of [...ids].reverse()) { // each step right above the first thing it led to
        const next = ids.filter(k => nodes.get(k).from.includes(i)).map(k => b.depth.get(k));
        if (next.length) b.depth.set(i, Math.min(...next) - 1);
      }
      for (const i of ids) (b.rows[b.depth.get(i)] ??= []).push(i);
      const place = new Map([[b.id, 0]]);
      for (const row of b.rows.slice(1).filter(Boolean)) { // below their causes, so lines do not cross
        const mid = i => { const p = nodes.get(i).from.filter(f => place.has(f) && !detour(f, i)).map(f => place.get(f)); return p.length ? p.reduce((x, y) => x + y) / p.length : 0; };
        const at = new Map(row.map(i => [i, mid(i)]));
        row.sort((x, y) => at.get(x) - at.get(y)).forEach((i, k) => place.set(i, k - (row.length - 1) / 2));
      }
      const rows = b.rows.filter(Boolean).map(ids => make("div", { className: "vo-rank" }, ...ids.map(i => nodes.get(i).el)));
      if (b.aside.length) {
        const only = b.aside.length === 1, open = b.aside.includes(picked) || opened.has(b.id);
        const more = only ? nodes.get(b.aside[0]).el : make("button", { type: "button", className: "vo-more", textContent: open ? "Hide what led nowhere" : `Also looked at ${b.aside.length} other places`,
          onclick: () => { open ? opened.delete(b.id) : opened.add(b.id); if (open && b.aside.includes(picked)) pick(picked); else { layout(); draw(); } } });
        rows.push(make("div", { className: "vo-aside" }, more, ...(open && !only ? b.aside.map(i => nodes.get(i).el) : [])));
      }
      b.box.replaceChildren(...rows);
      want.push(b.box);
    }
    flow.replaceChildren(lines, ...want);
  }
  /** Is there a longer way from a to b? Then the direct line says nothing new. */
  const detour = (a, b) => { const up = (i, first) => nodes.get(i).from.some(f => nodes.has(f) && (f === a ? !first : up(f, false))); return up(b, true); };
  function draw() {
    const o = flow.getBoundingClientRect(), hot = picked ? near(picked) : null;
    const paths = [];
    for (const [id, n] of nodes) for (const f of n.from) {
      const from = nodes.get(f);
      if (!from?.el.isConnected || !n.el.isConnected || n.el.closest(".vo-aside") || detour(f, id)) continue;
      const a = from.el.getBoundingClientRect(), b = n.el.getBoundingClientRect(), p = document.createElementNS(NS, "path");
      const x1 = a.left + a.width / 2 - o.left, y1 = a.bottom - o.top, x2 = b.left + b.width / 2 - o.left, y2 = b.top - o.top, d = (y2 - y1) / 2;
      p.setAttribute("d", `M${x1} ${y1}C${x1} ${y1 + d} ${x2} ${y2 - d} ${x2} ${y2}`);
      p.setAttribute("class", hot?.has(id) && hot.has(f) ? "near" : "");
      paths.push(p);
    }
    lines.replaceChildren(...paths);
    flow.classList.toggle("pick", !!picked);
    for (const [id, n] of nodes) {
      n.el.className = `vo-n ${n.kind} ${n.state}${id === picked ? " on" : ""}${hot?.has(id) ? " near" : ""}`;
      n.el.setAttribute("aria-pressed", id === picked);
      if (n.row) n.row.className = `vo-step ${n.kind} ${n.state}${id === picked ? " on" : ""}`;
    }
  }
  function pick(id) {
    picked = id === picked ? null : id;
    const n = nodes.get(picked);
    info.hidden = !n;
    if (n) {
      const jump = (label, ids) => ids.length ? [make("div", { className: "vo-from" }, label, ...ids.map(i => make("button", { type: "button", className: "small", textContent: nodes.get(i).title, onclick: () => pick(i) })))] : [];
      const next = [...nodes].filter(([, m]) => m.from.includes(picked)).map(([i]) => i);
      info.replaceChildren(make("header", {}, icon(n.kind), make("h2", { textContent: n.title }),
        ...(isDoc(n) && n.state === "ok" ? [make("button", { type: "button", className: "small primary", textContent: "Read", onclick: () => openDoc(n.title) })] : []), ...(n.kind === "change" && n.state === "ok" ? [make("button", { type: "button", className: "small", textContent: "Undo this change", disabled: busy, onclick: () => send({ op: "undo", id }) })] : []),
        make("button", { type: "button", className: "small ghost", textContent: "Close", onclick: () => pick(picked) })),
        ...(n.sub ? [make("p", { textContent: n.sub })] : []), ...(n.diff || n.body ? [diff(n.diff || n.body)] : []),
        ...jump("Came from", n.from.filter(f => nodes.has(f))), ...jump("Led to", next));
    }
    layout(); draw();
    n?.el.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  const put = (id, n) => {
    const old = nodes.get(id);
    n = { from: [], sub: "", state: "ok", ...old, ...n };
    n.el ??= make("button", { type: "button", onclick: () => pick(id) });
    n.el.replaceChildren(icon(n.kind), make("b", {}, make("em", { textContent: said(n) }), n.title), ...(n.sub ? [make("small", { textContent: n.sub })] : []));
    nodes.set(id, n);
    layout();
    none.hidden = true; how.hidden = false;
    return n;
  };
  // The map follows the newest step, until the user scrolls up or looks at a card. Back at the end it follows again.
  const sea = st.querySelector(".vo-sea"), gentle = matchMedia("(prefers-reduced-motion: reduce)");
  let follows = true, newest = null, due2 = 0;
  const follow = id => {
    newest = id ?? newest;
    if (due2) return;
    due2 = requestAnimationFrame(() => {
      due2 = 0;
      const el = nodes.get(newest)?.el, last = flow.lastElementChild;
      if (!follows || picked || !el || !last) return;
      const at = (el.isConnected ? el : last).getBoundingClientRect(), o = sea.getBoundingClientRect();
      // the newest card in the middle; one in the folded "also looked at" has no place of its own, then the end
      const top = sea.scrollTop + (el.isConnected ? at.top + at.height / 2 - o.top - o.height / 2 : at.bottom - o.bottom + 20);
      sea.scrollTo({ top, behavior: gentle.matches ? "auto" : "smooth" });
    });
  };
  const leave = () => { follows = false; };
  sea.addEventListener("wheel", e => { if (e.deltaY < 0) leave(); }, { passive: true });
  sea.addEventListener("touchmove", leave, { passive: true });
  sea.addEventListener("pointerdown", e => { if (e.target === sea) leave(); }); // the scrollbar
  sea.addEventListener("keydown", e => { if (["ArrowUp", "PageUp", "Home"].includes(e.key)) leave(); });
  sea.addEventListener("scroll", () => { if (sea.scrollHeight - sea.scrollTop - sea.clientHeight < 30) follows = true; }, { passive: true });
  const down = () => log.scrollTo({ top: log.scrollHeight });
  const live = make("div", { className: "vo-live", hidden: true });
  live.setAttribute("role", "status");
  let wait = 0, began = Date.now();
  const status = t => { if (!t) clearInterval(wait); live.hidden = !t; live.replaceChildren(make("i", { className: "eu-ripple", innerHTML: '<svg viewBox="0 0 68 14"><path d="M0 9c5 0 6-6 11-6s7 6 12 6 6-6 11-6 7 6 12 6 6-6 11-6 7 6 11 6"/></svg>' }), t || ""); log.append(live); if (t) down(); };
  const add = e => { log.append(e, live); down(); return e; };
  // A long order: what the user could do meanwhile. Small things first, longer ones only when it really takes long.
  const PAUSE = [[60, ["Good moment to stretch your back.", "Look out of the window for a bit, your eyes will like it.", "A glass of water, maybe?"]],
    [180, ["Enough time to make a cup of tea.", "If you have a cat, now is a good time to play with it.", "You could water the plants.", "Put on a song you like."]],
    [480, ["This one is long. A short walk would fit in.", "The dishes, perhaps? Volta keeps going.", "Call someone you have not talked to in a while."]]];
  let since = 0, tips = 0, told2 = 0, last2 = "";
  const suggest = () => {
    if (log.querySelector(".vo-ask")) { tip.hidden = true; told2 = 0; return; } // it waits for the user, not the other way round
    const s = (Date.now() - since) / 1000, list = PAUSE.filter(([from]) => s >= from).at(-1)?.[1];
    if (!list || (told2 && Date.now() - told2 < 120000)) return;
    const rest = list.filter(t => t !== last2);
    last2 = rest[Math.floor(Math.random() * rest.length)];
    told2 = Date.now();
    tip.textContent = last2;
    tip.hidden = false;
  };
  /** During an order the button stops Volta. With text in the field it sends that text into the order. */
  const face = () => {
    const sends = !busy || (notes && !!text.value.trim());
    go.textContent = sends ? "Send" : "Stop";
    go.className = sends ? "primary" : "";
    text.placeholder = busy && notes ? "Add something while Volta works" : ask;
  };
  const waiting = new Map(); // messages that Volta has not read yet
  const setBusy = b => {
    clearInterval(tips); tip.hidden = true; told2 = 0;
    if (b) { since = Date.now(); tips = setInterval(() => tip.isConnected ? suggest() : clearInterval(tips), 3000); } busy = b; face();
    if (!wave) return;
    wave.busy(b);
    clearTimeout(soon); // an old conversation is played back at once, the wave must not open for that
    if (b && wide.hidden) soon = setTimeout(() => { mine = true; pop(true); }, 300); else if (!b && mine) { mine = false; pop(false); }
    if (!b) wave.set(wave.level);
    leveled(wave.level);
  };
  const count = n => Math.round(n).toLocaleString("en-US");
  const flowing = (name, facts) => { wide.querySelector("#vo-name").textContent = name; wide.querySelector("#vo-sub").textContent = facts.filter(Boolean).join(" · "); };

  const on = {
    starts(e) {
      const best = e.items[0];
      runB.hidden = !best;
      if (best) { runB.dataset.name = best.name; runB.textContent = best.kind === "page" ? "Open page" : "Run"; runB.title = best.name; }
      others.el.hidden = e.items.length < 2;
      others.set(e.items.map(i => ({ value: i.name, name: i.name, note: i.kind === "page" ? "Opens in your browser" : i.kind === "window" ? "Opens its own window" : i.kind === "serves" ? "A web server, Volta cannot start it yet" : "Runs here" })));
      others.value = "";
    },
    began(e) {
      ran = e.name; shown = rest = ""; write("");
      st.classList.remove("nomap"); mapB.textContent = "Hide map"; st.classList.add("running");
      runTitle.textContent = e.name; state.textContent = e.window ? "Running in its own window" : "Running"; state.className = "";
      run.title = e.boxed ? "Runs without network and can only write to this project." : "Runs with your own rights, this PC has no sandbox.";
      doc.hidden = true;
      run.hidden = typeForm.hidden = endB.hidden = false; againB.hidden = fixB.hidden = true;
      line.value = ""; line.focus();
    },
    out(e) { write(e.text); },
    ended(e) {
      endB.hidden = typeForm.hidden = true; againB.hidden = false;
      state.textContent = e.code === null ? "Stopped" : e.code ? `Error ${e.code}` : "Finished"; state.className = e.code ? "bad" : "";
      fixB.hidden = !e.code;
    },
    note(e) {
      waiting.get(e.id)?.remove();
      waiting.delete(e.id);
      if (e.state === "left") { text.value = [e.text, text.value].filter(t => t.trim()).join("\n"); text.dispatchEvent(new Event("input")); return; }
      const wait = e.state === "wait", m = add(make("div", { className: "vo-me" + (wait ? " wait" : ""), textContent: e.text }));
      if (wait) { m.append(make("small", { textContent: "Volta reads this after the current step" })); waiting.set(e.id, m); } else words = steps = null;
      down();
    },
    ideas(e) { next = e.items; },
    task(e) { starters?.remove(); next = []; put(e.id, { kind: "ask", title: e.text }); add(make("div", { className: "vo-me", textContent: e.text })); steps = words = null; setBusy(true); draw(); follows = true; follow(e.id); cardFor.clear(); waved.clear(); },
    status(e) {
      clearInterval(wait);
      if (e.phase !== "load") { flowing("Reading", ["Your project and the talk so far"]); return status("Reading"); }
      flowing(e.again ? "Starting again" : "Loading the model", []);
      if (!e.again) began = Date.now();
      const tell = () => { const t = Math.round((Date.now() - began) / 1000); status(e.again ? `Loading got stuck. Making room in the memory and starting again, ${t} s` : `Loading the model, ${t} s` + (e.last ? ` (last time ${e.last} s)` : "")); };
      tell();
      wait = setInterval(() => live.isConnected ? tell() : clearInterval(wait), 1000);
    },
    pace(e) {
      const what = e.phase === "think" ? "Thinking" : "Writing";
      flowing(what, [e.rate ? `${e.rate.toFixed(1)} tok/s` : "", `${count(e.tokens)} tokens`]);
      if (e.phase !== "think" && words) return;
      status(e.seconds > 2 ? `${what}, ${e.seconds} s` + (e.phase === "think" && e.seconds > 45 ? ". That is long for one step, it may be overthinking." : "") : what);
      if (e.phase === "think" && e.seconds > 8) live.append(make("button", { type: "button", className: "small", textContent: "Answer now", title: "Ends the thinking for this order", onclick: () => { status("Answering"); send({ op: "hurry" }); } }));
    },
    spent(e) { status(); add(make("p", { className: "vo-spent", textContent: (e.rate ? `${e.rate.toFixed(1)} tok/s · ` : "") + `${count(e.tokens)} tokens` })); words = steps = null; },
    say(e) { status(); if (!words) { words = add(make("div", { className: "vo-say md" })); steps = null; } words.replaceChildren(...window.markdown(e.text, { lines: true, link: follow1 })); down(); },
    step(e) {
      words = null; status();
      const before = nodes.get(e.id)?.state, n = put(e.id, e);
      if (!n.row) { steps ??= add(make("div", { className: "vo-steps" })); n.row = make("button", { type: "button", onclick: () => pick(e.id) }); steps.append(n.row); }
      n.row.replaceChildren(icon(n.kind), make("b", { textContent: `${said(n)} ${n.title}` }), make("span", { textContent: n.sub }));
      draw(); down(); follow(e.id);
      if (isDoc(n) && n.state !== before) wrote(n);
    },
    ask(e) {
      words = steps = null; status();
      const answer = v => { card.remove(); send({ op: "answer", id: e.id, value: v }); };
      const card = make("div", { className: "vo-ask" }, make("p", { textContent: e.text }), ...(e.diff ? [diff(e.diff)] : []),
        make("div", {}, make("button", { type: "button", className: "primary", textContent: "Allow", onclick: () => answer("yes") }),
          make("button", { type: "button", textContent: "Allow for this session", onclick: () => answer("always") }),
          make("button", { type: "button", className: "ghost", textContent: "No", onclick: () => answer("no") })));
      add(card);
    },
    error(e) { status(); add(make("div", { className: "vo-say vo-err", textContent: e.message })); words = steps = null; },
    idle() {
      status(); setBusy(false); words = steps = null; draw();
      if (!next.length) return;
      starters?.remove();
      starters = add(make("div", { className: "eu-chips vo-next" }, ...next.map(h => make("button", { type: "button", textContent: h, title: "Send this to Volta", onclick: () => { const own = text.value; text.value = h; box.requestSubmit(); if (own.trim() && own !== h) text.value = own; } }))));
      starters.setAttribute("aria-label", "Ideas for your next message");
      next = []; down();
    },
  };
  box.addEventListener("submit", e => {
    e.preventDefault();
    const t = text.value.trim();
    if (busy && !(notes && t)) return send({ op: "stop" });
    if (busy) { text.value = ""; text.style.height = ""; face(); return send({ op: "note", text: t }); }
    if (!t) return text.focus();
    if (start && !start(t)) return;
    text.value = ""; text.style.height = "";
    send({ op: "task", text: t, model: model.value, mode: mode.value, think: LEVELS[wave.level].v });
  });
  text.addEventListener("input", () => { text.style.height = "auto"; text.style.height = text.scrollHeight + "px"; face(); });
  text.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!busy || (notes && text.value.trim())) box.requestSubmit(); } });
  mapB.addEventListener("click", () => { mapB.textContent = st.classList.toggle("nomap") ? "Show map" : "Hide map"; draw(); follow(); });
  new ResizeObserver(draw).observe(flow);
  let atEnd = true; // the wave opens below the talk: its last line stays visible, unless the user reads further up
  log.addEventListener("scroll", () => { atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 40; }, { passive: true });
  new ResizeObserver(() => { if (atEnd) down(); }).observe(log);
  listDocs();
  if (hints.length) starters = add(make("div", { className: "eu-chips" }, ...hints.map(h => make("button", { type: "button", textContent: h, onclick: () => { text.value = h; box.requestSubmit(); } }))));
  return { on: e => on[e.event]?.(e), pick, setModels: (list, best) => { model.set(list, best); thinkable(); }, focus: () => text.focus(), get busy() { return busy; } };
};
