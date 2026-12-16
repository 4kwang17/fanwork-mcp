# Changelog

All notable changes to this project. Dates are AEDT.

## [Unreleased]: 0.2.0 (version set in pyproject.toml, not tagged), 2026-12-17

This round corrects the knowledge base, stops `check_use_case` from issuing verdicts under a guessed IP,
and adds `compare_ips`. Evidence, commands and numbers for each change are in [`docs/features/`](docs/features).

### Corrections to 0.1.0

Version 0.1.0 (made public 2026-12-16) reported these verdicts wrongly. Each fix has a regression test named after the bug.

- **Blue Archive KR/GLOBAL: AI and merch.** 0.1.0 read only NEXON's undated English page
  (m.nexon.com/terms/716). It reported `ai_voice_clone` and `ai_generated_visuals` as `unspecified` and `sells_merch`
  as `prohibited`. NEXON Korea's current Korean guide (2024-09-13) has ⑥2 on AI-made UGC (voice, portrait and
  publicity rights; consent where needed) and ⑤3 on goods sold at events NEXON officially hosts. These rows are now
  `conditional` and cite the Korean text. `ai_training` stays `unspecified`.
- **Project Moon: AI.** 0.1.0 missed the 2025-09-26 Steam notice, which names AI training and the use of voice actor
  performances for AI training as crossing the fanwork guidelines. `ai_training` and `ai_voice_clone` are now
  `prohibited`.
- **Genshin Impact, Honkai: Star Rail and ZZZ: no KR documents.** `region="KR"` returned zero documents and every row
  was `unspecified`, although the recorded scope sentences exclude only mainland China (and Japan for HSR and ZZZ).
  KR now uses those documents, and each one quotes its scope sentence.
- **Merch quantity limit turned `conditional` into `allowed`.** Within a published quantity limit, 0.1.0 reported
  `allowed`/low risk. The limit removes only the declaration step for light hobby goods sold online: figures still
  need authorisation and official art is still banned. The row now stays `conditional`, with a note.
- **hololive `ai_training` reported as `prohibited`.** One rule key served both AI training and voice cloning, so
  hololive's refusal of song-voice extraction for speech generation read as a ban on all AI training. The key is
  split: hololive `ai_voice_clone` is `prohibited`, and `ai_training` is `unspecified`, with the clause shown as
  related context.
- **Caveats leaked across regions.** A JP-only query showed the NEXON publisher-wide caveat. Caveats now come only
  from documents in the reported region groups.
- **Silent wrong-IP verdicts from character names.** 0.1.0 took the first search candidate. In a live probe of
  21 names, 12 got a verdict under a wrong or unasked IP, for example Rem → Blue Archive and Reimu → NIJISANJI.
  See "Changed" below.

### Added

- `compare_ips`: every IP × region group × activity verdict in one deterministic call. It uses the same engine as
  `check_use_case`, gives a document id, rule key and quote URL for each addressed cell, and can render a ledger PNG
  with `render=true`.
- Touhou Project, from both official guideline pages.
- New documents:
  - NEXON Korea's Korean Game IP guide (2024-09-13)
  - Project Moon's 2025-09-26 Steam notice
  - Honkai: Star Rail Fan Creations Guide v2.0, which supersedes v1.0
  - Uma Musume: the JP play-streaming guideline, the Cygames streaming guidelines, the global Fan-Created Content
    Guidelines and the official KR cafe notice
  - the English and Korean ANYCOLOR guideline pages
  - the hololive clip conditions
- `check_use_case` has a new `ip` parameter. Use it after a `needs_choice` answer.
- Korean and Japanese names that nothing else matches are looked up in Wikidata. The lookup is keyless and rate
  limited.
- New fetch kinds for `refresh_guideline`: `steam_news` (the keyless ISteamNews JSON) and `wait_for_text` for
  JS-rendered pages.
- `get_guideline` returns each document's `scope_quotes`.
- `FANWORK_TODAY=YYYY-MM-DD` pins the date on review sheets and in staleness checks, so renders are reproducible.
- New scripts:
  - `scripts/render_grid.py`, `scripts/render_social.py` and `render_demo.py --palette`
  - `scripts/eval_resolve.py`, with a fixture of 58 names pre-registered before the resolver was written, plus a
    block of 27 held-out names
- Repository: CI, CONTRIBUTING.md, issue templates, a social preview image and this changelog.

### Changed

- `check_use_case` issues a verdict for a character name only when the name clearly belongs to one covered IP.
  Otherwise it returns:
  - `needs_choice` when no franchise has at least 4× the Danbooru posts of the next one;
  - `not_covered` when the character's own work has no record.

  Both answers have `verdict: null`, no image, the evidence and a prefilled issue link, which opens the
  coverage-request issue form with the name and Danbooru tags in its first field. On the 58 pre-registered names,
  silent wrong-IP verdicts fell from 18/58 to 0/58. On the 27 held-out names they fell from 5/27 to 2/27 (Faust,
  Mika).
- Activity wording: `uses_official_voice` and `uses_official_music` mean official audio used as material. Game audio
  heard inside gameplay footage counts as `uses_game_footage`.
- Rule keys: `ai_training_voice_clone` is now two keys, `ai_training` and `ai_voice_clone`.
- Every guideline was re-read on 2026-12-17. `make_snapshots.py` finds all 265 quote checks (245 unique quotes over
  23 source URLs) on the live pages. The exception is Project Moon's 2023 guideline, which is published as images.

## [0.1.0] - 2026-12-16

First public version: 8 IPs, `check_use_case`, `refresh_guideline`, character search and the review-sheet renderer.
It is superseded by the Unreleased 0.2.0 changes; see "Corrections to 0.1.0" above.
