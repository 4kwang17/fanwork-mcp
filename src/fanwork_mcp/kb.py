"""Guideline knowledge base: one YAML file per IP under data/guidelines/.

The YAML is hand-written from official pages. This module only loads, validates and
looks things up; it never invents values. Anything a document does not address is
returned as ``unspecified``.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import Any

import yaml

VERDICTS = ("allowed", "conditional", "prohibited", "unspecified")
# Higher = riskier. "unspecified" ranks above "conditional": an unaddressed use has
# no permission behind it, so the safe reading is "ask the rights holder".
SEVERITY = {"allowed": 0, "conditional": 1, "unspecified": 2, "prohibited": 3}

RULE_KEYS = (
    "non_commercial_fan_works",
    "monetized_video",
    "game_footage",
    "clips",
    "official_art",
    "official_voice",
    "official_music",
    "merch_sales",
    "commissions",
    "corporate_use",
    "fan_games",
    "ai_generated_content",
    "ai_voice_clone",
    "ai_training",
)

REGIONS = ("KR", "JP", "GLOBAL")
STALE_AFTER_DAYS = 180


def today() -> dt.date:
    """Today's date, or the date in FANWORK_TODAY=YYYY-MM-DD when it is set.

    The one place the date is read, so staleness and rendered sheets can be pinned
    for reproducible output (tests, README renders).
    """
    raw = os.environ.get("FANWORK_TODAY", "").strip()
    if not raw:
        return dt.date.today()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raise ValueError(f"FANWORK_TODAY must be YYYY-MM-DD, got {raw!r}")
    return dt.date.fromisoformat(raw)


_today = today  # IP.staleness has a parameter named `today`


def norm_key(text: str) -> str:
    """Loose key for name matching: NFKC, casefold, drop spaces and punctuation."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[\s\-_.・·:'’\"()（）\[\]【】/]+", "", text)


@dataclass
class Document:
    id: str
    regions: list[str]
    title: str
    publisher: str
    scope: str
    sources: list[dict[str, Any]]
    rules: dict[str, dict[str, Any]]
    credits: list[dict[str, Any]] = field(default_factory=list)
    credit_note: str | None = None
    prohibited_content: list[dict[str, Any]] = field(default_factory=list)
    applicability_note: str | None = None
    page_updated: str | None = None
    # Verbatim sentences that state where the document applies (checked like every other quote).
    scope_quotes: list[dict[str, Any]] = field(default_factory=list)

    @property
    def primary_url(self) -> str:
        return self.sources[0]["url"]

    def covers(self, region: str) -> bool:
        return "ALL" in self.regions or region in self.regions or region == "ALL"

    def rule(self, key: str) -> dict[str, Any]:
        r = self.rules.get(key)
        if r is None:
            return {"verdict": "unspecified", "summary": "Not addressed by this document.", "quotes": []}
        return r

    def url_for_lang(self, lang: str | None) -> str:
        if lang:
            for s in self.sources:
                if s.get("lang") == lang:
                    return s["url"]
        return self.primary_url


@dataclass
class IP:
    id: str
    names: dict[str, str]
    aliases: list[str]
    kind: str
    retrieved: str
    status: str
    rights_holders: list[str]
    summary: str
    search: dict[str, Any]
    documents: list[Document]

    @property
    def retrieved_date(self) -> dt.date:
        return dt.date.fromisoformat(self.retrieved)

    def staleness(self, today: dt.date | None = None) -> dict[str, Any]:
        today = today or _today()
        age = (today - self.retrieved_date).days
        out: dict[str, Any] = {"retrieved": self.retrieved, "days_since_retrieval": age, "stale": age > STALE_AFTER_DAYS}
        if out["stale"]:
            out["warning"] = (
                f"The guideline snapshot is {age} days old (older than {STALE_AFTER_DAYS} days). "
                f"Run refresh_guideline('{self.id}') and re-read the official pages before relying on it."
            )
        return out

    def regions(self) -> list[str]:
        regs: list[str] = []
        for d in self.documents:
            for r in d.regions:
                if r not in regs:
                    regs.append(r)
        return regs

    def documents_for(self, region: str) -> list[Document]:
        if region == "ALL":
            return list(self.documents)
        return [d for d in self.documents if d.covers(region)]


def _validate(ip: dict[str, Any], doc: dict[str, Any], fname: str) -> None:
    for key, rule in (doc.get("rules") or {}).items():
        if key not in RULE_KEYS:
            raise ValueError(f"{fname}: unknown rule key {key!r} in {doc['id']}")
        if rule.get("verdict") not in VERDICTS:
            raise ValueError(f"{fname}: bad verdict {rule.get('verdict')!r} for {doc['id']}.{key}")
        if rule["verdict"] != "unspecified" and not rule.get("quotes"):
            raise ValueError(f"{fname}: {doc['id']}.{key} has a verdict but no quote")
        for opt in ("transformative_verdict", "copy_verdict"):
            if opt in rule and rule[opt] not in VERDICTS:
                raise ValueError(f"{fname}: bad {opt} in {doc['id']}.{key}")
    if not doc.get("sources"):
        raise ValueError(f"{fname}: document {doc['id']} has no sources")


def _load_yaml(name: str) -> dict[str, Any]:
    base = resources.files("fanwork_mcp") / "data" / "guidelines"
    return yaml.safe_load((base / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_all() -> dict[str, IP]:
    base = resources.files("fanwork_mcp") / "data" / "guidelines"
    ips: dict[str, IP] = {}
    for entry in sorted(base.iterdir(), key=lambda p: p.name):
        if not entry.name.endswith(".yaml"):
            continue
        raw = yaml.safe_load(entry.read_text(encoding="utf-8"))
        docs: list[Document] = []
        for d in raw.get("documents", []):
            if "include" in d:
                d = _load_yaml(f"_shared/{d['include']}.yaml")
            _validate(raw, d, entry.name)
            docs.append(
                Document(
                    id=d["id"],
                    regions=list(d["regions"]),
                    title=d["title"],
                    publisher=d.get("publisher", ""),
                    scope=d.get("scope", "title"),
                    sources=list(d["sources"]),
                    rules=dict(d.get("rules") or {}),
                    credits=list(d.get("credits") or []),
                    credit_note=d.get("credit_note"),
                    prohibited_content=list(d.get("prohibited_content") or []),
                    applicability_note=(d.get("applicability_note") or None),
                    page_updated=d.get("page_updated"),
                    scope_quotes=list(d.get("scope_quotes") or []),
                )
            )
        ips[raw["id"]] = IP(
            id=raw["id"],
            names=dict(raw.get("names") or {}),
            aliases=list(raw.get("aliases") or []),
            kind=raw.get("kind", "game"),
            retrieved=str(raw["retrieved"]),
            status=raw.get("status", "unverified"),
            rights_holders=list(raw.get("rights_holders") or []),
            summary=" ".join(str(raw.get("summary", "")).split()),
            search=dict(raw.get("search") or {}),
            documents=docs,
        )
    return ips


def find_ip(query: str) -> IP | None:
    """Resolve an IP by id, display name or alias (any language)."""
    ips = load_all()
    if query in ips:
        return ips[query]
    q = norm_key(query)
    for ip in ips.values():
        keys = [ip.id, *ip.names.values(), *ip.aliases, *ip.search.get("danbooru_copyright", [])]
        if any(norm_key(k) == q for k in keys):
            return ip
    return None


def ip_for_danbooru_copyright(tag: str) -> IP | None:
    for ip in load_all().values():
        if tag in ip.search.get("danbooru_copyright", []):
            return ip
    return None


@lru_cache(maxsize=1)
def snapshots() -> dict[str, Any]:
    path = resources.files("fanwork_mcp") / "data" / "snapshots.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
