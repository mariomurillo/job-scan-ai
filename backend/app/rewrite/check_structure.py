"""Structural checks of a whole draft (plan 16b2 + Phase 2): entries, bullets, drops. All fatal."""

from app.rewrite.recency import chronological_entry_ids
from app.schemas import ResumeDraft, ResumeModel
from app.schemas.rewrite import DraftItem, Violation

CANONICAL_SECTION_ORDER: tuple[str, ...] = (
    "contact",
    "summary",
    "skills",
    "experience",
    "projects",
    "education",
    "certifications",
    "other",
)
SECTION_RANK: dict[str, int] = {k: idx for idx, k in enumerate(CANONICAL_SECTION_ORDER)}

STRUCTURAL = frozenset(
    {
        "reordered_entries",
        "merged_entries",
        "moved_bullet",
        "missing_entry",
        "duplicated_entry",
        "unknown_entry",
        "forbidden_drop",
        "unaccounted_span",
        "reordered_sections",
    }
)
_HEADER_ROLES = {"entry_title": "title", "entry_company": "company", "entry_dates": "dates"}
_ENTRY_ROLES = frozenset({*_HEADER_ROLES, "entry_location", "entry_tech_stack", "bullet"})
_PROTECTED_DROP = frozenset(
    {
        "entry_title",
        "entry_company",
        "entry_dates",
        "entry_tech_stack",
        "skill_group_label",
        "education_line",
        "cert_line",
        "name",
        "contact",
    }
)
_NEVER_DROPPED = _PROTECTED_DROP | {"summary_sentence"}  # a summary is rewritten, never removed
_COMPLETE_KINDS = frozenset({"bullet", "education_line", "cert_line", *_PROTECTED_DROP})


def _v(item_id: str | None, code: str, msg: str) -> Violation:
    return Violation(item_id=item_id, code=code, message=msg)


def _item_entry_checks(item: DraftItem, model: ResumeModel) -> list[Violation]:
    out: list[Violation] = []
    for sid in item.sources:
        sp = model.spans.get(sid)
        if sp is None or sp.entry_id == item.entry_id:
            continue
        if item.role == "bullet":
            out.append(_v(item.id, "moved_bullet", f"{sid} belongs to {sp.entry_id}"))
        else:
            out.append(_v(item.id, "merged_entries", f"{sid} belongs to {sp.entry_id}"))
    return out


_ADDED = frozenset({"compose_summary", "surface", "user_fact", "user_contact"})


def _section_order(draft: ResumeDraft, model: ResumeModel) -> list[Violation]:
    """Sections must follow canonical ATS rank order; distinct `other` sections stay monotonic."""
    lost = set(model.unassigned)
    last_rank = -1
    last_other_idx = -1
    out: list[Violation] = []
    for it in draft.items:
        if it.op == "drop" or it.op in _ADDED or (it.op == "imply" and it.role == "summary"):
            continue
        rank = SECTION_RANK.get(it.section, len(CANONICAL_SECTION_ORDER))
        if rank < last_rank:
            out.append(
                _v(it.id, "reordered_sections", f"section {it.section} after rank {last_rank}")
            )
        last_rank = max(last_rank, rank)
        if it.section == "other" and it.sources:
            sp = model.spans.get(it.sources[0])
            if sp is not None and sp.id not in lost:
                if sp.section_index < last_other_idx:
                    out.append(
                        _v(
                            it.id,
                            "reordered_sections",
                            f"other section {sp.section_index} after {last_other_idx}",
                        )
                    )
                last_other_idx = max(last_other_idx, sp.section_index)
    return out


def check_structure(
    draft: ResumeDraft, model: ResumeModel, *, complete: bool = False
) -> list[Violation]:
    out: list[Violation] = _section_order(draft, model)
    known = chronological_entry_ids(model)
    seen: list[str] = []
    last: str | None = None
    for it in draft.items:
        if it.role not in _ENTRY_ROLES:
            continue
        eid = it.entry_id
        if eid is None or eid not in known:
            out.append(_v(it.id, "unknown_entry", f"entry {eid!r}"))
            continue
        out += _item_entry_checks(it, model)
        if eid != last:
            if eid in seen:
                out.append(_v(it.id, "duplicated_entry", eid))
            else:
                seen.append(eid)
            last = eid
    if seen != [k for k in known if k in seen]:
        out.append(_v(None, "reordered_entries", f"{seen} vs {known}"))
    for eid in known:
        if eid not in seen:
            out.append(_v(None, "missing_entry", eid))
    for e in model.experience:
        for field in ("title", "company", "dates"):
            n = sum(
                1
                for it in draft.items
                if it.entry_id == e.id and it.role == f"entry_{field}" and it.op != "drop"
            )
            if n > 1:
                out.append(_v(None, "duplicated_entry", f"{e.id} {field}"))
    with_change = {i for c in draft.changes if c.op == "drop" for i in c.item_ids}
    for it in draft.items:  # a drop is a bullet or a repeated skill (which has its change)
        if it.op == "drop" and (
            it.role not in ("bullet", "skill") or (it.role == "skill" and it.id not in with_change)
        ):
            out.append(_v(it.id, "forbidden_drop", f"{it.role} without a drop change"))
    covered = {s for it in draft.items for s in it.sources}
    for sid in draft.dropped:
        sp = model.spans.get(sid)
        if sp is not None and sp.kind in _NEVER_DROPPED:
            out.append(_v(None, "forbidden_drop", f"{sid} ({sp.kind})"))
    if complete:
        for sp in model.spans.values():
            if sp.kind in _COMPLETE_KINDS and sp.id not in covered | set(draft.dropped):
                out.append(_v(None, "unaccounted_span", sp.id))
    return out
