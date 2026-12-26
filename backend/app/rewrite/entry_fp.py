"""Stable fingerprint of a resume experience entry (plan 18a). Pure; never logged."""

import hashlib
import unicodedata

from app.rewrite.normalize import squash
from app.schemas import ExperienceEntry, ResumeModel


def _entry(model: ResumeModel, entry_id: str) -> ExperienceEntry | None:
    return next((e for e in model.experience if e.id == entry_id), None)


def _text(model: ResumeModel, sid: str | None) -> str | None:
    span = model.spans.get(sid) if sid else None
    return squash(span.text).casefold() if span else None


def entry_fingerprint(model: ResumeModel, entry_id: str) -> str | None:
    """sha256[:16] over dates, title, company and other header spans; id-independent."""
    e = _entry(model, entry_id)
    if e is None:
        return None
    head = [e.dates, e.title, e.company, *e.other]
    parts = [t for t in (_text(model, s) for s in head) if t is not None]
    if not parts:
        first = _text(model, e.bullets[0]) if e.bullets else None
        if first is None:
            return None
        parts = [first]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]


_EXCERPT = 60


def _text_raw(model: ResumeModel, sid: str | None) -> str | None:
    span = model.spans.get(sid) if sid else None
    return (squash(span.text) or None) if span else None


def _excerpt(text: str) -> str:
    if len(text) <= _EXCERPT:
        return text
    cut = text[:_EXCERPT]
    if text[_EXCERPT] != " ":
        sp = cut.rfind(" ")
        if sp > 0:
            cut = cut[:sp]
    while cut and len(cut) < len(text) and unicodedata.category(text[len(cut)]) == "Mn":
        cut = cut[:-1]
    return cut.rstrip() + "\u2026"


def entry_label(model: ResumeModel, entry_id: str) -> str | None:
    """Label of an experience entry (plan 18d), or None if it does not exist. Never logged."""
    e = _entry(model, entry_id)
    if e is None:
        return None
    dates, title, company = (_text_raw(model, s) for s in (e.dates, e.title, e.company))
    who = ", ".join(t for t in (title, company) if t)
    if who:
        return f"{dates} \u00b7 {who}" if dates else who
    first = _text_raw(model, e.bullets[0] if e.bullets else (e.other[0] if e.other else None))
    if first:
        ex = f'"{_excerpt(first)}"'
        return f"{dates} \u00b7 {ex}" if dates else ex
    return dates or f"Entry {model.experience.index(e) + 1}"


def entry_options(model: ResumeModel) -> list[tuple[str, str]]:
    """(id, unique label) per experience entry, in resume order."""
    out: list[tuple[str, str]] = []
    seen: dict[str, int] = {}
    for e in model.experience:
        label = entry_label(model, e.id) or f"Entry {len(out) + 1}"
        seen[label] = seen.get(label, 0) + 1
        out.append((e.id, label if seen[label] == 1 else f"{label} ({seen[label]})"))
    return out
