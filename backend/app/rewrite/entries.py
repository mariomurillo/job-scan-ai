"""Experience section -> ordered entries with header fields and bullets."""

from app.rewrite.header import find_range, is_title, parse_header
from app.rewrite.lines import iter_lines, split_sentences
from app.rewrite.spans import SpanBuilder, bullet_prefix
from app.schemas import ExperienceEntry, SpanId

_Line = tuple[int, int]


def _words(text: str, ln: _Line) -> int:
    return len(text[ln[0] : ln[1]].split())


def _blank_gap(text: str, prev: _Line, cur: _Line) -> bool:
    return text.count("\n", prev[1], cur[0]) > 1


def _plain(text: str, ln: _Line) -> bool:
    """Short non-bullet, non-sentence line that may be part of an entry header."""
    seg = text[ln[0] : ln[1]].strip()
    return (
        not bullet_prefix(seg)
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
            while (
                first > max(floor, i - 2)
                and not _blank_gap(text, lines[first - 1], lines[first])
                and _plain(text, lines[first - 1])
            ):
                first -= 1
        elif (
            i > floor
            and not _blank_gap(text, lines[i - 1], ln)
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


def _body_items(text: str, lines: list[_Line]) -> list[_Line]:
    """Bullet ranges: bullet lines (+continuations) and sentences of plain paragraphs."""
    items: list[_Line] = []
    cur: list[int] | None = None  # [start, end, is_bullet]
    prev: _Line | None = None

    def flush() -> None:
        nonlocal cur
        if cur is None:
            return
        if cur[2]:
            items.append((cur[0], cur[1]))
        else:
            items.extend(split_sentences(text, cur[0], cur[1]))
        cur = None

    for ln in lines:
        seg = text[ln[0] : ln[1]]
        pre = bullet_prefix(seg.strip())
        if prev is not None and _blank_gap(text, prev, ln):
            flush()
        if pre:
            flush()
            lead = len(seg) - len(seg.lstrip())
            cur = [ln[0] + lead + pre, ln[1], 1]
        elif cur is None:
            cur = [ln[0], ln[1], 0]
        else:
            cur[1] = ln[1]
        prev = ln
    flush()
    return items


def add_entry(
    b: SpanBuilder,
    eid: str,
    header_lines: list[_Line],
    body_lines: list[_Line],
    section_index: int,
    promoted: bool = False,
) -> ExperienceEntry:
    """One entry: header fields from parse_header, bullets from the body lines."""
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
    for s, e in _body_items(text, body_lines):
        sid = b.add(s, e, "bullet", section_index, eid)
        if sid:
            entry.bullets.append(sid)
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
