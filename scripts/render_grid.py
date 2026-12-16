"""Render the 二次創作ルール早見表 (rules-at-a-glance) grid through a real MCP stdio call to compare_ips.

    uv run python scripts/render_grid.py                  # -> renders/ (gitignored)
    uv run python scripts/render_grid.py --out docs/      # integrator only, from the corrected KB

Writes rules-at-a-glance.png and rules-at-a-glance.json, then measures the page the server
rendered (size, displayed height and smallest stamp at 830 px display width, whether the
sideways legend lines fit the strip) and checks that every headline number printed on the page
equals the count in the JSON. The server's full-colour PNG is reduced to a 256-colour palette
with ffmpeg (palettegen/paletteuse, no dithering) to keep the README image small; --no-palette
keeps it as rendered.

The SDK's stdio_client passes only a few safe variables (HOME, PATH, ...) to the server, so
FANWORK_CACHE_DIR and FANWORK_CHROME are forwarded explicitly (FANWORK_TODAY too, for a date
pin; nothing on this branch reads it). Until server.py registers compare_ips itself, the server
is started with compare.register() applied.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import struct
import sys
import tempfile
import time
from pathlib import Path

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]
FORWARD_ENV = ("FANWORK_TODAY", "FANWORK_CACHE_DIR", "FANWORK_CHROME")
DISPLAY_W = 830  # README column width the hero is judged at
SERVER = ["-m", "fanwork_mcp.server"]
SERVER_WITH_COMPARE = ["-c", "import fanwork_mcp.server as s, fanwork_mcp.compare as c; c.register(s.mcp); s.main()"]


def server_env() -> dict[str, str]:
    return {k: os.environ[k] for k in FORWARD_ENV if os.environ.get(k)}


async def call_compare(out: Path) -> tuple[dict, float]:
    for args in (SERVER, SERVER_WITH_COMPARE):
        params = StdioServerParameters(command=sys.executable, args=args, env=server_env())
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                if "compare_ips" not in {t.name for t in (await session.list_tools()).tools}:
                    continue
                t0 = time.perf_counter()
                result = await session.call_tool("compare_ips", {"render": True, "output_dir": str(out)})
                wall = time.perf_counter() - t0
        if result.is_error:
            raise SystemExit("compare_ips failed: " + result.content[0].text)
        return json.loads(result.content[0].text), wall
    raise SystemExit("the server exposes no compare_ips tool")


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    return struct.unpack(">II", head[16:24])


async def measure(html: Path) -> dict:
    """Open the server's HTML at its CSS size and measure the stamps (ring outer diameter)."""
    from playwright.async_api import async_playwright

    from fanwork_mcp.browser import launch

    async with async_playwright() as pw:
        browser = await launch(pw)
        try:
            page = await browser.new_page(viewport={"width": 900, "height": 700})
            await page.goto(html.as_uri())
            await page.evaluate("document.fonts.ready")
            return await page.evaluate("""() => {
                const box = el => el.getBoundingClientRect();
                const rings = [...document.querySelectorAll('svg.gst')].map(svg => {
                    const c = svg.querySelector('circle');
                    const k = svg.width.baseVal.value / 100;
                    return (2 * c.r.baseVal.value + parseFloat(c.getAttribute('stroke-width'))) * k;
                });
                const sheet = box(document.querySelector('.gsheet'));
                const strip = [...document.querySelectorAll('.strip > div')].map(box);
                return {sheet_w: sheet.width, sheet_h: sheet.height,
                        table_h: box(document.querySelector('table.g')).height,
                        strip_fits: strip.every(b => b.bottom <= sheet.bottom + 0.5 && b.left >= sheet.left - 0.5),
                        stamps: rings.length, min_ring_outer_css: Math.min(...rings),
                        text: document.body.innerText};
            }""")
        finally:
            await browser.close()


def check_headline(payload: dict, page_text: str) -> list[str]:
    """Every number the page prints must come from the JSON."""
    c = payload["counts"]
    text = " ".join(page_text.split())
    words = {"allowed": "allowed", "conditional": "conditional", "prohibited": "prohibited", "unspecified": "not addressed"}
    expect = [f"{words[v]} {c[v]} cells" for v in words]
    expect += [f"of {c['groups']} groups", f"as read on {payload['as_read_on']}",
               f"{c['dagger']} cells change once", f"{c['caveat']} cells: deciding document"]
    missing = [s for s in expect if s not in text]
    tallies = re.findall(r"\b(\d+)/(\d+)\b", text)
    want = [(str(n), str(c["groups"])) for n in payload["not_addressed"].values()]
    if tallies[-len(want):] != want:
        missing.append(f"tally row {tallies[-len(want):]} != {want}")
    return missing


def palette(src: Path, dst: Path) -> None:
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg not found: install it, or pass --no-palette")
    pal = dst.with_suffix(".palette.png")
    run = ["ffmpeg", "-v", "error", "-y", "-threads", "4"]
    subprocess.run([*run, "-i", str(src), "-vf", "palettegen=max_colors=256:reserve_transparent=0", str(pal)], check=True)
    subprocess.run([*run, "-i", str(src), "-i", str(pal), "-lavfi", "paletteuse=dither=none", str(dst)], check=True)
    pal.unlink()


async def main(dest: Path, use_palette: bool) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".fanwork-grid-", dir=dest))  # next to the output, removed even on failure
    try:
        payload, wall = await call_compare(tmp)
        rendered = payload.pop("rendered")
        m = await measure(Path(rendered["html"]))
        png = dest / "rules-at-a-glance.png"
        tool_bytes = Path(rendered["png"]).stat().st_size
        if use_palette:
            palette(Path(rendered["png"]), png)
        else:
            shutil.copy(rendered["png"], png)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    (dest / "rules-at-a-glance.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    w, h = png_size(png)
    c = payload["counts"]
    missing = check_headline(payload, m.pop("text"))
    report = {
        "png": str(png), "width": w, "height": h, "bytes": png.stat().st_size, "tool_png_bytes": tool_bytes,
        "height_over_width": round(h / w, 4),
        "displayed_height_at_830": round(m["sheet_h"] * DISPLAY_W / m["sheet_w"], 1),
        "min_stamp_px_at_830": round(m["min_ring_outer_css"] * DISPLAY_W / m["sheet_w"], 2),
        "stamps": m["stamps"], "cells": c["cells"], "table_fits_sheet": m["table_h"] <= m["sheet_h"] + 0.5,
        "legend_strip_fits": m["strip_fits"],
        "render_call_wall_s": round(wall, 2), "json_chars": len(json.dumps(payload, ensure_ascii=False, separators=(",", ":"))),
        "counts": c, "headline_mismatches": missing,
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))
    if missing or not report["table_fits_sheet"] or not report["legend_strip_fits"]:
        raise SystemExit("rendered page does not match the JSON")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "renders", help="output folder (default: renders/, gitignored)")
    ap.add_argument("--no-palette", action="store_true", help="keep the server's full-colour PNG")
    a = ap.parse_args()
    anyio.run(main, a.out, not a.no_palette)
