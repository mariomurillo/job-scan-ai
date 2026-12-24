"""Shared helpers: load golden cases and run the pipeline without HTTP."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.parsing import parse_resume
from app.schemas import ScanReport
from app.services.scan_service import _build_report

CASES_DIR = Path(__file__).parent / "cases"


def case_ids() -> list[str]:
    return sorted(p.name for p in CASES_DIR.iterdir() if p.is_dir())


def load_resume(case_id: str):  # type: ignore[no-untyped-def]
    d = CASES_DIR / case_id
    for name in ("resume.pdf", "resume.docx"):
        if (d / name).exists():
            return parse_resume((d / name).read_bytes(), name, None)
    return parse_resume(None, None, (d / "resume.txt").read_text())


def job_text(case_id: str) -> str:
    return (CASES_DIR / case_id / "job.txt").read_text()


def run_case(case_id: str, excluded: set[str] | None = None) -> ScanReport:
    from app.nlp import analyze_job, normalize_text

    resume = load_resume(case_id)
    job = analyze_job(normalize_text(job_text(case_id)), None, None)
    return _build_report(
        scan_id=str(uuid.uuid4()),
        created_at=datetime.now(UTC),
        resume_id="r",
        resume=resume,
        job=job,
        excluded=excluded or set(),
        status="saved",
        parent_scan_id=None,
        job_title=job.job_title or None,
        company=None,
    )
