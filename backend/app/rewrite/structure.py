"""ParsedDocument -> ResumeModel (plan 16b): every element carries a source span."""

import hashlib
import re

from app.checks.dates import date_ranges, find_dates
from app.nlp.education import detect_education
from app.nlp.taxonomy import load_taxonomy
from app.rewrite import config
from app.rewrite.entries import add_entry, build_entries
from app.rewrite.facts import extract_facts
from app.rewrite.lines import iter_lines, split_sentences
from app.rewrite.normalize import squash
from app.rewrite.promote import Zone, find_promotions
from app.rewrite.spans import SpanBuilder, bullet_prefix
from app.schemas import ExperienceEntry, ParsedDocument, ResumeModel, Section, SpanId
from app.schemas.rewrite import SpanKind

_CONTACT_SIGNAL = re.compile(r"@|https?://|www\.|linkedin|github\.com|\d", re.I)
_PIECE_SEP = re.compile(r"\s*[|\u00b7\u2022]\s*")
_LABEL = re.compile(r"^([A-Za-z][\w &/+,-]{0,45}):(?:\s+|$)")
_SKILL_SEP = re.compile(r"\s*[,;|\u2022\u00b7]\s*")
_SKILL_TRAILING_SEP = re.compile(r"[,;|\u2022\u00b7:]\s*$")
_TRAILING_ACRONYM = re.compile(r"^(?P<base>.+?)\s+\([A-Za-z0-9+/.-]{2,10}\)$")
_DANGLING_TAIL = re.compile(r"(?:\b(?:and|or|of|for|in|with)|[&/-])$", re.I)
_LEADING_CONN = re.compile(r"^(?:and|or)\b", re.I)
_INLINE_CERT_RE = re.compile(r"\b(?:certification|certificate|certified\s+professional)\b", re.I)
_TRAINING_TITLE_RE = re.compile(
    r"\b(?:instructor|trainer|lecturer|facilitator|workshop\s+lead)\b", re.I
)
_ENG_TITLE_RE = re.compile(r"\b(?:engineer|developer|architect|manager|director|cto|vp)\b", re.I)
_TRAINING_BULLET_RE = re.compile(
    r"\b(?:course|courses|training|students|workshop|bootcamp|curriculum)\b", re.I
)
COMPOUND_SKILL_PHRASES: frozenset[str] = frozenset(
    {
        "relational database",
        "relational databases",
        "design patterns",
        "data modeling",
        "artificial intelligence",
        "object-oriented programming",
        "distributed systems",
        "event-driven architecture",
        "clean architecture",
        "domain-driven design",
        "continuous integration",
        "continuous delivery",
        "restful web services",
        "rest apis",
        "unit testing",
        "system design",
        "exception handling",
        "asynchronous processing",
        "relational schema design",
        "sql query optimization",
        "technical leadership",
        "pair programming",
        "performance analysis",
        "production support",
        "automated testing",
        "integration testing",
        "version control",
        "continuous improvement",
        "root-cause analysis",
        "cloud computing",
        "full stack development",
        "software architecture",
        "distributed architecture",
    }
)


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


def _raw_pieces(text: str, a: int, e: int, sep: re.Pattern[str]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    pos = a
    depth = 0
    cursor = a
    for m in sep.finditer(text, a, e):
        for ch in text[cursor : m.start()]:
            if ch == "(":
                depth += 1
            elif ch == ")" and depth > 0:
                depth -= 1
        cursor = m.end()
        if depth > 0:
            continue
        s, t = pos, m.start()
        while s < t and text[s].isspace():
            s += 1
        while t > s and text[t - 1].isspace():
            t -= 1
        if s < t:
            out.append((s, t))
        pos = m.end()
    s, t = pos, e
    while s < t and text[s].isspace():
        s += 1
    while t > s and text[t - 1].isspace():
        t -= 1
    if s < t:
        out.append((s, t))
    return out


def _has_open_paren(text: str, piece: tuple[int, int]) -> bool:
    frag = squash(text[piece[0] : piece[1]])
    return frag.count("(") > frag.count(")")


def _should_join_skill(text: str, prev_piece: tuple[int, int], next_piece: tuple[int, int]) -> bool:
    tail_frag = squash(text[prev_piece[0] : prev_piece[1]])
    head_frag = squash(text[next_piece[0] : next_piece[1]])
    if not tail_frag or not head_frag:
        return False
    if tail_frag.count("(") > tail_frag.count(")"):
        return True
    if tail_frag.endswith("-") and head_frag[0].isalpha():
        return True
    if _DANGLING_TAIL.search(tail_frag) or _LEADING_CONN.search(head_frag):
        return True
    if head_frag[0].islower() and len(tail_frag.split()) <= 3 and len(head_frag.split()) <= 3:
        return True
    cand = squash(f"{tail_frag} {head_frag}")
    if cand.lower() in COMPOUND_SKILL_PHRASES:
        return True
    matcher = load_taxonomy().matcher
    hits = matcher.find(cand)
    if len(hits) == 1 and hits[0].start == 0 and hits[0].end == len(cand):
        return True
    m_acr = _TRAILING_ACRONYM.match(cand)
    if m_acr:
        base = m_acr.group("base").strip()
        bhits = matcher.find(base)
        if len(bhits) == 1 and bhits[0].start == 0 and bhits[0].end == len(base):
            return True
    return False


def _skills(b: SpanBuilder, start: int, end: int, si: int) -> list[SpanId]:
    out: list[SpanId] = []
    text = b.text
    pending: tuple[int, int] | None = None
    prev_line_end: int | None = None

    def flush_pending() -> None:
        nonlocal pending
        if pending is not None:
            sid = b.add(pending[0], pending[1], "skill_item", si)
            if sid:
                out.append(sid)
            pending = None

    for a, e in _lines(text, start, end):
        blank_before = prev_line_end is not None and text.count("\n", prev_line_end, a) > 1
        seg = text[a:e]
        lead = len(seg) - len(seg.lstrip())
        pre = bullet_prefix(seg.lstrip())
        la = a + lead + pre
        m = _LABEL.match(text[la:e])
        if blank_before or pre > 0 or m is not None:
            flush_pending()
        if m is not None:
            lsid = b.add(la, la + m.end(1), "skill_group_label", si)
            if lsid:
                out.append(lsid)
            content_a = la + m.end()
        else:
            content_a = la
        pieces = _raw_pieces(text, content_a, e, _SKILL_SEP) if content_a < e else []
        if pending is not None:
            if pieces and _should_join_skill(text, pending, pieces[0]):
                pieces[0] = (pending[0], pieces[0][1])
                pending = None
                while len(pieces) > 1 and _has_open_paren(text, pieces[0]):
                    pieces[0] = (pieces[0][0], pieces[1][1])
                    del pieces[1]
            else:
                flush_pending()
        if pieces:
            has_trailing_sep = bool(_SKILL_TRAILING_SEP.search(text[content_a:e]))
            keep_pending = (not has_trailing_sep) or _has_open_paren(text, pieces[-1])
            emit = pieces[:-1] if keep_pending else pieces
            for ps, pe in emit:
                sid = b.add(ps, pe, "skill_item", si)
                if sid:
                    out.append(sid)
            if keep_pending:
                pending = pieces[-1]
        prev_line_end = e
    flush_pending()
    return out


def _is_date_only_line(seg: str) -> bool:
    hits = find_dates(seg)
    if not hits:
        return False
    rem = seg
    for h in reversed(hits):
        rem = rem[: h.start] + rem[h.end :]
    return sum(c.isalpha() for c in rem) < 3


def _education(b: SpanBuilder, model: ResumeModel, start: int, end: int, si: int) -> None:
    """Parse Education lines, extracting inline Issuer — Certification sub-blocks to certs."""
    lines = _lines(b.text, start, end)
    i = 0
    while i < len(lines):
        a, e = lines[i]
        seg = b.text[a:e]
        la = a + len(seg) - len(seg.lstrip()) + bullet_prefix(seg.lstrip())
        clean_seg = b.text[la:e].strip()
        if (
            _INLINE_CERT_RE.search(clean_seg)
            and detect_education(clean_seg).required_level == "none"
        ):
            blk_start = la
            blk_end = e
            j = i + 1
            seen_detail = False
            while j < len(lines) and (j - i) <= 2:
                na, ne = lines[j]
                nseg = b.text[na:ne].strip()
                if seen_detail and _INLINE_CERT_RE.search(nseg):
                    break
                if re.search(r"[\u2013\u2014]|\b(?:certification|certificate)\b", nseg, re.I):
                    break
                if detect_education(nseg).required_level != "none" or re.search(
                    r"\b(?:university|college)\b", nseg, re.I
                ):
                    break
                blank = b.text.count("\n", lines[j - 1][1], na) > 1
                if blank and seen_detail:
                    break
                if not _is_date_only_line(nseg):
                    seen_detail = True
                blk_end = ne
                j += 1
            sid = b.add(blk_start, blk_end, "cert_line", si)
            if sid:
                model.certifications.append(sid)
                model.section_overrides[sid] = "certifications"
            i = j
            continue
        sid = b.add(la, e, "education_line", si)
        if sid:
            model.education.append(sid)
        i += 1


def _plain_lines(b: SpanBuilder, start: int, end: int, si: int, kind: SpanKind) -> list[SpanId]:
    out: list[SpanId] = []
    for a, e in _lines(b.text, start, end):
        seg = b.text[a:e]
        a += len(seg) - len(seg.lstrip()) + bullet_prefix(seg.lstrip())
        sid = b.add(a, e, kind, si)
        out += [sid] if sid else []
    return out


def _fill_range(
    b: SpanBuilder, model: ResumeModel, si: int, sec: Section, start: int, end: int
) -> None:
    if start >= end:
        return
    if sec.kind == "contact":
        model.header += _header(b, start, end, si)
    elif sec.kind == "summary":
        model.summary += _summary(b, start, end, si)
    elif sec.kind == "experience":
        first = sum(1 for e in model.experience if not e.promoted) + 1
        entries, loose = build_entries(b, start, end, si, first_n=first)
        model.experience += entries
        model.unassigned += loose
    elif sec.kind == "skills":
        model.skills += _skills(b, start, end, si)
    elif sec.kind == "education":
        _education(b, model, start, end, si)
    elif sec.kind == "certifications":
        model.certifications += _plain_lines(b, start, end, si, "cert_line")
    elif sec.kind == "projects":
        model.projects += _plain_lines(b, start, end, si, "project_line")
    else:
        ids = _plain_lines(b, start, end, si, "other_line")
        model.other.append((sec.heading or "", ids))


def _entry_ids(e: ExperienceEntry) -> list[SpanId]:
    own = [e.title, e.company, e.dates, e.location]
    return [x for x in own if x] + e.other + e.bullets + e.tech_stack


def _reclassify_short_training(b: SpanBuilder, model: ResumeModel) -> None:
    """Move 1-3 month overlapping instructor/training engagements into certifications."""
    if len(model.experience) < 2:
        return
    entry_ranges: dict[str, list[tuple[int, int]]] = {}
    candidates: dict[str, tuple[int, int]] = {}
    for e in model.experience:
        if e.dates and e.dates in b.spans:
            rngs = date_ranges(squash(b.spans[e.dates].text))
            if rngs:
                entry_ranges[e.id] = rngs
        if not e.dates or e.id not in entry_ranges or not e.title or e.title not in b.spans:
            continue
        s_tr, e_tr_end = entry_ranges[e.id][0]
        months = e_tr_end - s_tr + 1
        if not (1 <= months <= 3):
            continue
        title_txt = squash(b.spans[e.title].text)
        if not _TRAINING_TITLE_RE.search(title_txt) or _ENG_TITLE_RE.search(title_txt):
            continue
        bullet_txt = " ".join(squash(b.spans[sid].text) for sid in e.bullets if sid in b.spans)
        if not _TRAINING_BULLET_RE.search(bullet_txt):
            continue
        candidates[e.id] = (s_tr, e_tr_end)
    if not candidates:
        return
    non_training_ranges = [
        rng
        for e in model.experience
        if e.id not in candidates
        for rng in entry_ranges.get(e.id, ())
    ]
    if not non_training_ranges:
        return
    reclassified: set[str] = set()
    for eid, (s_tr, e_tr_end) in candidates.items():
        if any(sf <= s_tr and e_tr_end <= ef for sf, ef in non_training_ranges):
            reclassified.add(eid)
    if not reclassified:
        return
    kept: list[ExperienceEntry] = []
    for e in model.experience:
        if e.id not in reclassified:
            kept.append(e)
            continue
        for sid in sorted(_entry_ids(e), key=lambda x: b.spans[x].start):
            sp = b.spans[sid]
            b.spans[sid] = sp.model_copy(update={"kind": "cert_line", "entry_id": None})
            model.section_overrides[sid] = "certifications"
            model.certifications.append(sid)
    model.experience = kept


def _fill_zone(b: SpanBuilder, model: ResumeModel, si: int, zone: Zone) -> list[SpanId]:
    """Promoted blocks of one zone; returns the ids of the remaining lines."""
    rest: list[SpanId] = []
    cursor = zone.start
    for blk in zone.blocks:
        lines = list(blk.header) + list(blk.body)
        rest += _plain_lines(b, cursor, lines[0][0], si, "other_line")
        eid = f"p{sum(1 for e in model.experience if e.promoted) + 1}"
        entry = add_entry(b, eid, list(blk.header), list(blk.body), si, promoted=True)
        model.experience.append(entry)
        for sid in _entry_ids(entry):
            model.section_overrides[sid] = "experience"
        cursor = lines[-1][1]
    rest += _plain_lines(b, cursor, zone.end, si, "other_line")
    return rest


def _fill(b: SpanBuilder, model: ResumeModel, si: int, sec: Section, zones: list[Zone]) -> None:
    start, end = _body_start(b.text, sec), sec.end
    sec_head = b.add(sec.start, start, "heading", si) if sec.heading is not None else None
    if not zones:
        _fill_range(b, model, si, sec, start, end)
        return
    cursor = start
    for z in zones:
        if z.heading is None:  # Z1: the whole body of an unknown-heading section
            ids = _fill_zone(b, model, si, z)
            if sec_head and not ids:  # nothing but jobs: the heading becomes Experience (D3)
                model.section_overrides[sec_head] = "experience"
            model.other.append((sec.heading or "", ids))
            cursor = end
            continue
        _fill_range(b, model, si, sec, cursor, z.heading[0])
        hid = b.add(z.heading[0], z.heading[1], "heading", si)
        ids = _fill_zone(b, model, si, z)
        if hid:
            model.section_overrides[hid] = "other" if ids else "experience"
        for sid in ids:
            model.section_overrides[sid] = "other"
        model.other.append((b.text[z.heading[0] : z.heading[1]].strip(), ids))
        cursor = z.end
    _fill_range(b, model, si, sec, cursor, end)


def _position(model: ResumeModel, e: ExperienceEntry) -> int:
    starts = [model.spans[x].start for x in _entry_ids(e) if x in model.spans]
    return min(starts) if starts else len(model.source_sha256) * 10**9


def build_resume_model(doc: ParsedDocument) -> ResumeModel:
    text = doc.text
    b = SpanBuilder(text)
    model = ResumeModel(source_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest())
    sections = doc.sections or [Section(kind="other", heading=None, start=0, end=len(text))]
    promo = find_promotions(doc)
    for si, sec in enumerate(sections):
        _fill(b, model, si, sec, [z for z in promo.zones if z.section_index == si])
    _reclassify_short_training(b, model)
    model.model_version = config.MODEL_VERSION
    model.promotion_skipped = list(promo.skipped)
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
    model.experience.sort(key=lambda e: _position(model, e))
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
