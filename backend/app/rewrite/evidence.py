"""Evidence of a skill in a resume: direct, implied by a curated chain, or none (plan 16b3).

Direct evidence is an `exact` match recorded in `ResumeModel.facts.skills` (stem matches
and keywords without canonical never reach it). Implied evidence is always anchored on
direct evidence of another skill; the `likely` tier is off unless explicitly enabled.
"""

from app.nlp.implications import ImplicationGraph, get_implications
from app.schemas import Evidence, ImplicationHop, ResumeModel, SpanId


def _first_start(model: ResumeModel, spans: list[SpanId]) -> int:
    starts = [model.spans[s].start for s in spans if s in model.spans]
    return min(starts) if starts else 10**12


def find_evidence(
    canonical: str,
    model: ResumeModel,
    *,
    allow_likely: bool = False,
    graph: ImplicationGraph | None = None,
) -> Evidence:
    skills = model.facts.skills
    if canonical in skills:
        return Evidence(kind="direct", spans=list(skills[canonical]))
    g = graph if graph is not None else get_implications()
    if g is None:  # implications disabled: strict mode
        return Evidence(kind="none")
    chains = g.chains_to(canonical, set(skills), allow_likely=allow_likely)
    if not chains:
        return Evidence(kind="none")

    def rank(chain: list[ImplicationHop]) -> tuple[int, int, int, str, list[str]]:
        anchor = chain[0].source
        return (
            len(chain),
            -sum(h.tier == "strong" for h in chain),
            _first_start(model, skills[anchor]),
            anchor,
            [h.target for h in chain],
        )

    best = min(chains, key=rank)
    anchor = best[0].source
    return Evidence(kind="implied", spans=list(skills[anchor]), chain=best, anchor=anchor)
