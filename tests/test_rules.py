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


def _merch(ip_id, units, creator_type="individual"):
    report = checker.check_use_case(kb.find_ip(ip_id), ["sells_merch"], region="GLOBAL", merch_units=units,
                                    creator_type=creator_type)
    reg = next(r for r in report["regions"] if "GLOBAL" in r["region"])
    row = next(a for a in reg["activities"] if a["activity"] == "sells_merch")
    return row["verdict"], " ".join(n for p in row["by_document"] for n in p["engine_notes"])


def test_merch_within_limit_is_not_allowed():
    # Bug at 0f6b427: within the quantity limit the row became 'allowed', although the limit only removes the
    # declaration step (Genshin figures still need authorisation; official art stays banned).
    verdict, note = _merch("genshin_impact", 500)
    assert verdict == "conditional" and "no declaration" in note and "Figures" in note
    verdict, note = _merch("genshin_impact", 501)
    assert verdict == "conditional" and "apply for authorisation" in note
    assert _merch("genshin_impact", 300, "group")[0] == "conditional"
    assert _merch("honkai_star_rail", 299)[0] == "conditional"


def test_fused_ai_key_does_not_turn_hololive_voice_refusal_into_training_ban():
    # Bug at 0f6b427: one rule key served ai_training and ai_voice_clone, so hololive's refusal of extracting
    # talents' voices from songs read as a ban on all AI training.
    assert "ai_training_voice_clone" not in kb.RULE_KEYS  # load_all() rejects unknown keys in any YAML
    report = checker.check_use_case(kb.find_ip("hololive"), ["ai_voice_clone", "ai_training"])
    assert _row(report, "ALL", "ai_voice_clone")["verdict"] == "prohibited"
    training = _row(report, "ALL", "ai_training")
    assert training["verdict"] == "unspecified" and training["by_document"][0]["related"]


def test_hoyoverse_region_kr_has_documents():
    # Bug at 0f6b427: the Global guides exclude only mainland China (and Japan for HSR/ZZZ) but were recorded
    # for GLOBAL only, so region='KR' returned no document.
    for ip_id in ("genshin_impact", "honkai_star_rail", "zenless_zone_zero"):
        ip = kb.find_ip(ip_id)
        kr = checker.check_use_case(ip, ["monetized_video"], region="KR")["regions"][0]
        assert kr["documents"] and kr["note"] is None, ip_id
        assert all(d["scope_quotes"] for d in kr["documents"]), ip_id
        assert any("KR" in r["region"] for r in checker.check_use_case(ip, ["monetized_video"])["regions"]), ip_id


def test_caveats_do_not_leak_from_unselected_regions():
    # Bug at 0f6b427: caveats listed every publisher-wide document of the IP, even outside the requested region.
    ip = kb.find_ip("blue_archive")
    assert not any("nexon" in c.lower() for c in checker.check_use_case(ip, ["monetized_video"], region="JP")["caveats"])
    assert any(c.startswith("nexon_game_ip_guide") for c in checker.check_use_case(ip, ["monetized_video"])["caveats"])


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
