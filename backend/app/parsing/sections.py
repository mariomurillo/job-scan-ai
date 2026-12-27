import json
import re
from functools import lru_cache
from pathlib import Path
from typing import cast

from app.schemas import Section, SectionKind

_EDGE = re.compile(r"^[\W_]+|[\W_]+$")


@lru_cache(maxsize=1)
def _heading_map() -> dict[str, SectionKind]:
    data = json.loads((Path(__file__).parent / "headings.json").read_text(encoding="utf-8"))
    out: dict[str, SectionKind] = {}
    for kind, names in data.items():
        for name in names:
            out[name.lower()] = cast(SectionKind, kind)
    return out


_CID = re.compile(r"\(cid:\d+\)")
_GLYPH = re.compile(r"^[lnqvuoO]$")


def _classify(line: str, prev_blank: bool, big: frozenset[str] = frozenset()) -> SectionKind | None:
    stripped = _EDGE.sub("", _CID.sub("", line).strip())
    if not stripped or line.rstrip().endswith("."):
        return None
    words = stripped.split()
    if not 1 <= len(words) <= 5:
        return None
    kind = _heading_map().get(re.sub(r"\s+", " ", stripped.lower()))
    if kind is None and len(words) >= 2 and _GLYPH.match(words[0]):
        # Symbol-font bullets extract as a stray letter ("l AWARDS").
        kind = _heading_map().get(" ".join(words[1:]).lower())
    if kind is not None:
        return kind
    if (
        prev_blank
        and len(words) <= 4
        and stripped.isupper()
        and not re.search(r"\d", stripped)
        and re.search(r"[A-Z]", stripped)
    ):
        return "other"
    # Typographic heading (set by the PDF/DOCX parser): clearly larger than the body text.
    if (
        prev_blank
        and stripped in big
        and not re.search(r"[\d,@]", stripped)
        and not re.search(r"\w\s*[\u2013\u2014]\s*\w", stripped)
    ):
        return "other"
    return None


_CONTACT_SIGNAL = re.compile(
    r"@|https?://|www\.|linkedin|github\.com|\+?\(?\d[\d\s().-]{7,}\d|\s[|•]\s", re.I
)
_MIN_INTRO_WORDS = 25


def _is_intro(words: int, text: str) -> bool:
    return words >= _MIN_INTRO_WORDS and bool(re.search(r"[a-z)]\.(\s|$)", text))


def _intro_paragraph(text: str, end: int) -> int | None:
    """Offset where an unlabeled intro paragraph starts inside text[:end], if any.

    A run of consecutive prose lines (>= 4 words, no contact signals) of at least 20 words
    that appears before the first heading is the professional summary.
    """
    pos = 0
    run_start: int | None = None
    run_words = 0
    run_text = ""
    for line in text[:end].split("\n"):
        n = len(line.split())
        tail = run_start is not None and n >= 1 and line.rstrip().endswith(".")
        prose = (n >= 4 or tail) and not _CONTACT_SIGNAL.search(line)
        if prose:
            if run_start is None:
                run_start, run_words, run_text = pos, 0, ""
            run_words += n
            run_text += line.rstrip() + " "
        else:
            if run_start is not None and _is_intro(run_words, run_text):
                return run_start
            run_start, run_words = None, 0
        pos += len(line) + 1
    if run_start is not None and _is_intro(run_words, run_text):
        return run_start
    return None


def split_sections(text: str, big_lines: frozenset[str] = frozenset()) -> list[Section]:
    if not text:
        return []
    marks: list[tuple[int, SectionKind, str]] = []
    pos = 0
    prev_blank = False
    first = True
    for line in text.split("\n"):
        if line.strip():
            kind = _classify(line, prev_blank and not first, big_lines)
            if kind is not None:
                marks.append((pos, kind, line.strip()))
            first = False
            prev_blank = False
        else:
            prev_blank = True
        pos += len(line) + 1

    sections: list[Section] = []
    if not marks or marks[0][0] > 0:
        end = marks[0][0] if marks else len(text)
        intro = _intro_paragraph(text, end) if marks else None
        if intro is not None and any(m[1] == "summary" for m in marks):
            intro = None
        if intro:
            sections.append(Section(kind="contact", heading=None, start=0, end=intro))
            sections.append(Section(kind="summary", heading=None, start=intro, end=end))
        elif intro == 0:
            sections.append(Section(kind="summary", heading=None, start=0, end=end))
        else:
            sections.append(Section(kind="contact", heading=None, start=0, end=end))
    for i, (start, kind, heading) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        sections.append(Section(kind=kind, heading=heading, start=start, end=end))
    return sections
