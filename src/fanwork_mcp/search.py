"""Character lookup across SchaleDB, hololive official pages, Danbooru and wikis.

Returns links and metadata only. Datamined asset archives (Spine rips, extracted
voice files) are deliberately out of scope.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from . import kb
from .sources import danbooru, hololive, mediawiki, pixiv, schaledb

OUT_OF_SCOPE = (
    "Datamined/ripped asset archives (Spine models, extracted voice files, client dumps) are not indexed: "
    "redistributing them is not covered by any fan-work guideline in the knowledge base. Use official sources "
    "(official sites, official YouTube/X accounts, official fan kits) for reference material."
)

# Pre-registered (tests/fixtures/resolve_names.yaml, 2026-12-17) before any resolver change:
# an exact-name match resolves only if its Danbooru post count is at least R times the best
# exact-name match from any other franchise; otherwise the caller gets needs_choice.
DOMINANCE_RATIO = 4

_HANGUL = re.compile(r"[가-힣]")
_KANA_KANJI = re.compile(r"[぀-ヿ一-鿿]")


_KANA = re.compile(r"[\u3040-\u30ff]")


def _pick_names(other_names: list[str]) -> dict[str, str | None]:
    # Prefer a name with kana (clearly Japanese); fall back to a kanji-only name.
    ja = next((n for n in other_names if _KANA.search(n) and not _HANGUL.search(n)), None) or next(
        (n for n in other_names if _KANA_KANJI.search(n) and not _HANGUL.search(n) and "(" not in n), None)
    ko = next((n for n in other_names if _HANGUL.search(n)), None)
    return {"ja": ja.replace("_", " ") if ja else None, "ko": ko.replace("_", " ") if ko else None}


def _pretty(tag: str) -> str:
    base = re.sub(r"_\([^)]*\)$", "", tag)
    return " ".join(w.capitalize() for w in base.split("_"))


def _ip_brief(ip: kb.IP | None) -> dict[str, Any] | None:
    if ip is None:
        return None
    return {"id": ip.id, "name": ip.names.get("en", ip.id)}


async def search_character(query: str, ip: str | None = None, limit: int = 5) -> dict[str, Any]:
    want = kb.find_ip(ip) if ip else None
    if ip and want is None:
        return {"query": query, "error": f"Unknown IP {ip!r}. Call list_ips for valid ids.", "candidates": []}
    cands: dict[str, dict[str, Any]] = {}  # keyed by danbooru tag or a source key
    errors: list[str] = []

    async def from_schaledb() -> None:
        if want and want.id != "blue_archive":
            return
        try:
            for c in await schaledb.search(query, limit=limit):
                key = c["danbooru_tag_guess"]
                cands[key] = {
                    "name": c["names"]["en"], "names": c["names"], "ip": "blue_archive",
                    "danbooru_tag": key, "matched_by": ["schaledb"], "schaledb": c,
                }
        except Exception as e:  # network/source errors must not sink the whole search
            errors.append(f"schaledb: {e}")

    async def from_hololive() -> None:
        if want and want.id != "hololive":
            return
        try:
            for t in await hololive.search(query, limit=limit):
                key = danbooru.to_tag(t["name_en"])
                cands[key] = {
                    "name": t["name_en"], "names": {"en": t["name_en"], "ja": t["name_ja"], "ko": None}, "ip": "hololive",
                    "danbooru_tag": key, "matched_by": ["hololive_official"], "hololive": t,
                }
        except Exception as e:
            errors.append(f"hololive: {e}")

    async def from_danbooru() -> None:
        try:
            pages = await danbooru.wiki_by_other_name(query)
            for p in pages:
                tag = p["title"]
                cr = danbooru.copyright_from_wiki(p.get("body", ""))
                ipm = kb.ip_for_danbooru_copyright(cr) if cr else None
                c = cands.setdefault(tag, {"name": _pretty(tag), "names": {"en": _pretty(tag), **_pick_names(p.get("other_names", []))},
                                           "ip": ipm.id if ipm else None, "danbooru_tag": tag, "matched_by": []})
                c["matched_by"].append("danbooru_wiki_other_names")
                c.setdefault("danbooru_copyright", cr)
                for k, v in _pick_names(p.get("other_names", [])).items():
                    if v and not c["names"].get(k):
                        c["names"][k] = v
            if re.fullmatch(r"[\w\s\-().'!?]+", query, flags=re.ASCII):
                for t in await danbooru.search_tags(f"*{danbooru.to_tag(query)}*", category=4, limit=limit):
                    c = cands.setdefault(t["name"], {"name": _pretty(t["name"]), "names": {"en": _pretty(t["name"])},
                                                     "ip": None, "danbooru_tag": t["name"], "matched_by": []})
                    c["matched_by"].append("danbooru_tag_name")
        except Exception as e:
            errors.append(f"danbooru: {e}")

    await asyncio.gather(from_schaledb(), from_hololive())
    await from_danbooru()

    # Verify guessed tags and attach post counts (one batched request).
    try:
        info = await danbooru.tags_by_name(list(cands))
        for tag, c in list(cands.items()):
            t = info.get(tag)
            if t is None:
                real = await danbooru.resolve_alias(tag)
                if real:
                    t = (await danbooru.tags_by_name([real])).get(real)
                    c["danbooru_tag"] = real
            c["danbooru_post_count"] = t["post_count"] if t else None
            if t is None:
                c["danbooru_tag"] = None
    except Exception as e:
        errors.append(f"danbooru tags: {e}")

    # Character tags found only by name: look up their copyright (top 3 by popularity).
    unknown = sorted((c for c in cands.values() if c["ip"] is None and c.get("danbooru_tag")),
                     key=lambda c: -(c.get("danbooru_post_count") or 0))[:3]
    for c in unknown:
        try:
            rel = await danbooru.related(c["danbooru_tag"], category="copyright", limit=3)
            for r in rel:
                ipm = kb.ip_for_danbooru_copyright(r["name"])
                c.setdefault("danbooru_copyright", r["name"])
                if ipm:
                    c["ip"] = ipm.id
                    break
        except Exception as e:
            errors.append(f"danbooru related: {e}")

    out = [c for c in cands.values() if not want or c["ip"] == want.id]
    rank = {"schaledb": 0, "hololive_official": 0, "danbooru_wiki_other_names": 1, "danbooru_tag_name": 2}
    out.sort(key=lambda c: (min(rank.get(m, 3) for m in c["matched_by"]), -(c.get("danbooru_post_count") or 0)))
    for c in out:
        c["ip"] = _ip_brief(kb.load_all().get(c["ip"])) if c["ip"] else None
    return {
        "query": query,
        "candidates": out[:limit],
        "note": "Candidates are ranked: official/SchaleDB name matches first, then Danbooru alias matches, then tag-name matches by post count.",
        "errors": errors,
    }


async def tag_info(tag: str, ratings: list[str] | None = None, allow_explicit: bool = False,
                   related_limit: int = 20, post_limit: int = 5) -> dict[str, Any]:
    ratings = ratings or ["g"]
    name = danbooru.to_tag(tag)
    info = (await danbooru.tags_by_name([name])).get(name)
    aliased_from = None
    if info is None:
        real = await danbooru.resolve_alias(name)
        if real:
            aliased_from, name = name, real
            info = (await danbooru.tags_by_name([name])).get(name)
    if info is None:
        return {"tag": tag, "found": False, "hint": "No such Danbooru tag. Try search_character to find the right tag."}
    wiki = await danbooru.wiki_page(name)
    allowed = [r for r in ratings if r in danbooru.RATING_NAMES and (r != "e" or allow_explicit)] or ["g"]
    counts = {}
    for r in allowed:
        counts[danbooru.RATING_NAMES[r]] = await danbooru.count(f"{name} rating:{r}")
    rel = await danbooru.related(name, limit=related_limit) if related_limit > 0 else []
    copyrights = [r for r in rel if r["category"] == "copyright"]
    ipm = next((kb.ip_for_danbooru_copyright(r["name"]) for r in copyrights if kb.ip_for_danbooru_copyright(r["name"])), None)
    return {
        "tag": name,
        "found": True,
        "aliased_from": aliased_from,
        "category": danbooru.CATEGORY.get(info["category"], str(info["category"])),
        "post_count_all_ratings": info["post_count"],
        "post_count_by_rating": counts,
        "ratings_included": [danbooru.RATING_NAMES[r] for r in allowed],
        "tag_url": f"{danbooru.BASE}/posts?tags={name}",
        "wiki": {
            "url": f"{danbooru.BASE}/wiki_pages/{name}",
            "other_names": (wiki or {}).get("other_names", []),
            "excerpt": danbooru.wiki_excerpt((wiki or {}).get("body", "")) or None,
        } if wiki else None,
        "related_tags": rel,
        "ip": _ip_brief(ipm),
        "sample_posts": await danbooru.posts(name, allowed, allow_explicit=allow_explicit, limit=post_limit),
        "note": "Links only; images are not downloaded. Sample posts are top-scored and limited to the ratings listed above.",
    }


async def character_resources(character: str, ip: str | None = None, post_limit: int = 5,
                              ratings: list[str] | None = None) -> dict[str, Any]:
    found = await search_character(character, ip=ip, limit=3)
    if not found["candidates"]:
        return {"query": character, "found": False, "errors": found.get("errors", []),
                "hint": "No match. Try another spelling (EN/JP/KR) or pass ip=."}
    c = found["candidates"][0]
    ipm = kb.load_all().get(c["ip"]["id"]) if c.get("ip") else None
    res: dict[str, Any] = {
        "query": character,
        "found": True,
        "character": {"name": c["name"], "names": c["names"], "ip": c.get("ip"), "danbooru_tag": c.get("danbooru_tag")},
        "other_candidates": [{"name": o["name"], "ip": o.get("ip"), "danbooru_tag": o.get("danbooru_tag")} for o in found["candidates"][1:]],
        "official": [],
        "databases": {},
        "wiki": None,
        "danbooru": None,
        "pixiv": None,
        "guideline": None,
        "out_of_scope": OUT_OF_SCOPE,
    }
    if ipm:
        res["official"] = list(ipm.search.get("official_links", []))
        res["guideline"] = {"ip": ipm.id, "status": ipm.status, "retrieved": ipm.retrieved, "summary": ipm.summary,
                            "next_step": f"check_use_case(ip_or_character='{ipm.id}', activities=[...])"}
    if (c.get("ip") or {}).get("id") == "blue_archive":
        sd = await schaledb.search(character, limit=1)
        if sd:
            res["databases"]["schaledb"] = {
                "profile": sd[0]["profile"], "profile_ja": sd[0]["profile_ja"], "variants": sd[0]["variants"],
                "note": "SchaleDB is a fan-run database; its pages also host images/audio extracted from the game, which this tool does not link.",
            }
    hl = None
    if (c.get("ip") or {}).get("id") == "hololive":
        hl = c.get("hololive") or next(iter(await hololive.search(c["name"], 1)), None)
    if hl:
        links = await hololive.talent_links(hl["official_url"])
        res["official"].insert(0, {"label": f"{hl['name_en']} official talent page", "url": hl["official_url"]})
        for label, url in links.get("official_links", {}).items():
            res["official"].insert(1, {"label": f"{hl['name_en']} — {label} (from the official page)", "url": url})
        if links.get("catchphrase"):
            res["databases"]["hololive_official"] = {"catchphrase": links["catchphrase"]}
    if ipm and ipm.search.get("wiki_api"):
        api = ipm.search["wiki_api"]
        hits = await mediawiki.search(api, c["names"].get("en") or c["name"], limit=1)
        if hits:
            res["wiki"] = await mediawiki.page(api, hits[0]["title"])
    if c.get("danbooru_tag"):
        res["danbooru"] = await tag_info(c["danbooru_tag"], ratings=ratings or ["g"], related_limit=15, post_limit=post_limit)
    ja = (c["names"].get("ja") or "").replace(" ", "")  # Pixiv tags are written without spaces
    names = [n for n in (ja, c["names"].get("en"), c["names"].get("ko")) if n]
    res["pixiv"] = {"search_links": pixiv.tag_search_urls(names), "why_link_only": pixiv.WHY_LINK_ONLY}
    return res
