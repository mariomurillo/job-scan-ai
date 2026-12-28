import hashlib
import io
import logging
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api_schemas import ResumeDetail, ResumeOut
from app.config import Settings
from app.db.models import Resume
from app.errors import AppError, ParseError
from app.parsing import parse_resume
from app.schemas import ParsedDocument

logger = logging.getLogger("resumatch.resume")

MIN_RESUME_TEXT_CHARS = 200


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def detect_file_type(data: bytes) -> str | None:
    """Return 'pdf' or 'docx' based on magic bytes, else None."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return None
    return None


def to_out(row: Resume) -> ResumeOut:
    parsed = ParsedDocument.model_validate_json(row.parsed_json)
    return ResumeOut(
        id=row.id,
        created_at=datetime.fromisoformat(row.created_at),
        name=row.name,
        source_type=row.source_type,
        word_count=row.word_count,
        page_count=parsed.page_count,
        warnings=parsed.warnings,
    )


def to_detail(row: Resume) -> ResumeDetail:
    parsed = ParsedDocument.model_validate_json(row.parsed_json)
    out = to_out(row)
    return ResumeDetail(**out.model_dump(), parsed=parsed)


def get_resume(db: Session, resume_id: str) -> Resume:
    row = db.get(Resume, resume_id)
    if row is None:
        raise AppError("not_found", "Resume not found.", 404)
    return row


def create_resume(
    db: Session,
    settings: Settings,
    *,
    data: bytes | None,
    filename: str | None,
    text: str | None,
    name: str | None,
) -> tuple[Resume, bool]:
    """Returns (row, created). Raises AppError on validation problems."""
    has_file = data is not None and len(data) > 0
    has_text = text is not None and text != ""
    if has_file == has_text:
        raise AppError(
            "validation_error",
            "Provide exactly one of 'file' or 'text'.",
            422,
            "resume_file",
        )

    ext: str | None = None
    if has_file:
        assert data is not None
        if len(data) > settings.max_upload_bytes:
            raise AppError(
                "file_too_large", "The file exceeds the upload limit.", 413, "resume_file"
            )
        ext = detect_file_type(data)
        if ext is None:
            raise AppError(
                "unsupported_type", "Only PDF and DOCX files are supported.", 415, "resume_file"
            )
        sha = hashlib.sha256(data).hexdigest()
        source_name = name or (Path(filename).name if filename else f"resume.{ext}")
    else:
        assert text is not None
        if len(text) > settings.max_text_chars:
            raise AppError("text_too_long", "The resume text is too long.", 422, "resume_text")
        if len(text.strip()) < MIN_RESUME_TEXT_CHARS:
            raise AppError(
                "empty_document",
                f"The resume text must have at least {MIN_RESUME_TEXT_CHARS} characters.",
                422,
                "resume_text",
            )
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        source_name = name or f"Pasted resume {datetime.now(UTC).strftime('%Y-%m-%d %H:%M')}"

    existing = db.scalar(select(Resume).where(Resume.sha256 == sha))
    if existing is not None:
        return existing, False

    try:
        if has_file:
            parsed = parse_resume(data, filename or f"resume.{ext}", None)
        else:
            parsed = parse_resume(None, None, text)
    except ParseError as exc:
        logger.warning("event=resume_parse operation=resume stage=parse outcome=failed")
        if exc.field is None:
            exc.field = "resume_file" if has_file else "resume_text"
        raise

    file_path: Path | None = None
    if has_file:
        assert data is not None
        uploads = settings.data_dir / "uploads"
        uploads.mkdir(parents=True, exist_ok=True)
        file_path = uploads / f"{sha}.{ext}"
        file_path.write_bytes(data)

    row = Resume(
        id=str(uuid.uuid4()),
        created_at=now_iso(),
        name=source_name,
        source_type=parsed.source_type,
        sha256=sha,
        file_path=str(file_path) if file_path else None,
        parsed_json=parsed.model_dump_json(),
        word_count=parsed.word_count,
    )
    try:
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        if file_path is not None:
            file_path.unlink(missing_ok=True)
        raise
    return row, True


def delete_resume(db: Session, resume_id: str) -> None:
    row = get_resume(db, resume_id)
    path = Path(row.file_path) if row.file_path else None
    db.delete(row)
    db.commit()
    if path is not None:
        path.unlink(missing_ok=True)
