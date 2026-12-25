// Scripted example for the draft. The project and the bug are real (experiments/lens/demo/kasse_kaputt), the conversation is written by hand.
"use strict";
const FAST = location.hash === "#fast"; // everything at once, for screenshots
const wait = ms => FAST ? null : new Promise(r => setTimeout(r, ms));
let reply, runs = 0, stopped = false;
const DIFF = " def read_amount(text):\n     euros, _, cents = text.partition(\".\")\n-    return int(euros or 0) * 100 + int((cents + \"00\")[:1])\n+    return int(euros or 0) * 100 + int((cents + \"00\")[:2])";
const say = async t => { const w = t.split(" "); for (let i = 1; i <= w.length && !stopped; i++) { view.on({ event: "say", text: w.slice(0, i).join(" ") }); await wait(35); } };
const step = async (e, ms, then) => { if (stopped) return; view.on({ event: "step", state: "run", ...e }); await wait(ms); view.on({ event: "step", state: "ok", ...e, ...then }); };
async function play(text) {
  const n = ++runs, i = k => k + n;
  stopped = false;
  view.on({ event: "task", id: i("t"), text });
  if (n > 1) { await say("This is a draft with one scripted example. In the real app I would start working on that now."); return view.on({ event: "idle" }); }
  await wait(500);
  await say("I run the program first, to see the wrong amount myself.");
  await step({ id: i("r"), kind: "check", title: "app.py", from: [i("t")] }, 900, { state: "bad", sub: "Shows 12,05 €", body: "Ada  Einkauf           12,05 €  für Ada, Ben, Cem\nBen  Internet          30,00 €  für Ada, Ben, Cem\nCem  Pizza             18,09 €  für Ada, Cem" });
  await step({ id: i("a"), kind: "look", title: "ausgaben.csv", from: [i("r")] }, 700, { sub: "Says 12,50, so the input is right", body: "wer;was;betrag;fuer\nAda;Einkauf;12,50;alle\nBen;Internet;30;alle\nCem;Pizza;18,90;Ada+Cem" });
  await step({ id: i("m"), kind: "look", title: "money.py", from: [i("r")] }, 900, { sub: "read_amount keeps one digit of the cents", body: "def read_amount(text):\n    text = text.replace(\"€\", \"\").strip().replace(\",\", \".\")\n    euros, _, cents = text.partition(\".\")\n    return int(euros or 0) * 100 + int((cents + \"00\")[:1])" });
  if (stopped) return view.on({ event: "idle" });
  await say("The file is right, the reading is wrong. read_amount keeps only the first digit after the comma, so 12,50 becomes 12,05. Pizza is wrong for the same reason.");
  view.on({ event: "ask", id: "q", text: "Change one line in money.py?", diff: DIFF });
  const v = FAST ? (document.querySelector(".vo-ask").remove(), "yes") : await new Promise(r => (reply = r));
  if (v === "no" || stopped) { await say("Fine, nothing was changed."); return view.on({ event: "idle" }); }
  await step({ id: i("c"), kind: "change", title: "money.py", from: [i("m"), i("a")] }, 500, { sub: "Keeps both digits", diff: DIFF });
  await step({ id: i("k"), kind: "check", title: "app.py again", from: [i("c")] }, 1000, { sub: "Shows 12,50 € and 18,90 €", body: "Ada  Einkauf           12,50 €  für Ada, Ben, Cem\nBen  Internet          30,00 €  für Ada, Ben, Cem\nCem  Pizza             18,90 €  für Ada, Cem" });
  await say("Fixed. Ada now shows 12,50 € and Cem 18,90 €. I changed one line in money.py. Click it in the map to see why, or to undo it.");
  view.on({ event: "idle" });
}
const view = window.voltaView(document.getElementById("page-volta"), {
  project: "wg-kasse", models: ["qwen3.6-35b-a3b", "qwen4-35b-a3b"], hints: ["Ada paid 12,50 €, not 12,05 €"],
  send(m) {
    if (m.op === "task") play(m.text);
    if (m.op === "answer") reply?.(m.value);
    if (m.op === "stop") { stopped = true; reply?.("no"); document.querySelector(".vo-ask")?.remove(); }
    if (m.op === "undo") { view.on({ event: "step", id: m.id, state: "back", kind: "change", sub: "Undone" }); view.pick(m.id); }
  },
});
if (FAST) play("Ada paid 12,50 €, not 12,05 €").then(() => view.pick("c1"));
if (location.hash === "#ask") play("Ada paid 12,50 €, not 12,05 €");
