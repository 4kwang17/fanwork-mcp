"""Wikidata (keyless Action API) as a last-resort lookup for Korean and Japanese character names.

Used by search.resolve only when SchaleDB, the hololive talent list and Danbooru found no
candidate at all. Only the typed name is sent. An entity is kept only when it links to an IP of
the guideline knowledge base:

* through P4584 (first appearance) when the entity has it; this is decisive, so a collaboration
  guest whose first appearance is another work is dropped even if it also appears in a covered game;
* otherwise through any of P1441 (present in work), P8345 (media franchise), P1080 (from narrative
  universe), P361 (part of), P463 (member of), P108 (employer), P1416 (affiliation).

A linked item counts as a KB IP when one of its labels or aliases (en/ja/ko, 4+ characters) equals
an IP's id, name or alias (kb.find_ip).
"""

from __future__ import annotations

import re
from typing import Any

from .. import kb
from ..net import DAY, fetcher

API = "https://www.wikidata.org/w/api.php"
FIRST_APPEARANCE = "P4584"
LINK_PROPS = ("P1441", "P8345", "P1080", "P361", "P463", "P108", "P1416")
LANGS = "en|ja|ko"
TTL = 7 * DAY
_HANGUL = re.compile(r"[가-힣]")


def lang_of(text: str) -> str | None:
    """'ko' for Hangul, 'ja' for kana/kanji, None otherwise (this fallback is for ko/ja names only)."""
    if _HANGUL.search(text):
        return "ko"
    if re.search(r"[぀-ヿ一-鿿]", text):
        return "ja"
    return None


async def _search(query: str, lang: str, limit: int) -> list[str]:
    data = await fetcher.get(API, {"action": "wbsearchentities", "search": query, "language": lang, "uselang": lang,
                                   "type": "item", "limit": limit, "format": "json"}, ttl=TTL)
    return [r["id"] for r in (data or {}).get("search", [])]


async def _entities(ids: list[str], props: str) -> dict[str, Any]:
    if not ids:
        return {}
    data = await fetcher.get(API, {"action": "wbgetentities", "ids": "|".join(ids), "props": props,
                                   "languages": LANGS, "format": "json"}, ttl=TTL)
    return (data or {}).get("entities", {})


def _item_values(entity: dict[str, Any], prop: str) -> list[str]:
    out = []
    for st in entity.get("claims", {}).get(prop, []):
        v = st.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(v, dict) and v.get("entity-type") == "item":
            out.append(v["id"])
    return out


def linked_items(entity: dict[str, Any]) -> tuple[str, list[str]]:
    """(property used, linked item ids): first appearance if present, else the union of LINK_PROPS."""
    first = _item_values(entity, FIRST_APPEARANCE)
    if first:
        return FIRST_APPEARANCE, first
    seen: list[str] = []
    for p in LINK_PROPS:
        for q in _item_values(entity, p):
            if q not in seen:
                seen.append(q)
    return "+".join(LINK_PROPS), seen


def _labels(entity: dict[str, Any]) -> dict[str, str]:
    return {k: v["value"] for k, v in entity.get("labels", {}).items()}


def kb_ip_of_item(entity: dict[str, Any]) -> str | None:
    names = list(_labels(entity).values()) + [a["value"] for v in entity.get("aliases", {}).values() for a in v]
    for n in names:
        if len(kb.norm_key(n)) < 4 and not lang_of(n):
            continue  # short Latin aliases such as 'BA' or 'PM' match unrelated items
        ip = kb.find_ip(n)
        if ip is not None:
            return ip.id
    return None


async def kb_linked(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Entities named `query` (ko/ja search) that link to a KB IP, in search order."""
    lang = lang_of(query)
    if lang is None:
        return []
    ids = await _search(query, lang, limit)
    ents = await _entities(ids, "claims|labels")
    links = {qid: linked_items(e) for qid, e in ents.items()}
    linked = sorted({i for _, items in links.values() for i in items})
    items = await _entities(linked[:50], "labels|aliases")
    ip_of = {qid: kb_ip_of_item(e) for qid, e in items.items()}
    out = []
    for qid in ids:
        e = ents.get(qid)
        if not e:
            continue
        prop, items_ = links[qid]
        ips = list(dict.fromkeys(ip_of[i] for i in items_ if ip_of.get(i)))
        if not ips:
            continue
        labels = _labels(e)
        out.append({"qid": qid, "url": f"https://www.wikidata.org/wiki/{qid}", "labels": labels, "ips": ips, "linked_via": prop})
    return out
