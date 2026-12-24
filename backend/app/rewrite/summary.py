"""Step 7: summary from fixed templates filled with literal resume text (plan 16c)."""

from collections import Counter

from app.nlp.taxonomy import load_taxonomy
from app.rewrite.builder import Builder
from app.rewrite.config import SURFACE_MAX, SURFACE_MIN
from app.rewrite.explain import REASON_HEADING, REASON_SUMMARY
from app.rewrite.normalize import squash
from app.rewrite.relevance import exact_canonicals
from app.rewrite.stuffing import MAX_TERM_FLOOR, source_term_counts, term_counts
from app.schemas import DraftItem, JobAnalysis


def literal(b: Builder, canonical: str) -> tuple[str, list[str]] | None:
    """The resume's own spelling of a skill (first exact match) and all its evidence spans."""
    ids = list(b.model.facts.skills.get(canonical, ()))
    for sid in sorted(ids, key=lambda s: (b.model.spans[s].start, s)):
        txt = squash(b.model.spans[sid].text)
        for m in load_taxonomy().matcher.find(txt):
            if m.canonical == canonical and m.match_type == "exact":
                return txt[m.start : m.end], ids
    return None


def _rendered_counts(b: Builder) -> Counter[str]:
    c: Counter[str] = Counter()
    for it in b.items:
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
    """Insert sentence items (and a Summary heading when the resume has none)."""
    pos, exists = summary_insert_pos(b)
    new = list(sentences)
    if not exists:
        head = DraftItem(
            id=b.new_item_id(), section="summary", role="heading", text="Summary",
            op="normalize_heading", decision="pending", reason=REASON_HEADING,
        )  # fmt: skip
        new = [head, *new]
    b.items[pos:pos] = new
    return new


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def compose_summary(b: Builder, job: JobAnalysis, excluded: set[str]) -> None:
    have = b.model.facts.skills
    in_summary = exact_canonicals(" ".join(i.text for i in b.items if i.role == "summary"))
    counts = _rendered_counts(b)
    original = source_term_counts(b.model)
    picked: list[tuple[str, str, list[str]]] = []
    for s in sorted(job.skills, key=lambda s: (-s.importance, s.canonical)):
        c = s.canonical
        if c in excluded or c not in have or c in in_summary or len(picked) >= SURFACE_MAX:
            continue
        if counts[c] + 1 > max(original[c], len(have[c]), MAX_TERM_FLOOR):
            continue  # no room under the repeated-term cap
        lit = literal(b, c)
        if lit is not None:
            picked.append((c, lit[0], lit[1]))
    if len(picked) < SURFACE_MIN:
        return
    spans = sorted({sid for _, _, ids in picked for sid in ids})
    text = f"Experienced with {_join([p[1] for p in picked])}."
    item = DraftItem(
        id=b.new_item_id(), section="summary", role="summary", text=text, sources=spans,
        op="compose_summary", decision="pending", reason=REASON_SUMMARY,
    )  # fmt: skip
    new = place_summary(b, [item])
    b.add_change(
        op="compose_summary", item_ids=[i.id for i in new], after=text, sources=spans,
        keywords=[p[0] for p in picked], reason=REASON_SUMMARY, decision="pending",
    )  # fmt: skip
