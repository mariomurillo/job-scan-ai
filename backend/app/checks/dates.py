"""Date detection in resume text and experience-length computation."""

import datetime as dt
import re
from typing import NamedTuple

_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_MON = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_DATE_RE = re.compile(
    rf"(?P<mmyyyy>(?<![\d/])(?:0?[1-9]|1[0-2])/(?:19|20)\d{{2}}(?![\d/]))"
    rf"|(?P<monyy>\b{_MON}\.?\s+['\u2019]\d{{2}}\b)"
    rf"|(?P<monyyyy>\b{_MON}\.?,?\s+(?:19|20)\d{{2}}\b)"
    rf"|(?P<mmyy>(?<![\d/])(?:0?[1-9]|1[0-2])/\d{{2}}(?![\d/]))"
    rf"|(?P<year>(?<![\d/$\u20ac\u00a3.,+-])(?<!\d\s)\b(?:19[5-9]\d|20\d{{2}})\b(?![\d/%.,]\d))",
    re.IGNORECASE,
)
_SEP_RE = re.compile(r"\s*(?:-|\u2013|\u2014|to)\s*", re.IGNORECASE)
_PRESENT_RE = re.compile(r"(?:present|current(?:ly)?|now|ongoing|to\s+date)\b", re.IGNORECASE)

GOOD_FORMATS = {"mm_yyyy", "mon_yyyy", "month_yyyy"}


class DateHit(NamedTuple):
    fmt: str  # mm_yyyy, mon_yyyy, month_yyyy, year_only, mm_yy, mon_yy
    text: str
    start: int
    end: int
    year: int
    month: int | None


def today() -> dt.date:
    return dt.date.today()


def current_year() -> int:
    return today().year


def _two_digit(yy: int) -> int:
    return 2000 + yy if yy <= 50 else 1900 + yy


def _month_of(token: str) -> int:
    return _MONTHS[token.strip().lower()[:3]]


def find_dates(text: str) -> list[DateHit]:
    hits: list[DateHit] = []
    for m in _DATE_RE.finditer(text):
        raw = m.group(0)
        kind = m.lastgroup
        if kind == "mmyyyy":
            mo, yr = raw.split("/")
            hit = DateHit("mm_yyyy", raw, m.start(), m.end(), int(yr), int(mo))
        elif kind == "mmyy":
            mo, yr = raw.split("/")
            hit = DateHit("mm_yy", raw, m.start(), m.end(), _two_digit(int(yr)), int(mo))
        elif kind == "monyy":
            word, yr = re.split(r"\s+['\u2019]", raw)
            hit = DateHit("mon_yy", raw, m.start(), m.end(), _two_digit(int(yr)), _month_of(word))
        elif kind == "monyyyy":
            word = re.match(r"[A-Za-z]+", raw)
            assert word is not None
            full = len(word.group(0)) > 3 and word.group(0).lower() != "sept"
            fmt = "month_yyyy" if full else "mon_yyyy"
            hit = DateHit(fmt, raw, m.start(), m.end(), int(raw[-4:]), _month_of(word.group(0)))
        else:
            hit = DateHit("year_only", raw, m.start(), m.end(), int(raw), None)
        hits.append(hit)
    return hits


def _index(year: int, month: int) -> int:
    return year * 12 + month - 1


def _present_index() -> int:
    now = today()
    year = current_year()
    return _index(year, now.month if year == now.year else 12)


def date_ranges(text: str) -> list[tuple[int, int]]:
    """Month-index ranges (start, end inclusive) written as 'start - end'."""
    hits = find_dates(text)
    ranges: list[tuple[int, int]] = []
    i = 0
    while i < len(hits):
        h = hits[i]
        start = _index(h.year, h.month or 1)
        sep = _SEP_RE.match(text, h.end)
        if sep:
            pres = _PRESENT_RE.match(text, sep.end())
            if pres:
                ranges.append((start, _present_index()))
                i += 1
                continue
            if i + 1 < len(hits) and hits[i + 1].start == sep.end():
                n = hits[i + 1]
                end = _index(n.year, n.month or 12)
                if end >= start:
                    ranges.append((start, end))
                i += 2
                continue
        i += 1
    return ranges


def total_years(text: str) -> int | None:
    """Merged, rounded-down years covered by date ranges; None if none found."""
    ranges = sorted(date_ranges(text))
    if not ranges:
        return None
    months = 0
    cur_s, cur_e = ranges[0]
    for s, e in ranges[1:]:
        if s <= cur_e + 1:
            cur_e = max(cur_e, e)
        else:
            months += cur_e - cur_s + 1
            cur_s, cur_e = s, e
    months += cur_e - cur_s + 1
    return months // 12
