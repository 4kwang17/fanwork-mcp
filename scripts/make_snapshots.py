"""Fetch every official source once and record its text hash in data/snapshots.json.

Run after editing the knowledge base:  uv run python scripts/make_snapshots.py [ip ...]
It also reports, per source, how many quoted excerpts were found on the live page, and prints a
total. A full run (no IP given) drops entries for URLs that no source cites any more.
Only hashes and lengths are stored; the guideline texts themselves are not committed.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import sys
from pathlib import Path

from fanwork_mcp import kb
from fanwork_mcp.refresh import _quotes_for, fetch_source, squash

OUT = Path(__file__).resolve().parents[1] / "src" / "fanwork_mcp" / "data" / "snapshots.json"


async def main(only: list[str]) -> int:
    snaps = json.loads(OUT.read_text()) if OUT.exists() else {}
    bad = 0
    total = found = 0
    for ip in kb.load_all().values():
        if only and ip.id not in only:
            continue
        for doc in ip.documents:
            for src in doc.sources:
                url = src["url"]
                try:
                    got = await fetch_source(src)
                except Exception as e:  # noqa: BLE001
                    print(f"[FAIL] {ip.id}/{doc.id} {url}: {e}")
                    bad += 1
                    continue
                snaps[url] = {"sha256": got["sha256"], "chars": got["chars"], "fetched": dt.date.today().isoformat(),
                              "method": src.get("fetch", "static")}
                if src.get("format") == "image":
                    print(f"[ok]   {ip.id}/{doc.id} {got['chars']} chars (image guideline: quotes not text-checkable)")
                    continue
                quotes = _quotes_for(ip, doc, src.get("lang", ""))
                hay = squash(got["text"])
                missing = [q for q in quotes if squash(q) not in hay]
                flag = "ok" if not missing and not got["problems"] else "WARN"
                bad += bool(missing)
                total += len(quotes)
                found += len(quotes) - len(missing)
                print(f"[{flag:4}] {ip.id}/{doc.id} [{src.get('lang')}] {got['chars']} chars, quotes {len(quotes) - len(missing)}/{len(quotes)} {got['problems'] or ''}")
                for q in missing:
                    print(f"         missing: {q[:90]}")
    print(f"quote checks: {found}/{total} found; sources failed or with missing quotes: {bad}")
    if not only:  # full run: drop entries for URLs the knowledge base no longer cites
        cited = {s["url"] for ip in kb.load_all().values() for d in ip.documents for s in d.sources}
        for url in sorted(set(snaps) - cited):
            print(f"[drop] {url} (no longer a source)")
            del snaps[url]
    OUT.write_text(json.dumps(dict(sorted(snaps.items())), ensure_ascii=False, indent=1) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
