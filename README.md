# fanwork-mcp

An MCP server for fan creators (二次創作 / 2차 창작). It finds a character's resources across subculture databases and checks the official fan-work guidelines of the IP before you publish or monetise.

![Rendered review sheet: Blue Archive character, monetised YouTube Shorts with an AI voice clone](docs/demo-report.png)

The sheet above was produced by this server through a real MCP stdio call ([`scripts/render_demo.py`](scripts/render_demo.py)). This is the call:

```text
check_use_case(ip_or_character="Hoshino",
               activities=["monetized_shorts", "ai_voice_clone", "uses_official_voice"],
               render=true)
```

The structured JSON for the same call is in [`docs/demo-report.json`](docs/demo-report.json). A prompt like *"I want to post monetised Shorts of Hoshino from Blue Archive with an AI voice. Check the fan-work rules and render the review sheet."* should lead an MCP client to that call. The sheet itself was rendered from the tool call shown above, not from that prompt.

What the demo shows:

- "Hoshino" resolves through SchaleDB to Takanashi Hoshino in Blue Archive.
- Japan is covered by Yostar's own guideline. Let's-play videos may earn money there. Sampling official voice audio into a fan work with low creativity is on Yostar's prohibited list. AI is not mentioned.
- Korea and Global have no Blue Archive-specific guideline that could be found. The NEXON-wide Game IP Guide is applied and flagged as publisher-wide. Under it, ad revenue on free platforms is allowed, and voice and AI are not addressed.

## What it does

| Part | What you get |
|---|---|
| **Character search** | Takes KR/JP/EN names and aliases. Sources are SchaleDB (Blue Archive students), hololive's official talent list, and Danbooru wiki "other names" plus tag search. Each match gives the IP, names in three languages, the Danbooru tag and the post count. |
| **Resources** | Official links for the IP. For hololive talents, the official talent page with its YouTube and X links. SchaleDB profile data (school, club, voice actor, illustrator, costume variants). A wiki page with a short attributed excerpt. Danbooru tag info with links to `rating:g` sample posts and the artists' original sources. Pixiv tag-search links. **Links and metadata only. Images are never downloaded or re-hosted.** |
| **Guideline knowledge base** | One YAML file per IP ([`src/fanwork_mcp/data/guidelines/`](src/fanwork_mcp/data/guidelines)). Each records the rights holder, the official URL for each region, the retrieval date (2026-12-16), and short verbatim excerpts with their source URL for every rule. Anything a guideline does not address is recorded as `unspecified`. |
| **Checker** | Gives a per-activity verdict: `allowed`, `conditional`, `prohibited` or `unspecified`. Each verdict comes with the cited excerpt and URL, conditions, engine notes, the required credit text, prohibited-content clauses, a staleness warning after 180 days and a not-legal-advice disclaimer. It can also render the stamped review sheet as a PNG. |
| **Refresh** | Re-fetches the official pages and compares a SHA-256 of the normalised guideline text with the shipped snapshot. It checks that every quoted excerpt is still on the page, and from the second run on it shows a unified diff. No LLM is involved. |

The server makes **no LLM calls and uses no paid APIs**. The client model decides what to check and can pass its own judgement through structured inputs: `transformative` (was official material creatively transformed or copied as-is?), `creator_type` and `merch_units`. Without those inputs, the rules recorded in the knowledge base apply as written.

## Quickstart

Requirements: [uv](https://docs.astral.sh/uv/) and Python 3.12+ (uv fetches Python if needed). Rendering PNGs and refreshing the one JS-rendered page (bluearchive.jp) need a Chromium browser. An installed Google Chrome is used automatically. Otherwise, install Playwright's Chromium once:

```bash
uvx --from git+https://github.com/4kwang17/fanwork-mcp playwright install chromium
# (uv prints a harmless note that `playwright` comes from a dependency)
# or point to any Chrome/Chromium binary:  export FANWORK_CHROME=/path/to/chrome
```

Run the server over stdio:

```bash
uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp
```

**Claude Code**

```bash
claude mcp add fanwork -- uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp
```

**Claude Desktop** (`claude_desktop_config.json`)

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

Optional environment variables: `FANWORK_CACHE_DIR` (default: your OS user cache folder, for example `~/.cache/fanwork-mcp`) and `FANWORK_CHROME`.

## Tools

| Tool | Purpose | Key inputs |
|---|---|---|
| `list_ips` | IPs in the knowledge base, their regions, documents, status and staleness | none |
| `get_guideline` | Full structured record for one IP: rules, quotes with URLs, credits, prohibited content | `ip`, `region?`, `rule?` |
| `check_use_case` | Verdict for each planned activity, per region group, with citations. Can also render a PNG | `ip_or_character`, `activities[]`, `region`, `creator_type`, `merch_units`, `transformative`, `render` |
| `refresh_guideline` | Re-fetch the official pages, hash-compare with the snapshot, check quotes, diff | `ip` |
| `search_character` | Name or alias (EN/JA/KO) → candidate characters with IP and Danbooru tag | `query`, `ip?` |
| `character_resources` | Official links, SchaleDB profile, wiki excerpt, Danbooru info and posts, Pixiv links, guideline pointer | `character`, `ip?`, `post_limit`, `ratings` |
| `tag_info` | Danbooru tag: category, counts for each rating, wiki and other names, related tags, sample post links | `tag`, `ratings` (default `g`), `allow_explicit` (default false) |

Activities accepted by `check_use_case`: `non_commercial_fanart`, `monetized_video`, `monetized_shorts`, `uses_game_footage`, `stream_clips`, `uses_official_art`, `uses_official_voice`, `uses_official_music`, `sells_merch`, `commissions`, `corporate_use`, `fan_game`, `ai_generated_visuals`, `ai_voice_clone`, `ai_training`.

### How verdicts are decided (deterministic)

1. Each activity maps to a rule key, for example `ai_voice_clone` → `ai_training_voice_clone`. Every document that covers the region gives its recorded verdict. A rule that a document doesn't record is `unspecified`. The activity takes the strictest verdict among the documents that address it, and is `unspecified` only when none of them does (for Genshin merch, the merchandise page decides even though the legal FAQ is silent).
2. **Severity order:** `prohibited` > `unspecified` > `conditional` > `allowed`. A region group takes its worst row, and the report takes its worst region. `unspecified` ranks above `conditional` because an unaddressed use has no permission behind it.
3. **Non-commercial-only material in a commercial project.** Some rules are flagged non-commercial-only, such as the HoYoverse rules on character voice and music. When such a rule is combined with `monetized_*`, `sells_merch`, `commissions` or `corporate_use`, that row becomes `prohibited`, and the engine adds a note saying why.
4. **`transformative`:** `false` applies the guideline's copy clause (for example Yostar's ban on copying or sampling with low creativity). `true` applies the creative-use reading. Leave it `null` to keep the recorded default.
5. **`merch_units`** is compared with published quantity limits. Star Rail and ZZZ allow fewer than 300 pieces per single category. Genshin allows up to 500 per item for individuals and up to 200 for groups. Within the limit the row is `allowed`; above it, `conditional` (authorisation needed).
6. `creator_type="company"` adds the corporate-use rule automatically.

## Knowledge base (retrieved 2026-12-16)

Every quote was read on the official page on 2026-12-16. All 126 text excerpts were machine-checked against the live pages by [`scripts/make_snapshots.py`](scripts/make_snapshots.py). The only exception is Project Moon, whose guideline is published as images: it was read at full size in a browser and transcribed.

| IP | Rights holder | Documents (region) |
|---|---|---|
| Blue Archive | Yostar (JP) · NEXON Korea (KR/Global) | [Yostar JP guideline](https://bluearchive.jp/fankit/guidelines) (JP) · [NEXON Game IP Guide](https://m.nexon.com/terms/716) (KR, Global; **publisher-wide**, because no BA-specific guideline was found) |
| hololive production | COVER Corp. | [Derivative Works Guidelines](https://hololivepro.com/en/terms/) ([JP](https://hololivepro.com/terms/)), including the clip, music and fan-game add-ons (all regions) |
| NIJISANJI | ANYCOLOR Inc. | [ANYCOLOR二次創作ガイドライン](https://www.anycolor.co.jp/guidelines/) (worldwide) |
| Project Moon | Project Moon | [Fanwork Guidelines, X post with 4 images](https://x.com/ProjMoonStudio/status/1629085462236397573) (all) |
| Genshin Impact | HoYoverse | [Legal FAQ, zh-tw](https://www.hoyolab.com/article/143098) + [Merchandising Authorization](https://www.hoyolab.com/article/1372702) (Global) · [COGNOSPHERE JP guideline](https://www.hoyolab.com/article/1075362) (JP) |
| Honkai: Star Rail | HoYoverse | [Fan Creations Guide v1.0](https://www.hoyolab.com/article/17883171) (Global) · COGNOSPHERE JP guideline (JP) |
| Zenless Zone Zero | HoYoverse | [Fan Creations Guide v1.0](https://www.hoyolab.com/article/30075725) (Global) · COGNOSPHERE JP guideline (JP) |
| Uma Musume Pretty Derby | Cygames | [二次創作ガイドライン](https://umamusume.jp/derivativework_guidelines/) (all) |

Honest notes on coverage:

- **Blue Archive KR/Global.** I searched the official KR community notices for 창작 and checked the Global site; neither has a Blue Archive-specific fan-work page. The NEXON-wide guide is used instead, with a caveat in every report. A NEXON America version ([terms/1037](https://m.nexon.com/terms/1037)) also allows merch sales at permitted events. It is mentioned in the record but not applied.
- **Genshin video and audio rules** were only found in the Traditional Chinese, French and Indonesian versions of the official legal FAQ. The zh-tw text is quoted. The English summaries are this project's own.
- **The COGNOSPHERE JP guideline** says it covers games distributed by 株式会社COGNOSPHERE in Japan. It was posted under Honkai Impact 3rd. Whether Genshin, Star Rail or ZZZ also has its own Japanese page was not confirmed, so reports carry a caveat.
- **AI.** None of these guidelines mentions AI-generated visuals or AI training. The one exception is hololive, which refuses extracting talents' voices from its songs for speech generation. Every other AI rule is recorded as `unspecified`, and related clauses (such as bans on sampling official audio) are shown separately as context, not as AI rules.
- **Not added:** Arknights, NIKKE and others. I didn't source them well enough in this run, so they were left out rather than filled in from memory.

To update or add an IP, edit the YAML and then run `uv run python scripts/make_snapshots.py <ip>`. It re-fetches the pages, stores new hashes in `data/snapshots.json` (hashes only, never page text) and lists any quote that no longer appears.

## Examples

```text
search_character(query="イシュメール")
→ Ishmael · Project Moon · ishmael_(project_moon) · 7416 posts · names en/ja/ko from Danbooru

check_use_case(ip_or_character="원신", activities=["monetized_shorts","uses_official_voice"], region="GLOBAL")
→ monetized_shorts: conditional (partner programs only)
  uses_official_voice: prohibited — "limited to non-commercial use, but the same project includes monetized_shorts"

check_use_case(ip_or_character="genshin_impact", activities=["sells_merch"], region="GLOBAL", merch_units=600)
→ conditional — "600 units per item exceeds the no-authorisation limit (≤ 500): apply for authorisation first."

refresh_guideline(ip="blue_archive")
→ yostar_jp: unchanged, quotes 12/12 found; nexon_game_ip_guide: unchanged, quotes 15/15 found; needs_review: false
```

## Data sources and etiquette

- **Danbooru** public JSON API. No account is used. Sample posts are `rating:g` by default, and `rating:e` is only included when `allow_explicit=true`. The server returns post page links and the artist's original source, never image files.
- **SchaleDB** public JSON (`/data/{en,jp,kr}/students.min.json`) is used for profile metadata and page links. SchaleDB also hosts images and audio extracted from the game; this tool doesn't link them.
- **Fandom / wiki.gg** MediaWiki APIs provide page links and a lead excerpt of about 300 characters. That text is CC BY-SA, so attribute it if you reuse it.
- **hololive** official talent pages provide names and official channel links.
- Responses are cached on disk (one day for most data). Requests are rate-limited per host, at 0.5–1 s between requests, and sent with a generic User-Agent (`fanwork-mcp/0.1 (open-source MCP server; …)`).

### Out of scope, on purpose

- **Datamined and ripped asset archives** (Spine model rips, extracted voice files, client dumps) are not integrated. No guideline in this knowledge base permits redistributing them, and several of them prohibit copying or sampling official material. Use the official sources instead: official sites and fan kits, and the official YouTube and X accounts (listed in each record).
- **Pixiv is link-only.** Pixiv has no public third-party API, and the unofficial clients need a personal login refresh token taken from the official app. This project doesn't collect tokens, so it only builds tag-search URLs.

## Limitations

- **Not legal advice.** The tool matches your described activities against short excerpts as they read on 2026-12-16. Local law, platform rules and the rights holder's case-by-case decisions all still apply.
- The verdicts are only as good as the rule mapping. Some guideline wording is ambiguous, for example whether ad revenue counts as "non-profit" for non-gameplay fan videos. Where that happens, the record says so and uses `conditional` or `unspecified`; it doesn't pick a side.
- Korean names resolve well for Blue Archive (SchaleDB has KR names). For other IPs, a Korean name only resolves if Danbooru has it as an "other name". For example, 우사다 페코라 is not found, but 兎田ぺこら and Pekora are.
- Refresh hashes the text between anchors on each page. A site redesign can change the hash without any change to the rules. When that happens, check `quotes.missing`: if all quotes are still found, the rules are probably intact.
- Project Moon's guideline is images, so `refresh_guideline` can only detect whether the post's text or image list changed. It can't re-read the rules inside the images.
- Search is network-bound and polite, so a cold search can take a few seconds.

## Development

```bash
uv sync
uv run pytest                    # 10 rule tests + 1 stdio end-to-end smoke test (needs ffprobe + Chrome/Chromium)
uv run python scripts/make_snapshots.py   # re-verify every quote against the live pages
uv run python scripts/render_demo.py      # regenerate docs/demo-report.png via a real stdio call
```

## License and third-party notes

- Code: MIT, © 2026 Kwanghee Choi (see [LICENSE](LICENSE)).
- **Guideline excerpts** in `data/guidelines/` are short quotations from the rights holders' public pages, kept for citation. Copyright stays with COVER, ANYCOLOR, NEXON, Yostar, HoYoverse/COGNOSPHERE, Project Moon and Cygames. Full page texts are not redistributed; only SHA-256 hashes are stored.
- Character names and trademarks belong to their owners. This project is not affiliated with or endorsed by any of them.
- **Runtime dependencies fetched at install time:** the official MCP Python SDK (MIT), httpx (BSD-3), Beautiful Soup (MIT), PyYAML (MIT), platformdirs (MIT) and Playwright for Python (Apache-2.0). Playwright's Chromium download is under its own licence terms (BSD-style Chromium licence). No fonts, models, game assets or media from the IPs are included. The demo sheet uses whatever system fonts are installed (Bookman/Courier/Noto CJK families with fallbacks).
- Live data from Danbooru, SchaleDB and Fandom/wiki.gg is fetched on demand and is subject to those sites' terms. Wiki text is CC BY-SA.

---

## 한국어

**fanwork-mcp**는 2차 창작자를 위한 MCP 서버입니다. 캐릭터 이름(한/일/영)으로 SchaleDB, Danbooru, 위키, 홀로라이브 공식 페이지를 검색해 링크와 메타데이터를 모아 줍니다. 원본 이미지는 재호스팅하지 않습니다. 또 블루 아카이브(요스타 JP / 넥슨), 홀로라이브, 니지산지, 프로젝트 문, 원신·스타레일·젠레스 존 제로, 우마무스메의 **공식 2차 창작 가이드라인**에 비추어 수익화, 공식 에셋(영상·음성·BGM), AI 생성·음성 복제, 굿즈 판매, 커미션 같은 활동마다 `allowed / conditional / prohibited / unspecified` 판정을 내립니다. 판정에는 인용문과 URL, 필수 크레딧 문구, 180일 경과 경고, "법률 자문 아님" 고지가 함께 붙습니다.

- 모든 규칙은 2026-12-16에 공식 페이지를 직접 읽고 짧게 인용한 것입니다. 가이드라인에 없는 내용은 추측하지 않고 `unspecified`로 둡니다.
- 블루 아카이브 KR/글로벌은 전용 가이드라인을 찾지 못했습니다. 그래서 넥슨 공통 「Game IP Guide」를 적용하고, 리포트마다 그 사실을 명시합니다.
- `refresh_guideline`은 공식 페이지를 다시 받아 해시를 비교하고, 인용문이 아직 페이지에 있는지 확인합니다. LLM은 쓰지 않습니다.
- 데이터마이닝·립 에셋 아카이브(스파인, 추출 음성)는 라이선스 문제 때문에 다루지 않습니다. Pixiv는 공개 API가 없어 태그 검색 링크만 제공합니다.

설치: `claude mcp add fanwork -- uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp`

## 日本語

**fanwork-mcp** は二次創作をする人のための MCP サーバーです。キャラクター名（日・韓・英）から SchaleDB、Danbooru、各種 wiki、ホロライブ公式ページを横断検索し、リンクとメタデータを返します。画像の再ホストはしません。さらに、ブルーアーカイブ（Yostar JP／NEXON）、ホロライブ、にじさんじ、Project Moon、原神・スターレイル・ゼンレスゾーンゼロ、ウマ娘の**公式二次創作ガイドライン**に照らして、収益化、公式素材（映像・音声・BGM）、AI 生成・音声クローン、グッズ頒布、コミッションといった活動ごとに `allowed / conditional / prohibited / unspecified` を判定します。判定には引用と URL、クレジット表記、180日経過の警告、「法的助言ではありません」という注意書きが付きます。

- ルールはすべて 2026-12-16 に公式ページを読み、必要な箇所だけを引用したものです。ガイドラインに記載のない事項は推測せず `unspecified` とします。
- AI について明記しているのはホロライブ（楽曲からタレントの音声を抽出してセリフを生成することは不可）だけです。それ以外の AI 関連項目は `unspecified` です。
- `refresh_guideline` は公式ページを再取得してハッシュを比較し、引用文がまだ掲載されているかを確認します。LLM は使いません。
- データマイニング・リップ素材（Spine、抽出音声など）はライセンス上の理由で対象外です。Pixiv は公開 API がないため、タグ検索リンクのみを返します。

導入: `claude mcp add fanwork -- uvx --from git+https://github.com/4kwang17/fanwork-mcp fanwork-mcp`
