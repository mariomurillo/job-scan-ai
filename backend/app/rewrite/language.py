"""Dependency-free English detector (plan 16b). Only guards the rewrite generator."""

import json
import re
from functools import lru_cache
from pathlib import Path

from app.rewrite import config
from app.schemas import LanguageVerdict

_WORD = re.compile(r"[^\W\d_]{2,}")
_LETTER = re.compile(r"[^\W\d_]")


@lru_cache(maxsize=1)
def _lists() -> tuple[frozenset[str], frozenset[str]]:
    data = json.loads((Path(__file__).parent / "data" / "stopwords_lang.json").read_text("utf-8"))
    english = frozenset(data["en"])
    other: set[str] = set()
    for lang, words in data.items():
        if lang != "en":
            other.update(words)
    # words shared with English cannot discriminate
    return english, frozenset(other - english)


def is_english(text: str) -> LanguageVerdict:
    tokens = _WORD.findall(text.lower())
    letters = _LETTER.findall(text)
    non_latin = sum(1 for ch in letters if ord(ch) > 0xFF)
    non_latin_ratio = non_latin / len(letters) if letters else 0.0
    if len(tokens) < config.MIN_LANG_TOKENS:
        return LanguageVerdict(
            ok=True, en_ratio=0.0, other_ratio=0.0, non_latin_ratio=round(non_latin_ratio, 4)
        )
    english, other = _lists()
    en = sum(1 for t in tokens if t in english) / len(tokens)
    oth = sum(1 for t in tokens if t in other) / len(tokens)
    ok = (
        non_latin_ratio <= config.MAX_NON_LATIN_RATIO
        and en >= config.MIN_EN_RATIO
        and en >= config.EN_OVER_OTHER * oth
    )
    return LanguageVerdict(
        ok=ok,
        en_ratio=round(en, 4),
        other_ratio=round(oth, 4),
        non_latin_ratio=round(non_latin_ratio, 4),
    )
