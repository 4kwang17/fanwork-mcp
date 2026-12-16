"""Character lookup across SchaleDB, hololive official pages, Danbooru, Wikidata and wikis.

Returns links and metadata only. Datamined asset archives (Spine rips, extracted
voice files) are deliberately out of scope.

Name resolution (`resolve`) must never put a character under a rights holder the user did not
mean, so it is conservative:

* Candidates are exact name matches only: a full name, a name part, an alias or a Danbooru
  "other name". No substring matching ('Rem' is not part of 'shiguremayoi').
* A candidate's franchise is the set of Danbooru copyright tags found on at least
  OWN_COPYRIGHT_MIN of its posts. A crossover copyright seen on a few posts never moves a
  character into a covered IP ('frieren' co-occurs with blue_archive on 0.42% of posts).
* A character whose own copyrights include a covered game *and* an uncovered franchise that is
  neither a parent nor a sub-work of it (Danbooru implications) is a collaboration guest: its
  rights stay with the uncovered franchise, so the answer is not_covered (e.g. Saber in Honkai:
  Star Rail). SchaleDB collaboration guests (DevName CH99xx) are never Blue Archive candidates.
* The copyright named in a not_covered answer is the most specific own copyright: one that no
  other own copyright implies (honkai_impact_3rd, not its umbrella honkai_(series)).
* When the matches span two or more franchises, the most-posted match must have at least
  DOMINANCE_RATIO times the Danbooru posts of the best match from any other franchise;
  otherwise the result is needs_choice and no verdict is issued.
* Wikidata (ko/ja) is consulted only when no other source found any candidate, and only
  entities linked to a covered IP are kept.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
from typing import Any
from urllib.parse import quote, urlencode

from . import kb
from .sources import danbooru, hololive, mediawiki, pixiv, schaledb, wikidata

OUT_OF_SCOPE = (
    "Datamined/ripped asset archives (Spine models, extracted voice files, client dumps) are not indexed: "
    "redistributing them is not covered by any fan-work guideline in the knowledge base. Use official sources "
    "(official sites, official YouTube/X accounts, official fan kits) for reference material."
)

# Pre-registered (tests/fixtures/resolve_names.yaml, 2026-12-17) before any resolver change:
# an exact-name match resolves only if its Danbooru post count is at least R times the best
# exact-name match from any other franchise; otherwise the caller gets needs_choice.
DOMINANCE_RATIO = 4

# A copyright tag counts as the character's own when Danbooru's related-tag frequency is at least this.
OWN_COPYRIGHT_MIN = 0.5
TAG_SEARCH_LIMIT = 20
MAX_FRANCHISE_LOOKUPS = 8
ISSUE_URL = "https://github.com/4kwang17/fanwork-mcp/issues/new"
ISSUE_FORM = "feature_request.yml"  # .github/ISSUE_TEMPLATE/; its field ids are the prefill query keys

_HANGUL = re.compile(r"[가-힣]")
_KANA_KANJI = re.compile(r"[぀-ヿ一-鿿]")
_KANA = re.compile(r"[぀-ヿ]")
_KANJI = re.compile(r"[一-鿿々]+")
_QUALIFIER = re.compile(r"\s*[(（][^)）]*[)）]\s*$")
_WORD = re.compile(r"[^\W_]+")


# ----------------------------------------------------------------------------- names

def _is_japanese(text: str) -> bool:
    try:
        text.encode("shift_jis")  # drops Simplified Chinese forms such as 雷电将军 or 博丽灵梦
    except UnicodeEncodeError:
        return False
    return True


def _pick_ja(other_names: list[str]) -> str | None:
    """Japanese display name from Danbooru other names, preferring the full name over nicknames.

    1. Japanese-script names only (kana/kanji, no Hangul, Shift_JIS-encodable), with a trailing
       "(作品名)" qualifier stripped.
    2. Canonical = the first name Danbooru also lists with a work qualifier (the Pixiv-style tag,
       e.g. 雷電将軍(原神)); otherwise the first name that contains kana or is a kanji full name
       (another listed name is its suffix: 博麗霊夢 / 霊夢); otherwise the first name.
    3. If a listed name is the canonical name preceded by a kanji family name (小鳥遊ホシノ for
       ホシノ), use that.
    """
    names: list[str] = []
    qualified: list[str] = []
    for raw in other_names:
        n = raw.replace("_", " ").strip()
        if not _KANA_KANJI.search(n) or _HANGUL.search(n):
            continue
        base = _QUALIFIER.sub("", n).strip()
        if not base or not _is_japanese(base):
            continue
        if base != n and base not in qualified:
            qualified.append(base)
        if base not in names:
            names.append(base)
    if not names:
        return None

    def full_kanji(n: str) -> bool:
        return any(o != n and n.endswith(o) for o in names)

    canonical = qualified[0] if qualified else next((n for n in names if _KANA.search(n) or full_kanji(n)), names[0])
    longer = next((n for n in names if n != canonical and n.endswith(canonical)
                   and _KANJI.fullmatch(n[: -len(canonical)].strip())), None)
    return longer or canonical


def _pick_names(other_names: list[str]) -> dict[str, str | None]:
    ja = _pick_ja(other_names)
    ko = next((n for n in other_names if _HANGUL.search(n)), None)
    return {"ja": ja, "ko": ko.replace("_", " ") if ko else None}


def _pretty(tag: str) -> str:
    base = re.sub(r"_\([^)]*\)$", "", tag)
    return " ".join(w.capitalize() for w in base.split("_"))


def _words(text: str) -> list[str]:
    return _WORD.findall(unicodedata.normalize("NFKC", text).casefold())


def _base_words(tag: str) -> list[str]:
    """Words of a tag without its parenthesised qualifiers: 'kazami_yuuka_(pc-98)' -> ['kazami', 'yuuka']."""
    return _words(re.sub(r"\([^)]*\)", " ", tag))


def tag_matches(query: str, tag: str, aliases: list[str]) -> bool:
    """Every word of the query is a whole word of the tag name or of one of its aliases.

    Qualifier words count only when the query has a qualifier itself, so 'Honkai' does not match
    'kafka_(honkai:_star_rail)' but 'Saber (honkai: Star Rail)' matches 'saber_(honkai:_star_rail)_(fate)'.
    """
    q = set(_words(query))
    if not q:
        return False
    split = _words if "(" in query else _base_words
    return any(q <= set(split(n)) for n in [tag, *aliases])


def other_name_matches(query: str, other: str) -> bool:
    """For Danbooru's substring other-name search: accept whole name parts only.

    '페코라' matches '우사다_페코라' and '美琴' matches '御坂美琴' (a CJK given or family name of 2+
    characters at either end), but 'rem' does not match 'remilia'.
    """
    q = re.sub(r"\s+", "", unicodedata.normalize("NFKC", query).casefold())
    o = _QUALIFIER.sub("", unicodedata.normalize("NFKC", other).casefold().replace("_", " ")).strip()
    if not q:
        return False
    parts = [p for p in re.split(r"[\s・·=＝]+", o) if p]
    joined = "".join(parts)
    if q in parts or q == joined:
        return True
    return not q.isascii() and len(q) >= 2 and (joined.startswith(q) or joined.endswith(q))


def _ip_brief(ip: kb.IP | None) -> dict[str, Any] | None:
    if ip is None:
        return None
    return {"id": ip.id, "name": ip.names.get("en", ip.id)}


def issue_url(query: str, copyright_tag: str | None, tag: str | None) -> str:
    """Prefilled GitHub 'new issue' link asking for coverage of an uncovered franchise (nothing is sent).

    It opens the coverage-request issue form (.github/ISSUE_TEMPLATE/feature_request.yml). An issue form
    ignores `body`, so the details go into the form's "what" field, prefilled through its field id.
    """
    what = copyright_tag or query
    details = (
        f"Character name typed: {query}\n"
        f"Danbooru copyright: {copyright_tag or 'unknown'}\n"
        f"Danbooru character tag: {tag or 'unknown'}\n\n"
        "(Prefilled from a fanwork-mcp not_covered answer.)"
    )
    params = {"template": ISSUE_FORM, "title": f"Coverage request: {what}", "what": details}
    return f"{ISSUE_URL}?{urlencode(params, quote_via=quote)}"


# ----------------------------------------------------------------------------- franchise

async def _most_specific(tags: list[str]) -> str:
    """First tag that no other listed tag implies: the work, not its umbrella series.

    Elysia's own copyrights are honkai_(series) (99.98% of posts) and honkai_impact_3rd; the
    second implies the first, so the work is honkai_impact_3rd.
    """
    if len(tags) < 2:
        return tags[0]
    parents: set[str] = set()
    for t in tags:
        parents.update(await danbooru.implied_by(t))
    return next((t for t in tags if t not in parents), tags[0])


async def franchise_from_related(rel: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Own franchise of a character tag from Danbooru related copyright tags (with frequencies)."""
    if not rel:
        return None
    own = [r["name"] for r in rel if r["frequency"] >= OWN_COPYRIGHT_MIN] or [rel[0]["name"]]
    covered = [(t, kb.ip_for_danbooru_copyright(t)) for t in own]
    kb_own = [(t, ip) for t, ip in covered if ip is not None]
    other = [t for t, ip in covered if ip is None]
    # "key" identifies the franchise for the dominance check: the most frequent own copyright (the
    # series), so Saber (fate/stay_night) and Saber Alter (fate/grand_order) are one franchise.
    # "copyright" is what the answer names: the most specific own copyright (the work).
    if not kb_own:
        return {"copyright": await _most_specific(own), "key": own[0], "copyrights": own, "ip": None, "collab_in": None}
    if other:
        kb_tags = {t for t, _ in kb_own}
        parents: set[str] = set()
        for t in kb_tags:
            parents.update(await danbooru.implied_by(t))
        guest_of = []
        for t in other:
            if t in parents:
                continue  # umbrella of the covered work (honkai:_star_rail implies honkai_(series))
            if kb_tags & set(await danbooru.implied_by(t)):
                continue  # sub-work of the covered work
            guest_of.append(t)
        if guest_of:
            return {"copyright": await _most_specific(guest_of), "key": guest_of[0], "copyrights": own, "ip": None,
                    "collab_in": kb_own[0][1].id}
    return {"copyright": kb_own[0][0], "copyrights": own, "ip": kb_own[0][1].id, "collab_in": None}


async def _franchise(c: dict[str, Any], errors: list[str]) -> bool:
    """Fill c's franchise in place. Returns True when a network lookup was needed."""
    if c.get("franchise_checked"):
        return False
    c["franchise_checked"] = True
    if c.get("ip_from"):  # SchaleDB, the hololive talent list or Wikidata already tie it to a KB IP
        ipm = kb.load_all()[c["ip"]]
        c.setdefault("copyright", (ipm.search.get("danbooru_copyright") or [ipm.id])[0])
        return False
    tag = c.get("danbooru_tag")
    if not tag:
        return False
    try:
        f = await franchise_from_related(await danbooru.related(tag, category="copyright", limit=8))
        if f is None and c.get("wiki_body"):
            links = danbooru.wiki_links(c["wiki_body"])[:20]
            cats = {t: v["category"] for t, v in (await danbooru.tags_by_name(links)).items()}
            cr = danbooru.copyright_from_wiki(c["wiki_body"], cats)
            if cr:
                ipm = kb.ip_for_danbooru_copyright(cr)
                f = {"copyright": cr, "copyrights": [cr], "ip": ipm.id if ipm else None, "collab_in": None}
    except Exception as e:  # noqa: BLE001 - a failed lookup leaves the franchise unknown
        errors.append(f"danbooru related ({tag}): {e}")
        return True
    if f:
        c.update(f)
    return True


def _fkey(c: dict[str, Any]) -> str:
    return c.get("ip") or c.get("key") or c.get("copyright") or f"?{c.get('danbooru_tag') or c['name']}"


def _known(c: dict[str, Any]) -> bool:
    return bool(c.get("ip") or c.get("copyright"))


# ----------------------------------------------------------------------------- candidates

def _cand(name: str, names: dict[str, Any], tag: str | None, source: str, ip: str | None = None) -> dict[str, Any]:
    c: dict[str, Any] = {"name": name, "names": names, "danbooru_tag": tag, "matched_by": [source]}
    if ip:
        c.update(ip=ip, ip_from=source)
    return c


def _merge(dst: dict[str, Any], src: dict[str, Any]) -> None:
    dst["matched_by"] += [m for m in src["matched_by"] if m not in dst["matched_by"]]
    for k, v in src["names"].items():
        if v and not dst["names"].get(k):
            dst["names"][k] = v
    for k in ("schaledb", "hololive", "wiki_body", "wikidata"):
        if src.get(k) and not dst.get(k):
            dst[k] = src[k]
    if src.get("ip_from") and not dst.get("ip_from"):
        dst.update(ip=src["ip"], ip_from=src["ip_from"])


async def _gather(query: str, errors: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Exact-name candidates from SchaleDB, hololive and Danbooru with post counts, most posts first.

    Returns (candidates, collaboration appearances, whether Danbooru answered).
    """
    cands: dict[str, dict[str, Any]] = {}
    collab: list[dict[str, Any]] = []
    danbooru_ok = True

    async def from_schaledb() -> None:
        try:
            for c in await schaledb.search(query, limit=5, include_collab=True):
                if c["collab_guest"]:
                    collab.append({"source": "SchaleDB", "host_ip": "blue_archive", "names": c["names"],
                                   "note": "Listed as a Blue Archive collaboration guest (SchaleDB DevName CH99xx)."})
                    continue
                key = c["danbooru_tag_guess"]
                cands[key] = {**_cand(c["names"]["en"], c["names"], key, "schaledb", "blue_archive"), "schaledb": c}
        except Exception as e:  # noqa: BLE001 - network/source errors must not sink the whole search
            errors.append(f"schaledb: {e}")

    async def from_hololive() -> None:
        try:
            for t in await hololive.search(query, limit=5):
                key = danbooru.to_tag(t["name_en"])
                names = {"en": t["name_en"], "ja": t["name_ja"], "ko": None}
                cands[key] = {**_cand(t["name_en"], names, key, "hololive_official", "hololive"), "hololive": t}
        except Exception as e:  # noqa: BLE001
            errors.append(f"hololive: {e}")

    await asyncio.gather(from_schaledb(), from_hololive())

    try:
        for p in await danbooru.wiki_by_other_name(query):
            if not p["exact"] and not any(other_name_matches(query, o) for o in p.get("other_names", [])):
                continue
            tag = p["title"]
            picked = _pick_names(p.get("other_names", []))
            c = cands.setdefault(tag, _cand(_pretty(tag), {"en": _pretty(tag), **picked}, tag, "danbooru_wiki_other_names"))
            if "danbooru_wiki_other_names" not in c["matched_by"]:
                c["matched_by"].append("danbooru_wiki_other_names")
            c["wiki_body"] = p.get("body", "")
            for k, v in picked.items():
                if v and not c["names"].get(k):
                    c["names"][k] = v
        if query.isascii() and query.isprintable():
            for t in await danbooru.search_tags(f"*{danbooru.to_tag(query)}*", category=4, limit=TAG_SEARCH_LIMIT):
                if not tag_matches(query, t["name"], t.get("aliases", [])):
                    continue
                c = cands.setdefault(t["name"], _cand(_pretty(t["name"]), {"en": _pretty(t["name"])}, t["name"], "danbooru_tag_name"))
                if "danbooru_tag_name" not in c["matched_by"]:
                    c["matched_by"].append("danbooru_tag_name")
    except Exception as e:  # noqa: BLE001
        errors.append(f"danbooru: {e}")
        danbooru_ok = False

    # Verify tags (SchaleDB guesses and wiki titles may be aliases) and attach post counts.
    try:
        info = await danbooru.tags_by_name(list(cands))
        for key, c in list(cands.items()):
            t = info.get(key)
            if t is None:
                real = await danbooru.resolve_alias(key)
                if real:
                    t = (await danbooru.tags_by_name([real])).get(real)
            c["danbooru_tag"] = t["name"] if t else None
            c["danbooru_post_count"] = t["post_count"] if t else None
            c["category"] = t["category"] if t else None
    except Exception as e:  # noqa: BLE001
        errors.append(f"danbooru tags: {e}")
        danbooru_ok = False

    merged: dict[str, dict[str, Any]] = {}
    for c in cands.values():
        if not c.get("ip_from") and (c.get("danbooru_tag") is None or c.get("category") != 4):
            continue  # wiki pages of general/copyright tags, or tags that do not exist
        key = c.get("danbooru_tag") or f"#{c['name']}"
        if key in merged:
            _merge(merged[key], c)
        else:
            merged[key] = c
    pool = sorted(merged.values(), key=lambda c: (-(c.get("danbooru_post_count") or -1), 0 if c.get("ip_from") else 1, c["name"]))
    return pool, collab, danbooru_ok


async def _attach_danbooru(c: dict[str, Any], errors: list[str]) -> None:
    """Give a Wikidata candidate the Danbooru tag of its EN name when that tag's franchise is the same IP."""
    en = c["names"].get("en")
    if not en:
        return
    words = en.split()
    guesses = list(dict.fromkeys([danbooru.to_tag(en), danbooru.to_tag(" ".join(reversed(words)))]))
    try:
        info = await danbooru.tags_by_name(guesses)
        for g in guesses:
            t = info.get(g)
            if t is None:
                real = await danbooru.resolve_alias(g)
                t = (await danbooru.tags_by_name([real])).get(real) if real else None
            if t is None or t["category"] != 4:
                continue
            f = await franchise_from_related(await danbooru.related(t["name"], category="copyright", limit=8))
            if f and f["ip"] == c["ip"]:
                c.update(danbooru_tag=t["name"], danbooru_post_count=t["post_count"])
                return
    except Exception as e:  # noqa: BLE001
        errors.append(f"danbooru (wikidata match): {e}")


async def _from_wikidata(query: str, errors: list[str]) -> list[dict[str, Any]]:
    try:
        found = await wikidata.kb_linked(query)
    except Exception as e:  # noqa: BLE001
        errors.append(f"wikidata: {e}")
        return []
    out = []
    for e in found:
        labels = e["labels"]
        for ip_id in e["ips"]:
            c = _cand(labels.get("en") or query, {"en": labels.get("en"), "ja": labels.get("ja"), "ko": labels.get("ko")},
                      None, "wikidata", ip_id)
            c["wikidata"] = {"qid": e["qid"], "url": e["url"], "linked_via": e["linked_via"]}
            await _attach_danbooru(c, errors)
            out.append(c)
    return sorted(out, key=lambda c: -(c.get("danbooru_post_count") or -1))


# ----------------------------------------------------------------------------- decision

def _public(c: dict[str, Any]) -> dict[str, Any]:
    ipm = kb.load_all().get(c["ip"]) if c.get("ip") else None
    out: dict[str, Any] = {
        "name": c["name"], "names": c["names"], "ip": _ip_brief(ipm), "danbooru_tag": c.get("danbooru_tag"),
        "danbooru_post_count": c.get("danbooru_post_count"), "danbooru_copyright": c.get("copyright"),
        "matched_by": c["matched_by"],
    }
    if not c.get("franchise_checked") and not c.get("ip_from"):
        out["franchise_checked"] = False
    if c.get("collab_in"):
        out["collab_guest_in"] = c["collab_in"]
    for k in ("schaledb", "hololive", "wikidata"):
        if c.get(k):
            out[k] = c[k]
    return out


def _choice(c: dict[str, Any], query: str) -> dict[str, Any]:
    return {
        "name": c["name"], "danbooru_tag": c.get("danbooru_tag"), "copyright": c.get("copyright"),
        "ip": c.get("ip") or "not covered", "post_count": c.get("danbooru_post_count"),
        "next_call": {"ip_or_character": query, "ip": c["ip"]} if c.get("ip") else None,
    }


async def resolve(query: str, ip: str | None = None, *, detail: int = 0, ratio: float | None = None) -> dict[str, Any]:
    """Resolve a character name to one of: resolved (a KB IP), needs_choice, not_covered, not_found.

    `ip` restricts the answer to one KB IP (the caller's choice after a needs_choice). `detail` = how
    many top candidates get their franchise looked up for listing even when the decision did not need it.
    """
    ratio = DOMINANCE_RATIO if ratio is None else ratio
    want = kb.find_ip(ip) if ip else None
    if ip and want is None:
        return {"query": query, "status": "error", "error": f"Unknown IP {ip!r}. Call list_ips for valid ids.",
                "candidates": [], "errors": []}
    errors: list[str] = []
    pool, collab, danbooru_ok = await _gather(query, errors)
    if not pool and wikidata.lang_of(query):
        pool = await _from_wikidata(query, errors)
    out: dict[str, Any] = {"query": query, "status": "not_found", "ratio": ratio, "candidate": None, "choices": [],
                           "other_matches": [], "collab_appearances": collab, "errors": errors}

    chosen: dict[str, Any] | None = None
    if want is not None:
        for c in pool[:MAX_FRANCHISE_LOOKUPS]:
            await _franchise(c, errors)
            if c.get("ip") == want.id:
                chosen = c
                out["evidence"] = {"rule": f"restricted to ip={want.id} by the caller"}
                break
        if chosen is None:
            out["reason"] = f"No exact-name match for {query!r} belongs to {want.id}."
    elif pool:
        top = pool[0]
        await _franchise(top, errors)
        rivals: list[dict[str, Any]] = []
        checked = [top]
        lookups, truncated = 1, False
        for c in pool[1:]:
            tc, cc = top.get("danbooru_post_count"), c.get("danbooru_post_count")
            if tc is not None and cc is not None and cc * ratio <= tc:
                break  # sorted by posts: no later match can reach top / ratio
            if lookups >= MAX_FRANCHISE_LOOKUPS:
                truncated = True
                break
            lookups += await _franchise(c, errors)
            checked.append(c)
            if _fkey(c) != _fkey(top):
                rivals.append(c)
        best_other = rivals[0] if rivals else None
        out["evidence"] = {
            "rule": (f"Exact-name matches ranked by Danbooru posts; a match resolves only with at least {ratio:g}x "
                     "the posts of the best match from another franchise."),
            "top": {"danbooru_tag": top.get("danbooru_tag"), "posts": top.get("danbooru_post_count"), "copyright": top.get("copyright")},
            "best_other_franchise": ({"danbooru_tag": best_other.get("danbooru_tag"), "posts": best_other.get("danbooru_post_count"),
                                      "copyright": best_other.get("copyright")} if best_other else None),
        }
        if not danbooru_ok:
            out["status"] = "needs_choice"
            out["reason"] = "Danbooru could not be reached, so other franchises with this name could not be ruled out."
        elif not _known(top):
            out["reason"] = "The franchise of the best match could not be determined."
        elif rivals or truncated:
            out["status"] = "needs_choice"
            if truncated:
                out["reason"] = f"More than {MAX_FRANCHISE_LOOKUPS} similarly popular matches; use a fuller name."
        else:
            chosen = top
        if out["status"] == "needs_choice":
            best: dict[str, dict[str, Any]] = {}
            for c in checked:
                best.setdefault(_fkey(c), c)
            out["choices"] = [_choice(c, query) for c in list(best.values())[:6]]

    if chosen is not None:
        out["status"] = "resolved" if chosen.get("ip") else ("not_covered" if _known(chosen) else "not_found")
        out["candidate"] = _public(chosen)
        if out["status"] == "not_covered":
            out["issue_url"] = issue_url(query, chosen.get("copyright"), chosen.get("danbooru_tag"))
        out["other_matches"] = [
            {"name": c["name"], "ip": c["ip"], "danbooru_tag": c.get("danbooru_tag"), "post_count": c.get("danbooru_post_count"),
             "next_call": {"ip_or_character": query, "ip": c["ip"]}}
            for c in pool if c is not chosen and c.get("ip") and c.get("ip") != chosen.get("ip")
        ][:3]
    for c in pool[:detail]:
        await _franchise(c, errors)
    out["candidates"] = [_public(c) for c in pool[: max(detail, 5)]]
    return out


# ----------------------------------------------------------------------------- tools

async def search_character(query: str, ip: str | None = None, limit: int = 5) -> dict[str, Any]:
    res = await resolve(query, ip=ip, detail=limit)
    if res["status"] == "error":
        return {"query": query, "error": res["error"], "candidates": []}
    want = kb.find_ip(ip) if ip else None
    cands = [c for c in res["candidates"] if not want or (c.get("ip") or {}).get("id") == want.id]
    resolution = {k: res[k] for k in ("status", "evidence", "choices", "other_matches", "collab_appearances", "issue_url", "reason")
                  if res.get(k)}
    if res["candidate"]:
        resolution["candidate"] = {k: res["candidate"].get(k) for k in ("name", "ip", "danbooru_tag", "danbooru_copyright")}
    return {
        "query": query,
        "resolution": resolution,
        "candidates": cands[:limit],
        "note": ("Candidates are exact name matches ranked by Danbooru post count. 'resolution' is what check_use_case "
                 "uses: resolved, needs_choice (several franchises, none dominant), not_covered (franchise not in the "
                 "knowledge base) or not_found."),
        "errors": res["errors"],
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
    franchise = None
    ipm = None
    if info["category"] == 3:
        ipm = kb.ip_for_danbooru_copyright(name)
    elif info["category"] == 4:
        franchise = await franchise_from_related(await danbooru.related(name, category="copyright", limit=8))
        ipm = kb.load_all().get(franchise["ip"]) if franchise and franchise.get("ip") else None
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
        "franchise": ({"copyright": franchise["copyright"], "own_copyrights": franchise["copyrights"],
                       "collab_guest_in": franchise["collab_in"]} if franchise else None),
        "ip": _ip_brief(ipm),
        "sample_posts": await danbooru.posts(name, allowed, allow_explicit=allow_explicit, limit=post_limit),
        "note": "Links only; images are not downloaded. Sample posts are top-scored and limited to the ratings listed above.",
    }


async def character_resources(character: str, ip: str | None = None, post_limit: int = 5,
                              ratings: list[str] | None = None) -> dict[str, Any]:
    res = await resolve(character, ip=ip, detail=3)
    if res["status"] in ("error", "not_found"):
        return {"query": character, "found": False, "errors": res.get("errors", []),
                "hint": res.get("error") or res.get("reason") or "No match. Try another spelling (EN/JP/KR) or pass ip=."}
    if res["status"] == "needs_choice":
        return {"query": character, "found": False, "needs_choice": True, "choices": res["choices"],
                "evidence": res.get("evidence"), "reason": res.get("reason"), "errors": res["errors"],
                "hint": "This name matches characters from several franchises with similar Danbooru popularity. "
                        "Ask which one is meant and call again with ip=<id> or a fuller name."}
    c = res["candidate"]
    ipm = kb.load_all().get(c["ip"]["id"]) if c.get("ip") else None
    out: dict[str, Any] = {
        "query": character,
        "found": True,
        "character": {"name": c["name"], "names": c["names"], "ip": c.get("ip"), "danbooru_tag": c.get("danbooru_tag"),
                      "danbooru_copyright": c.get("danbooru_copyright")},
        "other_candidates": [{"name": o["name"], "ip": o.get("ip"), "danbooru_tag": o.get("danbooru_tag")}
                             for o in res["candidates"] if o.get("danbooru_tag") != c.get("danbooru_tag")][:3],
        "official": [],
        "databases": {},
        "wiki": None,
        "danbooru": None,
        "pixiv": None,
        "guideline": None,
        "out_of_scope": OUT_OF_SCOPE,
    }
    if ipm:
        out["official"] = list(ipm.search.get("official_links", []))
        out["guideline"] = {"ip": ipm.id, "status": ipm.status, "retrieved": ipm.retrieved, "summary": ipm.summary,
                            "next_step": f"check_use_case(ip_or_character='{ipm.id}', activities=[...])"}
    else:
        out["guideline"] = {
            "covered": False, "danbooru_copyright": c.get("danbooru_copyright"), "covered_ips": sorted(kb.load_all()),
            "collab_guest_in": c.get("collab_guest_in"), "issue_url": res.get("issue_url"),
            "note": "This character's franchise has no record in the guideline knowledge base. Read the rights holder's "
                    "own fan-work guideline; nothing here grants or denies permission.",
        }
    if ipm and ipm.id == "blue_archive":
        sd = c.get("schaledb") or next(iter(await schaledb.search(character, limit=1)), None)
        if sd:
            out["databases"]["schaledb"] = {
                "profile": sd["profile"], "profile_ja": sd["profile_ja"], "variants": sd["variants"],
                "note": "SchaleDB is a fan-run database; its pages also host images/audio extracted from the game, which this tool does not link.",
            }
    hl = None
    if ipm and ipm.id == "hololive":
        hl = c.get("hololive") or next(iter(await hololive.search(c["name"], 1)), None)
    if hl:
        links = await hololive.talent_links(hl["official_url"])
        out["official"].insert(0, {"label": f"{hl['name_en']} official talent page", "url": hl["official_url"]})
        for label, url in links.get("official_links", {}).items():
            out["official"].insert(1, {"label": f"{hl['name_en']} — {label} (from the official page)", "url": url})
        if links.get("catchphrase"):
            out["databases"]["hololive_official"] = {"catchphrase": links["catchphrase"]}
    if ipm and ipm.search.get("wiki_api"):
        api = ipm.search["wiki_api"]
        hits = await mediawiki.search(api, c["names"].get("en") or c["name"], limit=1)
        if hits:
            out["wiki"] = await mediawiki.page(api, hits[0]["title"])
    if c.get("danbooru_tag"):
        out["danbooru"] = await tag_info(c["danbooru_tag"], ratings=ratings or ["g"], related_limit=15, post_limit=post_limit)
    ja = (c["names"].get("ja") or "").replace(" ", "")  # Pixiv tags are written without spaces
    names = [n for n in (ja, c["names"].get("en"), c["names"].get("ko")) if n]
    out["pixiv"] = {"search_links": pixiv.tag_search_urls(names), "why_link_only": pixiv.WHY_LINK_ONLY}
    return out
