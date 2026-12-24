"""Span registry used while building a ResumeModel."""

import re

from app.schemas import SourceSpan, SpanId
from app.schemas.rewrite import SpanKind

BULLET_CHARS = "\u2022\u25cf\u25aa\u25e6\u2023\u2043\u2219\u00b7*-\u2013\u2014\u25ba\u27a2\u25a0"
_BULLET = re.compile(rf"^[{re.escape(BULLET_CHARS)}]\s+|^[{re.escape(BULLET_CHARS)}](?=[A-Z])")
_GLYPH = re.compile(r"^[lnqvuoO]\s+(?=[A-Z])")


def bullet_prefix(line: str) -> int:
    """Length of a leading bullet marker (and following space) in `line`, else 0."""
    m = _BULLET.match(line)
    return m.end() if m else 0


class SpanBuilder:
    def __init__(self, text: str) -> None:
        self.text = text
        self.spans: dict[SpanId, SourceSpan] = {}

    def add(
        self,
        start: int,
        end: int,
        kind: SpanKind,
        section_index: int,
        entry_id: str | None = None,
    ) -> SpanId | None:
        """Register the stripped [start, end) slice; None when it is blank."""
        while start < end and self.text[start].isspace():
            start += 1
        while end > start and self.text[end - 1].isspace():
            end -= 1
        if start >= end:
            return None
        sid = f"s{len(self.spans) + 1}"
        self.spans[sid] = SourceSpan(
            id=sid,
            start=start,
            end=end,
            kind=kind,
            section_index=section_index,
            entry_id=entry_id,
            text=self.text[start:end],
        )
        return sid
