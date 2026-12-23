"""The opponent: the usual agent loop. Same model, same complaint, same sandbox. It may search, read, edit, and make the thing again.
agent.py <folder> <model> <even|odd> [limit]"""
import json
import re
import shutil
import sys
import time
from pathlib import Path

import box
import models
from find import bug_dir
from lens import text

OUT, NAME, HALF = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
LIMIT = int(sys.argv[4]) if len(sys.argv) > 4 else 99
STEPS, CTX = 25, 24576


def tool(name, about, **props):
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {
        "type": "object", "properties": {k: {"type": t} for k, t in props.items()}, "required": list(props)}}}


TOOLS = [tool("search", "Search all Python files with a regular expression. Returns file:line: text.", pattern="string"),
         tool("read", "Read lines of a file, at most 120 at once.", file="string", first="integer", last="integer"),
         tool("edit", "Replace a text that occurs exactly once in the file.", file="string", old="string", new="string"),
         tool("run", "Make the thing from the complaint again with the current code and show the result."),
         tool("done", "Finish when the mistake is repaired.")]


def use(d: Path, thing: str, name: str, a: dict) -> str:
    root = d / "src/atelier"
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
    files = "\n".join(f"{f.relative_to(d / 'src/atelier')} ({len(f.read_text().splitlines())} lines)" for f in sorted((d / "src/atelier").rglob("*.py")))
    msgs = [{"role": "system", "content": "You repair bugs in a Python program. Use the tools. Find the cause, make the smallest repair, check it with run, then call done."},
            {"role": "user", "content": f"A user complains: \"{b['sentence']}\"\nThe thing: {b['about']}\nIts input: {b['input'][:500]}\nWhat the program made of it now:\n{text(b['wrong'], 900)}\n\nFiles:\n{files}"}]
    steps = 0
    for steps in range(1, STEPS + 1):
        try:
            c = m.chat(msgs, 900, 0.3, seed=steps, tools=TOOLS)["message"]
        except Exception as exc:  # noqa: BLE001 - context full or broken call ends the attempt
            return {"steps": steps, "end": f"{type(exc).__name__}"}
        calls = c.get("tool_calls") or []
        msgs.append({"role": "assistant", "content": c.get("content") or "", **({"tool_calls": calls} if calls else {})})
        if not calls:
            msgs.append({"role": "user", "content": "Go on with the tools, or call done."})
        for t in calls:
            if t["function"]["name"] == "done":
                return {"steps": steps, "end": "done"}
            try:
                out = use(d, b["thing"], t["function"]["name"], json.loads(t["function"]["arguments"] or "{}"))
            except (KeyError, ValueError, TypeError) as exc:
                out = f"bad call: {exc}"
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
    f = OUT / f"agent-{NAME}-{HALF}.json"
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
    print(NAME, HALF, "repaired completely:", sum(r["all"] for r in rows.values()), "thing right:", sum(r["thing"] for r in rows.values()), "of", len(rows))
