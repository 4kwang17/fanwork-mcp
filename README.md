# fanwork-mcp

**"May I do this with that IP, in that region?" One verdict per activity, quoting the official guideline wherever it speaks.**

fanwork-mcp is an MCP server for 二次創作 / 2차 창작 (fan works). Give it an IP or a character and the planned activities, such as monetised Shorts, merch, a clip channel or an AI voice. It answers `allowed`, `conditional`, `prohibited` or `unspecified` for each one, separately for JP, KR and GLOBAL. Every verdict a guideline addresses comes with the official text, quoted word for word, and its URL. It covers 9 game and VTuber IPs. There is no LLM inside and no API key.

```bash
claude mcp add fanwork -- uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp
```

![二次創作ルール早見表: 9 IPs, 15 region groups and 15 activities, one ink stamp per cell](docs/rules-at-a-glance.png)

<sub>All 9 IPs at once: real output of `compare_ips(render=true)`, called over MCP stdio by [`scripts/render_grid.py`](scripts/render_grid.py) with `FANWORK_TODAY=2026-12-17`. 可 = allowed, 条件 = conditional, 不可 = prohibited, なし = not addressed in the recorded documents (this is not permission). † marks a verdict that changes once the same project is monetised. ※ marks a verdict that rests on a document not scoped to that title alone, or one with an applicability note. Every cell that isn't なし names its document, rule and quote URL in [`docs/rules-at-a-glance.json`](docs/rules-at-a-glance.json).</sub>

## One call, one review sheet

```text
check_use_case(ip_or_character="Hoshino",
               activities=["monetized_shorts", "ai_voice_clone", "uses_official_voice"], render=true)
```

| Region group (deciding document) | `monetized_shorts` | `ai_voice_clone` | `uses_official_voice` |
|---|---|---|---|
| JP ([Yostar guideline](https://bluearchive.jp/fankit/guidelines)) | conditional | unspecified | **prohibited**: 「直接的にコンテンツの素材（イラスト、動画、音声、楽曲等）をコピー、スキャン、サンプリング、トレース等で使用するなど、創作性が無いまたは低いもの」 |
| KR / GLOBAL ([NEXON Korea guide, 2024-09-13](https://member.nexon.com/policy/gameipguide.aspx)) | allowed | **conditional**: ⑥2 「인공지능(AI)을 활용하여 UGC를 제작하는 경우 … 음성권, 초상권, 퍼블리시티권 등 제3자의 권리를 침해하지 않아야 하며, 권리 주체의 동의가 필요한 경우에는 직접 그 동의 또는 허락을 받아야 합니다.」 | unspecified |

"Hoshino" resolves to Takanashi Hoshino (Blue Archive), who had 16,266 Danbooru posts when this was rendered. No
character from another franchise matches the name exactly, so no choice is needed. The overall verdict is
`prohibited`, from the JP row. The tool also returns
a stamped review sheet ([full size](docs/demo-report.png), produced by
[`scripts/render_demo.py`](scripts/render_demo.py)) and the JSON ([`docs/demo-report.json`](docs/demo-report.json)):

<a href="docs/demo-report.png"><img src="docs/demo-report.png" width="640" alt="Fan-Work Rights Review Sheet for Takanashi Hoshino: JP and KR / GLOBAL sections with ink stamps and quoted grounds"></a>

## Why this exists

A fan-made Short, a doujin booth, a VTuber clip channel or an AI-voice parody each has to answer the same question
before it goes public: what does the rights holder allow, and where? The answer is spread across official pages in
three languages. It differs by region (Blue Archive: Yostar in JP, NEXON in KR) and changes without notice. Agent
pipelines that publish content need the answer as data, not as a web page.

fanwork-mcp is a deterministic checker for those pipelines and for developer-creators:

- **A cited verdict per activity and region.** Each verdict is `allowed`, `conditional`, `prohibited` or
  `unspecified`. The first three carry the verbatim official excerpt, its URL, the conditions and the credit line;
  `unspecified` means no recorded document addresses the activity.
- **JP, KR and GLOBAL are kept apart.** Each region group uses its own documents.
- **The quotes are re-checkable.** `scripts/make_snapshots.py` (and the `refresh_guideline` tool for one IP)
  fetches the live pages and checks that every quote is still there. On 2026-12-17 it found 265/265 quote checks
  (245 unique quotes over 23 source URLs). The exception is Project Moon's 2023 guideline, which is published as
  images.
- **No guessed IPs.** A character name gets a verdict only when it clearly belongs to one covered IP. Otherwise the
  answer is `needs_choice` or `not_covered`, both with `verdict: null`. See "How names are resolved" below.
- **No LLM inside, no API keys, no paid services.** Your MCP client's model decides what to ask. It can pass its own
  judgement through `transformative`, `creator_type` and `merch_units`.

### Alternatives, and how this differs

Websites for people already exist, and they cover far more works than this project. Use them.

| Resource | What it has (checked 2026-12-17) | Difference |
|---|---|---|
| [にじガイド nijiguide.com](https://nijiguide.com/) (二次創作ガイドラインの早見表) | Per-work summaries in 6 categories including 生成AI, with last-checked dates and change history. It covers 原神, HSR and ZZZ. Its 生成AI page says 68 of its 772 works have an official statement on generative AI. | Far broader coverage, made for people. The pages we saw paraphrase the conditions (with short quoted fragments) and have no KR/GLOBAL split and no machine-readable verdicts. |
| [二次創作ガイドライン.com](https://niji-guidelines.com/) | 73 IPs, symbol ratings with an AI column, last-checked dates. | Broader, made for people. Symbol ratings without a quote per cell. |
| [ゲーム配信規約データベース](https://game-guideline-db.com/) | Streaming and monetisation rules for many games, with source links. | Streaming only: no merch, fan works or AI. |
| [BOOTH rights clearance](https://booth.pm/rights_clearance) | Arrangements for selling on BOOTH. | BOOTH sales only. |
| [anilist-mcp](https://github.com/yuna0x0/anilist-mcp) (90★), [Booru-Pictag-Get-MCP](https://github.com/echo-xianyu/Booru-Pictag-Get-MCP) (23★), [blue-archive-mcp](https://github.com/amxkifir/blue-archive-mcp) (2★) | MCP servers for anime metadata, booru tags and Blue Archive game data (star counts from `gh`, 2026-12-17). | No guideline or rights layer. |

As far as we checked (GitHub search, the official MCP Registry and the sites above, 2026-12-17), fanwork-mcp is the
only tool that answers "may I do activity X with IP Y in region Z?" as data an agent can call. It gives a
deterministic verdict per activity, each addressed one tied to a verbatim official excerpt that a bundled script
re-verifies on the live page. It covers 9 IPs, which is far fewer than the sites above.

### What the first public version (0.1.0) got wrong

The day after release, a review compared every verdict with the official pages. It found that 0.1.0 had reported
the following wrongly:

- Blue Archive KR: AI and merch;
- Project Moon: AI training;
- Genshin, Star Rail and ZZZ: no documents at all for KR;
- merch within a quantity limit reported as `allowed`;
- hololive: AI training reported as prohibited;
- character names: 12 of 21 test names got a verdict under the wrong IP.

All of these are fixed, each with a regression test. The details are in [CHANGELOG.md](CHANGELOG.md), and the
evidence is in [`docs/features/`](docs/features).

## Quickstart

Requirements:

- [uv](https://docs.astral.sh/uv/). It fetches Python 3.12 or newer if needed.
- For `render=true` and for refreshing JS-rendered pages: Google Chrome, which is used automatically if installed.
  Otherwise point `FANWORK_CHROME` at any Chrome or Chromium binary, or install Playwright's Chromium once:

  ```bash
  uvx --from git+https://github.com/4kwang17/fanwork-mcp playwright install chromium
  ```

  uv warns that `playwright` comes from a dependency and suggests `uvx --from playwright`. Keep the command above:
  it installs the browser build that matches the Playwright version fanwork-mcp uses.

The first `uvx` run installs about 215 MB. The Playwright Python package, which bundles its own driver, is about
165 MB of that (measured with `du` on Linux, Python 3.14, 2026-12-17).

**Claude Code**

```bash
claude mcp add fanwork -- uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp
```

**Claude Desktop** (`claude_desktop_config.json`) and **Cursor** (`~/.cursor/mcp.json` or `.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "fanwork": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/4kwang17/fanwork-mcp", "fanwork-mcp"]
    }
  }
}
```

**Any stdio MCP client:** `uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp`

Optional environment variables:

- `FANWORK_CACHE_DIR`: cache folder. The default is your OS user cache folder, for example `~/.cache/fanwork-mcp`.
- `FANWORK_CHROME`: path to a Chrome or Chromium binary.
- `FANWORK_TODAY=YYYY-MM-DD`: pins the date used for staleness and on the sheets, for reproducible renders.

## Tools

| Tool | What it returns | Key inputs |
|---|---|---|
| `check_use_case` | A verdict per activity and region group, with the cited excerpt, URL, conditions, engine notes, credits, prohibited content, a staleness flag and the disclaimer. Optionally the review-sheet PNG. For an unclear name it returns `needs_choice` or `not_covered` instead, with no verdict. | `ip_or_character`, `activities[]`, `region`, `ip`, `creator_type`, `merch_units`, `transformative`, `render` |
| `compare_ips` | Every IP × region group × activity cell from the same engine, each with document id, rule key and quote URL. Also counts, headline facts and the † and ※ marks. Optionally the ledger PNG. | `ips?`, `activities?`, `region`, `with_quotes`, `render` |
| `get_guideline` | The full record for one IP: rules, quotes with URLs, scope quotes, credits, prohibited content. | `ip`, `region?`, `rule?` |
| `list_ips` | The covered IPs, their regions, documents, status and staleness. | none |
| `refresh_guideline` | Re-fetches the official pages one IP cites, compares their hashes with the shipped snapshot, checks every quote and returns a diff from the second run on. | `ip` |
| `search_character` | Turns a name or alias (EN/JA/KO) into candidates with their IP, Danbooru tag, post count and own franchise, plus the same resolution decision that `check_use_case` uses. | `query`, `ip?` |
| `character_resources` | Links and metadata only: official pages, the SchaleDB profile, a short attributed wiki excerpt, Danbooru tag info with `rating:g` sample post links, Pixiv tag-search links. | `character`, `ip?` |
| `tag_info` | Danbooru tag info: category, counts per rating, other names, related tags, sample post links. | `tag`, `ratings` (default `g`), `allow_explicit` (default false) |

The 15 activities are:

- fan works: `non_commercial_fanart`, `fan_game`, `commissions`, `sells_merch`, `corporate_use`;
- video: `monetized_video`, `monetized_shorts`, `uses_game_footage`, `stream_clips`;
- official material: `uses_official_art`, `uses_official_voice`, `uses_official_music`;
- AI: `ai_generated_visuals`, `ai_voice_clone`, `ai_training`.

`uses_official_voice` and `uses_official_music` mean official audio used as material, for example as BGM or voice
clips. Game audio that is only heard inside gameplay footage counts as `uses_game_footage`. The region is `ALL`,
`JP`, `KR` or `GLOBAL`; the US, EU, TW and every other region map to `GLOBAL`.

## Examples (real outputs, trimmed)

The prompts are examples of what a user might type. Whether a given MCP client turns them into exactly these
calls has not been measured. The calls and outputs are real, run in-process on 2026-12-17 against live data.

**"블루 아카이브 캐릭터로 AI 보이스 팬영상을 만들고 굿즈도 팔고 싶어. 한국 기준으로 확인해 줘."**

```text
check_use_case("블루 아카이브", ["ai_voice_clone", "sells_merch", "ai_training"], region="KR")
→ ai_voice_clone  conditional  nexon_game_ip_guide ⑥2
    「인공지능(AI)을 활용하여 UGC를 제작하는 경우 … 동의 또는 허락을 받아야 합니다.」
  sells_merch     conditional  nexon_game_ip_guide ⑤3
    「네코제, 마비노기 판타지파티, 사이퍼즈 한데이, 던파 플레이마켓 등 넥슨이 공식적으로
      개최하는 행사에서는 게임굿즈를 판매할 수 있습니다.」
  ai_training     unspecified  (training is not mentioned)
```

**"Can I sell Yuuka acrylic stands?"**

```text
check_use_case("Yuuka", ["sells_merch"])
→ result: needs_choice, verdict: null
  choices: touhou · Kazami Yuuka · 20,647 posts | blue_archive · Hayase Yuuka · 19,791 posts
  (no franchise has ≥ 4× the posts of the next;
   call again with ip="touhou" or ip="blue_archive")
```

**"Hatsune Miku merch?"**

```text
check_use_case("Hatsune Miku", ["sells_merch"])
→ result: not_covered, verdict: null, copyright: vocaloid
  (also listed as a Blue Archive collaboration guest;
   a prefilled coverage-request issue link is included)
```

**"Is it OK to train a voice model on Limbus Company voice lines?"**

```text
check_use_case("Limbus Company", ["ai_training", "ai_voice_clone", "ai_generated_visuals"])
→ ai_training           prohibited   pm_fanwork_notice_2025_09_26 (Steam, 2025-09-26):
                                     "…crossing the established Fanwork Guidelines, including …
                                     AI training, and the use of voice actor performances for
                                     purposes of AI training."
  ai_voice_clone        prohibited   same notice
  ai_generated_visuals  unspecified
```

**"300 Genshin keychains for an online shop in Korea?"**

```text
check_use_case("genshin_impact", ["sells_merch"], region="KR", merch_units=300)
→ sells_merch  conditional
    "300 units per item is within the limit (≤ 500), so no declaration or authorisation is
     needed for the quantity. This covers light hobby goods offered for sale online only.
     Figures … still need authorisation before sale, and official source material may not
     be used or retouched."
```

**"Which of these IPs say anything about AI?"**

```text
compare_ips(activities=["ai_generated_visuals", "ai_voice_clone", "ai_training"])
→ 45 cells: 0 allowed, 2 conditional, 4 prohibited;
  39 not addressed in the recorded documents as read on 2026-12-17
  conditional: Blue Archive KR / GLOBAL visuals + voice (NEXON ⑥2)
  prohibited:  Honkai: Star Rail KR / GLOBAL visuals (Fan Creations Guide v2.0, Q6,
               merchandise Q&A), hololive voice clone (song-voice extraction for speech
               generation), Project Moon voice clone + training (2025-09-26 notice)
```

**"우사다 페코라 클립 채널 수익화 돼?"**

```text
check_use_case("우사다 페코라", ["stream_clips", "monetized_video"])
→ resolved through Wikidata (ko label) to hololive (cover_derivative_works)
  stream_clips     conditional  source URL and title first in the description; upload after the
                                VOD is public; no Content ID; no members-only or paid content;
                                register the clip channel with COVER (requested in the JP text)
                   「切り抜き動画を制作される皆様は、当社に対し、下記のフォームからご自身の
                     切り抜き動画チャンネルを登録するようお願いいたします。」
  monetized_video  conditional  "We will not interfere with the use of partner programs or
                                creator programs on video sharing sites such as YouTube…"
```

**"Has Project Moon's guideline changed since this was recorded?"**

```text
refresh_guideline("project_moon")
→ pm_fanwork_notice_2025_09_26 (steam_news): unchanged, quotes 3/3 found
  pm_fanwork_guidelines_2023 (X post, images): unchanged; quotes not text-checkable
```

More worked examples, with before and after numbers, are in [`docs/features/`](docs/features):

- [knowledge-base accuracy](docs/features/kb-accuracy-touhou.md);
- [name resolution](docs/features/trustworthy-name-resolution.md);
- [the compare grid](docs/features/rules-at-a-glance.md).

## How verdicts are decided (deterministic)

1. Each activity maps to rule keys; for example, `ai_voice_clone` maps to `ai_voice_clone`. Every document that
   covers the region gives its recorded verdict. A rule a document does not record is `unspecified`. The activity
   takes the strictest verdict among the documents that address it.
2. **Severity:** `prohibited` > `unspecified` > `conditional` > `allowed`. A region group takes its worst row, and
   the report takes its worst region. `unspecified` ranks above `conditional` because an unaddressed use has no
   permission behind it.
3. **Non-commercial-only material.** Some rules limit official audio used as material to non-commercial use, for
   example in the HoYoverse rules. When such a rule is combined with `monetized_*`, `sells_merch`, `commissions` or
   `corporate_use`, the row becomes `prohibited`, and a note says why. In the grid, † marks these 6 cells.
4. **`merch_units`** is compared with published quantity limits: under 300 per single category for Star Rail and
   ZZZ, and up to 500 per item for individuals (200 for groups) for Genshin. Within the limit the row stays
   `conditional`, with a note that the quantity needs no declaration and a list of what still applies (for example,
   figures need authorisation and official material may not be used). Above the limit it says to apply first.
5. **`transformative`:** `false` applies the guideline's copy clause, for example Yostar's ban on copying or
   sampling with low creativity. `true` applies the creative-use reading. Leave it `null` unless the user described
   how official material is used.
6. `creator_type="company"` adds the corporate-use rule.

### How names are resolved

A name resolves to an IP only through an exact name, alias or Danbooru "other name". It must also have at least
**4×** the Danbooru posts of the best match from another franchise. R = 4 was pre-registered before the resolver was
written. Otherwise:

- **`needs_choice`**: lists each franchise with its post count, and gives a ready `next_call` with `ip=`.
- **`not_covered`**: names the character's own work, the covered IPs and a prefilled issue link that contains only
  the typed name and the Danbooru tags.

Collaboration guests keep their own franchise, and crossover tags never count. Korean and Japanese names that
nothing else matches go to Wikidata.

Measured with [`scripts/eval_resolve.py`](scripts/eval_resolve.py) against live Danbooru and Wikidata. The baseline
is 0.1.0 (commit 0f6b427). The last column is a re-run on the merged 0.2.0 knowledge base, on 2026-12-17:

| | 0.1.0 | 0.2.0 |
|---|---|---|
| Silent wrong-IP verdicts, 58 pre-registered names | 18/58 | **0/58** |
| … on the 21 names of the original probe | 12/21 | **0/21** |
| Correct IP where the label is a covered IP | 25/34 | **34/36**† |
| Korean names with the labelled outcome | 6/17 | **14/17** |
| Silent wrong-IP verdicts, 27 held-out names labelled later | 5/27 | **2/27** (Faust, Mika) |

† The expected IP is computed from the knowledge base that is present. Touhou is covered in 0.2.0, so Reimu and
Marisa now count as covered labels.

The held-out block is the fairer estimate, and the 0-wrong claim does not hold on it. A cold lookup takes a median
of 2.9 s per name. A Korean name that has to go through Wikidata can take up to about 19 s, because Wikidata
requests are spaced 6 s apart for unidentified clients.

## Knowledge base (read on 2026-12-17)

| IP | Documents, with the regions they decide | Quote checks |
|---|---|---|
| Blue Archive | [Yostar guideline](https://bluearchive.jp/fankit/guidelines) (JP) · NEXON Korea [게임 IP 사용 가이드 2024-09-13](https://member.nexon.com/policy/gameipguide.aspx) + [English page](https://m.nexon.com/terms/716) (KR, GLOBAL; publisher-wide, Korean wording decides) | 40/40 |
| Genshin Impact | [Legal FAQ, zh-tw](https://www.hoyolab.com/article/143098) (KR, GLOBAL, JP) · [Merchandising Authorization](https://www.hoyolab.com/article/1372702) (KR, GLOBAL) · [COGNOSPHERE JP guideline](https://www.hoyolab.com/article/1075362) (JP) | 29/29 |
| Honkai: Star Rail | [Fan Creations Guide v2.0](https://hsr.hoyoverse.com/en-us/news/125457) (KR, GLOBAL) · COGNOSPHERE JP guideline (JP) | 31/31 |
| Zenless Zone Zero | [Fan Creations Guide v1.0](https://www.hoyolab.com/article/30075725) (KR, GLOBAL) · COGNOSPHERE JP guideline (JP) | 28/28 |
| hololive production | [Derivative Works Guidelines](https://hololivepro.com/en/terms/) ([JP](https://hololivepro.com/terms/)), including the clip, music and fan-game add-ons (all regions) | 27/27 |
| NIJISANJI | [ANYCOLOR二次創作ガイドライン](https://www.anycolor.co.jp/guidelines/) ([EN](https://www.anycolor.co.jp/guidelines/en/), [KR](https://www.anycolor.co.jp/guidelines/kr/)) (all) | 26/26 |
| Project Moon | [Fanwork Guidelines, X post with 4 images](https://x.com/ProjMoonStudio/status/1629085462236397573) (all) · [2025-09-26 Steam notice](https://store.steampowered.com/news/app/1973530/view/1811772772271621) (all) | 3/3 + images* |
| Touhou Project | [二次創作ガイドライン](https://touhou-project.news/guideline/) ([EN, 2020](https://touhou-project.news/guidelines_en/)) · [動画投稿ガイドライン](https://touhou-project.news/guideline_videoposting/) (all) | 33/33 |
| Uma Musume Pretty Derby | [二次創作ガイドライン](https://umamusume.jp/derivativework_guidelines/) (all) · [配信ガイドライン](https://umamusume.jp/news/detail?id=107) + [Cygames streaming guidelines](https://form.cygames.co.jp/streaming_guidelines/) (JP) · [Fan-Created Content Guidelines](https://umamusume.com/fan-createdguide/) (GLOBAL) · [official KR cafe notice](https://m.cafe.daum.net/umamusume-kor/Z4os/6) (KR) | 48/48 |

The quote checks come from `scripts/make_snapshots.py` on 2026-12-17: 265/265 checks, exit 0. The COGNOSPHERE JP
page is counted once for each of its 3 IPs.

\* Project Moon's 2023 guideline is four images, so it was read in a browser and transcribed. `refresh` can only
detect whether the post text or the list of images changed.

**Judgement calls a human should review.** Each one is visible in the data and the reports:

- The NEXON-wide guide is applied to Blue Archive KR/GLOBAL, with the Korean text deciding where it differs from
  the English page.
- One COGNOSPHERE JP guideline, posted under Honkai Impact 3rd, is applied to Genshin, Star Rail and ZZZ.
- The Genshin zh-tw FAQ is applied in JP, because its scope excludes only mainland China.
- Star Rail v2.0 Q6, an answer in the merchandise Q&A, is read as `ai_generated_visuals: prohibited`.
- Project Moon's notice is read as banning AI voice cloning through "voice actor performances for purposes of AI
  training".

The reasoning is in [`docs/features/kb-accuracy-touhou.md`](docs/features/kb-accuracy-touhou.md).

To update or add an IP, see [CONTRIBUTING.md](CONTRIBUTING.md).

## FAQ

**Is this legal advice?** No. It matches the activities you describe against short excerpts as they read on the
retrieval date. Local law, platform rules and the rights holder's case-by-case decisions still apply. Every answer
carries that disclaimer.

**Why is so much "なし / unspecified"?** Because the official documents don't address those uses. For example,
`ai_training` is not addressed in 14 of 15 region groups, and commissions in 14 of 15. Silence is not permission;
the safe reading is "ask the rights holder".

**Does it call an LLM or need API keys?** No. It uses public pages and APIs: Danbooru, SchaleDB, the hololive
talent list, Fandom and wiki.gg, Wikidata and Steam news. It sends a generic User-Agent, keeps per-host delays and
caches on disk.

**How fresh is it?** Every page was read on 2026-12-17. Reports warn after 180 days. `refresh_guideline` re-checks the
pages already cited, but it can't discover new documents. See Limitations.

**Will my agent call it from a plain-language prompt?** It should: the tool descriptions are written for that. This
has not been measured; every number above comes from direct tool calls.

**Does it download or re-host images?** No. It returns links and metadata. Sample posts default to `rating:g`.

**Why isn't it in the MCP Registry?** The registry lists servers published as packages, for example on PyPI or npm.
This project is installed straight from GitHub with `uvx --from git+…` and is not published to a package index, so
there is no `server.json`.

## Limitations

- **Maintenance is manual.** `refresh_guideline` and `make_snapshots.py` re-check only URLs the knowledge base already
  cites. They missed NEXON's 2024-09-13 Korean revision and Project Moon's 2025-09-26 notice; a manual audit on
  2026-12-17 found those, plus Star Rail v2.0 and the Uma Musume KR notice. New notices on X, Steam or official news
  pages are only found by people.
- **Coverage is 9 IPs.** The web tables above cover far more.
- **The resolver depends on popularity.** It follows Danbooru post counts, so a fan of a less-drawn character with a
  shared name must pass `ip=`. On names it was not tuned on, 2 of 27 still got a verdict where a choice was expected.
  Uncovered or misspelled Korean names (렘, 후리나) give an error instead of `not_covered`.
- **The ※ mark is noisy.** Under the current rule (document not scoped to one title, or has an applicability note) it
  marks 125 of 135 addressed cells, so it says little. Each cell's JSON lists the reasons.
- **`compare_ips` output is large.** The default JSON is 30,019 characters even without quote text. Narrow it with
  `ips`, `activities` or `region`. The PNG the tool returns is about 1.8 MB; `scripts/render_grid.py` reduces it to
  663 KB.
- **Rendering depends on system fonts.** Bookman/Courier and Noto CJK families are used, with fallbacks. Other fonts
  shift the layout.
- **Blue Archive JP may change hands.** Press reports say the JP service moves from Yostar to NEXON in late January
  2027. The official notice was not read. Re-audit after the transfer.

## Development

```bash
uv sync
uv run pytest -q    # 32 offline tests incl. 1 stdio end-to-end smoke test (needs ffprobe + Chrome/Chromium)
uv run python scripts/make_snapshots.py                          # every quote against the live pages
uv run python scripts/eval_resolve.py --only after               # name resolution on the pre-registered fixture
FANWORK_TODAY=2026-12-17 uv run python scripts/render_grid.py --out docs/        # hero grid
FANWORK_TODAY=2026-12-17 uv run python scripts/render_demo.py --palette          # review sheet
uv run python scripts/render_social.py                           # docs/social-preview.png
```

On the build machine, the suite took 2 to 6 s (warm and fresh environment) and a warm review-sheet render about 2 s.
A `compare_ips(render=true)` stdio call took about 1 s.

## License and third-party notes

- Code: MIT, © 2026 Kwanghee Choi (see [LICENSE](LICENSE)).
- **Guideline excerpts** in `data/guidelines/` are short quotations from the rights holders' public pages, kept for
  citation. Copyright stays with COVER, ANYCOLOR, NEXON, Yostar, HoYoverse/COGNOSPHERE, Project Moon, Team Shanghai
  Alice and Cygames. Full page texts are not redistributed; only SHA-256 hashes are stored.
- Character names and trademarks belong to their owners. This project is not affiliated with or endorsed by any of
  them.
- **Fetched at install time:**
  - the official MCP Python SDK (MIT), httpx (BSD-3), Beautiful Soup (MIT), PyYAML (MIT), platformdirs (MIT) and
    Playwright for Python (Apache-2.0);
  - Playwright's Chromium, if you install it, under its own licence terms.
- No fonts, models, game assets or media from the IPs are included. The images in `docs/` were rendered by this tool
  with the system fonts.
- **Live data** from Danbooru, SchaleDB, Fandom/wiki.gg, Wikidata and Steam is fetched on demand and is subject to
  those sites' terms. Wiki excerpts are CC BY-SA; Wikidata is CC0.

---

## 한국어

**fanwork-mcp**는 "이 IP로, 이 지역에서, 이걸 해도 되나?"라는 질문에 답하는 MCP 서버입니다. 활동마다 판정을 하나씩 내리고,
가이드라인이 다루는 판정에는 권리자 공식 가이드라인의 원문을 그대로 인용합니다. 대상은 블루 아카이브, 원신, 붕괴: 스타레일, 젠레스 존 제로,
홀로라이브, 니지산지, 프로젝트 문, 동방 프로젝트, 우마무스메입니다. JP, KR, GLOBAL은 각각 따로 판정합니다.

- 판정은 `allowed`, `conditional`, `prohibited`, `unspecified` 중 하나입니다. `unspecified`가 아닌 판정에는 인용문, URL, 조건, 크레딧 문구가 붙습니다.
  가이드라인에 없는 내용은 `unspecified`로 둡니다. 허락이라는 뜻이 아닙니다.
- 블루 아카이브 KR은 넥슨코리아의 「게임 IP 사용 가이드」(2024-09-13) 한국어 원문을 따릅니다. ⑥2(AI 활용 UGC의 음성권·초상권·퍼블리시티권,
  필요한 경우 동의)와 ⑤3(넥슨 공식 행사에서의 굿즈 판매)이 여기서 나옵니다. 0.1.0은 영어 페이지만 읽어서 이 두 조항을 놓쳤습니다.
  그 밖의 수정 사항은 [CHANGELOG](CHANGELOG.md)에 있습니다.
- 캐릭터 이름이 어느 IP인지 확실하지 않으면 판정을 내지 않습니다. 동명이인이 비슷하게 많으면 `needs_choice`,
  가이드라인 기록이 없는 작품이면 `not_covered`를 돌려줍니다. 한국어 이름은 Wikidata로도 찾습니다(예: 우사다 페코라 → 홀로라이브).
- `compare_ips` 한 번으로 9개 IP × 지역 × 15개 활동 표를 받을 수 있습니다. 위의 도장 표가 그 출력입니다.
- `make_snapshots.py`는 공식 페이지를 다시 받아 인용문이 아직 있는지 확인합니다. 2026-12-17 기준 265/265를 찾았습니다.
  다만 새 공지는 스스로 찾지 못하므로 사람이 확인해야 합니다.
- LLM 호출, API 키, 유료 서비스는 쓰지 않습니다. 법률 자문이 아닙니다.

설치: `claude mcp add fanwork -- uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp`

## 日本語

**fanwork-mcp** は「この IP で、この地域で、これをしてもいいか」に答える MCP サーバーです。活動ごとに判定を 1 つ返し、
ガイドラインが触れている判定には権利者の公式ガイドラインの原文をそのまま引用します。対象はブルーアーカイブ、原神、崩壊：スターレイル、
ゼンレスゾーンゼロ、ホロライブ、にじさんじ、Project Moon、東方Project、ウマ娘の 9 IP で、JP・KR・GLOBAL を分けて判定します。

- 判定は `allowed` / `conditional` / `prohibited` / `unspecified` のいずれかです。`unspecified` 以外の判定には引用・URL・条件・クレジット表記が付きます。
  記載のない事項は `unspecified`（なし）とします。許可という意味ではありません。
- AI について明記している文書：ホロライブ（楽曲からの音声抽出による音声生成は不可）、NEXON 韓国語ガイド ⑥2、
  スターレイル Fan Creations Guide v2.0 Q6（グッズ Q&A）、Project Moon の 2025-09-26 告知（AI 学習）。
  それ以外の AI 項目は記録した文書に記載がありません。
- キャラクター名の IP が確定できないときは判定を出しません。同名キャラが拮抗すれば `needs_choice`、
  ガイドラインの記録がない作品なら `not_covered` を返します。
- 人が読む早見表としては [にじガイド](https://nijiguide.com/) や [二次創作ガイドライン.com](https://niji-guidelines.com/) の方が
  はるかに多くの作品を扱っています。fanwork-mcp は、エージェントから呼べて、記載のあるセルごとに原文を引用する判定ツールです。
- 引用文は `make_snapshots.py` で公式ページと照合します（2026-12-17 時点で 265/265）。新しい告知の発見は人手に頼ります。
- LLM 呼び出し・API キー・有料サービスは使いません。法的助言ではありません。

導入: `claude mcp add fanwork -- uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp`
