"""Result types of the promotion detector (plan 19a)."""

from dataclasses import dataclass

Line = tuple[int, int]

SKIP_NO_BULLETS = "promote_skip_no_bullets"
SKIP_DATES_ONLY = "promote_skip_dates_only"
SKIP_EDUCATION_LIKE = "promote_skip_education_like"
SKIP_COLUMNS = "promote_skip_columns"
SKIP_TOO_MANY = "promote_skip_too_many"


@dataclass(frozen=True)
class Block:
    """One candidate job: header lines and body lines (absolute offsets)."""

    header: tuple[Line, ...]
    body: tuple[Line, ...]


@dataclass(frozen=True)
class Zone:
    section_index: int
    heading: Line | None  # virtual heading line (Z2); None when the section heading (Z1)
    start: int
    end: int
    blocks: tuple[Block, ...]  # promoted blocks only, in document order


@dataclass(frozen=True)
class Promotions:
    zones: tuple[Zone, ...]
    skipped: tuple[str, ...]  # sorted, unique skip codes
