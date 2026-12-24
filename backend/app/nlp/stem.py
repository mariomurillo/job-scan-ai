from functools import lru_cache

import snowballstemmer  # type: ignore[import-untyped]

_STEMMER = snowballstemmer.stemmer("english")


@lru_cache(maxsize=65536)
def stem(word: str) -> str:
    return str(_STEMMER.stemWord(word.lower()))


_LIGHT_RULES = (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", ""))


# Curated derivational pairs that really are the same word for matching purposes.
_EQUIV = {
    "management": "manag",
    "analysis": "analyz",
    "analyses": "analyz",
    "analyse": "analyz",
    "analysed": "analyz",
    "analysing": "analyz",
    "security": "secur",
    "securities": "secur",
}


@lru_cache(maxsize=65536)
def light_stem(word: str) -> str:
    """Inflection-only stem (plural, -ing, -ed): never joins derived words.

    "integrity" != "integration", "excel" != "excellence", "decisions" != "decisiveness".
    """
    w = word.lower()
    if w in _EQUIV:
        return _EQUIV[w]
    if len(w) <= 4 or w.endswith(("ss", "us", "is")):
        return w
    for suffix, repl in _LIGHT_RULES:
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            w = w[: -len(suffix)] + repl
            break
    if w.endswith("e") and len(w) > 4:
        w = w[:-1]
    return w
