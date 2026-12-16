"""Headless browser launch shared by refresh (JS-rendered guideline pages) and render (PNG reports).

Order: $FANWORK_CHROME (path to a Chrome/Chromium binary) -> installed Google Chrome
(Playwright channel "chrome") -> Playwright's own Chromium (`playwright install chromium`).
"""

from __future__ import annotations

import os
from typing import Any

HELP = (
    "No usable browser found. Either install Google Chrome, set FANWORK_CHROME to a Chrome/Chromium "
    "binary, or run:  uvx --from git+https://github.com/4kwang17/fanwork-mcp playwright install chromium"
)


async def launch(pw: Any) -> Any:
    exe = os.environ.get("FANWORK_CHROME")
    if exe:
        return await pw.chromium.launch(executable_path=exe, headless=True)
    errors = []
    for kwargs in ({"channel": "chrome"}, {}):
        try:
            return await pw.chromium.launch(headless=True, **kwargs)
        except Exception as e:  # noqa: BLE001 - try the next option
            errors.append(str(e).splitlines()[0])
    raise RuntimeError(HELP + " | " + " / ".join(errors))
