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
    meta_pt: float = 10.0
    name_pt: float = 16.0
    heading_pt: float = 11.0
    leading: float = 1.15  # line height relative to the font size
    space_after_pt: float = 2.5  # name, contact, and heading
    para_after_pt: float = 1.5  # every other non-bullet block
    bullet_after_pt: float = 1.5
    heading_before_pt: float = 7.0
    entry_before_pt: float = 4.5
    entry_after_pt: float = 1.5
    tech_before_pt: float = 0.5
    tech_after_pt: float = 2.5
    bullet_indent_pt: float = 12.0
    bullet_prefix: str = ""
    frame_padding_pt: float = 0.0  # reportlab frames pad every side by 6 pt; Word does not

    def __post_init__(self) -> None:
        if self.body_pt < MIN_BODY_PT or self.margin_mm < MIN_MARGIN_MM:
            raise ValueError("layout below the ATS floor (10 pt body, 12.7 mm margins)")


SPECS: dict[tuple[str, str], LayoutSpec] = {
    ("docx", "normal"): LayoutSpec(
        "normal",
        margin_mm=15.0,
        body_pt=10.5,
        meta_pt=10.0,
        name_pt=16.0,
        heading_pt=11.0,
        leading=1.15,
        space_after_pt=2.5,
        para_after_pt=1.5,
        bullet_after_pt=1.5,
        heading_before_pt=7.0,
        entry_before_pt=4.5,
        entry_after_pt=1.5,
        tech_before_pt=0.5,
        tech_after_pt=2.5,
        bullet_indent_pt=18.0,
    ),
    ("docx", "compact"): LayoutSpec(
        "compact",
        margin_mm=12.7,
        body_pt=10.0,
        meta_pt=9.5,
        name_pt=15.0,
        heading_pt=10.5,
        leading=1.10,
        space_after_pt=2.0,
        para_after_pt=1.0,
        bullet_after_pt=1.0,
        heading_before_pt=5.0,
        entry_before_pt=3.5,
        entry_after_pt=1.0,
        tech_before_pt=0.5,
        tech_after_pt=2.0,
        bullet_indent_pt=18.0,
    ),
    ("pdf", "normal"): LayoutSpec(
        "normal",
        margin_mm=15.0,
        body_pt=10.5,
        meta_pt=10.0,
        name_pt=15.5,
        heading_pt=11.0,
        leading=1.18,
        space_after_pt=2.5,
        para_after_pt=1.5,
        bullet_after_pt=1.5,
        heading_before_pt=7.0,
        entry_before_pt=4.5,
        entry_after_pt=1.5,
        tech_before_pt=0.5,
        tech_after_pt=2.5,
        bullet_indent_pt=12.0,
        bullet_prefix="- ",
        frame_padding_pt=6.0,
    ),
    ("pdf", "compact"): LayoutSpec(
        "compact",
        margin_mm=12.7,
        body_pt=10.0,
        meta_pt=9.5,
        name_pt=14.5,
        heading_pt=10.5,
        leading=1.12,
        space_after_pt=2.0,
        para_after_pt=1.0,
        bullet_after_pt=1.0,
        heading_before_pt=5.0,
        entry_before_pt=3.5,
        entry_after_pt=1.0,
        tech_before_pt=0.5,
        tech_after_pt=2.0,
        bullet_indent_pt=12.0,
        bullet_prefix="- ",
        frame_padding_pt=6.0,
    ),
}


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


def _count_lines_weighted(words: list[tuple[str, bool]], pt: float, avail: float) -> int:
    lines, cur = 1, 0.0
    for word, bold in words:
        space = text_width(" ", bold, pt)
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


def _count_lines(text: str, bold: bool, pt: float, avail: float) -> int:
    return _count_lines_weighted([(w, bold) for w in text.split()], pt, avail)


def _metrics(b: Block, spec: LayoutSpec) -> tuple[float, bool, float, float, float]:
    """(font pt, bold, indent pt, space before, space after)."""
    if b.kind == "name":
        return spec.name_pt, True, 0.0, 0.0, spec.space_after_pt
    if b.kind == "headline":
        return spec.body_pt, True, 0.0, 0.0, spec.para_after_pt
    if b.kind == "contact":
        return spec.meta_pt, False, 0.0, 0.0, spec.space_after_pt
    if b.kind == "heading":
        return spec.heading_pt, True, 0.0, spec.heading_before_pt, spec.space_after_pt
    if b.kind == "entry_header":
        return spec.body_pt, True, 0.0, spec.entry_before_pt, spec.entry_after_pt
    if b.kind == "tech_stack":
        return spec.meta_pt, False, 0.0, spec.tech_before_pt, spec.tech_after_pt
    if b.kind == "skill_group":
        return spec.body_pt, False, 0.0, 0.0, spec.para_after_pt
    if b.kind == "bullet":
        return spec.body_pt, False, spec.bullet_indent_pt, 0.0, spec.bullet_after_pt
    return spec.body_pt, b.kind == "title", 0.0, 0.0, spec.para_after_pt


def _block_lines(b: Block, spec: LayoutSpec, pt: float, bold: bool, avail: float) -> int:
    if b.kind == "entry_header":
        left = (
            f"{b.text} \u2014 {b.secondary}" if b.text and b.secondary else (b.text or b.secondary)
        )
        if b.right:
            left_w = text_width(left, True, spec.body_pt)
            right_w = text_width(b.right, False, spec.meta_pt)
            if left_w + 18.0 + right_w <= avail:
                return 1
            return _count_lines(left, True, spec.body_pt, avail) + _count_lines(
                b.right, False, spec.meta_pt, avail
            )
        return _count_lines(left, True, spec.body_pt, avail)
    if b.kind == "tech_stack":
        if b.secondary:
            words = [(w, True) for w in f"{b.text}:".split()] + [
                (w, False) for w in b.secondary.split()
            ]
            return _count_lines_weighted(words, pt, avail)
        return _count_lines(b.text, False, pt, avail)
    if b.kind == "skill_group":
        if b.secondary:
            words = [(w, True) for w in f"{b.text}:".split()] + [
                (w, False) for w in b.secondary.split()
            ]
            return _count_lines_weighted(words, pt, avail)
        return _count_lines(b.text, True, pt, avail)
    text = spec.bullet_prefix + b.text if b.kind == "bullet" else b.text
    return _count_lines(text, bold, pt, avail)


def estimate_pages(blocks: list[Block], spec: LayoutSpec, page_size: str = "A4") -> PageEstimate:
    """Greedy upper-bound estimate (Helvetica is wider than Calibri). Pure and deterministic."""
    w_mm, h_mm = PAGES_MM.get(page_size, PAGES_MM["A4"])
    pad = 2 * spec.frame_padding_pt
    width = (w_mm - 2 * spec.margin_mm) * PT_PER_MM - pad
    height = (h_mm - 2 * spec.margin_mm) * PT_PER_MM - pad
    prepared: list[tuple[int, float, float, float, bool]] = []
    for b in blocks:
        pt, bold, indent, before, after = _metrics(b, spec)
        avail = max(width - indent, pt)
        n = _block_lines(b, spec, pt, bold, avail)
        keep = b.kind in ("heading", "entry_header", "title")
        prepared.append((n, pt * spec.leading, before, after, keep))
    pages, y, prev_after, total = 1, 0.0, 0.0, 0
    for i, (n, line_h, before, after, keep) in enumerate(prepared):
        total += n
        gap = max(before, prev_after) if y > 0 else 0.0
        need = gap + line_h
        if keep:
            # Headings and entry headers can form a chain. Reserve the following
            # paragraph too, as ReportLab's KeepTogether does.
            need += (n - 1) * line_h
            end, trailing = i, after
            while end + 1 < len(prepared) and prepared[end][4]:
                end += 1
                nn, nlh, nb, trailing_after, _ = prepared[end]
                need += max(trailing, nb) + nn * nlh
                trailing = trailing_after
            need += trailing
        if y > 0 and y + need > height and need - gap <= height:
            pages, y, gap = pages + 1, 0.0, 0.0
        y += gap
        for k in range(n):
            tail = after if k == n - 1 else 0.0  # the frame also needs the closing space to fit
            if y > 0 and y + line_h + tail > height:
                pages, y = pages + 1, 0.0
            y += line_h
        prev_after = after
    return PageEstimate(pages=pages, fill_last=min(1.0, y / height), lines=total)
