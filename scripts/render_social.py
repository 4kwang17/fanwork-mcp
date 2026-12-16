"""Render docs/social-preview.png (1280x640, GitHub social preview) from the project's own output.

    uv run python scripts/render_social.py      # needs docs/rules-at-a-glance.png (scripts/render_grid.py --out docs/)

The right half is a crop of the real compare_ips grid image; the left half reuses the review
sheet's paper, ink filter and stamps from render.py. Nothing here is drawn by hand.
"""

import asyncio
import sys
from pathlib import Path

from fanwork_mcp import kb, render
from fanwork_mcp.browser import launch

ROOT = Path(__file__).resolve().parents[1]
GRID = ROOT / "docs" / "rules-at-a-glance.png"
OUT = ROOT / "docs" / "social-preview.png"


def page() -> str:
    n_ips = len(kb.load_all())
    stamps = "".join(render._stamp(v, "social" + v, size=104) for v in ("allowed", "conditional", "prohibited", "unspecified"))
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{render.CSS}
html, body {{ width: 1280px; height: 640px; overflow: hidden; background: #e9dfc8; }}
.card {{ position: relative; width: 1280px; height: 640px; overflow: hidden;
  background: repeating-linear-gradient(0deg, transparent 0 33px, rgba(70,110,160,.13) 33px 34px),
              radial-gradient(ellipse at 20% 0%, #fbf7ec 0%, #f2ead8 60%, #e9dfc8 100%); }}
.card:before {{ content: ""; position: absolute; left: 58px; top: 0; bottom: 0; width: 2px; background: rgba(196,66,31,.55); }}
.left {{ position: absolute; left: 92px; top: 66px; width: 560px; }}
h1 {{ font-size: 66px; margin: 0; letter-spacing: -1px; }}
.sub {{ font-size: 25px; margin: 8px 0 0; color: #3a352d; }}
.q {{ font-family: "Nimbus Mono PS", "Courier New", monospace; font-size: 21px; margin: 34px 0 0; line-height: 1.45; color: #1d1b18; }}
.row {{ display: flex; gap: 22px; margin-top: 40px; }}
.foot {{ position: absolute; left: 92px; bottom: 42px; font-family: "Nimbus Mono PS", "Courier New", monospace; font-size: 17px; color: #5b5346; }}
.grid {{ position: absolute; right: -40px; top: 30px; width: 640px; height: 580px; overflow: hidden;
  box-shadow: 0 2px 0 rgba(0,0,0,.08), 0 10px 26px rgba(40,30,10,.22); transform: rotate(1.2deg); background: #f2ead8; }}
.grid img {{ width: 1000px; margin-left: -12px; margin-top: -4px; }}
</style></head><body>{render.INK_FILTER}<div class="card">
<div class="left">
<h1>fanwork-mcp</h1>
<div class="sub cjk">二次創作 · 2차 창작 guideline checker</div>
<div class="q">"May I do <b>this</b> with <b>that IP</b><br>in <b>this region</b>?"<br>A cited verdict per activity,<br>for agents. No LLM inside.</div>
<div class="row">{stamps}</div>
</div>
<div class="foot">{n_ips} JP/KR game &amp; VTuber IPs · JP / KR / GLOBAL · MIT</div>
<div class="grid"><img src="{GRID.as_uri()}"></div>
</div></body></html>"""


async def main() -> None:
    if not GRID.exists():
        sys.exit(f"{GRID} is missing: run scripts/render_grid.py --out docs/ first")
    from playwright.async_api import async_playwright

    html = OUT.with_suffix(".html")
    html.write_text(page(), encoding="utf-8")
    try:
        async with async_playwright() as pw:
            browser = await launch(pw)
            try:
                p = await browser.new_page(viewport={"width": 1280, "height": 640}, device_scale_factor=1)
                await p.goto(html.as_uri())
                await p.evaluate("document.fonts.ready")
                await p.locator(".card").screenshot(path=str(OUT))
            finally:
                await browser.close()
    finally:
        html.unlink(missing_ok=True)
    print(OUT, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    asyncio.run(main())
