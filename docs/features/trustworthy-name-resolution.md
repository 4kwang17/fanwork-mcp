# Name resolution you can trust

`check_use_case` accepts a character name instead of an IP id ("Hoshino", "小鳥遊ホシノ", "호시노").
Up to 0f6b427 it took the first search candidate and issued a verdict under that candidate's IP, with no
ambiguity check. This change makes it issue a verdict only when the name clearly belongs to one covered IP.
Otherwise it gives one of two answers, and neither contains a verdict:

- **`needs_choice`**: exact-name matches come from two or more franchises, and none has at least
  R = 4 times the Danbooru posts of the next franchise. The answer lists each franchise with its post count
  and gives a ready `next_call` with `ip=` for each covered choice.
- **`not_covered`**: the character's own franchise (its Danbooru copyright) has no record in the knowledge
  base. The answer names the work, lists the covered IP ids and adds a prefilled GitHub issue link. No verdict
  means no permission.

Both answers carry `verdict: null`, no image even when `render=true`, the not-legal-advice disclaimer, and
the evidence (post counts and copyrights). After a `needs_choice` answer, the caller passes the user's
pick as the new `ip` parameter.

```text
check_use_case("Yuuka", ["sells_merch"])                      -> needs_choice: touhou 20,647 posts | blue_archive 19,790
check_use_case("Yuuka", ["sells_merch"], ip="blue_archive")   -> verdict for Hayase Yuuka (Blue Archive)
check_use_case("Hatsune Miku", ["sells_merch"])               -> not_covered: vocaloid (also listed as a Blue Archive collab guest)
check_use_case("Hoshino", [...])                              -> verdict for Blue Archive (16,266 vs 2,431 posts: 6.7x >= 4)
```

A separate commit (25fa995) clarifies tool descriptions. `uses_official_voice` and `uses_official_music`
now mean official audio used as material in the work. Game audio heard only inside gameplay footage falls
under `uses_game_footage`. The region help spells out that US, EU, TW and every other region map to
`GLOBAL`, and `transformative` should stay null unless the user described how official material is used.
No verdict logic changed.

## How a name is resolved

The full rules are in `src/fanwork_mcp/search.py`, and `tests/test_resolve.py` has one offline test per
mechanism:

| | Rule | Example it fixes (0f6b427 behaviour) |
|---|---|---|
| M1 | A collaboration guest keeps its own franchise. SchaleDB DevName CH99xx entries are never Blue Archive candidates. A Danbooru character whose own copyrights pair a covered game with an unrelated franchise is a guest of that game. | Hatsune Miku → Blue Archive verdict |
| M2 | Only exact names count: a full name, a name part, an alias or a Danbooru "other name". There is no substring fallback. | Rem → Blue Archive, via the "rem" inside "shiguremayoi" |
| M3 | A character's franchise is the copyright tags on at least 50% of its posts. A crossover tag never counts. | Frieren → Blue Archive: the old code took the first covered copyright among related tags. Blue Archive is on 0.42% of `frieren` posts |
| M4 | A match resolves only with at least R = 4 times the posts of the best match from another franchise. Otherwise the answer is `needs_choice`. | Yuuka → Blue Archive (Touhou's Yuuka has more posts). Reimu → NIJISANJI (via Reimu Endou, whose wiki links `nijisanji_en` first) |
| M5 | The copyright named is a copyright-category tag: the work itself, not its umbrella series. | Danbooru wiki bodies often open with other tags: Misaka Mikoto's with `[[electricity]]`, Usada Pekora's with `[[rabbit girl]]` |
| KO | A Korean or Japanese name that nothing above matches goes to Wikidata. A hit is kept only if it links to a covered IP. | 우사다 페코라: no candidate |

R was fixed at 4 in commit 1d704bb, together with the fixture and before any resolver code. It was not
tuned afterwards.

## Claim, baseline, result

**Falsifiable claim.** On the pre-registered 58-name fixture (`tests/fixtures/resolve_names.yaml`, commit
1d704bb), `check_use_case` issues **0 verdicts under an IP other than the labelled one**.

**Result: holds on the 58 names (0/58 at R = 4). It does not fully hold on 27 held-out names labelled
afterwards: 2 of 27 got a verdict although they were labelled ambiguous.** See "Held-out names" below.

### Order of commits (pre-registration)

```text
$ git log --format='%h %ci %s' main..alpha/trustworthy-name-resolution   (oldest last)
ab6bc36 2026-12-17 03:53 Never cache a MediaWiki API error body; retry "too busy" once
6a3bf38 2026-12-17 03:53 Keep sub-works of one series as one franchise in the dominance check
59b9f66 2026-12-17 03:46 Name the work, not its umbrella series, in not_covered answers
6526d7b 2026-12-17 03:35 Add a 27-name held-out block and request counting to the resolver eval
25fa995 2026-12-17 03:33 Clarify tool text: official audio as material vs game audio in footage, regions, transformative
91b079b 2026-12-17 03:33 Resolve character names conservatively: needs_choice and not_covered, never a guessed IP
6bbc07c 2026-12-17 03:33 Add a keyless Wikidata lookup for Korean and Japanese names, and polite retry
1d704bb 2026-12-17 00:44 Pre-register name-resolution fixture, eval script and dominance ratio R=4
```

The 58 labels are unchanged since 1d704bb: `git diff 1d704bb HEAD -- tests/fixtures/resolve_names.yaml`
only adds lines (the dated held-out block). Expected IPs are computed from whatever knowledge base is present
(`scripts/eval_resolve.py::_expected`). Two consequences follow. When package 1 adds Touhou, Reimu and
Marisa will expect a Touhou verdict, and both Yuuka choices will be covered IPs. The eval must then be re-run
after the merge.

### Core baseline (record first, re-check after)

Everything below was run on 2026-12-17 (AEDT). The base is a detached `git worktree` of 0f6b427 with its own
`uv sync --frozen` environment.

| Check | 0f6b427 | this branch (ab6bc36) |
|---|---|---|
| `pytest -q` (whole suite, including the stdio smoke test with a PNG render) | 11 passed in 2.46 s (wall 2.87 s) | 21 passed in 1.99 s (wall 2.19 s) |
| `scripts/render_demo.py` (the README hero call, "Hoshino") PNG md5 | `363b8b128bd395953fc2f845c26fe6c3` | `363b8b128bd395953fc2f845c26fe6c3` (`cmp`: byte-identical) |
| render_demo wall time, warm cache, run back to back | 2.10 s | 2.06 s |

The PNG committed in `docs/` has a different md5 (`c01d4189…`) because the review sheet stamps the render
date. The two same-day renders are identical. The only difference in the hero's JSON report is the new
`name_resolution` block. After each render, `git checkout -- docs/` restored the committed demo files.

### Results on the 58 pre-registered names

Command, live sources, fresh HTTP cache per code version:

```sh
git worktree add --detach ../base-0f6b427 0f6b427 && (cd ../base-0f6b427 && uv sync --frozen)
uv run python scripts/eval_resolve.py --only before --base-src ../base-0f6b427/src --workdir W --json W/before.json
uv run python scripts/eval_resolve.py --only after --ratios 2,8 --prior W/before.json --workdir W --json W/all.json
```

Each name goes in-process as `check_use_case(name, ["sells_merch"])`, which is the critic's probe call.
The before run started at 03:32 and the final after run at 03:53.

| Metric (58 names) | before 0f6b427 | after, R = 4 | after, R = 2 | after, R = 8 |
|---|---|---|---|---|
| **Silent wrong-IP verdicts** | **18/58** | **0/58** | 1/58 (Asuna) | 0/58 |
| … among the critic's 21 probe names | 12/21 | 0/21 | 1/21 | 0/21 |
| Correct IP on covered labels | 25/34 | 32/34 | 32/34 | 31/34 (Hoshino → needs_choice) |
| Honest non-answer where labelled (needs_choice / not_covered) | 0/24 | 22/24 | 21/24 | 23/24 |
| Outcome exactly as labelled | 25/58 | 54/58 | 53/58 | 54/58 |
| Korean subset (17 names), outcome as labelled | 6/17 | 14/17 | 14/17 | 14/17 |
| Bare ToolError (no answer) | 15/58 | 3/58 | 3/58 | 3/58 |

At 0f6b427 the 21 probe names split into 12 wrong-IP verdicts, 5 ToolErrors and 4 correct answers. That
reproduces the critic's live probe from the same day exactly.

The four "after, R = 4" outcomes that differ from the label:

- **Anya** (labelled ambiguous) → `not_covered` spy_x_family, because 6,918 vs 1,362 posts is 5.1x. The answer
  still lists hololive's Anya Melfissa under `other_matches`, with a `next_call`.
- **렘** (Rem, uncovered) → ToolError. Wikidata finds Rem, but she links to Re:Zero, which is not covered. Only
  entities linked to covered IPs are kept.
- **후리나** (a misspelling of 푸리나) → ToolError. Neither Danbooru nor Wikidata has the name.
- **골드쉽** → ToolError. Wikidata's only hit is the real racehorse Gold Ship (P31 = horse), which has no link
  to Umamusume. Declining is the safe answer here.

Of the baseline's Korean misses, 우사다 페코라 and 페코라 now resolve to hololive through Wikidata. 후리나 still
does not.

**The ratio R.** R = 2 lets Asuna through as a Blue Archive verdict (19,531 vs 6,159 posts, 3.2x).
R = 8 turns Hoshino into `needs_choice` (16,266 vs 2,431, 6.7x). The pre-registered R = 4 is the only one
of the three with zero wrong verdicts and Hoshino resolved, but that comes from 58 names, not a tuning study.

### Held-out names (27, labelled after the resolver was written)

The resolver was written after 1d704bb and may have been checked against those 58 names. So before any run
of the branch resolver on new names, a dated block `heldout_2026_12_17` with 27 new names was committed in
6526d7b (03:35). They were labelled with the same criterion: covered names in EN/JA/KO, uncovered names,
Honkai Impact 3rd characters next to the covered Honkai: Star Rail, and 5 names labelled ambiguous.

```sh
uv run python scripts/eval_resolve.py --block heldout_2026_12_17 --base-src ../base-0f6b427/src --ratios 2,8 --workdir W2 --json W2/all.json
```

| Metric (27 names) | before 0f6b427 | first after run (6526d7b code), R = 4 | final (ab6bc36), R = 4 | final, R = 2 | final, R = 8 |
|---|---|---|---|---|---|
| **Silent wrong-IP verdicts** | 5/27 | **2/27** | **2/27** | 3/27 | 1/27 |
| Correct IP on covered labels | 13/16 | 15/16 | 15/16 | 15/16 | 15/16 |
| Honest non-answer where labelled | 0/11 | 7/11 | 7/11 | 6/11 | 9/11 |
| Outcome exactly as labelled | 13/27 | 18/27 | 21/27 | 21/27 | 23/27 |
| Korean subset (6 names) | 3/6 | 4/6 | 4/6 | 4/6 | 4/6 |
| Bare ToolError | 9/27 | 2/27 | 2/27 | 2/27 | 2/27 |

Both held-out verdicts that contradict their labels went to names labelled ambiguous. The dominance
rule resolved them:

- **Faust** → Project Moon verdict. Limbus Company's Faust has 5,239 posts and Guilty Gear's Faust has 273, a
  ratio of 19x, so this happens at every R tested.
- **Mika** → Blue Archive verdict. Mika has 17,262 posts against 4,193 for Cinderella Girls' Jougasaki Mika,
  4.1x, just over R = 4. At R = 8 it becomes `needs_choice`.

Neither verdict is a crossover, a collab guest or a substring accident. Each falls under the IP of the most
posted character with that exact name. Still, both are verdicts the pre-registered label did not allow, so
the claim's wording ("0 verdicts under an IP other than the labelled one") is **not met on the held-out
block**. By design, R = 4 resolves any name whose second franchise has under a quarter of the top match's
posts, whatever the label says.

The rise from 18/27 to 21/27 "as labelled" came from fixes made **after** seeing the held-out output (see
the next section), so those three names are no longer held out. They are Elysia, Kiana Kaslana and Himeko,
which now name honkai_impact_3rd instead of its umbrella honkai_(series). The wrong-IP count did not change.

The held-out run also explains why "Mari" offers Blue Archive (12,250 posts) and OMORI (5,417) but not
Evangelion's Mari. `makinami_mari_illustrious` has 2,859 posts, which is below 12,250 / 4, so by design it is
not a rival. `needs_choice` lists only franchises within the R band.

### Bugs the eval found, each fixed with a regression test

1. **Umbrella copyright shown instead of the work.** Elysia, Kiana and Bronya were reported as
   `not_covered: honkai_(series)`, and the issue link was titled "Coverage request: honkai_(series)". The
   answer now names the first own copyright that no other own copyright implies (Danbooru implications).
   Test: `test_umbrella_copyright_is_not_shown_instead_of_the_work` (59b9f66).
2. **Regression of fix 1.** Once the work was named, Saber (fate/stay_night) and Saber Alter (fate/grand_order)
   counted as two franchises, so "Saber" became `needs_choice` in the 58-name eval. The dominance check now
   keys on the series again, as it did before fix 1. Test: `test_sub_works_of_one_series_are_not_rival_franchises`
   (6a3bf38).
3. **Wikidata "too busy" cached as "no match" for 7 days.** Wikidata answered the 마키마 search with HTTP 200
   and `{"error": {"code": "cirrussearch-too-busy-error"}}`. The fetcher cached that body, and the lookup read
   it as zero results. 라이덴 쇼군's miss in the first 58-name run fits the same pattern, but its cache entry
   was deleted before it was inspected, so that link is unconfirmed. Now an `api.php` error body is never cached,
   and the error codes too-busy, maxlag and ratelimited are retried once after the per-host interval. Test:
   `test_wikidata_busy_error_is_not_cached_as_no_match` (ab6bc36). The final runs saw no busy answers.

Each test fails on the commit before its fix (checked with `git stash`) and passes after it. Each commit
from 91b079b to ab6bc36 passes `tests/test_resolve.py` and `tests/test_rules.py` on its own: 17, 17, 17, 18,
19 and 20 passed. This was checked by checking out every commit in the scratch worktree.

### Requests sent and latency

The eval counts every real HTTP request, meaning every cache miss, per host. The client sends a generic
User-Agent with no keys. Danbooru gets ≥ 0.6 s between requests. Wikidata gets 6 s, which keeps it at 10
requests per minute: [Wikimedia's 2026 limit](https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits)
for clients that are not identified. A compliant User-Agent would need contact details, which this one
leaves out on purpose. There is no new dependency.

| 58 names, final run | before 0f6b427 | after (R = 4) |
|---|---|---|
| Danbooru requests, cold pass | 197 | 216 |
| Wikidata requests, cold pass | 0 | 22 (9 names; 6 resolved through it) |
| SchaleDB + hololive index prefetch | 4 | 4 |
| Requests in the warm pass (same names again) | 0 | 0 |
| Median / max latency per name, cold | 1.99 s / 5.66 s | 2.92 s / 19.4 s |
| Median / max latency per name, warm | 0.018 s / 0.068 s | 0.018 s / 0.064 s |

On the held-out block the final run made 104 Danbooru and 9 Wikidata requests, against 90 and 0 before.
The R = 2 and R = 8 re-runs reuse the after run's cache, so their requests and latencies are not cold.
Across all eval runs that day, the branch code sent 924 Danbooru, 80 Wikidata and 20 SchaleDB/hololive
requests (five runs: the 58 names three times, the held-out block twice), and 0f6b427 sent 287 to Danbooru
and 8 to SchaleDB/hololive. Korean names that need Wikidata are slow when cold, 14 to 19 s,
because of the 6 s spacing between Wikidata requests.

There is also a check on the 20-result cap of the Danbooru tag search. Across the 48 searches in the final
runs, no full page ended with a tag that had more than a quarter of the top match's posts, so no rival
could have been cut off. That is a
bound on these names, not a guarantee.

## Example answers

`check_use_case("Yuuka", ["sells_merch"], render=True)` (trimmed; content = one text block, no image):

```json
{
 "result": "needs_choice",
 "verdict": null,
 "query": "Yuuka",
 "message": "'Yuuka' matches characters from 2 franchises and none is dominant (a match needs 4x the Danbooru posts of the next franchise). No verdict was issued. Ask the user which character they mean, then call check_use_case again with ip=<id> (choices marked 'not covered' have no guideline record).",
 "choices": [
  {"name": "Kazami Yuuka", "danbooru_tag": "kazami_yuuka", "copyright": "touhou", "ip": "not covered", "post_count": 20647, "next_call": null},
  {"name": "Hayase Yuuka", "danbooru_tag": "yuuka_(blue_archive)", "copyright": "blue_archive", "ip": "blue_archive", "post_count": 19790,
   "next_call": {"ip_or_character": "Yuuka", "ip": "blue_archive"}}
 ],
 "evidence": {"rule": "Exact-name matches ranked by Danbooru posts; a match resolves only with at least 4x the posts of the best match from another franchise.",
              "top": {"danbooru_tag": "kazami_yuuka", "posts": 20647, "copyright": "touhou"},
              "best_other_franchise": {"danbooru_tag": "yuuka_(blue_archive)", "posts": 19790, "copyright": "blue_archive"}},
 "rendered": null,
 "render_note": "Nothing was rendered because no verdict was issued.",
 "disclaimer": "Not legal advice. …"
}
```

`check_use_case("Hatsune Miku", ["sells_merch"])` (trimmed):

```json
{
 "result": "not_covered",
 "verdict": null,
 "character": {"name": "Hatsune Miku", "danbooru_tag": "hatsune_miku", "danbooru_post_count": 151391},
 "copyright": "vocaloid",
 "message": "'Hatsune Miku' resolves to Hatsune Miku from the Danbooru copyright 'vocaloid', which has no record in the fan-work guideline knowledge base. No verdict was issued: this is not permission. …",
 "covered_ips": ["blue_archive", "genshin_impact", "hololive", "honkai_star_rail", "nijisanji", "project_moon", "umamusume", "zenless_zone_zero"],
 "issue_url": "https://github.com/4kwang17/fanwork-mcp/issues/new?template=feature_request.yml&title=Coverage%20request%3A%20vocaloid&what=Character%20name%20typed%3A%20Hatsune%20Miku%0ADanbooru%20copyright%3A%20vocaloid%0A…",
 "collab_appearances": [{"source": "SchaleDB", "host_ip": "blue_archive", "note": "Listed as a Blue Archive collaboration guest (SchaleDB DevName CH99xx)."}],
 "disclaimer": "Not legal advice. …"
}
```

The issue link only opens GitHub's coverage-request issue form; nothing is sent. Its prefilled "What and why"
field holds exactly three things: the name as typed, the Danbooru copyright and the Danbooru character tag. The
URL is 322 characters long. (Until the launch review on 2026-12-17 the link prefilled `body`, which GitHub ignores
for issue forms; it now uses `template=feature_request.yml` and the form's field id `what`.)

## Prior art and what is (not) new

Mapping characters to franchises is not new. Danbooru copyright tags and Wikidata (P1441 "present in work",
P4584 "first appearance") are the data this resolver reads. MCP servers that do such lookups include
[yuna0x0/anilist-mcp](https://github.com/yuna0x0/anilist-mcp) (90★, updated 2026-11-16) and
[echo-xianyu/Booru-Pictag-Get-MCP](https://github.com/echo-xianyu/Booru-Pictag-Get-MCP) (23★, updated
2026-12-07), both checked with `gh search repos` on 2026-12-17. Declining to answer when two candidates are
close is a common pattern (abstention or NIL prediction in entity linking), so the mechanism is not
claimed as new either. **This package claims correctness, not novelty.** The
guideline checker no longer attaches a cited verdict to a guessed rights holder. That property is measured
above, and it is only as good as Danbooru's post counts and tags and Wikidata's links.

## Limits of the evidence

- **Small fixtures, labelled by one person.** The labels say what "a fan most plausibly means", which is a
  judgement. Two held-out labels (Faust, Mika) disagree with what the post counts suggest.
- **The resolver may have been tuned on the 58 names.** 0/58 is the optimistic figure. The 27
  held-out names, at 2/27 wrong-IP verdicts in the first run, are the fairer estimate. Three fixes came
  after seeing them, so they are no longer fully held out either.
- **Live data drifts.** Post counts change daily, and Wikidata search results can change between runs: in
  the first 58-name run, 라이덴 쇼군 had no usable search answer. Re-run the eval rather than trusting these
  numbers later.
- **Popularity is a proxy for intent.** R = 4 picks the most-posted character, so it treats a fan of a less
  drawn character as the outlier. Such a user must pass `ip=` or a fuller name. A `not_covered` or
  verdict answer does not list same-name characters with fewer than top / 4 posts, unless SchaleDB or the
  hololive list already gave their IP (then they appear in `other_matches`, as Anya Melfissa does).
- **Korean coverage depends on Danbooru other-names and Wikidata ko labels.** Misspellings (후리나) and names
  missing from both sources (홍루, and 골드쉽 as the Umamusume character) still give a ToolError. Uncovered Korean names (렘, 마키마) also
  give a ToolError instead of `not_covered`, because Wikidata hits are kept only when they link to a covered
  IP.
- **No MCP client was run.** Every number here comes from in-process calls and the stdio smoke test. Whether
  a client model relays `needs_choice` to the user instead of picking an IP itself is untested (n = 0).

## Reproduce

```sh
uv run pytest -q tests/test_resolve.py          # offline, 10 tests, about 0.5 s
uv run python scripts/eval_resolve.py --help    # live eval; pass --workdir to keep caches out of /tmp
```

## Post-merge re-run (integration, 2026-12-17)

After all three packages were merged, the eval was re-run on the merged knowledge base. Touhou is now covered,
so the fixture's expected IPs changed for Reimu, Marisa and the Touhou Yuuka. Both runs used a fresh cache and live
sources, and the "before" column is joined from the earlier run with `--prior`.

```bash
uv run python scripts/eval_resolve.py --only after --prior <earlier before.json> --workdir W --json merged-all58.json
uv run python scripts/eval_resolve.py --block heldout_2026_12_17 --only after --prior <earlier heldout before.json> --workdir W2
```

| | 0f6b427 | merged |
|---|---|---|
| Silent wrong-IP verdicts, 58 names | 18/58 | 0/58 |
| … on the 21 probe names | 12/21 | 0/21 |
| Correct IP on covered labels | 25/34 | 34/36 (Reimu and Marisa now resolve to `touhou`) |
| Honest non-answer where labelled | 0/24 | 20/22 |
| Korean names, outcome as labelled | 6/17 | 14/17 |
| ToolErrors | 15/58 | 3/58 (렘, 후리나, 골드쉽) |
| Held-out: silent wrong-IP verdicts | 5/27 | 2/27 (Faust, Mika) |

Requests in the merged 58-name run were 216 Danbooru and 22 Wikidata (cold), plus 4 index fetches. Cold latency
had a median of 2.90 s and a maximum of 19.39 s.

`tests/test_resolve.py::test_m4_near_tie_needs_choice_and_dominant_match_resolves` asserted `"not covered"` for
the Touhou Yuuka. It now reads the expected IP from the KB that is present, which is `touhou` after the merge. The
post counts it checks are unchanged.
