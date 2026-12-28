"""Step 1, canonical ATS structure and headings (plan 16c / Phase 2)."""

from __future__ import annotations

import re

from app.checks.dates import find_dates
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.check_facts import HEADINGS
from app.rewrite.check_structure import CANONICAL_SECTION_ORDER
from app.rewrite.explain import (
    ORDER_AFTER,
    ORDER_BEFORE,
    REASON_DUPLICATE,
    REASON_FORMAT,
    REASON_HEADING,
    REASON_KEEP,
)
from app.rewrite.facts import extract_facts
from app.rewrite.hygiene import (
    TECHNICAL_SKILL_GROUPS,
    normalize_tech_stack_text,
    normalize_tech_typos,
    partition_bucket_for,
)
from app.rewrite.normalize import squash
from app.rewrite.recency import chronological_entry_ids
from app.schemas import Change, DraftItem, ParsedDocument, ResumeModel, SourceSpan

ROLE = {
    "name": "name",
    "headline": "headline",
    "contact": "contact",
    "summary_sentence": "summary",
    "entry_title": "entry_title",
    "entry_company": "entry_company",
    "entry_dates": "entry_dates",
    "entry_location": "entry_location",
    "entry_tech_stack": "entry_tech_stack",
    "bullet": "bullet",
    "skill_group_label": "skill_group_label",
    "skill_item": "skill",
    "education_line": "education",
    "cert_line": "cert",
    "project_line": "project",
    "other_line": "other",
    "heading": "heading",
}
STANDARD = {
    "summary": "Professional Summary",
    "experience": "Professional Experience",
    "skills": "Skills",
    "education": "Education",
    "certifications": "Certifications",
    "projects": "Projects",
}
assert set(STANDARD.values()) <= set(HEADINGS)

_PRIMARY_SECTIONS = frozenset(
    {"summary", "skills", "experience", "projects", "education", "certifications"}
)
_ENTRY_HEADER_ORDER: dict[str, int] = {
    "entry_title": 0,
    "entry_company": 1,
    "entry_location": 2,
    "entry_dates": 3,
    "other_line": 4,
}
_MONTH_ABBR = (
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
_RANGE_SEP_RE = re.compile(r"\s*(?:[-\u2010-\u2015]|\bto\b)\s*", re.IGNORECASE)
_PRESENT_WORD_RE = re.compile(r"^(?:present|current(?:ly)?|now|ongoing|to\s+date)$", re.IGNORECASE)
_LABEL_ACRONYMS: dict[str, str] = {
    "aws": "AWS",
    "gcp": "GCP",
    "sql": "SQL",
    "nosql": "NoSQL",
    "api": "API",
    "apis": "APIs",
    "ci/cd": "CI/CD",
    "qa": "QA",
    "it": "IT",
    "ml": "ML",
    "ai": "AI",
    "ui": "UI",
    "ux": "UX",
    "ui/ux": "UI/UX",
    "bi": "BI",
    "erp": "ERP",
    "crm": "CRM",
    "sre": "SRE",
    "os": "OS",
    "sdk": "SDK",
    "cli": "CLI",
    "rest": "REST",
    "http": "HTTP",
    "json": "JSON",
    "xml": "XML",
    "css": "CSS",
    "html": "HTML",
    "devops": "DevOps",
}
_SMALL_WORDS = frozenset({"and", "of", "in", "for", "on", "to", "with"})
_ALNUM_KEY_RE = re.compile(r"[\s._-]+")
_FLAT_GROUP_ORDER = (
    "Languages & Frameworks",
    "Databases & Messaging",
    "Cloud, DevOps & Tools",
    "Cloud & Infrastructure",
    "Technical Skills",
    "Languages",
)


def _format_single_date(part: str) -> str | None:
    part = part.strip()
    if not part:
        return None
    if _PRESENT_WORD_RE.fullmatch(part):
        return "Present"
    hits = find_dates(part)
    if len(hits) != 1:
        return None
    h = hits[0]
    rem = part[: h.start] + part[h.end :]
    if any(c.isalnum() for c in rem):
        return None
    if h.month:
        return f"{_MONTH_ABBR[h.month]} {h.year}"
    return str(h.year)


def format_date_range(raw: str) -> str:
    """Normalize clean date ranges (e.g. 'May 2023 - Currently' -> 'May 2023 – Present')."""
    s = squash(raw)
    if not s:
        return s
    parts = _RANGE_SEP_RE.split(s)
    if len(parts) != 2:
        return s
    left = _format_single_date(parts[0])
    right = _format_single_date(parts[1])
    if left is None or right is None:
        return s
    formatted = f"{left} \u2013 {right}"
    if extract_facts(formatted).dates != extract_facts(s).dates:
        return s
    return formatted


def normalize_skill_label(raw: str) -> str:
    """Clean Title-Case skill category name without trailing colon."""
    clean = squash(raw).rstrip(":").strip()
    if not clean:
        return clean
    if not (clean.isupper() or clean.islower()):
        return clean
    tokens = clean.split()
    out: list[str] = []
    for idx, tok in enumerate(tokens):
        low = tok.lower()
        if low in _LABEL_ACRONYMS:
            out.append(_LABEL_ACRONYMS[low])
        elif idx > 0 and low in _SMALL_WORDS:
            out.append(low)
        elif "/" in tok:
            out.append(
                "/".join(_LABEL_ACRONYMS.get(p.lower(), p.capitalize()) for p in tok.split("/"))
            )
        else:
            out.append(tok.capitalize())
    return " ".join(out)


def _skill_dedupe_keys(text: str) -> tuple[set[str], str | None]:
    """Return (dedupe keys, primary canonical id if taxonomy-matched)."""
    norm = normalize_tech_typos(text, tech_context=True)
    tax = load_taxonomy()
    canons = {m.canonical for m in tax.matcher.find(norm) if m.match_type == "exact"}
    alnum = _ALNUM_KEY_RE.sub("", norm.lower()).strip()
    if canons:
        primary = next(iter(sorted(canons))) if len(canons) == 1 else None
        keys = set(canons)
        if alnum:
            keys.add(f"alnum:{alnum}")
        return keys, primary
    return ({f"alnum:{alnum}"} if alnum else {norm.strip().lower()}), None


class Builder:
    """Mutable state shared by the engine steps. Ids come from one counter: deterministic."""

    def __init__(self, doc: ParsedDocument, model: ResumeModel) -> None:
        self.doc, self.model = doc, model
        self.items: list[DraftItem] = []
        self.changes: list[Change] = []
        self.dropped: list[str] = []
        self._n = 0
        self._c = 0

    def new_item_id(self) -> str:
        self._n += 1
        return f"d{self._n}"

    def new_change_id(self) -> str:
        self._c += 1
        return f"c{self._c}"

    def section_kind(self, sp: SourceSpan) -> str:
        over = self.model.section_overrides.get(sp.id)
        if over is not None:
            return over
        secs = self.doc.sections
        return secs[sp.section_index].kind if sp.section_index < len(secs) else "other"

    def _standard_heading(self, sec: str) -> str | None:
        if sec == "skills":
            tax = load_taxonomy().skills
            matched = [tax[c] for c in self.model.facts.skills if c in tax]
            tech = sum(1 for sk in matched if sk.group in TECHNICAL_SKILL_GROUPS)
            return "Technical Skills" if matched and (tech / len(matched)) >= 0.5 else "Skills"
        if sec == "certifications":
            if self.model.certifications:
                training_reclassified = any(
                    self.model.section_overrides.get(sid) == "certifications"
                    and sp.section_index < len(self.doc.sections)
                    and self.doc.sections[sp.section_index].kind != "education"
                    for sid, sp in self.model.spans.items()
                )
                has_awards = any(
                    s.heading and "award" in s.heading.lower() for s in self.doc.sections
                )
                if training_reclassified or has_awards:
                    return "Certifications, Training & Awards"
            return "Certifications"
        return STANDARD.get(sec)

    def add_change(self, **kw: object) -> Change:
        ch = Change(id=self.new_change_id(), **kw)
        self.changes.append(ch)
        return ch

    def base_item(self, sp: SourceSpan) -> DraftItem:
        sec = self.section_kind(sp)
        raw_sq = squash(sp.text)
        text, op, decision, reason = raw_sq, "keep", "accepted", REASON_KEEP
        if sp.kind == "heading":
            std = self._standard_heading(sec)
            if std is not None:
                text = std
                if raw_sq != std:
                    op, reason = "normalize_heading", REASON_HEADING
        elif sp.kind == "entry_dates":
            formatted = format_date_range(raw_sq)
            if formatted != raw_sq:
                text = formatted
                op, reason = "normalize_format", REASON_FORMAT
        elif sp.kind == "entry_tech_stack":
            normalized = normalize_tech_stack_text(raw_sq)
            if normalized != raw_sq:
                text = normalized
                op, reason = "normalize_format", REASON_FORMAT
        elif sp.kind == "skill_group_label":
            cleaned = normalize_skill_label(raw_sq)
            if cleaned != raw_sq:
                text = cleaned
                op, reason = "normalize_heading", REASON_HEADING
        return DraftItem(
            id=self.new_item_id(),
            section=sec,
            entry_id=sp.entry_id,
            role=ROLE[sp.kind],
            text=text,
            sources=[sp.id],
            op=op,
            decision=decision,
            reason=reason,
        )

    def _emit_primary_heading(self, sec: str, headings: list[SourceSpan]) -> None:
        std = self._standard_heading(sec)
        if headings:
            first = self.base_item(headings[0])
            if len(headings) > 1:
                first.sources = [h.id for h in headings]
                if std is not None:
                    first.text = std
                    first.op = "normalize_heading"
                    first.reason = REASON_HEADING
            self.items.append(first)
        elif std is not None:
            self.items.append(
                DraftItem(
                    id=self.new_item_id(),
                    section=sec,
                    role="heading",
                    text=std,
                    op="normalize_heading",
                    decision="accepted",
                    reason=REASON_HEADING,
                )
            )

    def _emit_experience(self, body: list[SourceSpan]) -> None:
        by_entry: dict[str, list[SourceSpan]] = {}
        loose: list[SourceSpan] = []
        for sp in body:
            if sp.entry_id:
                by_entry.setdefault(sp.entry_id, []).append(sp)
            else:
                loose.append(sp)
        for eid in chronological_entry_ids(self.model):
            spans = by_entry.pop(eid, [])
            if not spans:
                continue
            headers = [sp for sp in spans if sp.kind not in ("bullet", "entry_tech_stack")]
            headers.sort(key=lambda sp: (_ENTRY_HEADER_ORDER.get(sp.kind, 5), sp.start, sp.id))
            bullets = sorted(
                (sp for sp in spans if sp.kind == "bullet"), key=lambda sp: (sp.start, sp.id)
            )
            tech_stacks = sorted(
                (sp for sp in spans if sp.kind == "entry_tech_stack"),
                key=lambda sp: (sp.start, sp.id),
            )
            for sp in (*headers, *bullets, *tech_stacks):
                self.items.append(self.base_item(sp))
        for sp in sorted(loose, key=lambda s: (s.start, s.id)):
            self.items.append(self.base_item(sp))

    def build_base(self) -> None:
        lost = set(self.model.unassigned)
        ordered_all = sorted(self.model.spans.values(), key=lambda s: (s.start, s.id))
        by_sec: dict[str, list[SourceSpan]] = {}
        lost_spans: list[SourceSpan] = []
        raw_primary_order: list[str] = []
        for sp in ordered_all:
            if sp.id in lost:
                lost_spans.append(sp)
                continue
            sec = self.section_kind(sp)
            by_sec.setdefault(sec, []).append(sp)
            if sec in _PRIMARY_SECTIONS and sp.kind != "heading" and sec not in raw_primary_order:
                raw_primary_order.append(sec)

        emitted_primary_order: list[str] = []
        for sec in CANONICAL_SECTION_ORDER:
            spans = by_sec.get(sec, [])
            if not spans:
                continue
            if sec == "contact":
                for sp in spans:
                    self.items.append(self.base_item(sp))
                continue
            if sec in _PRIMARY_SECTIONS:
                headings = [sp for sp in spans if sp.kind == "heading"]
                body = [sp for sp in spans if sp.kind != "heading"]
                if not body and not headings:
                    continue
                if body:
                    emitted_primary_order.append(sec)
                self._emit_primary_heading(sec, headings)
                if sec == "experience":
                    self._emit_experience(body)
                else:
                    for sp in body:
                        self.items.append(self.base_item(sp))
                continue
            # sec == "other": keep distinct other sections monotonic by section_index
            by_si: dict[int, list[SourceSpan]] = {}
            for sp in spans:
                by_si.setdefault(sp.section_index, []).append(sp)
            for si in sorted(by_si):
                sec_spans = by_si[si]
                if not any(sp.kind != "heading" for sp in sec_spans):
                    continue  # skip empty heading left behind after promotion
                for sp in sec_spans:
                    self.items.append(self.base_item(sp))

        if lost_spans:
            head = DraftItem(
                id=self.new_item_id(),
                section="other",
                role="heading",
                text="Additional Information",
                op="normalize_heading",
                decision="accepted",
                reason=REASON_HEADING,
            )
            self.items.append(head)
            for sp in lost_spans:
                self.items.append(self.base_item(sp))

        self._dedupe_skills()
        self._group_flat_skills()
        self._format_change()
        self._order_format_change(raw_primary_order, emitted_primary_order)

    def _format_change(self) -> None:
        lay = self.doc.layout
        if lay and (
            lay.column_count > 1 or lay.table_count or lay.has_text_boxes or lay.image_count
        ):
            self.add_change(
                op="normalize_format",
                reason=REASON_FORMAT,
                decision="accepted",
                before="multi-column or table layout",
                after="single-column plain text",
            )

    def _order_format_change(self, raw_primary: list[str], emitted_primary: list[str]) -> None:
        raw_eids = [e.id for e in self.model.experience]
        chrono_eids = chronological_entry_ids(self.model)
        if raw_primary != emitted_primary or raw_eids != chrono_eids:
            self.add_change(
                op="normalize_format",
                reason=REASON_FORMAT,
                decision="accepted",
                before=ORDER_BEFORE,
                after=ORDER_AFTER,
            )

    def _dedupe_skills(self) -> None:
        """Drop duplicate skill items case-insensitively by canonical taxonomy ID or alnum key."""
        tax = load_taxonomy().skills
        seen_by_key: dict[str, DraftItem] = {}
        dropped_items: list[DraftItem] = []

        def drop_item(target: DraftItem) -> None:
            if target.op == "drop":
                return
            target.op, target.text, target.reason = "drop", "", REASON_DUPLICATE
            self.dropped.extend(s for s in target.sources if s not in self.dropped)
            dropped_items.append(target)

        for it in self.items:
            if it.role != "skill" or it.op == "drop":
                continue
            keys, primary = _skill_dedupe_keys(it.text)
            matched_prev = next((seen_by_key[k] for k in keys if k in seen_by_key), None)
            if matched_prev is not None:
                pref_display = tax[primary].display if primary and primary in tax else None
                if (
                    pref_display is not None
                    and it.text.strip() == pref_display
                    and matched_prev.text.strip() != pref_display
                ):
                    drop_item(matched_prev)
                    for k in list(seen_by_key):
                        if seen_by_key[k].id == matched_prev.id:
                            seen_by_key[k] = it
                    for k in keys:
                        seen_by_key[k] = it
                else:
                    drop_item(it)
            else:
                for k in keys:
                    seen_by_key[k] = it

        if dropped_items:
            self.add_change(
                op="drop",
                item_ids=[i.id for i in dropped_items],
                reason=REASON_DUPLICATE,
                decision="accepted",
                sources=[s for i in dropped_items for s in i.sources],
            )

    def _group_flat_skills(self) -> None:
        """Partition oversized flat technical skill lists and single overloaded groups."""
        indices = [
            p for p, i in enumerate(self.items) if i.section == "skills" and i.role != "heading"
        ]
        if not indices:
            return
        items = [self.items[p] for p in indices]
        labels = [i for i in items if i.role != "skill"]
        live_skills = [i for i in items if i.role == "skill" and i.op != "drop"]
        if len(labels) > 1 or (labels and labels[0].role != "skill_group_label"):
            return
        if len(live_skills) <= (12 if labels else 10):
            return
        dropped_skills = [i for i in items if i.op == "drop"]
        allow_devops = "devops" in self.model.facts.skills
        buckets: dict[str, list[DraftItem]] = {}
        for it in live_skills:
            bucket = partition_bucket_for(it.text, allow_devops_label=allow_devops)
            buckets.setdefault(bucket, []).append(it)
        tech_buckets_with_2 = [k for k, v in buckets.items() if k != "Languages" and len(v) >= 2]
        if len(tech_buckets_with_2) < 2 or (
            labels and len(buckets.get("Technical Skills", [])) * 2 >= len(live_skills)
        ):
            return
        source_label = labels[0] if labels else None
        rebuilt: list[DraftItem] = []
        for label in _FLAT_GROUP_ORDER:
            members = buckets.get(label)
            if not members:
                continue
            rebuilt.append(
                DraftItem(
                    id=source_label.id if source_label is not None else self.new_item_id(),
                    section="skills",
                    role="skill_group_label",
                    text=label,
                    sources=source_label.sources if source_label is not None else [],
                    op="normalize_heading",
                    decision="accepted",
                    reason=REASON_HEADING,
                )
            )
            source_label = None
            rebuilt.extend(members)
        rebuilt.extend(dropped_skills)
        first, last = indices[0], indices[-1]
        self.items[first : last + 1] = rebuilt
