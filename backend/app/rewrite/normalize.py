"""Text normalisation and low-level detectors for the grounding checker (plan 16b2)."""

import re
import unicodedata

from app.nlp.stem import stem
from app.nlp.taxonomy import load_taxonomy

ZERO_WIDTH = frozenset("\u200b\u200c\u200d\u2060\ufeff\u00ad\u180e\u202a\u202b\u202c\u202d\u202e")
NUMBER_WORDS = frozenset(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty "
    "ninety hundred thousand million billion half double triple".split()
)
MONTH_WORDS = frozenset(
    "jan january feb february mar march apr april may jun june jul july aug august sep sept "
    "september oct october nov november dec december present current currently ongoing".split()
)
_WORD = re.compile(r"[^\W\d_]+(?:['+#][^\W\d_]+)?")
_SPACE = re.compile(r"\s+")
_BULLET_LEAD = re.compile(r"^[\s\u2022\u25cf\u25aa\u25e6*\-\u2013\u2014]+")


def squash(text: str) -> str:
    """Whitespace-collapsed text without a leading bullet marker."""
    return _SPACE.sub(" ", _BULLET_LEAD.sub("", text)).strip()


def hidden_chars(text: str) -> list[str]:
    """Zero-width, bidi and control characters (newline and tab are fine)."""
    return [
        c
        for c in text
        if c in ZERO_WIDTH or (unicodedata.category(c) in ("Cc", "Cf") and c not in "\n\t")
    ]


def _script(ch: str) -> str:
    name = unicodedata.name(ch, "")
    return name.split(" ")[0] if name else "UNKNOWN"


def mixed_script_words(text: str) -> list[str]:
    """Words mixing Latin with another script (Cyrillic/Greek lookalikes) or non-ASCII digits."""
    out: list[str] = []
    for w in re.findall(r"\w+", text):
        scripts = {_script(c) for c in w if c.isalpha()}
        if len(scripts) > 1 or any(c.isdigit() and not c.isascii() for c in w):
            out.append(w)
    return out


def words(text: str) -> list[str]:
    return _WORD.findall(text)


def content_stems(text: str) -> set[str]:
    stop = load_taxonomy().stopwords
    return {stem(w) for w in words(text.lower()) if w not in stop and len(w) > 1}


def vocab_stems(text: str) -> set[str]:
    """Stems for the vocabulary check: month words are covered by the date check."""
    return {s for s in content_stems(text) if s not in {stem(m) for m in MONTH_WORDS}}


def number_words(text: str) -> set[str]:
    return {w for w in words(text.lower()) if w in NUMBER_WORDS}
