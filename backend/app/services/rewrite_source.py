"""Inputs of a rewrite: the ORIGINAL resume reparsed with the current parser, and the job.

The stored `resumes.parsed_json` is never used here: it can be stale for resumes uploaded
before parser fixes (plan 16e, hard requirement).
"""

from pathlib import Path

from app.config import Settings
from app.db.models import Resume, Scan
from app.errors import AppError, ParseError
from app.nlp import analyze_job
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.schemas import JobAnalysis, ParsedDocument, ResumeModel
from app.services import scan_service

MAX_WORDS = 3000


def _file_for(resume: Resume, settings: Settings) -> Path | None:
    if not resume.file_path:
        return None
    p = Path(resume.file_path)
    if p.is_file():
        return p
    alt = settings.data_dir / "uploads" / p.name
    return alt if alt.is_file() else None


def reparse_resume(resume: Resume, settings: Settings) -> ParsedDocument:
    """Parse the original file (or the stored pasted text) with the current parser."""
    try:
        if resume.source_type == "text":
            stored = ParsedDocument.model_validate_json(resume.parsed_json)
            return parse_resume(None, None, stored.text)
        path = _file_for(resume, settings)
        if path is None:
            raise AppError(
                "resume_source_missing", "The original resume file is missing.", 409, "resume_id"
            )
        return parse_resume(path.read_bytes(), path.name, None)
    except ParseError as exc:
        raise AppError(
            "resume_reparse_failed", "The resume could not be parsed again.", 422, "resume_id"
        ) from exc


def load_source(resume: Resume, settings: Settings) -> tuple[ParsedDocument, ResumeModel]:
    doc = reparse_resume(resume, settings)
    if doc.word_count > MAX_WORDS:
        raise AppError(
            "resume_too_long_for_rewrite",
            f"Resumes over {MAX_WORDS} words cannot be rewritten.",
            422,
            "resume_id",
        )
    return doc, build_resume_model(doc)


def load_job(scan: Scan) -> tuple[JobAnalysis, frozenset[str]]:
    """Re-analyse the JD with the stored llm_json; never calls a provider."""
    import json

    job = analyze_job(scan.job_text, scan.job_title, scan.company)
    record, warnings = scan_service._stored_llm(scan)
    job = scan_service._apply_llm(job, record, warnings)
    return job, frozenset(json.loads(scan.excluded_json))
