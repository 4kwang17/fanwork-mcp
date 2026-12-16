# Knowledge-base accuracy fixes, plus Touhou Project

Branch `alpha/kb-accuracy-touhou`, based on `0f6b427`. All numbers below were measured on 2026-12-17
on the build machine (20 cores, shared with other jobs; Chrome 159 for browser-rendered pages).

![Touhou review sheet rendered by check_use_case](kb-accuracy-touhou-sheet.png)

The sheet above was produced by a real MCP stdio call (1180 px palette PNG, 587,534 bytes):

```text
check_use_case(ip_or_character="東方Project",
               activities=["sells_merch", "monetized_video", "uses_official_art", "ai_generated_visuals"],
               render=true)
```

Example prompts that now get an answer instead of "not covered" or "unspecified":

- 「東方の二次創作ゲームをSteamで有料販売してもいい？ 収益化した実況動画は？」
- "I want to monetise Uma Musume gameplay videos on YouTube and TikTok in Japan. What does Cygames require?"
- "Can I run a monetised hololive clip channel? Do I have to register it?"

## What changed

| Area | Before (0f6b427) | After |
|---|---|---|
| Uma Musume, JP gameplay video | game footage, monetised video, official music: `unspecified` | `conditional`, cited from two Cygames streaming pages (see below) |
| hololive `stream_clips` | 4 conditions | 6 conditions: + clip-channel registration, + third-party content on monetised clips |
| `checker.region_groups` | an ALL document next to a JP document gave `['JP']` only | regions no document names form their own group (`KR / GLOBAL`) |
| Touhou Project | not covered | `touhou.yaml`, status `verified`, two official documents, 33 quote checks |
| Coverage proxy | none | `scripts/coverage_danbooru.py` |

Files: `src/fanwork_mcp/data/guidelines/{umamusume,hololive,touhou}.yaml`, `src/fanwork_mcp/data/snapshots.json`,
`src/fanwork_mcp/checker.py`, `scripts/coverage_danbooru.py`, `tests/test_kb.py`, this file and its PNG.
`kb.py` is unchanged, as are the YAML schema and the rule keys.

## Core baseline and re-run

| Check | Command | Baseline (0f6b427) | After |
|---|---|---|---|
| Test suite | `uv run pytest -q` | 11 passed in 4.45 s (critic: 2.18 s) | 15 passed (11 pre-existing + 4 new); wall time see below |
| Hero render | `FANWORK_CACHE_DIR=<fresh dir> /usr/bin/time -v uv run python scripts/render_demo.py`, then `git checkout -- docs/` | run 1: 4.21 s wall, 240,604 kB max RSS; run 2: 9.49 s, 240,592 kB | run 1: 9.71 s, 240,660 kB; run 2: 8.98 s, 239,340 kB |
| Hero PNG md5 (same day) | `md5sum docs/demo-report.png` | `363b8b128bd395953fc2f845c26fe6c3` (both runs) | `363b8b128bd395953fc2f845c26fe6c3` (both runs); `demo-report.json` also identical |
| Quote verification | `uv run python scripts/make_snapshots.py` | 146/146 checks found, 126 unique (source URL, quote) pairs, 12 sources | 211/211 found, 191 unique pairs, 17 sources; all 12 old source hashes unchanged |

Test-suite time could not be compared by wall clock: other jobs pushed the load average to 160–290 on 20 cores
while the final run took place (15 passed in 26.01 s; the stdio smoke test alone took 22.5 s). Two alternating
pairs under that load, `/usr/bin/time uv run --no-sync pytest -q` with this branch stashed and then restored:
baseline 18.64 s and 57.44 s wall (7.46 s and 6.60 s user CPU), after 14.57 s and 25.88 s wall (6.69 s and
5.10 s user CPU). The four new tests are offline; the slowest takes 0.34–0.46 s (first knowledge-base load).

The render wall time is dominated by network lookups with a cold cache and by machine load from other jobs:
the two baseline runs differ by 5.3 s with identical code, so no speed claim is made either way. The
committed `docs/demo-report.png` (md5 `c01d4189…`) differs from today's render because the sheet prints the
date; same-day before/after renders are byte-identical. Baseline run 1 was taken before any edit; baseline
run 2 with this branch's changes stashed (`git stash push -u`), which were then restored (`git stash pop`).

## Region grouping fix (rule bug)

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

## Uma Musume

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

## hololive clips

Conditions went from 4 to 6, each backed by quotes that `make_snapshots hololive` finds verbatim (EN 22/22, JA 5/5):

- Clip-channel registration. JA: 「切り抜き動画を制作される皆様は、当社に対し、下記のフォームからご自身の切り抜き動画チャンネルを登録するようお願いいたします。」
  EN: "All individuals and/or groups involved in the creation of clips featuring our talent and/or content may
  register their clip channels with our company using the form linked below." The Japanese text asks for
  registration and the English text makes it optional; the condition says so.
- Third-party content. EN: "Should the clip contain any third-party IPs, copyrights, or such, please ensure that
  you follow the rights holder's guidelines and/or terms of use." JA, on monetised clips: 「投稿プラットフォームの利用規約、元動画に含まれる第三者コンテンツ権利者の利用規約等その他関係する規約に抵触しないことを前提に」

The verdict stays `conditional`. `tests/test_kb.py::test_hololive_clips_ask_for_channel_registration` asserts both conditions.

## Touhou Project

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

## Coverage proxy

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

## Prior art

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

## Open modelling questions (reported, not changed)

1. HoYoverse titles omit KR under `region='ALL'`: Genshin, HSR and ZZZ have GLOBAL and JP documents and no ALL
   or KR document, so their reports have no KR group, and `region='KR'` returns "No guideline document is recorded
   for this region." The HSR and ZZZ guides exclude only mainland China and Japan, which suggests KR falls under
   GLOBAL, but no Korean document was checked.
2. Uma KR and GLOBAL streaming rules are unverified (see above).
3. Two Uma JP streaming pages with different platform lists are both applied; the engine has no "supersedes".
4. `stream_clips` falls back from `clips` to `game_footage` (`ACTIVITY_RULES`), so Uma JP and Touhou clips read
   `conditional` from gameplay-video rules. Uma's conditions exclude re-uploading other people's videos; Touhou's
   video guideline asks for the streamer's own creative input and permission for third-party IP. Neither page
   has a clip-specific rule.
5. Schema gaps: no activity-scoped corporate permission (Uma's gameplay pages permit 法人 for gameplay video
   only), no crowdfunding key (Touhou), no way to say a document is an older translation of another source in
   the same document (Touhou EN 2020 vs JA 2024).
6. Touhou `official_music`: whether the games' own audio files are "game material" is not spelled out; the
   prohibition is attached as a `related` quote and the summary says so.
7. `fetch: static` text (`refresh.html_to_text`) drops HTML comments but keeps CSS-hidden text; the Touhou
   sources use `fetch: browser` for that reason. No other source was changed.

## Not done

- Piapro Character License (stretch): not attempted. An alias-only record (初音ミク, Hatsune Miku, …) would be
  matched by `kb.find_ip` before the character resolver runs, which changes the outcome for names that the
  parallel name-resolution package labels by Danbooru copyright (`vocaloid`, deliberately unmapped). That needs
  an integrator decision first, and its quotes were not verified.

## Tests (lean)

`tests/test_kb.py`, 4 tests, offline:

- `test_all_region_document_does_not_drop_unnamed_regions_regression`: the region bug, plus the unchanged groups listed above.
- `test_uma_jp_gameplay_video_follows_streaming_guidelines_not_whole_project_keys`: no `unspecified` rows for
  game footage and monetised video in JP, the new document id is cited, corporate_use and sells_merch are not
  `allowed`, and `KR / GLOBAL` uses only the derivative guideline.
- `test_hololive_clips_ask_for_channel_registration`.
- `test_touhou_record_from_both_official_documents`: `find_ip('東方')`, the Danbooru tag, the video-posting
  document deciding monetized_video, and the three AI activities `unspecified`.

Live checks (network, not in the suite): `make_snapshots` above, and a real MCP stdio session against this
branch's server: `check_use_case` for 東方, ウマ娘 (with `render=true`, image content returned) and hololive,
then `refresh_guideline('touhou')` and `refresh_guideline('umamusume')`, all sources `unchanged` with every
quote found (33/33 and 34/34).

## Notes for the integrator

- Touhou characters now resolve to a covered IP through `ip_for_danbooru_copyright('touhou')` (for example
  Danbooru `hakurei_reimu`). Name-resolution fixtures labelled by Danbooru copyright should expect `touhou`.
- `snapshots.json` was regenerated only for umamusume, hololive and touhou; other entries keep their
  2026-12-16 `fetched` date. A full `make_snapshots.py` run today found 211/211 quotes and no hash change in
  the other sources.
- The rules-at-a-glance grid will gain the Touhou row and the Uma `KR / GLOBAL` group; the Uma cross-title
  document has `scope: publisher-wide`, so its cells get the caveat mark.
