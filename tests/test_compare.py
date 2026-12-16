"""compare_ips grid: every cell is the engine's own answer for that activity alone. Offline."""

import html
import re

from fanwork_mcp import checker, compare, kb, render


def test_every_grid_cell_is_check_use_case_alone():
    g = compare.grid()
    acts = list(checker.ACTIVITY_RULES)
    docs = {d.id: d for ip in kb.load_all().values() for d in ip.documents}
    cells = {(grp["ip"], grp["region"], a): c for grp in g["groups"] for a, c in grp["cells"].items()}
    checked = dagger = caveat = 0
    for ip in kb.load_all().values():
        stacked = checker.check_use_case(ip, acts)  # one project doing everything
        stacked_v = {(r["region"], row["activity"]): row["verdict"] for r in stacked["regions"] for row in r["activities"]}
        for a in acts:
            for reg in checker.check_use_case(ip, [a])["regions"]:
                row = reg["activities"][0]
                cell = cells[(ip.id, reg["region"], a)]
                assert cell["verdict"] == row["verdict"], (ip.id, reg["region"], a)
                flips = stacked_v[(reg["region"], a)] != row["verdict"]
                assert bool(cell.get("dagger")) == flips, (ip.id, reg["region"], a)
                assert cell.get("stacked") == (stacked_v[(reg["region"], a)] if flips else None)
                dagger += flips
                addressed = [d for d in row["by_document"] if d["base_verdict"] != "unspecified"]
                deciding = next((d for d in addressed if d["verdict"] == row["verdict"]), None)
                if deciding is None:
                    assert row["verdict"] == "unspecified" and not {"document", "rule", "url", "caveat"} & set(cell)
                else:
                    assert (cell["document"], cell["rule"], cell["url"]) == (
                        deciding["document"], deciding["rule"], deciding["quotes"][0]["url"])
                    assert cell["url"].startswith("https://")
                    doc = docs[deciding["document"]]
                    marked = doc.scope != "title" or bool(doc.applicability_note)
                    assert bool(cell.get("caveat")) == marked, (ip.id, reg["region"], a)
                    caveat += marked
                checked += 1
    assert checked == len(cells) == g["counts"]["cells"] == g["counts"]["groups"] * len(acts)
    assert (g["counts"]["dagger"], g["counts"]["caveat"]) == (dagger, caveat)

    # Silence is worded as "not addressed in the recorded documents as read on <date>", never as permission.
    na = f"not addressed in the recorded documents as read on {g['as_read_on']}"
    facts = {h["fact"]: h for h in g["headline"]}
    top = facts["most_not_addressed"]
    assert top["count"] == max(g["not_addressed"].values()) and na in top["text"] and "allowed" not in top["text"]
    assert na in facts["verdicts"]["text"]

    # The page prints the JSON's numbers.
    page = html.unescape(render.grid_html(g))
    c = g["counts"]
    legend = dict(re.findall(r"<span>([a-z ]+)<br><i>(\d+) cells</i>", page))
    assert legend == {render.GRID_WORD[v]: str(c[v]) for v in compare.VERDICT_ORDER}
    assert f"{c['dagger']} cells change once" in page and f"{c['caveat']} cells: deciding document" in page
    assert page.count('class="mk dg"') == c["dagger"] and page.count('class="mk cv"') == c["caveat"]
    tally = re.findall(r'<td class="tally[^"]*">(\d+)/(\d+)</td>', page)
    assert tally == [(str(n), str(c["groups"])) for n in g["not_addressed"].values()]

    # The tool's compact rows carry the same cells, and the dagger list the stacked verdicts.
    wired = compare.wire(g)
    for grp, wgrp in zip(g["groups"], wired["groups"], strict=True):
        for a, cell in grp["cells"].items():
            assert wgrp["cells"][a][:4] == [cell[k] for k in ("verdict", "document", "rule", "url") if k in cell]
    assert [(d["ip"], d["region"], d["activity"], d["stacked"]) for d in wired["daggers"]] == [
        (grp["ip"], grp["region"], a, cell["stacked"]) for grp in g["groups"] for a, cell in grp["cells"].items() if cell.get("dagger")]


def test_headline_names_no_activity_when_every_cell_is_addressed():
    # Bug in the unreleased draft: compare_ips(activities=["non_commercial_fanart"]) headlined
    # "non_commercial_fanart: not addressed in 0/12 region groups of the recorded documents ...".
    counts = {"groups": 2, "cells": 2, "allowed": 2, "conditional": 0, "prohibited": 0, "unspecified": 0, "dagger": 0, "caveat": 0}
    facts = {h["fact"] for h in compare.headline([], counts, {"non_commercial_fanart": 0}, "2026-12-16")}
    assert "most_not_addressed" not in facts
