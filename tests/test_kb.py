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
        assert _groups(hoyo) == ["GLOBAL", "JP"]
