"""Detection of required / preferred / ignorable sections in a job description."""

import re
from dataclasses import dataclass

_REQUIRED = re.compile(
    r"requirements?|qualifications?|required|must have|what you(?:'ll)? need|"
    r"basic qualifications|minimum qualifications|skills|required skills",
    re.I,
)
_PREFERRED = re.compile(r"preferred|nice to have|bonus|plus|preferred qualifications", re.I)
_IGNORE = re.compile(
    r"benefits|perks|about us|about the company|equal opportunity|compensation|salary|"
    r"what we offer|perks and benefits",
    re.I,
)


@dataclass
class Sections:
    required: list[tuple[int, int]]
    preferred: list[tuple[int, int]]
    ignored: list[tuple[int, int]]
    detected: bool


def _kind(line: str) -> str | None:
    cleaned = re.sub(r"^[-\s]+|[\s:.\-]+$", "", line)
    if not cleaned or len(cleaned.split()) > 6:
        return None
    if _REQUIRED.fullmatch(cleaned):
        return "required"
    if _PREFERRED.fullmatch(cleaned):
        return "preferred"
    if _IGNORE.fullmatch(cleaned):
        return "ignore"
    if line.rstrip().endswith(":"):
        return "other"
    return None


def detect_sections(text: str) -> Sections:
    ranges: dict[str, list[tuple[int, int]]] = {"required": [], "preferred": [], "ignore": []}
    current: str | None = None
    cur_start = 0
    pos = 0
    detected = False
    for line in text.split("\n"):
        kind = _kind(line)
        if kind is not None:
            if current in ranges:
                ranges[current].append((cur_start, pos))
            current, cur_start = kind, pos
            detected = detected or kind in ("required", "preferred")
        pos += len(line) + 1
    if current in ranges:
        ranges[current].append((cur_start, len(text)))
    return Sections(ranges["required"], ranges["preferred"], ranges["ignore"], detected)
