# Contributing

Thanks for helping. Accuracy matters more than anything else in this project. Each verdict it gives can be traced
to a sentence on an official page, so most contributions are about the knowledge base: a newer official document,
a verdict that reads a clause wrongly, or a new IP.

## Ground rules

- **Official sources only.** A rule must quote the rights holder's own page or notice: the official site, an
  official news post, or an official account or store announcement. Fan wikis and summary sites such as
  nijiguide.com are good leads, but the knowledge base does not cite them.
- **Quote verbatim, from visible text, and keep quotes short.** Copy the exact characters on the page. Don't
  translate inside `quotes`; put your English reading in `summary`. Text inside HTML comments or hidden elements
  doesn't count.
- **If a document doesn't address a use, record `unspecified`.** Don't infer permission from silence, and don't
  stretch a related clause into a rule. Show it under `related` instead.
- **Make judgement calls visible.** If a verdict needs interpretation (a publisher-wide document applied to one
  title, an ambiguous word, a translation gap), say so in `applicability_note` or `summary`, and mention it in the
  pull request.
- **No LLM calls, no paid APIs and no API keys** in the server. The MCP client's model is the brain; the server
  stays deterministic.
- **No third-party assets.** Don't commit game art, voice or music, fonts, Live2D/Spine models or page dumps.
  `data/snapshots.json` stores hashes and lengths, never page text.

## Updating or adding an IP

1. Edit or create `src/fanwork_mcp/data/guidelines/<ip>.yaml`; `touhou.yaml` is a complete recent example. Set
   `retrieved` to the day you read the pages. Each document lists its `regions` (`JP`, `KR`, `GLOBAL` or `ALL`) and
   its `scope` (`title`, `publisher-wide`, `agency` or `studio`), and gives a `scope_quotes` sentence whenever its
   region coverage needs one.
2. Verify every quote against the live pages:

   ```bash
   uv run python scripts/make_snapshots.py <ip>
   ```

   It must report `quotes n/n` for every source. Pages that need JavaScript use `fetch: browser`, which needs Chrome
   or Chromium.
3. Look at what changed: `uv run python scripts/render_grid.py` writes the grid to `renders/`, which is gitignored.
4. In the pull request, list every verdict that changed (IP, region, activity, before → after) and the quote that
   decides it.

## Code changes and tests

Keep the test suite lean:

- one test per rule;
- one regression test for every rule bug you fix, named after the bug and failing without the fix;
- no tests of labels or layout geometry.

The suite is offline. Tests that touch the resolver monkeypatch every HTTP call and fail on a real one.

```bash
uv sync
uv run pytest -q          # needs ffprobe (ffmpeg) and Chrome/Chromium for the stdio smoke test
```

Live checks run separately and are polite: a generic User-Agent, delays per host and an on-disk cache.

```bash
uv run python scripts/make_snapshots.py                     # every quote against the live pages
uv run python scripts/eval_resolve.py --only after          # name resolution on the pre-registered fixture
```

The fixture in `tests/fixtures/resolve_names.yaml` is pre-registered. Never edit an existing label after seeing
resolver output. To add names, put them in a new, dated block.

## Reporting a wrong verdict

Open a bug report with the exact tool call, the JSON you got, and the official sentence that disagrees, with its
URL. That's usually enough to fix it the same day.
