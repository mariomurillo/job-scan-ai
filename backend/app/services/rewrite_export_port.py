"""Port for the DOCX builder that plan 16e2 implements. 16e only depends on this interface."""

from typing import Protocol

from app.errors import AppError
from app.rewrite.types import RewriteOptions
from app.schemas import JobAnalysis, ResumeDraft, ResumeModel


class DocxExporter(Protocol):
    def build_docx(
        self,
        draft: ResumeDraft,
        model: ResumeModel,
        job: JobAnalysis | None,
        options: RewriteOptions,
    ) -> bytes:
        """Return a DOCX of the VERIFIED draft (accepted items only). May raise DraftRejected."""
        ...


_exporter: DocxExporter | None = None


def set_docx_exporter(exporter: DocxExporter | None) -> None:
    """16e2 registers its implementation here at import/startup; tests inject a fake."""
    global _exporter
    _exporter = exporter


def get_docx_exporter() -> DocxExporter:
    if _exporter is None:
        raise AppError("export_unavailable", "Export is not available yet.", 501)
    return _exporter
