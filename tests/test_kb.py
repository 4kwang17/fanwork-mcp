"""Knowledge-base records and region grouping. Offline: the knowledge base ships with the package."""

from fanwork_mcp import checker, kb


def _doc(doc_id, regions):
    return kb.Document(id=doc_id, regions=regions, title=doc_id, publisher="", scope="title",
                       sources=[{"url": f"https://example.org/{doc_id}"}], rules={})


def _groups(ip_id):
    return [label for label, _ in checker.region_groups(kb.find_ip(ip_id), "ALL")]


def _cited_docs(report, region, activity):
    reg = next(r for r in report["regions"] if r["region"] == region)
    row = next(a for a in reg["activities"] if a["activity"] == activity)
    return row["verdict"], {p["document"] for p in row["by_document"] if p["base_verdict"] != "unspecified"}


def test_all_region_document_does_not_drop_unnamed_regions_regression():
    # Bug at 0f6b427: an ALL document next to a JP document gave groups ['JP'] only.
    ip = kb.IP(id="synthetic", names={}, aliases=[], kind="game", retrieved="2026-12-17", status="verified",
               rights_holders=[], summary="", search={}, documents=[_doc("everywhere", ["ALL"]), _doc("jp_only", ["JP"])])
    groups = dict((label, [d.id for d in docs]) for label, docs in checker.region_groups(ip, "ALL"))
    assert groups == {"JP": ["everywhere", "jp_only"], "KR / GLOBAL": ["everywhere"]}
    # Unchanged for the IPs that were already grouped correctly.
    assert set(_groups("blue_archive")) == {"JP", "KR / GLOBAL"}
    assert _groups("hololive") == _groups("nijisanji") == _groups("project_moon") == ["ALL"]
    for hoyo in ("genshin_impact", "honkai_star_rail", "zenless_zone_zero"):
        assert _groups(hoyo) == ["KR / GLOBAL", "JP"]  # KR added to the Global guides (2026-12-17)


def test_uma_jp_gameplay_video_follows_streaming_guidelines_not_whole_project_keys():
    ip = kb.find_ip("umamusume")
    video = checker.check_use_case(ip, ["uses_game_footage", "monetized_video"], region="JP")
    for activity in ("uses_game_footage", "monetized_video"):
        verdict, docs = _cited_docs(video, "JP", activity)
        assert verdict != "unspecified" and "umamusume_play_streaming_guideline" in docs
    # The streaming pages permit companies for gameplay video only: no whole-project permission.
    for activity in ("corporate_use", "sells_merch"):
        assert checker.check_use_case(ip, [activity], region="JP")["overall_verdict"] != "allowed"
    everywhere = {r["region"]: [d["id"] for d in r["documents"]] for r in checker.check_use_case(ip, ["monetized_video"])["regions"]}
    assert everywhere["KR"] == ["umamusume_derivative_guidelines", "umamusume_kr_cafe_guideline"]
    assert everywhere["GLOBAL"] == ["umamusume_derivative_guidelines", "umamusume_global_fan_created_guidelines"]


def test_hololive_clips_ask_for_channel_registration():
    report = checker.check_use_case(kb.find_ip("hololive"), ["stream_clips"])
    conditions = report["regions"][0]["activities"][0]["by_document"][0]["conditions"]
    assert any("register the clip channel" in c for c in conditions)
    assert any("third-party content" in c for c in conditions)


def test_touhou_record_from_both_official_documents():
    ip = kb.find_ip("東方")
    assert ip is not None and ip.id == "touhou" and ip.status == "verified"
    assert kb.ip_for_danbooru_copyright("touhou") is ip
    report = checker.check_use_case(ip, ["monetized_video", "ai_generated_visuals", "ai_voice_clone", "ai_training"])
    verdict, docs = _cited_docs(report, "ALL", "monetized_video")
    assert verdict == "conditional" and docs == {"touhou_video_posting_guideline"}
    assert [_cited_docs(report, "ALL", a)[0] for a in ("ai_generated_visuals", "ai_voice_clone", "ai_training")] == ["unspecified"] * 3


def test_nexon_kr_ai_clause_and_project_moon_notice_regression():
    # Omissions at 0f6b427: the KB read only NEXON's English page (no AI clause, no event-sales exception)
    # and missed Project Moon's 2025-09-26 notice naming AI training.
    ba = checker.check_use_case(kb.find_ip("blue_archive"),
                                ["ai_voice_clone", "ai_generated_visuals", "ai_training", "sells_merch", "monetized_video"], region="KR")
    rows = {a["activity"]: a for a in ba["regions"][0]["activities"]}
    for activity in ("ai_voice_clone", "ai_generated_visuals"):
        assert rows[activity]["verdict"] == "conditional"
        assert any("음성권" in q["text"] for p in rows[activity]["by_document"] for q in p["quotes"])
    assert rows["ai_training"]["verdict"] == "unspecified"
    assert rows["sells_merch"]["verdict"] == "conditional"
    assert any("넥슨이 공식적으로 개최하는 행사" in q["text"] for p in rows["sells_merch"]["by_document"] for q in p["quotes"])
    for row in rows.values():  # no KR verdict rests on the English page alone
        if row["verdict"] != "unspecified":
            assert any(q["lang"] == "ko" for p in row["by_document"] for q in p["quotes"]), row["activity"]
    pm = checker.check_use_case(kb.find_ip("project_moon"), ["ai_training", "ai_voice_clone", "ai_generated_visuals"])
    for activity in ("ai_training", "ai_voice_clone"):
        verdict, docs = _cited_docs(pm, "ALL", activity)
        assert verdict == "prohibited" and docs == {"pm_fanwork_notice_2025_09_26"}
    assert _cited_docs(pm, "ALL", "ai_generated_visuals")[0] == "unspecified"
