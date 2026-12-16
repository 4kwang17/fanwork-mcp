"""SchaleDB (https://schaledb.com) public JSON for Blue Archive students.

Only profile metadata and page links are used. SchaleDB also serves images and audio
extracted from the game client; this module never links or downloads those.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from ..kb import norm_key
from ..net import DAY, cache_dir, fetcher

BASE = "https://schaledb.com"
LANGS = ("en", "jp", "kr")
INDEX_TTL = DAY
# Collaboration guests carry DevName CH99xx in SchaleDB (CH9996-CH9999 on 2026-12-17: Saten Ruiko,
# Shokuhou Misaki, Misaka Mikoto, Hatsune Miku). Their rights stay with their own franchise, so they
# are never returned as Blue Archive characters.
COLLAB_DEVNAME = re.compile(r"CH99\d\d")


def is_collab_guest(rec: dict[str, Any]) -> bool:
    return bool(COLLAB_DEVNAME.fullmatch(rec.get("dev") or ""))


def _project(lang: str, s: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": s.get("Name"),
        "family": s.get("FamilyName"),
        "personal": s.get("PersonalName"),
        "school": s.get("School"),
        "club": s.get("Club"),
        "school_year": s.get("SchoolYear"),
        "age": s.get("CharacterAge"),
        "birthday": s.get("Birthday"),
        "voice": s.get("CharacterVoice"),
        "illustrator": s.get("Illustrator"),
        "designer": s.get("Designer"),
        "hobby": s.get("Hobby"),
    }


async def index() -> list[dict[str, Any]]:
    path = cache_dir() / "schaledb_index.json"
    if path.exists():
        entry = json.loads(path.read_text(encoding="utf-8"))
        if time.time() - entry["t"] < INDEX_TTL:
            return entry["students"]
    by_id: dict[str, dict[str, Any]] = {}
    for lang in LANGS:
        data = await fetcher.get(f"{BASE}/data/{lang}/students.min.json", ttl=0)
        for sid, s in data.items():
            rec = by_id.setdefault(str(sid), {"id": str(sid), "path": s.get("PathName"), "dev": s.get("DevName"),
                                              "is_released": s.get("IsReleased"), "langs": {}})
            rec["langs"][lang] = _project(lang, s)
    students = list(by_id.values())
    for rec in students:
        keys: set[str] = {norm_key(rec["path"] or "")}
        for p in rec["langs"].values():
            for v in (p["name"], p["personal"], f"{p['family'] or ''}{p['personal'] or ''}", f"{p['personal'] or ''}{p['family'] or ''}"):
                if v:
                    keys.add(norm_key(v))
        rec["keys"] = sorted(k for k in keys if k)
        en = rec["langs"].get("en", {})
        rec["base_key"] = norm_key(f"{en.get('family') or ''}{en.get('personal') or ''}")
    path.write_text(json.dumps({"t": time.time(), "students": students}, ensure_ascii=False), encoding="utf-8")
    return students


def page_url(path: str) -> str:
    return f"{BASE}/student/{path}"


def danbooru_guess(rec: dict[str, Any]) -> str:
    personal = (rec["langs"].get("en", {}).get("personal") or rec["path"] or "").lower().replace(" ", "_")
    return f"{personal}_(blue_archive)"


async def search(query: str, limit: int = 5, include_collab: bool = False) -> list[dict[str, Any]]:
    """Return characters (variants grouped) whose full or given name (or a variant's display name) equals the query in EN, JP or KR.

    Exact keys only: a substring fallback matched 'Rem' to Mayoi Shigure via 'shiguremayoi'.
    Collaboration guests are left out unless include_collab is true (then flagged collab_guest).
    """
    q = norm_key(query)
    if not q:
        return []
    students = await index()
    hits = [s for s in students if q in s["keys"] and (include_collab or not is_collab_guest(s))]
    groups: dict[str, list[dict[str, Any]]] = {}
    for s in hits:
        groups.setdefault(s["base_key"], []).append(s)
    out = []
    for _, variants in list(groups.items())[:limit]:
        variants.sort(key=lambda s: int(s["id"]))
        base = variants[0]
        names = {lang: f"{p['family'] or ''} {p['personal'] or ''}".strip() for lang, p in base["langs"].items()}
        out.append({
            "names": {"en": names.get("en"), "ja": names.get("jp"), "ko": names.get("kr")},
            "profile": {k: base["langs"].get("en", {}).get(k) for k in ("school", "club", "school_year", "age", "birthday", "voice", "illustrator", "designer", "hobby")},
            "profile_ja": {k: base["langs"].get("jp", {}).get(k) for k in ("voice", "illustrator", "designer")},
            "variants": [
                {"name_en": v["langs"].get("en", {}).get("name"), "name_ja": v["langs"].get("jp", {}).get("name"),
                 "name_ko": v["langs"].get("kr", {}).get("name"), "schaledb_url": page_url(v["path"]),
                 "is_released": v.get("is_released")}
                for v in variants
            ],
            "danbooru_tag_guess": danbooru_guess(base),
            "collab_guest": is_collab_guest(base),
        })
    return out
