"""Verifier rules for user_fact items (plan 18c, R2/R3): recomputed against the job, fail closed."""

from collections.abc import Sequence

from app.rewrite.confirmable import job_skill, safe_display
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.fact_skills import mentions
from app.rewrite.user_facts import MAX_ENTRIES
from app.rewrite.user_items import fact_text
from app.schemas import DraftItem, JobAnalysis, ResumeModel, UserFact
from app.schemas.rewrite import Violation


def _entries_ok(f: UserFact, model: ResumeModel) -> bool:
    ids = {e.id for e in model.experience}
    if f.target == "bullet":
        if len(f.entry_ids) != 1:
            return False
    elif f.needs_entry:
        return not f.entry_ids
    elif not 1 <= len(f.entry_ids) <= MAX_ENTRIES:
        return False
    if len(set(f.entry_ids)) != len(f.entry_ids) or not all(e in ids for e in f.entry_ids):
        return False
    if not f.entry_fps:  # 16c2 fact: 18c2 fills the fingerprints on the first rebuild
        return True
    if len(f.entry_fps) != len(f.entry_ids):
        return False
    return all(
        entry_fingerprint(model, e) == fp for e, fp in zip(f.entry_ids, f.entry_fps, strict=True)
    )


def fact_ok(item: DraftItem, f: UserFact, job: JobAnalysis | None, model: ResumeModel) -> bool:
    if job is None or item.origin != "user" or item.sources or item.implication is not None:
        return False
    skill = job_skill(job, f.canonical)
    if skill is None or skill.category not in ("hard", "soft") or not safe_display(skill, job):
        return False
    bullet = f.target == "bullet"
    text = fact_text(f, job)
    if (f.display and f.display != skill.display) or text is None or item.text != text:
        return False
    if item.role != ("bullet" if bullet else "skill"):
        return False
    if item.entry_id != (f.entry_ids[0] if bullet and f.entry_ids else None):
        return False
    if bullet and not mentions(f.statement or "", skill):
        return False
    return _entries_ok(f, model)


def user_fact_rules(
    item: DraftItem, facts: Sequence[UserFact], job: JobAnalysis | None, model: ResumeModel
) -> list[Violation]:
    """A user fact is the user's: its text must be exactly the confirmed one, re-derived now."""
    if not facts:
        return [Violation(item_id=item.id, code="user_fact_unsupported",
                          message="no confirmed user facts")]  # fmt: skip
    f = next((x for x in facts if x.id == item.user_fact_id), None)
    if f is not None and fact_ok(item, f, job, model):
        return []
    return [Violation(item_id=item.id, code="user_fact_mismatch",
                      message="text is not the confirmed fact")]  # fmt: skip
