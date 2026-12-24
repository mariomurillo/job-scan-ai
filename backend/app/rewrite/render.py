"""Plain-text rendering of a verified draft (plan 16b2). Re-verifies before it returns."""

from app.rewrite.effective import effective_items
from app.rewrite.enforce import FAILED, enforce_draft
from app.schemas import JobAnalysis, ResumeDraft, ResumeModel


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
    lines: list[str] = []
    for it in effective_items(checked.items, model):
        if not it.text.strip():
            continue
        lines.append(("- " if it.role == "bullet" else "") + it.text.strip())
    return "\n".join(lines) + "\n"
