"""One test per engine rule. Offline: the knowledge base ships with the package."""

import datetime as dt

from fanwork_mcp import checker, kb
from fanwork_mcp.refresh import normalise, slice_anchors, squash
from fanwork_mcp.sources.danbooru import rating_query


def _row(report, region, activity):
    reg = next(r for r in report["regions"] if r["region"] == region)
    return next(a for a in reg["activities"] if a["activity"] == activity)


def test_every_addressed_rule_cites_an_official_quote():
    for ip in kb.load_all().values():
        assert ip.status in {"verified", "partial", "unverified"}
        for doc in ip.documents:
            assert doc.primary_url.startswith("https://")
            for key, rule in doc.rules.items():
                if rule["verdict"] != "unspecified":
                    assert rule["quotes"] and all(q["text"].strip() for q in rule["quotes"]), (ip.id, doc.id, key)


def test_unaddressed_activity_is_unspecified_not_allowed():
    report = checker.check_use_case(kb.find_ip("umamusume"), ["ai_generated_visuals"])
    assert report["overall_verdict"] == "unspecified"


def test_region_takes_the_worst_row():
    report = checker.check_use_case(kb.find_ip("blue_archive"), ["monetized_shorts", "uses_official_voice"])
    jp = next(r for r in report["regions"] if r["region"] == "JP")
    assert jp["verdict"] == "prohibited"
    assert report["overall_verdict"] == "prohibited"


def test_non_commercial_material_in_a_monetised_project_is_prohibited():
    ip = kb.find_ip("honkai_star_rail")
    alone = checker.check_use_case(ip, ["uses_official_voice"], region="GLOBAL")
    paid = checker.check_use_case(ip, ["uses_official_voice", "monetized_shorts"], region="GLOBAL")
    assert _row(alone, "GLOBAL", "uses_official_voice")["verdict"] == "conditional"
    assert _row(paid, "GLOBAL", "uses_official_voice")["verdict"] == "prohibited"


def test_caller_transformative_judgement_switches_the_copy_rule():
    ip = kb.find_ip("blue_archive")
    copied = checker.check_use_case(ip, ["uses_official_art"], region="JP", transformative=False)
    transformed = checker.check_use_case(ip, ["uses_official_art"], region="JP", transformative=True)
    assert _row(copied, "JP", "uses_official_art")["verdict"] == "prohibited"
    assert _row(transformed, "JP", "uses_official_art")["verdict"] == "conditional"


def test_merch_units_compared_with_quantity_limit():
    ip = kb.find_ip("genshin_impact")
    small = checker.check_use_case(ip, ["sells_merch"], region="GLOBAL", merch_units=500)
    large = checker.check_use_case(ip, ["sells_merch"], region="GLOBAL", merch_units=501)
    group = checker.check_use_case(ip, ["sells_merch"], region="GLOBAL", merch_units=300, creator_type="group")
    assert _row(small, "GLOBAL", "sells_merch")["verdict"] == "allowed"
    assert _row(large, "GLOBAL", "sells_merch")["verdict"] == "conditional"
    assert _row(group, "GLOBAL", "sells_merch")["verdict"] == "conditional"


def test_company_creator_adds_corporate_check():
    report = checker.check_use_case(kb.find_ip("hololive"), ["non_commercial_fanart"], creator_type="company")
    assert "corporate_use" in report["inputs"]["activities"]
    assert report["overall_verdict"] == "prohibited"


def test_staleness_warning_after_180_days():
    ip = kb.find_ip("hololive")
    fresh = ip.staleness(ip.retrieved_date + dt.timedelta(days=180))
    old = ip.staleness(ip.retrieved_date + dt.timedelta(days=181))
    assert not fresh["stale"] and old["stale"] and "refresh_guideline" in old["warning"]


def test_explicit_rating_needs_opt_in():
    assert rating_query(["g", "e"], allow_explicit=False) == "rating:g"
    assert rating_query(["e"], allow_explicit=False) == "rating:g"
    assert rating_query(["g", "e"], allow_explicit=True) == "rating:g,e"


def test_refresh_hashes_only_the_anchored_guideline_text():
    page = normalise("MENU\nHome\nGuideline title\nRule one’s text\n2026.08.31 update\nFooter links")
    text, problems = slice_anchors(page, {"anchor_start": "Guideline title", "anchor_end_regex": r"\d{4}\.\d{2}\.\d{2} update"})
    assert text == "Guideline title\nRule one's text\n2026.08.31 update" and not problems
    assert squash("Rule one’s\n text") in squash(text)
