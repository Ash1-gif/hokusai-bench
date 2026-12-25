"""Lens: a program that knows how its things came to be.

  python lens.py run app.py              start your program as usual; Lens remembers what it made and how
  python lens.py map                     the clickable map
  python lens.py why abrechnung.txt      where does this thing come from?
  python lens.py check                   after changes to the code: which things look different now, and which change did it? (no AI)
  python lens.py fix "Das stimmt nicht"  find the cause, try out repairs, show the best one; asks before changing your code
  python lens.py undo                    take the last repair back
  python lens.py mcp                     MCP server: other agents can use the map and try out changes
Options: --project FOLDER (default: here), --thing NAME, --model NAME, --yes
"""
import argparse
import difflib
import sys
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "bugmap")]

import page  # noqa: E402
from engine import Engine, sources  # noqa: E402

NAMES = {"output": "Ausgabe"}


def said(thing: str) -> str:
    return NAMES.get(thing, thing)


def few(names: list[str], n: int = 6) -> str:
    return ", ".join(names[:n]) + (f" und {len(names) - n} weitere" if len(names) > n else "")


def diff(a: str, b: str) -> str:
    return "\n".join(x for x in difflib.unified_diff(a.split("\n"), b.split("\n"), lineterm="", n=0) if not x.startswith(("---", "+++", "@@")))


def why(e: Engine, thing: str) -> None:
    vs = e.db.versions(thing)
    if not vs:
        sys.exit(f"„{thing}“ kenne ich nicht. Bekannt: " + ", ".join(said(t["key"]) for t in e.db.find("thing")))
    v = vs[-1]
    run = v["run"]
    print(f"{said(thing)} entstand in Lauf {run['key']}: {' '.join(run['command'])}")
    print("  aus:      ", few(list(run["inputs"])) or "keiner Datei")
    writers = [f for f in e.db.back(v["id"], "wrote")]
    print("  geschrieben von:", ", ".join(f"{f['name']} ({f['file']})" for f in writers) or "unbekannt")
    print("  beteiligt:", few([f["name"] for f in e.db.out(run["id"], "ran")], 12))
    print("  Fassungen:", len(vs))


def check(e: Engine) -> None:
    for x in e.check():
        if x["state"] == "same":
            print(f"gleich      {said(x['thing'])} (Lauf {x['run']})")
        elif x["state"] == "different":
            print(f"VERÄNDERT   {said(x['thing'])} (Lauf {x['run']})\n{diff(x['was'], x['now'])}")
            for b in x["because"]:
                print(f"  wegen {b['file']}, {b['name']}:\n" + diff(b["old"], b["new"]))
        else:
            print(f"unklar      {said(x['thing'])} sieht bei jedem Lauf anders aus, zum Beispiel wegen Uhrzeit oder Zufall")


def write(e: Engine, thing: str, complaint: str, x: dict) -> None:
    db = e.db
    v = db.versions(thing)[-1]
    c = db.put("complaint", db.next("complaint"), text=complaint, thing=thing)
    db.link(c, "about", v["id"])
    path = e.project / x["file"]
    before = path.read_bytes()
    r = db.put("repair", db.next("repair"), file=x["file"], name=x["name"], old=x["old"], new=x["new"], why=x.get("why", ""), before=db.blob(before), after=db.blob(x["code"]))
    db.link(r, "answers", c)
    for f in db.find("function"):
        if f["file"] == x["file"] and f["name"] == x["name"]:
            db.link(r, "changed", f["id"])
    path.write_bytes(x["code"])
    db.log("repair", file=x["file"], name=x["name"], old=x["old"], new=x["new"])
    e.run(v["run"]["command"], db.read(v["run"]["stdin"]))


def fix(e: Engine, a) -> None:
    import models
    from fix import changed, earlier, repair
    things = e.db.find("thing")
    if not things:
        sys.exit("Ich kenne noch kein Ding. Starte dein Programm zuerst einmal mit: lens.py run …")
    thing = a.thing or next((t["key"] for t in things if t["key"] != "output"), "output")
    print(f"Es geht um: {said(thing)}\n")
    before = earlier(e, thing, e.db.versions(thing)[-1]["run"])
    if before:
        print(f"In Lauf {before['run']} sah es noch anders aus. Diese Änderung am Code war es, ohne KI durch Ausprobieren gefunden:")
        for b in before["because"]:
            print(f"  {b['file']}, {b['name']}\n" + diff(b["old"], b["new"]))
        print("Der frühere Stand:\n" + before["look"])
    with models.serve(a.model, 16384, e.db.home) as m:
        got = repair(e, m, thing, a.text, lambda s: print("\r\033[K  " + s, end="", flush=True))
    print("\r\033[K", end="")
    print("Am verdächtigsten:", ", ".join(f"{f['name']} ({f['yes']:.0%})" for f in got["suspects"][:3]))
    if not got["tried"]:
        sys.exit("Keine meiner Reparaturen hat das Ding sinnvoll verändert. Dein Code ist unverändert.")
    x = got["tried"][0]
    print(f"\nMein Vorschlag, {x['file']}, {x['name']}, Zeile {x['line']}: {x['why']}\n- {x['old']}\n+ {x['new']}\n\nDann sieht es so aus:\n{diff(got['case'].now, x['now'])}")
    if x["others"]:
        print(f"Achtung: {x['others']} andere bekannte Dinge ändern sich dadurch auch.")
    if a.yes or (sys.stdin.isatty() and input("\nÜbernehmen? [j/N] ").strip().lower() in ("j", "ja")):
        write(e, thing, a.text, {**x, "code": changed(sources(e.project), x)[x["file"]]})
        print("Übernommen. Zurück geht es mit: lens.py undo")
    else:
        print("Nichts geändert.")


def undo(e: Engine) -> None:
    rs = [r for r in e.db.find("repair") if not r.get("undone")]
    if not rs:
        sys.exit("Es gibt keine Reparatur, die ich zurücknehmen kann.")
    r = rs[-1]
    path = e.project / r["file"]
    now = path.read_bytes()
    if e.db.blob(now) == r["after"]:
        path.write_bytes(e.db.read(r["before"]))
    elif now.decode().count(r["new"]) == 1:  # the file has newer edits: take back only this one line
        path.write_bytes(now.decode().replace(r["new"], r["old"]).encode())
    else:
        sys.exit(f"{r['file']} wurde seitdem geändert, ich fasse es nicht an. Der alte Stand liegt in {e.db.home / 'blobs' / r['before']}.")
    e.db.put("repair", r["key"], undone=True)
    e.db.log("undo", repair=r["key"])
    print(f"Die Reparatur in {r['file']} ist zurückgenommen.")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--project", default=".")
    s = p.add_subparsers(dest="do", required=True)
    s.add_parser("run").add_argument("command", nargs=argparse.REMAINDER)
    s.add_parser("map").add_argument("--no-open", action="store_true")
    s.add_parser("why").add_argument("thing")
    s.add_parser("check")
    f = s.add_parser("fix")
    f.add_argument("text")
    f.add_argument("--thing")
    f.add_argument("--model", default="qwen3.5-9b")
    f.add_argument("--yes", action="store_true")
    s.add_parser("undo")
    s.add_parser("mcp")
    a = p.parse_args()
    if a.do == "mcp":
        import serve
        return serve.build(Path(a.project).resolve()).run()
    e = Engine(Path(a.project))
    if a.do == "run":
        r = e.run(a.command, b"" if sys.stdin.isatty() else sys.stdin.buffer.read())
        print(r["things"].get("output", ""))
        print(f"[Lauf {r['run']}, {r['functions']} Funktionen, Dinge: {', '.join(said(t) for t in r['things'])}]", file=sys.stderr)
    elif a.do == "map":
        to = page.write(e)
        print(to)
        if not a.no_open:
            webbrowser.open(to.as_uri())
    elif a.do == "why":
        why(e, "output" if a.thing == "Ausgabe" else a.thing)
    elif a.do == "check":
        check(e)
    elif a.do == "fix":
        fix(e, a)
    else:
        undo(e)


if __name__ == "__main__":
    main()
