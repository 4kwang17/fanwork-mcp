"""Evaluate how check_use_case resolves character names, on the pre-registered fixture.

    uv run python scripts/eval_resolve.py                   # before (base commit) and after (this tree)
    uv run python scripts/eval_resolve.py --only after      # skip the base-commit run
    uv run python scripts/eval_resolve.py --ratios 2,4,8    # also re-run "after" with other dominance ratios
    uv run python scripts/eval_resolve.py --only before --base-src ../base/src --json before.json --workdir W
    uv run python scripts/eval_resolve.py --only after --prior before.json --json all.json --workdir W

Every name in tests/fixtures/resolve_names.yaml is sent in-process as
check_use_case(name, ["sells_merch"]) (the critic's probe call). "before" runs the code and KB of
--base (default 0f6b427, extracted with `git archive`), "after" runs this working tree. Each run gets
a fresh FANWORK_CACHE_DIR: the SchaleDB student index and the hololive talent list are fetched once
and timed separately, then a cold pass (empty HTTP cache for everything else) and a warm pass (same
names again) are timed per name. Live network: Danbooru, SchaleDB, hololive and (after) Wikidata.
Real HTTP requests (cache misses) are counted per host and phase (prefetch, cold, warm). Runs with
--ratios reuse the "after" cache, so their requests and latencies are not cold.

Outcome kinds: verdict (a report under some IP), needs_choice, not_covered, not_found, error.
"Silent wrong-IP verdict" = a verdict whose IP is not the labelled one (any verdict on a name
labelled needs_choice or not_covered counts).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "resolve_names.yaml"


# ----------------------------------------------------------------------------- worker (one code version)

def _expected(entry: dict[str, Any], kb: Any) -> dict[str, Any]:
    if "choice" in entry:
        return {"kind": "needs_choice", "groups": entry["choice"]}
    ip = kb.find_ip(entry["q"])
    if ip is not None:
        return {"kind": "verdict", "ip": ip.id}
    for c in entry["copyright"]:
        m = kb.ip_for_danbooru_copyright(c)
        if m is not None:
            return {"kind": "verdict", "ip": m.id}
    return {"kind": "not_covered", "copyrights": entry["copyright"]}


async def _probe(server: Any, name: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        res = await server.check_use_case(name, ["sells_merch"])
    except Exception as e:  # noqa: BLE001 - the old code raises ToolError for unresolved names
        return {"kind": "error", "error": f"{type(e).__name__}: {e}"[:240], "s": time.perf_counter() - t0}
    dt = time.perf_counter() - t0
    sc = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None) or {}
    if "overall_verdict" in sc:
        ch = sc.get("character") or {}
        return {"kind": "verdict", "ip": sc["ip"]["id"], "character": ch.get("danbooru_tag") or ch.get("name"), "s": dt}
    kind = sc.get("result") or "other"
    out: dict[str, Any] = {"kind": kind, "s": dt}
    if kind == "needs_choice":
        out["choices"] = [{"copyright": c.get("copyright"), "ip": c.get("ip"), "posts": c.get("post_count"),
                           "tag": c.get("danbooru_tag")} for c in sc.get("choices", [])]
    elif kind == "not_covered":
        out["copyright"] = sc.get("copyright")
        out["character"] = (sc.get("character") or {}).get("danbooru_tag")
    return out


async def _worker(src: str, cache: str, ratio: float | None, passes: list[str], block: str) -> None:
    os.environ["FANWORK_CACHE_DIR"] = cache
    sys.path.insert(0, src)
    import logging

    logging.disable(logging.WARNING)
    from fanwork_mcp import kb, search, server  # noqa: E402  (imported from --src on purpose)
    from fanwork_mcp.net import fetcher
    from fanwork_mcp.sources import hololive, schaledb

    # Count real HTTP requests per host and phase: every request that misses the on-disk cache
    # waits for its per-host turn first (a 429 retry waits again and counts again).
    phase = ["prefetch"]
    requests: dict[str, dict[str, int]] = {}
    waited = fetcher._wait_turn

    async def counted_turn(host: str) -> None:
        per = requests.setdefault(phase[0], {})
        per[host] = per.get(host, 0) + 1
        await waited(host)

    fetcher._wait_turn = counted_turn  # type: ignore[method-assign]

    def total() -> int:
        return sum(sum(h.values()) for h in requests.values())

    if ratio is not None and hasattr(search, "DOMINANCE_RATIO"):
        search.DOMINANCE_RATIO = ratio
    entries = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))[block]
    t0 = time.perf_counter()
    await schaledb.index()
    await hololive.talents()
    out: dict[str, Any] = {"src": src, "block": block, "ratio": getattr(search, "DOMINANCE_RATIO", None),
                           "index_prefetch_s": round(time.perf_counter() - t0, 2), "results": [],
                           "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    for e in entries:
        row: dict[str, Any] = {"q": e["q"], "lang": e["lang"], "tags": e.get("tags", []), "expected": _expected(e, kb)}
        for p in passes:
            phase[0] = p
            before = total()
            row[p] = await _probe(server, e["q"])
            row[p]["requests"] = total() - before
        out["results"].append(row)
        print(f"  {e['q']}: {row[passes[0]]['kind']} {row[passes[0]].get('ip') or row[passes[0]].get('copyright') or ''}",
              file=sys.stderr, flush=True)
    await fetcher.aclose()
    out["http_requests"] = requests
    print(json.dumps(out, ensure_ascii=False))


# ----------------------------------------------------------------------------- scoring

def score_row(row: dict[str, Any], kbmap: dict[str, str | None], pass_: str = "cold") -> dict[str, bool]:
    exp, got = row["expected"], row[pass_]
    correct = False
    if exp["kind"] == "verdict":
        correct = got["kind"] == "verdict" and got.get("ip") == exp["ip"]
    elif exp["kind"] == "not_covered":
        correct = got["kind"] == "not_covered" and got.get("copyright") in exp["copyrights"]
    elif exp["kind"] == "needs_choice" and got["kind"] == "needs_choice":
        offered = {c.get("copyright") for c in got.get("choices", [])} | {c.get("ip") for c in got.get("choices", [])}
        correct = all(any(t in offered or kbmap.get(t) in offered for t in g) for g in exp["groups"])
    silent_wrong = got["kind"] == "verdict" and not (exp["kind"] == "verdict" and got.get("ip") == exp["ip"])
    honest = exp["kind"] in ("needs_choice", "not_covered") and got["kind"] == exp["kind"]
    return {"correct": correct, "silent_wrong": silent_wrong, "honest": honest, "error": got["kind"] == "error"}


def summary(run: dict[str, Any], kbmap: dict[str, str | None]) -> dict[str, Any]:
    rows = run["results"]

    def subset(pred: Any) -> list[dict[str, Any]]:
        return [r for r in rows if pred(r)]

    def rate(rs: list[dict[str, Any]], key: str) -> str:
        n = sum(score_row(r, kbmap)[key] for r in rs)
        return f"{n}/{len(rs)}"

    probes = subset(lambda r: "probe" in r["tags"])
    covered = subset(lambda r: r["expected"]["kind"] == "verdict")
    nonanswer = subset(lambda r: r["expected"]["kind"] in ("needs_choice", "not_covered"))
    korean = subset(lambda r: r["lang"] == "ko")
    kinds: dict[str, int] = {}
    for r in rows:
        kinds[r["cold"]["kind"]] = kinds.get(r["cold"]["kind"], 0) + 1
    out = {
        "names": len(rows),
        "silent_wrong_ip_verdicts": rate(rows, "silent_wrong"),
        "silent_wrong_ip_verdicts_21_probes": rate(probes, "silent_wrong"),
        "correct_all": rate(rows, "correct"),
        "correct_ip_rate_covered_labels": rate(covered, "correct"),
        "honest_non_answer_where_labelled": rate(nonanswer, "honest"),
        "correct_korean": rate(korean, "correct"),
        "errors": rate(rows, "error"),
        "outcome_kinds_cold": kinds,
        "index_prefetch_s": run.get("index_prefetch_s"),
    }
    for p in ("cold", "warm"):
        ts = [r[p]["s"] for r in rows if p in r]
        if ts:
            out[f"median_latency_{p}_s"] = round(statistics.median(ts), 3)
            out[f"max_latency_{p}_s"] = round(max(ts), 3)
    reqs = run.get("http_requests") or {}
    for p in ("prefetch", "cold", "warm"):
        per = reqs.get(p, {})
        out[f"http_{p}_danbooru"] = per.get("danbooru.donmai.us", 0)
        out[f"http_{p}_wikidata"] = per.get("www.wikidata.org", 0)
        out[f"http_{p}_other_hosts"] = sum(v for h, v in per.items() if h not in ("danbooru.donmai.us", "www.wikidata.org"))
    return out


# ----------------------------------------------------------------------------- driver

def _run_worker(src: Path, cache: Path, ratio: float | None, passes: str, block: str) -> dict[str, Any]:
    cmd = [sys.executable, str(Path(__file__).resolve()), "--worker", "--src", str(src), "--cache", str(cache), "--passes", passes,
           "--block", block]
    if ratio is not None:
        cmd += ["--ratio", str(ratio)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, check=True)
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _extract(base: str, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / "src.tar"
    with archive.open("wb") as f:
        subprocess.run(["git", "-C", str(ROOT), "archive", base, "src"], stdout=f, check=True)
    with tarfile.open(archive) as t:
        t.extractall(dest, filter="data")
    return dest / "src"


def _kbmap() -> dict[str, str | None]:
    sys.path.insert(0, str(ROOT / "src"))
    from fanwork_mcp import kb

    return {c: ip.id for ip in kb.load_all().values() for c in ip.search.get("danbooru_copyright", [])}


def _fmt_row(r: dict[str, Any], kbmap: dict[str, str | None]) -> str:
    got = r["cold"]
    what = got.get("ip") or got.get("copyright") or ""
    if got["kind"] == "needs_choice":
        what = " | ".join(f"{c.get('copyright')}={c.get('posts')}" for c in got.get("choices", []))
    if got["kind"] == "error":
        what = got["error"][:60]
    s = score_row(r, kbmap)
    flag = "WRONG" if s["silent_wrong"] else ("ok" if s["correct"] else "-")
    exp = r["expected"]
    e = exp.get("ip") or exp["kind"]
    return f"{r['q'][:26]:<26} exp={e:<17} got={got['kind']:<12} {what[:58]:<58} {flag}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--src")
    ap.add_argument("--cache")
    ap.add_argument("--ratio", type=float)
    ap.add_argument("--passes", default="cold,warm")
    ap.add_argument("--base", default="0f6b427", help="commit for the 'before' run")
    ap.add_argument("--base-src", help="src/ of a checkout of --base (e.g. a git worktree) to use instead of git archive")
    ap.add_argument("--block", default="names",
                    help="fixture list to run: names (the 58 pre-registered in 1d704bb) or a later dated block such as heldout_2026_12_17")
    ap.add_argument("--prior", help="JSON from an earlier --json run: its runs join the tables without being re-run")
    ap.add_argument("--only", choices=["before", "after"])
    ap.add_argument("--ratios", default="", help="extra dominance ratios for the 'after' code, e.g. 2,4,8")
    ap.add_argument("--json", help="write all raw results here")
    ap.add_argument("--workdir", help="where caches and the extracted base go (default: a temp dir)")
    a = ap.parse_args()
    if a.worker:
        asyncio.run(_worker(a.src, a.cache, a.ratio, a.passes.split(","), a.block))
        return

    work = Path(a.workdir or tempfile.mkdtemp(prefix="fanwork-eval-"))
    work.mkdir(parents=True, exist_ok=True)
    kbmap = _kbmap()
    from fanwork_mcp import search

    registered = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))["dominance_ratio"]
    if getattr(search, "DOMINANCE_RATIO", None) != registered:
        sys.exit(f"search.DOMINANCE_RATIO={getattr(search, 'DOMINANCE_RATIO', None)} differs from the pre-registered R={registered}")
    runs: dict[str, Any] = json.loads(Path(a.prior).read_text(encoding="utf-8"))["runs"] if a.prior else {}
    if a.only != "after":
        print(f"[before] {a.base}", file=sys.stderr)
        base_src = Path(a.base_src) if a.base_src else _extract(a.base, work / "base")
        runs["before"] = _run_worker(base_src, work / "cache-before", None, "cold,warm", a.block)
    if a.only != "before":
        print("[after] working tree", file=sys.stderr)
        runs["after"] = _run_worker(ROOT / "src", work / "cache-after", None, "cold,warm", a.block)
        for r in [float(x) for x in a.ratios.split(",") if x.strip()]:
            print(f"[after, R={r:g}] (cache reused from the after run)", file=sys.stderr)
            runs[f"after_R{r:g}"] = _run_worker(ROOT / "src", work / "cache-after", r, "cold", a.block)

    for name, run in runs.items():
        print(f"\n=== {name} (R={run.get('ratio')}) ===")
        for r in run["results"]:
            print(_fmt_row(r, kbmap))
    print("\n=== summary ===")
    keys = list(next(iter(runs.values())) and summary(next(iter(runs.values())), kbmap))
    table = {name: summary(run, kbmap) for name, run in runs.items()}
    for k in keys:
        print(f"{k:<38}" + "".join(f"{str(table[n].get(k, '')):>22}" for n in table))
    print(f"{'':<38}" + "".join(f"{n:>22}" for n in table))
    if a.json:
        Path(a.json).write_text(json.dumps({"runs": runs, "summary": table}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
