"""hololive official talent pages (hololive.hololivepro.com): names and official channel links."""

from __future__ import annotations

from typing import Any

import httpx
from bs4 import BeautifulSoup

from ..kb import norm_key
from ..net import BROWSER_UA, DAY, fetcher

BASE = "https://hololive.hololivepro.com"


async def _html(url: str) -> str:
    return await fetcher.get(url, ttl=DAY, as_json=False, headers={"User-Agent": BROWSER_UA})


async def talents() -> list[dict[str, Any]]:
    """Official talent list. EN page heading is '<romaji><span>日本語</span>'."""
    try:
        html = await _html(f"{BASE}/en/talents")
    except httpx.HTTPError:
        return []
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, dict[str, Any]] = {}
    for a in soup.select("a[href*='/en/talents/']"):
        href = a.get("href", "")
        h3 = a.find("h3")
        if not h3:
            continue
        span = h3.find("span")
        ja = span.get_text(strip=True) if span else ""
        if span:
            span.extract()
        en = h3.get_text(strip=True)
        slug = href.rstrip("/").rsplit("/", 1)[-1]
        out[slug] = {"slug": slug, "name_en": en, "name_ja": ja, "official_url": href}
    return list(out.values())


async def search(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Talents whose full EN/JA name, page slug or one EN name part equals the query (no substrings)."""
    q = norm_key(query)
    if not q:
        return []
    found = []
    for t in await talents():
        keys = {norm_key(t["name_en"]), norm_key(t["name_ja"]), norm_key(t["slug"])}
        parts = {norm_key(p) for p in t["name_en"].split()}
        if q in keys or q in parts:
            found.append(t)
    return found[:limit]


async def talent_links(official_url: str) -> dict[str, Any]:
    """YouTube / X / Twitch links shown on the official talent page."""
    try:
        html = await _html(official_url)
    except httpx.HTTPError:
        return {}
    soup = BeautifulSoup(html, "html.parser")
    links: dict[str, str] = {}
    for a in soup.find_all("a"):
        label = a.get_text(strip=True)
        href = a.get("href", "")
        if label in ("YouTube", "X", "Twitch", "TikTok", "Instagram") and label not in links:
            if "hololive_En" in href or "hololive_jp" in href.lower():
                continue  # footer links to the agency accounts
            links[label] = href.split("?")[0]
    catch = soup.find(string=lambda s: s and s.strip().startswith(("“", "「")))
    return {"official_links": links, "catchphrase": catch.strip() if catch else None}
