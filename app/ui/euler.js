// Euler page: talks to `bench euler` (one running process) and shows the object it builds.
"use strict";

window.euler = (() => {
  const { invoke } = window.__TAURI__.core, { listen } = window.__TAURI__.event;
  const el = id => document.getElementById("eu-" + id);
  const IDEAS = ["Build a red racing car", "Build a small robot with one eye", "Build a wizard hat", "Build a snowy pine tree"];
  const START = { auto: "Auto start", free: "Invent from scratch" };
  const PHASE = { load: "Loading the model", think: "Planning the parts", build: "Putting it together", repair: "Fixing what did not fit" };
  let running = false, working = false, info = null, object = null, names = [], bubble = null, view = null, starting = null;

  // -- Conversation -------------------------------------------------------------------------
  const add = (tag, cls, text) => {
    const n = Object.assign(document.createElement(tag), { className: cls, textContent: text ?? "" });
    el("chat").append(n);
    el("chat").scrollTop = 1e6;
    return n;
  };
  const say = (text, cls = "") => add("p", cls, text);

  function welcome() {
    el("chat").replaceChildren();
    say("Describe an object in one sentence. Euler builds it as a 3D model for your game, and you can change it by telling it what is wrong.");
    const chips = (cls, list) => {
      const box = add("div", cls);
      for (const [text, run] of list) box.append(Object.assign(document.createElement("button"), { type: "button", textContent: text, onclick: run }));
    };
    chips("eu-ideas", IDEAS.map(t => [t, () => { el("text").value = t; el("text").focus(); }]));
    if (info?.objects.length) {
      say("Your objects", "muted small");
      chips("eu-recent", info.objects.slice(0, 12).map(o => [o.title, () => send({ op: "open", id: o.id })]));
    }
  }

  function work(phase, extra = "") {
    if (!bubble) {
      bubble = add("div", "eu-work");
      bubble.innerHTML = `<span class="eu-wave" aria-hidden="true"><svg viewBox="0 0 68 14"><path d="M-8.500 7c4.250 0 4.250-5 8.500-5s4.250 10 8.500 10S12.750 2 17 2s4.250 10 8.500 10S29.750 2 34 2s4.250 10 8.500 10S46.750 2 51 2s4.250 10 8.500 10S63.750 2 68 2"/></svg></span><span></span>`;
    }
    bubble.lastChild.textContent = PHASE[phase] + (extra ? " · " + extra : " …");
  }
  function idle() {
    bubble?.remove();
    bubble = null;
    if (names.length) {
      const d = add("details", "");
      const s = document.createElement("summary"), p = document.createElement("p");
      s.textContent = `${names.length} ${names.length === 1 ? "step" : "steps"}`;
      p.textContent = names.join(", ");
      d.append(s, p);
    }
    names = [];
  }

  function controls() {
    el("send").textContent = working ? "Stop" : object ? "Change" : "Build";
    el("send").className = working ? "danger" : "primary";
    el("text").placeholder = object ? "What should be different? For example: make the roof blue" : "Build a …";
    el("start").hidden = !!object;
    el("new").hidden = !object || working;
    el("undo").disabled = working || !object || object.version < 2;
    el("save").disabled = working || !object;
    el("bar").hidden = !object;
    el("empty").hidden = !!object;
  }

  // -- Process ------------------------------------------------------------------------------
  async function send(message) {
    if (message.op !== "hello") { working = message.op; controls(); }
    try {
      if (!running) {
        running = true;
        await invoke("bench_start", { job: "euler", args: ["euler"], talk: true });
      }
      await invoke("bench_send", { job: "euler", message });
    } catch (e) {
      working = false;
      running = false;
      say(String(e), "err");
      controls();
    }
  }

  const on = {
    hello(e) {
      const first = !info;
      info = e;
      const keep = el("model").value, start = el("start");
      el("model").replaceChildren(...e.models.map(m => new Option(m.fits ? m.name : `${m.name} (needs ${Math.ceil(m.need_mb / 1024)} GB free)`, m.name)));
      const pick = e.models.some(m => m.name === keep) ? keep : e.best || e.models.find(m => m.fits)?.name;
      if (pick) el("model").value = pick;
      const was = start.value || "auto";
      start.replaceChildren(...Object.entries(START).map(([v, t]) => new Option(t, v)),
        Object.assign(document.createElement("optgroup"), { label: "Start from" }));
      start.lastChild.append(...e.starts.map(n => new Option(n[0].toUpperCase() + n.slice(1), n)));
      start.value = was;
      if (first) { // later the chat may hold an answer that must stay readable
        welcome();
        if (!e.blender) say("Euler builds with Blender, and Blender is not installed on this PC. It is free at blender.org.", "err");
        if (!e.engine) say("The AI engine is missing. Install it on the My PC page.", "err");
        if (!e.models.length) say("There is no model on this PC yet. Get one on the Models page.", "err");
      }
    },
    status(e) { work(e.phase, e.phase === "load" ? e.model : ""); },
    start(e) { if (e.template && !e.chosen) names.push(`started from: ${e.template}`); },
    part(e) {
      const name = e.name.replace(/_/g, " ");
      names.push(name);
      work("think", name);
    },
    object(e) {
      const changed = object?.id === e.id;
      idle();
      if (!changed && working === "open") { el("chat").replaceChildren(); e.wishes.forEach(w => say(w, "me")); }
      object = e;
      el("title").textContent = e.title;
      el("facts").textContent = `${e.parts.length} parts · ${e.triangles.toLocaleString("en")} triangles · version ${e.version}`;
      view ??= viewer(el("gl"));
      view.show(e.parts, changed);
      if (working === "undo") say("Back to the version before.");
      else if (changed) say("Changed. What next?");
      else if (e.start) say(`Here it is. I started from a finished ${e.start} and adapted it. If that is the wrong idea, choose “Invent from scratch”.`);
      else say("Here it is. Drag to look around, or tell me what to change.");
    },
    saved(e) { say(`Saved as ${e.file} in ${e.folder}.`); },
    stopped() { idle(); say("Stopped."); },
    error(e) { idle(); say(e.message, "err"); },
    done(e) {
      if (e.op === "hello") return;
      working = false;
      controls();
      send({ op: "hello" }); // free memory and saved objects have changed
    },
  };
  listen("bench://line", ({ payload }) => { if (payload.job === "euler" && payload.json) on[payload.json.event]?.(payload.json); });
  listen("bench://exit", ({ payload }) => {
    if (payload.job !== "euler") return;
    running = false;
    if (working) { idle(); say("Euler stopped unexpectedly. Your saved objects are still there.", "err"); }
    working = false;
    controls();
    starting?.();
  });

  el("box").addEventListener("submit", e => {
    e.preventDefault();
    if (working) return invoke("bench_send", { job: "euler", message: { op: "stop" } }).catch(() => {});
    const text = el("text").value.trim(), model = el("model").value;
    if (!text) return el("text").focus();
    const other = Object.entries(window.eulerBlockers?.() ?? {})[0];
    if (other) return say(`Wait until this is done: ${other[1]}. Only one model runs at a time.`, "err");
    if (!object) el("chat").replaceChildren();
    say(text, "me");
    el("text").value = "";
    send(object ? { op: "change", text, model } : { op: "make", text, model, start: el("start").value });
    work("think");
  });
  el("text").addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!working) el("box").requestSubmit(); }
  });
  el("undo").addEventListener("click", () => send({ op: "undo" }));
  el("save").addEventListener("click", () => send({ op: "save" }));
  el("new").addEventListener("click", () => { object = null; view?.show([], false); controls(); welcome(); el("text").focus(); });

  // -- 3D view ------------------------------------------------------------------------------
  function viewer(canvas) {
    const g = canvas.getContext("webgl", { antialias: true, alpha: true });
    if (!g) { say("This PC cannot show 3D in the app. Save GLB still works.", "err"); return { show() {} }; }
    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    const shader = (type, src) => { const s = g.createShader(type); g.shaderSource(s, src); g.compileShader(s); return s; };
    const prog = g.createProgram();
    g.attachShader(prog, shader(g.VERTEX_SHADER, `attribute vec3 p, n; uniform mat4 m; uniform vec3 c; uniform float k; varying vec3 N, W;
      void main() { vec3 w = (p - c) * k + c; N = n; W = w; gl_Position = m * vec4(w, 1.); }`));
    g.attachShader(prog, shader(g.FRAGMENT_SHADER, `precision highp float; varying vec3 N, W; uniform vec3 col, eye, foot; uniform float sh;
      void main() {
        if (sh > 0.) { gl_FragColor = vec4(.03, .08, .15, smoothstep(1., .2, length((W.xy - foot.xy) / foot.z)) * sh); return; }
        vec3 n = normalize(N), l = normalize(vec3(.45, -.75, 1.)), v = normalize(eye - W);
        float d = max(dot(n, l), 0.), r = pow(1. - max(dot(n, v), 0.), 3.);
        gl_FragColor = vec4(col * (mix(vec3(.38, .43, .5), vec3(.62, .66, .7), n.z * .5 + .5) + vec3(.7, .67, .61) * d) + r * .06, 1.);
      }`));
    g.linkProgram(prog);
    g.useProgram(prog);
    const U = Object.fromEntries(["m", "c", "k", "col", "eye", "foot", "sh"].map(u => [u, g.getUniformLocation(prog, u)]));
    const ap = g.getAttribLocation(prog, "p"), an = g.getAttribLocation(prog, "n");
    g.enableVertexAttribArray(ap);
    g.enableVertexAttribArray(an);
    g.enable(g.DEPTH_TEST);
    g.blendFunc(g.SRC_ALPHA, g.ONE_MINUS_SRC_ALPHA);
    const upload = (vert, tri) => {
      const v = g.createBuffer(), t = g.createBuffer();
      g.bindBuffer(g.ARRAY_BUFFER, v);
      g.bufferData(g.ARRAY_BUFFER, new Float32Array(vert), g.STATIC_DRAW);
      g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, t);
      g.bufferData(g.ELEMENT_ARRAY_BUFFER, new Uint16Array(tri), g.STATIC_DRAW);
      return { v, t, n: tri.length };
    };
    let floor = null, parts = [], mid = [0, 0, 0], size = 1, yaw = .7, pitch = .38, zoom = 1, since = 0, drag = null, frame = 0;

    const draw = now => {
      frame = 0;
      const r = Math.min(devicePixelRatio || 1, 2), w = canvas.clientWidth * r | 0, h = canvas.clientHeight * r | 0;
      if (!w || !h) return;
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      g.viewport(0, 0, w, h);
      g.clearColor(0, 0, 0, 0);
      g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
      if (!parts.length) return;
      const asp = w / h, f = 2.6, D = size * 3.1 / Math.min(asp, 1) / zoom, cp = Math.cos(pitch), sp = Math.sin(pitch);
      const F = [cp * Math.sin(yaw), -cp * Math.cos(yaw), sp], R = [Math.cos(yaw), Math.sin(yaw), 0]; // F points to the eye
      const Up = [F[1] * R[2] - F[2] * R[1], F[2] * R[0] - F[0] * R[2], F[0] * R[1] - F[1] * R[0]];
      const E = F.map((v, i) => v * D + mid[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
      const near = D * .05, far = D * 4, A = (far + near) / (near - far), B = 2 * far * near / (near - far), fx = f / Math.max(asp, .01);
      const tx = -dot(R, E), ty = -dot(Up, E), tz = -dot(F, E);
      g.uniformMatrix4fv(U.m, false, [fx * R[0], f * Up[0], A * F[0], -F[0], fx * R[1], f * Up[1], A * F[1], -F[1],
        fx * R[2], f * Up[2], A * F[2], -F[2], fx * tx, f * ty, A * tz + B, -tz]);
      g.uniform3fv(U.eye, E);
      const put = (q, c, k) => {
        g.bindBuffer(g.ARRAY_BUFFER, q.v);
        g.vertexAttribPointer(ap, 3, g.FLOAT, false, 24, 0);
        g.vertexAttribPointer(an, 3, g.FLOAT, false, 24, 12);
        g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, q.t);
        g.uniform3fv(U.c, c);
        g.uniform1f(U.k, k);
        g.drawElements(g.TRIANGLES, q.n, g.UNSIGNED_SHORT, 0);
      };
      let more = false;
      g.uniform1f(U.sh, 0);
      for (const p of parts) {
        const t = calm.matches || p.delay == null ? 1 : Math.min(1, Math.max(0, (now - since - p.delay) / 420));
        if (t < 1) more = true;
        if (t <= 0) continue;
        g.uniform3fv(U.col, p.col);
        put(p.buf, p.mid, 1 - (1 - t) ** 3 + Math.sin(t * Math.PI) * .12);
      }
      g.enable(g.BLEND);
      g.depthMask(false);
      g.uniform1f(U.sh, .3);
      g.uniform3f(U.foot, mid[0], mid[1], size * 1.15);
      put(floor, [0, 0, 0], 1);
      g.depthMask(true);
      g.disable(g.BLEND);
      if (more) ask();
    };
    const ask = () => { frame ||= requestAnimationFrame(draw); };
    canvas.onpointerdown = e => { drag = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); };
    canvas.onpointerup = canvas.onpointercancel = () => (drag = null);
    canvas.onpointermove = e => {
      if (!drag) return;
      yaw -= (e.clientX - drag[0]) * .009;
      pitch = Math.min(1.5, Math.max(-.3, pitch + (e.clientY - drag[1]) * .007));
      drag = [e.clientX, e.clientY];
      ask();
    };
    canvas.onwheel = e => { e.preventDefault(); zoom = Math.min(5, Math.max(.5, zoom * Math.exp(-e.deltaY * .0012))); ask(); };
    new ResizeObserver(ask).observe(canvas);

    return {
      /** keep: the same object after a change, so the camera stays and only new or changed parts move in. */
      show(list, keep) {
        const old = keep ? new Set(parts.map(p => p.key)) : new Set();
        for (const p of parts) { g.deleteBuffer(p.buf.v); g.deleteBuffer(p.buf.t); }
        const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
        let step = 0;
        parts = list.map(p => {
          const a = [1e9, 1e9, 1e9], b = [-1e9, -1e9, -1e9];
          for (let i = 0; i < p.vert.length; i += 6) for (let k = 0; k < 3; k++) {
            a[k] = Math.min(a[k], p.vert[i + k]);
            b[k] = Math.max(b[k], p.vert[i + k]);
          }
          for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], a[k]); hi[k] = Math.max(hi[k], b[k]); }
          const key = p.color + p.vert.join();
          return { key, buf: upload(p.vert, p.tri), mid: a.map((v, k) => (v + b[k]) / 2), delay: old.has(key) ? null : 90 * step++,
            col: [1, 3, 5].map(i => parseInt(p.color.slice(i, i + 2), 16) / 255) };
        });
        if (list.length) {
          mid = lo.map((v, k) => (v + hi[k]) / 2);
          size = Math.max(.01, Math.hypot(...hi.map((v, k) => v - lo[k])) / 2);
          if (floor) { g.deleteBuffer(floor.v); g.deleteBuffer(floor.t); }
          const s = size * 1.2, corner = (x, y) => [mid[0] + x * s, mid[1] + y * s, 0, 0, 0, 1];
          floor = upload([...corner(-1, -1), ...corner(1, -1), ...corner(1, 1), ...corner(-1, 1)], [0, 1, 2, 0, 2, 3]);
        }
        if (!keep) { yaw = .7; pitch = .38; zoom = 1; }
        since = performance.now();
        ask();
      },
    };
  }

  return {
    enter() {
      controls();
      if (!info) say("Looking for models …", "muted");
      if (!working) send({ op: "hello" });
      if (!object) el("text").focus();
    },
    /** Before a measurement: end Euler so that its model leaves the memory. False while it builds. */
    async release() {
      if (working) return false;
      if (!running) return true;
      const gone = new Promise(done => (starting = done));
      await invoke("bench_cancel", { job: "euler" });
      await gone;
      starting = null;
      return true;
    },
  };
})();
