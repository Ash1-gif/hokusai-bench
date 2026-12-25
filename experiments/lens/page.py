"""The map as one HTML file: inputs, code, functions and things from left to right. Click something: only what is connected stays bright."""
import html
import json
from pathlib import Path

from engine import Engine

STYLE = """
:root{--bg:#fff;--s2:#f7f8f9;--sunk:#eff1f3;--line:#e6e9ec;--ls:#d5dade;--ink:#15191d;--ink2:#343c44;--muted:#5b656e;--acc:#0b4a7a;--accs:#e3edf5;--good:#1b7f4b;--bad:#b0432b;--bads:#fbe3e1;color-scheme:light}
@media(prefers-color-scheme:dark){:root{--bg:#111418;--s2:#1a1f25;--sunk:#20252c;--line:#242a31;--ls:#38414a;--ink:#eceef0;--ink2:#c7cdd3;--muted:#97a1aa;--acc:#7db8e8;--accs:#1b3145;--good:#5cc48c;--bad:#f0937c;--bads:rgba(255,143,134,.14);color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 Inter,system-ui,"Segoe UI","Noto Sans",sans-serif;color:var(--ink);background:var(--bg)}
header{padding:20px 24px 12px}h1{font-size:20px;margin:0 0 2px;font-weight:650}p{margin:0;color:var(--muted);max-width:72ch}
main{display:flex;align-items:flex-start;border-top:1px solid var(--line)}#map{flex:1;min-width:0;overflow:auto;padding:16px 24px 40px;position:relative}
.cols{display:flex;gap:72px;position:relative;width:max-content}.col{width:210px;display:flex;flex-direction:column;gap:6px;z-index:1}
.col h2{font-size:12.5px;font-weight:600;color:var(--muted);margin:0 0 4px}.file{font-size:12px;color:var(--muted);margin:8px 0 0}
button.n{all:unset;box-sizing:border-box;width:100%;cursor:pointer;background:var(--s2);border:1px solid var(--line);border-radius:8px;padding:6px 10px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;transition:opacity .15s}
button.n:hover{border-color:var(--ls)}button.n:focus-visible{outline:2px solid var(--acc);outline-offset:1px}button.n.on{border-color:var(--acc);background:var(--accs)}button.n.bad{border-color:var(--bad);background:var(--bads)}
button.n small{color:var(--muted)}.dim{opacity:.22}svg{position:absolute;inset:0;pointer-events:none;overflow:visible}path{fill:none;stroke:var(--ls);stroke-width:1.2}path.on{stroke:var(--acc);stroke-width:2}path.dim{opacity:.12}
aside{width:380px;flex:none;border-left:1px solid var(--line);padding:16px 20px;position:sticky;top:0;max-height:100vh;overflow:auto}aside h3{margin:0 0 2px;font-size:16px;overflow-wrap:anywhere}aside h4{margin:16px 0 4px;font-size:12.5px;color:var(--muted);font-weight:600}
pre{margin:0;background:var(--sunk);border-radius:8px;padding:8px 10px;font:12px/1.5 ui-monospace,"JetBrains Mono",monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:320px;overflow:auto}
.v{display:block;width:100%}@media(max-width:900px){main{flex-direction:column}aside{width:100%;border-left:0;border-top:1px solid var(--line);position:static;max-height:none}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
"""
SCRIPT = """
const D=JSON.parse(document.getElementById('data').textContent),N=new Map(D.nodes.map(n=>[n.id,n]));let picked=null;
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
const svg=document.querySelector('svg'),cols=document.querySelector('.cols');
function draw(){svg.innerHTML='';const r=cols.getBoundingClientRect();svg.setAttribute('width',r.width);svg.setAttribute('height',r.height);
 for(const l of D.links){const a=document.getElementById('n'+l.a),b=document.getElementById('n'+l.b);if(!a||!b)continue;const p=a.getBoundingClientRect(),q=b.getBoundingClientRect();
  let x1=p.right-r.left,y1=p.top+p.height/2-r.top,x2=q.left-r.left,y2=q.top+q.height/2-r.top,d;
  if(Math.abs(p.left-q.left)<20){x1=p.left-r.left;x2=q.left-r.left;const k=18+Math.min(34,Math.abs(y2-y1)/6);d=`M${x1} ${y1}C${x1-k} ${y1} ${x2-k} ${y2} ${x2} ${y2}`}else{const m=(x1+x2)/2;d=`M${x1} ${y1}C${m} ${y1} ${m} ${y2} ${x2} ${y2}`}
  const e=document.createElementNS('http://www.w3.org/2000/svg','path');e.setAttribute('d',d);e.dataset.a=l.a;e.dataset.b=l.b;svg.append(e)}mark()}
const go=(s,id,from,to,ok)=>{const t=[id],seen=new Set([id]);while(t.length){const x=t.pop();for(const l of D.links)if(l[from]===x&&!seen.has(l[to])&&ok(l)){seen.add(l[to]);s.add(l[to]);t.push(l[to])}}};
const K=id=>N.get(id).col,call=l=>K(l.a)==='f'&&K(l.b)==='f';
function reach(id){const s=new Set([id]);if(K(id)==='f'){go(s,id,'a','b',call);go(s,id,'b','a',call);for(const l of D.links)if(!call(l)){if(s.has(l.b)&&K(l.a)==='i')s.add(l.a);if(s.has(l.a)&&K(l.b)==='t')s.add(l.b)}}
 else if(K(id)==='t'){for(const l of D.links)if(l.b===id){s.add(l.a);go(s,l.a,'a','b',call)}for(const l of D.links)if(K(l.a)==='i'&&s.has(l.b))s.add(l.a)}
 else{for(const l of D.links)if(l.a===id){s.add(l.b);go(s,l.b,'b','a',call)}for(const l of D.links)if(K(l.b)==='t'&&s.has(l.a))s.add(l.b)}return s}
function mark(){const s=picked==null?null:reach(picked);document.querySelectorAll('button.n').forEach(b=>{const i=+b.id.slice(1);b.classList.toggle('dim',!!s&&!s.has(i));b.classList.toggle('on',i===picked);b.setAttribute('aria-pressed',i===picked)});
 document.querySelectorAll('path').forEach(p=>{const on=s&&s.has(+p.dataset.a)&&s.has(+p.dataset.b);p.classList.toggle('on',!!on);p.classList.toggle('dim',!!s&&!on)})}
function show(id){picked=picked===id?null:id;const a=document.querySelector('aside');a.innerHTML='';if(picked==null){a.append(el('p','','Klick auf etwas in der Landkarte. Hervorgehoben bleibt alles, was damit zusammenhängt.'));return mark()}
 const n=N.get(id);a.append(el('h3','',n.title),el('p','',n.kind));for(const[k,v]of n.facts){a.append(el('h4','',k));a.append(el('pre','',v))}mark()}
document.querySelectorAll('button.n').forEach(b=>b.addEventListener('click',()=>show(+b.id.slice(1))));addEventListener('resize',draw);draw();if(D.first)show(D.first)
"""


def build(e: Engine, run_key: str | None = None) -> str:
    db = e.db
    run = (db.find("run", run_key) if run_key else db.find("run"))[-1]
    nodes, links, cols = [], [], {"Eingaben": [], "Funktionen": [], "Dinge": []}
    fs = db.out(run["id"], "ran")
    ids = {f["id"] for f in fs}
    called = db.db.execute("select src, dst from link where kind='called' and run=?", (run["id"],)).fetchall()
    order: dict = {}
    for f in fs:
        order.setdefault(f["file"], []).append(f)
    for i in db.out(run["id"], "read"):
        nodes.append({"id": i["id"], "col": "i", "title": i["path"], "kind": "Eingabe, vom Programm gelesen", "facts": [["Inhalt in diesem Lauf", db.read(i["hash"]).decode(errors="replace")[:3000]]]})
        cols["Eingaben"].append((None, i["id"], i["path"], ""))
        links += [{"a": i["id"], "b": f["id"]} for f in db.back(i["id"], "opened") if f["id"] in ids]
    for file, group in order.items():
        for f in group:
            x = f["example"]
            times = db.db.execute("select props from link where src=? and kind='ran' and dst=? and run=?", (run["id"], f["id"], run["id"])).fetchone()
            nodes.append({"id": f["id"], "col": "f", "title": f["name"], "kind": f"Funktion in {file}, Zeile {f['line']}", "facts": [
                *([["Beschreibung", f["doc"]]] if f.get("doc") else []), ["Echtes Beispiel: hinein", "\n".join(f"{k} = {v}" for k, v in x["in"].items()) or "nichts"], ["Echtes Beispiel: heraus", x["out"]],
                ["So oft gelaufen", str(json.loads(times[0]).get("times", 1))]]})
            cols["Funktionen"].append((file, f["id"], f["name"], ""))
    links += [{"a": a, "b": b} for a, b in called if a in ids and b in ids]
    seen = set()
    for v in db.back(run["id"], "made_by"):
        t = db.find("thing", v["thing"])[0]
        if t["id"] in seen:
            continue
        seen.add(t["id"])
        says = [c for w in db.back(t["id"], "of") for c in db.back(w["id"], "about")]
        fixes = [r for c in says for r in db.back(c["id"], "answers")]
        name = "Ausgabe" if v["thing"] == "output" else v["thing"]
        nodes.append({"id": t["id"], "col": "t", "title": name, "kind": "Ding, das man ansehen kann", "facts": [["So sieht es aus", db.read(v["hash"]).decode(errors="replace")[:4000]],
                      ["Entstanden durch", "Lauf " + run["key"] + ": " + " ".join(run["command"])], ["Fassungen bisher", str(len(db.versions(v["thing"])))],
                      *[["Beschwerde", c["text"]] for c in says], *[["Reparatur", f"{r['file']}, {r['name']}\n- {r['old']}\n+ {r['new']}"] for r in fixes]]})
        cols["Dinge"].append((None, t["id"], name, "bad" if len(says) > len(fixes) else ""))
        links += [{"a": f["id"], "b": t["id"]} for f in db.back(v["id"], "wrote") if f["id"] in ids]
    body = ""
    for title, items in cols.items():
        body += f'<div class="col"><h2>{title}</h2>'
        last = None
        for file, i, name, cls in items:
            if file and file != last:
                body += f'<div class="file">{html.escape(file)}</div>'
                last = file
            body += f'<button class="n {cls}" id="n{i}" title="{html.escape(name)}">{html.escape(name)}</button>'
        body += "</div>"
    data = json.dumps({"nodes": nodes, "links": links, "first": None}, ensure_ascii=False).replace("</", "<\\/")
    return (f'<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Landkarte {html.escape(e.project.name)}</title><style>{STYLE}</style></head><body>'
            f'<header><h1>Landkarte: {html.escape(e.project.name)}</h1><p>Was beim Lauf „{html.escape(" ".join(run["command"]))}“ wirklich passiert ist: woraus die Dinge entstanden sind und welche Funktionen beteiligt waren.</p></header>'
            f'<main><div id="map"><div class="cols"><svg aria-hidden="true"></svg>{body}</div></div><aside aria-live="polite"><p>Klick auf etwas in der Landkarte. Hervorgehoben bleibt alles, was damit zusammenhängt.</p></aside></main>'
            f'<script type="application/json" id="data">{data}</script><script>{SCRIPT}</script></body></html>')


def write(e: Engine, to: Path | None = None) -> Path:
    to = to or e.db.home / "map.html"
    to.write_text(build(e), encoding="utf-8")
    return to
