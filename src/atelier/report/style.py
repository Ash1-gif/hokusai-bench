"""Vernissage styling. One set of color tokens per theme (light and dark), system fonts only (offline).

Every color goes through a token, so text keeps its contrast in both themes. Sprites always sit on a
light checkered mat, because pixel art is drawn for a light background.
"""

CSS = r"""
:root{
  color-scheme: light;
  --bg:#f5f3ee; --surface:#ffffff; --surface2:#f0ede6; --line:#e1dcd1;
  --ink:#1c1e26; --ink2:#454a57; --muted:#646a77;
  --accent:#2f5fd0; --accent-ink:#ffffff; --accent-soft:#e6edfb; --pixel-shadow:#9fb6ee;
  --track:#e7e3da; --good:#1d7a44; --bad:#b3261e; --warn-bg:#fff5d9; --warn-line:#d29a1c;
  --frame:#3b2f2a; --mat1:#ece8df; --mat2:#f8f6f1; --shadow:0 1px 2px rgba(20,20,30,.06),0 4px 14px rgba(20,20,30,.06);
}
@media (prefers-color-scheme: dark){
  :root{
    color-scheme: dark;
    --bg:#14151b; --surface:#1d1f27; --surface2:#262935; --line:#333746;
    --ink:#eceef4; --ink2:#c4c8d4; --muted:#9ca1b0;
    --accent:#7d9fff; --accent-ink:#0f1220; --accent-soft:#25304f; --pixel-shadow:#3f5aa8;
    --track:#323646; --good:#62d394; --bad:#ff8f86; --warn-bg:#3a3017; --warn-line:#d8a537;
    --frame:#0b0b0f; --mat1:#e7e3da; --mat2:#f6f4ef; --shadow:0 1px 2px rgba(0,0,0,.4),0 6px 18px rgba(0,0,0,.3);
  }
}
.pixeltext rect[fill="#1a1c2c"]{fill:var(--ink)}
.pixeltext rect[fill="#73eff7"]{fill:var(--pixel-shadow)}

*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif}
a{color:var(--accent)}
code{font-size:.9em;background:var(--surface2);padding:1px 5px;border-radius:4px}
section,header,footer{max-width:1180px;margin:0 auto;padding:20px 24px}
section > h2{margin:18px 0 6px}
h2 .pixeltext{display:block;height:auto;max-width:100%}
h3{margin:0}
.langswitch{max-width:1180px;margin:0 auto;padding:12px 24px 0;text-align:right;font-size:13px;color:var(--muted)}
.langswitch b{color:var(--ink)}
.hero{padding-top:28px;text-align:center}
.hero .pixeltext{max-width:100%;height:auto}
.sub{color:var(--ink2);margin:.5em 0 0}
.badges{margin-top:12px;display:flex;gap:8px;justify-content:center;flex-wrap:wrap}
.badge{font-size:13px;padding:3px 10px;border-radius:999px;border:1px solid var(--line);background:var(--surface)}
.badge.ok{color:var(--good)} .badge.warn{color:var(--ink);border-color:var(--warn-line)}
.lead{max-width:62rem;color:var(--ink2);margin:0 0 14px}
.hint{color:var(--muted);font-size:13px;margin-top:8px}
.sd{color:var(--muted);font-size:12px}
.muted{color:var(--muted)}
.good{color:var(--good);font-weight:600} .bad{color:var(--bad);font-weight:600}
.warn{color:var(--bad)}
.det{color:var(--ink2);font-size:12.5px}

/* notes and cautions */
.notes{padding-top:8px}
.notes h2{font-size:1rem;margin:0 0 6px}
.notes ul,.caution{background:var(--warn-bg);border-left:4px solid var(--warn-line);border-radius:6px;
  color:var(--ink);margin:0;padding:10px 14px 10px 30px;max-width:62rem}
.caution{padding:10px 14px}
.caution.small{font-size:12px;padding:4px 8px;margin-top:8px}

/* score cards */
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:18px;margin-top:8px}
.card{position:relative;background:var(--surface);border:1px solid var(--line);border-radius:14px;
  padding:18px 18px 14px;box-shadow:var(--shadow)}
.card .rank{position:absolute;top:-11px;left:14px;background:var(--accent);color:var(--accent-ink);
  font-weight:700;font-size:13px;border-radius:999px;padding:2px 10px}
.card h3{font-size:1.05rem;padding-right:96px;word-break:break-word;margin-top:4px}
.card > .sd{padding-right:96px;display:block}
.card .cardimg{position:absolute;top:16px;right:16px;width:80px;height:80px;image-rendering:pixelated;
  border-radius:8px;border:1px solid var(--line);
  background:repeating-conic-gradient(var(--mat1) 0 25%,var(--mat2) 0 50%) 0 0/10px 10px}
.scoreline{display:flex;align-items:baseline;gap:8px;margin:14px 0 4px;flex-wrap:wrap}
.scoreline .big{font-size:44px;font-weight:800;line-height:1;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.scoreline .of{color:var(--muted);font-size:14px}
.scoreline .tier{margin-left:auto;background:var(--accent-soft);color:var(--ink);font-weight:700;font-size:12px;
  letter-spacing:.04em;text-transform:uppercase;padding:3px 10px;border-radius:999px}
.scoreline .tier.prelim{background:transparent;border:1px dashed var(--muted);font-weight:600}
.bars{margin:12px 0 10px;display:grid;gap:6px}
.abar{display:grid;grid-template-columns:5.6rem 1fr 2.2rem;align-items:center;gap:8px;font-size:13px}
.abar .bl{color:var(--ink2)}
.abar .track{height:8px;background:var(--track);border-radius:999px;overflow:hidden}
.abar .fill{display:block;height:100%;background:var(--accent);border-radius:999px}
.abar .bv{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.abar .bt{grid-column:2 / span 2;font-size:12px}
.facts{font-size:13px;color:var(--ink2);border-top:1px solid var(--line);padding-top:10px}

/* tables */
.tablewrap{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:12px;box-shadow:var(--shadow)}
table{border-collapse:collapse;width:100%;font-size:13.5px;color:var(--ink)}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
thead th{background:var(--surface2);font-weight:600;color:var(--ink2);white-space:nowrap}
tbody tr:last-child td,tbody tr:last-child th{border-bottom:0}
td{font-variant-numeric:tabular-nums}

/* works: sprite comparison */
table.works{width:auto;min-width:100%}
table.works td{text-align:center;vertical-align:top;min-width:170px;padding:14px 10px}
table.works th.task{text-align:left;white-space:nowrap;width:1%;color:var(--ink);font-weight:600;padding-top:14px}
table.works img,.noimg{width:128px;height:128px;display:block;margin:0 auto 8px;border-radius:10px}
table.works img{image-rendering:pixelated;border:6px solid var(--frame);
  background:repeating-conic-gradient(var(--mat1) 0 25%,var(--mat2) 0 50%) 0 0/16px 16px}
.noimg{display:grid;place-items:center;border:2px dashed var(--line);color:var(--muted);font-size:13px}
.wname{font-weight:700}
.jury{font-size:12px;color:var(--ink2);margin-top:2px}
img.thumb{image-rendering:pixelated;border-radius:6px;
  background:repeating-conic-gradient(var(--mat1) 0 25%,var(--mat2) 0 50%) 0 0/8px 8px}

/* task matrix (cell colors are set inline from one blue ramp, text color included) */
table.matrix td{text-align:center;border:2px solid var(--surface);font-weight:600;min-width:90px}
table.matrix td.tname{text-align:left;font-weight:400}
table.matrix td.muted{font-weight:400}
table.matrix tr.area th{background:var(--surface2);color:var(--ink);font-weight:700;padding-top:10px}
table.matrix tr.area th .sd{font-weight:400;margin-left:6px}

/* explanation and details */
.explain{color:var(--ink2)}
.explain ul{max-width:62rem;padding-left:20px}
.explain p{max-width:62rem}
details.more{max-width:1180px;margin:24px auto;padding:0 24px}
details.more > summary{cursor:pointer;font-weight:700;padding:12px 16px;background:var(--surface);
  border:1px solid var(--line);border-radius:12px;box-shadow:var(--shadow);list-style-position:inside}
details.more[open] > summary{margin-bottom:8px}
details.more section{padding-left:0;padding-right:0}

/* gallery wall (runs without sprites) */
.wall{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:28px}
.artist{text-align:center;background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:var(--shadow)}
.artist h3 .pixeltext{max-width:100%;height:auto}
.meta,.dev{color:var(--ink2);font-size:13px;margin-bottom:10px}
.frames{display:flex;gap:14px;justify-content:center;flex-wrap:wrap;align-items:flex-end}
.frame{margin:0;padding:12px;border:8px solid var(--frame);border-radius:4px;
  background:repeating-conic-gradient(var(--mat1) 0 25%,var(--mat2) 0 50%) 0 0/16px 16px}
.frame img{display:block;width:128px;height:128px;image-rendering:pixelated}
.frame figcaption{font-size:11px;color:#3b3f4c;margin-top:6px;max-width:128px}
.frame.empty div{width:128px;height:128px;display:grid;place-items:center;color:#6b6f7b;font-size:13px}
.plate{display:inline-grid;gap:2px;margin-top:14px;min-width:240px;background:var(--surface2);
  padding:8px 14px;border-radius:8px;font-size:13px;text-align:left}
.plate div{display:flex;justify-content:space-between;gap:16px}
.plate span{color:var(--ink2)}

/* charts */
.chart{margin:0 0 24px;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.chart figcaption{font-weight:600;margin-bottom:6px}
.chart svg{width:100%;max-width:820px;height:auto}
.chart .lbl{font-size:12.5px;fill:var(--ink)} .chart .val{font-size:12px;fill:var(--ink2)}
.chart .bar rect:first-of-type{fill:var(--accent)} .chart .hit{fill:transparent}
.chart .bar:hover rect:first-of-type{fill:var(--ink)}

/* raw data */
.answer{border-bottom:1px solid var(--line);padding:6px 0}
.answer summary{cursor:pointer;font-size:13.5px}
.answer pre,.think pre{white-space:pre-wrap;background:var(--surface2);color:var(--ink);padding:10px;border-radius:6px;
  font-size:12.5px;max-height:420px;overflow:auto}
.trace{font-size:12.5px}
dl{display:grid;grid-template-columns:140px 1fr;gap:4px 14px;font-size:13.5px} dt{color:var(--ink2)} dd{margin:0}
.plain{padding-left:18px}
footer{color:var(--muted);font-size:12px;text-align:center;padding-bottom:40px}
"""
