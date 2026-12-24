"""Tokenizer that keeps technical terms such as c++, c#, node.js, ci/cd and .net intact."""

import re
from typing import NamedTuple

_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])\.net\b"
    r"|[A-Za-z][A-Za-z0-9]*(?:[+#]+|(?:[.'/&-][A-Za-z0-9]+)*)"
    r"|\d+(?:\.\d+)?",
    re.IGNORECASE,
)


class Token(NamedTuple):
    text: str
    lower: str
    start: int
    end: int


def tokenize(text: str) -> list[Token]:
    out: list[Token] = []
    for m in _TOKEN_RE.finditer(text):
        raw = m.group(0)
        out.append(Token(raw, raw.lower(), m.start(), m.end()))
    return out
