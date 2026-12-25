"""Builds the moving picture of Euler in the README from the design preview: same 3D view, same water, real triangle counts.

  python docs/design/hero.py CHROMIUM docs/images/euler.webp

Needs Pillow and a headless Chromium. The page runs on a simulated clock, so the result does not depend on the machine.
"""

import base64
import io
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

FPS, SECONDS, W, H = 15, 11, 1200, 560
SCRIPT = """
let clock=5000;performance.now=()=>clock;
document.documentElement.dataset.theme='dark';
const out=document.createElement('canvas');out.width=%(W)d;out.height=%(H)d;const c=out.getContext('2d'),frames=[];
const plan=[[0,1],[1.5,2],[3.2,3],[5.1,4],[10.1,1]];let at=-1;
level=1;pos=0;amp=4;kind='Fire engine';swap();set(1);
for(let i=-30;i<%(N)d;i++){const s=i/%(FPS)d,dt=1/%(FPS)d;clock+=dt*1000;
 const now=plan.findLastIndex(p=>p[0]<=s);if(now>at){at=now;if(level!==plan[at][1])set(plan[at][1])}
 wake();spin=0;yaw=.72+TAU*((s+%(SEC)d)%%%(SEC)d)/%(SEC)d;pitch=.36;moved=clock;draw3(clock,dt);const shot=gc;
 if(i>=0){c.fillStyle='#0a1728';c.fillRect(0,0,%(W)d,%(H)d);
  c.fillStyle='#efe3cb';c.beginPath();c.arc(850,232,196,0,TAU);c.fill();
  c.drawImage(shot,850-330,232-235,660,470);}
 wave(clock,dt);
 if(i>=0){c.drawImage(wc,0,%(H)d-wc.height+2);
  const X=$('track').offsetLeft+13+pos*($('track').offsetWidth-26);c.fillStyle='#fff';c.beginPath();c.arc(X,%(H)d-20,14,0,TAU);c.fill();
  c.fillStyle='#fff';c.font='700 92px Inter, sans-serif';c.fillText('Hokusai',56,168);
  c.font='500 30px Inter, sans-serif';c.fillStyle='#a9c7de';c.fillText('Where art meets science.',60,216);
  c.font='600 26px Inter, sans-serif';c.fillStyle='#fff';c.fillText(L[level].n,60,292);
  c.font='400 22px Inter, sans-serif';c.fillStyle='#a9c7de';c.fillText(PARTS.filter(p=>p[9]<=level).length+' parts, '+count(level).toLocaleString('en')+' triangles',60,324);
  frames.push(out.toDataURL('image/webp',.95))}}
document.body.textContent=frames.join('\\n');
}</script></body></html>"""


def main() -> None:
    chromium, target = sys.argv[1], Path(sys.argv[2])
    page = (Path(__file__).parent / "wellen-schieber" / "index.html").read_text(encoding="utf-8")
    page = re.sub(r"(#track\{position:relative;height:)var\(--h,60px\);transition:[^}]*\}", r"\g<1>170px}", page)
    style = (f"#box{{width:{W}px!important;max-width:none!important;padding:0!important;border:0!important;margin:0!important}}#box .pop{{margin:0!important}}"
             "#box .pop section,#box .pop>div{padding:0!important;margin:0!important;border:0!important}.say{display:none!important}"
             "#gl{width:660px!important;height:470px!important}#stage{width:660px!important;max-width:none!important}#tip{display:none!important}</style>")
    page = page.replace("</style>", style, 1)
    start = page.index("let last=performance.now();")
    values = {"W": W, "H": H, "N": FPS * SECONDS, "FPS": FPS, "SEC": SECONDS}
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "hero.html"
        file.write_text(page[:start] + SCRIPT % values, encoding="utf-8")
        dom = subprocess.run([chromium, "--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                              "--force-device-scale-factor=1", f"--window-size={W + 40},900", "--virtual-time-budget=300", "--dump-dom",
                              file.as_uri()], capture_output=True, text=True, timeout=540).stdout
    frames = [Image.open(io.BytesIO(base64.b64decode(d))).convert("RGB") for d in re.findall(r"data:image/webp;base64,([A-Za-z0-9+/=]+)", dom)]
    if len(frames) != FPS * SECONDS:
        sys.exit(f"{len(frames)} statt {FPS * SECONDS} Bilder")
    frames = frames[100:] + frames[:100]  # begin with the breaking wave: some viewers show only the first picture
    frames[0].save(target, save_all=True, append_images=frames[1:], duration=round(1000 / FPS), loop=0, quality=72, method=4)
    print(f"{target}: {len(frames)} Bilder, {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
