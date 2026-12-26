"""Split a promotion zone into candidate job blocks (plan 19a)."""

import re

from app.rewrite.entries import _headers
from app.rewrite.lines import iter_lines
from app.rewrite.promote_types import Line
from app.rewrite.spans import bullet_prefix

_LABEL = re.compile(r"^[A-Za-z][\w &/+-]{0,40}:\s")


def zone_lines(text: str, start: int, end: int) -> list[Line]:
    return [ln for ln in iter_lines(text, start, end) if text[ln[0] : ln[1]].strip()]


def _blank_before(text: str, prev: Line, cur: Line) -> bool:
    return text.count("\n", prev[1], cur[0]) > 1


def candidate_blocks(
    text: str, start: int, end: int
) -> list[tuple[tuple[Line, ...], tuple[Line, ...]]]:
    """(header lines, body lines) of every candidate block inside text[start:end]."""
    lines = zone_lines(text, start, end)
    heads = _headers(text, lines)
    firsts = {h[0] for h in heads}
    out: list[tuple[tuple[Line, ...], tuple[Line, ...]]] = []
    for first, last in heads:
        body: list[Line] = []
        for j in range(last + 1, len(lines)):
            if j in firsts:
                break
            seg = text[lines[j][0] : lines[j][1]].strip()
            if not bullet_prefix(seg) and (
                _blank_before(text, lines[j - 1], lines[j]) or _LABEL.match(seg)
            ):
                break
            body.append(lines[j])
        out.append((tuple(lines[first : last + 1]), tuple(body)))
    return out
