"""Plain-text rendering of a verified draft (plan 16b2 / Phase 5). Re-verifies before return."""

from collections.abc import Sequence
from typing import cast

from app.rewrite.effective import effective_items
from app.rewrite.enforce import FAILED, enforce_draft
from app.rewrite.export.layout import normalize_tech_stack_items
from app.schemas import JobAnalysis, ResumeDraft, ResumeModel, UserFact


class DraftRejected(Exception):
    """The verifier discarded the draft (rewrite_failed_verification)."""

    code = FAILED


def render_text(
    draft: ResumeDraft,
    model: ResumeModel,
    job: JobAnalysis | None = None,
    *,
    accepted_only: bool = True,
    **check: object,
) -> str:
    work = draft.model_copy(deep=True)
    if accepted_only:
        for it in work.items:
            if it.decision == "pending":
                it.decision = "rejected"
    checked = enforce_draft(work, model, job, **check)  # type: ignore[arg-type]
    if checked.failed:
        raise DraftRejected(FAILED)
    facts = cast(Sequence[UserFact], check.get("user_facts", ()))
    live = [it for it in effective_items(checked.items, model, facts, job) if it.text.strip()]
    lines: list[str] = []
    skill_label = ""
    skills: list[str] = []
    ts_parts: list[str] = []

    def _flush_skills() -> None:
        nonlocal skill_label
        if skill_label:
            lines.append(f"{skill_label}: {', '.join(skills)}" if skills else skill_label)
            skill_label = ""
            skills.clear()
        elif skills:
            lines.append(", ".join(skills))
            skills.clear()

    def _flush_tech_stack() -> None:
        if ts_parts:
            joined = ", ".join(p for p in ts_parts if p)
            if joined:
                lines.append(f"Tech Stack: {joined}")
            ts_parts.clear()

    for n, it in enumerate(live):
        text = " ".join(it.text.split())
        role = it.role
        nxt = live[n + 1].role if n + 1 < len(live) else ""
        if role != "skill":
            _flush_skills()
        if role != "entry_tech_stack":
            _flush_tech_stack()
        if role == "skill_group_label" or (role == "other" and nxt == "skill"):
            skill_label = text.rstrip(":").strip()
        elif role == "skill":
            skills.append(text)
        elif role == "entry_tech_stack":
            ts_str = normalize_tech_stack_items(text)
            if ts_str:
                ts_parts.append(ts_str)
        elif role == "bullet":
            lines.append(f"- {text}")
        else:
            lines.append(text)
    _flush_skills()
    _flush_tech_stack()
    return "\n".join(lines) + "\n"
