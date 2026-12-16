"""fanwork-mcp: subculture character lookup + official fan-work guideline checker (MCP, stdio)."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent
from pydantic import Field

from . import __version__, checker, compare, kb, refresh, search
from .net import cache_dir

INSTRUCTIONS = """\
fanwork-mcp checks planned fan works (二次創作 / 2차 창작) against official fan-work guidelines:
1) What do the rights holder's official guidelines say about this planned use, per region?
   (check_use_case for one IP or character; compare_ips for many IPs at once; get_guideline,
   list_ips; refresh_guideline re-checks the official pages)
2) Supporting lookups, links and metadata only: which IP a character belongs to and where its
   official pages are (search_character, character_resources, tag_info: SchaleDB, Danbooru,
   wikis, hololive official pages).

The guideline knowledge base is hand-transcribed from official pages with verbatim excerpts and URLs.
Anything a guideline does not address is reported as "unspecified" — never treat that as permission.
A character name is only turned into a verdict when it clearly belongs to one covered IP. Otherwise
check_use_case answers result="needs_choice" (several franchises share the name: ask the user, then call
again with ip=) or result="not_covered" (the character's franchise has no record: no verdict, never
permission). Relay those answers as they are instead of guessing an IP.
You (the client model) supply judgement through structured inputs such as `transformative`,
`creator_type` and `merch_units`; the server itself makes no LLM calls. Always pass on the disclaimer:
this is not legal advice.
"""

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = MCPServer("fanwork", instructions=INSTRUCTIONS, version=__version__)

IpId = Annotated[str, Field(description="IP id from list_ips (e.g. 'blue_archive', 'hololive', 'genshin_impact') or a name/alias in EN/JA/KO such as 'ブルアカ' or '원신'.")]
Region = Literal["ALL", "KR", "JP", "GLOBAL"]
REGION_HELP = ("KR = Korea, JP = Japan, GLOBAL = every other region (US, EU, TW, SEA and so on use GLOBAL). "
               "ALL reports every region group separately.")
Rating = Literal["g", "s", "q", "e"]


def _ip_or_error(ip: str) -> kb.IP:
    found = kb.find_ip(ip)
    if found is None:
        raise ToolError(f"Unknown IP {ip!r}. Known ids: {', '.join(kb.load_all())}")
    return found


@mcp.tool(title="List IPs with fan-work guidelines")
def list_ips() -> dict[str, Any]:
    """List every IP (game / VTuber agency) in the guideline knowledge base.

    Returns, per IP: id (use it in other tools), names in EN/JA/KO, aliases, regions covered,
    verification status, retrieval date with a staleness flag (stale after 180 days), and the
    official guideline documents with their URLs. Call this first when unsure which id to use.
    """
    out = []
    for ip in kb.load_all().values():
        out.append({
            "id": ip.id,
            "names": ip.names,
            "aliases": ip.aliases[:8],
            "kind": ip.kind,
            "status": ip.status,
            "regions": ip.regions(),
            "summary": ip.summary,
            **ip.staleness(),
            "documents": [{"id": d.id, "title": d.title, "publisher": d.publisher, "regions": d.regions,
                           "scope": d.scope, "url": d.primary_url} for d in ip.documents],
        })
    return {"ips": out, "rule_keys": list(kb.RULE_KEYS), "activities": list(checker.ACTIVITY_RULES)}


@mcp.tool(title="Get an IP's fan-work guideline")
def get_guideline(
    ip: IpId,
    region: Annotated[Region, Field(description="Only documents that apply to this region. " + REGION_HELP)] = "ALL",
    rule: Annotated[str | None, Field(description=f"Optional single rule key: one of {', '.join(kb.RULE_KEYS)}.")] = None,
) -> dict[str, Any]:
    """Return the structured guideline record for one IP: rights holders, official URLs per region,
    and for each rule (non-commercial fan works, monetised video, game footage, official art/voice/music,
    merch sales, commissions, corporate use, fan games, AI-generated content, AI voice cloning, AI training) a
    verdict (allowed / conditional / prohibited / unspecified), a paraphrased summary, conditions and
    short verbatim quotes with their source URL. Also lists required credits and prohibited content.
    """
    found = _ip_or_error(ip)
    if rule and rule not in kb.RULE_KEYS:
        raise ToolError(f"Unknown rule {rule!r}; expected one of {list(kb.RULE_KEYS)}")
    docs = []
    for d in found.documents:
        if region != "ALL" and not (region in d.regions or "ALL" in d.regions):
            continue
        rules = {k: copy.deepcopy(d.rule(k)) for k in ([rule] if rule else kb.RULE_KEYS)}
        for r in rules.values():
            for q in r.get("quotes", []) or []:
                q.setdefault("url", d.url_for_lang(q.get("lang")))
        docs.append({
            "id": d.id, "title": d.title, "publisher": d.publisher, "regions": d.regions, "scope": d.scope,
            "applicability_note": d.applicability_note, "page_updated": d.page_updated,
            "scope_quotes": [{**q, "url": q.get("url") or d.url_for_lang(q.get("lang"))} for q in d.scope_quotes],
            "sources": [{k: s[k] for k in ("url", "lang", "fetch") if k in s} for s in d.sources],
            "credits": d.credits, "credit_note": d.credit_note, "prohibited_content": d.prohibited_content,
            "rules": rules,
        })
    return {"id": found.id, "names": found.names, "rights_holders": found.rights_holders, "status": found.status,
            "summary": found.summary, **found.staleness(), "documents": docs, "disclaimer": checker.DISCLAIMER}


@mcp.tool(title="Check a fan-work use case against official guidelines")
async def check_use_case(
    ip_or_character: Annotated[str, Field(description=(
        "IP id/name ('blue_archive', 'ホロライブ') or a character name in EN/JA/KO ('Hoshino', '小鳥遊ホシノ', '호시노'). "
        "A character is resolved to its IP only when that is unambiguous; otherwise the result is needs_choice or "
        "not_covered with no verdict."))],
    activities: Annotated[list[checker.Activity], Field(description=(
        "What the project does. monetized_video/monetized_shorts = ad revenue; uses_game_footage = gameplay or stream footage; "
        "stream_clips = VTuber clip (切り抜き) channels; uses_official_art = official artwork/sprites used directly; "
        "uses_official_voice/uses_official_music = official voice lines or music used as material in the work (BGM, "
        "voice clips, remixes); game audio that is only heard inside gameplay footage is covered by uses_game_footage, "
        "so do not add these for it; "
        "sells_merch = doujin/goods sales; commissions = paid commissions; corporate_use = made/funded by a company; "
        "fan_game; ai_generated_visuals; ai_voice_clone = synthetic voice of a character/talent; ai_training = training on official material."), min_length=1)],
    region: Annotated[Region, Field(description="Where the work is published or sold. " + REGION_HELP)] = "ALL",
    creator_type: Annotated[Literal["individual", "group", "company"], Field(description="'company' also checks corporate-use rules.")] = "individual",
    merch_units: Annotated[int | None, Field(description="Planned units per merch item, compared with quantity limits (HoYoverse titles).", ge=0)] = None,
    transformative: Annotated[bool | None, Field(description=(
        "Leave null unless the user described how official material (art, sprites, voice, music, footage) is used. "
        "Then: true = substantially transformed with creative input; false = used as-is or with trivial edits "
        "(crop, recolour, re-upload). null = the guideline's default reading is used. Drawing a character yourself "
        "says nothing about this field."))] = None,
    notes: Annotated[str | None, Field(description="Free-text context echoed back in the report (not interpreted).")] = None,
    render: Annotated[bool, Field(description="Also render the report as a stamped review-sheet PNG (needs Chrome/Chromium) and return it as an image.")] = False,
    output_dir: Annotated[str | None, Field(description="Folder for rendered files (default: the fanwork-mcp cache folder /reports).")] = None,
    ip: Annotated[str | None, Field(description=(
        "Only when ip_or_character is a character name: the IP id the user means, e.g. after a needs_choice answer "
        "('Yuuka' with ip='blue_archive'). Leave null otherwise."))] = None,
) -> CallToolResult:
    """Check a planned fan work against the official fan-work guidelines of its IP.

    Returns per region group and per activity: a verdict (allowed / conditional / prohibited /
    unspecified), risk level, the cited official excerpt(s) with URL, conditions, deterministic engine
    notes (e.g. 'voice lines are non-commercial-only but the project is monetised'), required credit
    text, prohibited-content clauses, caveats for publisher-wide documents, a staleness warning when
    the snapshot is older than 180 days, and a not-legal-advice disclaimer. 'unspecified' means the
    guideline does not address it: ask the rights holder rather than assuming permission.

    Character names never get a verdict under a guessed IP. result='needs_choice' (no verdict, no render):
    exact-name matches span several franchises and none has 4x the Danbooru posts of the next; ask the
    user and call again with ip=. result='not_covered' (no verdict): the character's own franchise
    (Danbooru copyright) has no record here; it carries the covered IP ids and a prefilled issue URL.
    """
    target = kb.find_ip(ip_or_character)
    character = None
    resolution = None
    if target is None:
        res = await search.resolve(ip_or_character, ip=ip)
        if res["status"] == "error":
            raise ToolError(res["error"])
        if res["status"] in ("needs_choice", "not_covered"):
            return _no_verdict(res, render)
        if res["status"] != "resolved":
            raise ToolError(_not_found_message(ip_or_character, res))
        cand = res["candidate"]
        target = kb.load_all()[cand["ip"]["id"]]
        character = {"name": cand["name"], "names": cand["names"], "danbooru_tag": cand.get("danbooru_tag")}
        resolution = {"query": ip_or_character, "status": "resolved", "matched_by": cand["matched_by"],
                      "danbooru_post_count": cand.get("danbooru_post_count"), "danbooru_copyright": cand.get("danbooru_copyright"),
                      "evidence": res.get("evidence"), "other_matches": res.get("other_matches"), "errors": res.get("errors")}
    report = checker.check_use_case(target, list(activities), region=region, creator_type=creator_type,
                                    merch_units=merch_units, transformative=transformative, notes=notes, character=character)
    if resolution:
        report["name_resolution"] = resolution
    content: list[Any] = []
    if render:
        from .render import render_png
        args = {"ip_or_character": ip_or_character, "activities": list(activities)}
        if region != "ALL":
            args["region"] = region
        call = "check_use_case(" + ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in args.items()) + ")"
        paths = await render_png(report, Path(output_dir) if output_dir else cache_dir() / "reports", tool_call=call)
        report["rendered"] = paths
        content.append(Image(path=paths["png"]).to_image_content())
    content.insert(0, TextContent(type="text", text=json.dumps(report, ensure_ascii=False, indent=1)))
    return CallToolResult(content=content, structured_content=report)


def _no_verdict(res: dict[str, Any], render: bool) -> CallToolResult:
    q = res["query"]
    if res["status"] == "needs_choice":
        n = len({c["ip"] if c["ip"] != "not covered" else c["copyright"] for c in res["choices"]})
        payload: dict[str, Any] = {
            "result": "needs_choice",
            "verdict": None,
            "query": q,
            "message": (f"{q!r} matches characters from {n} franchises and none is dominant "
                        f"(a match needs {res['ratio']:g}x the Danbooru posts of the next franchise). No verdict was issued. "
                        "Ask the user which character they mean, then call check_use_case again with ip=<id> "
                        "(choices marked 'not covered' have no guideline record)."),
            "choices": res["choices"],
            "evidence": res.get("evidence"),
        }
        if res.get("reason"):
            payload["reason"] = res["reason"]
    else:
        c = res["candidate"]
        payload = {
            "result": "not_covered",
            "verdict": None,
            "query": q,
            "character": {k: c.get(k) for k in ("name", "names", "danbooru_tag", "danbooru_post_count")},
            "copyright": c.get("danbooru_copyright"),
            "message": (f"{q!r} resolves to {c['name']} from the Danbooru copyright {c.get('danbooru_copyright')!r}, which has no "
                        "record in the fan-work guideline knowledge base. No verdict was issued: this is not permission. "
                        "Read that rights holder's own guideline, or request coverage with issue_url."),
            "covered_ips": sorted(kb.load_all()),
            "issue_url": res.get("issue_url"),
            "evidence": res.get("evidence"),
        }
        if c.get("collab_guest_in"):
            payload["collaboration"] = (f"Also appears in {c['collab_guest_in']} as a collaboration character; that IP's "
                                        "guideline is not applied to a guest from another franchise.")
        if res.get("other_matches"):
            payload["other_matches"] = res["other_matches"]
    if res.get("collab_appearances"):
        payload["collab_appearances"] = res["collab_appearances"]
    if render:
        payload["rendered"] = None
        payload["render_note"] = "Nothing was rendered because no verdict was issued."
    payload["errors"] = res.get("errors", [])
    payload["disclaimer"] = checker.DISCLAIMER
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, indent=1))],
                          structured_content=payload)


def _not_found_message(query: str, res: dict[str, Any]) -> str:
    why = res.get("reason") or "no exact name match in SchaleDB, the hololive talent list, Danbooru or Wikidata (ko/ja)"
    errs = f" Source errors: {'; '.join(res['errors'])}." if res.get("errors") else ""
    return (f"Could not resolve {query!r} to a character ({why}).{errs} Try the full name or another spelling (EN/JA/KO), "
            f"call search_character, or pass an IP id. Covered IPs: {', '.join(kb.load_all())}.")


@mcp.tool(title="Re-fetch an IP's official guideline pages and detect changes")
async def refresh_guideline(ip: IpId) -> dict[str, Any]:
    """Re-download the official guideline pages for one IP and compare them with the snapshot shipped
    in the knowledge base (SHA-256 of the normalised guideline text). Also checks that every quoted
    excerpt is still present on the live page and, from the second run on this machine, returns a
    unified diff against the previous fetch. No LLM is involved. JS-rendered pages use headless
    Chrome/Chromium via Playwright. Result 'needs_review': true means a human should re-read the page.
    """
    return await refresh.refresh_ip(_ip_or_error(ip))


@mcp.tool(title="Search a character across subculture databases")
async def search_character(
    query: Annotated[str, Field(description="Character name or alias in any of EN/JA/KO, e.g. 'Hoshino', '小鳥遊ホシノ', '호시노', 'Pekora', 'イシュメール'.")],
    ip: Annotated[str | None, Field(description="Optional IP id or name to restrict results.")] = None,
    limit: Annotated[int, Field(ge=1, le=10)] = 5,
) -> dict[str, Any]:
    """Resolve a character name/alias to candidate characters with their IP, names in EN/JA/KO,
    Danbooru tag, post count and own franchise (Danbooru copyright). Sources: SchaleDB (Blue Archive
    students), hololive official talent list, Danbooru wiki other-names and tag names (exact name
    matches only), and Wikidata for Korean/Japanese names nothing else matched. 'resolution' says
    what check_use_case would do: resolved, needs_choice, not_covered or not_found. Use ip.id with
    check_use_case and danbooru_tag with tag_info.
    """
    return await search.search_character(query, ip=ip, limit=limit)


@mcp.tool(title="Collect a character's resources and links")
async def character_resources(
    character: Annotated[str, Field(description="Character name or alias (EN/JA/KO).")],
    ip: Annotated[str | None, Field(description="Optional IP id or name to disambiguate.")] = None,
    post_limit: Annotated[int, Field(ge=0, le=20, description="Number of top-scored Danbooru post links to include.")] = 5,
    ratings: Annotated[list[Rating], Field(description="Danbooru ratings for sample posts: g=general (default), s=sensitive, q=questionable. 'e' is ignored here.")] = ["g"],  # noqa: B006
) -> dict[str, Any]:
    """Gather links and metadata for one character: official sites/channels for its IP (and, for
    hololive talents, the official talent page with YouTube/X links), SchaleDB profile data for Blue
    Archive students (school, club, voice actor, illustrator, costume variants), a wiki page with a short
    attributed excerpt, Danbooru tag info with general-rated sample post links, Pixiv tag-search links,
    and a pointer to the IP's guideline summary. Returns links, never re-hosted images. Ripped/datamined
    asset archives are intentionally excluded.
    """
    return await search.character_resources(character, ip=ip, post_limit=post_limit, ratings=[r for r in ratings if r != "e"])


@mcp.tool(title="Danbooru tag info")
async def tag_info(
    tag: Annotated[str, Field(description="Danbooru tag, e.g. 'hoshino_(blue_archive)' or 'usada_pekora'. Spaces become underscores; aliases are followed.")],
    ratings: Annotated[list[Rating], Field(description="Ratings to count and sample: g (default), s, q, e. 'e' only counts if allow_explicit is true.")] = ["g"],  # noqa: B006
    allow_explicit: Annotated[bool, Field(description="Must be true to include rating:e (explicit) in counts and samples.")] = False,
    related_limit: Annotated[int, Field(ge=0, le=50)] = 20,
    post_limit: Annotated[int, Field(ge=0, le=20)] = 5,
) -> dict[str, Any]:
    """Danbooru tag information: category, total post count, post counts per requested rating, wiki
    excerpt and other names (often JA/KO/ZH names), related tags with categories (copyright, character,
    general), the matching IP in the guideline knowledge base, and top-scored sample post links limited
    to the requested ratings (general only by default; explicit never without allow_explicit=true).
    """
    return await search.tag_info(tag, ratings=list(ratings), allow_explicit=allow_explicit,
                                 related_limit=related_limit, post_limit=post_limit)


compare.register(mcp)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
