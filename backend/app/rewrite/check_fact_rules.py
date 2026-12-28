"""Verifier rules for user_fact items (plan 18c, R2/R3): recomputed against the job, fail closed."""

from collections.abc import Sequence

from app.rewrite.check_facts import check_facts, check_hygiene, source_view_from_text
from app.rewrite.confirmable import job_skill, safe_display
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.fact_skills import mentions
from app.rewrite.glue import GLUE_STEMS
from app.rewrite.hygiene import normalize_user_bullet
from app.rewrite.recency import is_current_entry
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


def llm_user_fact_rules(
    item: DraftItem, facts: Sequence[UserFact], job: JobAnalysis | None, model: ResumeModel
) -> list[Violation]:
    """Verify an LLM-polished `user_fact` bullet strictly against `f.statement` (Phase 4.3.3)."""
    if not facts or item.sources or item.implication is not None or item.role != "bullet":
        return [Violation(item_id=item.id, code="user_fact_unsupported",
                          message="invalid LLM user_fact bullet")]  # fmt: skip
    f = next((x for x in facts if x.id == item.user_fact_id), None)
    if f is None or f.target != "bullet" or job is None:
        return [Violation(item_id=item.id, code="user_fact_unsupported",
                          message="user_fact bullet not found")]  # fmt: skip
    skill = job_skill(job, f.canonical)
    if (
        skill is None
        or skill.category not in ("hard", "soft")
        or not safe_display(skill, job)
        or (f.display and f.display != skill.display)
        or item.entry_id != (f.entry_ids[0] if f.entry_ids else None)
        or not _entries_ok(f, model)
        or not mentions(item.text, skill)
    ):
        return [Violation(item_id=item.id, code="user_fact_mismatch",
                          message="LLM user_fact bullet failed validation")]  # fmt: skip
    src = source_view_from_text(f.statement or "")
    out = check_hygiene(item.id, item.text)
    out += check_facts(
        item.id,
        item.text,
        src,
        allow_alias_swap=True,
        extra_stems=GLUE_STEMS,
    )
    return out


def engine_user_fact_rules(
    item: DraftItem, facts: Sequence[UserFact], job: JobAnalysis | None, model: ResumeModel
) -> list[Violation]:
    """Allow only the exact deterministic cleanup of a verified attested bullet."""
    fact = next((f for f in facts if f.id == item.user_fact_id), None)
    if fact is not None and fact.target == "bullet" and fact.statement:
        original = item.model_copy(
            update={"op": "user_fact", "origin": "user", "text": fact.statement}
        )
        expected = normalize_user_bullet(
            fact.statement, is_current=is_current_entry(model, item.entry_id)
        )
        if item.text == expected and fact_ok(original, fact, job, model):
            return []
    return [Violation(item_id=item.id, code="user_fact_mismatch", message="invalid fact cleanup")]


def confirmed_job_skills(
    facts: Sequence[UserFact], job: JobAnalysis | None, model: ResumeModel
) -> frozenset[str]:
    """Canonical skills from verified confirmed UserFacts allowed in synthesized summaries."""
    if job is None or not facts:
        return frozenset()
    out: set[str] = set()
    for f in facts:
        sk = job_skill(job, f.canonical)
        if sk is not None and safe_display(sk, job) and _entries_ok(f, model):
            out.add(f.canonical)
    return frozenset(out)
