// Drawings of the app: the sea (water level = memory in use), the voyage of the sun over Mt Fuji (share of finished tasks) and the scaffold Euler shows while it plans.
"use strict";
(() => {
  const TAU = Math.PI * 2, calm = matchMedia("(prefers-reduced-motion: reduce)"), night = matchMedia("(prefers-color-scheme: dark)");
  const fit = cv => {
    const r = Math.min(devicePixelRatio || 1, 2), w = cv.clientWidth, h = cv.clientHeight, x = cv.getContext("2d");
    if (cv.width !== (w * r | 0) || cv.height !== (h * r | 0)) { cv.width = w * r; cv.height = h * r; }
    x.setTransform(r, 0, 0, r, 0, 0);
    x.clearRect(0, 0, w, h);
    return [x, w, h];
  };

  const fuji = (x, w, h, d, mx, mw, my, tone = d ? "#2c5169" : "#8ba9b9") => {
    const mountain = fill => { x.beginPath(); for (let i = -40; i <= 40; i++) { const u = i / 40; x.lineTo(mx + u * mw, Math.min(h, my + (h * .8 - my) * Math.abs(u) ** 1.35 * (1 - .14 * (1 - Math.abs(u))))); } x.closePath(); x.fillStyle = fill; x.fill(); };
    mountain(tone);
    x.save(); x.beginPath(); x.moveTo(0, 0); x.lineTo(w, 0); x.lineTo(w, my + h * .1);
    for (let i = 12; i >= 0; i--) x.lineTo(mx - mw * .5 + i / 12 * mw, my + h * (i % 2 ? .07 : .15));
    x.lineTo(0, my + h * .1); x.closePath(); x.clip(); mountain(d ? "#dbe8ee" : "#fbfaf4"); x.restore();
  };
  // sharp crests: points run in circles
  const water = (x, w, h, d, level, clock) => [["#8fb4c8", "#4b7f9d", 11, 118, .5, 9], ["#3f7ba1", "#2b678d", 15, 150, .8, 2], ["#24618c", "#1a527a", 14, 128, .95, -22], ["#174f7b", "#124468", 12, 168, .7, -50], ["#0f3f66", "#0c3454", 9, 210, .5, -84]].forEach(([light, dark, amp, len, speed, lift], k) => {
    const P = [], K = TAU / len;
    for (let u = -len; u <= w + len; u += 4) {
      const f = u * K - clock * speed + k * 2.1, g = .7 + .3 * Math.sin(u * K * .37 + clock * .6 + k);
      P.push([u - Math.sin(f) * Math.min(.9 / K, amp * 1.25), level - lift - Math.cos(f) * amp * g, Math.cos(f)]);
    }
    x.beginPath(); x.moveTo(P[0][0], h + 9);
    for (const q of P) x.lineTo(q[0], q[1]);
    x.lineTo(P.at(-1)[0], h + 9); x.closePath(); x.fillStyle = d ? dark : light; x.fill();
    x.lineJoin = "round"; x.strokeStyle = x.fillStyle = d ? "#e3eff5" : "#fff"; x.lineWidth = [1.6, 2.3, 2.8, 1.8, 1.2][k]; x.globalAlpha = [1, 1, 1, .5, .3][k];
    x.beginPath(); P.forEach((q, i) => i ? x.lineTo(q[0], q[1]) : x.moveTo(q[0], q[1])); x.stroke();
    if (k < 3) P.forEach((q, i) => { if (q[2] > .82 && i % 2) { x.beginPath(); x.arc(q[0] + 2, q[1] + 1, 2.2 + i * 7 % 3, 0, TAU); x.fill(); } });
    x.globalAlpha = .3; x.lineWidth = 1.2;
    for (const o of [9, 17, 25]) { x.beginPath(); let on = false; for (const q of P) { if (q[2] > -.3) { on ? x.lineTo(q[0] - o * .4, q[1] + o) : x.moveTo(q[0] - o * .4, q[1] + o); on = true; } else on = false; } x.stroke(); }
    x.globalAlpha = 1;
  });

  /** used: 0 to 1. The water moves for a few seconds, then it settles and drawing stops.
   *  bare: only the water, no sky and no mountain, and it starts at its level instead of rising to it. */
  window.sea = (cv, used, bare = false) => {
    let start = performance.now(), clock = 2, last = start, shown = bare ? used : 0, on = true, frame = 0;
    const draw = now => {
      frame = 0;
      if (!cv.isConnected || !on) return;
      const [x, w, h] = fit(cv), d = night.matches, live = calm.matches ? 0 : Math.max(0, 1 - Math.max(0, now - start - 4500) / 1800);
      const dt = Math.min(.05, (now - last) / 1000);
      clock += dt * live;
      last = now;
      shown = calm.matches || Math.abs(used - shown) < .002 ? used : shown + (used - shown) * Math.min(1, dt * 3);
      const level = h * (1 - Math.min(.94, Math.max(.06, shown)));
      if (!bare) {
      const sky = x.createLinearGradient(0, 0, 0, h);
      sky.addColorStop(0, d ? "#10273a" : "#cfdde4"); sky.addColorStop(1, d ? "#1d3d52" : "#f1ede0");
      x.fillStyle = sky; x.fillRect(0, 0, w, h);
      x.fillStyle = d ? "#c9543c" : "#d4573a";
      x.beginPath(); x.arc(w * .84, h * .2, h * .09, 0, TAU); x.fill();
      fuji(x, w, h, d, w * .4, w * .46, h * .1);
      }
      water(x, w, h, d, level, clock);
      if (live > 0 || shown !== used) frame ||= requestAnimationFrame(draw);
    };
    draw(start);
    const again = new ResizeObserver(() => { if (!cv.isConnected) return again.disconnect(); draw(performance.now()); });
    again.observe(cv);
    return {
      to(v) { used = v; start = performance.now(); frame ||= requestAnimationFrame(draw); },
      stop() { on = false; again.disconnect(); },
    };
  };

  /** The sun rises left of Mt Fuji, stands over it at half time and sets on the right. It only moves when to() reports a finished
   *  task, for less than a second: whatever is being measured must not share the PC with an animation. */
  window.voyage = cv => {
    const mix = (a, b, k) => { const f = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)), p = f(a), q = f(b); return `rgb(${p.map((v, i) => Math.round(v + (q[i] - v) * k))})`; };
    // top and bottom of the sky, the mountain: dawn, noon, dusk
    const DAY = [["#cfdde4", "#f6e3cf", "#8ba9b9"], ["#bcd9e8", "#eef3ee", "#7fa3b7"], ["#c9c3d6", "#f3b48e", "#77809c"]], NIGHT = [["#10273a", "#3a4252", "#2c4a61"], ["#17405c", "#3d7390", "#1f4a66"], ["#1a1f3a", "#6b3b3f", "#2f3552"]];
    let share = 0, shown = 0, from = 0, began = 0, frame = 0;
    const draw = now => {
      frame = 0;
      if (!cv.isConnected || !cv.clientWidth) return;
      const k = calm.matches ? 1 : Math.min(1, (now - began) / 800);
      shown = from + (share - from) * (1 - (1 - k) ** 3);
      const [x, w, h] = fit(cv), d = night.matches, T = d ? NIGHT : DAY, part = shown < .5 ? 0 : 1, t = shown * 2 - part, tone = i => mix(T[part][i], T[part + 1][i], t);
      const sky = x.createLinearGradient(0, 0, 0, h * .85);
      sky.addColorStop(0, tone(0)); sky.addColorStop(1, tone(1));
      x.fillStyle = sky; x.fillRect(0, 0, w, h);
      const mx = w * .68, a = Math.PI * (1 - shown), sx = mx + Math.cos(a) * w * .27, sy = h * .74 - Math.sin(a) * h * .6;
      x.fillStyle = d ? "#c9543c" : "#d4573a"; x.beginPath(); x.arc(sx, sy, h * .085, 0, TAU); x.fill();
      fuji(x, w, h, d, mx, w * .3, h * .3, tone(2));
      water(x, w, h, d, h * .8, 2 + shown * 9);
      if (k < 1) frame = requestAnimationFrame(draw);
    };
    new ResizeObserver(() => { frame ||= requestAnimationFrame(draw); }).observe(cv);
    night.addEventListener("change", () => { frame ||= requestAnimationFrame(draw); });
    return { to(v) { from = shown; share = Math.min(1, Math.max(0, v)); began = performance.now(); frame ||= requestAnimationFrame(draw); } };
  };

  /** A scaffold that grows by one box per part the model names. It stands for "in the making", not for the object. */
  window.scaffold = cv => {
    let boxes = [], frame = 0, began = 0;
    const noise = (s, k) => { let n = 7 + k * 131; for (const c of s) n = (n * 31 + c.charCodeAt(0)) >>> 0; return n % 1000 / 1000; };
    const draw = now => {
      frame = 0;
      const [x, w, h] = fit(cv), turn = calm.matches ? .6 : .6 + (now - began) / 5200, cx = w / 2, cy = h * .47, unit = Math.min(w, h) * .13;
      const at = (X, Y, Z) => { const a = X * Math.cos(turn) - Y * Math.sin(turn), b = X * Math.sin(turn) + Y * Math.cos(turn); return [cx + a * unit, cy + b * unit * .42 - Z * unit * .9]; };
      const line = (...p) => { x.beginPath(); p.forEach((q, i) => { const s = at(...q); i ? x.lineTo(...s) : x.moveTo(...s); }); x.stroke(); };
      const css = getComputedStyle(cv), ink = css.getPropertyValue("--accent"), faint = css.getPropertyValue("--line-strong");
      x.lineWidth = 1; x.strokeStyle = faint;
      for (let i = -2; i <= 2; i++) { line([i, -2, 0], [i, 2, 0]); line([-2, i, 0], [2, i, 0]); }
      boxes.forEach((b, i) => {
        const t = calm.matches ? 1 : Math.min(1, (now - b.born) / 520), e = 1 - (1 - t) ** 3, fresh = i === boxes.length - 1;
        const [a, c, z, p, q, r] = [b.x - b.w, b.y - b.d, b.z + (1 - e) * .8, b.x + b.w, b.y + b.d, b.z + b.h * e + (1 - e) * .8];
        const top = [[a, c, r], [p, c, r], [p, q, r], [a, q, r]];
        x.globalAlpha = e * (fresh ? .3 : .1); x.fillStyle = ink;
        x.beginPath(); top.forEach((v, k) => k ? x.lineTo(...at(...v)) : x.moveTo(...at(...v))); x.closePath(); x.fill();
        x.globalAlpha = e * (fresh ? 1 : .5); x.strokeStyle = ink; x.lineWidth = fresh ? 2 : 1.25;
        line(...top, top[0]); line([a, c, z], [p, c, z], [p, q, z], [a, q, z], [a, c, z]);
        for (const v of top) line(v, [v[0], v[1], z]);
      });
      x.globalAlpha = 1;
      if (!cv.hidden && !calm.matches) frame = requestAnimationFrame(draw);
    };
    return {
      start() { if (!cv.hidden) return; boxes = []; cv.hidden = false; began = performance.now(); frame ||= requestAnimationFrame(draw); },
      add(name) {
        const n = boxes.length, floor = Math.floor(n / 5), a = n % 5 / 5 * TAU + floor * .5, ring = n % 5 ? .95 - floor * .12 : 0;
        boxes.push({ x: Math.cos(a) * ring, y: Math.sin(a) * ring, z: floor * .62, w: .28 + noise(name, 1) * .3, d: .28 + noise(name, 2) * .3, h: .3 + noise(name, 3) * .32, born: performance.now() });
        if (calm.matches) draw(0);
      },
      stop() { cv.hidden = true; cancelAnimationFrame(frame); frame = 0; },
    };
  };
})();
