"""MediaWiki / Fandom / wiki.gg API: page lookup plus a short lead excerpt with attribution."""

from __future__ import annotations

import re
from typing import Any

import httpx
from bs4 import BeautifulSoup

from ..net import DAY, fetcher


async def search(api: str, query: str, limit: int = 3) -> list[dict[str, Any]]:
    try:
        data = await fetcher.get(api, {"action": "query", "list": "search", "srsearch": query, "srlimit": limit,
                                       "srnamespace": 0, "format": "json"}, ttl=DAY)
    except httpx.HTTPError:
        return []
    return [{"title": r["title"], "timestamp": r.get("timestamp")} for r in data.get("query", {}).get("search", [])]


async def page(api: str, title: str, excerpt_chars: int = 320) -> dict[str, Any] | None:
    try:
        info = await fetcher.get(api, {"action": "query", "titles": title, "prop": "info", "inprop": "url",
                                       "redirects": 1, "format": "json"}, ttl=DAY)
    except httpx.HTTPError:
        return None
    pages = info.get("query", {}).get("pages", {})
    if not pages:
        return None
    p = next(iter(pages.values()))
    if "missing" in p:
        return None
    out = {"title": p["title"], "url": p.get("fullurl"), "last_edited": p.get("touched")}
    try:
        parsed = await fetcher.get(api, {"action": "parse", "page": p["title"], "prop": "text", "section": 0,
                                         "redirects": 1, "format": "json"}, ttl=DAY)
        html = parsed.get("parse", {}).get("text", {}).get("*", "")
        soup = BeautifulSoup(html, "html.parser")
        for bad in soup.select("aside, table, .portable-infobox, sup, style, script, .mw-empty-elt"):
            bad.decompose()
        for para in soup.find_all("p"):
            text = " ".join(para.get_text(" ").split())
            text = re.sub(r"\s+([,.;:])", r"\1", text)
            if len(text) > 40:
                out["excerpt"] = text if len(text) <= excerpt_chars else text[: excerpt_chars - 1].rsplit(" ", 1)[0] + "…"
                break
    except httpx.HTTPError:
        pass
    out["license_note"] = "Wiki text is community-written (Fandom/wiki.gg: CC BY-SA); link and attribute if you reuse it."
    return out
