// Volta workspace. It only draws events; where they come from (the core, or the recorded demo) does not matter.
//   task {id, text} · say {text} · step {id, kind: look | change | check, title, sub, state: run | ok | bad | back, from: [ids], body, diff}
//   ask {id, text, diff} · idle {}
"use strict";
/** A button that opens a small list above or below it. The system's own drop-downs look foreign and cut the text off.
    items: [{value, name, short: text on the button, note, off}] */
window.voltaMenu = (label, items, { below = false, change } = {}) => {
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
    face.textContent = now ? now.short ?? now.name : label;
    list.replaceChildren(...items.map(i => {
      const b = make("button", { type: "button", className: "vo-item" + (i.value === value ? " on" : "") + (i.off ? " off" : ""), onclick: () => { const was = value; value = i.value; paint(); open(false); face.focus(); if (was !== value) change?.(value); } },
        make("b", { textContent: i.name }), ...(i.note ? [make("small", { textContent: i.note })] : []));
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
  return { el, get value() { return value; }, set value(v) { value = v; paint(); },
    set(next, best) { items = next; if (!items.some(i => i.value === value)) value = best ?? items[0]?.value ?? ""; paint(); } };
};
window.voltaView = (root, { send, project = "", models = [], hints = [], actions = [], start, ask = "What should change?" }) => {
  const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const ICON = { link: "M8 1.500a1.700 1.700 0 1 1 0 3.400a1.700 1.700 0 0 1 0-3.400zM8 11.100a1.700 1.700 0 1 1 0 3.400a1.700 1.700 0 0 1 0-3.400zM8 5v6", ask: "M2.500 3.500h11v7.500H7L4 13.500V11H2.500z", look: "M4 2h5l3 3v9H4zM9 2v3h3", change: "M3 13l.6-2.700L10.800 3a1.400 1.400 0 0 1 2.200 2.200L5.700 12.400z", check: "M2.500 3.500h11v9h-11zM5 6.500l2 1.700-2 1.700M8.500 10H11" };
  const NS = "http://www.w3.org/2000/svg";
  const icon = kind => { const s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path"); s.setAttribute("viewBox", "0 0 16 16"); s.setAttribute("class", "vo-ic"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", ICON[kind]); s.append(p); return s; };
  const diff = text => make("pre", { className: "vo-diff" }, ...text.split("\n").map(l => make("i", { className: l[0] === "+" ? "add" : l[0] === "-" ? "del" : "", textContent: l || " " })));
  const SAID = { ask: "You asked", look: "Read", change: "Changed", check: "Ran" };
  // The little Markdown that models write in answers: code blocks, `code`, **bold**. Everything else stays text.
  const rich = t => t.split(/```\w*\n?/).flatMap((block, i) => i % 2 ? [make("pre", { textContent: block.trimEnd() })]
    : block.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).filter(Boolean).map(x => x.startsWith("**") && x.length > 4 ? make("b", { textContent: x.slice(2, -2) }) : x[0] === "`" && x.length > 2 ? make("code", { textContent: x.slice(1, -1) }) : x));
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
  let picked = null, busy = false, steps = null, words = null, starters = null;
  const opened = new Set();

  const title = make("h1", { textContent: project });
  const mapB = make("button", { type: "button", textContent: "Hide map" });
  const log = make("div", { className: "vo-log" });
  log.setAttribute("role", "log");
  const text = make("textarea", { rows: 1, maxLength: 4000, placeholder: ask });
  text.setAttribute("aria-label", "Message to Volta");
  const model = window.voltaMenu("Model", models.map(m => ({ value: m, name: m })));
  const mode = window.voltaMenu("What Volta may do", [{ value: "ask", name: "Asks first", note: "Shows you every change and command. You say yes or no." },
    { value: "edit", name: "Edits freely", note: "Changes files right away. You can undo each change. It still asks before it runs commands." }]);
  const go = make("button", { type: "submit", className: "primary", textContent: "Send" });
  const box = make("form", { className: "eu-box" }, text, make("div", { className: "eu-row" }, model.el, mode.el, go));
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
  const st = make("div", { className: "vo-st" },
    make("div", { className: "vo-talk" }, log, make("div", { className: "vo-foot" }, box)),
    make("div", { className: "vo-map" }, how, make("div", { className: "vo-sea" }, none, flow), story, info));
  root.replaceChildren(make("header", { className: "eu-top" }, title, make("div", { className: "actions" }, ...actions, mapB)), st);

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
        ...(n.kind === "change" && n.state === "ok" ? [make("button", { type: "button", className: "small", textContent: "Undo this change", disabled: busy, onclick: () => send({ op: "undo", id }) })] : []),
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
  const down = () => log.scrollTo({ top: log.scrollHeight });
  const live = make("div", { className: "vo-live", hidden: true });
  live.setAttribute("role", "status");
  let wait = 0, began = Date.now();
  const status = t => { if (!t) clearInterval(wait); live.hidden = !t; live.replaceChildren(make("i", { className: "eu-ripple", innerHTML: '<svg viewBox="0 0 68 14"><path d="M0 9c5 0 6-6 11-6s7 6 12 6 6-6 11-6 7 6 12 6 6-6 11-6 7 6 11 6"/></svg>' }), t || ""); log.append(live); if (t) down(); };
  const add = e => { log.append(e, live); down(); return e; };
  const setBusy = b => { busy = b; go.textContent = b ? "Stop" : "Send"; go.className = b ? "" : "primary"; };

  const on = {
    task(e) { starters?.remove(); put(e.id, { kind: "ask", title: e.text }); add(make("div", { className: "vo-me", textContent: e.text })); steps = words = null; setBusy(true); draw(); },
    status(e) {
      clearInterval(wait);
      if (e.phase !== "load") return status("Thinking");
      if (!e.again) began = Date.now();
      const tell = () => { const t = Math.round((Date.now() - began) / 1000); status(e.again ? `Loading got stuck. Making room in the memory and starting again, ${t} s` : `Loading the model, ${t} s` + (e.last ? ` (last time ${e.last} s)` : "")); };
      tell();
      wait = setInterval(() => live.isConnected ? tell() : clearInterval(wait), 1000);
    },
    say(e) { status(); if (!words) { words = add(make("div", { className: "vo-say" })); steps = null; } words.replaceChildren(...rich(e.text)); down(); },
    step(e) {
      words = null; status();
      const n = put(e.id, e);
      if (!n.row) { steps ??= add(make("div", { className: "vo-steps" })); n.row = make("button", { type: "button", onclick: () => pick(e.id) }); steps.append(n.row); }
      n.row.replaceChildren(icon(n.kind), make("b", { textContent: `${said(n)} ${n.title}` }), make("span", { textContent: n.sub }));
      draw(); down();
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
    idle() { status(); setBusy(false); words = steps = null; draw(); },
  };
  box.addEventListener("submit", e => {
    e.preventDefault();
    if (busy) return send({ op: "stop" });
    const t = text.value.trim();
    if (!t) return text.focus();
    if (start && !start(t)) return;
    text.value = ""; text.style.height = "";
    send({ op: "task", text: t, model: model.value, mode: mode.value });
  });
  text.addEventListener("input", () => { text.style.height = "auto"; text.style.height = text.scrollHeight + "px"; });
  text.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!busy) box.requestSubmit(); } });
  mapB.addEventListener("click", () => { mapB.textContent = st.classList.toggle("nomap") ? "Show map" : "Hide map"; draw(); });
  new ResizeObserver(draw).observe(flow);
  if (hints.length) starters = add(make("div", { className: "eu-chips" }, ...hints.map(h => make("button", { type: "button", textContent: h, onclick: () => { text.value = h; box.requestSubmit(); } }))));
  return { on: e => on[e.event]?.(e), pick, setModels: (list, best) => model.set(list, best), focus: () => text.focus(), get busy() { return busy; } };
};
