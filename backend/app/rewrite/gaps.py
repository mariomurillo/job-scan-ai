"""Step 9: gaps. Job skills the resume lacks and cannot imply (plan 16c)."""

from app.nlp.implications import ImplicationGraph
from app.rewrite.evidence import find_evidence
from app.rewrite.explain import gap_suggestion
from app.schemas import Gap, ResumeModel, SkillMatch


def compute_gaps(
    matches: list[SkillMatch],
    model: ResumeModel,
    g: ImplicationGraph | None,
    *,
    allow_likely: bool,
) -> list[Gap]:
    out: list[Gap] = []
    for m in matches:
        if m.matched or m.excluded:
            continue
        if find_evidence(m.canonical, model, allow_likely=allow_likely, graph=g).kind != "none":
            continue
        rel = [r for r in (g.related_to(m.canonical) if g else []) if r in model.facts.skills]
        out.append(
            Gap(
                canonical=m.canonical, display=m.display, category=m.category,
                importance=m.importance, suggestion=gap_suggestion(m.display, m.category),
                related_to=rel,
            )
        )  # fmt: skip
    return sorted(out, key=lambda x: (-x.importance, x.canonical))
