"""Line and sentence helpers that keep absolute offsets into the document text."""

import re
from collections.abc import Iterator

_SENT_END = re.compile(
    r"(?<=[a-z0-9)%\"'][.!?])\s+(?=[A-Z0-9\"'(])|(?<=[A-Z][.!?])\s+(?=[A-Z][a-z])"
)


def iter_lines(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    """Yield (start, end) of every line (blank ones included) inside text[start:end]."""
    pos = start
    while pos <= end:
        nl = text.find("\n", pos, end)
        stop = end if nl < 0 else nl
        if pos < end or nl >= 0:
            yield pos, stop
        if nl < 0:
            break
        pos = nl + 1


def split_sentences(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Sentence ranges in text[start:end] (newlines inside a sentence are kept)."""
    out: list[tuple[int, int]] = []
    pos = start
    for m in _SENT_END.finditer(text, start, end):
        out.append((pos, m.start()))
        pos = m.end()
    out.append((pos, end))
    return [(a, b) for a, b in out if text[a:b].strip()]
