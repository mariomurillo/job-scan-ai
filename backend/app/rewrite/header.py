"""Parsing of one experience-entry header (title, company, dates, location)."""

import re

from app.checks.dates import _PRESENT_RE, _SEP_RE, find_dates
from app.nlp.taxonomy import load_taxonomy
from app.parsing.contact import COUNTRIES

_FRAG_SEP = re.compile(r"\s*(?:\||\u00b7|\u2022|,|;|\s@\s|\sat\s|\s[-\u2013\u2014]\s)\s*", re.I)
_EXTRA_ROLES = frozenset({"intern", "president", "founder", "cto", "ceo", "cfo", "coo", "vp"})
_COUNTRY_SET = frozenset(c.lower() for c in COUNTRIES)
_MODE_WORD = r"(?:remote|hybrid|hibryd|on-?site)"
_LOCATION_MODE_RE = re.compile(rf"^{_MODE_WORD}$", re.I)
_MODE_SUFFIX_RE = re.compile(
    rf"^(?P<base>.+?)(?:\s*/\s*{_MODE_WORD}|\s*\(\s*{_MODE_WORD}\s*\)|\s*[-\u2013\u2014]\s*{_MODE_WORD})$",
    re.I,
)
_MODE_PREFIX_RE = re.compile(
    rf"^{_MODE_WORD}\s*(?:[-\u2013\u2014/]\s*|\(\s*)(?P<base>.+?)\s*\)?$",
    re.I,
)
_LOCATION = _LOCATION_MODE_RE
_REGION = re.compile(r"^[A-Z]{2}$")
_WORD = re.compile(r"[A-Za-z]+")
_PAREN_NOTE = re.compile(r"\s*\([^)]*\)")
_PAREN_PAIRS = {"(": ")", "[": "]", "{": "}"}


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


def _is_title_frag(fragment: str) -> bool:
    return is_title(_PAREN_NOTE.sub("", fragment))


def _is_region_frag(frag: str) -> bool:
    if _REGION.match(frag):
        return True
    m = _MODE_SUFFIX_RE.match(frag)
    return bool(m and _REGION.match(m.group("base").strip()))


def _is_country_frag(frag: str) -> bool:
    low = frag.strip().lower()
    if low in _COUNTRY_SET:
        return True
    m = _MODE_SUFFIX_RE.match(frag)
    if m and m.group("base").strip().lower() in _COUNTRY_SET:
        return True
    m = _MODE_PREFIX_RE.match(frag)
    return bool(m and m.group("base").strip().lower() in _COUNTRY_SET)


def _is_location_frag(frag: str) -> bool:
    if _LOCATION_MODE_RE.match(frag.strip()):
        return True
    if _is_country_frag(frag):
        return True
    m = _MODE_PREFIX_RE.match(frag)
    return bool(m and _REGION.match(m.group("base").strip()))


def _fragments(text: str, a: int, b: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    pos = a
    for m in list(_FRAG_SEP.finditer(text, a, b)) + [None]:
        stop = m.start() if m else b
        out.append((pos, stop))
        pos = m.end() if m else b
    cleaned: list[tuple[int, int]] = []
    for s, e in out:
        while s < e and text[s].isspace():
            s += 1
        while e > s and (text[e - 1].isspace() or text[e - 1] == ":"):
            e -= 1
        while s < e:
            if text[s] in _PAREN_PAIRS and text[e - 1] == _PAREN_PAIRS[text[s]]:
                op, cl = text[s], _PAREN_PAIRS[text[s]]
                depth = 0
                wraps_all = True
                for idx in range(s, e):
                    if text[idx] == op:
                        depth += 1
                    elif text[idx] == cl:
                        depth -= 1
                        if depth == 0 and idx < e - 1:
                            wraps_all = False
                            break
                if wraps_all and depth == 0:
                    s += 1
                    e -= 1
                    while s < e and text[s].isspace():
                        s += 1
                    while e > s and text[e - 1].isspace():
                        e -= 1
                    continue
            if text[s] in _PAREN_PAIRS and _PAREN_PAIRS[text[s]] not in text[s:e]:
                s += 1
                while s < e and text[s].isspace():
                    s += 1
                continue
            if text[e - 1] in ")]}":
                op = next(k for k, v in _PAREN_PAIRS.items() if v == text[e - 1])
                if op not in text[s:e]:
                    e -= 1
                    while e > s and text[e - 1].isspace():
                        e -= 1
                    continue
            break
        if s < e:
            cleaned.append((s, e))
    return cleaned


def _has_date_between(date_spans: list[tuple[int, int]], a: int, b: int) -> bool:
    return any(ds >= a and de <= b for ds, de in date_spans)


def parse_header(text: str, lines: list[tuple[int, int]]) -> list[tuple[int, int, str]]:
    """Return disjoint (start, end, kind) pieces; kinds entry_* or other_line."""
    pieces: list[tuple[int, int, str]] = []
    frags: list[tuple[int, int]] = []
    date_spans: list[tuple[int, int]] = []
    for a, b in lines:
        rng = find_range(text, a, b)
        if rng:
            pieces.append((rng[0], rng[1], "entry_dates"))
            date_spans.append(rng)
            frags += _fragments(text, a, rng[0]) + _fragments(text, rng[1], b)
        else:
            frags += _fragments(text, a, b)
    merged: list[tuple[int, int, bool]] = []  # (start, end, is_location)
    for s, e in frags:
        frag = text[s:e]
        if _is_region_frag(frag) and merged and not merged[-1][2]:
            ps, pe, _ = merged[-1]
            if "\n" not in text[pe:s] and not _has_date_between(date_spans, pe, s):
                merged.pop()
                merged.append((ps, e, True))
                continue
        if _is_location_frag(frag):
            merged.append((s, e, True))
        else:
            merged.append((s, e, False))

    # Merge "City, Country" only when another non-title fragment remains for company.
    non_title_other = sum(1 for s, e, loc in merged if not loc and not _is_title_frag(text[s:e]))
    city_merged: list[tuple[int, int, bool]] = []
    for s, e, loc in merged:
        if (
            loc
            and _is_country_frag(text[s:e])
            and city_merged
            and not city_merged[-1][2]
            and not _is_title_frag(text[city_merged[-1][0] : city_merged[-1][1]])
            and non_title_other >= 2
        ):
            ps, pe, _ = city_merged[-1]
            sep = text[pe:s]
            if "," in sep and "\n" not in sep and not _has_date_between(date_spans, pe, s):
                city_merged.pop()
                city_merged.append((ps, e, True))
                non_title_other -= 1
                continue
        city_merged.append((s, e, loc))

    # Collapse adjacent same-line location fragments (e.g. "Remote - USA", "Austin, TX, Remote").
    final_merged: list[tuple[int, int, bool]] = []
    for s, e, loc in city_merged:
        if (
            loc
            and final_merged
            and final_merged[-1][2]
            and "\n" not in text[final_merged[-1][1] : s]
            and not _has_date_between(date_spans, final_merged[-1][1], s)
        ):
            ps, _pe, _ = final_merged.pop()
            final_merged.append((ps, e, True))
        else:
            final_merged.append((s, e, loc))

    rest = [(s, e) for s, e, loc in final_merged if not loc]
    pieces += [(s, e, "entry_location") for s, e, loc in final_merged if loc]
    title = next(((s, e) for s, e in rest if _is_title_frag(text[s:e])), None)
    others = [f for f in rest if f != title]
    if title and others:
        company = max(others, key=lambda f: (f[1] - f[0], f[0] < title[0], -f[0]))
        pieces.append((*title, "entry_title"))
        pieces.append((*company, "entry_company"))
        pieces += [(s, e, "other_line") for s, e in others if (s, e) != company]
    elif title:
        pieces.append((*title, "entry_title"))
    else:
        pieces += [(s, e, "other_line") for s, e in rest]
    return sorted(pieces)
