"""Vernissage styling. One set of color tokens per theme (light and dark), system fonts only (offline).

Every color goes through a token, so text keeps its contrast in both themes. Works always sit on a
light mat, because pixel art is drawn for a light background. The live duel and the Bestiarium use these tokens too.
"""

CSS = r"""
:root{
  color-scheme: light;
  --bg:#ffffff; --surface:#ffffff; --surface2:#f4f6f7; --line:#e6e9ec;
  --ink:#15191d; --ink2:#4d565f; --muted:#66707a;
  --accent:#0b4a7a; --accent-ink:#ffffff; --accent-soft:#e8f0f6; --pixel-shadow:#9dbdd6;
  --track:#eff1f3; --good:#1b7f4b; --bad:#b0432b; --warn-bg:#fdf6e3; --warn-line:#c08a1a;
  --frame:#d5dade; --mat1:#eceff1; --mat2:#f7f8f9; --shadow:none;
}
@media (prefers-color-scheme: dark){
  :root{
    color-scheme: dark;
    --bg:#111418; --surface:#111418; --surface2:#1a1e24; --line:#2a3138;
    --ink:#eceef0; --ink2:#a9b1b9; --muted:#8b949d;
    --accent:#7db8e8; --accent-ink:#0c1218; --accent-soft:#1c2f3f; --pixel-shadow:#2f5f86;
    --track:#242a31; --good:#5cc48c; --bad:#f0937c; --warn-bg:#2d2616; --warn-line:#c99a3a;
    --frame:#3a434c; --mat1:#dfe3e6; --mat2:#eceff1; --shadow:none;
  }
}

*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font:15px/1.55 Inter,"Inter Variable",system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif}
a{color:var(--accent)}
code{font-size:.9em;background:var(--surface2);padding:1px 5px;border-radius:4px}
section,header,footer{max-width:1080px;margin:0 auto;padding:20px 24px}
section > h2{margin:28px 0 6px;font-size:20px;line-height:26px;font-weight:600;letter-spacing:-.012em}
h3{margin:0}
.langswitch{max-width:1080px;margin:0 auto;padding:12px 24px 0;text-align:right;font-size:13px;color:var(--muted)}
.langswitch b{color:var(--ink)}
.hero{padding-top:28px}
.hero h1{font-size:30px;line-height:37px;font-weight:600;letter-spacing:-.02em;margin:0;max-width:26ch;text-wrap:balance}
.kind{color:var(--accent);font-weight:500;margin-bottom:4px}
.sub{color:var(--ink2);margin:.5em 0 0}
.badges{margin-top:12px;display:flex;gap:8px;flex-wrap:wrap}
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

/* score rows: one line per artist, the parts on click */
.cards{border-top:1px solid var(--line);margin-top:20px}
.card{border-bottom:1px solid var(--line)}
.card summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:72px minmax(0,1.1fr) minmax(0,1.3fr) 128px;
  gap:20px;align-items:center;padding:14px 0}
.card summary::-webkit-details-marker{display:none}
.card summary:hover .who b{color:var(--accent)}
.cardimg{width:72px;height:72px;display:block;image-rendering:pixelated;border-radius:8px;background:var(--mat2)}
.cardimg.none{background:var(--surface2)}
.who b{display:block;font-size:17px;line-height:24px;font-weight:600;overflow-wrap:anywhere}
.track{display:block;height:10px;background:var(--track);border-radius:5px;overflow:hidden}
.fill{display:block;height:100%;background:var(--accent);border-radius:5px}
.scoreline{text-align:right}
.scoreline .big{display:block;font-size:30px;font-weight:600;line-height:34px;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.scoreline .tier{color:var(--ink2);font-size:13px}
.parts{padding:0 0 18px 92px}
.bars{margin:0 0 12px;display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:8px 40px}
.card > .caution.small{margin:0 0 16px 92px}
@media (max-width:680px){
  .card summary{grid-template-columns:56px minmax(0,1fr) auto;gap:12px} .card summary > .track{display:none}
  table.works.single tbody{grid-template-columns:1fr 1fr}
  .cardimg{width:56px;height:56px} .parts{padding-left:0} .card > .caution.small{margin-left:0}
}
.abar{display:grid;grid-template-columns:5.6rem 1fr 2.2rem;align-items:center;gap:8px;font-size:13px}
.abar .bl{color:var(--ink2)}
.abar .track{height:6px}
.abar .bv{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.abar .bt{grid-column:2 / span 2;font-size:12px}
.facts{font-size:13px;color:var(--muted)}

/* tables */
.tablewrap{overflow-x:auto;border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin-top:12px}
table{border-collapse:collapse;width:100%;font-size:13.5px;color:var(--ink)}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
thead th{font-weight:500;color:var(--muted);white-space:nowrap}
tbody tr:last-child td,tbody tr:last-child th{border-bottom:0}
td{font-variant-numeric:tabular-nums}

/* works: sprite comparison */
table.works{width:auto;min-width:100%}
table.works td{text-align:center;vertical-align:top;min-width:170px;padding:14px 10px}
table.works th.task{text-align:left;white-space:nowrap;width:1%;color:var(--ink);font-weight:600;padding-top:14px}
table.works img,.noimg{width:144px;height:144px;display:block;margin:0 auto 10px;border-radius:4px}
table.works img{image-rendering:pixelated;background:var(--mat2)}
.noimg{display:grid;place-items:center;background:var(--surface2);color:var(--muted);font-size:13px}
/* one artist: nothing to compare side by side, so the works hang as a gallery */
table.works.single,table.works.single tbody,table.works.single td,table.works.single th{display:block}
table.works.single thead{display:none}
table.works.single tbody{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:28px 20px;padding:20px 0}
table.works.single tr{display:flex;flex-direction:column}
table.works.single td{order:-1;border:0;padding:0;min-width:0;text-align:left}
table.works.single th.task{border:0;padding:4px 0 0;width:auto;white-space:normal;font-weight:400;font-size:12.5px;color:var(--muted)}
table.works.single img,table.works.single .noimg{width:100%;height:auto;aspect-ratio:1;margin:0 0 10px}
.wname{font-weight:600}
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
details.more{max-width:1080px;margin:24px auto;padding:0 24px}
details.more > summary{cursor:pointer;font-weight:700;padding:12px 0;
  border-bottom:1px solid var(--line);list-style-position:inside}
details.more[open] > summary{margin-bottom:8px}
details.more section{padding-left:0;padding-right:0}

/* gallery wall (runs without sprites) */
.wall{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:28px}
.artist{border-top:1px solid var(--line);padding-top:16px}
.meta,.dev{color:var(--ink2);font-size:13px;margin-bottom:10px}
.frames{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-end}
.frame{margin:0;padding:12px;border-radius:4px;background:var(--mat2)}
.frame img{display:block;width:128px;height:128px;image-rendering:pixelated}
.frame figcaption{font-size:11px;color:#3b3f4c;margin-top:6px;max-width:128px}
.frame.empty div{width:128px;height:128px;display:grid;place-items:center;color:#6b6f7b;font-size:13px}
.plate{display:inline-grid;gap:2px;margin-top:14px;min-width:240px;background:var(--surface2);
  padding:8px 14px;border-radius:8px;font-size:13px;text-align:left}
.plate div{display:flex;justify-content:space-between;gap:16px}
.plate span{color:var(--ink2)}

/* charts */
.chart{margin:16px 0 28px}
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
