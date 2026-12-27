"""Facts extracted from the whole resume text (plan 16b); input of the grounding checker."""

import re
from collections.abc import Mapping

from app.checks.dates import find_dates
from app.nlp.education import detect_education
from app.nlp.stem import stem
from app.nlp.taxonomy import load_taxonomy
from app.schemas import SourceFacts, SourceSpan, SpanId

_NUM = re.compile(
    r"(?<![\w.])([$\u20ac\u00a3]?)(\d[\d,]*(?:\.\d+)?)\s?"
    r"(%|percent\b|k\b|m\b|b\b|million\b|billion\b|thousand\b"
    r"|(?:years?|yrs?|months?|weeks?|days?|hours?|people|users|clients|customers|"
    r"engineers|developers|teams?|countries|regions|services|projects)\b)?",
    re.IGNORECASE,
)
_WORD_UNITS = {"yrs": "years", "yr": "years", "percent": "%"}
_URL = re.compile(r"https?://[^\s,;)]+|www\.[^\s,;)]+|[\w.+-]+@[\w-]+\.[\w.-]+", re.IGNORECASE)
_CAP = re.compile(r"\b[A-Z][\w&+#-]*(?:\.[A-Z]\w*)*(?:\s+[A-Z][\w&+#-]*)*")
_WORD = re.compile(r"[^\W\d_]+(?:['+#][^\W\d_]+)?")
_PRESENT = re.compile(r"\b(?:present|current(?:ly)?|now|ongoing|to\s+date)\b", re.IGNORECASE)


def _numbers(text: str) -> set[str]:
    out: set[str] = set()
    for m in _NUM.finditer(text):
        cur, num, unit = m.group(1), m.group(2).replace(",", ""), (m.group(3) or "").lower()
        if re.fullmatch(r"(19|20)\d{2}", num) and not unit and not cur:
            continue  # a bare year is a date, not a metric
        unit = _WORD_UNITS.get(unit, unit)
        if unit in ("%", "k", "m", "b"):
            out.add(f"{cur}{num}{unit}")
        elif unit:
            out.add(f"{cur}{num} {unit}")
        else:
            out.add(f"{cur}{num}")
    return out


def _dates(text: str) -> set[str]:
    out = {f"{h.year}-{h.month:02d}" if h.month else str(h.year) for h in find_dates(text)}
    if _PRESENT.search(text):
        out.add("present")
    return out


def _proper_nouns(text: str) -> set[str]:
    out = {m.group(0).lower() for m in _URL.finditer(text)}
    for m in _CAP.finditer(text):
        before = text[: m.start()].rstrip(" \t")
        starts = not before or before[-1] in "\n.!?:\u2022-*"
        words = m.group(0).split()
        if starts and len(words) == 1 and not m.group(0).isupper():
            continue
        out.add(m.group(0))
    return out


def _skills(text: str, spans: Mapping[SpanId, SourceSpan]) -> dict[str, list[SpanId]]:
    ordered = sorted(spans.values(), key=lambda s: (s.start, s.end))
    out: dict[str, list[SpanId]] = {}
    for m in load_taxonomy().matcher.find(text):
        if m.match_type != "exact":
            continue
        ids = out.setdefault(m.canonical, [])
        for sp in ordered:
            if sp.start <= m.start and m.end <= sp.end and sp.id not in ids:
                ids.append(sp.id)
    return dict(sorted(out.items()))


def _degrees(text: str) -> set[str]:
    out: set[str] = set()
    fields = load_taxonomy().degrees["fields"]
    for line in text.split("\n"):
        req = detect_education(line)
        if req.required_level != "none":
            out.add(req.required_level)
            out.update(f for f in fields if f in line.lower())
    return out


def _tokens(text: str) -> set[str]:
    stop = load_taxonomy().stopwords
    return {stem(w) for w in _WORD.findall(text.lower()) if w not in stop and len(w) > 1}


def extract_facts(text: str, spans: Mapping[SpanId, SourceSpan] | None = None) -> SourceFacts:
    return SourceFacts(
        numbers=sorted(_numbers(text)),
        dates=sorted(_dates(text)),
        skills=_skills(text, spans or {}),
        proper_nouns=sorted(_proper_nouns(text)),
        degrees=sorted(_degrees(text)),
        tokens=sorted(_tokens(text)),
    )
