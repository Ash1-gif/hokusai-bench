"""The opponent: the usual agent loop. Same model, same complaint, same sandbox. It may search, read, edit, and make the thing again.
agent.py <folder> <model> <even|odd> [limit] [map]
With map: the same agent, but Lens first names the suspicious functions, and the tool look shows a function with the real values of this run."""
import json
import re
import shutil
import sys
import time
from pathlib import Path

import box
import models
from find import bug_dir
from lens import Project, record, samples, suspects, text, view

OUT, NAME, HALF = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
LIMIT = int(sys.argv[4]) if len(sys.argv) > 4 else 99
WITH_MAP = len(sys.argv) > 5 and sys.argv[5] == "map"  # the same agent, but it can also ask the map
STEPS, CTX = 25, 24576


def tool(name, about, **props):
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {
        "type": "object", "properties": {k: {"type": t} for k, t in props.items()}, "required": list(props)}}}


TOOLS = [tool("search", "Search all Python files with a regular expression. Returns file:line: text.", pattern="string"),
         tool("read", "Read lines of a file, at most 120 at once.", file="string", first="integer", last="integer"),
         tool("edit", "Replace a text that occurs exactly once in the file.", file="string", old="string", new="string"),
         tool("run", "Make the thing from the complaint again with the current code and show the result."),
         tool("done", "Finish when the mistake is repaired.")]


LOOK = tool("look", "Show one function that took part in making the thing, with the real values each line set in this run.", function="string")


def use(d: Path, thing: str, name: str, a: dict) -> str:
    root = d / "src/atelier"
    if name == "look":
        p = Project(d, "", "")
        fs = [f for f in record(p, thing)[1] if a["function"] in (f["name"], f["name"].split(".")[-1])]
        return "\n\n".join(f"{f['file']}, from line {f['span'][0]}\n{view(p, f, True)}\nReal calls:\n{samples(f)}" for f in fs[:2]) or "this function took no part"
    if name == "search":
        try:
            rx = re.compile(a["pattern"], re.I)
        except re.error as exc:
            return f"bad pattern: {exc}"
        hits = [f"{f.relative_to(root)}:{i}: {line.strip()[:160]}" for f in sorted(root.rglob("*.py")) for i, line in enumerate(f.read_text().split("\n"), 1) if rx.search(line)]
        return "\n".join(hits[:40]) + (f"\n… {len(hits) - 40} more" if len(hits) > 40 else "") or "nothing found"
    if name == "run":
        r = box.world(d, "all")
        return text(r[thing]) if r and "error" not in r else "The program does not start: " + (r or {}).get("error", "time is up")[-500:]
    path = (root / str(a.get("file", ""))).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        return "no such file"
    if name == "read":
        first = max(1, int(a["first"]))
        lines = path.read_text().split("\n")[first - 1:min(int(a["last"]), first + 119)]
        return "\n".join(f"{first + i}: {x}" for i, x in enumerate(lines)) or "no lines there"
    if name == "edit":
        s = path.read_text()
        if s.count(a["old"]) != 1:
            return f"old occurs {s.count(a['old'])} times, must be 1"
        path.write_text(s.replace(a["old"], a["new"]))
        return "changed"
    return "unknown tool"


def solve(m, b: dict, d: Path) -> dict:
    log = open(OUT / f"talk-{'map-' * WITH_MAP}{NAME}-{HALF}-{b['id']}.txt", "w")  # to check that the opponent is treated fairly
    files = "\n".join(f"{f.relative_to(d / 'src/atelier')} ({len(f.read_text().splitlines())} lines)" for f in sorted((d / "src/atelier").rglob("*.py")))
    msgs = [{"role": "system", "content": "You repair bugs in a Python program. Use the tools. Find the cause, make the smallest repair, check it with run, then call done."},
            {"role": "user", "content": f"A user complains: \"{b['sentence']}\"\nThe thing: {b['about']}\nIts input: {b['input'][:500]}\nWhat the program made of it now:\n{text(b['wrong'], 900)}\n\nFiles:\n{files}"}]
    if WITH_MAP:
        p = Project(d, b["about"], b["input"])
        now, seen = record(p, b["thing"])
        msgs[1]["content"] += ("\n\nOnly these functions took part in making the thing, most suspicious first:\n"
                               + "\n".join(f"{f['name']} in {f['file']}, line {f['span'][0]}" for f in suspects(m, p, b["sentence"], now, seen)[:15])
                               + "\nUse look on them, first ones first, before you search or edit. If an edit does not help, undo it before you try the next.")
    steps = 0
    for steps in range(1, STEPS + 1):
        try:
            c = m.chat(msgs, 900, 0.3, seed=steps, tools=TOOLS + [LOOK] * WITH_MAP)["message"]
        except Exception as exc:  # noqa: BLE001 - context full or broken call ends the attempt
            return {"steps": steps, "end": f"{type(exc).__name__}"}
        calls = c.get("tool_calls") or []
        msgs.append({"role": "assistant", "content": c.get("content") or "", **({"tool_calls": calls} if calls else {})})
        if not calls:
            msgs.append({"role": "user", "content": "Go on with the tools, or call done."})
        for t in calls:
            print(f"[{steps}] {(c.get('content') or '')[:300]}\n  {t['function']['name']} {t['function']['arguments'][:600]}", file=log, flush=True)
            if t["function"]["name"] == "done":
                return {"steps": steps, "end": "done"}
            try:
                out = use(d, b["thing"], t["function"]["name"], json.loads(t["function"]["arguments"] or "{}"))
            except (KeyError, ValueError, TypeError) as exc:
                out = f"bad call: {exc}"
            print("  = " + out[:400].replace("\n", "\n    "), file=log, flush=True)
            msgs.append({"role": "tool", "tool_call_id": t["id"], "content": out[:6000]})
        while sum(len(x["content"]) for x in msgs) > CTX * 2.4:  # forget old results first, as agents do
            old = next((x for x in msgs[2:-2] if x["role"] == "tool" and len(x["content"]) > 60), None)
            if not old:
                break
            old["content"] = "(removed to save space)"
    return {"steps": steps, "end": "steps used up"}


if __name__ == "__main__":
    right = {k: v["output"] for k, v in json.loads((OUT / "right.json").read_text()).items()}
    cases = [b for b in json.loads((OUT / "cases.json").read_text()) if b["id"] % 2 == (HALF == "odd")][:LIMIT]
    kind = "mapagent" if WITH_MAP else "agent"
    f = OUT / f"{kind}-{NAME}-{HALF}.json"
    rows = json.loads(f.read_text()) if f.exists() else {}
    with models.serve(NAME, CTX, OUT) as m:
        for b in cases:
            if str(b["id"]) in rows:
                continue
            d, t0 = bug_dir(b), time.time()
            r = solve(m, b, d)
            after = box.world(d, "all") or {}
            shutil.rmtree(d)
            r.update(seconds=round(time.time() - t0), thing=after.get(b["thing"]) == right[b["thing"]], all=after == right, changed=after != {**right, **{}} and after.get(b["thing"]) != b["wrong"])
            rows[str(b["id"])] = r
            f.write_text(json.dumps(rows, indent=1))
            print(b["id"], b["name"], r, flush=True)
    print(kind, NAME, HALF, "repaired completely:", sum(r["all"] for r in rows.values()), "thing right:", sum(r["thing"] for r in rows.values()), "of", len(rows))
