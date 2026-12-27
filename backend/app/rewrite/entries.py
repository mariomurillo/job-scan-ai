"""Experience section -> ordered entries with header fields and bullets."""

import re

from app.rewrite.header import find_range, is_title, parse_header
from app.rewrite.lines import iter_lines, split_sentences
from app.rewrite.spans import SpanBuilder, bullet_prefix
from app.schemas import ExperienceEntry, SpanId

_Line = tuple[int, int]
_TECH_STACK_RE = re.compile(
    r"^(?:technologies|tech\s+stack|stack|environment|tools\s*(?:&|and)\s*technologies)\s*:\s*\S",
    re.IGNORECASE,
)
_HEADER_SEP_RE = re.compile(r"[\u2013\u2014|@]")
_TECH_CONT_SEP_RE = re.compile(r"[\u00b7\u2022,|]")
_TECH_TRAILING_SEP_RE = re.compile(r"[\u00b7\u2022,;|]\s*$")


def _words(text: str, ln: _Line) -> int:
    return len(text[ln[0] : ln[1]].split())


def _blank_gap(text: str, prev: _Line, cur: _Line) -> bool:
    return text.count("\n", prev[1], cur[0]) > 1


def _plain(text: str, ln: _Line) -> bool:
    """Short non-bullet, non-sentence line that may be part of an entry header."""
    seg = text[ln[0] : ln[1]].strip()
    return (
        not bullet_prefix(seg)
        and not _TECH_STACK_RE.match(seg)
        and not seg.endswith(".")
        and find_range(text, *ln) is None
        and len(seg.split()) <= 12
    )


def _remainder_letters(text: str, ln: _Line) -> int:
    rng = find_range(text, *ln)
    assert rng is not None
    return sum(c.isalpha() for c in text[ln[0] : rng[0]] + text[rng[1] : ln[1]])


def _remainder(text: str, ln: _Line) -> str:
    rng = find_range(text, *ln)
    assert rng is not None
    return text[ln[0] : rng[0]] + " " + text[rng[1] : ln[1]]


def _headers(text: str, lines: list[_Line]) -> list[tuple[int, int]]:
    """(first_line_idx, last_line_idx) of every entry header, in order."""
    out: list[tuple[int, int]] = []
    floor = 0  # first line index not yet claimed by a previous header or its body
    for i, ln in enumerate(lines):
        if i < floor or bullet_prefix(text[ln[0] : ln[1]].strip()):
            continue
        if find_range(text, *ln) is None:
            continue
        first = last = i
        if _remainder_letters(text, ln) < 3:
            while first > max(floor, i - 2) and _plain(text, lines[first - 1]):
                gap = text.count("\n", lines[first - 1][1], lines[first][0])
                if gap <= 1:
                    first -= 1
                    continue
                if gap <= 2:
                    p_seg = text[lines[first - 1][0] : lines[first - 1][1]].strip()
                    if first - 1 == floor or is_title(p_seg) or bool(_HEADER_SEP_RE.search(p_seg)):
                        first -= 1
                        continue
                break
        elif (
            i > floor
            and text.count("\n", lines[i - 1][1], ln[0]) <= 2
            and _plain(text, lines[i - 1])
            and is_title(text[lines[i - 1][0] : lines[i - 1][1]])
            and not is_title(_remainder(text, ln))
        ):
            first = i - 1
        elif (
            i + 1 < len(lines)
            and _plain(text, lines[i + 1])
            and _words(text, lines[i + 1]) <= 8
            and not _blank_gap(text, ln, lines[i + 1])
            and (
                i + 2 >= len(lines)
                or _blank_gap(text, lines[i + 1], lines[i + 2])
                or bullet_prefix(text[lines[i + 2][0] : lines[i + 2][1]].strip())
            )
        ):
            last = i + 1
        out.append((first, last))
        floor = last + 1
    return out


def _body_items_and_tech(text: str, lines: list[_Line]) -> tuple[list[_Line], list[_Line]]:
    """Split entry body into (bullet ranges, entry_tech_stack ranges)."""
    items: list[_Line] = []
    techs: list[_Line] = []
    cur: list[int] | None = None  # [start, end, is_bullet]
    prev: _Line | None = None
    seen_bullet = False

    def flush() -> None:
        nonlocal cur
        if cur is None:
            return
        if cur[2]:
            items.append((cur[0], cur[1]))
        else:
            items.extend(split_sentences(text, cur[0], cur[1]))
        cur = None

    i = 0
    while i < len(lines):
        ln = lines[i]
        seg = text[ln[0] : ln[1]]
        stripped = seg.strip()
        pre = bullet_prefix(stripped)
        body_seg = stripped[pre:].lstrip() if pre else stripped
        if _TECH_STACK_RE.match(body_seg):
            flush()
            lead = len(seg) - len(seg.lstrip())
            ts_start = ln[0] + lead + pre
            ts_end = ln[1]
            j = i + 1
            while j < len(lines):
                nln = lines[j]
                if _blank_gap(text, lines[j - 1], nln):
                    break
                nseg = text[nln[0] : nln[1]].strip()
                if bullet_prefix(nseg) or _TECH_STACK_RE.match(nseg):
                    break
                if nseg.endswith(".") and not nseg.lower().endswith(".js"):
                    break
                prev_seg = text[lines[j - 1][0] : lines[j - 1][1]].strip()
                if (
                    _TECH_TRAILING_SEP_RE.search(prev_seg)
                    or (not seen_bullet and _TECH_CONT_SEP_RE.search(nseg))
                    or (_TECH_CONT_SEP_RE.search(nseg) and len(nseg.split()) <= 10)
                ):
                    ts_end = nln[1]
                    j += 1
                    continue
                break
            techs.append((ts_start, ts_end))
            prev = lines[j - 1]
            i = j
            continue
        if prev is not None and _blank_gap(text, prev, ln):
            flush()
        if pre:
            flush()
            seen_bullet = True
            lead = len(seg) - len(seg.lstrip())
            cur = [ln[0] + lead + pre, ln[1], 1]
        elif cur is None:
            cur = [ln[0], ln[1], 0]
        else:
            cur[1] = ln[1]
        prev = ln
        i += 1
    flush()
    return items, techs


def _body_items(text: str, lines: list[_Line]) -> list[_Line]:
    """Bullet ranges: bullet lines (+continuations) and sentences of plain paragraphs."""
    return _body_items_and_tech(text, lines)[0]


def add_entry(
    b: SpanBuilder,
    eid: str,
    header_lines: list[_Line],
    body_lines: list[_Line],
    section_index: int,
    promoted: bool = False,
) -> ExperienceEntry:
    """One entry: header fields from parse_header, bullets and tech_stack from the body lines."""
    text = b.text
    entry = ExperienceEntry(id=eid, promoted=promoted)
    for s, e, kind in parse_header(text, header_lines):
        sid = b.add(s, e, kind, section_index, eid)  # type: ignore[arg-type]
        if sid is None:
            continue
        if kind == "entry_title":
            entry.title = sid
        elif kind == "entry_company":
            entry.company = sid
        elif kind == "entry_dates":
            entry.dates = sid
        elif kind == "entry_location":
            entry.location = sid
        else:
            entry.other.append(sid)
    bullets, techs = _body_items_and_tech(text, body_lines)
    for s, e in bullets:
        sid = b.add(s, e, "bullet", section_index, eid)
        if sid:
            entry.bullets.append(sid)
    for s, e in techs:
        sid = b.add(s, e, "entry_tech_stack", section_index, eid)
        if sid:
            entry.tech_stack.append(sid)
    return entry


def build_entries(
    b: SpanBuilder,
    start: int,
    end: int,
    section_index: int,
    first_n: int = 1,
    prefix: str = "e",
) -> tuple[list[ExperienceEntry], list[SpanId]]:
    text = b.text
    lines = [ln for ln in iter_lines(text, start, end) if text[ln[0] : ln[1]].strip()]
    headers = _headers(text, lines)
    entries: list[ExperienceEntry] = []
    loose: list[SpanId] = []
    first_header = headers[0][0] if headers else len(lines)
    for ln in lines[:first_header]:
        sid = b.add(ln[0], ln[1], "other_line", section_index)
        if sid:
            loose.append(sid)
    for n, (f, last) in enumerate(headers):
        stop = headers[n + 1][0] if n + 1 < len(headers) else len(lines)
        eid = f"{prefix}{first_n + n}"
        entries.append(
            add_entry(b, eid, lines[f : last + 1], lines[last + 1 : stop], section_index)
        )
    return entries, loose
