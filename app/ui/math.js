// LaTeX formulas to MathML, which every web view draws by itself. No library.
// Only elements and text are made, never HTML. What it does not know, it does not guess: then null, and the source is shown.
"use strict";
window.latex = (source, display = false) => {
  const NS = "http://www.w3.org/1998/Math/MathML";
  const el = (tag, attrs = {}, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); e.append(...kids); return e; };
  const words = (text, to) => Object.fromEntries(text.trim().split(/\s+/).map(p => { const i = p.indexOf(":"); return [p.slice(0, i), to(p.slice(i + 1))]; }));
  const same = x => x;
  const LETTER = words(`alpha:α beta:β gamma:γ delta:δ epsilon:ϵ varepsilon:ε zeta:ζ eta:η theta:θ vartheta:ϑ iota:ι kappa:κ lambda:λ mu:μ nu:ν xi:ξ pi:π varpi:ϖ rho:ρ varrho:ϱ sigma:σ varsigma:ς tau:τ upsilon:υ phi:ϕ varphi:φ chi:χ psi:ψ omega:ω
    Gamma:Γ Delta:Δ Theta:Θ Lambda:Λ Xi:Ξ Pi:Π Sigma:Σ Upsilon:Υ Phi:Φ Psi:Ψ Omega:Ω ell:ℓ hbar:ℏ imath:ı jmath:ȷ Re:ℜ Im:ℑ aleph:ℵ wp:℘ partial:∂ nabla:∇ infty:∞ emptyset:∅ varnothing:∅ forall:∀ exists:∃ nexists:∄ top:⊤ bot:⊥ angle:∠ degree:° dagger:† ldots:… dots:… dotsc:… cdots:⋯ dotsb:⋯ vdots:⋮ ddots:⋱ square:□ Box:□ blacksquare:■ checkmark:✓ prime:′ triangle:△ star:⋆ S:§`, same);
  const SIGN = words(`cdot:⋅ times:× div:÷ pm:± mp:∓ ast:∗ circ:∘ bullet:∙ oplus:⊕ ominus:⊖ otimes:⊗ odot:⊙ cap:∩ cup:∪ setminus:∖ wedge:∧ land:∧ vee:∨ lor:∨ neg:¬ lnot:¬ sqcup:⊔ sqcap:⊓ uplus:⊎
    le:≤ leq:≤ leqslant:⩽ ge:≥ geq:≥ geqslant:⩾ ne:≠ neq:≠ ll:≪ gg:≫ equiv:≡ approx:≈ sim:∼ simeq:≃ cong:≅ propto:∝ in:∈ notin:∉ ni:∋ subset:⊂ subseteq:⊆ subsetneq:⊊ supset:⊃ supseteq:⊇ mid:∣ nmid:∤ parallel:∥ perp:⊥ prec:≺ preceq:⪯ succ:≻ succeq:⪰ vdash:⊢ models:⊨ vDash:⊨ asymp:≍ doteq:≐ coloneqq:≔ lesssim:≲ gtrsim:≳
    to:→ rightarrow:→ leftarrow:← gets:← leftrightarrow:↔ Rightarrow:⇒ Leftarrow:⇐ Leftrightarrow:⇔ implies:⟹ impliedby:⟸ iff:⟺ longrightarrow:⟶ longleftarrow:⟵ Longrightarrow:⟹ Longleftrightarrow:⟺ mapsto:↦ longmapsto:⟼ hookrightarrow:↪ uparrow:↑ downarrow:↓ updownarrow:↕ Uparrow:⇑ Downarrow:⇓ nearrow:↗ searrow:↘ rightleftharpoons:⇌ rightharpoonup:⇀ colon:: therefore:∴ because:∵`, same);
  const BIG = words("sum:∑ prod:∏ coprod:∐ bigcup:⋃ bigcap:⋂ bigoplus:⨁ bigotimes:⨂ bigvee:⋁ bigwedge:⋀ bigsqcup:⨆", same), INT = words("int:∫ iint:∬ iiint:∭ oint:∮", same);
  const FENCE = words("langle:⟨ rangle:⟩ lfloor:⌊ rfloor:⌋ lceil:⌈ rceil:⌉ lvert:| rvert:| vert:| lVert:‖ rVert:‖ Vert:‖ |:‖ {:{ }:} lbrace:{ rbrace:} lbrack:[ rbrack:]", same);
  const FUNC = new Set("sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth exp log ln lg dim ker deg arg hom".split(" ")), LIMIT = words("lim:lim limsup:lim\u202fsup liminf:lim\u202finf max:max min:min sup:sup inf:inf det:det gcd:gcd Pr:Pr argmax:arg\u202fmax argmin:arg\u202fmin", same);
  const GAP = { ",": ".17em", ":": ".22em", ">": ".22em", ";": ".28em", "!": "-.17em", " ": ".28em", quad: "1em", qquad: "2em", enspace: ".5em", thinspace: ".17em" };
  const OVER = { hat: "^", widehat: "^", bar: "¯", overline: "¯", vec: "→", overrightarrow: "→", tilde: "~", widetilde: "~", dot: "˙", ddot: "¨", check: "ˇ", breve: "˘", acute: "´", grave: "`", overbrace: "⏞" };
  const WIDE = new Set(["widehat", "overline", "overrightarrow", "widetilde", "overbrace", "underline", "underbrace"]);
  // letters of other alphabets have their own characters
  const HOLES = { bb: { C: "ℂ", H: "ℍ", N: "ℕ", P: "ℙ", Q: "ℚ", R: "ℝ", Z: "ℤ" }, cal: { B: "ℬ", E: "ℰ", F: "ℱ", H: "ℋ", I: "ℐ", L: "ℒ", M: "ℳ", R: "ℛ", e: "ℯ", g: "ℊ", o: "ℴ" }, frak: { C: "ℭ", H: "ℌ", I: "ℑ", R: "ℜ", Z: "ℨ" } };
  const START = { bb: [0x1d538, 0x1d552, 0x1d7d8], cal: [0x1d49c, 0x1d4b6], frak: [0x1d504, 0x1d51e], bf: [0x1d400, 0x1d41a, 0x1d7ce], tt: [0x1d670, 0x1d68a, 0x1d7f6], sf: [0x1d5a0, 0x1d5ba, 0x1d7e2] };
  const STYLE = { mathbb: "bb", mathcal: "cal", mathscr: "cal", mathfrak: "frak", mathbf: "bf", boldsymbol: "bf", bm: "bf", mathtt: "tt", mathsf: "sf" };
  const other = (t, k) => [...t].map(c => {
    if (HOLES[k]?.[c]) return HOLES[k][c];
    const [A, a, n] = START[k], i = c.charCodeAt(0);
    return c >= "A" && c <= "Z" ? String.fromCodePoint(A + i - 65) : c >= "a" && c <= "z" ? String.fromCodePoint(a + i - 97) : n && c >= "0" && c <= "9" ? String.fromCodePoint(n + i - 48) : c;
  }).join("");
  class Unknown extends Error {}

  const src = source.trim();
  if (!src || src.length > 6000) return null;
  const tokens = src.replace(/(?<!\\)%.*$/gm, "").match(/\\(?:[a-zA-Z]+\*?|[\s\S])|\d+(?:[.,]\d+)*|\s+|[\s\S]/gu) ?? [];
  let at = 0, deep = 0;
  const space = () => { while (/^\s+$/.test(tokens[at] ?? "")) at++; };
  const peek = () => { space(); return tokens[at]; };
  const row = kids => kids.length === 1 ? kids[0] : el("mrow", {}, ...kids);
  const mo = (t, attrs = {}) => el("mo", attrs, t);
  /** The raw text of {…}, for \text and names. */
  const raw = () => {
    if (peek() !== "{") throw new Unknown();
    let level = 0, out = "";
    for (; at < tokens.length; at++) {
      const t = tokens[at];
      if (t === "{" && level++ === 0) continue;
      if (t === "}" && --level === 0) { at++; return out; }
      out += /^\\[{}$%&#_ ]$/.test(t) ? t[1] : t;
    }
    throw new Unknown();
  };
  const arg = () => {
    if (peek() === undefined || /^[}&^_]$/.test(peek())) throw new Unknown();
    if (peek() === "{") { at++; const r = row(list(t => t === "}")); at++; return r; }
    if (/^\d{2}/.test(tokens[at])) { const d = tokens[at][0]; tokens[at] = tokens[at].slice(1); return el("mn", {}, d); } // \frac12
    return atom();
  };
  const fence = () => { const t = peek(); at++; if (t === ".") return ""; if (/^[()[\]|/<>]$/.test(t ?? "")) return { "<": "⟨", ">": "⟩" }[t] ?? t; const f = FENCE[t?.slice(1)] ?? (/arrow$/.test(t ?? "") ? SIGN[t.slice(1)] : undefined); if (!f) throw new Unknown(); return f; };
  const list = (end, bare = false) => {
    if (++deep > 60) throw new Unknown();
    const out = [];
    for (;;) {
      const t = peek();
      if (t === undefined) { if (bare) break; throw new Unknown(); }
      if (end(t)) break;
      if (t === "}" || t === "&" || t === "\\\\" || t === "\\right" || t === "\\end") throw new Unknown();
      if (/^\\(?:displaystyle|textstyle|limits|nolimits|nonumber|notag)$/.test(t)) { at++; continue; }
      const func = t[0] === "\\" && (FUNC.has(t.slice(1)) || t.slice(1) in LIMIT), left = out.at(-1);
      if (func && left && !/^(?:mo|mspace)$/.test(left.localName)) out.push(el("mspace", { width: ".17em" }));
      out.push(scripts());
    }
    deep--;
    return out;
  };
  /** An atom with what hangs on it. */
  const scripts = () => {
    let func = false, big = false;
    const t = peek(), name = t.slice(1);
    let base;
    if (t === "^" || t === "_") base = el("mrow");
    else { base = atom(); func = t[0] === "\\" && (FUNC.has(name) || name === "operatorname"); big = t[0] === "\\" && (name in BIG || name in LIMIT || /^(?:under|over)brace$/.test(name)) || name === "operatorname*"; }
    let sub, sup, marks = "";
    for (;;) {
      const n = peek();
      if (n === "'") { marks += "′"; at++; }
      else if (n === "_" && !sub) { at++; sub = arg(); }
      else if (n === "^" && !sup) { at++; sup = arg(); }
      else if (n === "\\limits" || n === "\\nolimits") { at++; big = n === "\\limits"; }
      else if (n === "_" || n === "^") throw new Unknown();
      else break;
    }
    if (marks) sup = sup ? el("mrow", {}, mo(marks), sup) : mo(marks);
    if (sub || sup) {
      const kind = big ? ["munder", "mover", "munderover"] : ["msub", "msup", "msubsup"];
      base = el(kind[sub && sup ? 2 : sup ? 1 : 0], {}, base, ...[sub, sup].filter(Boolean));
    }
    if ((func || t.slice(1) in LIMIT && t[0] === "\\") && peek() !== undefined && !/^(?:[([)\]}&,^_|]|\\left|\\\\|\\right|\\end)$/.test(peek())) base = el("mrow", {}, base, el("mspace", { width: ".17em" }));
    return base;
  };
  const table = (kind, cols) => {
    const rows = [[]];
    for (;;) {
      const cell = list(t => t === "&" || t === "\\\\" || t === "\\end" || t === "\\hline");
      const t = peek();
      if (t === "\\hline") { at++; continue; }
      rows.at(-1).push(cell); at++;
      if (t === "&") continue;
      if (t === "\\\\") { if (peek() === "[") while (at < tokens.length && tokens[at++] !== "]"); rows.push([]); continue; }
      if (raw() !== kind) throw new Unknown();
      break;
    }
    if (rows.length > 1 && rows.at(-1).every(c => !c.length)) rows.pop();
    const plain = kind.replace("*", ""), eq = /^(?:align|aligned|split|eqnarray|alignat)$/.test(plain);
    const side = i => eq ? (i % 2 ? "left" : "right") : plain === "cases" ? "left" : cols?.[i] ?? "center";
    const m = el("mtable", eq || /^gather|^equation/.test(plain) ? { displaystyle: "true", class: eq ? "eq" : "" } : {}, ...rows.map(r => el("mtr", {}, ...r.map((c, i) => el("mtd", { style: `text-align:${side(i)}` }, ...c)))));
    const around = { pmatrix: "()", bmatrix: "[]", Bmatrix: "{}", vmatrix: "||", Vmatrix: "‖‖", cases: "{" }[plain];
    if (!around) { if (!/^(?:matrix|smallmatrix|array|gather|gathered|equation)$/.test(plain) && !eq) throw new Unknown(); return m; }
    return el("mrow", {}, mo(around[0], { form: "prefix", stretchy: "true", fence: "true" }), m, ...(around[1] ? [mo(around[1], { form: "postfix", stretchy: "true", fence: "true" })] : []));
  };
  const atom = () => {
    const t = peek(); at++;
    if (t === undefined) throw new Unknown();
    if (t === "{") { const r = row(list(x => x === "}")); at++; return r; }
    if (/^\d/.test(t)) return el("mn", {}, t);
    if (/^\p{L}$/u.test(t)) return el("mi", {}, t);
    if (t[0] !== "\\") {
      if (t === "$" || t === "#") throw new Unknown();
      if (t === "~") return el("mspace", { width: ".28em" });
      if (/^[()[\]|]$/.test(t)) return mo(t, { stretchy: "false", ...(t === "|" ? { lspace: "0", rspace: "0" } : {}) });
      if (t === ",") return mo(",", { separator: "true" });
      return mo({ "-": "−", "*": "∗" }[t] ?? t, t === "/" ? { lspace: "0", rspace: "0" } : {});
    }
    const n = t.slice(1);
    if (n in GAP || /^\s$/.test(n)) return el("mspace", { width: GAP[n] ?? ".28em" });
    if (n in LETTER) return el("mi", /^[Γ-Ω]$|^[^\p{L}]$/u.test(LETTER[n]) ? { mathvariant: "normal" } : {}, LETTER[n]);
    if (n in SIGN) return mo(SIGN[n], { stretchy: "false" });
    if (n in BIG) return mo(BIG[n], { largeop: "true", movablelimits: "true" });
    if (n in INT) return mo(INT[n], { largeop: "true" });
    if (n in FENCE) return mo(FENCE[n], { stretchy: "false" });
    if (FUNC.has(n)) return el("mi", {}, n);
    if (n in LIMIT) return mo(LIMIT[n], { movablelimits: "true", lspace: "0", rspace: "0", form: "prefix" });
    if (/^[%&#$_]$/.test(n)) return el("mi", { mathvariant: "normal" }, n);
    if (n in STYLE) { // letters inside change, everything else stays
      const a = arg();
      for (const x of [a, ...a.querySelectorAll("*")]) if (/^m[in]$/.test(x.localName)) { x.textContent = other(x.textContent, STYLE[n]); x.setAttribute("mathvariant", "normal"); }
      return a;
    }
    switch (n) {
      case "frac": case "dfrac": case "tfrac": case "cfrac": { const a = arg(), b = arg(), f = el("mfrac", {}, a, b); return n === "dfrac" ? el("mstyle", { displaystyle: "true" }, f) : n === "tfrac" ? el("mstyle", { displaystyle: "false", scriptlevel: "0" }, f) : f; }
      case "binom": case "dbinom": case "tbinom": { const a = arg(), b = arg(); return el("mrow", {}, mo("(", { form: "prefix", stretchy: "true" }), el("mfrac", { linethickness: "0" }, a, b), mo(")", { form: "postfix", stretchy: "true" })); }
      case "sqrt": { let root; if (peek() === "[") { at++; root = row(list(x => x === "]")); at++; } const a = arg(); return root ? el("mroot", {}, a, root) : el("msqrt", {}, a); }
      case "text": case "textrm": case "textbf": case "textit": case "mbox": case "texttt": return el("mtext", {}, raw().replace(/^ | $/g, "\u00a0"));
      case "mathrm": case "operatorname": case "operatorname*": case "mathit": { const w = raw(); if (/[\\^_{}]/.test(w)) throw new Unknown(); return el("mi", n === "mathit" ? {} : { mathvariant: "normal" }, w.trim()); }
      case "left": {
        const a = fence(), kids = [];
        for (;;) {
          kids.push(...list(x => x === "\\right" || x === "\\middle"));
          const end = tokens[at++], f = fence();
          if (f) kids.push(mo(f, { form: end === "\\right" ? "postfix" : "infix", stretchy: "true", fence: "true" }));
          if (end === "\\right") break;
        }
        return el("mrow", {}, ...(a ? [mo(a, { form: "prefix", stretchy: "true", fence: "true" })] : []), ...kids);
      }
      case "begin": { const kind = raw(); let cols; if (/^(?:array|alignat\*?)$/.test(kind)) cols = [...raw().replace(/[^lcr]/g, "")].map(c => ({ l: "left", c: "center", r: "right" })[c]); return table(kind, cols); }
      case "underline": case "underbrace": return el("munder", {}, arg(), mo(n === "underline" ? "_" : "⏟", { stretchy: "true" }));
      case "overset": case "stackrel": { const a = arg(); return el("mover", {}, arg(), a); }
      case "underset": { const a = arg(); return el("munder", {}, arg(), a); }
      case "xrightarrow": case "xleftarrow": { const a = arg(); return el("mover", {}, mo(n === "xrightarrow" ? "→" : "←", { stretchy: "true" }), el("mpadded", { lspace: ".4em", width: "+.8em" }, a)); }
      case "boxed": return el("mrow", { class: "boxed" }, arg());
      case "tag": case "tag*": return el("mtext", {}, `\u2003(${raw()})`);
      case "pmod": return el("mrow", {}, el("mspace", { width: ".6em" }), mo("(", { stretchy: "false" }), el("mi", {}, "mod"), el("mspace", { width: ".3em" }), arg(), mo(")", { stretchy: "false" }));
      case "bmod": case "mod": return mo("mod", { lspace: ".3em", rspace: ".3em" });
      case "not": { const a = atom(); if (a.localName !== "mo") throw new Unknown(); a.textContent = (a.textContent + "\u0338").normalize("NFC"); return a; }
    }
    if (/^(?:big|Big|bigg|Bigg)[lrm]?$/.test(n)) { const size = { big: "1.2em", Big: "1.8em", bigg: "2.4em", Bigg: "3em" }[n.replace(/[lrm]$/, "")]; return mo(fence(), { stretchy: "true", symmetric: "true", minsize: size, maxsize: size }); }
    if (n in OVER) return el("mover", { accent: "true" }, arg(), mo(OVER[n], { stretchy: String(WIDE.has(n)) }));
    throw new Unknown();
  };
  try {
    const kids = [[]];
    while (at < tokens.length) { // \\ without an environment: lines below each other
      kids.at(-1).push(...list(t => t === "\\\\", true));
      if (peek() === "\\\\") { at++; kids.push([]); }
    }
    const lines = kids.filter(k => k.length);
    if (!lines.length) return null;
    const body = lines.length > 1 ? el("mtable", { displaystyle: "true" }, ...lines.map(k => el("mtr", {}, el("mtd", {}, ...k)))) : el("mrow", {}, ...lines[0]);
    return el("math", { display: display ? "block" : "inline", "aria-label": src }, el("semantics", {}, body, el("annotation", { encoding: "application/x-tex" }, src)));
  } catch (e) {
    if (e instanceof Unknown) return null;
    throw e;
  }
};
