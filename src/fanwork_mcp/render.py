"""Render a check_use_case report as a stamped paper review sheet (HTML -> PNG via Playwright).

Look: a typed rights-clearance form on ledger paper, rulings applied as ink stamps,
engine notes written in the margin. Uses only fonts commonly installed on Linux/macOS/
Windows (Bookman/Courier/Noto CJK families, with fallbacks); no font files are shipped.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
from pathlib import Path
from typing import Any

STAMP = {
    "allowed": {"ja": "可", "en": "ALLOWED", "ink": "#24408e", "ring": "single"},
    "conditional": {"ja": "条件付", "en": "CONDITIONAL", "ink": "#c4421f", "ring": "single"},
    "prohibited": {"ja": "不可", "en": "PROHIBITED", "ink": "#9c0f1b", "ring": "double"},
    "unspecified": {"ja": "規定なし", "en": "NOT ADDRESSED", "ink": "#5e4f78", "ring": "dashed"},
}
OVERALL = {
    "allowed": ("許可範囲内", "WITHIN GUIDELINE"),
    "conditional": ("条件確認", "CONDITIONS APPLY"),
    "unspecified": ("要問合せ", "ASK RIGHTS HOLDER"),
    "prohibited": ("不可", "HIGH RISK"),
}

e = html.escape


def _rot(seed: str, spread: float = 9.0) -> float:
    h = int(hashlib.md5(seed.encode()).hexdigest()[:6], 16)
    return round((h / 0xFFFFFF - 0.5) * 2 * spread, 1)


def _stamp(verdict: str, seed: str, size: int = 92) -> str:
    s = STAMP[verdict]
    ring = {"single": f'<circle cx="50" cy="50" r="44" fill="none" stroke="{s["ink"]}" stroke-width="4.5"/>',
            "double": f'<circle cx="50" cy="50" r="45" fill="none" stroke="{s["ink"]}" stroke-width="3.5"/>'
                      f'<circle cx="50" cy="50" r="38.5" fill="none" stroke="{s["ink"]}" stroke-width="1.8"/>',
            "dashed": f'<circle cx="50" cy="50" r="44" fill="none" stroke="{s["ink"]}" stroke-width="3.5" stroke-dasharray="7 4"/>'}[s["ring"]]
    jsize = {1: 40, 2: 30, 3: 24, 4: 19}.get(len(s["ja"]), 18)
    return (
        f'<svg class="stamp" width="{size}" height="{size}" viewBox="0 0 100 100" style="transform:rotate({_rot(seed)}deg)">'
        f'<g filter="url(#inklight)" opacity="0.92">{ring}'
        f'<text x="50" y="{56 if len(s["ja"]) > 1 else 60}" text-anchor="middle" font-size="{jsize}" fill="{s["ink"]}" class="sj">{e(s["ja"])}</text>'
        f'<text x="50" y="79" text-anchor="middle" font-size="{9.6 if len(s["en"]) <= 8 else 7.4}" fill="{s["ink"]}" class="se">{e(s["en"])}</text>'
        f'<line x1="22" y1="66" x2="78" y2="66" stroke="{s["ink"]}" stroke-width="1.4"/>'
        "</g></svg>"
    )


def _clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _row(i: int, row: dict[str, Any], region: str) -> str:
    docs = [d for d in row["by_document"] if d["base_verdict"] != "unspecified"] or row["by_document"][:1]
    grounds = []
    notes = []
    for d in docs:
        q = d["quotes"][0] if d["quotes"] else (d["related"][0] if d.get("related") else None)
        quote_html = ""
        if q:
            tag = "related clause" if not d["quotes"] else d["document"]
            quote_html = (f'<blockquote lang="{e(q["lang"])}">「{e(_clip(q["text"], 170))}」</blockquote>'
                          f'<div class="src">{e(tag)} · {e(q["url"])}</div>')
        grounds.append(f'<p class="sum">{e(_clip(d["summary"], 260))}</p>{quote_html}')
        notes += d.get("engine_notes", [])
    margin = "".join(f'<div class="note">{e(_clip(n, 140))}</div>' for n in notes)
    return (
        f'<tr><td class="no">{i}</td>'
        f'<td class="act"><div class="lab">{e(row["label"])}</div><div class="code">{e(row["activity"])}</div>{margin}</td>'
        f'<td class="rul">{_stamp(row["verdict"], region + row["activity"])}</td>'
        f'<td class="gr">{"".join(grounds)}</td></tr>'
    )


CSS = """
@page { margin: 0 }
* { box-sizing: border-box }
body { margin: 0; background: #3b3a36; }
.sheet { width: 1180px; margin: 0 auto; padding: 54px 64px 46px 112px; position: relative;
  background:
    repeating-linear-gradient(0deg, transparent 0 33px, rgba(70,110,160,.13) 33px 34px),
    radial-gradient(ellipse at 20% 0%, #fbf7ec 0%, #f2ead8 60%, #e9dfc8 100%);
  color: #1d1b18; font-family: "URW Bookman", "Bookman Old Style", "Bookman", "C059", Georgia, "Noto Serif CJK JP", "Noto Sans CJK JP", serif; }
.sheet::before { content: ""; position: absolute; left: 86px; top: 0; bottom: 0; width: 2px; background: rgba(196,66,31,.55); }
.hole { position: absolute; left: 30px; width: 26px; height: 26px; border-radius: 50%; background: #3b3a36;
  box-shadow: inset 2px 2px 4px rgba(0,0,0,.6); }
.type, .code, .src, td.no { font-family: "Nimbus Mono PS", "Courier Prime", "Courier New", Courier, "Noto Sans Mono CJK JP", monospace; }
.cjk, blockquote { font-family: "Noto Sans CJK JP", "Noto Sans CJK KR", "Hiragino Sans", "Yu Gothic", "Malgun Gothic", sans-serif; }
h1 { font-weight: 700; font-size: 30px; margin: 0; letter-spacing: .01em; }
h1 small { display: block; font-size: 15px; font-weight: 400; margin-top: 4px; color: #4b463d; }
.head { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px double #1d1b18; padding-bottom: 14px; }
.caseno { text-align: right; font-size: 15px; line-height: 1.5; }
.caseno b { font-size: 19px; }
.recv { display: inline-block; margin-top: 8px; border: 2.5px solid #c4421f; color: #c4421f; border-radius: 50%/40%;
  padding: 6px 16px; transform: rotate(-4deg); font-size: 14px; font-weight: 700; text-align: center; line-height: 1.25; filter: url(#inklight); }
table.form { width: 100%; border-collapse: collapse; margin: 16px 0 6px; font-size: 15px; }
table.form td { border-bottom: 1px solid #8a8170; padding: 7px 8px 5px 0; vertical-align: top; }
table.form td.k { width: 190px; font-style: italic; color: #4b463d; }
table.form td.v { font-family: "Nimbus Mono PS", "Courier New", monospace; font-size: 16px; }
.region { margin-top: 26px; }
.region h2 { font-size: 21px; margin: 0 0 2px; }
.region h2 .sec { color: #c4421f; margin-right: 8px; }
.docline { font-size: 13.5px; color: #3e3a33; margin: 2px 0; }
.docline .src { font-size: 12.5px; }
.applic { font-size: 12.5px; font-style: italic; color: #5e4f78; margin: 4px 0 0; max-width: 940px; }
table.rows { width: 100%; border-collapse: collapse; margin-top: 10px; }
table.rows th { text-align: left; font-weight: 400; font-style: italic; font-size: 13px; color: #4b463d;
  border-bottom: 1.5px solid #1d1b18; padding: 4px 6px; }
table.rows td { border-bottom: 1px solid #8a8170; vertical-align: top; padding: 10px 6px; }
td.no { width: 34px; font-size: 15px; padding-top: 14px !important; }
td.act { width: 230px; }
.lab { font-size: 16px; font-weight: 700; line-height: 1.25; }
.code { font-size: 12.5px; color: #5d574c; margin-top: 3px; }
.note { font-family: "Z003", "URW Chancery L", "Apple Chancery", cursive; color: #b0301c; font-size: 17px; line-height: 1.15;
  margin-top: 8px; padding-left: 10px; border-left: 2px solid rgba(176,48,28,.6); }
td.rul { width: 112px; text-align: center; }
.stamp { display: block; margin: -4px auto 0; }
.sj { font-family: "Noto Serif CJK JP", "Noto Sans CJK JP", serif; font-weight: 700; }
.se { font-family: "Nimbus Mono PS", "Courier New", monospace; font-weight: 700; letter-spacing: .5px; }
.sum { margin: 0 0 6px; font-size: 14.5px; line-height: 1.4; }
blockquote { margin: 4px 0 2px; padding: 0 0 0 10px; border-left: 3px solid #b9ae95; font-size: 13.5px; line-height: 1.5; color: #2c2924; }
.src { font-size: 11.5px; color: #6a6355; word-break: break-all; }
.credits { margin-top: 14px; padding: 10px 14px; border: 1.5px dashed #6a6355; background: rgba(255,255,255,.35); font-size: 14px; }
.credits .type { font-size: 13.5px; display: block; margin-top: 3px; }
.foot { display: flex; justify-content: space-between; align-items: flex-end; margin-top: 34px; border-top: 3px double #1d1b18; padding-top: 16px; }
.sign { font-size: 14px; line-height: 1.6; max-width: 640px; }
.sign .hand { font-family: "Z003", "URW Chancery L", cursive; font-size: 28px; color: #1f2f6b; }
.disc { font-size: 12.5px; color: #3e3a33; margin-top: 10px; line-height: 1.45; }
.big { border: 5px solid; padding: 10px 22px 8px; text-align: center; transform: rotate(-7deg); filter: url(#ink); opacity: .9; margin-right: 10px; }
.big .j { font-family: "Noto Serif CJK JP", "Noto Sans CJK JP", serif; font-weight: 900; font-size: 46px; line-height: 1.05; }
.big .x { font-family: "Nimbus Mono PS", "Courier New", monospace; font-weight: 700; font-size: 19px; letter-spacing: 2px; }
.big .d { font-family: "Nimbus Mono PS", monospace; font-size: 12px; margin-top: 4px; }
"""

INK_FILTER = """<svg width="0" height="0" style="position:absolute"><filter id="ink" x="-10%" y="-10%" width="120%" height="120%">
<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="7" result="n"/>
<feDisplacementMap in="SourceGraphic" in2="n" scale="2.6" xChannelSelector="R" yChannelSelector="G" result="d"/>
<feTurbulence type="fractalNoise" baseFrequency="0.35" numOctaves="1" seed="3" result="m"/>
<feColorMatrix in="m" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.6 1.45" result="mask"/>
<feComposite in="d" in2="mask" operator="in"/></filter>
<filter id="inklight" x="-10%" y="-10%" width="120%" height="120%">
<feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="2" seed="11" result="n"/>
<feDisplacementMap in="SourceGraphic" in2="n" scale="1.6" xChannelSelector="R" yChannelSelector="G" result="d"/>
<feTurbulence type="fractalNoise" baseFrequency="0.5" numOctaves="1" seed="5" result="m"/>
<feColorMatrix in="m" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -0.9 1.55" result="mask"/>
<feComposite in="d" in2="mask" operator="in"/></filter></svg>"""


def report_html(report: dict[str, Any], tool_call: str | None = None) -> str:
    ip = report["ip"]
    inp = report["inputs"]
    ch = report.get("character") or {}
    today = dt.date.today()
    case = "FW-" + today.strftime("%Y%m%d") + "-" + hashlib.sha1(repr(inp).encode() + ip["id"].encode()).hexdigest()[:4].upper()
    names = " · ".join(v for v in ip["names"].values() if v)
    char_line = ""
    if ch:
        cn = ch.get("names") or {}
        char_line = " / ".join(v for v in (cn.get("en"), cn.get("ja"), cn.get("ko")) if v) or ch.get("name", "")
    form_rows = [
        ("Property (IP)", f'{e(names)}'),
        ("Character", e(char_line) if char_line else "—"),
        ("Rights holder(s)", "<br>".join(e(_clip(r.split(", per ")[0], 120)) for r in ip["rights_holders"])),
        ("Proposed use", "<br>".join(e(a) for a in inp["activities"])),
        ("Creator", e(inp["creator_type"]) + (f' · {inp["merch_units"]} units/item' if inp.get("merch_units") else "")
         + (" · transformative: " + ("yes" if inp["transformative"] else "no") if inp.get("transformative") is not None else "")),
        ("Guideline snapshot", f'retrieved {e(report["staleness"]["retrieved"])} · {report["staleness"]["days_since_retrieval"]} days old'
         + (" · STALE" if report["staleness"]["stale"] else "")),
    ]
    if tool_call:
        form_rows.append(("Tool call", e(tool_call)))
    form = "".join(f'<tr><td class="k">{k}</td><td class="v cjk-ok">{v}</td></tr>' for k, v in form_rows)

    sections = []
    for ri, reg in enumerate(report["regions"], 1):
        docs = "".join(
            f'<div class="docline">{e(d["publisher"])} — <span class="cjk">{e(d["title"])}</span>'
            f'{" (" + e(d["page_updated"]) + ")" if d.get("page_updated") else ""}<br><span class="src">{e(d["url"])}</span></div>'
            + (f'<p class="applic">{e(_clip(d["applicability_note"], 640))}</p>' if d.get("applicability_note") else "")
            for d in reg["documents"]
        )
        rows = "".join(_row(i, r, reg["region"]) for i, r in enumerate(reg["activities"], 1))
        credits = ""
        if reg["required_credits"]:
            credits = '<div class="credits"><i>Required / requested credit</i>' + "".join(
                f'<span class="type">▸ {e(_clip(c["text"], 230))}</span>' for c in reg["required_credits"]) + "</div>"
        elif reg.get("credit_notes"):
            credits = '<div class="credits"><i>Credit</i>' + "".join(f'<span class="type">▸ {e(n)}</span>' for n in reg["credit_notes"]) + "</div>"
        sections.append(
            f'<section class="region"><h2><span class="sec">§{ri}</span>Region: {e(reg["region"])}</h2>{docs}'
            f'<table class="rows"><tr><th>No.</th><th>Activity</th><th>Ruling</th><th>Grounds (official text, quoted)</th></tr>{rows}</table>'
            f"{credits}</section>"
        )

    ov = report["overall_verdict"]
    ink = STAMP[ov]["ink"]
    oj, oe = OVERALL[ov]
    holes = "".join(f'<div class="hole" style="top:{t}px"></div>' for t in (150, 520))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Fan-work review {e(case)}</title>
<style>{CSS}</style></head><body>{INK_FILTER}<div class="sheet">{holes}
<div class="head"><div><h1>Fan-Work Rights Review Sheet<small class="cjk">二次創作 権利確認票 · 2차 창작 권리 검토서</small></h1></div>
<div class="caseno type">Case No. <b>{e(case)}</b><br><span class="recv">受付<br>{today.strftime("%Y.%m.%d")}</span></div></div>
<table class="form">{form}</table>
{''.join(sections)}
<div class="foot"><div class="sign">Examined by<br><span class="hand">fanwork-mcp rule engine</span><br>
<span class="type">deterministic rules · no LLM · v0.1</span>
<div class="disc"><b>Not legal advice.</b> {e(report["disclaimer"].removeprefix("Not legal advice. "))}{(" " + e(report["staleness"]["warning"])) if report["staleness"].get("warning") else ""}</div></div>
<div class="big" style="border-color:{ink};color:{ink}"><div class="j">{e(oj)}</div><div class="x">{e(oe)}</div><div class="d">OVERALL · {e(ov.upper())}</div></div></div>
</div></body></html>"""


async def render_png(report: dict[str, Any], out_dir: Path, tool_call: str | None = None, scale: float = 1.5) -> dict[str, str]:
    from playwright.async_api import async_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"fanwork-{report['ip']['id']}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    html_path = out_dir / f"{stem}.html"
    png_path = out_dir / f"{stem}.png"
    html_path.write_text(report_html(report, tool_call), encoding="utf-8")
    from .browser import launch

    async with async_playwright() as pw:
        browser = await launch(pw)
        try:
            page = await browser.new_page(viewport={"width": 1180, "height": 900}, device_scale_factor=scale)
            await page.goto(html_path.as_uri())
            await page.evaluate("document.fonts.ready")
            await page.locator(".sheet").screenshot(path=str(png_path))
        finally:
            await browser.close()
    return {"html": str(html_path), "png": str(png_path)}
