"""Export a reviewed draft as a file (plan 16e2). Re-verifies right before rendering."""

import logging

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.rewrite.effective import effective_items
from app.rewrite.enforce import enforce_draft
from app.rewrite.export import ExportFile, Format, export_draft
from app.rewrite.export.density import density_of
from app.rewrite.export.pdf import pdf_available
from app.services import rewrite_decisions as dec
from app.services import rewrite_service as svc
from app.services import rewrite_source as src
from app.services import rewrite_store as store

logger = logging.getLogger("resumatch.rewrite")


def export(db: Session, settings: Settings, rid: str, fmt: Format) -> ExportFile:
    if fmt == "pdf" and not pdf_available():
        raise AppError(
            "pdf_unavailable",
            'PDF export needs the optional extra: pip install -e "backend[pdf]".',
            501,
        )
    row = store.get_row(db, rid)
    ld = store.load(row)
    svc.ensure_current(row, ld, db, settings)
    if dec.pending_count(ld.draft):
        raise AppError("review_incomplete", "Review every change before exporting.", 409)
    job, _ex = src.load_job(store.get_scan(db, row.scan_id))
    checked = enforce_draft(
        ld.draft,
        ld.model,
        job,
        allow_likely=ld.options.allow_likely,
        complete=True,
        user_facts=ld.facts,
        user_location=ld.location,
    )
    if checked.failed:
        raise AppError("rewrite_failed_verification", "The draft failed verification.", 422)
    checked.items = effective_items(checked.items, ld.model, ld.facts, job)
    out = export_draft(
        checked,
        ld.model,
        fmt,
        f"resume-tailored-{row.id[:8]}",
        ld.options.page_size,
        density_of(checked),
    )
    logger.info("event=export_completed operation=rewrite outcome=success")
    return out
