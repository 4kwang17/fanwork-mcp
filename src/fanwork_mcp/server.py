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

from . import checker, kb, refresh, search
from .net import cache_dir

INSTRUCTIONS = """\
fanwork-mcp answers two questions for fan creators (二次創作 / 2차 창작):
1) Where are the official and community resources for this character? (search_character,
   character_resources, tag_info: SchaleDB, Danbooru, wikis, hololive official pages; links only)
2) What do the rights holder's official fan-work guidelines say about my planned use?
   (list_ips, get_guideline, check_use_case, refresh_guideline)

The guideline knowledge base is hand-transcribed from official pages with verbatim excerpts and URLs.
Anything a guideline does not address is reported as "unspecified" — never treat that as permission.
You (the client model) supply judgement through structured inputs such as `transformative`,
`creator_type` and `merch_units`; the server itself makes no LLM calls. Always pass on the disclaimer:
this is not legal advice.
"""

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = MCPServer("fanwork", instructions=INSTRUCTIONS, version="0.1.0")

IpId = Annotated[str, Field(description="IP id from list_ips (e.g. 'blue_archive', 'hololive', 'genshin_impact') or a name/alias in EN/JA/KO such as 'ブルアカ' or '원신'.")]
Region = Literal["ALL", "KR", "JP", "GLOBAL"]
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
    region: Annotated[Region, Field(description="Only documents that apply to this region. ALL = every document.")] = "ALL",
    rule: Annotated[str | None, Field(description=f"Optional single rule key: one of {', '.join(kb.RULE_KEYS)}.")] = None,
) -> dict[str, Any]:
    """Return the structured guideline record for one IP: rights holders, official URLs per region,
    and for each rule (non-commercial fan works, monetised video, game footage, official art/voice/music,
    merch sales, commissions, corporate use, fan games, AI generation, AI training/voice cloning) a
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
            "sources": [{k: s[k] for k in ("url", "lang", "fetch") if k in s} for s in d.sources],
            "credits": d.credits, "credit_note": d.credit_note, "prohibited_content": d.prohibited_content,
            "rules": rules,
        })
    return {"id": found.id, "names": found.names, "rights_holders": found.rights_holders, "status": found.status,
            "summary": found.summary, **found.staleness(), "documents": docs, "disclaimer": checker.DISCLAIMER}


@mcp.tool(title="Check a fan-work use case against official guidelines")
async def check_use_case(
    ip_or_character: Annotated[str, Field(description="IP id/name ('blue_archive', 'ホロライブ') or a character name in EN/JA/KO ('Hoshino', '小鳥遊ホシノ', '호시노'); characters are resolved to their IP.")],
    activities: Annotated[list[checker.Activity], Field(description=(
        "What the project does. monetized_video/monetized_shorts = ad revenue; uses_game_footage = gameplay or stream footage; "
        "stream_clips = VTuber clip (切り抜き) channels; uses_official_art/voice/music = official assets used directly; "
        "sells_merch = doujin/goods sales; commissions = paid commissions; corporate_use = made/funded by a company; "
        "fan_game; ai_generated_visuals; ai_voice_clone = synthetic voice of a character/talent; ai_training = training on official material."), min_length=1)],
    region: Annotated[Region, Field(description="Where the work is published/sold. ALL reports every region group separately.")] = "ALL",
    creator_type: Annotated[Literal["individual", "group", "company"], Field(description="'company' also checks corporate-use rules.")] = "individual",
    merch_units: Annotated[int | None, Field(description="Planned units per merch item, compared with quantity limits (HoYoverse titles).", ge=0)] = None,
    transformative: Annotated[bool | None, Field(description=(
        "Your judgement: true = official material is substantially transformed with creative input; false = used as-is "
        "or with trivial edits (crop, recolour, re-upload). null = unknown; the guideline's default reading is used."))] = None,
    notes: Annotated[str | None, Field(description="Free-text context echoed back in the report (not interpreted).")] = None,
    render: Annotated[bool, Field(description="Also render the report as a stamped review-sheet PNG (needs Chrome/Chromium) and return it as an image.")] = False,
    output_dir: Annotated[str | None, Field(description="Folder for rendered files (default: the fanwork-mcp cache folder /reports).")] = None,
) -> CallToolResult:
    """Check a planned fan work against the official fan-work guidelines of its IP.

    Returns per region group and per activity: a verdict (allowed / conditional / prohibited /
    unspecified), risk level, the cited official excerpt(s) with URL, conditions, deterministic engine
    notes (e.g. 'voice lines are non-commercial-only but the project is monetised'), required credit
    text, prohibited-content clauses, caveats for publisher-wide documents, a staleness warning when
    the snapshot is older than 180 days, and a not-legal-advice disclaimer. 'unspecified' means the
    guideline does not address it: ask the rights holder rather than assuming permission.
    """
    target = kb.find_ip(ip_or_character)
    character = None
    if target is None:
        found = await search.search_character(ip_or_character, limit=1)
        cand = next(iter(found["candidates"]), None)
        if not cand or not cand.get("ip"):
            raise ToolError(f"Could not resolve {ip_or_character!r} to an IP in the knowledge base. Use list_ips or pass the IP id.")
        target = kb.load_all()[cand["ip"]["id"]]
        character = {"name": cand["name"], "names": cand["names"], "danbooru_tag": cand.get("danbooru_tag")}
    report = checker.check_use_case(target, list(activities), region=region, creator_type=creator_type,
                                    merch_units=merch_units, transformative=transformative, notes=notes, character=character)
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
    Danbooru tag and post count. Sources: SchaleDB (Blue Archive students), hololive official talent
    list, Danbooru wiki other-names and tag search. Use the result's ip.id with check_use_case and the
    danbooru_tag with tag_info.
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


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
