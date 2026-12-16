# 二次創作ルール早見表: `compare_ips`, fan-work rules at a glance

`compare_ips` returns every IP × region group × activity verdict from the knowledge base in one
deterministic call. Every cell that a recorded document addresses carries the deciding document
id, its rule key and the https URL of that rule's first verbatim quote. With `render=true` the
tool also draws the grid as one ledger page: the review sheet's ink stamps
(可 / 条件 / 不可 / なし) in ruled columns.

This branch adds the tool's module (`src/fanwork_mcp/compare.py`, with `grid()` and
`register(mcp)`), the grid renderer in `src/fanwork_mcp/render.py`, `scripts/render_grid.py`
and `tests/test_compare.py`. `scripts/render_demo.py` gains `--out` and passes environment
variables to the server explicitly. `server.py` is not touched: the integrator wires the tool in
with `compare.register(mcp)`.

**No grid image is committed, on purpose.** The knowledge base at `0f6b427` contains cells that
were verified wrong on 2026-12-17 (the NEXON KR AI clause, the Project Moon AI-training notice,
HoYoverse with no KR documents, the merch-threshold logic). The hero image should be rendered
only after the KB-accuracy package is merged (see [For the integrator](#for-the-integrator)).
Every render described below was written to a scratch folder or to `renders/`, which is
gitignored.

## Call

```text
compare_ips()                                                        # every IP, every activity, ALL regions
compare_ips(ips=["hololive", "にじさんじ"], activities=["stream_clips", "monetized_video"])
compare_ips(region="KR", with_quotes=true)                           # one row per IP, quote text in each cell
compare_ips(render=true)                                             # + the ledger PNG as MCP image content
```

| Parameter | Meaning |
|---|---|
| `ips` | IP ids or names in any language (`blue_archive`, `ホロライブ`, `원신`). Omitted: every IP in the KB. |
| `activities` | The same activity values as `check_use_case`. Omitted: every activity in `checker.ACTIVITY_RULES`. |
| `region` | `ALL` gives one row per region group with its own documents (Blue Archive `JP` and `KR / GLOBAL`). `KR`, `JP` or `GLOBAL` gives one row per IP. |
| `with_quotes` | Adds the quote text to every cell and the documents' applicability notes. |
| `render`, `output_dir` | Renders the PNG and HTML (needs Chrome or Chromium, like the review sheet). |

The output has one `groups[]` entry per IP and region group. Its `cells` map each activity to a
list in `cell_fields` order:

```text
["unspecified"]                                         no recorded document addresses it
["conditional", "<document id>", "<rule key>", "https://…"]
["conditional", "<document id>", "<rule key>", "https://…", "†※"]    with marks
```

The output also holds `counts`, `not_addressed` (per activity), `headline` facts counted from the
cells, `daggers` (each with its solo and stacked verdicts), a `documents` table (title,
publisher, scope, URL), the `legend`, the cell `semantics` and the disclaimer.

In-process, `compare.grid()` returns the same data with each cell as a dict.

## Cell semantics

- **A cell is `check_use_case(ip, [activity], region)` for that region group, computed alone.**
  The deciding document is the first one, in group order, whose verdict equals the row's
  verdict; the row's verdict is the worst over the documents that address the activity.
- **† (dagger)** sits exactly where the solo verdict differs from the verdict in one stacked
  call: every listed activity plus every commercial activity (`checker.COMMERCIAL_ACTIVITIES`).
  The stacked verdict is part of the cell. At `0f6b427` this gives 6 daggers, all turning to
  prohibited: Genshin Impact, Honkai: Star Rail and Zenless Zone Zero, GLOBAL × `uses_official_voice` and
  `uses_official_music` (the non-commercial-only flag).
- **※ (caveat)** sits on a cell when its deciding document has a scope other than `title`
  (publisher-, studio- or agency-wide) or carries an `applicability_note`. The cell gives the
  reasons.
- **`unspecified` / なし** is always worded "not addressed in the recorded documents as read on
  <date>", in the headline facts and on the page. `<date>` is the KB retrieval date (a range when
  IPs differ), not today's date.

Activities, rule keys, IPs, region groups and documents are read from `checker` and `kb` when the
call runs, and every count is computed from the cells. Neither `compare.py` nor `render.py` hard-codes a rule key or a
total, so the grid follows the KB-accuracy package's split of the shared AI rule key and its new
region groups (checked against that branch below). The command and its result:

```text
$ keys=$(uv run python -c "from fanwork_mcp import kb; print('|'.join(kb.RULE_KEYS+('ai_voice_clone','ai_training')))")
$ grep -nwE "$keys" src/fanwork_mcp/compare.py      -> (none)
$ grep -nwE "180|12|15|16" src/fanwork_mcp/compare.py  -> (none)
```

`render.py` has one table keyed by activity id: the short Japanese and English column heads
(`GRID_HEADS`). An activity not in that table falls back to its id. Five activity ids are spelled
like rule keys (`monetized_video`, `commissions`, `corporate_use`, and after the KB-accuracy
split `ai_voice_clone` and `ai_training`), but the table is never used to look up rules.

## Core baseline: before and after (the review sheet is unchanged)

All runs were on 2026-12-17 on this machine (Chrome 159.0.8154.107, mcp 2.3.0, playwright 1.66.0),
one at a time under the shared heavy-job lock.

| Check | `0f6b427` (stashed worktree) | This branch |
|---|---|---|
| `uv run pytest -q` | 11 passed in 1.94 s (wall 2.16 s, max RSS 236,128 KB) | 13 passed in 2.02 s (wall 2.25 s, max RSS 236,172 KB): the 11 plus 2 in `test_compare.py` |
| `/usr/bin/time -v uv run python scripts/render_demo.py`, the README hero call `check_use_case("Hoshino", [monetized_shorts, ai_voice_clone, uses_official_voice], render=true)` | wall 1.97 s, max RSS 239,288 KB, overall `prohibited` (JP `prohibited`, KR / GLOBAL `unspecified`) | wall 1.99 s, max RSS 240,936 KB, same verdicts (`--out` to scratch) |
| Demo PNG md5 (same day) | `363b8b128bd395953fc2f845c26fe6c3` | `363b8b128bd395953fc2f845c26fe6c3`, identical; the demo JSON is identical too (`cmp`) |

The same-day md5 equality shows that the review sheet is unchanged. The committed
`docs/demo-report.png` (`c01d41895b757576a1db7f2355d20ef0`, 1770×3060) is dated 2026-12-16, and
the sheet prints today's date, so a render on another day differs by design. `render.py` still
uses `dt.date.today()` for the sheet; the date pin (`FANWORK_TODAY`) is integrator glue after
the merge. The scripts already forward `FANWORK_TODAY`, `FANWORK_CACHE_DIR` and
`FANWORK_CHROME` to the server, but nothing on this branch reads `FANWORK_TODAY`.

A note on timings: the `0f6b427` `render_demo.py` does not forward `FANWORK_CACHE_DIR`, so its run
used the default (warm) cache. The branch run above also used the default cache. With a fresh
`FANWORK_CACHE_DIR`, which this branch now forwards, the same call took 7.58 s because the
character lookup fetched from the network. Its PNG md5 was the same.

`git diff main -- src/fanwork_mcp/kb.py` is empty: the interrupted draft's `kb.today()` hunk
was reverted, and `render.py` no longer imports it. The `render.py` diff against `main` only adds
lines, so `report_html` and `render_png` are byte-for-byte unchanged.

## The claim, criticised

**Claim (falsifiable):** a single deterministic `compare_ips` call returns every IP × region
group × activity cell computed by the same engine as `check_use_case` (100% cell equality).
Every non-`unspecified` cell carries a document id, a rule key and an https quote URL. Cells
that rest on non-title-scoped or caveated documents, and cells that change when the project is
monetised, are visibly marked.

**Baseline (critic, `0f6b427`, pinned 2026-12-16):** 12 groups × 15 activities = 180 cells in
0.058 s. Solo 16 allowed / 73 conditional / 23 prohibited / 68 unspecified; stacked 16/67/29/68;
6 flips. The archived render was 1660×1014, 580,561 B.

**Measured (2026-12-17):**

| Measure | `0f6b427` KB (this branch) | KB-accuracy KB (`alpha/kb-accuracy-touhou` @ `92109eb`, scratch copy) |
|---|---|---|
| Region groups × activities = cells | 12 × 15 = 180 | 15 × 15 = 225 |
| Cells equal to `check_use_case(ip, [activity])` (`test_every_grid_cell_is_check_use_case_alone`) | 180/180, passed in 0.06 s | 225/225, passed (both tests in 0.10 s) |
| Solo verdicts (allowed / conditional / prohibited / unspecified) | 16 / 73 / 23 / 68 | 17 / 93 / 25 / 90 |
| Stacked verdicts | 16 / 67 / 29 / 68 | 17 / 87 / 31 / 90 |
| † daggers (= solo ≠ stacked, asserted) | 6, all to prohibited | 6, all to prohibited |
| Addressed cells with document id + rule key + https URL | 112/112 (100%) | 135/135 (100%) |
| ※ caveats (asserted equal to the scope/note rule) | 99 of 112 addressed cells | 125 of 135 |
| … by reason (a cell can have two) | applicability note 78, publisher-wide 39, agency 21, studio 10 | applicability note 113, publisher-wide 37, agency 20, studio 12 |
| `grid()` compute, KB already loaded (median of 5) | 0.0015 s | 0.0027 s |
| First call incl. KB load | 0.048 s load + 0.0017 s | 0.071 s load + 0.0029 s |
| Same call twice gives byte-identical JSON | yes | yes |
| Default JSON (no quote text) | 22,972 chars | 30,019 chars |
| `with_quotes=true` JSON | 37,269 chars | 49,257 chars |

The commands were `uv run pytest -q tests/test_compare.py` and the scratch measurement scripts
(`measure.py`, `stacked.py`). These run `compare.grid()` and `compare.to_json()` in-process. For
the second column, `PYTHONPATH` pointed at a `git archive` of `92109eb` with this branch's
`compare.py` and `render.py` copied in.

**What the evidence does and does not show.**

- **Cell equality is internal consistency, not correctness.** It shows that the grid is the
  engine's own answer, and nothing about whether the KB is right. The `0f6b427` KB has known
  wrong cells, which is why nothing rendered from it is published.
- **The ※ rule, as specified, marks most addressed cells:** 88% at `0f6b427` and 93% on the
  KB-accuracy KB, mostly through applicability notes. The mark therefore discriminates weakly.
  The JSON gives each cell's reasons, so a caller can keep only `scope: publisher-wide`
  (39 cells at `0f6b427`). Narrowing the image's mark is a one-function change
  (`compare.caveat_reasons`), but it is a decision for the user, not made here.
- **The 25,000-character budget holds only on the `0f6b427` KB (22,972).** On the KB-accuracy KB,
  the default output is 30,019 characters even though it already omits quote text. Callers can
  narrow it with `ips`, `activities` or `region`. No token count was measured.
- **The † test compares against one stacked call.** With the current engine, the only
  cross-activity rule is the non-commercial-only flag, so every dagger means "becomes prohibited
  once monetised". If the engine gains other interactions, the dagger still marks exactly
  solo ≠ stacked, and the stacked verdict is given with it.
- **Quotes were not re-verified in this package.** The cells cite the same quotes that
  `refresh_guideline` re-finds on the live pages, but `refresh_guideline` was not run here.

## Prior art (no "first" claim)

These pages were fetched on 2026-12-17 with a generic User-Agent.

| Resource | What it is | Relation to `compare_ips` |
|---|---|---|
| [nijiguide.com](https://nijiguide.com/), 「にじガイド – 二次創作ガイドラインの早見表」 | A JP quick-reference table per work in 6 categories: 同人誌, 動画と配信, グッズ, 立体物, コスプレ and **生成AI**. Its own description: 「判定はすべて公式の案内にもとづき、最終確認日と変更履歴を各ページに残します」. It lists 原神, ゼンレスゾーンゼロ and 崩壊：スターレイル. Its ZZZ page has one reference link (hoyolab.com/article/30075725), paraphrased conditions with short quoted fragments, 最終確認日 2026-12-16, and 「『特記なし』『記述なし』は、自由にできるという意味ではありません」. | A cross-IP 早見表 with an AI column, last-checked dates and the "silence is not permission" rule all exist already. It is ahead on human readability, change history and categories this KB lacks (立体物, コスプレ). |
| [niji-guidelines.com](https://niji-guidelines.com/), 「二次創作ガイドライン.com」 | 「73 件掲載中」, 6 categories, 「8 つの権利タイプを比較」. Each IP card shows イラスト / 同人誌 / 動画 / グッズ / **AI** marks and a 最終確認 date. | A cross-IP comparison with an AI column, covering far more IPs (73 vs 8 here). |
| [game-guideline-db.com](https://game-guideline-db.com/), 「ゲーム配信規約データベース」 | Game streaming rules: 配信許可, 収益化 and ネタバレ制限 at a glance, with links to the primary sources. | Covers streaming and monetisation across many games, with source links. |
| [You Can Play](https://www.create.ac.uk/blog/2022/01/28/new-digital-resource-you-can-play/) (CREATe, Amy Thomas, 2022-01-28) | A catalogue of video-game UGC policies with a radar graph of permissions per game, filters (e.g. games that allow monetised videos) and search. | A Western-games comparison tool. |
| [Thomas 2023](https://policyreview.info/articles/analysis/merit-and-monetisation-video-game-user-generated-content-policies), "Merit and monetisation", *Internet Policy Review* 12(1), published 2023-03-03 | A study of the UGC policies of 30 game titles (61 documents), coded into eight activity types. | A systematic comparison of permissions across titles. |
| [CEDEC 2024 talk](https://www.gamespark.jp/article/2024/08/28/144569.html) (Game*Spark, 2024-08-28) | An analysis of 590 game streaming guidelines. | A large-scale aggregate analysis. |

**What `compare_ips` adds, as far as checked (narrow):**

1. **A verbatim official quote and its URL per cell.** Every addressed cell names the document
   and rule, plus the https URL of the quote; `with_quotes=true` adds the quote text. The JP
   pages above give one source link per IP page with paraphrased verdicts.
2. **A JP vs KR/GLOBAL split by region group.** Each region group gets its own documents, e.g.
   Blue Archive JP (Yostar) and KR / GLOBAL (NEXON).
3. **Agent-callable JSON from the same deterministic engine as `check_use_case`**, over MCP.
   No JSON API was seen on the pages fetched (the nijiguide top and ZZZ pages and the
   niji-guidelines.com top page). That is not proof that none exists.
4. **Live re-verification.** The cited quotes are the ones `refresh_guideline` re-finds on the
   live page (an existing feature of this repo, not re-run in this package).

Not claimed: being the first cross-IP table, broader coverage, or a better human reading
experience. On those, the JP sites above are ahead.

## Legibility (measured, not tested)

All renders went to scratch. The measurements come from `scripts/render_grid.py`: it opens the
HTML that the server rendered and reads the stamps' SVG geometry (ring diameter + stroke) and
the sheet size. Displayed sizes assume the PNG is shown 830 px wide (the README column).

| KB | Groups | PNG (palette, ffmpeg `palettegen`/`paletteuse`, no dither) | PNG as the tool returns it | Displayed height at 830 px | Smallest stamp at 830 px | Legend strip fits | Headline numbers = JSON |
|---|---|---|---|---|---|---|---|
| `0f6b427` via a real MCP stdio call (`render_grid.py`) | 12 | 1660×1014, 586,095 B | 1,599,349 B | 507 px (≤ 700) | 32.98 px (≥ 28) | yes | yes, 0 mismatches |
| KB-accuracy (in-process) | 15 | 1660×1158, 662,793 B | 1,806,006 B | 579 px | 31.04 px | yes | yes |
| Synthetic: the `0f6b427` grid + 6 copied groups with long names and a 3-region IP | 18 | 1660×1350, 763,528 B | 2,082,274 B | 675 px | 31.04 px | yes | yes |

- The stdio call through `render_grid.py` took 0.85 s, including Chrome, and the whole script
  took 2.69 s wall (max RSS 224,148 KB). `ffprobe` reads the result as `png,1660,1014`.
- At 12 groups the row pitch is 34 px, with 34 px stamps (fewer groups get up to 38 px). With 13
  or more groups the pitch is 32 px and stamps shrink to the pitch, so stamps in adjacent rows
  never overlap, and the page grows taller instead.
- The first 18-group render showed a 3-line name (two wrapped lines plus the Japanese name)
  touching the rules at a 32 px pitch. Long single-row names now drop the Japanese line below a
  34 px pitch; a 100% crop of the re-render shows the two-line name clear of the rules.
- One 100% crop of each corner of the 12-group PNG was viewed (the legend and sideways strip,
  and the bottom-right stamps with † and ※ and the tally row). Glyphs, marks and tallies were
  legible. No further legibility claim is made.
- The tool's own PNG is over 1 MB: the ink filter's speckle compresses poorly. Only
  `render_grid.py` palette-reduces it, which roughly divides the size by 2.7. The review sheet
  PNG is larger still (2,422,197 B).

## Tests

- `test_every_grid_cell_is_check_use_case_alone` is the one rule test. It checks that every
  cell equals `check_use_case(ip, [activity])` for its region group, with the same document,
  rule and URL. It also checks that the URL is https, that the dagger is set exactly where solo
  ≠ stacked (with the stacked verdict), and that the caveat count equals the cells whose
  deciding document has scope ≠ `title` or an applicability note. On the page, it checks that
  the legend numbers, the †/※ counts and the tally row equal the JSON. It checks that the
  wording of silence is "not addressed in the recorded documents as read on <date>", and that
  the compact rows and the dagger list match the cells.
- `test_headline_names_no_activity_when_every_cell_is_addressed` is the regression test for a
  bug found in the interrupted draft (never committed).
  `compare_ips(activities=["non_commercial_fanart"])` headlined "non_commercial_fanart: not
  addressed in 0/12 region groups of the recorded documents …". The draft was reproduced from a
  backup before the fix.

## Dependencies

`kb.py`, `render.py` and `compare.py` import with only the stdlib and PyYAML at module level.
To check this, an import hook that blocks `mcp`, `httpx`, `playwright`, `pydantic`, `anyio`,
`bs4` and `platformdirs` was installed, and the three modules were imported and
`grid_html(grid())` was built. Playwright is imported only inside `render_grid_png`, and the MCP
SDK only inside `register()`.

## Known limitations

- The ※ mark covers most addressed cells under the specified rule (see above).
- Default JSON exceeds 25,000 characters once the KB-accuracy package is merged (30,019).
- The renderer uses fonts installed on the system (Noto CJK and URW Bookman/Nimbus families,
  with fallbacks). On a machine with other fonts the layout shifts. `render_grid.py` reports
  whether the legend strip still fits; the tool itself does not check.
- Not legal advice. The grid has the same KB coverage limits as `check_use_case`: 8 IPs at
  `0f6b427`, and documents the KB never recorded show as なし (not addressed).

## For the integrator

1. Merge the KB-accuracy package first, then this branch.
2. In `server.py`, after the existing tools, add `from . import compare` and
   `compare.register(mcp)`. Add `compare_ips` to `EXPECTED_TOOLS` in
   `tests/test_smoke_stdio.py`.
3. Optionally add the date pin (`kb.today()` reading `FANWORK_TODAY`, used by `IP.staleness`
   and `render.report_html`). Both scripts already forward the variable.
4. Render the hero from the merged KB:
   `uv run python scripts/render_grid.py --out docs/`. This writes
   `docs/rules-at-a-glance.png` (palette) and `.json`, and fails if any number on the page
   differs from the JSON or if the legend strip overflows. Review the image before it goes
   into the README.
5. Decide whether ※ should stay as specified or be narrowed to publisher-wide documents.

## After the merge (integration, 2026-12-17)

- `server.py` calls `compare.register(mcp)`, and `tests/test_smoke_stdio.py` expects `compare_ips`.
  `scripts/render_grid.py` now starts the stock server and no longer needs the fallback.
- `kb.today()` reads `FANWORK_TODAY` and is used by `IP.staleness` and `render.report_html`. To show the date pin
  is all that changed, the 0f6b427 data were rendered with this renderer and `FANWORK_TODAY=2026-12-16`. The result
  reproduced the committed 0.1.0 sheet byte for byte: md5 `c01d41895b757576a1db7f2355d20ef0`.
- The hero was rendered from the merged knowledge base with
  `FANWORK_TODAY=2026-12-17 uv run python scripts/render_grid.py --out docs/`:
  - 15 groups and 225 cells: 17 allowed, 93 conditional, 25 prohibited, 90 not addressed;
  - 6 daggers and 125 caveat marks;
  - 0 headline mismatches;
  - `docs/rules-at-a-glance.png` is 1660×1158 and 663,414 B, shown 579 px tall at 830 px, with the smallest stamp
    31.04 px;
  - the PNG the tool returns is 1,808,202 B, and the default JSON is 30,019 characters;
  - the stdio call took 0.94 s.
- The ※ rule is unchanged. Narrowing it is a decision for the user (see "Known limitations").
