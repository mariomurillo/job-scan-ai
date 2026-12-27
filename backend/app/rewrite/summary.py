"""Step 7: summary from fixed templates filled with literal resume text (plan 16c / Phase 2)."""

import re
from collections import Counter

from app.nlp.taxonomy import load_taxonomy
from app.rewrite.builder import Builder
from app.rewrite.config import SURFACE_MAX, SURFACE_MIN
from app.rewrite.explain import REASON_HEADING, REASON_SUMMARY
from app.rewrite.normalize import squash
from app.rewrite.relevance import exact_canonicals
from app.rewrite.stuffing import MAX_TERM_FLOOR, source_term_counts, term_counts
from app.schemas import DraftItem, JobAnalysis

SUMMARY_ADJECTIVE_DENY: frozenset[str] = frozenset(
    {
        "reliable",
        "scalable",
        "fast",
        "agile",
        "refactoring",
        "debugging",
        "troubleshooting",
    }
)
_TEMPLATE_SUMMARY_RE = re.compile(
    r"^(?:Experienced with|Core strengths in|Proficient in)\s+.+\.$", re.IGNORECASE
)
_MAX_PROSE_SENTENCES = 3
_MAX_PROSE_WORDS = 75


def literal(b: Builder, canonical: str) -> tuple[str, list[str]] | None:
    """The resume's own spelling of a skill (first exact match) and all its evidence spans."""
    ids = list(b.model.facts.skills.get(canonical, ()))
    for sid in sorted(ids, key=lambda s: (b.model.spans[s].start, s)):
        txt = squash(b.model.spans[sid].text)
        for m in load_taxonomy().matcher.find(txt):
            if m.canonical == canonical and m.match_type == "exact":
                return txt[m.start : m.end], ids
    return None


def _rendered_counts(
    b: Builder, *, exclude_ids: set[str] | frozenset[str] = frozenset()
) -> Counter[str]:
    c: Counter[str] = Counter()
    for it in b.items:
        if it.id in exclude_ids:
            continue
        if it.op != "drop" and it.role != "headline":
            c.update(term_counts(it.text))
    return c


def summary_insert_pos(b: Builder) -> tuple[int, bool]:
    """(list position for new summary sentences, whether a summary section already exists)."""
    last = [p for p, i in enumerate(b.items) if i.role == "summary"]
    if last:
        return last[-1] + 1, True
    for p, i in enumerate(b.items):
        if i.section != "contact":
            return p, False
    return len(b.items), False


def place_summary(b: Builder, sentences: list[DraftItem]) -> list[DraftItem]:
    """Insert sentence items (and a Professional Summary heading when the resume has none)."""
    pos, exists = summary_insert_pos(b)
    new = list(sentences)
    if not exists:
        head = DraftItem(
            id=b.new_item_id(),
            section="summary",
            role="heading",
            text="Professional Summary",
            op="normalize_heading",
            decision="pending",
            reason=REASON_HEADING,
        )
        new = [head, *new]
    b.items[pos:pos] = new
    return new


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def compose_summary(b: Builder, job: JobAnalysis, excluded: set[str]) -> None:
    existing = [
        i for i in b.items if i.role == "summary" and i.op != "drop" and i.decision != "rejected"
    ]
    template_items = [i for i in existing if _TEMPLATE_SUMMARY_RE.match(i.text.strip())]
    prose_items = [i for i in existing if i not in template_items]
    prose_words = sum(len(i.text.split()) for i in prose_items)
    if len(prose_items) >= _MAX_PROSE_SENTENCES or prose_words > _MAX_PROSE_WORDS:
        return

    have = b.model.facts.skills
    in_prose = exact_canonicals(" ".join(i.text for i in prose_items))
    replace_target = template_items[0] if template_items else None
    exclude_ids = {replace_target.id} if replace_target is not None else set()
    counts = _rendered_counts(b, exclude_ids=exclude_ids)
    original = source_term_counts(b.model)

    picked: list[tuple[str, str, list[str]]] = []
    for s in sorted(job.skills, key=lambda s: (-s.importance, s.canonical)):
        c = s.canonical
        if s.category != "hard" or c in SUMMARY_ADJECTIVE_DENY:
            continue
        if c in excluded or c not in have or c in in_prose or len(picked) >= SURFACE_MAX:
            continue
        if counts[c] + 1 > max(original[c], len(have[c]), MAX_TERM_FLOOR):
            continue  # no room under the repeated-term cap
        lit = literal(b, c)
        if lit is not None:
            picked.append((c, lit[0], lit[1]))
    if len(picked) < SURFACE_MIN:
        return

    spans = sorted({sid for _, _, ids in picked for sid in ids})
    text = f"Core strengths in {_join([p[1] for p in picked])}."

    if replace_target is not None:
        existing_canons = exact_canonicals(replace_target.text)
        picked_canons = {p[0] for p in picked}
        if picked_canons <= existing_canons:
            return  # round-trip idempotent: existing template line already covers top skills
        before = replace_target.text
        merged_spans = sorted({*replace_target.sources, *spans})
        replace_target.op = "compose_summary"
        replace_target.text = text
        replace_target.sources = merged_spans
        replace_target.decision = "pending"
        replace_target.reason = REASON_SUMMARY
        b.add_change(
            op="compose_summary",
            item_ids=[replace_target.id],
            before=before,
            after=text,
            sources=merged_spans,
            keywords=[p[0] for p in picked],
            reason=REASON_SUMMARY,
            decision="pending",
        )
        return

    item = DraftItem(
        id=b.new_item_id(),
        section="summary",
        role="summary",
        text=text,
        sources=spans,
        op="compose_summary",
        decision="pending",
        reason=REASON_SUMMARY,
    )
    new = place_summary(b, [item])
    b.add_change(
        op="compose_summary",
        item_ids=[i.id for i in new],
        after=text,
        sources=spans,
        keywords=[p[0] for p in picked],
        reason=REASON_SUMMARY,
        decision="pending",
    )
