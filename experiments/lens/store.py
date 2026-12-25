"""The ontology: objects, links and a journal of actions, in one SQLite file inside the project (.lens/).

objects  kind       key                       what it is
         thing      "rechnung.txt", "output"  something a person can look at: a written file or what a program printed
         version    hash                      how a thing looked at one time
         run        number                    one start of the program, with command and time
         input      path@hash                 a file the program read
         code       path@hash                 a Python file as it was at that time
         function   path:name@hash            a function as it was at that time
         complaint  number                    what the user said about a thing
         repair     number                    a change to the code, and why
links    version -of-> thing, version -made_by-> run, run -read-> input, run -used-> code, run -ran-> function, function -called-> function,
         function -in-> code,
         function -opened-> input, function -wrote-> version, complaint -about-> version, repair -answers-> complaint, repair -changed-> function
Every link says which run it comes from, so each fact can be traced back.
"""
import hashlib
import json
import sqlite3
import time
from pathlib import Path


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()[:16]


class Store:
    def __init__(self, project: Path):
        self.project = Path(project).resolve()
        self.home = self.project / ".lens"
        (self.home / "blobs").mkdir(parents=True, exist_ok=True)
        (self.home / ".gitignore").write_text("*\n")
        self.db = sqlite3.connect(self.home / "map.db")
        self.db.executescript("""
            create table if not exists object(id integer primary key, kind text, key text, props text, at real, unique(kind, key));
            create table if not exists link(src integer, kind text, dst integer, run integer, props text, unique(src, kind, dst, run));
            create table if not exists journal(id integer primary key, at real, action text, props text);
            create index if not exists link_dst on link(dst, kind);""")

    def blob(self, data: bytes) -> str:
        h = sha(data)
        f = self.home / "blobs" / h
        if not f.exists():
            f.write_bytes(data)
        return h

    def read(self, h: str) -> bytes:
        return (self.home / "blobs" / h).read_bytes()

    def put(self, kind: str, key: str, **props) -> int:
        self.db.execute("insert or ignore into object(kind, key, props, at) values(?,?,?,?)", (kind, key, json.dumps(props, ensure_ascii=False), time.time()))
        i, old = self.db.execute("select id, props from object where kind=? and key=?", (kind, key)).fetchone()
        if props and json.loads(old) != {**json.loads(old), **props}:
            self.db.execute("update object set props=? where id=?", (json.dumps({**json.loads(old), **props}, ensure_ascii=False), i))
        return i

    def link(self, src: int, kind: str, dst: int, run: int = 0, **props) -> None:
        self.db.execute("insert or ignore into link values(?,?,?,?,?)", (src, kind, dst, run, json.dumps(props, ensure_ascii=False)))

    def log(self, action: str, **props) -> None:
        self.db.execute("insert into journal(at, action, props) values(?,?,?)", (time.time(), action, json.dumps(props, ensure_ascii=False)))
        self.db.commit()

    def next(self, kind: str) -> str:
        return str(self.db.execute("select count(*) from object where kind=?", (kind,)).fetchone()[0] + 1)

    def get(self, i: int) -> dict:
        r = self.db.execute("select id, kind, key, props, at from object where id=?", (i,)).fetchone()
        return {"id": r[0], "kind": r[1], "key": r[2], "at": r[4], **json.loads(r[3])}

    def find(self, kind: str, key: str | None = None) -> list[dict]:
        q = "select id from object where kind=?" + (" and key=?" if key is not None else "") + " order by id"
        return [self.get(i) for (i,) in self.db.execute(q, (kind, key) if key is not None else (kind,))]

    def out(self, i: int, kind: str) -> list[dict]:
        return [self.get(j) for (j,) in self.db.execute("select distinct dst from link where src=? and kind=? order by dst", (i, kind))]

    def back(self, i: int, kind: str) -> list[dict]:
        return [self.get(j) for (j,) in self.db.execute("select distinct src from link where dst=? and kind=? order by src", (i, kind))]

    def versions(self, thing: str) -> list[dict]:
        """Oldest first, by the run that made them. The same look can come back, so one version can stand here twice."""
        t = self.find("thing", thing)
        if not t:
            return []
        rows = self.db.execute("select l.src, m.dst from link l join link m on m.src = l.src and m.kind = 'made_by' where l.dst = ? and l.kind = 'of' order by m.dst", (t[0]["id"],)).fetchall()
        return [{**self.get(v), "run": self.get(r)} for v, r in dict.fromkeys(rows)]
