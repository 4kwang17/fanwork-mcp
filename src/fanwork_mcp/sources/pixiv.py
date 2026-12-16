"""Pixiv: link-only.

Pixiv has no public API for third-party apps; the community clients rely on a login
refresh token taken from the official app, which this project does not handle. So we
only build tag-search URLs for the user to open in a browser. No requests are sent.
"""

from __future__ import annotations

from urllib.parse import quote

WHY_LINK_ONLY = (
    "Pixiv offers no public third-party API; unofficial clients need a personal login refresh token. "
    "fanwork-mcp does not collect tokens, so it returns tag-search links only."
)


def tag_search_urls(names: list[str]) -> list[dict[str, str]]:
    seen, out = set(), []
    for n in names:
        if not n or n in seen:
            continue
        seen.add(n)
        out.append({"tag": n, "url": f"https://www.pixiv.net/tags/{quote(n)}/artworks"})
    return out
