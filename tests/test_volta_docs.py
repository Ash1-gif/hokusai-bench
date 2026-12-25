"""Documents for the preview: only Markdown of the project, local pictures inside, nothing from outside."""

import json

import pytest

from atelier.cli import main
from atelier.volta import docs
from atelier.volta import tools as T


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "p"
    (r / "docs").mkdir(parents=True)
    (r / "docs" / "a b.png").write_bytes(b"\x89PNG")
    (tmp_path / "secret.png").write_bytes(b"secret")
    (tmp_path / "secret.md").write_text("secret")
    (r / "link.md").symlink_to(tmp_path / "secret.md")
    (r / "docs" / "guide.md").write_text("![x](a%20b.png) ![y](../../secret.png) ![z](https://example.org/z.png)", encoding="utf-8")
    (r / "README.md").write_text('# Hä\n<img src="docs/a%20b.png">', encoding="utf-8")
    (r / "app.py").write_text("x = 1")
    return r


def test_docs(root):
    assert [d["name"] for d in docs.docs(root)] == ["README.md", "docs/guide.md"]
    d = docs.read(root, "docs/guide.md")
    assert list(d["pictures"]) == ["a%20b.png"] and d["pictures"]["a%20b.png"].startswith("data:image/png;base64,")
    assert list(docs.read(root, "README.md")["pictures"]) == ["docs/a%20b.png"]
    for name in ("app.py", "../secret.md", "link.md", "none.md"):
        with pytest.raises(T.ToolError):
            docs.read(root, name)


def test_links_and_command(root, monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(docs.webbrowser, "open", opened.append)
    docs.link("https://example.org")
    with pytest.raises(T.ToolError):
        docs.link("file:///etc/passwd")
    assert opened == ["https://example.org"]
    with pytest.raises(SystemExit) as end:
        main(["volta", str(root), "--read=README.md", "--json"])
    assert not end.value.code
    assert json.loads(capsys.readouterr().out)["text"].startswith("# Hä")
