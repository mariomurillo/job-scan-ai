"""Anti keyword-stuffing guard (plan 16b2): caps per term, no keyword blocks, no hidden text."""

import re
from collections import Counter

from app.nlp.taxonomy import load_taxonomy
from app.rewrite.check_facts import check_hygiene
from app.schemas import DraftItem, ResumeModel
from app.schemas.rewrite import Violation

MAX_TERM_FLOOR = 3  # a term may appear max(original_count, 3) times
MAX_IMPLIED_TERM = 2
MAX_LIST_TERMS = 12
_SEP = re.compile(r"\s*[,;|]\s*")


def term_counts(text: str) -> Counter[str]:
    c: Counter[str] = Counter()
    for m in load_taxonomy().matcher.find(text):
        if m.match_type == "exact":
            c[m.canonical] += 1
    return c


def source_term_counts(model: ResumeModel) -> Counter[str]:
    """Occurrences of every skill in the original resume (spans never overlap)."""
    c: Counter[str] = Counter()
    for sp in model.spans.values():
        c.update(term_counts(sp.text))
    return c


def rendered_items(items: list[DraftItem]) -> list[DraftItem]:
    return [i for i in items if i.decision != "rejected" and i.op != "drop" and i.text.strip()]


def check_stuffing(items: list[DraftItem], model: ResumeModel) -> list[Violation]:
    out: list[Violation] = []
    shown = rendered_items(items)
    total: Counter[str] = Counter()
    for it in shown:
        out += check_hygiene(it.id, it.text)
        counts = term_counts(it.text)
        if it.role != "headline":  # a surfaced real title repeats text that is already counted
            total.update(counts)
        src = term_counts("\n".join(model.spans[s].text for s in it.sources if s in model.spans))
        for c, n in counts.items():
            if n > max(src.get(c, 0), 1):
                out.append(Violation(item_id=it.id, code="keyword_overuse", token=c))
        if it.role != "skill" and it.section != "skills":
            parts = [p for p in _SEP.split(it.text) if p.strip()]
            if len(parts) > MAX_LIST_TERMS:
                out.append(Violation(item_id=it.id, code="keyword_block", token=str(len(parts))))
    original = source_term_counts(model)
    implied = {i.implication.target for i in shown if i.implication}
    for c, n in total.items():
        cap = (
            MAX_IMPLIED_TERM
            if c in implied
            else max(original.get(c, 0), len(model.facts.skills.get(c, [])), MAX_TERM_FLOOR)
        )
        if n > cap:
            out.append(
                Violation(item_id=None, code="keyword_overuse", token=c, message=f"{n} > {cap}")
            )
    seen: Counter[str] = Counter()
    for it in shown:
        if it.role == "skill":
            # One skill entry can contain both a full name and its acronym.
            seen.update(set(term_counts(it.text)) or {it.text.strip().lower()})
    for k, n in seen.items():
        if n > 1:
            out.append(Violation(item_id=None, code="duplicate_skill", token=k))
    return out
