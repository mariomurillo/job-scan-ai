"""Draft builder: step 1 of the engine, structure and headings (plan 16c)."""

from app.rewrite.check_facts import HEADINGS
from app.rewrite.explain import REASON_DUPLICATE, REASON_FORMAT, REASON_HEADING, REASON_KEEP
from app.rewrite.normalize import squash
from app.rewrite.stuffing import term_counts
from app.schemas import Change, DraftItem, ParsedDocument, ResumeModel, SourceSpan

ROLE = {
    "name": "name", "headline": "headline", "contact": "contact", "summary_sentence": "summary",
    "entry_title": "entry_title", "entry_company": "entry_company", "entry_dates": "entry_dates",
    "entry_location": "entry_location", "bullet": "bullet", "skill_item": "skill",
    "education_line": "education", "cert_line": "cert", "project_line": "project",
    "other_line": "other", "heading": "heading",
}  # fmt: skip
STANDARD = {
    "summary": "Summary", "experience": "Experience", "skills": "Skills",
    "education": "Education", "certifications": "Certifications", "projects": "Projects",
}  # fmt: skip
assert set(STANDARD.values()) <= set(HEADINGS)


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

    def add_change(self, **kw: object) -> Change:
        ch = Change(id=self.new_change_id(), **kw)
        self.changes.append(ch)
        return ch

    def base_item(self, sp: SourceSpan) -> DraftItem:
        sec = self.section_kind(sp)
        text, op, decision, reason = squash(sp.text), "keep", "accepted", REASON_KEEP
        if sp.kind == "heading":
            std = STANDARD.get(sec)
            if std is not None:
                text = std
                if squash(sp.text) != std:
                    op, reason = "normalize_heading", REASON_HEADING
        return DraftItem(
            id=self.new_item_id(), section=sec, entry_id=sp.entry_id, role=ROLE[sp.kind], 
            text=text, sources=[sp.id], op=op, decision=decision, reason=reason, 
        )  # fmt: skip

    def build_base(self) -> None:
        for sp in sorted(self.model.spans.values(), key=lambda s: (s.start, s.id)):
            self.items.append(self.base_item(sp))
        # lines the parser could not place go last, under a standard heading (never lost)
        lost = {s for s in self.model.unassigned}
        tail = [i for i in self.items if i.sources[0] in lost]
        if tail:
            self.items = [i for i in self.items if i.sources[0] not in lost]
            head = DraftItem(
                id=self.new_item_id(), section="other", role="heading",
                text="Additional Information",
                op="normalize_heading", decision="accepted", reason=REASON_HEADING,
            )  # fmt: skip
            self.items += [head, *tail]
        self._dedupe_skills()
        self._format_change()

    def _format_change(self) -> None:
        lay = self.doc.layout
        if lay and (
            lay.column_count > 1 or lay.table_count or lay.has_text_boxes or lay.image_count
        ):
            self.add_change(
                op="normalize_format", reason=REASON_FORMAT, decision="accepted",
                before="multi-column or table layout", after="single-column plain text",
            )  # fmt: skip

    def _dedupe_skills(self) -> None:
        """Repeated skill items (a parsing artefact) would be keyword stuffing: drop the repeats."""
        seen: set[str] = set()
        ids: list[str] = []
        for it in self.items:
            if it.role != "skill":
                continue
            keys = set(term_counts(it.text)) or {it.text.strip().lower()}
            if keys <= seen:
                it.op, it.text, it.reason = "drop", "", REASON_DUPLICATE
                self.dropped += it.sources
                ids.append(it.id)
            seen |= keys
        if ids:
            self.add_change(
                op="drop", item_ids=ids, reason=REASON_DUPLICATE, decision="accepted",
                sources=[s for i in self.items if i.id in ids for s in i.sources],
            )  # fmt: skip
