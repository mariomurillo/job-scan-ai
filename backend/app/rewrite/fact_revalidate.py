"""Revalidate stored user facts against a (re)parsed resume and the job (plan 18c2, R3). Pure."""

from collections.abc import Sequence

from app.rewrite.confirmable import job_skill, safe_display
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.user_facts import MAX_ENTRIES
from app.schemas import ResumeModel, UserFact
from app.schemas.job import JobAnalysis


def _fps(f: UserFact, old: ResumeModel) -> list[str] | None:
    """The fingerprints the fact was confirmed against (adopted from `old` for legacy facts)."""
    if f.entry_fps:
        return list(f.entry_fps) if len(f.entry_fps) == len(f.entry_ids) else None
    fps = [entry_fingerprint(old, e) for e in f.entry_ids]
    return None if any(fp is None for fp in fps) else [fp for fp in fps if fp is not None]


def _remap(eid: str, fp: str, new: ResumeModel) -> str | None:
    """Same id and fingerprint: keep. Else the one entry with this fingerprint, if unique."""
    if entry_fingerprint(new, eid) == fp:
        return eid
    hits = [e.id for e in new.experience if entry_fingerprint(new, e.id) == fp]
    return hits[0] if len(hits) == 1 else None


def _one(f: UserFact, old: ResumeModel, new: ResumeModel, job: JobAnalysis) -> UserFact | None:
    skill = job_skill(job, f.canonical)
    if skill is None or skill.category not in ("hard", "soft") or not safe_display(skill, job):
        return None
    if f.needs_entry:
        return f.model_copy(update={"display": skill.display})
    ids = f.entry_ids
    cap = 1 if f.target == "bullet" else MAX_ENTRIES
    if not 1 <= len(ids) <= cap or len(set(ids)) != len(ids):
        return None
    fps = _fps(f, old)
    if fps is None:
        return None
    mapped = [_remap(e, fp, new) for e, fp in zip(ids, fps, strict=True)]
    new_ids = [m for m in mapped if m is not None]
    if len(new_ids) != len(ids) or len(set(new_ids)) != len(new_ids):
        return None
    return f.model_copy(update={"entry_ids": new_ids, "entry_fps": fps, "display": skill.display})


def revalidate_facts(
    facts: Sequence[UserFact], old: ResumeModel, new: ResumeModel, job: JobAnalysis
) -> tuple[list[UserFact], list[str]]:
    """(kept copies, dropped fact ids). Never raises: anything odd drops the fact."""
    kept: list[UserFact] = []
    dropped: list[str] = []
    for f in facts:
        try:
            r = _one(f, old, new, job)
        except Exception:  # noqa: BLE001
            r = None
        if r is None:
            dropped.append(f.id)
        else:
            kept.append(r)
    return kept, dropped
