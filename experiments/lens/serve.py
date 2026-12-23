"""Lens as MCP server: any agent or chat program can ask the map of a program instead of searching through its files.

  python lens.py --project FOLDER mcp        (speaks over standard input and output)

Nothing here changes the project. Programs are only made again in the sandbox, without network; try_change shows what a change would do."""
from pathlib import Path

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP

from engine import Engine, sources
from fix import Case, difference, outcome


def build(project: Path) -> FastMCP:
    server = FastMCP("lens", instructions=(
        "Lens knows how the results of a Python program came to be. Start with things. To find a mistake: trace the wrong thing, look at suspicious functions "
        "with look, then test a repair with try_change before you edit any file."))

    def last(e: Engine, thing: str) -> dict:
        vs = e.db.versions(thing)
        if not vs:
            raise ValueError(f"unknown thing {thing!r}. Known: " + ", ".join(t["key"] for t in e.db.find("thing")))
        return vs[-1]

    def case(e: Engine, thing: str) -> Case:
        run = last(e, thing)["run"]
        code = sources(e.project)
        made, r = e.remake(run, code, trace=True)
        return Case(thing, "", made.get(thing, b"").decode(errors="replace"), "", {p: s.decode() for p, s in code.items()}, r["calls"])

    @server.tool()
    def things() -> str:
        """The results this program has made (files, printed output) and how each was made."""
        e = Engine(project)
        return "\n".join(f"{t['key']}: made by `{' '.join(v['run']['command'])}` from {', '.join(v['run']['inputs']) or 'no files'}"
                         for t in e.db.find("thing") for v in e.db.versions(t["key"])[-1:]) or "nothing recorded yet"

    @server.tool()
    def show(thing: str) -> str:
        """How a thing looks with today's code."""
        e = Engine(project)
        return e.remake(last(e, thing)["run"])[0].get(thing, b"(not made any more)").decode(errors="replace")[:6000]

    @server.tool()
    def trace(thing: str) -> str:
        """All functions that took part in making a thing, with one real call each. Everything else in the project cannot be the cause."""
        c = case(Engine(project), thing)
        return "\n".join(f"{f['file']}, {f['name']}, called {f['count']} times\n{c.samples(f, 1)}" for f in c.fs.values())[:12000]

    @server.tool()
    def look(thing: str, function: str) -> str:
        """The code of one function that took part, with the real values each line set, and some of its real calls."""
        c = case(Engine(project), thing)
        return "\n\n".join(f"{f['file']}, from line {f['lines'][0]}\n{c.view(f)}\nReal calls:\n{c.samples(f)}" for f in c.fs.values() if f["name"] == function) or "this function took no part"

    @server.tool()
    def check() -> str:
        """After changes to the code: which known things look different now, and the smallest code change that causes it. Found by trying out, not guessed."""
        out = []
        for x in Engine(project).check():
            out.append(f"{x['thing']} (run {x['run']}): {x['state']}")
            if x["state"] == "different":
                out += [difference(x["was"], x["now"])] + [f"because of {b['file']}, {b['name']}:\n{difference(b['old'], b['new'])}" for b in x["because"]]
        return "\n".join(out)

    @server.tool()
    def try_change(thing: str, file: str, old: str, new: str) -> str:
        """Try a change without touching the project: replace a text that occurs once in a file, make the thing again, show what is different."""
        e = Engine(project)
        code, v = sources(e.project), last(e, thing)
        if file not in code or code[file].decode().count(old) != 1:
            return "the old text must occur exactly once in a known file"
        now = e.remake(v["run"], code)[0].get(thing, b"").decode(errors="replace")
        others = [x for x in e.latest() if x["id"] != v["id"]]
        got = outcome(e, v["run"], thing, {**code, file: code[file].decode().replace(old, new).encode()}, others)
        if not got:
            return "the program crashes or does not make the thing any more"
        return (difference(now, got["now"]) or "the thing does not change") + f"\nOther known things that look different from their record: {got['others']}"

    return server
