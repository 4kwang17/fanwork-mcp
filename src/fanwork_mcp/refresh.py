"""Re-fetch official guideline pages and compare them with the shipped snapshot.

No LLM: change detection is a SHA-256 of the normalised guideline text plus a check
that every quoted excerpt in the knowledge base still appears on the page. When a
previous local fetch exists, a unified diff against it is included.
"""

from __future__ import annotations

import datetime as dt
import difflib
import hashlib
import json
import re
import unicodedata
from typing import Any

import httpx
from bs4 import BeautifulSoup

from . import kb
from .net import BROWSER_UA, cache_dir, fetcher

QUOTE_MAP = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', " ": " ", "　": " "})


def normalise(text: str) -> str:
    """Line-level normalisation used for hashing and diffs."""
    text = unicodedata.normalize("NFKC", text).translate(QUOTE_MAP)
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def squash(text: str) -> str:
    """Whitespace-free form used to look for quotes regardless of line breaks."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).translate(QUOTE_MAP))


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for bad in soup(["script", "style", "noscript", "template", "svg"]):
        bad.decompose()
    return soup.get_text("\n")


def slice_anchors(text: str, source: dict[str, Any]) -> tuple[str, list[str]]:
    problems = []
    start = source.get("anchor_start")
    if start:
        i = text.find(normalise(start))
        if i < 0:
            problems.append("start anchor not found; hashed the whole page text")
        else:
            text = text[i:]
    if source.get("anchor_end_regex"):
        m = re.search(source["anchor_end_regex"], text)
        if m:
            text = text[: m.end()]
        else:
            problems.append("end anchor not found")
    elif source.get("anchor_end"):
        end = normalise(source["anchor_end"])
        j = text.find(end)
        if j >= 0:
            text = text[: j + len(end)]
        else:
            problems.append("end anchor not found")
    return text, problems


def _x_token(tweet_id: str) -> str:
    # Same token the public embed widget derives from the id.
    n = (int(tweet_id) / 1e15) * 3.141592653589793
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    whole, frac = int(n), n - int(n)
    s = ""
    while whole:
        whole, r = divmod(whole, 36)
        s = digits[r] + s
    s = (s or "0") + "."
    for _ in range(11):
        frac *= 36
        d = int(frac)
        s += digits[d]
        frac -= d
    return re.sub(r"(0+|\.)", "", s)


async def _fetch_static(url: str) -> str:
    html = await fetcher.get(url, ttl=0, as_json=False, headers={"User-Agent": BROWSER_UA})
    return html_to_text(html)


async def _fetch_hoyolab(url: str) -> str:
    post_id = re.search(r"/article/(\d+)", url).group(1)  # type: ignore[union-attr]
    data = await fetcher.get("https://bbs-api-os.hoyolab.com/community/post/wapi/getPostFull",
                             {"post_id": post_id}, ttl=0, headers={"x-rpc-language": "en-us"})
    if data.get("retcode") != 0:
        raise RuntimeError(f"HoYoLAB API retcode {data.get('retcode')}: {data.get('message')}")
    post = data["data"]["post"]["post"]
    content = post.get("content") or ""
    if len(content) < 50 and post.get("structured_content"):
        ops = json.loads(post["structured_content"])
        body = "".join(op["insert"] for op in ops if isinstance(op.get("insert"), str))
    else:
        body = html_to_text(content.replace("<br>", "\n").replace("</p>", "</p>\n"))
    return f"{post.get('subject', '')}\n{body}"


async def _fetch_x(url: str) -> str:
    tweet_id = re.search(r"/status/(\d+)", url).group(1)  # type: ignore[union-attr]
    data = await fetcher.get("https://cdn.syndication.twimg.com/tweet-result",
                             {"id": tweet_id, "token": _x_token(tweet_id), "lang": "en"}, ttl=0)
    media = [m.get("media_url_https", "") for m in data.get("mediaDetails", [])]
    return "\n".join([data.get("text", ""), data.get("created_at", ""), *media])


STEAM_NEWS_API = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"


async def _fetch_steam_news(url: str, published: str | None = None) -> str:
    """One Steam news post, from the keyless ISteamNews JSON API (the store page is JS-rendered).

    `url` is the store page https://store.steampowered.com/news/app/<appid>/view/<gid>. `published`
    (YYYY-MM-DD, from the source entry) narrows the request with `enddate`; without it, pages back
    through the feed 100 posts at a time.
    """
    m = re.search(r"/news/app/(\d+)/view/(\d+)", url)
    if not m:
        raise RuntimeError(f"not a Steam news URL: {url}")
    appid, gid = m.groups()
    params: dict[str, Any] = {"appid": appid, "count": 100, "maxlength": 0}
    if published:
        day = dt.datetime.fromisoformat(published).replace(tzinfo=dt.timezone.utc)
        params.update(enddate=int((day + dt.timedelta(days=2)).timestamp()), count=20)
    for _ in range(10):
        data = await fetcher.get(STEAM_NEWS_API, params, ttl=0)
        items = data.get("appnews", {}).get("newsitems", [])
        for item in items:
            if str(item.get("gid")) == gid:
                when = dt.datetime.fromtimestamp(item["date"], dt.timezone.utc).date().isoformat()
                body = re.sub(r"\[/?[a-z0-9*]+(=[^\]]*)?\]", "\n", item.get("contents", ""))  # drop BBCode tags
                return f"{item.get('title', '')}\n{when}\n{body}"
        if not items or published:
            break
        params["enddate"] = min(i["date"] for i in items) - 1
    raise RuntimeError(f"Steam news item {gid} not found for app {appid}")


async def _fetch_browser(url: str, wait_for_text: str | None = None) -> str:
    """Render JS pages with Playwright. Uses system Chrome if present, else Playwright's Chromium.

    Default: wait for network idle. Pages that never go idle (analytics beacons) set `wait_for_text`
    in their source entry: load the page, then wait until that text is rendered.
    """
    from playwright.async_api import async_playwright

    from .browser import launch

    async with async_playwright() as pw:
        browser = await launch(pw)
        try:
            page = await browser.new_page(user_agent=BROWSER_UA)
            if wait_for_text:
                await page.goto(url, wait_until="load", timeout=60000)
                await page.get_by_text(wait_for_text).first.wait_for(timeout=30000)
                await page.wait_for_timeout(2000)
            else:
                await page.goto(url, wait_until="networkidle", timeout=60000)
            return await page.inner_text("body")
        finally:
            await browser.close()


FETCHERS = {"static": _fetch_static, "hoyolab": _fetch_hoyolab, "x_syndication": _fetch_x, "browser": _fetch_browser,
            "steam_news": _fetch_steam_news}


async def fetch_source(source: dict[str, Any]) -> dict[str, Any]:
    method = source.get("fetch", "static")
    if method == "steam_news":
        raw = await _fetch_steam_news(source["url"], source.get("published"))
    elif method == "browser" and source.get("wait_for_text"):
        raw = await _fetch_browser(source["url"], source["wait_for_text"])
    else:
        raw = await FETCHERS[method](source["url"])
    text = normalise(raw)
    sliced, problems = slice_anchors(text, source)
    return {"text": sliced, "sha256": hashlib.sha256(sliced.encode()).hexdigest(), "chars": len(sliced), "problems": problems}


def _local_path(url: str):
    d = cache_dir() / "refresh"
    d.mkdir(exist_ok=True)
    return d / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".txt")


def _quotes_for(ip: kb.IP, doc: kb.Document, lang: str) -> list[str]:
    single = len(doc.sources) == 1
    items: list[dict[str, Any]] = []
    for rule in doc.rules.values():
        items += rule.get("quotes", []) or []
        items += rule.get("related", []) or []
    items += doc.prohibited_content
    items += doc.scope_quotes
    items += [c["quote"] for c in doc.credits if c.get("quote")]
    return sorted({q["text"] for q in items if single or q.get("lang") == lang})


async def refresh_ip(ip: kb.IP, max_diff_lines: int = 60) -> dict[str, Any]:
    snaps = kb.snapshots()
    results = []
    seen: set[str] = set()
    for doc in ip.documents:
        for src in doc.sources:
            url = src["url"]
            if url in seen:
                continue
            seen.add(url)
            entry: dict[str, Any] = {"document": doc.id, "url": url, "fetch": src.get("fetch", "static")}
            snap = snaps.get(url)
            entry["snapshot"] = {k: snap[k] for k in ("sha256", "chars", "fetched")} if snap else None
            try:
                got = await fetch_source(src)
            except (httpx.HTTPError, RuntimeError, KeyError, AttributeError, ImportError, Exception) as e:  # noqa: BLE001
                entry.update(status="unreachable", error=f"{type(e).__name__}: {e}"[:300],
                             advice="Open the URL in a browser; if the page moved or vanished, treat this IP as unverified.")
                results.append(entry)
                continue
            entry["fetched_sha256"] = got["sha256"]
            entry["fetched_chars"] = got["chars"]
            if got["problems"]:
                entry["anchor_problems"] = got["problems"]
            if snap is None:
                entry["status"] = "no_snapshot"
            else:
                entry["status"] = "unchanged" if snap["sha256"] == got["sha256"] else "changed"
            # Quote presence check (not possible when the guideline is an image).
            if src.get("format") == "image":
                entry["quotes"] = {"checked": False, "reason": "guideline is published as images; only the post text and image list are hashed"}
            else:
                hay = squash(got["text"])
                quotes = _quotes_for(ip, doc, src.get("lang", ""))
                missing = [q for q in quotes if squash(q) not in hay]
                entry["quotes"] = {"checked": len(quotes), "found": len(quotes) - len(missing), "missing": missing}
            # Diff against the previous local fetch, if any.
            prev_path = _local_path(url)
            if prev_path.exists():
                prev = prev_path.read_text(encoding="utf-8")
                if prev != got["text"]:
                    diff = list(difflib.unified_diff(prev.splitlines(), got["text"].splitlines(), "previous_local_fetch", "now", lineterm="", n=1))
                    entry["diff_vs_previous_fetch"] = diff[:max_diff_lines] + (["… (truncated)"] if len(diff) > max_diff_lines else [])
                else:
                    entry["diff_vs_previous_fetch"] = []
            prev_path.write_text(got["text"], encoding="utf-8")
            results.append(entry)
    changed = [r for r in results if r["status"] in ("changed", "unreachable") or (isinstance(r.get("quotes"), dict) and r["quotes"].get("missing"))]
    return {
        "ip": ip.id,
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "knowledge_base_retrieved": ip.retrieved,
        "needs_review": bool(changed),
        "sources": results,
        "how_to_read": (
            "unchanged = same text hash as the shipped snapshot. changed = text differs (could be a real revision or "
            "page chrome inside the anchors); check 'quotes.missing' — a cited excerpt that vanished means the rule "
            "must be re-verified. A diff appears from the second refresh on this machine."
        ),
    }
