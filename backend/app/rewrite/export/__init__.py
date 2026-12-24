"""Export of a verified rewrite draft: DOCX, TXT, Markdown and optional PDF (plan 16e2)."""

import re
from typing import Literal

from pydantic import BaseModel

from app.errors import AppError
from app.rewrite.export.docx import build_docx_bytes
from app.rewrite.export.layout import build_layout
from app.rewrite.export.pdf import to_pdf
from app.rewrite.export.text import to_markdown, to_txt
from app.schemas import ResumeDraft, ResumeModel

Format = Literal["docx", "pdf", "txt", "md"]
MAX_BYTES = 2 * 1024 * 1024
LONG_WORDS = 2200  # about 4 pages
MEDIA = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}


class ExportFile(BaseModel):
    filename: str
    media_type: str
    data: bytes
    long_document: bool = False


def safe_name(base: str, ext: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-.") or "resume-tailored"
    return f"{stem[:80]}.{ext}"


def export_draft(
    draft: ResumeDraft,
    model: ResumeModel,
    fmt: Format,
    base_name: str,
    page_size: str = "A4",
    density: str = "normal",
) -> ExportFile:
    """`draft` must be the output of enforce_draft(..., complete=True) and not failed."""
    blocks = build_layout(draft, model)
    if fmt == "docx":
        data = build_docx_bytes(draft, model, page_size, density)
    elif fmt == "pdf":
        data = to_pdf(blocks, page_size, density)
    elif fmt == "txt":
        data = to_txt(blocks).encode("utf-8")
    else:
        data = to_markdown(blocks).encode("utf-8")
    if len(data) > MAX_BYTES:
        raise AppError("export_too_large", "The exported file is too large.", 422)
    words = sum(len(b.text.split()) for b in blocks)
    return ExportFile(
        filename=safe_name(base_name, fmt),
        media_type=MEDIA[fmt],
        data=data,
        long_document=words > LONG_WORDS,
    )
