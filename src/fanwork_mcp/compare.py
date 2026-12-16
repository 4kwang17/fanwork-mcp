"""二次創作ルール早見表 (fan-work rules at a glance): every IP, region group and activity in one call.

Each cell is computed alone, by the same engine as the check_use_case tool:
``checker.check_use_case(ip, [activity], region=region)``. Nothing here decides a verdict;
this module only lays the engine's answers out side by side and counts them. Activities, rule
keys, IPs and documents are read from ``checker`` and ``kb`` on every call, so the grid follows
the knowledge base as it grows.

Marks on a cell:
- dagger (†): the cell's verdict differs when the same project also includes the commercial
  activities (``checker.COMMERCIAL_ACTIVITIES``), i.e. its solo verdict differs from its verdict
  in one stacked check_use_case call. The stacked verdict is given with the mark.
- caveat (※): the document that decided the cell has a scope other than ``title`` (publisher-,
  studio- or agency-wide) or carries an applicability note. The reasons are given with the mark.

Headline facts are counted from the cells on every call; no number is written by hand.
"""

# No `from __future__ import annotations` here: the SDK resolves the tool's annotations against
# module globals, and register() imports them locally.
import json
from collections import Counter
from typing import Any

from . import checker, kb

VERDICT_ORDER = ("allowed", "conditional", "prohibited", "unspecified")

SEMANTICS = (
    "Each cell is check_use_case(ip, [activity], region) for that region group, computed alone. "
    "document/rule/url name the document whose verdict decided the cell (the worst verdict among the "
    "documents that address it) and the URL of that rule's first verbatim quote. 'unspecified' cells "
    "have no document: the recorded documents do not address them. Combine activities with "
    "check_use_case to see project-level interactions; the dagger flags cells where one exists."
)


def all_activities() -> list[str]:
    """Every activity the engine knows, in its own order (read at call time)."""
    return list(checker.ACTIVITY_RULES)


def legend() -> dict[str, str]:
    return {
        "†": "dagger: the verdict differs when the same project also includes a commercial activity ("
        + ", ".join(sorted(checker.COMMERCIAL_ACTIVITIES)) + "); 'stacked' gives that verdict",
        "※": "caveat: the deciding document is not scoped to this title alone (publisher-, studio- or "
        "agency-wide) or carries an applicability note; 'caveat' gives the reason",
        "unspecified": "not addressed in the recorded documents; ask the rights holder, never read it as permission",
    }


def _as_read_on(ips: list[kb.IP]) -> str:
    dates = sorted({ip.retrieved for ip in ips})
    if not dates:
        return ""
    return dates[0] if len(dates) == 1 else f"{dates[0]} to {dates[-1]}"


def _deciding(row: dict[str, Any]) -> dict[str, Any] | None:
    """The first document (in group order) whose verdict equals the row's verdict."""
    addressed = [d for d in row["by_document"] if d["base_verdict"] != "unspecified"]
    return next((d for d in addressed if d["verdict"] == row["verdict"]), None)


def caveat_reasons(doc: kb.Document) -> list[str]:
    """Why a cell decided by this document gets the caveat mark (empty list: no mark)."""
    out = []
    if doc.scope != "title":
        out.append(f"scope: {doc.scope}")
    if doc.applicability_note:
        out.append("applicability_note")
    return out


def _cell(row: dict[str, Any], docs: dict[str, kb.Document], with_quotes: bool) -> dict[str, Any]:
    cell: dict[str, Any] = {"verdict": row["verdict"]}
    dec = _deciding(row)
    if dec is None:
        return cell
    cell["document"] = dec["document"]
    cell["rule"] = dec["rule"]
    quote = (dec["quotes"] or [{}])[0]
    if quote.get("url"):
        cell["url"] = quote["url"]
    if with_quotes and quote.get("text"):
        cell["quote"] = quote["text"]
    reasons = caveat_reasons(docs[dec["document"]])
    if reasons:
        cell["caveat"] = reasons
    return cell


def _resolve(ips: list[str] | None) -> list[kb.IP]:
    if not ips:
        return list(kb.load_all().values())
    out: list[kb.IP] = []
    for name in ips:
        ip = kb.find_ip(name)
        if ip is None:
            raise ValueError(f"Unknown IP {name!r}. Known ids: {', '.join(kb.load_all())}")
        if ip not in out:
            out.append(ip)
    return out


def grid(
    ips: list[str] | None = None,
    activities: list[str] | None = None,
    region: str = "ALL",
    *,
    with_quotes: bool = False,
) -> dict[str, Any]:
    """Return the verdict grid: one row per IP and region group, one cell per activity."""
    known = all_activities()
    acts = list(dict.fromkeys(activities or known))
    for a in acts:
        if a not in checker.ACTIVITY_RULES:
            raise ValueError(f"unknown activity {a!r}; expected one of {known}")
    if region not in ("ALL", *kb.REGIONS):
        raise ValueError(f"unknown region {region!r}; expected ALL or one of {list(kb.REGIONS)}")
    targets = _resolve(ips)
    stacked_with = sorted(checker.COMMERCIAL_ACTIVITIES)
    extra = [a for a in stacked_with if a not in acts]

    groups: list[dict[str, Any]] = []
    documents: dict[str, dict[str, Any]] = {}
    for ip in targets:
        docs = {d.id: d for d in ip.documents}
        rows: dict[str, dict[str, dict[str, Any]]] = {}  # region label -> activity -> row
        meta: dict[str, list[str]] = {}
        notes: dict[str, str | None] = {}
        for a in acts:
            rep = checker.check_use_case(ip, [a], region=region)
            for reg in rep["regions"]:
                rows.setdefault(reg["region"], {})[a] = reg["activities"][0]
                meta.setdefault(reg["region"], [d["id"] for d in reg["documents"]])
                notes.setdefault(reg["region"], reg["note"])
        # The same project doing every listed activity plus every commercial one, in one call.
        stacked = checker.check_use_case(ip, [*acts, *extra], region=region)
        stacked_v = {(reg["region"], r["activity"]): r["verdict"] for reg in stacked["regions"] for r in reg["activities"]}
        for label, by_act in rows.items():
            cells: dict[str, dict[str, Any]] = {}
            for a in acts:
                cell = _cell(by_act[a], docs, with_quotes)
                if stacked_v[(label, a)] != cell["verdict"]:
                    cell["dagger"] = True
                    cell["stacked"] = stacked_v[(label, a)]
                cells[a] = cell
            group = {"ip": ip.id, "name": ip.names.get("en", ip.id), "name_ja": ip.names.get("ja"),
                     "region": label, "retrieved": ip.retrieved, "documents": meta[label], "cells": cells}
            if ip.status != "verified":
                group["status"] = ip.status
            if notes[label]:
                group["note"] = notes[label]
            groups.append(group)
            for doc_id in meta[label]:
                d = docs[doc_id]
                entry = {"title": d.title, "publisher": d.publisher, "scope": d.scope, "url": d.primary_url}
                if d.applicability_note:
                    entry["applicability_note"] = d.applicability_note
                documents.setdefault(doc_id, entry)

    counts, not_addressed = _count(groups, acts)
    read_on = _as_read_on(targets)
    return {
        "as_read_on": read_on,
        "region": region,
        "with_quotes": with_quotes,
        "activities": acts,
        "stacked_with": stacked_with,
        "groups": groups,
        "counts": counts,
        "not_addressed": not_addressed,
        "headline": headline(groups, counts, not_addressed, read_on),
        "documents": documents,
        "legend": legend(),
        "semantics": SEMANTICS,
        "disclaimer": checker.DISCLAIMER,
    }


def _count(groups: list[dict[str, Any]], acts: list[str]) -> tuple[dict[str, int], dict[str, int]]:
    cells = [c for g in groups for c in g["cells"].values()]
    counts = {"groups": len(groups), "activities": len(acts), "cells": len(cells)}
    for v in VERDICT_ORDER:
        counts[v] = sum(c["verdict"] == v for c in cells)
    counts["dagger"] = sum(bool(c.get("dagger")) for c in cells)
    counts["caveat"] = sum(bool(c.get("caveat")) for c in cells)
    not_addressed = {a: sum(g["cells"][a]["verdict"] == "unspecified" for g in groups) for a in acts}
    return counts, not_addressed


def headline(groups: list[dict[str, Any]], counts: dict[str, int], not_addressed: dict[str, int],
             read_on: str) -> list[dict[str, Any]]:
    """Facts for the image and the caller, counted from the cells. Silence is worded as
    'not addressed in the recorded documents as read on <date>', never as permission."""
    m = counts["groups"]
    na = f"not addressed in the recorded documents as read on {read_on}"
    out: list[dict[str, Any]] = []
    top = max(not_addressed.values(), default=0)
    if top:  # with nothing unaddressed there is no "most not addressed" activity to name
        acts = [a for a, n in not_addressed.items() if n == top]
        out.append({"fact": "most_not_addressed", "activities": acts, "count": top, "of": m,
                    "text": f"{', '.join(acts)}: {na}, in {top} of {m} region groups"})
    out.append({"fact": "verdicts", **{v: counts[v] for v in VERDICT_ORDER}, "of": counts["cells"],
                "text": f"{counts['cells']} cells: {counts['allowed']} allowed, {counts['conditional']} conditional, "
                        f"{counts['prohibited']} prohibited; {counts['unspecified']} {na}"})
    to = Counter(c["stacked"] for g in groups for c in g["cells"].values() if c.get("dagger"))
    out.append({"fact": "dagger", "count": counts["dagger"], "to": dict(to),
                "text": f"{counts['dagger']} cells change verdict once the same project is monetised"
                        + (": " + ", ".join(f"{n} to {v}" for v, n in sorted(to.items())) if to else "")})
    why = Counter(r for g in groups for c in g["cells"].values() for r in c.get("caveat", ()))
    out.append({"fact": "caveat", "count": counts["caveat"], "reasons": dict(sorted(why.items())),
                "text": f"{counts['caveat']} cells rest on a document not scoped to that title alone, "
                        "or one with an applicability note"})
    return out


CELL_FIELDS = ["verdict", "document", "rule", "url", "marks"]


def _marks(cell: dict[str, Any]) -> str:
    return ("†" if cell.get("dagger") else "") + ("※" if cell.get("caveat") else "")


def wire(g: dict[str, Any]) -> dict[str, Any]:
    """The compare_ips tool payload: each cell as a short list in CELL_FIELDS order.

    ``["unspecified"]`` for a cell no document addresses; otherwise
    ``[verdict, document, rule, url]`` plus ``marks`` ("†", "※" or "†※") when set and,
    with quotes, the quote text last (marks then "" when unset). The dagger cells, with
    their stacked verdicts, are also listed in ``daggers``; the caveat reasons are the
    deciding document's ``scope`` and ``applicability_note`` in ``documents``.
    """
    with_quotes = bool(g.get("with_quotes"))
    groups = []
    daggers = []
    for grp in g["groups"]:
        cells = {}
        for a, c in grp["cells"].items():
            row = [c["verdict"]]
            if "document" in c:
                row += [c["document"], c["rule"], c.get("url", "")]
                if _marks(c) or "quote" in c:
                    row.append(_marks(c))
                if "quote" in c:
                    row.append(c["quote"])
            if c.get("dagger"):
                daggers.append({"ip": grp["ip"], "region": grp["region"], "activity": a,
                                "alone": c["verdict"], "stacked": c["stacked"]})
            cells[a] = row
        groups.append({**{k: v for k, v in grp.items() if k not in ("cells", "name_ja", "retrieved")}, "cells": cells})
    docs = {k: (v if with_quotes else {f: x for f, x in v.items() if f != "applicability_note"} | (
        {"has_applicability_note": True} if v.get("applicability_note") else {})) for k, v in g["documents"].items()}
    fields = CELL_FIELDS + (["quote"] if with_quotes else [])
    out = {k: v for k, v in g.items() if k not in ("groups", "documents")}
    return {**out, "cell_fields": fields, "groups": groups, "daggers": daggers, "documents": docs}


def to_json(g: dict[str, Any]) -> str:
    """Compact JSON of wire(g), as the compare_ips tool returns it."""
    return json.dumps(wire(g), ensure_ascii=False, separators=(",", ":"))


def register(mcp: Any) -> None:
    """Define the compare_ips tool on an MCPServer (server.py calls this once)."""
    from pathlib import Path
    from typing import Annotated, Literal

    from mcp.server.mcpserver import Image
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import CallToolResult, TextContent
    from pydantic import Field

    from .net import cache_dir

    @mcp.tool(title="Compare fan-work rules across IPs (rules-at-a-glance grid)")
    async def compare_ips(
        ips: Annotated[list[str] | None, Field(description=(
            "IP ids or names to compare (e.g. ['blue_archive', 'ホロライブ', '원신']). Omit for every IP in the knowledge base."))] = None,
        activities: Annotated[list[checker.Activity] | None, Field(description=(
            "Activities to compare, same values as check_use_case. Omit for every activity."))] = None,
        region: Annotated[Literal["ALL", "KR", "JP", "GLOBAL"], Field(description=(
            "ALL = one row per region group with its own documents (e.g. Blue Archive 'JP' and 'KR / GLOBAL'); "
            "KR/JP/GLOBAL = one row per IP for that region."))] = "ALL",
        with_quotes: Annotated[bool, Field(description=(
            "Include the first verbatim quote's text in every cell and the documents' applicability notes (larger output)."))] = False,
        render: Annotated[bool, Field(description="Also render the grid as a stamped ledger PNG (needs Chrome/Chromium) and return it as an image.")] = False,
        output_dir: Annotated[str | None, Field(description="Folder for rendered files (default: the fanwork-mcp cache folder /reports).")] = None,
    ) -> CallToolResult:
        """Compare official fan-work guideline verdicts across IPs in one deterministic grid.

        One row per IP and region group, one cell per activity. Each cell is exactly what
        check_use_case(ip, [activity], region) returns for that group when the activity is checked
        alone, as a list in cell_fields order: verdict (allowed / conditional / prohibited /
        unspecified), the deciding document id, its rule key, the URL of its first verbatim quote,
        and marks. '†' = the verdict differs once the same project is monetised (the 'daggers' list
        gives the stacked verdict; check the real combination with check_use_case). '※' = the
        deciding document is not scoped to this title alone or carries an applicability note (see
        its scope in 'documents'; get_guideline returns the note). 'unspecified' means the recorded
        documents do not address it: never read it as permission. Also returns per-verdict counts,
        per-activity not-addressed counts, headline facts computed from the cells, the documents
        table and a not-legal-advice disclaimer.
        """
        try:
            g = grid(ips, list(activities) if activities else None, region, with_quotes=with_quotes)
        except ValueError as e:
            raise ToolError(str(e)) from e
        content: list[Any] = []
        if render:
            from .render import render_grid_png

            args: dict[str, Any] = {}
            if ips:
                args["ips"] = ips
            if activities:
                args["activities"] = list(activities)
            if region != "ALL":
                args["region"] = region
            args["render"] = True
            call = "compare_ips(" + ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in args.items()) + ")"
            out = await render_grid_png(g, Path(output_dir) if output_dir else cache_dir() / "reports", tool_call=call)
            g["rendered"] = {"png": out["png"], "html": out["html"]}
            content.append(Image(path=out["png"]).to_image_content())
        payload = wire(g)
        content.insert(0, TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, separators=(",", ":"))))
        return CallToolResult(content=content, structured_content=payload)
