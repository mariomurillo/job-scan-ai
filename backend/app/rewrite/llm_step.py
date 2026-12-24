"""Optional LLM rewording step (plan 16d). Every edit passes the same fail-closed checker.

The LLM only proposes text for existing bullet/summary items (op `rephrase`); anything the
checker rejects is dropped and counted, and the deterministic draft stays the fallback.
Never logs prompts, answers or item text.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.llm.base import TextCompleter
from app.llm.errors import ProviderError
from app.rewrite.checker import verify_item
from app.rewrite.enforce import enforce_draft
from app.rewrite.llm_prompt import (
    EDITS_SCHEMA,
    MAX_EDIT_CHARS,
    MAX_GROWTH,
    build_rewrite_prompt,
    parse_edits,
)
from app.rewrite.redact import COMPANY, MARKER, LlmPayload, redact_for_llm, restore
from app.rewrite.rescore import estimate_scores
from app.rewrite.types import RewriteResult
from app.schemas import (
    Change,
    DraftItem,
    JobAnalysis,
    ParsedDocument,
    ResumeModel,
    UserFact,
    UserLocation,
)

logger = logging.getLogger("resumatch.rewrite")
REASON = "AI wording: same facts as your resume, phrased differently."


@dataclass
class LlmOutcome:
    result: RewriteResult
    accepted: int = 0
    rejected: int = 0
    warnings: list[str] = field(default_factory=list)
    codes: list[str] = field(default_factory=list)


def _allowed_terms(model: ResumeModel, job: JobAnalysis) -> list[str]:
    return [s.display for s in job.skills if s.canonical in model.facts.skills]


def _placeholders_ok(sent: str, new: str) -> bool:
    if set(COMPANY.findall(sent)) != set(COMPANY.findall(new)):
        return False
    return not [t for t in MARKER.findall(new) if not t.startswith("COMPANY_")]


def _candidate(
    base: DraftItem, text: str, payload: LlmPayload, model: ResumeModel, job: JobAnalysis,
    facts: Sequence[UserFact], codes: list[str], loc: UserLocation | None = None,
) -> DraftItem | None:  # fmt: skip
    li = next(i for i in payload.items if i.id == base.id)
    if not _placeholders_ok(li.text, text):
        codes.append("company_placeholder_mismatch")
        return None
    final = restore(text, payload.companies)
    if len(final) > MAX_EDIT_CHARS or len(final) > MAX_GROWTH * len(li.original):
        codes.append("edit_too_long")
        return None
    item = base.model_copy(
        update={"text": final, "op": "rephrase", "origin": "llm", "decision": "pending",
                "reason": REASON, "implication": None}
    )  # fmt: skip
    vs = verify_item(item, model, job, user_facts=facts, user_location=loc)
    codes += [v.code for v in vs]
    return None if vs else item


def _assemble(
    draft_items: list[DraftItem], new: dict[str, DraftItem], draft: RewriteResult
) -> tuple[list[DraftItem], list[Change]]:
    assert draft.draft is not None
    n = max((int(c.id[1:]) for c in draft.draft.changes if c.id[1:].isdigit()), default=0)
    items = [new.get(i.id, i) for i in draft_items]
    changes = list(draft.draft.changes)
    by_id = {i.id: i for i in draft_items}
    for k, (iid, it) in enumerate(new.items(), 1):
        changes.append(Change(
            id=f"c{n + k}", op="rephrase", item_ids=[iid], sources=list(it.sources),
            before=by_id[iid].text, after=it.text, reason=REASON, decision="pending",
        ))  # fmt: skip
    return items, changes


def apply_llm_edits(
    result: RewriteResult, doc: ParsedDocument, model: ResumeModel, job: JobAnalysis,
    completer: TextCompleter, *, excluded: set[str] | None = None,
    user_facts: Sequence[UserFact] = (), allow_likely: bool = False,
    user_location: UserLocation | None = None,
) -> LlmOutcome:  # fmt: skip
    """Return `result` plus the verified LLM edits. Never raises; failures degrade."""
    out = LlmOutcome(result)
    draft = result.draft
    if not result.ok or draft is None:
        return out
    payload = redact_for_llm(model, draft, doc, user_location)
    if not payload.editable:
        return out
    prompt = build_rewrite_prompt(payload, job.text, _allowed_terms(model, job))
    try:
        parsed, dropped = parse_edits(
            completer.complete(prompt, None, schema=EDITS_SCHEMA), payload
        )
    except (ProviderError, ValueError, TypeError, KeyError, AttributeError):
        out.warnings.append("llm_unavailable")
        return out
    except Exception:  # noqa: BLE001 - any provider bug degrades, never a 500
        out.warnings.append("llm_unavailable")
        return out
    out.rejected = dropped
    base = {i.id: i for i in draft.items}
    new: dict[str, DraftItem] = {}
    for e in parsed:
        item = _candidate(
            base[e.item_id], e.text, payload, model, job, user_facts, out.codes, user_location
        )
        if item is None:
            out.rejected += 1
        else:
            new[e.item_id] = item
    return _finish(out, new, base, doc, model, job, excluded or set(), user_facts, allow_likely,
                   user_location)  # fmt: skip


def _finish(
    out: LlmOutcome, new: dict[str, DraftItem], base: dict[str, DraftItem], doc: ParsedDocument,
    model: ResumeModel, job: JobAnalysis, ex: set[str], facts: Sequence[UserFact], likely: bool,
    loc: UserLocation | None = None,
) -> LlmOutcome:  # fmt: skip
    result = out.result
    assert result.draft is not None
    for _ in range(3):
        if not new:
            return out
        items, changes = _assemble(list(result.draft.items), new, result)
        cand = result.draft.model_copy(update={"items": items, "changes": changes})
        checked = enforce_draft(cand, model, job, allow_likely=likely, complete=True,
                                user_facts=facts, user_location=loc)  # fmt: skip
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
        scores = estimate_scores(doc, model, checked, job, ex, allow_likely=likely,
                                 user_facts=facts, user_location=loc)  # fmt: skip
        out.result = result.model_copy(update={"draft": checked, "scores": scores})
        out.accepted = len(new)
        return out
    return out
