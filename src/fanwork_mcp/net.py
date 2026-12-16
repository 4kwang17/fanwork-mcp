"""Small async HTTP layer: on-disk cache, per-host rate limit, generic User-Agent."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
from platformdirs import user_cache_dir

from . import __version__

USER_AGENT = f"fanwork-mcp/{__version__} (open-source MCP server; fan-work guideline checker)"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36 fanwork-mcp/" + __version__

# Minimum seconds between two requests to the same host.
MIN_INTERVAL = {
    "danbooru.donmai.us": 0.6,
    "schaledb.com": 0.5,
    "hololive.hololivepro.com": 1.0,
    "hololivepro.com": 1.0,
    "bbs-api-os.hoyolab.com": 1.0,
    "cdn.syndication.twimg.com": 1.0,
    # Wikimedia's 2026 API rate limits (https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits,
    # read 2026-12-17): 10 requests/minute for unidentified clients. A compliant User-Agent must carry
    # contact details, which this generic one deliberately does not, so stay at 10/minute.
    "www.wikidata.org": 6.0,
}
# On HTTP 429, wait for Retry-After (when it is at most this many seconds) and retry once.
MAX_RETRY_AFTER = 30.0
# The MediaWiki Action API (api.php: Wikidata, Fandom, wiki.gg) reports errors inside an HTTP 200 body,
# {"error": {"code": ..., "info": ...}}. Such a body is never cached; these codes are retried once after
# the host interval (Wikidata answered 'cirrussearch-too-busy-error' during the 2026-12-17 eval).
RETRY_API_ERRORS = frozenset({"cirrussearch-too-busy-error", "maxlag", "ratelimited"})
DEFAULT_INTERVAL = 0.5

DAY = 86400


class APIError(httpx.HTTPError):
    """An error reported inside a successful HTTP response. Never cached."""


def _api_error(url: str, body: Any) -> dict[str, Any] | None:
    if urlsplit(url).path.endswith("/api.php") and isinstance(body, dict) and isinstance(body.get("error"), dict):
        return body["error"]
    return None


def cache_dir() -> Path:
    path = Path(os.environ.get("FANWORK_CACHE_DIR") or user_cache_dir("fanwork-mcp"))
    path.mkdir(parents=True, exist_ok=True)
    return path


class Fetcher:
    def __init__(self) -> None:
        self._last: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._client: httpx.AsyncClient | None = None

    def _client_get(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0), follow_redirects=True, headers={"User-Agent": USER_AGENT}
            )
        return self._client

    async def _wait_turn(self, host: str) -> None:
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            gap = MIN_INTERVAL.get(host, DEFAULT_INTERVAL)
            now = time.monotonic()
            wait = self._last.get(host, 0.0) + gap - now
            if wait > 0:
                await asyncio.sleep(wait)
            self._last[host] = time.monotonic()

    @staticmethod
    def _key(url: str, params: dict[str, Any] | None) -> Path:
        full = url + ("?" + urlencode(sorted((params or {}).items()), doseq=True) if params else "")
        h = hashlib.sha256(full.encode()).hexdigest()[:32]
        d = cache_dir() / "http"
        d.mkdir(exist_ok=True)
        return d / f"{h}.json"

    async def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        ttl: float = DAY,
        headers: dict[str, str] | None = None,
        as_json: bool = True,
    ) -> Any:
        """GET with cache. Returns parsed JSON (as_json) or text. Raises httpx.HTTPStatusError on 4xx/5xx
        and APIError (an httpx.HTTPError) when an api.php body reports an error; errors are never cached."""
        path = self._key(url, params)
        if ttl > 0 and path.exists():
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
                if time.time() - entry["t"] < ttl:
                    return entry["body"]
            except (ValueError, KeyError):
                pass
        host = urlsplit(url).hostname or ""
        for attempt in (1, 2):
            await self._wait_turn(host)
            resp = await self._client_get().get(url, params=params, headers=headers)
            if resp.status_code == 429:
                try:
                    delay = float(resp.headers.get("retry-after", ""))
                except ValueError:
                    delay = MAX_RETRY_AFTER + 1
                if delay <= MAX_RETRY_AFTER:
                    await asyncio.sleep(delay)
                    await self._wait_turn(host)
                    resp = await self._client_get().get(url, params=params, headers=headers)
            resp.raise_for_status()
            body = resp.json() if as_json else resp.text
            err = _api_error(url, body) if as_json else None
            if err is None:
                break
            if attempt == 2 or err.get("code") not in RETRY_API_ERRORS:
                raise APIError(f"{host}: {err.get('code')}: {err.get('info', '')}"[:240])
        if ttl > 0:
            path.write_text(json.dumps({"t": time.time(), "url": str(resp.url), "body": body}, ensure_ascii=False), encoding="utf-8")
        return body

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


fetcher = Fetcher()
