"""Name-resolution rules, one test per mechanism (M1-M5), offline.

Sources are monkeypatched with a small fake world whose post counts and related-tag
frequencies were read from Danbooru on 2026-12-17; any real network call fails the test.
"""

import json
from fnmatch import fnmatch
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import anyio
import httpx
import pytest
import yaml

from fanwork_mcp import kb, net, search, server
from fanwork_mcp.sources import danbooru, hololive, schaledb, wikidata

CH, CR, GEN = 4, 3, 0
TAGS = {  # name: (post_count, category, aliases)
    "hatsune_miku": (151377, CH, []), "hatsune_miku_(blue_archive)": (174, CH, []),
    "misaka_mikoto": (11051, CH, []), "saber_(fate)": (21556, CH, []),
    "saber_(honkai:_star_rail)_(fate)": (392, CH, []), "rem_(re:zero)": (10528, CH, []),
    "frieren": (9000, CH, []), "kazami_yuuka": (20646, CH, []), "yuuka_(blue_archive)": (19785, CH, []),
    "hoshino_(blue_archive)": (16265, CH, ["takanashi_hoshino"]), "hoshino_ai": (2431, CH, []),
    "amiya_(arknights)": (30000, CH, []), "doctor_(arknights)": (20000, CH, []), "usada_pekora": (12227, CH, []),
    "elysia_(honkai_impact)": (14764, CH, []), "saber_alter": (7369, CH, []),
    "arknights": (247556, CR, []), "vocaloid": (217528, CR, []), "blue_archive": (900000, CR, []),
    "rabbit_girl": (100000, GEN, []), "electricity": (30000, GEN, []),
}
RELATED = {  # character tag: [(copyright, frequency)]
    "hatsune_miku": [("vocaloid", 1.0), ("utau", 0.0362)],
    "hatsune_miku_(blue_archive)": [("vocaloid", 1.0), ("blue_archive", 0.9943)],
    "misaka_mikoto": [("toaru_majutsu_no_index", 0.9998), ("toaru_kagaku_no_railgun", 0.8338), ("blue_archive", 0.02)],
    "saber_(fate)": [("fate_(series)", 0.999), ("fate/stay_night", 0.7052), ("honkai_(series)", 0.0216)],
    "saber_(honkai:_star_rail)_(fate)": [("honkai_(series)", 0.9923), ("honkai:_star_rail", 0.9923),
                                         ("fate_(series)", 0.9821), ("fate/stay_night", 0.9388)],
    "rem_(re:zero)": [("re:zero_kara_hajimeru_isekai_seikatsu", 0.9986)],
    "frieren": [("sousou_no_frieren", 0.9998), ("dungeon_meshi", 0.0116), ("blue_archive", 0.0042)],
    "kazami_yuuka": [("touhou", 1.0), ("touhou_(pc-98)", 0.0808)],
    "hoshino_ai": [("oshi_no_ko", 1.0)],
    "usada_pekora": [("hololive", 1.0), ("hololive_english", 0.0338)],
    "amiya_(arknights)": [],  # too few posts in the sample: the wiki is the fallback
    "elysia_(honkai_impact)": [("honkai_(series)", 0.9998), ("honkai_impact_3rd", 0.9997)],
    "saber_alter": [("fate_(series)", 0.9993), ("fate/grand_order", 0.6811), ("fate/stay_night", 0.4052)],
}
IMPLIES = {"honkai:_star_rail": ["honkai_(series)"], "fate/stay_night": ["fate_(series)"],
           "honkai_impact_3rd": ["honkai_(series)"], "fate/grand_order": ["fate_(series)"]}
WIKI = [
    {"title": "misaka_mikoto", "other_names": ["御坂美琴", "超電磁砲"],
     "body": "[[electricity]] user from [[ToAru Majutsu no Index]]."},
    {"title": "frieren", "other_names": ["フリーレン", "프리렌"], "body": "From [[Sousou no Frieren]]."},
    {"title": "amiya_(arknights)", "other_names": ["アーミヤ", "Amiya"],
     "body": "Leader at Rhodes Island with the [[Doctor (Arknights)]], a [[rabbit girl]] from [[Arknights]]."},
]


def _student(sid, dev, path, en, jp):
    langs = {"en": {"name": " ".join(en), "family": en[0], "personal": en[1]},
             "jp": {"name": jp[1], "family": jp[0], "personal": jp[1]}}
    keys = {kb.norm_key(path)} | {kb.norm_key(x) for f, p in (en, jp) for x in (p, f + p, p + f)}
    return {"id": sid, "path": path, "dev": dev, "is_released": [True] * 3, "langs": langs, "keys": sorted(keys),
            "base_key": kb.norm_key(en[0] + en[1])}


STUDENTS = [
    _student("10015", "CH0011", "hoshino", ("Takanashi", "Hoshino"), ("小鳥遊", "ホシノ")),
    _student("10010", "CH0016", "yuuka", ("Hayase", "Yuuka"), ("早瀬", "ユウカ")),
    _student("10500", "CH0500", "shigure", ("Mayoi", "Shigure"), ("迷", "シグレ")),
    _student("20007", "CH9999", "hatsune_miku", ("Hatsune", "Miku"), ("初音", "ミク")),
    _student("10079", "CH9998", "misaka_mikoto", ("Misaka", "Mikoto"), ("御坂", "美琴")),
]


@pytest.fixture(autouse=True)
def fake_world(monkeypatch):
    async def no_network(*a, **k):
        raise AssertionError(f"network call in an offline test: {a[:1]}")

    async def index():
        return STUDENTS

    async def talents():
        return []

    async def wiki_by_other_name(name, limit=8):
        keys = {k.lower() for k in danbooru._other_name_keys(name)}
        return [{**p, "exact": True} for p in WIKI if keys & {o.lower() for o in p["other_names"]}]

    async def search_tags(pattern, category=4, limit=8):
        hits = [{"name": n, "post_count": c, "category": cat, "aliases": al} for n, (c, cat, al) in TAGS.items()
                if cat == category and any(fnmatch(x, pattern) for x in [n, *al])]
        return sorted(hits, key=lambda t: -t["post_count"])[:limit]

    async def tags_by_name(names):
        return {n: {"name": n, "post_count": TAGS[n][0], "category": TAGS[n][1]} for n in names if n in TAGS}

    async def resolve_alias(name):
        return next((n for n, (_, _, al) in TAGS.items() if name in al), None)

    async def related(tag, category=None, limit=20):
        rel = RELATED.get(tag, []) if category == "copyright" else []
        return [{"name": n, "category": "copyright", "frequency": f} for n, f in rel][:limit]

    async def implied_by(tag):
        return IMPLIES.get(tag, [])

    async def nothing(*a, **k):
        return None

    async def empty(*a, **k):
        return []

    monkeypatch.setattr(net.fetcher, "get", no_network)
    monkeypatch.setattr(schaledb, "index", index)
    monkeypatch.setattr(hololive, "talents", talents)
    for name, fn in {"wiki_by_other_name": wiki_by_other_name, "search_tags": search_tags, "tags_by_name": tags_by_name,
                     "resolve_alias": resolve_alias, "related": related, "implied_by": implied_by,
                     "wiki_page": nothing, "count": nothing, "posts": empty}.items():
        monkeypatch.setattr(danbooru, name, fn)
    monkeypatch.setattr(wikidata, "_search", empty)


def run(fn, *args, **kw):
    return anyio.run(lambda: fn(*args, **kw))


def check(name, render=False):
    result = run(server.check_use_case, name, ["sells_merch"], render=render)
    return result, result.structured_content


def test_m1_collab_guests_never_resolve_to_the_host_game():
    for name, copyright_tag in (("Hatsune Miku", "vocaloid"), ("御坂美琴", "toaru_majutsu_no_index"),
                                ("Saber (honkai: Star Rail)", "fate/stay_night")):
        _, sc = check(name)
        assert sc["result"] == "not_covered" and sc["verdict"] is None and sc["copyright"] == copyright_tag, name
        res = run(search.character_resources, name)
        assert res["character"]["ip"] is None and res["guideline"]["covered"] is False
        assert "ip" not in res["guideline"] and not res["official"]


def test_m2_schaledb_has_no_substring_fallback():
    assert run(schaledb.search, "Rem") == []  # 'rem' is inside 'shiguremayoi' but is no name of that student
    _, sc = check("Rem")
    assert sc["result"] == "not_covered" and sc["copyright"] == "re:zero_kara_hajimeru_isekai_seikatsu"


def test_m3_crossover_cooccurrence_never_assigns_a_kb_ip():
    for name in ("Frieren", "프리렌"):
        _, sc = check(name)
        assert sc["result"] == "not_covered" and sc["copyright"] == "sousou_no_frieren", name


def test_m4_near_tie_needs_choice_and_dominant_match_resolves():
    result, sc = check("Yuuka", render=True)
    assert sc["result"] == "needs_choice" and sc["verdict"] is None and "overall_verdict" not in sc
    assert not any(c.type == "image" for c in result.content) and sc["rendered"] is None
    # Touhou entered the KB after this fixture was written; the Touhou Yuuka is a choice either way.
    touhou = "touhou" if "touhou" in kb.load_all() else "not covered"
    assert {(c["ip"], c["post_count"]) for c in sc["choices"]} == {(touhou, 20646), ("blue_archive", 19785)}
    _, sc = check("Hoshino")  # 16,265 vs 2,431 posts: 6.7x >= R
    assert sc["ip"]["id"] == "blue_archive" and sc["character"]["danbooru_tag"] == "hoshino_(blue_archive)"


def test_m5_displayed_copyright_is_a_copyright_category_tag():
    _, sc = check("Amiya")
    assert sc["result"] == "not_covered" and sc["copyright"] == "arknights"
    assert sc["issue_url"].startswith("https://github.com/4kwang17/fanwork-mcp/issues/new?")
    cats = {"doctor_(arknights)": CH, "rabbit_girl": GEN, "arknights": CR}
    assert danbooru.copyright_from_wiki(WIKI[2]["body"], cats) == "arknights"


def test_korean_name_resolves_through_wikidata(monkeypatch):
    async def wd_search(query, lang, limit):
        assert (query, lang) == ("우사다 페코라", "ko")
        return ["Q89771228"]

    async def wd_entities(ids, props):
        if "claims" in props:
            return {"Q89771228": {"labels": {"en": {"value": "Usada Pekora"}, "ko": {"value": "우사다 페코라"}},
                                  "claims": {"P361": [{"mainsnak": {"datavalue": {"value": {"entity-type": "item", "id": "Q96277005"}}}}]}}}
        return {"Q96277005": {"labels": {"en": {"value": "Hololive"}}, "aliases": {}}}

    monkeypatch.setattr(wikidata, "_search", wd_search)
    monkeypatch.setattr(wikidata, "_entities", wd_entities)
    _, sc = check("우사다 페코라")
    assert sc["ip"]["id"] == "hololive" and sc["name_resolution"]["matched_by"] == ["wikidata"]
    assert sc["character"]["danbooru_tag"] == "usada_pekora"


def test_ja_name_prefers_full_name_over_ship_or_nickname():
    # Bug at 0f6b427: the first kana name won, so hakurei_reimu got the ship name 'レイマリ'
    # and raiden_shogun the nickname '雷神バアル'.
    assert search._pick_names(["博丽灵梦", "博麗霊夢", "霊夢", "青霊夢", "レイマリ"])["ja"] == "博麗霊夢"
    assert search._pick_names(["雷电将军", "雷電将軍", "雷電将軍(原神)", "雷神バアル"])["ja"] == "雷電将軍"
    assert search._pick_names(["ホシノ(ブルアカ)", "ホシノ", "小鳥遊ホシノ", "타카나시호시노"]) == {"ja": "小鳥遊ホシノ", "ko": "타카나시호시노"}


def test_umbrella_copyright_is_not_shown_instead_of_the_work():
    # Bug found on the held-out names (2026-12-17): Elysia's not_covered answer and issue URL named
    # honkai_(series), the umbrella tag on 99.98% of her posts, instead of her game honkai_impact_3rd.
    _, sc = check("Elysia")
    assert sc["result"] == "not_covered" and sc["copyright"] == "honkai_impact_3rd"
    assert "Coverage%20request%3A%20honkai_impact_3rd" in sc["issue_url"]


def test_sub_works_of_one_series_are_not_rival_franchises():
    # Regression of the fix above, caught by the 58-name eval: naming the work made Saber (fate/stay_night)
    # and Saber Alter (fate/grand_order) rival franchises, so 'Saber' became needs_choice. The dominance
    # check keys on the series again; only the displayed copyright is the work.
    _, sc = check("Saber")
    assert sc["result"] == "not_covered" and sc["copyright"] == "fate/stay_night"
    assert sc["evidence"]["best_other_franchise"] is None


def test_wikidata_busy_error_is_not_cached_as_no_match(monkeypatch, tmp_path):
    # Bug found in the held-out eval (2026-12-17): Wikidata answered a search with HTTP 200 and
    # {"error": {"code": "cirrussearch-too-busy-error"}}; the fetcher cached it for 7 days and the name
    # looked unknown. Such errors are now retried once, then raised, and never cached.
    monkeypatch.setenv("FANWORK_CACHE_DIR", str(tmp_path))
    monkeypatch.setitem(net.MIN_INTERVAL, "www.wikidata.org", 0)
    busy = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}
    replies = [busy, busy, {"search": [{"id": "Q1"}]}]
    fetch = net.Fetcher()
    fetch._client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=replies.pop(0))))
    params = {"action": "wbsearchentities", "search": "마키마", "format": "json"}
    with pytest.raises(net.APIError, match="too-busy"):
        run(fetch.get, wikidata.API, params)
    assert not list((tmp_path / "http").glob("*.json")) and len(replies) == 1  # tried twice, cached nothing
    assert run(fetch.get, wikidata.API, params) == {"search": [{"id": "Q1"}]}


def test_issue_link_prefills_the_coverage_form_not_a_dropped_body_regression():
    # Bug found in the launch review (2026-12-17): the not_covered link prefilled `body`, which GitHub ignores
    # once the repo has issue forms, so the typed name and Danbooru tags never reached the coverage form.
    _, sc = check("Amiya")
    query = parse_qs(urlsplit(sc["issue_url"]).query)
    form = Path(__file__).resolve().parents[1] / ".github" / "ISSUE_TEMPLATE" / query["template"][0]
    field_ids = {item.get("id") for item in yaml.safe_load(form.read_text(encoding="utf-8"))["body"]}
    assert set(query) - {"template", "title"} <= field_ids and "body" not in query
    assert "Danbooru character tag: amiya_(arknights)" in query["what"][0]
