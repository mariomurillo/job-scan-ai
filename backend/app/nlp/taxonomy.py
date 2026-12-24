"""Loading of the local skill taxonomy and its shared matcher."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.nlp.matcher import Matcher

DATA_DIR = Path(__file__).parent / "data"


@dataclass(frozen=True)
class SkillEntry:
    canonical: str
    display: str
    category: str  # "hard" | "soft"
    aliases: tuple[str, ...]  # lowercase aliases followed by case-sensitive ones
    group: str


@dataclass(frozen=True)
class Taxonomy:
    version: str
    skills: dict[str, SkillEntry]
    stopwords: frozenset[str]
    matcher: Matcher
    exact_only: frozenset[str]
    credit_aliases: dict[str, tuple[str, ...]]
    job_titles: dict[str, Any]
    degrees: dict[str, Any]


def _read(name: str) -> Any:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_taxonomy() -> Taxonomy:
    skills: dict[str, SkillEntry] = {}
    entries: list[tuple[str, list[str], list[str]]] = []
    exact_only: set[str] = set()
    credit: dict[str, tuple[str, ...]] = {}
    for fname, category in (("hard_skills.json", "hard"), ("soft_skills.json", "soft")):
        for raw in _read(fname):
            cs = list(raw.get("case_sensitive_aliases", []))
            ci = list(raw["aliases"])
            skills[raw["canonical"]] = SkillEntry(
                canonical=raw["canonical"],
                display=raw["display"],
                category=category,
                aliases=tuple(ci + cs),
                group=raw.get("group", "other"),
            )
            entries.append((raw["canonical"], ci, cs))
            if raw.get("resume_credit_aliases"):
                credit[raw["canonical"]] = tuple(raw["resume_credit_aliases"])
            if raw.get("exact_only"):
                exact_only.add(raw["canonical"])
    return Taxonomy(
        version=(DATA_DIR / "VERSION").read_text().strip(),
        skills=skills,
        stopwords=frozenset(_read("stopwords.json")),
        matcher=Matcher(entries, exact_only=exact_only),
        exact_only=frozenset(exact_only),
        credit_aliases=credit,
        job_titles=_read("job_titles.json"),
        degrees=_read("degrees.json"),
    )


def taxonomy_version() -> str:
    return load_taxonomy().version
