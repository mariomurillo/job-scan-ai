"""Add, list and delete user-confirmed facts of a draft (plan 16c2)."""

import logging

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.rewrite.user_facts import DEFAULT_MAX_FACTS, HARD_MAX_FACTS, validate_fact
from app.rewrite_api_schemas import FactsLimitIn, FactsOut, RewriteOut, UserFactOut
from app.schemas import UserFact, UserFactIn
from app.services import rewrite_service as svc
from app.services import rewrite_store as store
from app.services.resume_service import now_iso

logger = logging.getLogger("resumatch.rewrite")


def list_facts(db: Session, rid: str) -> FactsOut:
    return FactsOut(items=[UserFactOut.of(f) for f in store.load(store.get_row(db, rid)).facts])


def add_fact(db: Session, settings: Settings, rid: str, body: UserFactIn) -> RewriteOut:
    row = store.get_row(db, rid)
    svc.lock_check(row)
    ld = store.load(row)
    svc.ensure_current(row, ld, db, settings)
    # facts are validated against the draft generated WITHOUT any user fact
    *_, model, job, _ex, base = svc._generate(db, settings, row.scan_id, ld.options)
    fact = validate_fact(body, base.draft, model, job, ld.facts, now_iso(), row.max_facts)
    try:
        out = svc.rebuild(db, settings, row, [*ld.facts, fact], must_keep=fact.id)
    except AppError as exc:
        if exc.code == "rewrite_failed_verification":
            raise AppError("fact_rejected", "This fact did not pass verification.", 422) from exc
        raise
    logger.info(
        "rewrite_id=%s fact_id=%s canonical=%s target=%s entries=%d added",
        rid, fact.id, fact.canonical, fact.target, len(fact.entry_ids),
    )  # fmt: skip
    return out


def delete_fact(db: Session, settings: Settings, rid: str, fid: str) -> RewriteOut:
    row = store.get_row(db, rid)
    svc.lock_check(row)
    ld = store.load(row)
    left: list[UserFact] = [f for f in ld.facts if f.id != fid]
    if len(left) == len(ld.facts):
        raise AppError("not_found", "Fact not found.", 404)
    out = svc.rebuild(db, settings, row, left)
    logger.info("rewrite_id=%s fact_id=%s deleted", rid, fid)
    return out


def set_limit(db: Session, rid: str, body: FactsLimitIn) -> RewriteOut:
    row = store.get_row(db, rid)
    svc.lock_check(row)
    n = body.max_facts
    if not DEFAULT_MAX_FACTS <= n <= HARD_MAX_FACTS:
        raise AppError(
            "fact_limit_out_of_range",
            f"Choose a limit between {DEFAULT_MAX_FACTS} and {HARD_MAX_FACTS}.",
            422,
            "max_facts",
            {"current": row.max_facts, "hard_max": HARD_MAX_FACTS},
        )
    ld = store.load(row)
    if n < len(ld.facts):
        raise AppError(
            "fact_limit_below_count",
            f"You already have {len(ld.facts)} facts; delete some first.",
            422,
            "max_facts",
            {"current": row.max_facts, "hard_max": HARD_MAX_FACTS},
        )
    row.max_facts = n
    db.commit()
    logger.info("rewrite_id=%s facts_limit=%d set", rid, n)
    return svc.get(db, rid)
