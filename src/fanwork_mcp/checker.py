"""Rule-based use-case checker. Deterministic: same inputs, same report.

The caller (an LLM client) can pass its own judgement through structured inputs
(`transformative`, `creator_type`, `merch_units`, `notes`); without them the engine
uses the verdict written in the knowledge base.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from .kb import IP, REGIONS, SEVERITY, Document

Activity = Literal[
    "non_commercial_fanart",
    "monetized_video",
    "monetized_shorts",
    "uses_game_footage",
    "stream_clips",
    "uses_official_art",
    "uses_official_voice",
    "uses_official_music",
    "sells_merch",
    "commissions",
    "corporate_use",
    "fan_game",
    "ai_generated_visuals",
    "ai_voice_clone",
    "ai_training",
]

# activity -> rule keys to look up, in order (first one a document addresses wins)
ACTIVITY_RULES: dict[str, tuple[str, ...]] = {
    "non_commercial_fanart": ("non_commercial_fan_works",),
    "monetized_video": ("monetized_video",),
    "monetized_shorts": ("monetized_video",),
    "uses_game_footage": ("game_footage", "clips"),
    "stream_clips": ("clips", "game_footage"),
    "uses_official_art": ("official_art",),
    "uses_official_voice": ("official_voice",),
    "uses_official_music": ("official_music",),
    "sells_merch": ("merch_sales",),
    "commissions": ("commissions",),
    "corporate_use": ("corporate_use",),
    "fan_game": ("fan_games",),
    "ai_generated_visuals": ("ai_generated_content",),
    "ai_voice_clone": ("ai_voice_clone",),
    "ai_training": ("ai_training",),
}

ACTIVITY_LABELS = {
    "non_commercial_fanart": "Non-commercial fan art / fan works",
    "monetized_video": "Monetised video (ad revenue)",
    "monetized_shorts": "Monetised Shorts / short-form video",
    "uses_game_footage": "Uses game or stream footage",
    "stream_clips": "Stream clips (切り抜き)",
    "uses_official_art": "Uses official art / sprites as-is",
    "uses_official_voice": "Uses official voice lines",
    "uses_official_music": "Uses official music / BGM",
    "sells_merch": "Sells merch / doujin goods",
    "commissions": "Takes paid commissions",
    "corporate_use": "Made or funded by a company",
    "fan_game": "Fan game",
    "ai_generated_visuals": "AI-generated visuals",
    "ai_voice_clone": "AI voice clone of a character",
    "ai_training": "AI training on official material",
}

COMMERCIAL_ACTIVITIES = {"monetized_video", "monetized_shorts", "sells_merch", "commissions", "corporate_use"}

RISK = {
    "allowed": "low",
    "conditional": "medium — conditions apply",
    "unspecified": "unknown — not covered; ask the rights holder",
    "prohibited": "high",
}

DISCLAIMER = (
    "Not legal advice. This report matches your described activities against short excerpts of the "
    "official fan-work guidelines as they read on the retrieval date. Guidelines change, local law and "
    "platform rules also apply, and rights holders decide individual cases. Read the linked pages and, "
    "for anything commercial, ask the rights holder."
)


def worst(verdicts: list[str]) -> str:
    return max(verdicts, key=lambda v: SEVERITY[v]) if verdicts else "unspecified"


def _quotes(doc: Document, items: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    return [
        {"text": q["text"], "lang": q.get("lang", ""), "url": doc.url_for_lang(q.get("lang"))}
        for q in (items or [])
    ]


def _merch_threshold_note(rule: dict[str, Any], creator_type: str, units: int | None) -> str | None:
    """Compare planned units with a quantity limit. Never changes the verdict: the limit only removes the
    declaration/authorisation step, and the rule's other conditions (e.g. figures, official art) still apply."""
    th = rule.get("thresholds")
    if not th or units is None:
        return None
    limit = th.get("any")
    if limit is None:
        limit = th.get("group") if creator_type == "group" else th.get("individual")
    if limit is None:
        return None
    inclusive = th.get("inclusive", True)
    within = units <= limit if inclusive else units < limit
    sign = "≤" if inclusive else "<"
    if within:
        rest = th.get("within_note") or "The rule's other conditions still apply."
        return f"{units} units per item is within the limit ({sign} {limit}), so no declaration or authorisation is needed for the quantity. {rest}"
    return f"{units} units per item exceeds the limit ({sign} {limit}): apply for authorisation first."


def evaluate_doc(
    doc: Document,
    activity: str,
    *,
    all_activities: list[str],
    creator_type: str,
    merch_units: int | None,
    transformative: bool | None,
) -> dict[str, Any]:
    key = None
    rule: dict[str, Any] = {"verdict": "unspecified"}
    for k in ACTIVITY_RULES[activity]:
        r = doc.rule(k)
        if key is None:
            key, rule = k, r
        if r["verdict"] != "unspecified":
            key, rule = k, r
            break
    verdict = rule["verdict"]
    notes: list[str] = []

    # Caller judgement: was the official material transformed, or copied as-is?
    if transformative is True and "transformative_verdict" in rule:
        if rule["transformative_verdict"] != verdict:
            notes.append("Caller says the material is substantially transformed; using the guideline's creative-use reading.")
        verdict = rule["transformative_verdict"]
    elif transformative is False and "copy_verdict" in rule:
        if rule["copy_verdict"] != verdict:
            notes.append("Caller says official material is copied as-is; the guideline's copy rule applies.")
        verdict = rule["copy_verdict"]

    # Non-commercial-only material combined with a commercial activity in the same project.
    commercial = sorted(set(all_activities) & COMMERCIAL_ACTIVITIES)
    if "non_commercial_only" in rule.get("flags", []) and commercial and verdict != "prohibited":
        verdict = "prohibited"
        notes.append(
            "The guideline limits this official material, used as material in a fan work, to non-commercial use, "
            "but the same project includes " + ", ".join(commercial) + ". Game audio that is only heard inside "
            "gameplay footage is judged under uses_game_footage and monetized_video, not under this row."
        )

    if activity == "sells_merch":
        note = _merch_threshold_note(rule, creator_type, merch_units)
        if note:
            notes.append(note)
        elif rule.get("thresholds"):
            limits = {k: v for k, v in rule["thresholds"].items() if k in ("any", "individual", "group", "inclusive")}
            notes.append("Pass merch_units to compare against the quantity limit: " + str(limits))

    return {
        "document": doc.id,
        "rule": key,
        "verdict": verdict,
        "base_verdict": rule["verdict"],
        "summary": rule.get("summary", ""),
        "conditions": rule.get("conditions", []),
        "quotes": _quotes(doc, rule.get("quotes")),
        "related": [
            {**q, "why": item.get("why", "")}
            for q, item in zip(_quotes(doc, rule.get("related")), rule.get("related") or [])
        ],
        "engine_notes": notes,
    }


def region_groups(ip: IP, region: str) -> list[tuple[str, list[Document]]]:
    """Regions that share the same documents are reported together, e.g. "KR / GLOBAL"."""
    def docs_for(r: str) -> list[Document]:
        return [d for d in ip.documents if r in d.regions or "ALL" in d.regions]

    if region != "ALL":
        return [(region, docs_for(region))]
    named = [r for r in ip.regions() if r != "ALL"]
    if not named:
        return [("ALL", list(ip.documents))]
    if any("ALL" in d.regions for d in ip.documents):
        # An all-region document also covers the regions no document names (KR and GLOBAL next to a
        # JP-only document); report them as their own group instead of dropping them.
        named += [r for r in REGIONS if r not in named]
    groups: dict[tuple[str, ...], list[str]] = {}
    for r in named:
        groups.setdefault(tuple(d.id for d in docs_for(r)), []).append(r)
    by_id = {d.id: d for d in ip.documents}
    return [(" / ".join(regs), [by_id[i] for i in ids]) for ids, regs in groups.items()]


def _region_note(ip: IP, docs: list[Document]) -> str | None:
    if not docs:
        return "No guideline document is recorded for this region."
    if all("ALL" in d.regions for d in docs) and any(r != "ALL" for d in ip.documents for r in d.regions):
        return "No document specific to this region is recorded; only the documents that apply to every region are used."
    return None


def check_use_case(
    ip: IP,
    activities: list[str],
    *,
    region: str = "ALL",
    creator_type: str = "individual",
    merch_units: int | None = None,
    transformative: bool | None = None,
    notes: str | None = None,
    character: dict[str, Any] | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    acts = list(dict.fromkeys(activities))  # dedupe, keep order
    for a in acts:
        if a not in ACTIVITY_RULES:
            raise ValueError(f"unknown activity {a!r}; expected one of {sorted(ACTIVITY_RULES)}")
    if creator_type == "company" and "corporate_use" not in acts:
        acts.append("corporate_use")

    region_reports = []
    for reg, docs in region_groups(ip, region):
        rows = []
        for a in acts:
            per_doc = [
                evaluate_doc(d, a, all_activities=acts, creator_type=creator_type,
                             merch_units=merch_units, transformative=transformative)
                for d in docs
            ]
            addressed = [p["verdict"] for p in per_doc if p["base_verdict"] != "unspecified"]
            v = worst(addressed) if addressed else "unspecified"
            rows.append({"activity": a, "label": ACTIVITY_LABELS[a], "verdict": v, "risk": RISK[v], "by_document": per_doc})
        region_reports.append(
            {
                "region": reg,
                "note": _region_note(ip, docs),
                "documents": [
                    {
                        "id": d.id,
                        "title": d.title,
                        "publisher": d.publisher,
                        "url": d.primary_url,
                        "scope": d.scope,
                        "applicability_note": d.applicability_note,
                        "page_updated": d.page_updated,
                        "scope_quotes": _quotes(d, d.scope_quotes),
                    }
                    for d in docs
                ],
                "activities": rows,
                "verdict": worst([r["verdict"] for r in rows]),
                "required_credits": [
                    {"document": d.id, "text": c["text"], "note": c.get("note"),
                     "quote": _quotes(d, [c["quote"]])[0] if c.get("quote") else None}
                    for d in docs for c in d.credits
                ],
                "credit_notes": [d.credit_note for d in docs if d.credit_note],
                "prohibited_content": [q for d in docs for q in _quotes(d, d.prohibited_content)],
            }
        )

    overall = worst([r["verdict"] for r in region_reports])
    caveats = []
    reported = {d.id: d for _, docs in region_groups(ip, region) for d in docs}  # only documents in the report
    for d in reported.values():
        if d.scope == "publisher-wide":
            caveats.append(f"{d.id}: publisher-wide document, not specific to this title. {d.applicability_note or ''}".strip())
    return {
        "ip": {"id": ip.id, "name": ip.names.get("en", ip.id), "names": ip.names, "rights_holders": ip.rights_holders, "status": ip.status},
        "character": character,
        "inputs": {
            "activities": acts,
            "region": region,
            "creator_type": creator_type,
            "merch_units": merch_units,
            "transformative": transformative,
            "caller_notes": notes,
        },
        "overall_verdict": overall,
        "overall_risk": RISK[overall],
        "regions": region_reports,
        "caveats": caveats,
        "staleness": ip.staleness(today),
        "verdict_order": "prohibited > unspecified > conditional > allowed (a region or report takes its worst row)",
        "disclaimer": DISCLAIMER,
    }
