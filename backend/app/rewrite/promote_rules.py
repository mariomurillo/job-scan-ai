"""Per-block promotion rules R1-R6 of plan 19a2 (pure; no content is logged)."""

import re

from app.rewrite import config
from app.rewrite.header import find_range, is_title
from app.rewrite.promote_types import (
    SKIP_COLUMNS,
    SKIP_DATES_ONLY,
    SKIP_EDUCATION_LIKE,
    SKIP_NO_BULLETS,
    Line,
)
from app.rewrite.spans import bullet_prefix

_WORD = re.compile(r"[A-Za-z]+")
_DEGREE = re.compile(
    r"(?<![A-Za-z])(?:[bm]\.\s?[sa]\.?|[bm][sa]\.)(?![A-Za-z])"
    r"|(?<![A-Za-z])ph\.?\s?d(?![A-Za-z])",
    re.I,
)


def header_text(text: str, header: tuple[Line, ...]) -> str:
    """Header lines joined with the date range of each line removed."""
    parts: list[str] = []
    for a, b in header:
        rng = find_range(text, a, b)
        parts.append(text[a:b] if rng is None else text[a : rng[0]] + " " + text[rng[1] : b])
    return " ".join(parts)


def _title(head: str) -> bool:
    return is_title(head) or "scrum master" in head.lower()


def _vetoed(head: str) -> bool:
    words = {w.lower() for w in _WORD.findall(head)}
    hit = words & config.PROMOTE_HEADER_VETO
    if _DEGREE.search(head):
        return True
    if not hit:
        return False
    if hit <= {"master", "masters"} and "scrum master" in head.lower() and _title(head):
        return False
    return True


_CID_BULLET = re.compile(r"^(?:\(cid:\d+\)\s*)+(?=\S)")
_PROSE_WORDS = 6


def _is_bullet(seg: str, unmarked_ok: bool) -> bool:
    """A marked bullet, a PDF `(cid:N)` glyph bullet, or (DOCX and PDF only) a prose line.

    The DOCX parser drops List Bullet markers and PDF text often loses them, so a job body
    arrives as plain sentences.
    """
    if bullet_prefix(seg) > 0 or _CID_BULLET.match(seg):
        return True
    return unmarked_ok and len(seg.split()) >= _PROSE_WORDS and not seg.endswith(":")


def heading_denied(heading: str) -> bool:
    words = {w.lower() for w in _WORD.findall(heading)}
    return bool(words & config.PROMOTE_HEADING_DENY)


def evaluate(
    text: str,
    header: tuple[Line, ...],
    body: tuple[Line, ...],
    *,
    z1: bool,
    multi_column: bool,
    unmarked_ok: bool = False,
) -> tuple[bool, str | None]:
    """(promote?, skip code). Rule order: R1, R3, R4, R2, R6."""
    if not any(find_range(text, a, b) for a, b in header):
        return False, None
    head = header_text(text, header)
    if sum(c.isalpha() for c in head) < 3:
        return False, SKIP_DATES_ONLY
    if _vetoed(head):
        return False, SKIP_EDUCATION_LIKE
    if not any(_is_bullet(text[a:b].strip(), unmarked_ok) for a, b in body):
        return False, SKIP_NO_BULLETS if z1 else None
    if multi_column and not _title(head):
        return False, SKIP_COLUMNS
    return True, None
