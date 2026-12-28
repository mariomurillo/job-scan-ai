"""Optional LLM polish & synthesis step (plan 16d + Phase 4).

Runs up to three fail-closed verified operations when `use_llm=True`:
- Call A: Bullet & redacted UserFact grammar/action-verb polishing (`rewrite_edits`).
- Call B: Cohesive 3-4 line tailored Professional Summary synthesis (`summary_synthesis`).
- Call C: Optional closed-set technical skill categorization (`skill_categorization`) for
  ungrouped (>10 skills) or single oversized (>12 skills) technical skill buckets.

Every output passes `verify_item` and `enforce_draft(..., complete=True)`; any invalid edit
degrades cleanly to the deterministic draft. Never logs prompts, answers, or item text.
"""

import logging
from collections import Counter, deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.llm._common import BaseAdapter
from app.llm.base import TextCompleter
from app.llm.errors import ProviderError
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.check_fact_rules import confirmed_job_skills
from app.rewrite.check_facts import resume_years, summary_grounding_span_ids
from app.rewrite.checker import verify_item
from app.rewrite.confirmable import job_skill
from app.rewrite.enforce import enforce_draft
from app.rewrite.hygiene import skill_groups
from app.rewrite.llm_prompt import (
    EDITS_SCHEMA,
    MAX_EDIT_CHARS,
    MAX_GROWTH,
    SKILL_GROUPS_SCHEMA,
    SUMMARY_SCHEMA,
    ParsedSkillGroup,
    build_jd_target,
    build_rewrite_prompt,
    build_skill_groups_prompt,
    build_summary_prompt,
    parse_edits,
    parse_skill_groups,
    parse_summary,
    select_bullets_for_polish,
)
from app.rewrite.normalize import squash
from app.rewrite.recency import chronological_entry_ids
from app.rewrite.redact import (
    COMPANY,
    MARKER,
    LlmPayload,
    redact_for_llm,
    redact_text,
    restore,
    terms_and_companies,
)
from app.rewrite.rescore import estimate_scores
from app.rewrite.stuffing import MAX_IMPLIED_TERM, MAX_TERM_FLOOR, source_term_counts, term_counts
from app.rewrite.types import RewriteOptions, RewriteResult
from app.schemas import (
    Change,
    DraftItem,
    JobAnalysis,
    ParsedDocument,
    ResumeDraft,
    ResumeModel,
    UserFact,
    UserLocation,
)
from app.schemas.rewrite import Decision

logger = logging.getLogger("resumatch.rewrite")
REASON = "AI wording: same facts as your resume, phrased differently."


@dataclass
class LlmOutcome:
    result: RewriteResult
    accepted: int = 0
    rejected: int = 0
    warnings: list[str] = field(default_factory=list)
    codes: list[str] = field(default_factory=list)


def _call_complete(
    completer: TextCompleter,
    prompt: str,
    *,
    schema: dict[str, Any],
    max_tokens: int,
    task: str,
) -> str | None:
    if isinstance(completer, BaseAdapter):
        return completer.complete(prompt, None, schema=schema, max_tokens=max_tokens, task=task)
    return completer.complete(prompt, None, schema=schema)


def _allowed_terms(
    model: ResumeModel, job: JobAnalysis, facts: Sequence[UserFact] = ()
) -> list[str]:
    confirmed = confirmed_job_skills([f for f in facts if f.target == "bullet"], job, model)
    allowed_canons = set(model.facts.skills) | set(confirmed)
    return [s.display for s in job.skills if s.canonical in allowed_canons]


def _placeholders_ok(sent: str, new: str) -> bool:
    if set(COMPANY.findall(sent)) != set(COMPANY.findall(new)):
        return False
    return not [t for t in MARKER.findall(new) if not t.startswith("COMPANY_")]


def _candidate(
    base: DraftItem,
    text: str,
    payload: LlmPayload,
    model: ResumeModel,
    job: JobAnalysis,
    facts: Sequence[UserFact],
    codes: list[str],
    loc: UserLocation | None = None,
    *,
    allow_likely: bool = False,
) -> DraftItem | None:
    li = next(i for i in payload.items if i.id == base.id)
    if not _placeholders_ok(li.text, text):
        codes.append("company_placeholder_mismatch")
        return None
    final = restore(text, payload.companies)
    if len(final) > MAX_EDIT_CHARS or len(final) > MAX_GROWTH * len(li.original):
        codes.append("edit_too_long")
        return None
    item = base.model_copy(
        update={
            "text": final,
            "op": "rephrase",
            "origin": "llm",
            "decision": "pending",
            "reason": REASON,
            "implication": None,
        }
    )
    vs = verify_item(
        item, model, job, allow_likely=allow_likely, user_facts=facts, user_location=loc
    )
    codes += [v.code for v in vs]
    return None if vs else item


def _next_change_num(changes: Sequence[Change]) -> int:
    return max((int(c.id[1:]) for c in changes if c.id[1:].isdigit()), default=0)


def _next_item_num(items: Sequence[DraftItem]) -> int:
    return max((int(i.id[1:]) for i in items if i.id[1:].isdigit()), default=0)


def detach_superseded_item_changes(changes: list[Change], replaced_ids: set[str]) -> list[Change]:
    """Detach `replaced_ids` from prior reorder/user_fact/engine-rephrase changes."""
    cleaned: list[Change] = []
    for ch in changes:
        if not (replaced_ids & set(ch.item_ids)):
            cleaned.append(ch)
            continue
        if ch.op == "user_fact":
            rem = [iid for iid in ch.item_ids if iid not in replaced_ids]
            cleaned.append(ch.model_copy(update={"item_ids": rem}))
            continue
        if ch.op in ("reorder", "rephrase"):
            rem = [iid for iid in ch.item_ids if iid not in replaced_ids]
            if rem:
                cleaned.append(ch.model_copy(update={"item_ids": rem}))
            continue
        cleaned.append(ch)
    return cleaned


def _assemble(
    draft_items: list[DraftItem], new: dict[str, DraftItem], draft: RewriteResult
) -> tuple[list[DraftItem], list[Change]]:
    assert draft.draft is not None
    items = [new.get(i.id, i) for i in draft_items]
    changes = detach_superseded_item_changes(list(draft.draft.changes), set(new))
    n = _next_change_num(changes)
    by_id = {i.id: i for i in draft_items}
    for k, (iid, it) in enumerate(new.items(), 1):
        changes.append(
            Change(
                id=f"c{n + k}",
                op="rephrase",
                item_ids=[iid],
                sources=list(it.sources),
                before=by_id[iid].text,
                after=it.text,
                reason=REASON,
                decision="pending",
            )
        )
    return items, changes


def _finish_edits(
    out: LlmOutcome,
    new: dict[str, DraftItem],
    doc: ParsedDocument,
    model: ResumeModel,
    job: JobAnalysis,
    ex: set[str],
    facts: Sequence[UserFact],
    likely: bool,
    loc: UserLocation | None = None,
) -> LlmOutcome:
    result = out.result
    assert result.draft is not None
    for _ in range(3):
        if not new:
            return out
        items, changes = _assemble(list(result.draft.items), new, result)
        cand = result.draft.model_copy(update={"items": items, "changes": changes})
        checked = enforce_draft(
            cand,
            model,
            job,
            allow_likely=likely,
            complete=True,
            user_facts=facts,
            user_location=loc,
        )
        if checked.failed:
            bad = set(new)
        else:
            rej = {i.id for i in checked.items if i.decision == "rejected"}
            was = {i.id for i in result.draft.items if i.decision == "rejected"}
            bad = set(new) if rej - was - set(new) else rej & set(new)
        if bad:
            out.rejected += len(bad)
            out.codes += [v.code for v in checked.violations]
            new = {k: v for k, v in new.items() if k not in bad}
            continue
        scores = estimate_scores(
            doc,
            model,
            checked,
            job,
            ex,
            allow_likely=likely,
            user_facts=facts,
            user_location=loc,
        )
        out.result = result.model_copy(update={"draft": checked, "scores": scores})
        out.accepted += len(new)
        return out
    return out


def build_synthesized_summary_draft(
    draft: ResumeDraft,
    model: ResumeModel,
    synth_text: str,
    *,
    sources: list[str] | None = None,
    decision: Decision = "pending",
    reason: str = REASON,
) -> tuple[ResumeDraft, str] | None:
    """Replace live `role == 'summary'` items with one synthesized LLM `compose_summary` item."""
    live_summary = [
        i for i in draft.items if i.section == "summary" and i.role == "summary" and i.op != "drop"
    ]
    if not live_summary:
        return None
    anchor = live_summary[0]
    replaced_ids = {i.id for i in live_summary}
    span_ids = sources if sources is not None else summary_grounding_span_ids(model, synth_text)
    if not span_ids:
        return None

    synth_item = DraftItem(
        id=anchor.id,
        section="summary",
        role="summary",
        text=synth_text,
        sources=span_ids,
        op="compose_summary",
        origin="llm",
        decision=decision,
        reason=reason,
    )

    summary_heading_ids = {
        i.id
        for i in draft.items
        if i.section == "summary" and i.role == "heading" and i.decision == "pending"
    }
    linked_heading_ids: list[str] = []
    kept_changes: list[Change] = []
    for ch in draft.changes:
        overlap = replaced_ids & set(ch.item_ids)
        if not overlap:
            kept_changes.append(ch)
            continue
        if ch.op == "compose_summary":
            for hid in ch.item_ids:
                if hid in summary_heading_ids and hid not in linked_heading_ids:
                    linked_heading_ids.append(hid)
            continue
        rem = [iid for iid in ch.item_ids if iid not in replaced_ids]
        if rem:
            kept_changes.append(ch.model_copy(update={"item_ids": rem}))

    new_items: list[DraftItem] = []
    inserted = False
    for it in draft.items:
        if it.id in linked_heading_ids:
            new_items.append(it.model_copy(update={"decision": decision}))
            continue
        if it.id in replaced_ids:
            if not inserted:
                new_items.append(synth_item)
                inserted = True
            continue
        new_items.append(it)

    orig_summary_srcs = [
        s for s in span_ids if s in model.spans and model.spans[s].kind == "summary_sentence"
    ]
    before_text = (
        squash(" ".join(model.spans[s].text for s in orig_summary_srcs))
        if orig_summary_srcs
        else None
    )
    cid = f"c{_next_change_num(kept_changes) + 1}"
    kept_changes.append(
        Change(
            id=cid,
            op="compose_summary",
            item_ids=[*linked_heading_ids, synth_item.id],
            sources=list(span_ids),
            before=before_text,
            after=synth_text,
            reason=reason,
            decision=decision,
        )
    )
    return draft.model_copy(update={"items": new_items, "changes": kept_changes}), synth_item.id


def _summary_inputs(
    draft: ResumeDraft,
    model: ResumeModel,
    job: JobAnalysis,
    facts: Sequence[UserFact],
) -> tuple[list[str], list[str], int | None, list[str]]:
    existing_summary = [
        squash(model.spans[s].text)
        for s in sorted(
            (sid for sid in model.summary if sid in model.spans),
            key=lambda sid: (model.spans[sid].start, sid),
        )
        if squash(model.spans[s].text)
    ]
    titles: list[str] = []
    by_eid = {e.id: e for e in model.experience}
    for eid in chronological_entry_ids(model):
        entry = by_eid.get(eid)
        if entry and entry.title and entry.title in model.spans:
            t = squash(model.spans[entry.title].text)
            if t and t not in titles:
                titles.append(t)

    # Compute stuffing headroom outside summary items so synthesis avoids maxed-out terms.
    non_summary_counts: Counter[str] = Counter()
    for it in draft.items:
        if (
            it.section != "summary"
            and it.role != "headline"
            and it.op != "drop"
            and it.decision != "rejected"
            and it.text.strip()
        ):
            non_summary_counts.update(term_counts(it.text))
    orig_counts = source_term_counts(model)
    implied_targets = {
        i.implication.target
        for i in draft.items
        if i.implication is not None and i.decision != "rejected" and i.op != "drop"
    }

    def has_room(canon: str) -> bool:
        cap = (
            MAX_IMPLIED_TERM
            if canon in implied_targets
            else max(
                orig_counts.get(canon, 0), len(model.facts.skills.get(canon, [])), MAX_TERM_FLOOR
            )
        )
        return non_summary_counts[canon] + 1 <= cap

    tax = load_taxonomy().skills
    confirmed = confirmed_job_skills([f for f in facts if f.target == "bullet"], job, model)
    jd_order = {
        s.canonical: idx
        for idx, s in enumerate(sorted(job.skills, key=lambda x: (-x.importance, x.canonical)))
    }
    all_canons = sorted(
        set(model.facts.skills) | set(confirmed),
        key=lambda c: (0 if c in jd_order else 1, jd_order.get(c, 9999), c),
    )
    verified_skills: list[str] = []
    seen_disp: set[str] = set()
    for canon in all_canons:
        if not has_room(canon):
            continue
        disp: str | None = None
        jsk = job_skill(job, canon)
        if canon in tax:
            disp = tax[canon].display
        elif jsk is not None:
            disp = jsk.display
        if disp and disp.lower() not in seen_disp:
            seen_disp.add(disp.lower())
            verified_skills.append(disp)

    return existing_summary, titles, resume_years(model), verified_skills


def _apply_summary_synthesis(
    out: LlmOutcome,
    doc: ParsedDocument,
    model: ResumeModel,
    job: JobAnalysis,
    completer: TextCompleter,
    ex: set[str],
    facts: Sequence[UserFact],
    likely: bool,
    loc: UserLocation | None,
    *,
    prior_call_ran: bool,
    jd_target: dict[str, Any] | None = None,
) -> bool:
    draft = out.result.draft
    if draft is None:
        return False
    has_live_summary = any(
        i.section == "summary"
        and i.role == "summary"
        and i.op != "drop"
        and i.decision != "rejected"
        for i in draft.items
    )
    if not has_live_summary:
        return False
    existing_summary, titles, years, skills = _summary_inputs(draft, model, job, facts)
    if not existing_summary and not titles and not skills:
        return False

    terms, companies = terms_and_companies(model, doc, loc)
    prompt = build_summary_prompt(
        job.text,
        existing_summary,
        titles,
        years,
        skills,
        terms=terms,
        companies=companies,
        jd_target=jd_target,
    )
    try:
        raw = _call_complete(
            completer, prompt, schema=SUMMARY_SCHEMA, max_tokens=384, task="rewrite_b"
        )
        synth_text = parse_summary(raw)
    except (ProviderError, ValueError, TypeError, KeyError, AttributeError):
        logger.warning(
            "event=rewrite_llm_stage operation=rewrite outcome=fallback stage=summary_synthesis "
            "reason=provider_or_response_error"
        )
        if not prior_call_ran:
            out.warnings.append("llm_unavailable")
        return False
    except Exception:  # noqa: BLE001
        logger.warning(
            "event=rewrite_llm_stage operation=rewrite outcome=fallback stage=summary_synthesis "
            "reason=unexpected_error"
        )
        if not prior_call_ran:
            out.warnings.append("llm_unavailable")
        return False

    prior_CallA_summary = sum(
        1
        for i in draft.items
        if i.section == "summary" and i.role == "summary" and i.origin == "llm"
    )
    built = build_synthesized_summary_draft(draft, model, synth_text)
    if built is None:
        return False
    cand, synth_id = built
    synth_item = next(i for i in cand.items if i.id == synth_id)
    vs = verify_item(
        synth_item, model, job, allow_likely=likely, user_facts=facts, user_location=loc
    )
    if vs:
        out.rejected += 1
        out.codes += [v.code for v in vs]
        return True

    checked = enforce_draft(
        cand,
        model,
        job,
        allow_likely=likely,
        complete=True,
        user_facts=facts,
        user_location=loc,
    )
    was_rej = {i.id for i in draft.items if i.decision == "rejected"}
    now_rej = {i.id for i in checked.items if i.decision == "rejected"}
    if checked.failed or synth_id in now_rej or (now_rej - was_rej):
        out.rejected += 1
        out.codes += [v.code for v in checked.violations]
        return True

    scores = estimate_scores(
        doc,
        model,
        checked,
        job,
        ex,
        allow_likely=likely,
        user_facts=facts,
        user_location=loc,
    )
    out.result = out.result.model_copy(update={"draft": checked, "scores": scores})
    out.accepted += 1 - prior_CallA_summary
    return True


def _build_categorized_skills_draft(
    draft: ResumeDraft,
    parsed_groups: list[ParsedSkillGroup],
    *,
    decision: Decision = "pending",
) -> tuple[ResumeDraft, list[str]] | None:
    groups = skill_groups(draft.items)
    tech_groups = [g for g in groups if not g.is_spoken]
    spoken_groups = [g for g in groups if g.is_spoken]
    if len(tech_groups) != 1:
        return None
    tg = tech_groups[0]
    tech_items = [draft.items[idx] for idx in tg.skill_indices]
    pool: dict[str, deque[DraftItem]] = {}
    for it in tech_items:
        pool.setdefault(squash(it.text), deque()).append(it)

    orig_label = draft.items[tg.label_idx] if tg.label_idx is not None else None
    orig_label_sources = list(orig_label.sources) if orig_label is not None else []
    before_text = orig_label.text if orig_label is not None else None

    next_id = _next_item_num(draft.items)
    new_label_ids: list[str] = []
    categorized_tech: list[DraftItem] = []
    for g_idx, grp in enumerate(parsed_groups):
        next_id += 1
        lid = f"d{next_id}"
        new_label_ids.append(lid)
        lbl_sources = orig_label_sources if g_idx == 0 else []
        categorized_tech.append(
            DraftItem(
                id=lid,
                section="skills",
                role="skill_group_label",
                text=grp.label,
                sources=lbl_sources,
                op="normalize_heading",
                origin="llm",
                decision=decision,
                reason=REASON,
            )
        )
        for sk_text in grp.skills:
            bucket = pool.get(squash(sk_text))
            if not bucket:
                return None
            categorized_tech.append(bucket.popleft())
    if any(pool.values()):
        return None

    spoken_indices: set[int] = set()
    spoken_items: list[DraftItem] = []
    for sg in spoken_groups:
        if sg.label_idx is not None:
            spoken_indices.add(sg.label_idx)
            spoken_items.append(draft.items[sg.label_idx])
        for sidx in sg.skill_indices:
            spoken_indices.add(sidx)
            spoken_items.append(draft.items[sidx])

    skill_body_indices = [
        idx for idx, it in enumerate(draft.items) if it.section == "skills" and it.role != "heading"
    ]
    if not skill_body_indices:
        return None
    active_replaced = (
        ({tg.label_idx} if tg.label_idx is not None else set())
        | set(tg.skill_indices)
        | spoken_indices
    )
    preserved_inactive = [
        draft.items[idx] for idx in skill_body_indices if idx not in active_replaced
    ]

    first_idx, last_idx = skill_body_indices[0], skill_body_indices[-1]
    rebuilt_items = (
        list(draft.items[:first_idx])
        + categorized_tech
        + spoken_items
        + preserved_inactive
        + list(draft.items[last_idx + 1 :])
    )

    superseded_label_ids = {orig_label.id} if orig_label is not None else set()
    kept_changes = [
        ch
        for ch in draft.changes
        if not (superseded_label_ids and set(ch.item_ids) == superseded_label_ids)
    ]
    cid = f"c{_next_change_num(kept_changes) + 1}"
    kept_changes.append(
        Change(
            id=cid,
            op="normalize_heading",
            item_ids=list(new_label_ids),
            sources=orig_label_sources,
            before=before_text,
            after=", ".join(g.label for g in parsed_groups),
            reason=REASON,
            decision=decision,
        )
    )
    return draft.model_copy(update={"items": rebuilt_items, "changes": kept_changes}), new_label_ids


def restore_skill_categorization(
    old: ResumeDraft, new: ResumeDraft
) -> tuple[ResumeDraft, list[str]] | None:
    """Reuse an earlier categorization when its verified skill list still matches."""
    groups: list[ParsedSkillGroup] = []
    label_ids: set[str] = set()
    for group in skill_groups(old.items):
        if group.label_idx is None:
            continue
        label = old.items[group.label_idx]
        if label.origin != "llm" or label.op != "normalize_heading":
            continue
        label_ids.add(label.id)
        groups.append(
            ParsedSkillGroup(label.text, [old.items[i].text for i in group.skill_indices])
        )
    if not groups:
        return None
    prior_change = next(
        (
            ch
            for ch in old.changes
            if ch.op == "normalize_heading" and set(ch.item_ids) == label_ids
        ),
        None,
    )
    if prior_change is None:
        return None
    return _build_categorized_skills_draft(new, groups, decision=prior_change.decision)


def _apply_skill_categorization(
    out: LlmOutcome,
    doc: ParsedDocument,
    model: ResumeModel,
    job: JobAnalysis,
    completer: TextCompleter,
    ex: set[str],
    facts: Sequence[UserFact],
    likely: bool,
    loc: UserLocation | None,
    *,
    prior_call_ran: bool,
    jd_target: dict[str, Any] | None = None,
) -> None:
    draft = out.result.draft
    if draft is None:
        return
    groups = skill_groups(draft.items)
    tech_groups = [g for g in groups if not g.is_spoken]
    if len(tech_groups) != 1:
        return
    tg = tech_groups[0]
    count = len(tg.skill_indices)
    should_categorize = (tg.label_idx is None and count > 10) or (
        tg.label_idx is not None and count > 12
    )
    if not should_categorize:
        return

    private_facts = {f.id for f in facts if f.target == "skills"}
    if any(draft.items[idx].user_fact_id in private_facts for idx in tg.skill_indices):
        return
    verified_skill_texts = [squash(draft.items[idx].text) for idx in tg.skill_indices]
    terms, companies = terms_and_companies(model, doc, loc)
    if any(redact_text(s, terms, companies) != s or MARKER.search(s) for s in verified_skill_texts):
        return

    try:
        prompt = build_skill_groups_prompt(
            job.text,
            verified_skill_texts,
            terms=terms,
            companies=companies,
            jd_target=jd_target,
        )
        raw = _call_complete(
            completer, prompt, schema=SKILL_GROUPS_SCHEMA, max_tokens=512, task="rewrite_c"
        )
        parsed = parse_skill_groups(raw, verified_skill_texts)
    except ProviderError:
        logger.warning(
            "event=rewrite_llm_stage operation=rewrite stage=skill_categorization "
            "outcome=fallback reason=provider_error"
        )
        if not prior_call_ran:
            out.warnings.append("llm_unavailable")
        return
    except Exception:  # noqa: BLE001
        logger.warning(
            "event=rewrite_llm_stage operation=rewrite stage=skill_categorization "
            "outcome=fallback reason=invalid_response"
        )
        return

    if parsed is None:
        logger.warning(
            "event=rewrite_llm_stage operation=rewrite stage=skill_categorization "
            "outcome=fallback reason=invalid_response"
        )
        return

    built = _build_categorized_skills_draft(draft, parsed)
    if built is None:
        return
    cand, label_ids = built
    for lid in label_ids:
        lbl_item = next(i for i in cand.items if i.id == lid)
        vs = verify_item(
            lbl_item, model, job, allow_likely=likely, user_facts=facts, user_location=loc
        )
        if vs:
            out.rejected += 1
            out.codes += [v.code for v in vs]
            return

    checked = enforce_draft(
        cand,
        model,
        job,
        allow_likely=likely,
        complete=True,
        user_facts=facts,
        user_location=loc,
    )
    was_rej = {i.id for i in draft.items if i.decision == "rejected"}
    now_rej = {i.id for i in checked.items if i.decision == "rejected"}
    if checked.failed or (set(label_ids) & now_rej) or (now_rej - was_rej):
        out.rejected += 1
        out.codes += [v.code for v in checked.violations]
        return

    try:
        scores = estimate_scores(
            doc,
            model,
            checked,
            job,
            ex,
            allow_likely=likely,
            user_facts=facts,
            user_location=loc,
        )
    except Exception:  # noqa: BLE001
        return
    out.result = out.result.model_copy(update={"draft": checked, "scores": scores})
    out.accepted += 1


def apply_llm_edits(
    result: RewriteResult,
    doc: ParsedDocument,
    model: ResumeModel,
    job: JobAnalysis,
    completer: TextCompleter,
    *,
    excluded: set[str] | None = None,
    user_facts: Sequence[UserFact] = (),
    allow_likely: bool = False,
    user_location: UserLocation | None = None,
    options: RewriteOptions | None = None,
    polish_user_facts: bool | None = None,
    compose_summary: bool | None = None,
) -> LlmOutcome:
    """Return `result` plus verified LLM edits (Call A, Call B, Call C). Never raises."""
    out = LlmOutcome(result)
    draft = result.draft
    if not result.ok or draft is None:
        return out

    eff_opts = options or result.options
    do_polish_facts = eff_opts.polish_user_facts if polish_user_facts is None else polish_user_facts
    do_compose_summary = eff_opts.compose_summary if compose_summary is None else compose_summary
    do_allow_likely = allow_likely or (options.allow_likely if options is not None else False)
    ex = excluded or set()

    terms, companies = terms_and_companies(model, doc, user_location)
    jd_target = build_jd_target(job, terms, companies)

    # --- Call A: Bullet & User-Fact Polishing ---
    payload = redact_for_llm(
        model,
        draft,
        doc,
        user_location,
        polish_user_facts=do_polish_facts,
        include_summary=not do_compose_summary,
    )
    call_a_ran = False
    if payload.editable:
        job_text = redact_text(job.text, terms, companies)
        allowed_terms = [
            s
            for s in _allowed_terms(model, job, user_facts)
            if redact_text(s, terms, companies) == s
        ]
        selected = select_bullets_for_polish(payload, model, allowed_terms)
        if selected:
            prompt = build_rewrite_prompt(
                payload, job_text, allowed_terms, jd_target=jd_target, items=selected
            )
            call_a_budget = min(2048, 96 * len(selected) + 128)
            try:
                parsed, dropped = parse_edits(
                    _call_complete(
                        completer,
                        prompt,
                        schema=EDITS_SCHEMA,
                        max_tokens=call_a_budget,
                        task="rewrite_a",
                    ),
                    payload,
                )
            except (ProviderError, ValueError, TypeError, KeyError, AttributeError):
                logger.warning(
                    "event=rewrite_llm_stage operation=rewrite stage=edits "
                    "outcome=fallback reason=provider_or_response_error"
                )
                out.warnings.append("llm_unavailable")
                return out
            except Exception:  # noqa: BLE001 - any provider bug degrades, never a 500
                logger.warning(
                    "event=rewrite_llm_stage operation=rewrite stage=edits "
                    "outcome=fallback reason=unexpected_error"
                )
                out.warnings.append("llm_unavailable")
                return out
            call_a_ran = True
            out.rejected += dropped
            base = {i.id: i for i in draft.items}
            new: dict[str, DraftItem] = {}
            for e in parsed:
                item = _candidate(
                    base[e.item_id],
                    e.text,
                    payload,
                    model,
                    job,
                    user_facts,
                    out.codes,
                    user_location,
                    allow_likely=do_allow_likely,
                )
                if item is None:
                    out.rejected += 1
                else:
                    new[e.item_id] = item
            if new:
                _finish_edits(
                    out,
                    new,
                    doc,
                    model,
                    job,
                    ex,
                    user_facts,
                    do_allow_likely,
                    user_location,
                )

    # --- Call B: Cohesive 3-4 Line Tailored Summary Synthesis ---
    call_b_ran = False
    if do_compose_summary:
        call_b_ran = _apply_summary_synthesis(
            out,
            doc,
            model,
            job,
            completer,
            ex,
            user_facts,
            do_allow_likely,
            user_location,
            prior_call_ran=call_a_ran,
            jd_target=jd_target,
        )

    # --- Call C: Optional Closed-Set Skill Categorization ---
    _apply_skill_categorization(
        out,
        doc,
        model,
        job,
        completer,
        ex,
        user_facts,
        do_allow_likely,
        user_location,
        prior_call_ran=call_a_ran or call_b_ran,
        jd_target=jd_target,
    )
    return out
