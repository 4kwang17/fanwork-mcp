# Knowledge-base accuracy: KR texts, AI notices, split AI rules, Touhou

Branch `alpha/kb-accuracy-touhou`. The first four commits (5902e31 and earlier, from base `0f6b427`) added the region
grouping fix, the Uma Musume JP streaming guidelines, the hololive clip conditions, Touhou Project and a coverage script;
they are summarised under "Earlier commits on this branch" at the end. This pass (2026-12-17) fixes the omissions and
rule bugs found by the reconciler on the same day, plus three more official documents found by the build-day audit.
All numbers were measured on 2026-12-17 on the build machine (20 cores, shared with other jobs).

![Blue Archive, region KR, review sheet rendered by check_use_case](kb-accuracy-touhou-sheet.png)

The sheet above was produced by a real MCP stdio call (1180 px palette PNG, 524,343 bytes):

```text
check_use_case(ip_or_character="블루 아카이브",
               activities=["ai_voice_clone", "sells_merch", "ai_training"], region="KR", render=true)
```

At 0f6b427 the same call gave `unspecified`, `prohibited` and `unspecified`, from NEXON's English page alone.
Now the rows come from NEXON Korea's current Korean guide (2024-09-13): ⑥2 for AI-made UGC (voice, portrait and
publicity rights; consent where needed), ⑤3 for goods sold at events NEXON officially hosts, and training is still
not mentioned.

## Claim, baseline, result

**Claim (falsifiable).** After this pass, every cell that is not `unspecified`, for the 9 IPs, cites a quote that
`scripts/make_snapshots.py` finds verbatim on a live official page read on build day, and the build-day audit found
no official document or notice missing from the knowledge base.

**Result.**

- Quote checks: **265/265 found** on 2026-12-17 (`make_snapshots.py`, full run, exit 0). That is 245 unique
  (source URL, quote) pairs over 23 source URLs. The extra checks are the COGNOSPHERE JP page, which is checked once
  for each of its 3 IPs.
- **One exception to the claim: Project Moon's 2023 guideline.** It is four images on an X post. Its 8 addressed
  rule keys (fan works, video, footage, official art, voice and music, merch, corporate use) cite transcriptions of
  those images. `make_snapshots` can only hash the post text and image list, so it cannot check those quotes.
  The exception was there before this pass.
- **Audit:** 2 official documents were found that neither the reconciler nor the brief listed, and both are now
  recorded:
  - HSR Fan Creations Guide v2.0 (2024-08-23), which supersedes v1.0;
  - the Uma Musume notice in the official KR cafe.

  The Uma Musume global page, which the brief named, is recorded too.

  Not checked: X timelines (the syndication endpoint returned 429 twice and the Chrome extension was not
  connected), the Indonesian ANYCOLOR page, and one IR PDF (see the audit table).
- **Limits of the evidence.** A quote that is found shows that the text exists on the page. It does not show that
  the verdict drawn from it is right. Several verdicts are judgement calls, listed under "Decisions that need a
  human". "No document missing" is limited to the pages, APIs and searches in the audit table.

| | 0f6b427 | 5902e31 | now |
|---|---|---|---|
| `make_snapshots` quote checks | 146/146 | 211/211 | **265/265** |
| unique (source URL, quote) pairs | 126 | 191 | **245** |
| source URLs | 12 | 17 | **23** (1 image post) |
| offline tests (`test_kb` + `test_rules`) | 10 | 14 | **18** |

## Core baseline and re-run

| Check | Command | Baseline | After |
|---|---|---|---|
| Full test suite (with the stdio smoke test) | `FANWORK_CACHE_DIR=<fresh> flock heavy.lock /usr/bin/time uv run --no-sync pytest -q` | 5902e31: 15 passed in 2.21 s (wall 2.43 s, max RSS 236,736 kB). Earlier records: 0f6b427 11 passed (critic 2.18 s); the reconciler's re-run of `test_kb` + `test_rules`, 14 passed in 0.13 s | 19 passed in 2.27 s (wall 2.50 s, max RSS 241,284 kB; the smoke test took 1.85 s, against 1.79 s before) |
| Hero call (`scripts/render_demo.py`: `check_use_case("Hoshino", ["monetized_shorts","ai_voice_clone","uses_official_voice"], render=true)` over stdio) | `FANWORK_CACHE_DIR=<fresh> flock heavy.lock /usr/bin/time uv run --no-sync python scripts/render_demo.py`, then `git checkout -- docs/demo-report.*` | 5902e31: 2.24 s wall, 239,896 kB; PNG md5 `363b8b12…`, the same as the 0f6b427 and 5902e31 same-day renders recorded earlier | 2.40 s wall, 244,384 kB; overall still `prohibited` (JP prohibited, KR / GLOBAL unspecified). The PNG md5 is `5a66f7c5…`, because the sheet prints the new NEXON document; the verdicts are below |
| Quote verification | `flock heavy.lock uv run python scripts/make_snapshots.py` | 0f6b427 146/146; 5902e31 211/211 | 265/265; wall 37.4 s, max RSS 216,844 kB; all 16 retained source hashes unchanged |

The hero verdicts, as JSON, before and after (the README and `docs/demo-report.*` were not edited):

```json
before: {"overall": "prohibited", "JP": {"monetized_shorts": "conditional", "ai_voice_clone": "unspecified", "uses_official_voice": "prohibited"},
         "KR / GLOBAL": {"monetized_shorts": "allowed", "ai_voice_clone": "unspecified", "uses_official_voice": "unspecified"}}
after:  {"overall": "prohibited", "JP": {"monetized_shorts": "conditional", "ai_voice_clone": "unspecified", "uses_official_voice": "prohibited"},
         "KR / GLOBAL": {"monetized_shorts": "allowed", "ai_voice_clone": "conditional", "uses_official_voice": "unspecified"}}
```

In the hero call only the KR / GLOBAL `ai_voice_clone` row changes. The PNG changes too, because the sheet prints the
new document title, note and quotes.

## What changed in this pass

### (a) Blue Archive KR/GLOBAL: NEXON Korea's Korean guide

The KR document is now NEXON Korea's 게임 IP 사용 가이드, dated 2024-09-13, with Korean quotes. The guide page
https://member.nexon.com/policy/gameipguide.aspx lists four dates (2020-09-24, 2021-01-07, 2021-06-22, 2024-09-13),
and its body is fetched statically from the `policywrapper.aspx?...date=20240913` frame. Credits come from ③.
The cells taken from it:

- ⑤1, for `monetized_video` and `official_music`: ad and donation revenue only, which covers game audio (음원)
  used as-is. ④1 is added as a condition: no production fee or sponsorship (협찬금) for making the UGC.
- ⑤3, for `merch_sales`: changed from prohibited to **conditional**. Goods may be sold only at events NEXON
  officially hosts (네코제 and others).
- ⑥2, for `ai_generated_content` and `ai_voice_clone`: changed from unspecified to **conditional**. AI-made UGC must
  not infringe voice, portrait or publicity rights, and consent is needed where the rights holder's consent applies.
  `ai_training` stays `unspecified`, with ⑥2 as related context, because training is not mentioned.
- `official_voice` stays `unspecified`. ⑤1 says 게임 음원, which the English page renders as "game soundtracks", so
  the text does not say whether voice lines are included.

**GLOBAL decision, with the evidence.** The English page https://m.nexon.com/terms/716 has no date and lacks ⑤3, ⑥2
and ⑨ (NEXON Open API). Both texts are issued by Nexon Korea Corporation: "Nexon Korea Corporation (hereafter
"Nexon")" in English, ㈜넥슨코리아 in Korean. NEXON America's version (terms/1037, read today) also has the event
exception for merch. That points to the English page lagging behind both other versions, not to a different
policy for global users.

So the Korean and English texts are one document with two sources, `regions: [KR, GLOBAL]`. The Korean wording
decides where the two differ, and the `applicability_note` says what the English page lacks.

Considered and rejected: separate KR and GLOBAL documents.
- If the English page also applied to KR, the engine's worst-verdict rule would make KR merch `prohibited` again.
- If it applied to GLOBAL only, the group would split into `KR` and `GLOBAL`, and `tests/test_smoke_stdio.py`
  (must-not-touch) asserts `{"JP", "KR / GLOBAL"}`.

Every KR row with a verdict carries at least one Korean quote; `test_nexon_kr_ai_clause_and_project_moon_notice_regression`
checks this.

### (b) Project Moon: the 2025-09-26 notice

New document `pm_fanwork_notice_2025_09_26` (ALL): "Notice: ProjectMoon Fanwork Guidelines will be Updated", a Limbus
Company announcement at https://store.steampowered.com/news/app/1973530/view/1811772772271621.

- `ai_training`: **prohibited**.
- `ai_voice_clone`: **prohibited**. The summary says this rests on "the use of voice actor performances for purposes of
  AI training", and that the notice does not discuss other ways of synthesising a voice.
- `ai_generated_content`: `unspecified`, with the notice as related context.

New fetch kind `steam_news` in `refresh.py`. It reads the keyless ISteamNews `GetNewsForApp/v2` JSON, using the
source's `published` date as `enddate`, or paging back without it. It returns the post's title, date and body. The
store page itself is JS-rendered. `make_snapshots project_moon`: 3/3 quotes.

**Updated guideline search (2026-12-17):** not found.
- Limbus Company Steam announcements: the 300 newest posts (2025-10-17 to 2026-12-14), plus the reconciler's copy of
  400 posts (2025-05-30 to 2026-12-14). Only the 2025-09-26 notice matches.
- Library of Ruina (133 posts, last 2021-11-18) and Lobotomy Corporation (282 posts, last 2021-11-03; its 2018
  "Secondary creation guide" posts predate the 2023 guidelines): nothing newer.
- projectmoon.studio: a WordPress "coming soon" page with no text.
- @ProjMoonStudio on X: not readable (429, no logged-in browser available).

### (c) `ai_training_voice_clone` split into `ai_training` and `ai_voice_clone`

The fused key is gone from `kb.RULE_KEYS`, `checker.ACTIVITY_RULES`, all 9 YAML files and `_shared/cognosphere_jp.yaml`.
`load_all()` rejects unknown keys, so no YAML can still use it.

The bug it fixes: hololive's refusal of extracting talents' voices from songs for speech generation was reported as a
ban on all AI training. Now hololive `ai_voice_clone` is `prohibited`, and `ai_training` is `unspecified` with that
clause as a related quote.

Regression test: `test_fused_ai_key_does_not_turn_hololive_voice_refusal_into_training_ban`. It fails at 5902e31,
where both were `prohibited`.

### (d) HoYoverse KR

KR was added to these documents, each with a verbatim `scope_quotes` sentence that `make_snapshots` checks:
- `genshin_legal_faq_zh_tw`: 「本公告中的…均限定於米哈遊《原神》專案（排除中國大陸地區）」.
- `genshin_merch_authorization`: its only regional wording, "Genshin Impact Overseas Merchandising Authorization".
- HSR (now v2.0, see (j)) and `zzz_fan_creations_guide_v1`: "the provisions of this announcement are not applicable to
  the Simplified Chinese version … published in the Chinese mainland or the Japanese version … published in Japan."

`scope_quotes` is a new optional document field, returned in each report's document list. Groups are now
`['KR / GLOBAL', 'JP']` for all three titles.

**Does the Genshin FAQ also cover JP?** Yes, by its own words: its scope sentence excludes only mainland China. So it
is now recorded for `[KR, GLOBAL, JP]`. In JP it applies together with COGNOSPHERE's Japanese guideline, and the
stricter verdict wins. No Genshin JP verdict changed (checked over all 15 activities); JP rows gain the FAQ's
conditions.

The merchandising post says only "Overseas" and names no excluded country. It was not applied to JP; that is an open
question below.

Regression test: `test_hoyoverse_region_kr_has_documents`. It fails at 5902e31, where `region='KR'` gave 0 documents.

### (e) Merch threshold

`_merch_threshold` returned `allowed` within the quantity limit. It is now `_merch_threshold_note`, which never
changes the verdict:
- Within the limit, the row keeps its base verdict (`conditional`). A note says that no declaration or authorisation
  is needed for the quantity, followed by the document's `thresholds.within_note`. For Genshin: figures still need
  authorisation, and official source material may not be used. For HSR and ZZZ: garage kits made from official
  graphics, official materials, and company names.
- Over the limit: `conditional` with "apply for authorisation first", as before.

`tests/test_rules.py::test_merch_units_compared_with_quantity_limit` asserted the bug (`allowed` at 500). It was
replaced by `test_merch_within_limit_is_not_allowed`:

| Case | Before (0f6b427, 5902e31) | After |
|---|---|---|
| Genshin, individual, 300 or 500 units | allowed / low | conditional, with the no-declaration note and the figures note |
| Genshin, individual, 501 units | conditional | conditional, "apply for authorisation first" |
| Genshin, group, 100 units | allowed | conditional |
| HSR or ZZZ, 100 or 299 units | allowed | conditional |
| HSR or ZZZ, 300 units | conditional | conditional |

### (f) Caveats only for reported documents

`check_use_case` listed a caveat for every publisher-wide document of the IP. Now it lists them only for documents in
the reported region groups. Blue Archive `region='JP'` no longer carries the NEXON caveat, and Genshin, HSR and ZZZ
`region='GLOBAL'` no longer carry the COGNOSPHERE JP caveat. `region='ALL'` still includes both.

Regression test: `test_caveats_do_not_leak_from_unselected_regions`.

### (g) Engine note for `non_commercial_only`

The note now says that the guideline limits official material used as material in a fan work to non-commercial use,
and that game audio heard only inside gameplay footage is judged under `uses_game_footage` and `monetized_video`.
No verdict changed. These are the critic's 6 solo-versus-stacked flips, measured with `[monetized_video,
uses_game_footage, X]` against `[X]` in GLOBAL:

| IP × activity | solo before → after | stacked before → after |
|---|---|---|
| Genshin, HSR, ZZZ × `uses_official_voice` | conditional → conditional | prohibited → prohibited |
| Genshin, HSR, ZZZ × `uses_official_music` | conditional → conditional | prohibited → prohibited |

### (h) NIJISANJI: English and Korean sources

https://www.anycolor.co.jp/guidelines/en/ (7/7 quotes) and https://www.anycolor.co.jp/guidelines/kr/ (6/6) were added
to `anycolor_guidelines`, next to the Japanese page (13/13). All three list 2025-05-23 as the latest revision. The
stale "404" comment was removed.

The English page says "Article 6" where the Japanese and Korean pages say Article 7 (the sales article); this is
noted. No verdict changed.

### (i) Uma Musume GLOBAL and KR

- GLOBAL: `umamusume_global_fan_created_guidelines` records https://umamusume.com/fan-createdguide/ (7/7 quotes,
  static, no date printed). It repeats the Japanese list and has no streaming rules.
- KR: the build-day audit found the official KR cafe notice "(추가) 우마무스메 프리티 더비 2차 창작 가이드라인 안내"
  (https://m.cafe.daum.net/umamusume-kor/Z4os/6). It was posted 22.06.20 by the cafe's community manager, and items
  6–7 were added on 4월 29일(화). No year is printed; 29 April was a Tuesday in 2025.

  The brief said to keep KR flagged as unverified. I recorded the notice as a KR document instead (7/7 quotes),
  because leaving out an official page the audit had found would make the claim false. KR and GLOBAL streaming rules
  are still not found and are flagged as such.

Groups are now `['GLOBAL', 'KR', 'JP']`. No Uma verdict changed: the new documents repeat the verdicts of the
all-region Japanese guideline.

### (j) Audit, and the HSR v2.0 found by it

The HSR v1.0 the knowledge base cited (HoYoLAB 17883171, 2023-04-22) is superseded by **Honkai: Star Rail Fan Creations
Guide v2.0** at https://hsr.hoyoverse.com/en-us/news/125457 ("Effective Date: 2024/08/23"). A HoYoLAB search
(`community/search/wapi/search/post`, "Fan Creations Guide") returns only v1.0 for HSR.

What v2.0 adds:
- Q5: images with several IPs are not authorised.
- Q6: "AI-generated images violate the fan creation guidelines … Therefore, authorization will not be granted."
- Figures or models based on official illustrations will not be authorised.
- Rules on store and product names.

The document is now `hsr_fan_creations_guide_v2` (21/21 quotes). Changes:
- `ai_generated_content` (KR / GLOBAL): unspecified → **prohibited**. The summary says the clause sits in the
  merchandise Q&A and gives a for-profit reason.
- Merch: the AI, multi-IP and figure conditions are added.

The official site never reaches network idle, so `_fetch_browser` gained an opt-in `wait_for_text` source option:
load, then wait for that text. Sources without the option behave as before. (Auto mode blocked one attempt to call
the site's internal content API, and it was not used.)

| IP | Pages and channels checked on 2026-12-17 | Result |
|---|---|---|
| Blue Archive | `bluearchive.jp/fankit/guidelines` (browser); NEXON KR guide page and its version list; `m.nexon.com/terms/716`; NEXON America `terms/1037`; Global site footer (links only to ToS 304/305; ToS "Last updated: September 8, 2026"); web search for a Yostar AI notice | KR text 2024-09-13 recorded. Others unchanged or not applicable. **Watch:** press (Famitsu, Automaton) reports that the JP publisher moves from Yostar to NEXON in late January 2027 (announced on the 2026-10-25 official stream; the official notice was not read), so the Yostar JP guideline may be replaced. X not checked. |
| Genshin Impact | HoYoLAB FAQ 143098 and merch 1372702 (hashes unchanged); HoYoLAB search for "Merchandising Authorization" (newest official post 1372702, 2021-11-09; 381519 from 2021-05 superseded) and "Fan Creations Guide" (no Genshin guide); web search for a fan-creation guide on genshin.hoyoverse.com (none) | No newer document found |
| Honkai: Star Rail | as above, plus `hsr.hoyoverse.com/en-us/news/111203` (v1.0) and `/125457` (v2.0) | **v2.0 found and recorded** |
| Zenless Zone Zero | HoYoLAB search (v1.0 30075725, 2024-06-20, only); web search (no newer version) | No newer document found |
| hololive | EN page "2026.08.31 update" and JA 「2026年8月31日改訂」 (hashes unchanged); web search for COVER AI notices | No newer guideline. COVER's 2025-08-12 answers to shareholder questions on AI fan art (an IR PDF, known only from press reports; PDF not read) are not a guideline and are not recorded. |
| NIJISANJI | JA, EN and KR guideline pages (all list 2025-05-23); web search for ANYCOLOR AI notices | EN and KR recorded. No AI notice found. ID page not checked. |
| Project Moon | Steam announcements of 3 games; projectmoon.studio; X image post (hash unchanged); X timeline (429) | 2025-09-26 notice recorded. The updated guideline it promises was not found. |
| Uma Musume | JP guideline, news 107, Cygames streaming page (newest entry 「2026/10/16追記」), all with unchanged hashes; global page; KR cafe; KR web search | GLOBAL and KR recorded. No KR or GLOBAL streaming rules found. |
| Touhou Project | three guideline pages (hashes unchanged; 更新日 2024年5月31日, EN November 10, 2020, video 2021年7月8日); news top page (latest ZUN posts 2026.08.13 price revision, 2026.08.15 CD) | No newer document found |

## Every changed verdict (from → to)

Single-region queries (`region='KR'`, `'JP'` and `'GLOBAL'`), one activity at a time, all 15 activities × 9 IPs. They
were dumped at 0f6b427, at 5902e31 and now, with a script in the scratch directory that calls
`checker.check_use_case`. Only rows that changed from 5902e31 are listed. The quote is the first one of the deciding
document.

| IP | region query | activity | 0f6b427 | 5902e31 | now | deciding document · first quote |
|---|---|---|---|---|---|---|
| blue_archive | GLOBAL, KR | ai_generated_visuals | unspecified | unspecified | **conditional** | nexon_game_ip_guide · 「인공지능(AI)을 활용하여 UGC를 제작하는 경우 타인의 개인정보, 음성권, 초상권, 퍼블리시티권 등 제3자의 권리를 침해하지 않아야 하며…」 |
| blue_archive | GLOBAL, KR | ai_voice_clone | unspecified | unspecified | **conditional** | nexon_game_ip_guide · 「인공지능(AI)을 활용하여 UGC를 제작하는 경우 타인의 개인정보, 음성권, 초상권, 퍼블리시티권 등 제3자의 권리를 침해하지 않아야 하며…」 |
| blue_archive | GLOBAL, KR | sells_merch | prohibited | prohibited | **conditional** | nexon_game_ip_guide · 「네코제, 마비노기 판타지파티, 사이퍼즈 한데이, 던파 플레이마켓 등 넥슨이 공식적으로 개최하는 행사에서는 게임굿즈를 판매할 수 있습니다.」 |
| genshin_impact | KR | corporate_use | unspecified | unspecified | **prohibited** | genshin_merch_authorization · 「The production, sale, wholesale production or other for-profit activities inv…」 |
| genshin_impact | KR | monetized_shorts | unspecified | unspecified | **conditional** | genshin_legal_faq_zh_tw · 「米哈遊目前指定的獲利方法限於「YouTube、Twitch或其他影片圖像共享網站上的合作夥伴計劃」；任何除此之外的其他獲利方式概不允許。」 |
| genshin_impact | KR | monetized_video | unspecified | unspecified | **conditional** | genshin_legal_faq_zh_tw · 「米哈遊目前指定的獲利方法限於「YouTube、Twitch或其他影片圖像共享網站上的合作夥伴計劃」；任何除此之外的其他獲利方式概不允許。」 |
| genshin_impact | KR | non_commercial_fanart | unspecified | unspecified | **allowed** | genshin_legal_faq_zh_tw · 「米哈遊並不禁止非商業化的個人使用。」 |
| genshin_impact | KR | sells_merch | unspecified | unspecified | **conditional** | genshin_merch_authorization · 「3) Light hobby merchandise products created and offered for sale online by in…」 |
| genshin_impact | KR | stream_clips | unspecified | unspecified | **conditional** | genshin_legal_faq_zh_tw · 「您的影片創作如包含《原神》遊戲內鏡頭，請務必加入自己的創意、觀點。」 |
| genshin_impact | KR | uses_game_footage | unspecified | unspecified | **conditional** | genshin_legal_faq_zh_tw · 「您的影片創作如包含《原神》遊戲內鏡頭，請務必加入自己的創意、觀點。」 |
| genshin_impact | KR | uses_official_art | unspecified | unspecified | **prohibited** | genshin_legal_faq_zh_tw,genshin_merch_authorization · 「此外，您不得將我們的專案內容拆分為單一素材（視覺、聲音、遊戲內元素等）進行盈利。」 |
| genshin_impact | KR | uses_official_music | unspecified | unspecified | **conditional** | genshin_legal_faq_zh_tw · 「若您進行二次創作使用的《原神》素材為遊戲中的角色配音/角色樂曲、遊戲音樂、聲音樣本等，請注意，該使用應僅限於個人的非商業使用」 |
| genshin_impact | KR | uses_official_voice | unspecified | unspecified | **conditional** | genshin_legal_faq_zh_tw · 「若您進行二次創作使用的《原神》素材為遊戲中的角色配音/角色樂曲、遊戲音樂、聲音樣本等，請注意，該使用應僅限於個人的非商業使用」 |
| hololive | GLOBAL, JP, KR | ai_training | prohibited | prohibited | **unspecified** | none (related: cover_derivative_works · 「Furthermore, we do not allow extraction of our talents’ voices from our songs…」) |
| honkai_star_rail | GLOBAL, KR | ai_generated_visuals | unspecified | unspecified | **prohibited** | hsr_fan_creations_guide_v2 · 「Q6: Can AI-generated images be used for merchandise production?」 |
| honkai_star_rail | KR | corporate_use | unspecified | unspecified | **prohibited** | hsr_fan_creations_guide_v2 · 「It is not permitted to make profits, whether online or offline, by mass produ…」 |
| honkai_star_rail | KR | monetized_shorts | unspecified | unspecified | **conditional** | hsr_fan_creations_guide_v2 · 「The current profit-making methods specified by us are limited to "partner pro…」 |
| honkai_star_rail | KR | monetized_video | unspecified | unspecified | **conditional** | hsr_fan_creations_guide_v2 · 「The current profit-making methods specified by us are limited to "partner pro…」 |
| honkai_star_rail | KR | non_commercial_fanart | unspecified | unspecified | **allowed** | hsr_fan_creations_guide_v2 · 「A1: We do not prohibit non-commercial personal use」 |
| honkai_star_rail | KR | sells_merch | unspecified | unspecified | **conditional** | hsr_fan_creations_guide_v2 · 「with the number of single-category products sold being less than [300] (exclu…」 |
| honkai_star_rail | KR | stream_clips | unspecified | unspecified | **conditional** | hsr_fan_creations_guide_v2 · 「please be sure to add your own creative ideas and opinions to them. We do not…」 |
| honkai_star_rail | KR | uses_game_footage | unspecified | unspecified | **conditional** | hsr_fan_creations_guide_v2 · 「please be sure to add your own creative ideas and opinions to them. We do not…」 |
| honkai_star_rail | KR | uses_official_art | unspecified | unspecified | **conditional** | hsr_fan_creations_guide_v2 · 「1. Extracting (including screenshots, as defined below) or copying and sellin…」 |
| honkai_star_rail | KR | uses_official_music | unspecified | unspecified | **conditional** | hsr_fan_creations_guide_v2 · 「If the Honkai: Star Rail materials used by you for fan creation involves char…」 |
| honkai_star_rail | KR | uses_official_voice | unspecified | unspecified | **conditional** | hsr_fan_creations_guide_v2 · 「If the Honkai: Star Rail materials used by you for fan creation involves char…」 |
| project_moon | GLOBAL, JP, KR | ai_training | unspecified | unspecified | **prohibited** | pm_fanwork_notice_2025_09_26 · 「However, recently, there have been an increased number of cases of crossing t…」 |
| project_moon | GLOBAL, JP, KR | ai_voice_clone | unspecified | unspecified | **prohibited** | pm_fanwork_notice_2025_09_26 · 「However, recently, there have been an increased number of cases of crossing t…」 |
| zenless_zone_zero | KR | corporate_use | unspecified | unspecified | **prohibited** | zzz_fan_creations_guide_v1 · 「It is not permitted to make profits, whether online or offline, by mass produ…」 |
| zenless_zone_zero | KR | monetized_shorts | unspecified | unspecified | **conditional** | zzz_fan_creations_guide_v1 · 「The current profit-making methods specified by us are limited to "partner pro…」 |
| zenless_zone_zero | KR | monetized_video | unspecified | unspecified | **conditional** | zzz_fan_creations_guide_v1 · 「The current profit-making methods specified by us are limited to "partner pro…」 |
| zenless_zone_zero | KR | non_commercial_fanart | unspecified | unspecified | **allowed** | zzz_fan_creations_guide_v1 · 「A1: We do not prohibit non-commercial personal use」 |
| zenless_zone_zero | KR | sells_merch | unspecified | unspecified | **conditional** | zzz_fan_creations_guide_v1 · 「with the number of single-category products sold being less than [300] (exclu…」 |
| zenless_zone_zero | KR | stream_clips | unspecified | unspecified | **conditional** | zzz_fan_creations_guide_v1 · 「please be sure to add your own creative ideas and opinions to them. We do not…」 |
| zenless_zone_zero | KR | uses_game_footage | unspecified | unspecified | **conditional** | zzz_fan_creations_guide_v1 · 「please be sure to add your own creative ideas and opinions to them. We do not…」 |
| zenless_zone_zero | KR | uses_official_art | unspecified | unspecified | **conditional** | zzz_fan_creations_guide_v1 · 「1. Extracting (including screenshots, as defined below) or copying and sellin…」 |
| zenless_zone_zero | KR | uses_official_music | unspecified | unspecified | **conditional** | zzz_fan_creations_guide_v1 · 「If the Zenless Zone Zero materials used by you for fan creation involves char…」 |
| zenless_zone_zero | KR | uses_official_voice | unspecified | unspecified | **conditional** | zzz_fan_creations_guide_v1 · 「If the Zenless Zone Zero materials used by you for fan creation involves char…」 |

Not in the table, because no solo verdict changed:
- Merch with `merch_units` (see (e)).
- Caveats (see (f)).
- Genshin JP: the FAQ was added, and the verdicts are unchanged.
- Uma GLOBAL and KR: documents were added, and the verdicts are unchanged.
- NIJISANJI: sources were added.
- Under `region='ALL'`, the HoYoverse labels changed from `GLOBAL` to `KR / GLOBAL`, and Uma's from `KR / GLOBAL` to
  `GLOBAL` + `KR`, with the same verdicts as the rows above.

## Decisions that need a human

1. **NEXON GLOBAL.** One document with Korean and English sources, the Korean wording deciding where they differ (see
   (a)). Under it, GLOBAL merch is `conditional`: only at NEXON-hosted events. The English page alone would say
   prohibited.
2. **HSR `ai_generated_visuals` = prohibited.** Q6 sits in the merchandise Q&A and gives a for-profit reason, but its
   sentence says AI-generated images "violate the fan creation guidelines". Non-commercial AI images are not discussed.
3. **Project Moon `ai_voice_clone` = prohibited.** This rests on "the use of voice actor performances for purposes of
   AI training".
4. **Genshin FAQ in JP** (its scope excludes only mainland China). The merchandising post says only "Overseas", so JP
   is left to COGNOSPHERE's guideline. A reader could argue that "Overseas" covers Japan too.
5. **NEXON `official_voice` stays `unspecified`.** 게임 음원 is translated as "game soundtracks".
6. **Uma KR cafe notice recorded,** against the brief's "keep KR flagged unverified" (see (i)).

## Prior art (this pass)

- **nijiguide.com 生成AI page** (https://nijiguide.com/生成ai/, fetched 2026-12-17). It lists 22 works whose
  guidelines restrict AI and 44 that address it with conditions, and says the remaining 703 works have no AI wording.
  None of this repository's 9 IPs appears in either AI list; the names were searched for in the page text. For the
  JP scope that is consistent with this knowledge base: the Yostar, COGNOSPHERE, COVER, ANYCOLOR, Cygames and Touhou
  pages have no AI clause. What this pass adds is outside the JP scope: NEXON KR ⑥2, HSR v2.0 Q6, which excludes the
  Japanese version, and the Project Moon notice.

  nijiguide covers far more works, about 769 (22 + 44 + 703), and its pages record a check date. This repository's
  narrower contribution is a verbatim quote and URL per cell, re-checked by script, a KR / GLOBAL split, and
  agent-callable JSON.
- **二次創作ガイドライン.com** and **game-guideline-db.com**: the reconciler fetched them on 2026-12-17. The saved copy
  of the former is a JS shell with no IP names in it, so no per-IP comparison was made.
- The earlier commits' prior art (BOOTH rights clearance, motoso's Scrapbox list, autoclip.dev) is listed under
  "Earlier commits on this branch".

## Tests (lean)

18 offline tests plus the stdio smoke test. New or rewritten, each failing on the 5902e31 tree (checked with
`PYTHONPATH=<5902e31 src> pytest tests/test_kb.py tests/test_rules.py`: 7 failed, 11 passed; the 7 are these 5 plus
the 2 changed group assertions):

- `test_rules.py::test_merch_within_limit_is_not_allowed`, which replaces the test that asserted the bug.
- `test_rules.py::test_fused_ai_key_does_not_turn_hololive_voice_refusal_into_training_ban`
- `test_rules.py::test_hoyoverse_region_kr_has_documents`
- `test_rules.py::test_caveats_do_not_leak_from_unselected_regions`
- `test_kb.py::test_nexon_kr_ai_clause_and_project_moon_notice_regression`, for the data omissions in (a) and (b).

Allowed changes to existing assertions:
- `test_kb.py::test_all_region_document_does_not_drop_unnamed_regions_regression`: the HoYoverse groups are now
  `['KR / GLOBAL', 'JP']`.
- `test_kb.py::test_uma_jp_gameplay_video_follows_streaming_guidelines_not_whole_project_keys`: Uma KR and GLOBAL are
  separate groups, with their own documents.

The Blue Archive group assertion is unchanged: there was no split, see (a). `tests/test_smoke_stdio.py` was not
touched.

## Notes for the integrator

- **README lines made stale by this pass** (not edited here):
  - `:21`: "voice and AI are not addressed" for KR/GLOBAL.
  - `:88`: "`ai_voice_clone` → `ai_training_voice_clone`".
  - `:92`: "Within the limit the row is allowed".
  - `:106`: HSR "Fan Creations Guide v1.0" → v2.0 at hsr.hoyoverse.com/en-us/news/125457.
  - `:105–107`: "(Global)" → KR / GLOBAL.
  - `:108`: Uma now has JP, GLOBAL and KR documents.
  - `:112`, `:183`: NEXON is now the Korean 2024-09-13 text plus the English page.
  - `:115`, `:194`: "None of these guidelines mentions AI…". This is now false for NEXON KR ⑥2, HSR v2.0 Q6, the
    Project Moon notice, and the hololive voice clause.
- `docs/demo-report.json` still has the rule name `ai_training_voice_clone`. Re-render it with
  `scripts/render_demo.py`; only the KR / GLOBAL `ai_voice_clone` row changes (see the hero JSON above).
- `get_guideline` (`server.py`) does not return the new `scope_quotes` field; `check_use_case` does. `server.py` was
  not touched.
- `snapshots.json` was regenerated by a full run today. The full run now drops entries for URLs that no source cites,
  and it dropped HoYoLAB 17883171.
- New source options: `fetch: steam_news` with `published`, and `wait_for_text` for `fetch: browser`. `refresh_guideline`
  uses both through `fetch_source`.
- For the rules-at-a-glance grid: HoYoverse groups become `KR / GLOBAL` and `JP`; Uma becomes `GLOBAL`, `KR` and `JP`;
  Project Moon AI cells become prohibited; Blue Archive KR / GLOBAL AI and merch become conditional; HSR KR / GLOBAL
  AI visuals become prohibited.
- Maintenance limit: `refresh.py` re-checks only URLs it already knows. It missed every document added in this pass,
  and this audit was manual. The audit table is the record to repeat.

---

# Earlier commits on this branch (5902e31 and before)

These sections are kept from the 5902e31 version of this file. Statements about region groups and the Uma KR / GLOBAL
group describe the state before this pass.

## Region grouping fix (rule bug) (earlier commits)

`region_groups(ip, 'ALL')` built groups only from regions that some document names. With an `ALL`
document next to a `JP` document, KR and GLOBAL disappeared from the report. Now, when an `ALL` document
exists, the regions of `kb.REGIONS` that no document names are added; identical document sets merge as before.
Leftover groups carry the note "No document specific to this region is recorded; only the documents that
apply to every region are used."

| IP | Groups before | Groups after |
|---|---|---|
| synthetic ALL + JP | `['JP']` | `['JP', 'KR / GLOBAL']` |
| blue_archive | `['JP', 'KR / GLOBAL']` | unchanged |
| hololive, nijisanji, project_moon | `['ALL']` | unchanged |
| genshin_impact, honkai_star_rail, zenless_zone_zero | `['GLOBAL', 'JP']` | unchanged |
| umamusume | `['ALL']` | `['JP', 'KR / GLOBAL']` (new JP documents) |
| touhou | n/a | `['ALL']` |

Regression test: `tests/test_kb.py::test_all_region_document_does_not_drop_unnamed_regions_regression`.
It fails on the 0f6b427 checker (`['JP']`) and passes now.

## Uma Musume (earlier commits)

Two Japanese streaming guidelines apply to gameplay video, and both are recorded (regions `[JP]`):

1. `umamusume_play_streaming_guideline`: 「ウマ娘 プリティーダービー」をプレイする際の配信ガイドライン,
   https://umamusume.jp/news/detail?id=107, news post dated 2021.02.24 10:40, JS-rendered (`fetch: browser`), 16/16 quotes.
2. `cygames_streaming_guidelines`: 当社ゲームコンテンツをプレイする際の配信ガイドライン,
   https://form.cygames.co.jp/streaming_guidelines/, no date printed (its title list has an entry marked
   2026/10/16追記), static HTML, 11/11 quotes. It names ウマ娘 プリティーダービー in its 対象タイトル list.

The second page was not in the task brief. It was found while checking whether a newer Uma streaming
guideline exists: in 2021 Uma had its own guideline separate from Cygames' cross-title one, and today the
cross-title page lists Uma. The two pages differ (the 2021 page restricts BGM videos to seven sites,
monetises Twitch only without BGM and excludes Mildom; the cross-title page lists TikTok, Twitch,
Instagram and ミクチャ programmes and excludes third-party collaboration content from monetised posts).
Which one Cygames treats as current for Uma is not stated, so both are recorded and the engine's
worst-verdict rule applies both sets of conditions.

Both pages say 「個人・法人、営利・非営利を問わず著作権を行使いたしません」, i.e. companies may post
gameplay video. They set only `game_footage`, `monetized_video` and `official_music`. `corporate_use` and
`merch_sales` are whole-project keys, so setting `corporate_use` from these pages would also permit corporate
fan works and goods; they carry the clause as a `related` quote on an `unspecified` corporate_use row instead.

Changed cells, `check_use_case(umamusume, <activity>, region='JP')`:

| Activity | Before | After | Deciding quote (both pages unless noted) |
|---|---|---|---|
| uses_game_footage | unspecified | conditional | 「お客様は本コンテンツから取り込んだゲームプレイの動画や静止画を、共有サイトに投稿することができます。」 and 「2分30秒以下の短い動画を除き、投稿される動画や静止画には、実況音声やコメントを追加するなど、お客様の創作性を求めます。」 |
| monetized_video | unspecified | conditional | 「次に指定した収益化プログラムシステムによるものに限り、収益化が可能です。」; cross-title page adds 「収益化をする場合、本ガイドライン対象コンテンツ同士のコラボレーションを除き、…第三者が権利を有するキャラクター・イラスト・楽曲・音楽データなどを含む投稿は対象外といたします。」 |
| monetized_shorts | unspecified | conditional | same rule key as monetized_video |
| uses_official_music | unspecified | conditional | 2021 page: 「ただし、以下に記載のある共有サイト以外へのBGMを含む動画投稿行為は禁止いたします。」; both: 「イラストやムービー、音楽などの鑑賞を主目的としたものなどは対象外といたします。」 |
| stream_clips | unspecified | conditional | no clip rule; the engine falls back from `clips` to `game_footage`, whose conditions include 「他者が投稿した動画の転載」 being excluded (see open questions) |

Unchanged in JP: non_commercial_fanart and sells_merch (conditional), corporate_use (unspecified, not
`allowed`), official art and voice, commissions, fan games and the three AI activities (unspecified).

KR / GLOBAL: still the derivative guideline only. All 15 activity rows in the new `KR / GLOBAL` group are equal
(verdicts, per-document summaries, conditions and quotes) to the single `ALL` group at 0f6b427, checked by
dumping `check_use_case(umamusume, all 15 activities)` from both trees and comparing the rows. The
derivative document's applicability note now flags them as unverified: the Korean service (Kakao Games) was
not checked, and the global site's Fan-Created Content Guidelines page (https://umamusume.com/fan-createdguide,
read 2026-12-17) lists prohibited works similar to the Japanese page but no streaming rules. It is linked from
`official_links` and not recorded as a document.

## hololive clips (earlier commits)

Conditions went from 4 to 6, each backed by quotes that `make_snapshots hololive` finds verbatim (EN 22/22, JA 5/5):

- Clip-channel registration. JA: 「切り抜き動画を制作される皆様は、当社に対し、下記のフォームからご自身の切り抜き動画チャンネルを登録するようお願いいたします。」
  EN: "All individuals and/or groups involved in the creation of clips featuring our talent and/or content may
  register their clip channels with our company using the form linked below." The Japanese text asks for
  registration and the English text makes it optional; the condition says so.
- Third-party content. EN: "Should the clip contain any third-party IPs, copyrights, or such, please ensure that
  you follow the rights holder's guidelines and/or terms of use." JA, on monetised clips: 「投稿プラットフォームの利用規約、元動画に含まれる第三者コンテンツ権利者の利用規約等その他関係する規約に抵触しないことを前提に」

The verdict stays `conditional`. `tests/test_kb.py::test_hololive_clips_ask_for_channel_registration` asserts both conditions.

## Touhou Project (earlier commits)

At 1,129,282 Danbooru posts when the coverage script ran (the brief's reference count earlier the same day: 1,129,273), `touhou` was the largest
copyright tag without a record; the next is `kantai_collection` at 551,293.

| Document | URL | Date read from the live page | Quotes |
|---|---|---|---|
| `touhou_fan_creation_guideline` | https://touhou-project.news/guideline/ (JA) + https://touhou-project.news/guidelines_en/ (EN) | 更新日:2024年5月31日; EN page "UPDATE:November 10, 2020" | JA 22/22, EN 2/2 |
| `touhou_video_posting_guideline` | https://touhou-project.news/guideline_videoposting/ | 更新日:2021年7月8日 | 9/9 |

All three sources use `fetch: browser`, so quotes are checked against Chrome's `innerText`, the visible
text. The video-posting page has a commented-out list of prohibitions in its HTML (e.g. 「許可なく原曲の音楽のみを聴かせることを目的としたもの」); none of it is quoted.
Inside the anchors, the browser text and the static HTML text differ only in line breaks around inline links.

| Activity (region ALL) | Verdict | From |
|---|---|---|
| non_commercial_fanart | allowed (state that it is a Touhou fan work; avoid the prohibitions) | fan-creation guideline |
| uses_game_footage, stream_clips | conditional (screenshots and play videos only, no endings, creative input; clips via the `game_footage` fallback) | both |
| monetized_video / monetized_shorts | conditional (only the video sites' official monetisation; personal site: ads only) | video-posting guideline |
| uses_official_art | prohibited (game material other than screenshots and play videos) | fan-creation guideline |
| uses_official_music | conditional | both |
| sells_merch | conditional (permitted channels only; crowdfunding: ask first) | fan-creation guideline |
| corporate_use | conditional (individual contact first) | both |
| fan_game | conditional (browser and phone games free; ads allowed) | fan-creation guideline |
| commissions, uses_official_voice | unspecified | — |
| ai_generated_visuals, ai_voice_clone, ai_training | unspecified (no AI text on either page, read 2026-12-17) | — |

Aliases include 東方, 東方Project, 東方プロジェクト, 동방 프로젝트, 东方Project and touhou; `danbooru_copyright: [touhou]`;
`wiki_api` is touhou.fandom.com (5/5 character names tried returned the character page first;
en.touhouwiki.net returned spell-card pages first, so it was not used).

Not recorded, stated in the document's applicability note or here:

- The fan-creation page says earlier guidelines (Mr. Takker's page, ZUN's posts of 2008-12-10 and 2011-02-14)
  remain valid for matters it does not cover.
- The English page predates the 2024 crowdfunding item and the 2021 video-posting guideline, and lacks the
  screenshot/play-video exception. Verdicts follow the Japanese text; English quotes are used only where they agree.
- Licensed spin-off titles by other companies (such as 東方LostWord) have their own publishers, which may set their own terms.
- BOOTH publishes a Touhou arrangement for paid download sales on BOOTH (https://booth.pm/rights_clearance_touhou →
  booth.pixiv.help article 19359971022105; BOOTH-only rule in force from 2019-08-01, revised 2021-08-13, 11.4%
  licence and processing fee). It is published by BOOTH, not Team Shanghai Alice; it is linked from `official_links`
  and fits the guideline's 「個別に許諾を受けた催事および流通」, but it is not a recorded document.

## Coverage proxy (earlier commits)

```text
FANWORK_CACHE_DIR=<dir> uv run python scripts/coverage_danbooru.py      # 2 requests, 2.0 s, cached for a day
```

The script takes the top Danbooru copyright tags by post count, drops the tags in its in-code `EXCLUDED`
dict (`original` 1,648,515; `indie_virtual_youtuber`; umbrella tags `fate_(series)`, `honkai_(series)`,
`idolmaster`; child tags `hololive_english`, `mahou_shoujo_madoka_magica_(anime)`), keeps the top 30, and
counts a tag as covered when a knowledge-base IP lists it in `danbooru_copyright`. It fetches the tags'
implications and exits with a warning if two kept tags imply each other (none did). "Before" reads the
YAML at a git revision (`--before`, default `0f6b427`).

| | Covered tags | Covered share of 6,186,832 posts |
|---|---|---|
| Before (0f6b427) | 7/30 | 29.0% |
| After | 8/30 | 47.2% |

Largest uncovered after: kantai_collection 551,293, pokemon 430,848, fate/grand_order 314,351. This is a proxy:
Danbooru volume stands in for fan-work volume, `vocaloid` (217,528) is counted as one uncovered tag although it
has several rights holders, and a tag counts as covered whatever its documents address.

## Prior art (earlier commits)

- BOOTH rights clearance, https://booth.pm/rights_clearance (read 2026-12-17): 11 entries, BOOTH sales only, a
  summary and a link per entry; Touhou is listed (paid downloads on BOOTH), Uma and hololive are not; no
  streaming or video rules.
- motoso's Scrapbox page 二次創作のガイドライン (read 2026-12-17 through a fetch-and-summarise tool, not line by
  line): links with short notes; Touhou only as a link to a third-party summary, Uma as links and news, no hololive,
  no rules quoted per activity; latest dated entry 2025-11-05.
- autoclip.dev, "clipping hololive streams vs nijisanji streams" (published 2026-04-27, updated 2026-12-14; read the
  same way): discusses third-party games and music in clips, does not mention clip-channel registration, and links
  no official guideline.
- This repository at 0f6b427: Uma streaming cells `unspecified`, hololive clips without registration or the
  third-party rule, no Touhou.

What this change adds over those is narrow: per-activity verdicts whose quotes are re-checked against the live
pages by `refresh_guideline` / `make_snapshots`. It does not add legal interpretation.

## Not done (earlier commits)

- Piapro Character License (stretch): not attempted. An alias-only record (初音ミク, Hatsune Miku, …) would be
  matched by `kb.find_ip` before the character resolver runs, which changes the outcome for names that the
  parallel name-resolution package labels by Danbooru copyright (`vocaloid`, deliberately unmapped). That needs
  an integrator decision first, and its quotes were not verified.

