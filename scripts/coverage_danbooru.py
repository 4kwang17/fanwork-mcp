"""Proxy for knowledge-base coverage: the share of top-N Danbooru franchise volume whose copyright tag maps
to a recorded IP, for the current knowledge base and for an earlier git revision.

    uv run python scripts/coverage_danbooru.py [--before 0f6b427] [--top 30]

This is a proxy, not a market measure. Danbooru post counts (fan art uploaded to one image board) stand in
for fan-work volume; other sites, languages and media are not counted, and a tag counts as covered when its
IP has any recorded document, whatever the document covers. Two requests (top copyright tags, then their
implications), cached for a day in the fanwork-mcp HTTP cache with the shared per-host delay and generic
User-Agent. Run it again to refresh the counts.
"""

from __future__ import annotations

import argparse
import asyncio
import subprocess
from pathlib import Path

import yaml

from fanwork_mcp import kb
from fanwork_mcp.net import DAY, fetcher

ROOT = Path(__file__).resolve().parents[1]
GUIDES = "src/fanwork_mcp/data/guidelines"
BASE = "https://danbooru.donmai.us"
FETCH = 60  # tags fetched before exclusions, enough to leave N franchises

# Copyright tags that are not one franchise, or that would count the same posts twice (Danbooru implies the
# parent tag on every child-tag post). Guidelines are per title or per agency, so per-title tags are kept and
# umbrella tags dropped, except where the guideline itself is agency- or franchise-wide (hololive, Madoka).
EXCLUDED = {
    "original": "not a franchise (original characters)",
    "indie_virtual_youtuber": "independent VTubers, no single rights holder",
    "fate_(series)": "umbrella implied by fate/grand_order and other Fate titles",
    "honkai_(series)": "umbrella implied by honkai:_star_rail and honkai_impact_3rd",
    "idolmaster": "umbrella implied by idolmaster_cinderella_girls, idolmaster_shiny_colors and others",
    "hololive_english": "implies hololive; counted inside the agency-wide hololive tag",
    "mahou_shoujo_madoka_magica_(anime)": "implies mahou_shoujo_madoka_magica; counted inside it",
}


def kb_tags_at(ref: str) -> dict[str, str] | None:
    """danbooru_copyright tag -> IP id from the knowledge base at a git revision."""
    try:
        names = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "--name-only", f"{ref}:{GUIDES}"],
                               capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return None
    out: dict[str, str] = {}
    for name in names:
        if not name.endswith(".yaml"):
            continue
        raw = yaml.safe_load(subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:{GUIDES}/{name}"],
                                            capture_output=True, text=True, check=True).stdout)
        for tag in (raw.get("search") or {}).get("danbooru_copyright", []):
            out[tag] = raw["id"]
    return out


def kb_tags_now() -> dict[str, str]:
    return {tag: ip.id for ip in kb.load_all().values() for tag in ip.search.get("danbooru_copyright", [])}


async def fetch() -> tuple[list[dict], list[dict]]:
    tags = await fetcher.get(f"{BASE}/tags.json", {"search[category]": 3, "search[order]": "count", "limit": FETCH,
                                                   "only": "name,post_count"}, ttl=DAY)
    names = ",".join(t["name"] for t in tags)
    implications = await fetcher.get(f"{BASE}/tag_implications.json", {
        "search[antecedent_name_comma]": names, "search[status]": "active", "limit": 200,
        "only": "antecedent_name,consequent_name"}, ttl=DAY)
    await fetcher.aclose()
    return tags, implications


def share(rows: list[dict], covered: dict[str, str]) -> tuple[float, int]:
    total = sum(r["post_count"] for r in rows)
    hit = [r for r in rows if r["name"] in covered]
    return 100.0 * sum(r["post_count"] for r in hit) / total, len(hit)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--before", default="0f6b427", help="git revision for the 'before' knowledge base")
    ap.add_argument("--top", type=int, default=30, help="number of franchise tags after exclusions")
    args = ap.parse_args()

    tags, implications = asyncio.run(fetch())
    rows = [t for t in tags if t["name"] not in EXCLUDED][: args.top]
    kept = {r["name"] for r in rows}
    unhandled = [(i["antecedent_name"], i["consequent_name"]) for i in implications
                 if i["antecedent_name"] in kept and i["consequent_name"] in kept]

    before, after = kb_tags_at(args.before), kb_tags_now()
    print(f"PROXY: share of the top-{args.top} Danbooru copyright tags by post count (after exclusions) whose tag")
    print("maps to a recorded IP. Danbooru volume stands in for fan-work volume; it is not a market measure.\n")
    print("Excluded:")
    counts = {t["name"]: t["post_count"] for t in tags}
    for name, why in EXCLUDED.items():
        print(f"  {name:38} {counts.get(name, 0):>10,}  {why}")
    print(f"\n{'#':>3} {'copyright tag':38} {'posts':>10}  before ({args.before})   after")
    for i, r in enumerate(rows, 1):
        b = (before or {}).get(r["name"], "-") if before is not None else "?"
        print(f"{i:>3} {r['name']:38} {r['post_count']:>10,}  {b:20}  {after.get(r['name'], '-')}")
    total = sum(r["post_count"] for r in rows)
    if before is not None:
        pct, n = share(rows, before)
        print(f"\nBefore ({args.before}): {pct:.1f}% covered ({n}/{len(rows)} tags) of {total:,} posts")
    else:
        print(f"\nBefore: git revision {args.before!r} not readable here; skipped")
    pct, n = share(rows, after)
    print(f"After (working tree):  {pct:.1f}% covered ({n}/{len(rows)} tags) of {total:,} posts")
    uncovered = [r for r in rows if r["name"] not in after][:3]
    print("Largest uncovered:", ", ".join(f"{r['name']} {r['post_count']:,}" for r in uncovered))
    if unhandled:
        print("\nWARNING: implied pairs counted twice (add one side to EXCLUDED):", unhandled)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
