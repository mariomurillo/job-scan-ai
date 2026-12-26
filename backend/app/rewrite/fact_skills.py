"""Skill mentions inside a user statement (plan 18b2): literal checks, stricter than the score.

R7: the score matches by stems (nlp/job.py); this validation is literal on purpose."""

from app.llm.merge import spans
from app.nlp.taxonomy import load_taxonomy
from app.schemas import ResumeModel
from app.schemas.job import JobAnalysis, JobSkill


def _names(skill: JobSkill) -> list[str]:
    return [n for n in dict.fromkeys([skill.display, *skill.aliases]) if n]


def mentions(st: str, skill: JobSkill) -> bool:
    """The skill's display or an alias appears literally (whole words), or the matcher finds it."""
    if any(spans(st, n) for n in _names(skill)):
        return True
    tax = load_taxonomy()
    if skill.canonical not in tax.skills:
        return False
    return any(
        m.canonical == skill.canonical and m.match_type == "exact" for m in tax.matcher.find(st)
    )


def _spans_of(st: str, skill: JobSkill) -> list[tuple[int, int, str]]:
    return [(a, b, skill.canonical) for n in _names(skill) for a, b in spans(st, n)]


def other_missing_skills(
    st: str, skill: JobSkill, job: JobAnalysis, model: ResumeModel
) -> list[str]:
    """Displays of OTHER missing skills named in `st` (longest match wins on overlaps)."""
    have = set(model.facts.skills)
    cands = {
        s.canonical: s
        for s in job.skills
        if s.category in ("hard", "soft") and s.canonical != skill.canonical
        and s.canonical not in have
    }  # fmt: skip
    tax = load_taxonomy()
    found = [
        (m.start, m.end, m.canonical)
        for m in tax.matcher.find(st)
        if m.canonical != skill.canonical and m.canonical not in have
    ]
    allspans = _spans_of(st, skill) + found
    for s in cands.values():
        allspans += _spans_of(st, s)
    allspans.sort(key=lambda t: (-(t[1] - t[0]), t[0]))
    taken: list[tuple[int, int, str]] = []
    for a, b, c in allspans:
        if all(b <= x or a >= y for x, y, _ in taken):
            taken.append((a, b, c))
    others = {c for _, _, c in taken if c != skill.canonical}
    names = {c: (cands[c].display if c in cands else tax.skills[c].display) for c in others}
    return sorted(names.values())
