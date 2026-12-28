"""Grounding checker (plan 16b2): rejects anything not in the source or a verified implication."""

import re
from collections.abc import Callable, Sequence

from app.nlp.implications import ImplicationGraph, get_implications
from app.nlp.stem import stem
from app.rewrite.check_fact_rules import (
    confirmed_job_skills,
    engine_user_fact_rules,
    llm_user_fact_rules,
    user_fact_rules,
)
from app.rewrite.check_facts import (
    HEADINGS,
    check_facts,
    check_hygiene,
    resume_years,
    source_view,
    summary_grounding_span_ids,
    summary_source_view,
)
from app.rewrite.check_implications import verify_implication
from app.rewrite.check_location import contact_rules, duplicate_rules, reuse_rules
from app.rewrite.check_structure import check_structure
from app.rewrite.effective import effective_items
from app.rewrite.evidence import find_evidence
from app.rewrite.facts import extract_facts
from app.rewrite.glue import GLUE_STEMS
from app.rewrite.hygiene import STANDARD_SKILL_LABELS
from app.rewrite.normalize import squash, words
from app.rewrite.stuffing import check_stuffing
from app.schemas import DraftItem, JobAnalysis, ResumeDraft, ResumeModel, UserFact, UserLocation
from app.schemas.rewrite import Violation

GraphLoader = Callable[[], ImplicationGraph | None]
_NEG = frozenset({"no", "not", "never", "without", "none", "nor", "cannot", "n't"})
_TECH_STACK_STEMS = frozenset({stem("tech"), stem("stack")})


def _v(item: DraftItem, code: str, msg: str, tok: str | None = None) -> Violation:
    return Violation(item_id=item.id, code=code, token=tok, message=msg)


def _condense_ok(item: DraftItem, src_text: str) -> bool:
    out_w = [w.lower() for w in words(item.text)]
    src_w = [w.lower() for w in words(src_text)]
    it = iter(src_w)
    if not all(w in it for w in out_w) or not out_w:  # subsequence of source tokens
        return False
    if any(w in _NEG for w in src_w) and not any(w in _NEG for w in out_w):
        return False
    nums = re.findall(r"\d[\d,.]*", src_text)
    kept = [n for n in nums if n in item.text]
    return len(kept) in (0, len(nums))


def _op_rules(item: DraftItem, model: ResumeModel, src_text: str) -> list[Violation]:
    t, op = squash(item.text), item.op
    if item.role in ("name", "contact") and op != "keep":
        return [_v(item, "contact_modified", "name/contact only admit keep")]
    if op in ("keep", "reorder") and t != squash(src_text.replace("\n", " ")):
        return [_v(item, "text_changed", f"{op} must copy the source")]
    if op == "condense" and not _condense_ok(item, src_text):
        return [_v(item, "condense_invalid", "not a safe subsequence of the source")]
    if op == "normalize_heading" and (item.role != "heading" or t not in HEADINGS):
        return [_v(item, "bad_heading", t)]
    return []


def _reuse_rules(item: DraftItem, facts: Sequence[UserFact]) -> list[Violation]:
    """Engine output never contains, reuses or impersonates a user fact."""
    t = squash(item.text)
    if item.origin == "user" or item.user_fact_id:
        return [_v(item, "user_fact_reused", "only a user_fact item may carry user text")]
    stm = {squash(f.statement) for f in facts if f.statement}
    return (
        [_v(item, "user_fact_reused", "engine item repeats a user statement")]
        if item.op != "keep" and t in stm
        else []
    )


def _skill_label_rules(
    item: DraftItem, model: ResumeModel, job: JobAnalysis | None, facts: Sequence[UserFact]
) -> list[Violation]:
    """Verify synthetic or normalized `skill_group_label` items (Phase 2.3.4 / Prompt C)."""
    out: list[Violation] = []
    bad_src = [s for s in item.sources if s not in model.spans]
    if bad_src:
        return [_v(item, "unknown_source", bad_src[0], bad_src[0])]
    t = squash(item.text)
    if item.section != "skills" or not t or t.endswith(":"):
        return [_v(item, "bad_heading", t)]
    w = words(t)
    if not 1 <= len(w) <= 4:
        return [_v(item, "bad_heading", t)]
    if item.origin == "engine" and not item.sources and t not in STANDARD_SKILL_LABELS:
        return [_v(item, "bad_heading", t)]
    out += check_hygiene(item.id, t)
    f = extract_facts(t)
    if f.numbers or f.dates or f.degrees:
        out.append(_v(item, "bad_heading", t))
    allowed_skills = set(model.facts.skills) | set(confirmed_job_skills(facts, job, model))
    for s in f.skills:
        if s not in allowed_skills:
            out.append(_v(item, "new_skill", f"new_skill: {s}", s))
    return out


def _context_for(item: DraftItem, model: ResumeModel) -> str:
    if item.entry_id:
        return " ".join(sp.text for sp in model.spans.values() if sp.entry_id == item.entry_id)
    if item.section == "skills":
        return " ".join(model.spans[s].text for s in model.skills if s in model.spans)
    return ""


def verify_item(
    item: DraftItem,
    model: ResumeModel,
    job: JobAnalysis | None = None,
    *,
    graph: ImplicationGraph | None = None,
    allow_likely: bool = False,
    user_facts: Sequence[UserFact] = (),
    user_location: UserLocation | None = None,
) -> list[Violation]:
    """Item-level violations (revertible). `graph` is the already loaded implications graph."""
    out: list[Violation] = []
    if item.op == "user_fact":
        return user_fact_rules(item, user_facts, job, model)
    if item.user_fact_id is not None and item.op == "rephrase":
        if item.origin == "llm":
            return llm_user_fact_rules(item, user_facts, job, model)
        if item.origin == "engine":
            return engine_user_fact_rules(item, user_facts, job, model)
    if item.op == "user_contact":
        return contact_rules(item, user_location)
    out += _reuse_rules(item, user_facts)
    out += reuse_rules(item, model, user_location)
    if item.role == "skill_group_label" and item.op == "normalize_heading":
        return out + _skill_label_rules(item, model, job, user_facts)
    heading = item.role == "heading" and item.op == "normalize_heading"
    if not item.sources and not heading:
        return [_v(item, "missing_source", "an item needs at least one source span")]
    bad = [s for s in item.sources if s not in model.spans]
    if bad:
        return [_v(item, "unknown_source", bad[0], bad[0])]
    llm = item.origin == "llm"
    if llm and item.op == "compose_summary":
        if item.role != "summary" or len(item.text) > 600:
            return out + [_v(item, "llm_op_not_allowed", "invalid LLM summary item")]
        extra_confirmed = confirmed_job_skills(user_facts, job, model)
        grounding_spans = set(summary_grounding_span_ids(model, item.text))
        src = summary_source_view(
            model,
            [sid for sid in item.sources if sid in grounding_spans],
            extra_skills=extra_confirmed,
            max_years=resume_years(model),
        )
        out += check_hygiene(item.id, item.text)
        out += check_facts(
            item.id,
            item.text,
            src,
            allow_alias_swap=True,
            template_ok=True,
            extra_stems=GLUE_STEMS,
        )
        return out
    src = source_view(model, item.sources)
    out += _op_rules(item, model, src.text)
    if llm and item.op not in ("rephrase", "compose_summary"):
        out.append(_v(item, "llm_op_not_allowed", f"an LLM item cannot use {item.op}"))
    extra: frozenset[str] = frozenset()
    if item.op == "imply":
        out += verify_implication(item, model, job, graph, allow_likely=allow_likely)
        if item.implication:
            extra = frozenset({item.implication.target})
    elif item.implication is not None:
        out.append(_v(item, "implication_wording", "implication on a non-imply item"))
    if not heading and item.op != "drop":
        stems_extra = GLUE_STEMS if llm else frozenset()
        if item.role == "entry_tech_stack":
            stems_extra = stems_extra | _TECH_STACK_STEMS
        out += check_facts(
            item.id,
            item.text,
            src,
            extra_skills=extra,
            allow_alias_swap=item.op in ("rephrase", "surface", "compose_summary"),
            template_ok=item.op in ("compose_summary", "imply") and item.role == "summary",
            extra_stems=stems_extra,
            context_text=_context_for(item, model),
        )
    return out


def _check_implied_list(
    draft: ResumeDraft, model: ResumeModel, g: ImplicationGraph | None, allow_likely: bool
) -> list[Violation]:
    out: list[Violation] = []
    for imp in draft.implied:
        if imp.evidence.kind != "implied" or imp.status == "rejected":
            continue
        ev = find_evidence(imp.canonical, model, allow_likely=allow_likely, graph=g)
        if g is None:
            out.append(Violation(code="implication_unavailable", token=imp.canonical))
        elif ev.kind != "implied" or [(h.source, h.target) for h in ev.chain] != [
            (h.source, h.target) for h in imp.evidence.chain
        ]:
            code = "implication_not_needed" if ev.kind == "direct" else "implication_missing"
            out.append(Violation(code=code, token=imp.canonical, message="implied list mismatch"))
    return out


def verify_draft(
    draft: ResumeDraft,
    model: ResumeModel,
    job: JobAnalysis | None = None,
    *,
    graph_loader: GraphLoader = get_implications,
    allow_likely: bool = False,
    complete: bool = False,
    user_facts: Sequence[UserFact] = (),
    user_location: UserLocation | None = None,
) -> list[Violation]:
    """All violations of a draft. Never trusts the engine: everything is recomputed."""
    g = graph_loader()
    out: list[Violation] = []
    if draft.model_sha256 != model.source_sha256:
        out.append(Violation(code="model_mismatch", message="draft built from another resume"))
    if g is not None and draft.implications_version and draft.implications_version != g.version:
        out.append(Violation(code="implication_version_mismatch", token=draft.implications_version))
    items = effective_items(draft.items, model, user_facts=user_facts, job=job)
    for it in items:
        out += verify_item(
            it,
            model,
            job,
            graph=g,
            allow_likely=allow_likely,
            user_facts=user_facts,
            user_location=user_location,
        )
    out += duplicate_rules(items)
    out += check_structure(draft.model_copy(update={"items": items}), model, complete=complete)
    tech_stack_ids = {i.id for i in items if i.role == "entry_tech_stack"}
    out += [
        v
        for v in check_stuffing(items, model)
        if not (v.code == "keyword_block" and v.item_id in tech_stack_ids)
    ]
    out += _check_implied_list(draft, model, g, allow_likely)
    seen: set[tuple[str | None, str, str | None]] = set()
    uniq = []
    for v in out:
        k = (v.item_id, v.code, v.token)
        if k not in seen:
            seen.add(k)
            uniq.append(v)
    return uniq
