"""Detect job-shaped blocks under unknown headings (plans 19a, 19a2). Pure; never raises."""

import re

from app.parsing.sections import _CID, _EDGE, _heading_map
from app.rewrite import config
from app.rewrite.header import find_range
from app.rewrite.promote_blocks import candidate_blocks
from app.rewrite.promote_rules import evaluate, heading_denied
from app.rewrite.promote_types import SKIP_NO_BULLETS, SKIP_TOO_MANY, Block, Line, Promotions, Zone
from app.rewrite.spans import bullet_prefix
from app.schemas import ParsedDocument, Section

__all__ = ["Block", "Promotions", "Zone", "find_promotions"]

_Z2_KINDS = frozenset({"skills", "education", "certifications", "projects", "summary", "other"})
_BAD_CHARS = re.compile(r"[\d@,:]")


def _known(heading: str) -> bool:
    norm = re.sub(r"\s+", " ", _EDGE.sub("", _CID.sub("", heading).strip()).lower())
    words = norm.split(" ")
    glyph = len(words) >= 2 and len(words[0]) == 1
    return norm in _heading_map() or (glyph and " ".join(words[1:]) in _heading_map())


def _virtual_heading(text: str, ln: Line) -> bool:
    seg = text[ln[0] : ln[1]].strip()
    words = seg.split()
    if not 1 <= len(words) <= 5 or _BAD_CHARS.search(seg) or seg.endswith("."):
        return False
    if bullet_prefix(seg) or find_range(text, *ln) is not None or _known(seg):
        return False
    for w in words:
        letters = re.sub(r"[^A-Za-z]", "", w)
        if len(letters) > 3 and not w[:1].isupper():
            return False
    return True


def _eval_zone(
    doc: ParsedDocument, idx: int, heading: Line | None, start: int, end: int, z1: bool
) -> tuple[Zone | None, set[str]]:
    multi = doc.layout is not None and doc.layout.column_count > 1
    unmarked = doc.source_type in ("docx", "pdf")
    cands = candidate_blocks(doc.text, start, end)
    good: list[Block] = []
    codes: set[str] = set()
    for header, body in cands:
        ok, code = evaluate(doc.text, header, body, z1=z1, multi_column=multi, unmarked_ok=unmarked)
        if ok:
            good.append(Block(header, body))
        elif code:
            codes.add(code)
    if len(good) > config.PROMOTE_MAX_BLOCKS:
        return None, codes | {SKIP_TOO_MANY}
    if not good:
        return None, codes if z1 else set()
    return Zone(idx, heading, start, end, tuple(good)), codes


def _z1_end(doc: ParsedDocument, sec: Section, start: int) -> int:
    """Stop a Z1 zone before any denied virtual sub-heading (e.g. 'Open Source Projects')."""
    text = doc.text
    lines: list[Line] = []
    pos = start
    while pos <= sec.end:
        nl = text.find("\n", pos, sec.end)
        stop = sec.end if nl < 0 else nl
        lines.append((pos, stop))
        if nl < 0:
            break
        pos = nl + 1
    for i in range(1, len(lines)):
        seg = text[lines[i][0] : lines[i][1]].strip()
        if not seg:
            continue
        prev_blank = not text[lines[i - 1][0] : lines[i - 1][1]].strip()
        if prev_blank and _virtual_heading(text, lines[i]) and heading_denied(seg):
            return lines[i][0]
    return sec.end


def _z1(doc: ParsedDocument, idx: int, sec: Section) -> tuple[Zone | None, set[str]]:
    lines = list(_first_lines(doc.text, sec))
    if not lines:
        return None, set()
    end = _z1_end(doc, sec, lines[0][1])
    zone, codes = _eval_zone(doc, idx, None, lines[0][1], end, True)
    if heading_denied(sec.heading or ""):
        return None, codes - {SKIP_NO_BULLETS}  # R5: never promoted
    return zone, codes


def _first_lines(text: str, sec: Section) -> list[Line]:
    pos = sec.start
    while pos < sec.end:
        nl = text.find("\n", pos, sec.end)
        stop = sec.end if nl < 0 else nl
        if text[pos:stop].strip():
            return [(pos, stop)]
        if nl < 0:
            break
        pos = nl + 1
    return []


def _z2(doc: ParsedDocument, idx: int, sec: Section) -> tuple[list[Zone], set[str]]:
    text = doc.text
    lines: list[Line] = []
    pos = sec.start
    while pos <= sec.end:
        nl = text.find("\n", pos, sec.end)
        stop = sec.end if nl < 0 else nl
        lines.append((pos, stop))
        if nl < 0:
            break
        pos = nl + 1
    spaced = doc.source_type != "text"

    def _blank_ok(i: int) -> bool:
        if not text[lines[i - 1][0] : lines[i - 1][1]].strip():
            return True
        words = text[lines[i][0] : lines[i][1]].lower().split()
        return spaced and set(words) <= config.PROMOTE_SPACED_HEADING_WORDS

    cands = [
        lines[i]
        for i in range(1, len(lines))
        if text[lines[i][0] : lines[i][1]].strip()
        and _blank_ok(i)
        and _virtual_heading(text, lines[i])
    ]
    zones: list[Zone] = []
    codes: set[str] = set()
    end = sec.end
    for ln in reversed(cands):
        if heading_denied(text[ln[0] : ln[1]]):
            end = ln[0]  # a denied heading still bounds the previous zone
            continue
        zone, zc = _eval_zone(doc, idx, ln, ln[1], end, False)
        codes |= zc
        if zone is not None:
            zones.append(zone)
            end = ln[0]
    return zones[::-1], codes


def _find(doc: ParsedDocument) -> Promotions:
    if "column_order_uncertain" in doc.warnings:
        return Promotions((), ())
    zones: list[Zone] = []
    codes: set[str] = set()
    for idx, sec in enumerate(doc.sections):
        z1_eligible = (
            sec.kind == "other"
            and sec.heading is not None
            and (not _known(sec.heading) or not heading_denied(sec.heading))
        )
        if z1_eligible:
            z, c = _z1(doc, idx, sec)
            zones += [z] if z else []
            codes |= c
        if sec.kind in _Z2_KINDS and not z1_eligible:
            zs, c = _z2(doc, idx, sec)
            zones += zs
            codes |= c
    return Promotions(tuple(zones), tuple(sorted(codes)))


def find_promotions(doc: ParsedDocument) -> Promotions:
    """Promotable job blocks of `doc`, plus skip codes for doubtful ones. Never raises."""
    try:
        return _find(doc)
    except Exception:  # noqa: BLE001 - odd input must never break the generator
        return Promotions((), ())
