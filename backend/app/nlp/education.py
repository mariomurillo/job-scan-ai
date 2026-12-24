"""Detection of the minimum degree level required by a job description."""

import re

from app.nlp.taxonomy import load_taxonomy
from app.schemas.job import EducationReq

_ORDER = {"associate": 1, "bachelor": 2, "master": 3, "doctorate": 4}


def _evidence(text: str, start: int, end: int) -> str:
    lo = max(text.rfind("\n", 0, start), text.rfind(". ", 0, start))
    lo = 0 if lo < 0 else lo + 1
    hits = [i for i in (text.find("\n", end), text.find(". ", end)) if i >= 0]
    hi = min(hits) if hits else len(text)
    return text[lo:hi].strip().lstrip("- ").strip()[:160]


def _fields(text: str, end: int) -> list[str]:
    tail = text[end : end + 120]
    m = re.search(r"\b(?:in|of)\s+([^,.;\n]+)", tail[:60], re.IGNORECASE)
    if not m:
        return []
    chunk = m.group(1).lower()
    known = load_taxonomy().degrees["fields"]
    found = [f for f in sorted(known, key=len, reverse=True) if f in chunk]
    result: list[str] = []
    for f in found:
        if not any(f in r for r in result):
            result.append(f)
    return result


_SOFT_RE = re.compile(
    r"\b(?:preferred|prefer|nice to have|nice-to-have|a plus|is a plus|bonus|desirable|desired|"
    r"ideally|an advantage|advantageous|optional)\b",
    re.IGNORECASE,
)
_EQUIV_RE = re.compile(
    r"\b(?:or|and/or)\s+(?:equivalent|related|relevant|similar|comparable)\b|"
    r"\bequivalent\s+(?:practical\s+|work\s+|professional\s+)?experience\b",
    re.IGNORECASE,
)
_SOFT_HEADING_RE = re.compile(r"nice to have|preferred|bonus|a plus|desirable", re.IGNORECASE)
_SCHOOL_WORDS = ("school", "secondary", "hs", "ged")


def _strength(text: str, start: int, end: int) -> str:
    """required | preferred | unclear, from the sentence and the nearest heading."""
    sentence = _evidence(text, start, end)
    if _EQUIV_RE.search(sentence):
        return "unclear"
    if _SOFT_RE.search(sentence):
        return "preferred"
    for line in reversed(text[:start].splitlines()[:-1]):
        head = line.strip().lstrip("#*- ").strip()
        if (
            head
            and len(head.split()) <= 6
            and (head.endswith(":") or head.isupper() or line.startswith("#"))
        ):
            return "preferred" if _SOFT_HEADING_RE.search(head) else "required"
    return "required"


def detect_education(text: str) -> EducationReq:
    levels = load_taxonomy().degrees["levels"]
    found: list[tuple[int, int, int, str]] = []  # (order, start, end, level)
    for level, spec in levels.items():
        for pat in spec["patterns"]:
            for m in re.finditer(rf"(?<![A-Za-z]){pat}(?![A-Za-z])", text, re.IGNORECASE):
                if m.group(0).lower() == "master":
                    nxt = re.findall(r"[A-Za-z]+", text[m.end() : m.end() + 20])[:1]
                    if not nxt or nxt[0].lower() not in ("degree", "of", "in"):
                        continue
                if m.group(0).lower() == "diploma":
                    prev = re.findall(r"[A-Za-z]+", text[max(0, m.start() - 25) : m.start()])[-1:]
                    if prev and prev[0].lower() in _SCHOOL_WORDS:
                        continue
                found.append((_ORDER[level], m.start(), m.end(), level))
        for short in spec["short"]:
            for m in re.finditer(rf"(?<![A-Za-z.]){re.escape(short)}(?![A-Za-z])", text):
                after = [w.lower() for w in re.findall(r"[A-Za-z]+", text[m.end() : m.end() + 60])]
                if after[:1] == ["in"] or "degree" in after[:3]:
                    found.append((_ORDER[level], m.start(), m.end(), level))
    if not found:
        return EducationReq(required_level="none")
    # alternatives joined by "or" resolve to the lowest level; a firm requirement beats a
    # preferred or ambiguous one
    rated = [(_strength(text, f[1], f[2]), f) for f in found]
    firm = [r for r in rated if r[0] == "required"]
    strength, (order, start, end, level) = min(firm or rated, key=lambda r: (r[1][0], r[1][1]))
    return EducationReq(
        required_level=level,
        strength=strength,
        evidence=_evidence(text, start, end),
        fields=_fields(text, end),
    )
