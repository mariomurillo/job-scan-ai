"""Implication verification table (plan 16b2). Recomputes every hop; fails closed."""

from app.nlp.implications import MAX_HOPS, ImplicationGraph
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.normalize import squash
from app.schemas import AppliedImplication, DraftItem, JobAnalysis, ResumeModel
from app.schemas.rewrite import Violation

FORBIDDEN_ROLES = frozenset(
    {"name", "headline", "contact", "entry_title", "entry_company", "entry_dates",
     "entry_location", "education", "cert", "heading"}
)  # fmt: skip


def _v(item_id: str | None, code: str, msg: str, tok: str | None = None) -> Violation:
    return Violation(item_id=item_id, code=code, token=tok, message=msg)


def _check_chain(
    iid: str, ai: AppliedImplication, g: ImplicationGraph, allow_likely: bool
) -> list[Violation]:
    chain = ai.chain
    if not chain:
        return [_v(iid, "implication_missing", "empty chain")]
    if len(chain) > MAX_HOPS:
        return [_v(iid, "implication_too_long", f"{len(chain)} hops")]
    rels = {(r.source, r.target): r for r in g.relations}
    out: list[Violation] = []
    for h in chain:
        r = rels.get((h.source, h.target))
        back = rels.get((h.target, h.source))
        if r is None or r.kind != "implies":
            if back is not None and back.kind == "implies":
                out.append(_v(iid, "implication_wrong_direction", f"{h.source}->{h.target}"))
            else:
                out.append(_v(iid, "implication_missing", f"{h.source}->{h.target}"))
        elif r.tier != h.tier:
            out.append(_v(iid, "implication_missing", f"tier mismatch {h.source}->{h.target}"))
        elif r.tier == "likely" and (not allow_likely or len(chain) > 1):
            out.append(_v(iid, "implication_weak_chain", f"likely hop {h.source}->{h.target}"))
    if len(chain) == 2 and chain[0].target != chain[1].source:
        out.append(_v(iid, "implication_weak_chain", "hops do not chain"))
    return out


def _check_anchor(
    iid: str, item: DraftItem, ai: AppliedImplication, m: ResumeModel
) -> list[Violation]:
    direct = set(m.facts.skills.get(ai.anchor, ()))
    ok = (
        ai.chain
        and ai.anchor == ai.chain[0].source
        and bool(direct)
        and bool(ai.anchor_spans)
        and set(ai.anchor_spans) <= direct
        and set(ai.anchor_spans) <= set(item.sources)
    )
    return [] if ok else [_v(iid, "implication_unanchored", f"anchor {ai.anchor}")]


def _check_wording(
    iid: str, item: DraftItem, ai: AppliedImplication, m: ResumeModel
) -> list[Violation]:
    skills = load_taxonomy().skills
    b = skills.get(ai.target)
    if b is None:
        return [_v(iid, "implication_missing", f"unknown skill {ai.target}")]
    bad = [_v(iid, "implication_wording", f"{ai.form} form violated", b.display)]
    if item.role in FORBIDDEN_ROLES:
        return bad
    text = squash(item.text)
    if ai.form == "skills_item":
        ok = item.role == "skill" and text == b.display
    elif ai.form == "inline_paren":
        ok = (
            item.role == "bullet"
            and len(item.sources) == 1
            and _inline_ok(text, item, ai, m, b.display)
        )
    else:
        ok = (
            item.role == "summary"
            and text.startswith("Experienced with ")
            and text.count(f"({b.display})") == 1
        )
    return [] if ok else bad


def _inline_ok(
    text: str, item: DraftItem, ai: AppliedImplication, m: ResumeModel, disp: str
) -> bool:
    orig = squash(m.spans[item.sources[0]].text) if item.sources[0] in m.spans else ""
    ends = [
        x.end
        for x in load_taxonomy().matcher.find(orig)
        if x.canonical == ai.anchor and x.match_type == "exact"
    ]
    return bool(ends) and text == orig[: ends[0]] + f" ({disp})" + orig[ends[0] :]


def verify_implication(
    item: DraftItem,
    model: ResumeModel,
    job: JobAnalysis | None,
    graph: ImplicationGraph | None,
    *,
    allow_likely: bool = False,
) -> list[Violation]:
    """Violations of one `imply` item; any failure means the item (and B) must be rejected."""
    iid, ai = item.id, item.implication
    if ai is None:
        return [_v(iid, "implication_missing", "imply item without implication")]
    g = graph
    if g is None:
        return [_v(iid, "implication_unavailable", "implications data not loaded (fail closed)")]
    if ai.data_version != g.version:
        return [_v(iid, "implication_version_mismatch", f"{ai.data_version} != {g.version}")]
    out = _check_chain(iid, ai, g, allow_likely)
    if out:
        return out
    out += _check_anchor(iid, item, ai, model)
    if ai.target != ai.chain[-1].target:
        out.append(_v(iid, "implication_missing", "target is not the end of the chain"))
    needed = ai.target not in model.facts.skills and (
        job is None or any(s.canonical == ai.target for s in job.skills)
    )
    if not needed:
        out.append(_v(iid, "implication_not_needed", ai.target))
    return out + _check_wording(iid, item, ai, model)
