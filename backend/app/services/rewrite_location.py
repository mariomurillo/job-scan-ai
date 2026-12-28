"""Set and delete the user-confirmed location of a draft (plan 17a2).

The value is never logged and never appears in an error message.
"""

import logging

from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Resume
from app.errors import AppError
from app.rewrite.user_location import validate_location
from app.rewrite_api_schemas import RewriteOut
from app.schemas import UserLocationIn
from app.services import rewrite_service as svc
from app.services import rewrite_source as src
from app.services import rewrite_store as store
from app.services.resume_service import now_iso

logger = logging.getLogger("resumatch.rewrite")


def set_location(db: Session, settings: Settings, rid: str, body: UserLocationIn) -> RewriteOut:
    row = store.get_row(db, rid)
    svc.lock_check(row)
    ld = store.load(row)
    svc.ensure_current(row, ld, db, settings)
    resume = db.get(Resume, row.resume_id)
    assert resume is not None
    doc, _model = src.load_source(resume, settings)
    loc = validate_location(body, doc, now_iso())
    try:
        out = svc.rebuild(db, settings, row, ld.facts, loc)
    except AppError as exc:
        if exc.code == "rewrite_failed_verification":
            raise AppError(
                "location_rejected", "This location did not pass verification.", 422
            ) from exc
        raise
    logger.info("event=location_set operation=rewrite outcome=success")
    return out


def delete_location(db: Session, settings: Settings, rid: str) -> RewriteOut:
    row = store.get_row(db, rid)
    svc.lock_check(row)
    ld = store.load(row)
    if ld.location is None:
        raise AppError("not_found", "Location not found.", 404)
    out = svc.rebuild(db, settings, row, ld.facts, None)
    logger.info("event=location_deleted operation=rewrite outcome=success")
    return out
