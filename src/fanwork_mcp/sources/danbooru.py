"""Danbooru public JSON API (read-only, no account needed).

Only links and metadata are returned; images are never downloaded or re-hosted.
Post searches are restricted to rating:g unless the caller asks otherwise, and
explicit (rating:e) results require an explicit opt-in.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

from ..net import DAY, fetcher

BASE = "https://danbooru.donmai.us"
CATEGORY = {0: "general", 1: "artist", 3: "copyright", 4: "character", 5: "meta"}
RATING_NAMES = {"g": "general", "s": "sensitive", "q": "questionable", "e": "explicit"}


def to_tag(text: str) -> str:
    return re.sub(r"\s+", "_", text.strip().lower())


async def _get(path: str, params: dict[str, Any] | None = None, ttl: float = DAY) -> Any:
    try:
        return await fetcher.get(f"{BASE}{path}", params, ttl=ttl)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None
        raise


async def tags_by_name(names: list[str]) -> dict[str, dict[str, Any]]:
    if not names:
        return {}
    data = await _get("/tags.json", {"search[name_comma]": ",".join(names), "only": "name,post_count,category,is_deprecated", "limit": len(names)})
    return {t["name"]: t for t in data or []}


async def resolve_alias(name: str) -> str | None:
    data = await _get("/tag_aliases.json", {"search[antecedent_name]": name, "search[status]": "active", "only": "antecedent_name,consequent_name"})
    return data[0]["consequent_name"] if data else None


async def search_tags(pattern: str, category: int | None = 4, limit: int = 8) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"search[name_or_alias_matches]": pattern, "search[order]": "count", "search[hide_empty]": "true",
                              "limit": limit, "only": "name,post_count,category"}
    if category is not None:
        params["search[category]"] = category
    return await _get("/tags.json", params) or []


async def wiki_by_other_name(name: str, limit: int = 8) -> list[dict[str, Any]]:
    only = "title,other_names,body"
    key = "_".join(name.lower().split())  # Danbooru stores other names with underscores for spaces
    exact = await _get("/wiki_pages.json", {"search[other_names_include_any_lower_array][]": key, "only": only, "limit": limit})
    if exact:
        return exact
    return await _get("/wiki_pages.json", {"search[other_names_match]": f"*{key}*", "only": only, "limit": limit}) or []


async def wiki_page(title: str) -> dict[str, Any] | None:
    data = await _get("/wiki_pages.json", {"search[title]": title, "only": "title,other_names,body,updated_at", "limit": 1})
    return data[0] if data else None


async def related(tag: str, category: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"query": tag, "limit": limit}
    if category:
        params["category"] = category
    data = await _get("/related_tag.json", params)
    out = []
    for t in (data or {}).get("related_tags", []):
        tag_info = t.get("tag", {})
        out.append({
            "name": tag_info.get("name"),
            "category": CATEGORY.get(tag_info.get("category"), str(tag_info.get("category"))),
            "frequency": round(float(t.get("frequency", 0.0)), 4),
        })
    return out


async def count(tags: str) -> int | None:
    data = await _get("/counts/posts.json", {"tags": tags}, ttl=DAY / 2)
    return (data or {}).get("counts", {}).get("posts")


def rating_query(ratings: list[str], allow_explicit: bool) -> str:
    rs = [r for r in ratings if r in RATING_NAMES]
    if "e" in rs and not allow_explicit:
        rs.remove("e")
    if not rs:
        rs = ["g"]
    return "rating:" + ",".join(rs)


async def posts(tag: str, ratings: list[str], allow_explicit: bool = False, limit: int = 5) -> list[dict[str, Any]]:
    if limit <= 0:
        return []
    q = f"{tag} {rating_query(ratings, allow_explicit)} order:score"
    data = await _get("/posts.json", {"tags": q, "limit": min(limit, 20),
                                      "only": "id,score,rating,source,tag_string_artist,image_width,image_height,created_at"}, ttl=DAY / 2)
    out = []
    for p in data or []:
        if p.get("rating") == "e" and not allow_explicit:
            continue  # belt and braces
        out.append({
            "post_url": f"{BASE}/posts/{p['id']}",
            "rating": RATING_NAMES.get(p.get("rating"), p.get("rating")),
            "score": p.get("score"),
            "artist_tags": (p.get("tag_string_artist") or "").split(),
            "original_source": p.get("source") or None,
            "size": f"{p.get('image_width')}x{p.get('image_height')}",
            "created_at": p.get("created_at"),
        })
    return out


def copyright_from_wiki(body: str) -> str | None:
    """Danbooru character wikis usually open with 'A character from [[Blue Archive]].'"""
    m = re.search(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", body or "")
    return to_tag(m.group(1)) if m else None


def wiki_excerpt(body: str, limit: int = 280) -> str:
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]*)\]\]", lambda m: m.group(2) or m.group(1), body or "")
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[/?[a-z]+[^\]]*\]", "", text)
    text = re.sub(r"h\d\.\s*", "", text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"
