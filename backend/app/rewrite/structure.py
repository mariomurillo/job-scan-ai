"""ParsedDocument -> ResumeModel (plan 16b): every element carries a source span."""

import hashlib
import re

from app.rewrite.entries import build_entries
from app.rewrite.facts import extract_facts
from app.rewrite.lines import iter_lines, split_sentences
from app.rewrite.spans import SpanBuilder, bullet_prefix
from app.schemas import ParsedDocument, ResumeModel, Section, SpanId
from app.schemas.rewrite import SpanKind

_CONTACT_SIGNAL = re.compile(r"@|https?://|www\.|linkedin|github\.com|\d", re.I)
_PIECE_SEP = re.compile(r"\s*[|\u00b7\u2022]\s*")
_LABEL = re.compile(r"^([A-Za-z][\w &/+-]{0,40}):\s+")
_SKILL_SEP = re.compile(r"\s*[,;|\u2022\u00b7]\s*")


def _body_start(text: str, sec: Section) -> int:
    """Offset after the heading line (or the section start when it has no heading)."""
    if sec.heading is None:
        return sec.start
    nl = text.find("\n", sec.start, sec.end)
    return sec.end if nl < 0 else nl + 1


def _lines(text: str, start: int, end: int) -> list[tuple[int, int]]:
    return [ln for ln in iter_lines(text, start, end) if text[ln[0] : ln[1]].strip()]


def _split(
    b: SpanBuilder, a: int, e: int, sep: re.Pattern[str], kind: SpanKind, si: int
) -> list[SpanId]:
    out: list[SpanId] = []
    pos = a
    for m in list(sep.finditer(b.text, a, e)) + [None]:
        stop = m.start() if m else e
        sid = b.add(pos, stop, kind, si)
        if sid:
            out.append(sid)
        pos = m.end() if m else e
    return out


def _header(b: SpanBuilder, start: int, end: int, si: int) -> list[SpanId]:
    out: list[SpanId] = []
    for n, (a, e) in enumerate(_lines(b.text, start, end)):
        line = b.text[a:e]
        signal = bool(_CONTACT_SIGNAL.search(line))
        if n == 0 and not signal and len(line.split()) <= 6:
            sid = b.add(a, e, "name", si)
            out += [sid] if sid else []
        elif n == 1 and not signal and len(line.split()) <= 12 and not out[1:]:
            sid = b.add(a, e, "headline", si)
            out += [sid] if sid else []
        else:
            out += _split(b, a, e, _PIECE_SEP, "contact", si)
    return out


def _summary(b: SpanBuilder, start: int, end: int, si: int) -> list[SpanId]:
    ids: list[SpanId] = []
    block: list[tuple[int, int]] = []

    def flush() -> None:
        if block:
            for s, e in split_sentences(b.text, block[0][0], block[-1][1]):
                sid = b.add(s, e, "summary_sentence", si)
                if sid:
                    ids.append(sid)
            block.clear()

    prev_end: int | None = None
    for ln in _lines(b.text, start, end):
        if prev_end is not None and b.text.count("\n", prev_end, ln[0]) > 1:
            flush()
        block.append(ln)
        prev_end = ln[1]
    flush()
    return ids


def _skills(b: SpanBuilder, start: int, end: int, si: int, other: list[SpanId]) -> list[SpanId]:
    out: list[SpanId] = []
    for a, e in _lines(b.text, start, end):
        a += bullet_prefix(b.text[a:e].lstrip()) + len(b.text[a:e]) - len(b.text[a:e].lstrip())
        m = _LABEL.match(b.text[a:e])
        if m:
            sid = b.add(a, a + m.end(1), "other_line", si)
            other += [sid] if sid else []
            a += m.end()
        out += _split(b, a, e, _SKILL_SEP, "skill_item", si)
    return out


def _plain_lines(b: SpanBuilder, start: int, end: int, si: int, kind: SpanKind) -> list[SpanId]:
    out: list[SpanId] = []
    for a, e in _lines(b.text, start, end):
        seg = b.text[a:e]
        a += len(seg) - len(seg.lstrip()) + bullet_prefix(seg.lstrip())
        sid = b.add(a, e, kind, si)
        out += [sid] if sid else []
    return out


def _fill(b: SpanBuilder, model: ResumeModel, si: int, sec: Section) -> None:
    start, end = _body_start(b.text, sec), sec.end
    if sec.heading is not None:
        b.add(sec.start, start, "heading", si)
    if sec.kind == "contact":
        model.header += _header(b, start, end, si)
    elif sec.kind == "summary":
        model.summary += _summary(b, start, end, si)
    elif sec.kind == "experience":
        entries, loose = build_entries(b, start, end, si)
        model.experience += entries
        model.unassigned += loose
    elif sec.kind == "skills":
        model.skills += _skills(b, start, end, si, [])
    elif sec.kind == "education":
        model.education += _plain_lines(b, start, end, si, "education_line")
    elif sec.kind == "certifications":
        model.certifications += _plain_lines(b, start, end, si, "cert_line")
    elif sec.kind == "projects":
        model.projects += _plain_lines(b, start, end, si, "project_line")
    else:
        ids = _plain_lines(b, start, end, si, "other_line")
        model.other.append((sec.heading or "", ids))


def build_resume_model(doc: ParsedDocument) -> ResumeModel:
    text = doc.text
    b = SpanBuilder(text)
    model = ResumeModel(source_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest())
    sections = doc.sections or [Section(kind="other", heading=None, start=0, end=len(text))]
    for si, sec in enumerate(sections):
        _fill(b, model, si, sec)
    covered = bytearray(len(text))
    for sp in b.spans.values():
        covered[sp.start : sp.end] = b"\x01" * (sp.end - sp.start)
    # lines no span touches (outside any section, or dropped) are unassigned
    for a, e in _lines(text, 0, len(text)):
        if not any(covered[a:e]):
            sid = b.add(a, e, "other_line", max(len(sections) - 1, 0))
            if sid:
                model.unassigned.append(sid)
    model.spans = b.spans
    unassigned = set(model.unassigned)
    total = sum(1 for c in text if not c.isspace())
    good = sum(
        1
        for sid, sp in b.spans.items()
        if sid not in unassigned
        for c in sp.text
        if not c.isspace()
    )
    model.coverage = round(good / total, 4) if total else 0.0
    model.facts = extract_facts(text, b.spans)
    return model
