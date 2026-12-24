"""Step 4: surface implied skills with the three allowed wordings (plan 16c)."""

from app.nlp.implications import ImplicationGraph
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.builder import Builder
from app.rewrite.config import IMPLY_MAX
from app.rewrite.evidence import find_evidence
from app.rewrite.explain import imply_reason
from app.rewrite.normalize import squash
from app.rewrite.summary import literal, place_summary
from app.schemas import AppliedImplication, DraftItem, Evidence, ImpliedSkill, JobAnalysis
from app.schemas.job import JobSkill


def implied_candidates(
    b: Builder, job: JobAnalysis, g: ImplicationGraph | None, excluded: set[str], likely: bool
) -> list[tuple[JobSkill, Evidence]]:
    out: list[tuple[JobSkill, Evidence]] = []
    for s in sorted(job.skills, key=lambda s: (-s.importance, s.canonical)):
        if s.canonical in excluded or s.canonical in b.model.facts.skills:
            continue
        ev = find_evidence(s.canonical, b.model, allow_likely=likely, graph=g)
        if ev.kind == "implied":
            out.append((s, ev))
    return out


def _inline_text(orig: str, anchor: str, disp: str) -> str | None:
    for m in load_taxonomy().matcher.find(orig):
        if m.canonical == anchor and m.match_type == "exact":
            return orig[: m.end] + f" ({disp})" + orig[m.end :]
    return None


def _ai(n: int, s: JobSkill, ev: Evidence, form: str, spans: list[str], g: ImplicationGraph):  # type: ignore[no-untyped-def]
    assert ev.anchor is not None
    return AppliedImplication(
        id=f"i{n}", target=s.canonical, chain=ev.chain, anchor=ev.anchor,
        anchor_spans=spans, form=form, data_version=g.version, 
    )  # fmt: skip


def _try_forms(
    b: Builder, s: JobSkill, ev: Evidence, n: int, g: ImplicationGraph
) -> DraftItem | None:
    skills = load_taxonomy().skills
    disp, anchor = skills[s.canonical].display, ev.anchor or ""
    direct = set(b.model.facts.skills.get(anchor, ()))
    for pos, it in enumerate(b.items):
        if it.role == "skill" and it.op != "imply" and it.sources[0] in direct:
            sid = it.sources[0]
            new = DraftItem(
                id=b.new_item_id(), section="skills", role="skill", text=disp, sources=[sid],
                op="imply", implication=_ai(n, s, ev, "skills_item", [sid], g),
            )  # fmt: skip
            b.items.insert(pos + 1, new)
            return new
    for it in b.items:
        if it.role == "bullet" and it.op in ("keep", "reorder") and it.sources[0] in direct:
            txt = _inline_text(squash(b.model.spans[it.sources[0]].text), anchor, disp)
            if txt is None:
                continue
            it.op, it.text = "imply", txt
            it.implication = _ai(n, s, ev, "inline_paren", [it.sources[0]], g)
            return it
    lit = literal(b, anchor)
    if lit is None:
        return None
    new = DraftItem(
        id=b.new_item_id(), section="summary", role="summary",
        text=f"Experienced with {lit[0]} ({disp}).", sources=sorted(direct), op="imply",
        implication=_ai(n, s, ev, "summary_paren", sorted(direct), g),
    )  # fmt: skip
    place_summary(b, [new])
    return new


def apply_implications(
    b: Builder, cands: list[tuple[JobSkill, Evidence]], g: ImplicationGraph, *, surface: bool
) -> list[ImpliedSkill]:
    skills = load_taxonomy().skills
    out: list[ImpliedSkill] = []
    for n, (s, ev) in enumerate(cands, start=1):
        change_id: str | None = None
        if surface and n <= IMPLY_MAX:
            it = _try_forms(b, s, ev, n, g)
            if it is not None and it.implication is not None:
                why = ev.chain[-1].why
                reason = imply_reason(skills[ev.anchor or ""].display, why)
                it.reason, it.decision = reason, "pending"
                ch = b.add_change(
                    op="imply", item_ids=[it.id], after=it.text, sources=list(it.sources),
                    keywords=[s.canonical], reason=reason, decision="pending",
                    implication=it.implication,
                )  # fmt: skip
                change_id = ch.id
        out.append(
            ImpliedSkill(
                canonical=s.canonical, display=skills[s.canonical].display,
                importance=s.importance, evidence=ev, change_id=change_id,
            )
        )  # fmt: skip
    return out
