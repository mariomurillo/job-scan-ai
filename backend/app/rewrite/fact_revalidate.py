"""Revalidate stored user facts against a (re)parsed resume and the job (plan 18c2, R3). Pure."""

import re
from collections.abc import Sequence

from app.rewrite.confirmable import job_skill, safe_display
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.normalize import squash
from app.rewrite.user_facts import MAX_ENTRIES
from app.schemas import ExperienceEntry, ResumeModel, UserFact
from app.schemas.job import JobAnalysis

_BAG_WORD = re.compile(r"[^\W_]+")
_OPEN_END = re.compile(r"\b(?:current(?:ly)?|ongoing|now|to date)\b")


def _header_bag(model: ResumeModel, entry: ExperienceEntry) -> frozenset[str]:
    sids = [entry.dates, entry.title, entry.company, entry.location, *entry.other]
    words: set[str] = set()
    for sid in sids:
        if sid and sid in model.spans:
            text = squash(model.spans[sid].text).casefold()
            if sid == entry.dates:
                text = _OPEN_END.sub("present", text)
            words.update(_BAG_WORD.findall(text))
    return frozenset(words)


def _fps(f: UserFact, old: ResumeModel) -> list[str] | None:
    """The fingerprints the fact was confirmed against (adopted from `old` for legacy facts)."""
    if f.entry_fps:
        return list(f.entry_fps) if len(f.entry_fps) == len(f.entry_ids) else None
    fps = [entry_fingerprint(old, e) for e in f.entry_ids]
    return None if any(fp is None for fp in fps) else [fp for fp in fps if fp is not None]


def _remap(eid: str, fp: str, old: ResumeModel, new: ResumeModel) -> tuple[str, str] | None:
    """Verify fp against `old`, then match exact fp in `new`, or v2->v3 header-bag migration."""
    if entry_fingerprint(old, eid) != fp:
        return None
    if entry_fingerprint(new, eid) == fp:
        return eid, fp
    hits = [e.id for e in new.experience if entry_fingerprint(new, e.id) == fp]
    if len(hits) == 1:
        return hits[0], fp
    if len(hits) > 1:
        return None
    if old.model_version < new.model_version:
        old_entry = next((e for e in old.experience if e.id == eid), None)
        if old_entry is not None:
            old_bag = _header_bag(old, old_entry)
            if old_bag:
                bag_hits = [e.id for e in new.experience if _header_bag(new, e) == old_bag]
                if len(bag_hits) == 1:
                    new_fp = entry_fingerprint(new, bag_hits[0])
                    if new_fp is not None:
                        return bag_hits[0], new_fp
    return None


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
    mapped = [_remap(e, fp, old, new) for e, fp in zip(ids, fps, strict=True)]
    if any(m is None for m in mapped):
        return None
    new_ids = [m[0] for m in mapped if m is not None]
    new_fps = [m[1] for m in mapped if m is not None]
    if len(set(new_ids)) != len(new_ids):
        return None
    return f.model_copy(
        update={"entry_ids": new_ids, "entry_fps": new_fps, "display": skill.display}
    )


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
