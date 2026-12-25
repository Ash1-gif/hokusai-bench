// Markdown to elements, for documents and for Volta's answers. No library.
// Text only ever becomes text nodes: HTML inside a document is dropped, never run.
"use strict";
/** opt: {pictures: {src: data URL}, link(url), lines: keep single line breaks} */
window.markdown = (source, opt = {}) => {
  const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const used = new Map();
  const slug = t => { const s = t.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, "").trim().replace(/\s/g, "-"), n = used.get(s) ?? 0; used.set(s, n + 1); return n ? `${s}-${n}` : s; };
  const URL_ = String.raw`\(\s*<?((?:[^()\s<>]|\([^()\s]*\))*)>?(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)`;
  // Formulas: $$…$$, \\[…\\], \\(…\\) and $…$. A single $ is mostly money or a variable of the shell, so it must look like mathematics.
  const formula = (tex, block, whole) => { const m = window.latex?.(tex, block); return m ?? make("code", { textContent: whole, title: "This formula cannot be drawn" }); };
  const isMath = t => /[\\^_=<>]|^[-+]?[\w.]$|^[-+]?[a-zA-Z](?:\s*[-+*/,]\s*\w)+$|^\w+\(\w+(?:, ?\w+)*\)$|^\d+(?:\.\d+)?\s*[-+*/]\s*\w/.test(t) && !/^[A-Z_]{2,}\b/.test(t);
  const INLINE = new RegExp([
    String.raw`(?<!\\)\$\$([\s\S]+?)\$\$`, String.raw`\\\[([\s\S]+?)\\\]`, String.raw`\\\(([\s\S]+?)\\\)`, String.raw`(?<![\\$\w])\$(?=[^\s$])((?:\\[\s\S]|[^$\x60\\\n]|\n(?!\n))*?[^\s\\])\$(?![\d$])`, // 1 to 4 formulas
    String.raw`\\([\\\`*_{}\[\]()#+\-.!|>~<$])`, // 5 escaped
    "(`+)(?!`)([\\s\\S]*?[^`])\\6(?!`)", // 6 7 code
    String.raw`!\[([^\]]*)\]` + URL_, // 8 9 picture
    String.raw`\[((?:[^\[\]]|\[[^\[\]]*\])*)\]` + URL_, // 10 11 link
    String.raw`\*\*(?=\S)([\s\S]*?\S\**)\*\*`, String.raw`(?<!\w)__(?=\S)([\s\S]*?\S)__(?!\w)`, // 12 13 bold
    String.raw`~~(?=\S)([\s\S]*?\S)~~`, // 14
    String.raw`\*(?=[^\s*])([^*]*?[^\s*])\*(?!\*)`, String.raw`(?<!\w)_(?=[^\s_])([^_]*?[^\s_])_(?!\w)`, // 15 16 italic
    String.raw`<?(https?:\/\/[^\s<>()]+(?:\([^\s<>()]*\)[^\s<>()]*)*)>?`, // 17 bare link
    String.raw`<img\b[^>]*?\bsrc=["']([^"']+)["'][^>]*>`, // 18
    String.raw`(<br\s*\/?>|(?: {2,}|\\)\n)`, // 19 break
    String.raw`<\/?[a-zA-Z][\w-]*(?:\s[^<>]*)?\/?>`, // other HTML
  ].join("|"), "g");
  const picture = (src, alt) => {
    const data = opt.pictures?.[src];
    if (data) return make("img", { src: data, alt });
    return /^https?:/.test(src) ? anchor(src, [alt || "Picture"]) : make("em", { textContent: alt || src });
  };
  const anchor = (url, kids) => {
    const a = make("a", { href: "#", title: url, onclick: e => { e.preventDefault(); e.stopPropagation(); opt.link?.(url); } }, ...kids);
    return a;
  };
  function inline(t, deep = 0) {
    if (deep > 12) return [t];
    const out = [];
    let at = 0;
    const plain = s => { if (s) out.push(...(opt.lines ? s.split("\n").flatMap((x, i) => i ? [make("br"), x] : [x]) : [s.replace(/\n/g, " ")])); };
    const find = new RegExp(INLINE.source, "g");
    for (let m; (m = find.exec(t));) {
      if (m[4] && !isMath(m[4])) { plain(t.slice(at, m.index + 1)); at = find.lastIndex = m.index + 1; continue; } // only a dollar
      plain(t.slice(at, m.index));
      at = m.index + m[0].length;
      if (m[1] ?? m[2]) out.push(formula(m[1] ?? m[2], true, m[0]));
      else if (m[3]) out.push(formula(m[3], false, m[0]));
      else if (m[4]) out.push(formula(m[4], false, m[0]));
      else if (m[5]) out.push(m[5]);
      else if (m[7] !== undefined) out.push(make("code", { textContent: m[7].replace(/\n/g, " ").replace(/^ (.*[^ ].*) $/, "$1") }));
      else if (m[9] !== undefined) out.push(picture(m[9], m[8]));
      else if (m[11] !== undefined) out.push(anchor(m[11], inline(m[10], deep + 1)));
      else if (m[12] ?? m[13]) out.push(make("strong", {}, ...inline(m[12] ?? m[13], deep + 1)));
      else if (m[14]) out.push(make("del", {}, ...inline(m[14], deep + 1)));
      else if (m[15] ?? m[16]) out.push(make("em", {}, ...inline(m[15] ?? m[16], deep + 1)));
      else if (m[17]) { const tail = m[17].match(/[.,;:!?'"*_]+$/)?.[0] ?? "", url = m[17].slice(0, m[17].length - tail.length); out.push(anchor(url, [url]), tail); }
      else if (m[18]) out.push(picture(m[18], m[0].match(/\balt=["']([^"']*)/)?.[1] ?? ""));
      else if (m[19]) out.push(make("br"));
    }
    plain(t.slice(at));
    return out;
  }
  const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([\w+#.-]*)[^`]*$/, HEAD = /^ {0,3}(#{1,6})(?:\s+(.*?))?\s*#*\s*$/, RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/, QUOTE = /^ {0,3}> ?/,
    ITEM = /^( *)([-*+]|\d{1,9}[.)])( +|$)/, COLS = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$/;
  const MATH = /^ {0,3}(\$\$|\\\[|\\begin\{(?:align|equation|gather|cases|[pbvBV]?matrix)\*?\})/;
  const starts = l => MATH.test(l) || FENCE.test(l) || HEAD.test(l) || RULE.test(l) || QUOTE.test(l) || ITEM.test(l);
  const cells = l => l.trim().replace(/^\||(?<!\\)\|$/g, "").split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, "|"));
  function blocks(lines, deep = 0) {
    const out = [];
    for (let i = 0; i < lines.length;) {
      const l = lines[i];
      let m;
      if (!l.trim()) { i++; continue; }
      if ((m = l.match(MATH))) {
        const open = m[1], end = open === "$$" ? "$$" : open === "\\[" ? "\\]" : open.replace("begin", "end");
        const rest = [l.slice(l.indexOf(open) + open.length), ...lines.slice(i + 1, i + 200)], k = rest.findIndex(x => x.includes(end));
        if (k >= 0 && !rest[k].slice(rest[k].indexOf(end) + end.length).trim().replace(/^[.,;]$/, "")) {
          const inner = [...rest.slice(0, k), rest[k].slice(0, rest[k].indexOf(end))].join("\n"), tex = open.startsWith("\\begin") ? open + inner + end : inner;
          const f = window.latex?.(tex, true);
          out.push(f ? make("div", { className: "md-math" }, f) : make("pre", {}, make("code", { textContent: tex.trim() })));
          i += k + 1;
          continue;
        }
      }
      if ((m = l.match(FENCE))) {
        const end = new RegExp(`^ {0,3}${m[1][0]}{${m[1].length},}\\s*$`), body = [];
        for (i++; i < lines.length && !end.test(lines[i]); i++) body.push(lines[i]);
        i++;
        const f = /^(?:math|latex|tex)$/i.test(m[2]) && window.latex?.(body.join("\n").replace(/^\s*(?:\$\$|\\\[)|(?:\$\$|\\\])\s*$/g, ""), true);
        if (f) { out.push(make("div", { className: "md-math" }, f)); continue; }
        const pre = make("pre", {}, make("code", { textContent: body.join("\n") }));
        if (m[2]) pre.dataset.lang = m[2];
        out.push(pre);
      } else if ((m = l.match(HEAD))) {
        const h = make("h" + m[1].length, {}, ...inline(m[2] ?? ""));
        h.dataset.to = slug(h.textContent);
        out.push(h); i++;
      } else if (RULE.test(l)) { out.push(make("hr")); i++; }
      else if (QUOTE.test(l) && deep < 12) {
        const body = [];
        for (; i < lines.length && QUOTE.test(lines[i]); i++) body.push(lines[i].replace(QUOTE, ""));
        const note = body[0].match(/^\[!(\w+)\]\s*$/);
        if (note) body[0] = `**${note[1][0].toUpperCase()}${note[1].slice(1).toLowerCase()}**\n`;
        out.push(make("blockquote", {}, ...blocks(note ? [body[0].trim(), "", ...body.slice(1)] : body, deep + 1)));
      } else if ((m = l.match(ITEM)) && deep < 12) {
        const base = m[1].length, kind = /\d/.test(m[2]) ? "ol" : "ul", items = [];
        let loose = false, gap = false;
        for (; i < lines.length; i++) {
          const x = lines[i], pad = x.match(/^ */)[0].length, n = x.match(ITEM);
          if (!x.trim()) { gap = true; items.at(-1)?.lines.push(""); continue; }
          if (n && Math.abs(pad - base) < 2 && !(pad > base && items.length && pad >= items.at(-1).inner)) {
            if (items.length && ((/\d/.test(n[2]) ? "ol" : "ul") !== kind || RULE.test(x))) break;
            if (gap && items.length) loose = true;
            items.push({ inner: n[0].length, lines: [x.slice(n[0].length)] });
          } else if (pad > base) items.at(-1).lines.push(x.slice(Math.min(pad, items.at(-1).inner)));
          else if (!gap && !starts(x)) items.at(-1).lines.push(x);
          else break;
          gap = false;
        }
        const list = make(kind);
        if (kind === "ol" && parseInt(m[2]) !== 1) list.start = parseInt(m[2]);
        for (const it of items) {
          const task = it.lines[0].match(/^\[([ xX])\]\s+/);
          if (task) it.lines[0] = it.lines[0].slice(task[0].length);
          const kids = blocks(it.lines, deep + 1), li = make("li");
          for (const k of kids) li.append(...(k.tagName === "P" && !loose ? [...k.childNodes] : [k]));
          if (task) { li.className = "task"; li.prepend(make("input", { type: "checkbox", checked: task[1] !== " ", disabled: true })); }
          list.append(li);
        }
        out.push(list);
      } else if (l.includes("|") && i + 1 < lines.length && lines[i + 1].includes("-") && COLS.test(lines[i + 1]) && cells(l).length === cells(lines[i + 1]).length) {
        const side = cells(lines[i + 1]).map(c => c.endsWith(":") ? c.startsWith(":") ? "center" : "right" : "");
        const row = (tag, r) => make("tr", {}, ...side.map((s, k) => { const c = make(tag, {}, ...inline(r[k] ?? "")); if (s) c.style.textAlign = s; return c; }));
        const table = make("table", {}, make("thead", {}, row("th", cells(l)))), body = make("tbody");
        for (i += 2; i < lines.length && lines[i].trim() && lines[i].includes("|"); i++) body.append(row("td", cells(lines[i])));
        table.append(body);
        out.push(make("div", { className: "md-table" }, table));
      } else {
        const p = [l];
        for (i++; i < lines.length && lines[i].trim() && !starts(lines[i]) && !/^ {0,3}=+\s*$/.test(lines[i]); i++) p.push(lines[i]);
        const under = i < lines.length && p.length === 1 && lines[i].match(/^ {0,3}(=+|-{2,})\s*$/);
        const kids = inline(p.join("\n").trim());
        if (under) { const h = make(under[1][0] === "=" ? "h1" : "h2", {}, ...kids); h.dataset.to = slug(h.textContent); out.push(h); i++; }
        else if (kids.some(k => typeof k !== "string" || k.trim())) out.push(make("p", {}, ...kids));
      }
    }
    return out;
  }
  let text = source.replace(/\r\n?/g, "\n").replace(/\t/g, "    ").replace(/^\uFEFF?---\n[\s\S]*?\n---(?:\n|$)/, "");
  // comments go, but not inside code blocks
  text = text.split(/(^ {0,3}(?:```|~~~)[\s\S]*?^ {0,3}(?:```|~~~)[ \t]*$)/m).map((x, i) => i % 2 ? x : x.replace(/<!--[\s\S]*?-->/g, "")).join("");
  return blocks(text.split("\n"));
};
