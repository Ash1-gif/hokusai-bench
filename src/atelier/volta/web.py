"""Looking things up on the web for Volta: search, and read one page.

Search asks open interfaces that need no account: Stack Overflow, MDN and Wikipedia, and for packages PyPI, npm and crates.io.
A SearXNG server of the user searches the whole web instead: {"searxng": "https://…"} in <data_dir>/volta/web.json.
Only the search words and the address leave this PC. Addresses inside the own network are refused, also after a redirect.
"""

from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

import httpx

from atelier.volta import tools as T

AGENT = {"User-Agent": "HokusaiVolta/1.0", "Accept-Language": "en,de;q=0.7"}
PART = 8000  # characters of a page at once
BIGGEST = 3_000_000  # bytes
WAIT = 15  # seconds
BODIES = quote("!20aKG._8Oscv*6djsy7SD")  # filter of Stack Exchange: the usual fields and the text

Hit = dict[str, str]


def plain(text: str) -> str:
    """One line without tags."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", text)).split())


# -- safe download ---------------------------------------------------------------------------
def public(host: str, port: int) -> str:
    """An address of this host that lies outside the own network. The download then uses exactly this one."""
    try:
        found = {i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except OSError:
        raise T.ToolError(f"{host} was not found, or there is no internet") from None
    if not found or any(not ipaddress.ip_address(a.split("%")[0]).is_global or ipaddress.ip_address(a.split("%")[0]).is_multicast for a in found):
        raise T.ToolError(f"{host} is inside the own network, Volta does not open it")
    return sorted(found, key=lambda a: ":" in a)[0]


def download(url: str) -> tuple[str, str, str]:
    """(final address, kind, text)"""
    with httpx.Client(timeout=WAIT, follow_redirects=False, trust_env=False) as client:
        for _ in range(6):
            u = urlsplit(url)
            if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
                raise T.ToolError("only plain http and https addresses work")
            ip = public(u.hostname, u.port or (443 if u.scheme == "https" else 80))
            at = f"[{ip}]" if ":" in ip else ip
            target = httpx.URL(url.split("#")[0]).copy_with(host=ip)
            assert at in str(target)
            try:
                with client.stream("GET", target, headers={**AGENT, "Host": u.netloc}, extensions={"sni_hostname": u.hostname}) as r:
                    if r.is_redirect:
                        url = urljoin(url, r.headers.get("location", ""))
                        continue
                    if r.status_code >= 400:
                        raise T.ToolError(f"the page answered with {r.status_code}" + (". It does not let programs in, use another source" if r.status_code in (401, 403, 429) else ""))
                    kind = r.headers.get("content-type", "text/html").split(";")[0].strip().lower()
                    if not (kind.startswith("text/") or kind.endswith(("json", "xml")) or "javascript" in kind):
                        raise T.ToolError(f"this is no text but {kind}")
                    data = b""
                    for piece in r.iter_bytes():
                        data += piece
                        if len(data) > BIGGEST:
                            break
                    return url, kind, data[:BIGGEST].decode(r.charset_encoding or "utf-8", "replace")
            except httpx.HTTPError as exc:
                raise T.ToolError(f"{u.hostname} did not answer: {type(exc).__name__}") from None
            except LookupError:
                raise T.ToolError("the page uses an unknown character set") from None
    raise T.ToolError("too many redirects")


# -- a page as text --------------------------------------------------------------------------
class Page(HTMLParser):
    SKIP = {"script", "style", "nav", "header", "footer", "svg", "noscript", "form", "aside", "template", "button", "iframe"}
    BLOCK = {"p", "div", "section", "article", "main", "ul", "ol", "table", "tr", "pre", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "br", "dt", "dd"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.title, self.skip, self.pre, self.in_title, self.main, self.inside = "", [], 0, False, [], 0

    def put(self, t: str) -> None:
        self.out.append(t)
        if self.inside:
            self.main.append(t)

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag == "title" and not self.title:
            self.in_title = True
        if tag in self.SKIP:
            self.skip.append(tag)
        if self.skip:
            return
        if tag in ("main", "article"):
            self.inside += 1
        if tag == "pre":
            self.pre += 1
            self.put("\n```\n")
        elif tag in self.BLOCK:
            self.put("\n" + ("#" * int(tag[1]) + " " if re.fullmatch(r"h[1-6]", tag) else ""))
        elif tag == "li":
            self.put("\n- ")
        elif tag in ("td", "th"):
            self.put(" | ")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.in_title = False
        if self.skip:
            if tag in self.skip:  # a forgotten end tag inside does not swallow the rest
                del self.skip[self.skip.index(tag):]
            return
        if tag == "pre" and self.pre:
            self.pre -= 1
            self.put("\n```\n")
        elif tag in self.BLOCK:
            self.put("\n")
        if tag in ("main", "article") and self.inside:
            self.inside -= 1

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.put(data if self.pre else re.sub(r"\s+", " ", data))


def text_of(source: str) -> tuple[str, str]:
    p = Page()
    p.feed(source)
    p.close()
    clean = lambda parts: re.sub(r"\n(?:[ \t\r]*\n)+", "\n\n", "".join(parts)).strip()  # noqa: E731
    main, whole = clean(p.main), clean(p.out)
    return " ".join(p.title.split()), main if len(main) > 400 else whole


# -- search ----------------------------------------------------------------------------------
def _json(url: str) -> Any:
    try:
        return json.loads(download(url)[2])
    except ValueError:
        raise T.ToolError("the answer could not be read") from None


def stack(q: str) -> list[Hit]:
    d = _json(f"https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=relevance&site=stackoverflow&pagesize=4&answers=1&q={quote(q)}")
    return [{"title": plain(i["title"]), "url": i["link"], "about": f"Stack Overflow, {i['answer_count']} answers, {i['score']} votes"} for i in d.get("items", [])]


def mdn(q: str) -> list[Hit]:
    d = _json(f"https://developer.mozilla.org/api/v1/search?locale=en-US&q={quote(q)}")
    return [{"title": i["title"], "url": "https://developer.mozilla.org" + i["mdn_url"], "about": "MDN: " + plain(i["summary"])[:160]} for i in d.get("documents", [])[:3]]


def wiki(q: str) -> list[Hit]:
    d = _json(f"https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=3&srsearch={quote(q)}")
    return [{"title": i["title"], "url": "https://en.wikipedia.org/wiki/" + quote(i["title"].replace(" ", "_")), "about": "Wikipedia: " + plain(i["snippet"])[:160]} for i in d["query"]["search"]]


def pypi(q: str) -> list[Hit]:
    d = _json(f"https://pypi.org/pypi/{quote(q.strip().split()[0], safe='')}/json")["info"]
    return [{"title": f"{d['name']} {d['version']}", "url": f"https://pypi.org/project/{d['name']}/", "about": f"PyPI (Python): {d.get('summary') or ''}"[:200]}]


def npm(q: str) -> list[Hit]:
    d = _json(f"https://registry.npmjs.org/-/v1/search?size=3&text={quote(q)}")
    return [{"title": f"{p['name']} {p['version']}", "url": f"https://registry.npmjs.org/{quote(p['name'], safe='@')}/latest", "about": f"npm (Node): {p.get('description') or ''}"[:200]} for p in (o["package"] for o in d["objects"])]


def crates(q: str) -> list[Hit]:
    d = _json(f"https://crates.io/api/v1/crates?per_page=3&q={quote(q)}")
    return [{"title": f"{c['name']} {c.get('max_stable_version') or c['max_version']}", "url": f"https://docs.rs/{c['name']}/latest/{c['name'].replace('-', '_')}/", "about": f"crates.io (Rust): {plain(c.get('description') or '')}"[:200]} for c in d["crates"]]


GROUPS = {"docs": ((stack, "Stack Overflow"), (mdn, "MDN"), (wiki, "Wikipedia")), "packages": ((pypi, "PyPI"), (npm, "npm"), (crates, "crates.io"))}


def own_server(folder: Path) -> str:
    """The SearXNG server of the user, or nothing."""
    try:
        url = str(json.loads((folder / "web.json").read_text(encoding="utf-8")).get("searxng") or "")
    except (OSError, ValueError, AttributeError):
        return ""
    return url.rstrip("/") if url.startswith(("http://", "https://")) else ""


def asked(group: str, server: str = "") -> str:
    """Who gets the search words, for the question to the user."""
    if server and group != "packages":
        return urlsplit(server).netloc
    *some, last = [name for _, name in GROUPS[group]]
    return f"{', '.join(some)} and {last}"


def search(q: str, group: str = "docs", server: str = "") -> tuple[list[Hit], list[str]]:
    """(hits, sources that did not answer)"""
    if server and group != "packages":
        try:  # chosen by the user, so it may also stand in the own network
            r = httpx.get(f"{server}/search", params={"q": q, "format": "json"}, headers=AGENT, timeout=WAIT)
            r.raise_for_status()
            return [{"title": plain(i["title"]), "url": i["url"], "about": plain(i.get("content") or "")[:200]} for i in r.json()["results"][:8]], []
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise T.ToolError(f"the search server did not answer: {type(exc).__name__}") from None
    hits, silent = [], []
    with ThreadPoolExecutor(3) as pool:
        for (_, name), job in [(s, pool.submit(s[0], q)) for s in GROUPS[group]]:
            try:
                hits += job.result()
            except T.ToolError as exc:
                if "404" not in str(exc):  # PyPI has no package of this name
                    silent.append(name)
            except Exception:  # noqa: BLE001 - one changed interface must not end the search
                silent.append(name)
    return hits, silent


def fetch(url: str) -> tuple[str, str]:
    """(title, text of the whole page)"""
    u = urlsplit(url)
    if (u.hostname or "").removeprefix("www.") == "stackoverflow.com" and (m := re.match(r"/(?:questions|q)/(\d+)", u.path)):
        base = f"https://api.stackexchange.com/2.3/questions/{m[1]}"
        q = _json(f"{base}?site=stackoverflow&filter={BODIES}").get("items") or []
        a = _json(f"{base}/answers?site=stackoverflow&filter={BODIES}&order=desc&sort=votes&pagesize=3").get("items") or []
        if not q:
            raise T.ToolError("there is no such question")
        parts = ["# Question\n" + text_of(q[0].get("body") or "")[1]] + [f"# Answer, {x['score']} votes{', accepted' if x.get('is_accepted') else ''}\n{text_of(x.get('body') or '')[1]}" for x in a]
        return plain(q[0]["title"]), "\n\n".join(parts)
    _, kind, body = download(url)
    if "html" in kind or body.lstrip()[:15].lower().startswith(("<!doctype html", "<html")):
        return text_of(body)
    return u.path.rsplit("/", 1)[-1] or u.netloc, body
