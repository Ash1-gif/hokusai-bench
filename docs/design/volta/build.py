"""Clickable draft of the Volta workspace: writes docs/design/volta/volta.html (one offline file).

It uses the real app files (style.css, volta.css, volta.js); only the events are a scripted example.

  .venv/bin/python docs/design/volta/build.py
"""

import re
from pathlib import Path

HERE = Path(__file__).parent
UI = HERE.parents[2] / "app" / "ui"


def read(name: str) -> str:
    return (UI / name).read_text(encoding="utf-8")


nav = re.search(r'<nav class="side">.*?</nav>', read("index.html"), re.S).group(0)
nav = nav.replace('class="nav active"', 'class="nav"').replace('class="nav" data-page="volta"', 'class="nav active"')
nav = nav.replace('<small id="core-info" class="core-info"></small>',
                  '<small class="core-info"><b>qwen3.6-35b-a3b</b>Example, no model runs</small>')
html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Volta workspace, draft</title>
<style>{read("style.css")}\n{read("volta.css")}</style></head>
<body>{nav}<main><section id="page-volta" class="page active"></section></main>
<script>{read("wave.js")}</script><script>{read("markdown.js")}</script><script>{read("volta.js")}</script><script>{(HERE / "demo.js").read_text(encoding="utf-8")}</script></body></html>"""
(HERE / "volta.html").write_text(html, encoding="utf-8")
