"""Apply a reviewed draft: build the DOCX, upload it as a resume, scan it as a child (16e)."""

import logging
import threading
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Resume, Scan
from app.errors import AppError
from app.rewrite.effective import effective_items
from app.rewrite.enforce import enforce_draft
from app.rewrite.render import DraftRejected
from app.rewrite_api_schemas import ApplyOut
from app.services import resume_service, scan_service
from app.services import rewrite_decisions as dec
from app.services import rewrite_service as svc
from app.services import rewrite_source as src
from app.services import rewrite_store as store
from app.services.rewrite_export_port import get_docx_exporter

logger = logging.getLogger("resumatch.rewrite")
_LOCK = threading.Lock()  # one apply at a time per process: second call is idempotent
DRIFT = 2


def _result(db: Session, row_scan: str | None, row_resume: str | None) -> ApplyOut:
    scan = db.get(Scan, row_scan) if row_scan else None
    if scan is None or row_resume is None:
        raise AppError("rewrite_locked", "The applied scan no longer exists.", 409)
    return ApplyOut(scan_id=scan.id, resume_id=row_resume, match_rate=scan.match_rate)


def apply(db: Session, settings: Settings, rid: str) -> ApplyOut:
    with _LOCK:
        db.expire_all()
        row = store.get_row(db, rid)
        if row.status == "applied":
            return _result(db, row.applied_scan_id, row.applied_resume_id)
        ld = store.load(row)
        svc.ensure_current(row, ld, db, settings)
        if dec.pending_count(ld.draft):
            raise AppError("review_incomplete", "Review every change before applying.", 409)
        parent = store.get_scan(db, row.scan_id)
        job, ex = src.load_job(parent)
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
        try:
            data = get_docx_exporter().build_docx(checked, ld.model, job, ld.options)
        except DraftRejected as exc:
            raise AppError(
                "rewrite_failed_verification", "The draft failed verification.", 422
            ) from exc
        orig = db.get(Resume, row.resume_id)
        stem = Path(orig.name if orig else "resume").stem
        res, _ = resume_service.create_resume(
            db, settings, data=data, filename=f"{stem}-tailored.docx",
            text=None, name=f"{stem}-tailored.docx",
        )  # fmt: skip
        # Not transactional (resume and scan commit on their own). A retry after a crash
        # between those commits finds the same deduplicated resume and its child scan: reuse.
        prior = db.scalar(
            select(Scan).where(Scan.parent_scan_id == parent.id, Scan.resume_id == res.id)
        )
        if prior is not None:
            row.status, row.applied_scan_id, row.applied_resume_id = "applied", prior.id, res.id
            row.updated_at = resume_service.now_iso()
            db.commit()
            return ApplyOut(scan_id=prior.id, resume_id=res.id, match_rate=prior.match_rate)
        record, warns = scan_service._stored_llm(parent)
        report = scan_service.create_scan(
            db, resume_id=res.id, job_text=parent.job_text, job_title=parent.job_title,
            company=parent.company, parent_scan_id=parent.id, settings=settings,
            llm_reuse=(record, warns),
        )  # fmt: skip
        child = db.get(Scan, report.id)
        assert child is not None
        if child.created_at <= parent.created_at:  # lineage sorts by second-resolution time
            bumped = datetime.fromisoformat(parent.created_at) + timedelta(seconds=1)
            child.created_at = bumped.strftime("%Y-%m-%dT%H:%M:%SZ")
            report.created_at = bumped
            child.report_json = report.model_dump_json()
        est = ld.estimate.after_accepted
        if abs(report.match_rate - est) > DRIFT:
            new = db.get(Scan, report.id)
            assert new is not None
            report.warnings.append("estimate_drift")
            new.report_json = report.model_dump_json()
        row.status, row.applied_scan_id, row.applied_resume_id = "applied", report.id, res.id
        row.updated_at = resume_service.now_iso()
        db.commit()
        logger.info("event=apply_completed operation=rewrite outcome=success")
        return ApplyOut(scan_id=report.id, resume_id=res.id, match_rate=report.match_rate)
