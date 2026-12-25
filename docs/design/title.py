"""Builds the moving title picture of the README: a real order in Volta, played back in the real page.

  python docs/design/title.py EVENTS.jsonl docs/images/hero.webp          the title picture
  python docs/design/title.py EVENTS.jsonl docs/images/volta.webp still NAME   one still picture of the whole window

EVENTS.jsonl is the events.jsonl of a chat, exactly as Volta wrote it. Nothing is added and the waiting is shorter.
Left out are only the three ideas for a next order, because the model wrote them in German here.
Needs Pillow and, for the page, PyGObject with WebKitGTK 4.1 (python3-gobject, webkit2gtk4.1). The water is from docs/images/euler.webp (hero.py).
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parents[2]
UI = ROOT / "app" / "ui"
W, H, NAVY = 1200, 862, (10, 23, 40)
VIEW = (1240, 800)  # size of the page, taken at two pixels per point
SHOT = """
import gi, json, sys
gi.require_version("Gtk", "3.0"); gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, Gtk, WebKit2
url, out, steps, w, h = sys.argv[1], sys.argv[2], json.loads(open(sys.argv[3]).read()), int(sys.argv[4]), int(sys.argv[5])
win = Gtk.OffscreenWindow(); view = WebKit2.WebView(); win.set_default_size(w, h); win.add(view); win.show_all()
def play(i):
    if i == len(steps):
        Gtk.main_quit(); return False
    def taken(v, r):
        v.get_snapshot_finish(r).write_to_png(f"{out}/{i:03}.png"); play(i + 1)
    view.evaluate_javascript(steps[i]["js"], -1, None, None, None, None)
    GLib.timeout_add(steps[i]["wait"], lambda: (view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, 0, None, taken), False)[1])
    return False
view.connect("load-changed", lambda v, e: e == WebKit2.LoadEvent.FINISHED and GLib.timeout_add(900, play, 0))
GLib.timeout_add_seconds(100, Gtk.main_quit); view.load_uri(url); Gtk.main()
"""


def page(name: str) -> str:
    r = lambda f: (UI / f).read_text(encoding="utf-8")  # noqa: E731
    nav = re.search(r'<nav class="side">.*?</nav>', r("index.html"), re.S)[0]
    scripts = "".join(f"<script>{r(f)}</script>" for f in ("wave.js", "makers.js", "math.js", "markdown.js", "volta.js"))
    act = "".join(f'[{json.dumps(s)},{json.dumps(t)}],' for s, t in (("folder", "Folder"), ("unload", "Unload"), ("chat", "New chat")))
    return f"""<!DOCTYPE html><html data-theme="dark"><meta charset="utf-8"><style>{r("style.css")}{r("volta.css")}</style><body>{nav}<main><section id="page-volta" class="page active"></section></main>{scripts}<script>
document.querySelectorAll("nav [aria-current]").forEach(e => e.removeAttribute("aria-current")); document.querySelectorAll("nav .active").forEach(e => e.classList.remove("active"));
const here = document.querySelector('nav [data-page="volta"]'); here?.classList.add("active"); here?.setAttribute("aria-current", "page");
const act = [{act}].map(([s, t]) => {{ const b = document.createElement("button"); b.type = "button"; b.className = "vo-act"; const l = document.createElement("span"); l.textContent = t; b.append(window.voltaSign(s), l); return b; }});
window.v = voltaView(document.querySelector("#page-volta"), {{ notes: true, project: {json.dumps(name)}, send() {{}}, actions: act }});
v.setModels([{{ value: "m", name: "Qwen4 35B A3B", short: "Qwen4 35B A3B", darwin: true, sees: true, thinks: "switch" }}], "m");
</script></body></html>"""


def steps(events: list[dict], still: bool) -> list[dict]:
    """One picture for each thing that happened. Long answers grow in a few pieces, as they do in the app."""
    out, js = [], lambda e: f"v.on({json.dumps(e)});"  # noqa: E731
    if still:
        top = "setTimeout(() => { const s = document.querySelector('.vo-sea'); s.dispatchEvent(new Event('wheel')); s.scrollTo({ top: 0, behavior: 'instant' }); }, 1500);"
        return [{"js": "".join(map(js, events)) + top, "wait": 2600, "show": 1}]
    held, events = "", [e for e in events if e["event"] != "ideas"]
    for e in events:
        kind = e["event"]
        if kind == "say":
            words = e["text"].split(" ")
            for k in (0.35, 0.7) if len(words) > 40 else ():
                out.append({"js": held + js({**e, "text": " ".join(words[:int(len(words) * k)])}), "wait": 160, "show": 260})
                held = ""
            out.append({"js": held + js(e), "wait": 350, "show": 2600 if len(words) > 40 else 700})
        elif kind == "task":
            out.append({"js": held + js(e), "wait": 420, "show": 1300})
        elif kind == "call" or kind == "used":
            out.append({"js": held + js(e), "wait": 420, "show": 420 if kind == "call" else 620})
        else:
            held += js(e)
            continue
        held = ""
    if held:
        out.append({"js": held, "wait": 500, "show": 4200})
    return out


def water() -> Image.Image:
    """The breaking wave of the older title picture, without its sky."""
    old = Image.open(ROOT / "docs/images/euler.webp")
    old.seek(0)
    im = old.convert("RGB").crop((0, 384, 1200, 560))
    mask = Image.new("L", im.size, 0)
    for y in range(im.height):
        for x in range(im.width):
            r, _, b = im.getpixel((x, y))
            if y < 50 and x < 1000 or y < 90 and r > b + 24:
                continue  # the fire engine and the paper-coloured sun behind it
            far = max(abs(a - b) for a, b in zip(im.getpixel((x, y)), NAVY, strict=True))
            mask.putpixel((x, y), min(255, max(0, (far - 10) * 6)))
    ImageDraw.Draw(im).rectangle((1160, 160, 1200, 176), fill=(61, 143, 206))  # flat water in place of the thumb of the slider
    cut = ImageDraw.Draw(mask)
    cut.ellipse((1171, 138, 1204, 172), fill=0)
    cut.rectangle((1160, 160, 1200, 176), fill=255)
    im.putalpha(mask)
    im = im.crop((0, 0, 1200, 174))
    return im


def font(size: int, weight: str) -> ImageFont.FreeTypeFont:
    path = subprocess.run(["fc-match", "-f", "%{file}", f"Inter:style={weight}"], capture_output=True, text=True).stdout
    f = ImageFont.truetype(path, size)
    try:
        f.set_variation_by_name(weight)
    except OSError:
        pass
    return f


def main() -> None:
    events, target, still = Path(sys.argv[1]), Path(sys.argv[2]), "still" in sys.argv[3:]
    plan = steps([json.loads(x) for x in events.read_text(encoding="utf-8").splitlines()], still)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "p.html").write_text(page(sys.argv[4] if still else "time-server"), encoding="utf-8")
        (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        (d / "shot.py").write_text(SHOT, encoding="utf-8")
        subprocess.run(["/usr/bin/python3", str(d / "shot.py"), (d / "p.html").as_uri(), tmp, str(d / "plan.json"), *map(str, VIEW)], check=True, timeout=110)
        shots = [Image.open(f).convert("RGB") for f in sorted(d.glob("0*.png"))]
    if len(shots) != len(plan):
        sys.exit(f"{len(shots)} of {len(plan)} pictures")
    if still:
        shots[0].save(target, quality=86, method=6)
        return print(target, shots[0].size)
    wave, (w, h), top = water(), (1040, round(1040 * VIEW[1] / VIEW[0])), 142
    edge = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(edge).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), 28, fill=255)
    edge, frames = edge.resize((w, h), Image.LANCZOS), []
    big, small = font(76, "Bold"), font(28, "Medium")
    for s in shots:
        f = Image.new("RGB", (W, H), NAVY)
        t = ImageDraw.Draw(f)
        t.text((78, 106), "Hokusai", font=big, fill="#fff", anchor="ls")
        t.text((W - 80, 104), "Local AI that shows its work.", font=small, fill="#a9c7de", anchor="rs")
        t.rounded_rectangle((79, top - 1, 80 + w, top + h), 15, fill=(44, 60, 80))
        f.paste(s.resize((w, h), Image.LANCZOS), (80, top), edge)
        f.paste(wave, (0, H - wave.height), wave)
        frames.append(f)
    frames = frames[-1:] + frames  # begin with the finished order: some viewers show only the first picture
    frames[0].save(target, save_all=True, append_images=frames[1:], duration=[1500, *(p["show"] for p in plan)], loop=0, quality=80, method=4)
    print(f"{target}: {len(frames)} pictures, {sum(p['show'] for p in plan) / 1000:.0f} s, {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
