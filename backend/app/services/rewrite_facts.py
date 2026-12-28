"""Add, list and delete user-confirmed facts of a draft (plan 16c2)."""

import hashlib
import json
import logging
from dataclasses import dataclass

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Rewrite
from app.errors import AppError
from app.rewrite.user_facts import DEFAULT_MAX_FACTS, HARD_MAX_FACTS, validate_fact
from app.rewrite_api_schemas import FactsLimitIn, FactsOut, RewriteOut, UserFactOut
from app.schemas import UserFact, UserFactIn
from app.services import rewrite_service as svc
from app.services import rewrite_store as store
from app.services.resume_service import now_iso

logger = logging.getLogger("resumatch.rewrite")


@dataclass(frozen=True)
class PreparedFactInsertion:
    """Read-only result of validating a fact against the complete rebuilt draft."""

    fact: UserFact
    draft_revision: str
    out: RewriteOut
    candidate: Rewrite


def _revision(row: Rewrite) -> str:
    fields = (
        "updated_at",
        "status",
        "model_json",
        "draft_json",
        "options_json",
        "user_facts_json",
        "user_location_json",
        "max_facts",
    )
    raw = json.dumps([getattr(row, name) for name in fields], separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def prepare_fact_insertion(
    db: Session, settings: Settings, rid: str, body: UserFactIn
) -> PreparedFactInsertion:
    """Validate and simulate adding a fact without mutating or committing the stored row."""
    row = store.get_row(db, rid)
    svc.lock_check(row)
    revision = _revision(row)
    if body.expected_revision is not None and body.expected_revision != revision:
        raise AppError("rewrite_outdated", "This draft changed. Review it and try again.", 409)
    ld = store.load(row)
    svc.ensure_current(row, ld, db, settings)
    *_, model, job, _ex, base = svc._generate(db, settings, row.scan_id, ld.options)
    fact = validate_fact(body, base.draft, model, job, ld.facts, now_iso(), row.max_facts)
    try:
        prepared = svc.prepare_rebuild(db, settings, row, [*ld.facts, fact], must_keep=fact.id)
    except AppError as exc:
        if exc.code == "rewrite_failed_verification":
            raise AppError("fact_rejected", "This fact did not pass verification.", 422) from exc
        raise
    kept_ids = {f.id for f in store.load(prepared.row).facts}
    expected_ids = {f.id for f in ld.facts} | {fact.id}
    if kept_ids != expected_ids:
        raise AppError(
            "fact_rejected",
            "The fact could not be added without changing another confirmed fact.",
            422,
            details={"reason": "existing_fact_conflict"},
        )
    simulated = svc.view(db, prepared.row, prepared.job, set(prepared.excluded))
    if not any(
        item.user_fact_id == fact.id
        and item.op in ("user_fact", "rephrase")
        and item.decision != "rejected"
        for item in simulated.items
    ):
        raise AppError("fact_rejected", "This fact did not pass verification.", 422)
    return PreparedFactInsertion(
        fact=fact, draft_revision=revision, out=simulated, candidate=prepared.row
    )


def list_facts(db: Session, rid: str) -> FactsOut:
    return FactsOut(items=[UserFactOut.of(f) for f in store.load(store.get_row(db, rid)).facts])


def add_fact(db: Session, settings: Settings, rid: str, body: UserFactIn) -> RewriteOut:
    row = store.get_row(db, rid)
    before_revision = _revision(row)
    prepared_fact = prepare_fact_insertion(db, settings, rid, body)
    candidate = prepared_fact.candidate
    if _revision(row) != before_revision or prepared_fact.draft_revision != before_revision:
        raise AppError("rewrite_outdated", "This draft changed. Review it and try again.", 409)
    try:
        values = {
            col.name: getattr(candidate, col.name)
            for col in Rewrite.__table__.columns
            if col.name != "id"
        }
        result = db.execute(
            update(Rewrite)
            .where(
                Rewrite.id == row.id,
                Rewrite.updated_at == row.updated_at,
                Rewrite.model_json == row.model_json,
                Rewrite.draft_json == row.draft_json,
                Rewrite.user_facts_json == row.user_facts_json,
                Rewrite.options_json == row.options_json,
                Rewrite.user_location_json == row.user_location_json,
                Rewrite.max_facts == row.max_facts,
                Rewrite.status == "draft",
            )
            .values(**values)
        )
        if getattr(result, "rowcount", 0) != 1:
            db.rollback()
            raise AppError("rewrite_outdated", "This draft changed. Review it and try again.", 409)
        db.commit()
    except AppError as exc:
        if exc.code == "rewrite_failed_verification":
            raise AppError("fact_rejected", "This fact did not pass verification.", 422) from exc
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    db.expire(row)
    logger.info("event=fact_added operation=rewrite outcome=success")
    return svc.get(db, rid)


def delete_fact(db: Session, settings: Settings, rid: str, fid: str) -> RewriteOut:
    row = store.get_row(db, rid)
    svc.lock_check(row)
    ld = store.load(row)
    left: list[UserFact] = [f for f in ld.facts if f.id != fid]
    if len(left) == len(ld.facts):
        raise AppError("not_found", "Fact not found.", 404)
    out = svc.rebuild(db, settings, row, left)
    logger.info("event=fact_deleted operation=rewrite outcome=success")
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
    logger.info("event=facts_limit_set operation=rewrite outcome=success")
    return svc.get(db, rid)
