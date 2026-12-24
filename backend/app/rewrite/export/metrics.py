"""Single source of truth for the exported layout geometry + a conservative page estimator.

`LayoutSpec` feeds BOTH exporters (docx.py, pdf.py) and `estimate_pages` (plan 17c), so the
estimate can never drift from what is written. Specs are code constants: the density is chosen
by the caller from an accepted change, never read from a stored draft, and the hard floors
(ATS legibility) are enforced at construction time.
"""

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.rewrite.export.layout import Block

Density = Literal["normal", "compact"]
Format = Literal["docx", "pdf"]

PAGES_MM = {"A4": (210.0, 297.0), "LETTER": (215.9, 279.4)}
MIN_BODY_PT = 10.0  # formatting.font_size passes from 10 to 12 pt
MIN_MARGIN_MM = 12.7  # half an inch
PT_PER_MM = 72 / 25.4
_DATA = Path(__file__).parent / "data" / "helvetica_widths.json"


@dataclass(frozen=True)
class LayoutSpec:
    density: Density
    margin_mm: float
    body_pt: float
    name_pt: float = 16
    heading_pt: float = 12
    leading: float = 1.25  # line height relative to the font size
    space_after_pt: float = 2  # name and heading
    para_after_pt: float = 2  # every other non-bullet block
    bullet_after_pt: float = 2
    heading_before_pt: float = 10
    bullet_indent_pt: float = 12
    bullet_prefix: str = ""
    frame_padding_pt: float = 0  # reportlab frames pad every side by 6 pt; Word does not

    def __post_init__(self) -> None:
        if self.body_pt < MIN_BODY_PT or self.margin_mm < MIN_MARGIN_MM:
            raise ValueError("layout below the ATS floor (10 pt body, 12.7 mm margins)")


SPECS: dict[tuple[str, str], LayoutSpec] = {
    ("docx", "normal"): LayoutSpec("normal", 20, 11, bullet_indent_pt=18),
    ("docx", "compact"): LayoutSpec("compact", 15, 10.5, heading_before_pt=6, bullet_indent_pt=18),
    ("pdf", "normal"): LayoutSpec(
        "normal", 20, 10.5, para_after_pt=0, bullet_after_pt=1, bullet_prefix="- ",
        frame_padding_pt=6,
    ),
    ("pdf", "compact"): LayoutSpec(
        "compact", 15, 10, para_after_pt=0, bullet_after_pt=1, heading_before_pt=6,
        bullet_prefix="- ", frame_padding_pt=6,
    ),
}  # fmt: skip


def get_spec(fmt: Format, density: str = "normal") -> LayoutSpec:
    """Unknown densities fall back to normal: only the code-defined table is trusted."""
    return SPECS.get((fmt, density)) or SPECS[(fmt, "normal")]


class PageEstimate(BaseModel):
    pages: int
    fill_last: float
    lines: int


@lru_cache(maxsize=1)
def _widths() -> tuple[list[int], list[int]]:
    raw = json.loads(_DATA.read_text(encoding="utf-8"))
    return raw["regular"], raw["bold"]


def text_width(s: str, bold: bool, pt: float) -> float:
    """Helvetica AFM width in points; anything outside ASCII 32..126 counts as `M`."""
    table = _widths()[1 if bold else 0]
    m = table[ord("M") - 32]
    total = sum(table[ord(c) - 32] if " " <= c <= "~" else m for c in s)
    return total * pt / 1000


def _count_lines(text: str, bold: bool, pt: float, avail: float) -> int:
    space = text_width(" ", bold, pt)
    lines, cur = 1, 0.0
    for word in text.split():
        w = text_width(word, bold, pt)
        if cur and cur + space + w <= avail:
            cur += space + w
        elif not cur and w <= avail:
            cur = w
        elif not cur:  # a word wider than a whole line is broken across lines
            lines += math.ceil(w / avail) - 1
            cur = w % avail or avail
        else:
            lines += 1
            cur = 0.0
            if w <= avail:
                cur = w
            else:
                lines += math.ceil(w / avail) - 1
                cur = w % avail or avail
    return lines


def _metrics(b: Block, spec: LayoutSpec) -> tuple[float, bool, float, float, float]:
    """(font pt, bold, indent pt, space before, space after)."""
    if b.kind == "name":
        return spec.name_pt, True, 0, 0, spec.space_after_pt
    if b.kind == "heading":
        return spec.heading_pt, True, 0, spec.heading_before_pt, spec.space_after_pt
    if b.kind == "bullet":
        return spec.body_pt, False, spec.bullet_indent_pt, 0, spec.bullet_after_pt
    return spec.body_pt, b.kind == "title", 0, 0, spec.para_after_pt


def estimate_pages(blocks: list[Block], spec: LayoutSpec, page_size: str = "A4") -> PageEstimate:
    """Greedy upper-bound estimate (Helvetica is wider than Calibri). Pure and deterministic."""
    w_mm, h_mm = PAGES_MM.get(page_size, PAGES_MM["A4"])
    pad = 2 * spec.frame_padding_pt
    width = (w_mm - 2 * spec.margin_mm) * PT_PER_MM - pad
    height = (h_mm - 2 * spec.margin_mm) * PT_PER_MM - pad
    prepared: list[tuple[int, float, float, float, bool]] = []
    for b in blocks:
        pt, bold, indent, before, after = _metrics(b, spec)
        text = spec.bullet_prefix + b.text if b.kind == "bullet" else b.text
        n = _count_lines(text, bold, pt, max(width - indent, pt))
        prepared.append((n, pt * spec.leading, before, after, b.kind in ("heading", "title")))
    pages, y, prev_after, total = 1, 0.0, 0.0, 0
    for i, (n, line_h, before, after, keep) in enumerate(prepared):
        total += n
        gap = max(before, prev_after) if y > 0 else 0.0
        need = gap + line_h
        if keep and i + 1 < len(prepared):
            nn, nlh, nb, _, _ = prepared[i + 1]
            need += max(after, nb) + nlh if nn else 0
        if y > 0 and y + need > height:
            pages, y, gap = pages + 1, 0.0, 0.0
        y += gap
        for k in range(n):
            tail = after if k == n - 1 else 0.0  # the frame also needs the closing space to fit
            if y > 0 and y + line_h + tail > height:
                pages, y = pages + 1, 0.0
            y += line_h
        prev_after = after
    return PageEstimate(pages=pages, fill_last=min(1.0, y / height), lines=total)
