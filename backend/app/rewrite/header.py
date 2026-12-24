"""Parsing of one experience-entry header (title, company, dates, location)."""

import re

from app.checks.dates import _PRESENT_RE, _SEP_RE, find_dates
from app.nlp.taxonomy import load_taxonomy

_FRAG_SEP = re.compile(r"\s*(?:\||\u00b7|\u2022|,|;|\s@\s|\sat\s|\s[-\u2013\u2014]\s)\s*", re.I)
_EXTRA_ROLES = frozenset({"intern", "president", "founder", "cto", "ceo", "cfo", "coo", "vp"})
_LOCATION = re.compile(r"^(?:remote|hybrid|on-?site)$", re.I)
_REGION = re.compile(r"^[A-Z]{2}$")
_WORD = re.compile(r"[A-Za-z]+")


def find_range(text: str, start: int, end: int) -> tuple[int, int] | None:
    """Absolute offsets of the first 'date - date|present' range inside text[start:end]."""
    seg = text[start:end]
    hits = find_dates(seg)
    for i, h in enumerate(hits):
        sep = _SEP_RE.match(seg, h.end)
        if not sep:
            continue
        pres = _PRESENT_RE.match(seg, sep.end())
        if pres:
            return start + h.start, start + pres.end()
        if i + 1 < len(hits) and hits[i + 1].start == sep.end():
            return start + h.start, start + hits[i + 1].end
    return None


def _roles() -> frozenset[str]:
    return frozenset(load_taxonomy().job_titles["base"]) | _EXTRA_ROLES


def is_title(fragment: str) -> bool:
    words = {w.lower() for w in _WORD.findall(fragment)}
    return bool(words & _roles()) or bool({w.rstrip("s") for w in words} & _roles())


def _fragments(text: str, a: int, b: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    pos = a
    for m in list(_FRAG_SEP.finditer(text, a, b)) + [None]:
        stop = m.start() if m else b
        out.append((pos, stop))
        pos = m.end() if m else b
    cleaned: list[tuple[int, int]] = []
    for s, e in out:
        while s < e and (text[s].isspace() or text[s] in "([{"):
            s += 1
        while e > s and (text[e - 1].isspace() or text[e - 1] in ")]}:"):
            e -= 1
        if s < e:
            cleaned.append((s, e))
    return cleaned


def parse_header(text: str, lines: list[tuple[int, int]]) -> list[tuple[int, int, str]]:
    """Return disjoint (start, end, kind) pieces; kinds entry_* or other_line."""
    pieces: list[tuple[int, int, str]] = []
    frags: list[tuple[int, int]] = []
    for a, b in lines:
        rng = find_range(text, a, b)
        if rng:
            pieces.append((rng[0], rng[1], "entry_dates"))
            frags += _fragments(text, a, rng[0]) + _fragments(text, rng[1], b)
        else:
            frags += _fragments(text, a, b)
    merged: list[tuple[int, int, bool]] = []  # (start, end, is_location)
    for s, e in frags:
        frag = text[s:e]
        if _LOCATION.match(frag):
            merged.append((s, e, True))
        elif _REGION.match(frag) and merged and not merged[-1][2]:
            ps, _pe, _ = merged.pop()
            merged.append((ps, e, True))
        else:
            merged.append((s, e, False))
    rest = [(s, e) for s, e, loc in merged if not loc]
    pieces += [(s, e, "entry_location") for s, e, loc in merged if loc]
    title = next(((s, e) for s, e in rest if is_title(text[s:e])), None)
    others = [f for f in rest if f != title]
    if title and others:
        company = max(others, key=lambda f: f[1] - f[0])
        pieces.append((*title, "entry_title"))
        pieces.append((*company, "entry_company"))
        pieces += [(s, e, "other_line") for s, e in others if (s, e) != company]
    elif title:
        pieces.append((*title, "entry_title"))
    else:
        pieces += [(s, e, "other_line") for s, e in rest]
    return sorted(pieces)
