"""Synthetic corpus of resume/JD pairs (SYNTHETIC ONLY; never put a real resume here)."""
# ruff: noqa: E501

from dataclasses import dataclass

from . import builders as b
from . import jobs as j
from . import resumes_a as r


@dataclass(frozen=True)
class Case:
    id: str
    data: bytes | None
    text: str | None
    filename: str | None
    jd: str
    blocked: str | None = None  # expected trust blocker code, when the gate must refuse


def _txt(cid: str, text: str, jd: str, blocked: str | None = None) -> Case:
    return Case(cid, None, text, None, jd, blocked)


CASES: list[Case] = [
    _txt("senior_spring_text", r.SENIOR_SPRING, j.BACKEND_JAVA),
    _txt("junior_no_summary_text", r.JUNIOR_NO_SUMMARY, j.ANALYST),
    _txt("data_postgres_text", r.DATA_POSTGRES, j.DATA_SQL),
    Case("senior_docx", b.docx_plain(r.SENIOR_SPRING), None, "cv.docx", j.BACKEND_JAVA),
    Case("junior_docx_table", b.docx_skills_table(r.JUNIOR_NO_SUMMARY), None, "cv.docx", j.ANALYST),
    Case("data_pdf_single", b.pdf_single(r.DATA_POSTGRES), None, "cv.pdf", j.DATA_SQL),
    Case(
        "senior_pdf_sidebar_right",
        b.pdf_sidebar(r.SENIOR_SPRING, "right"),
        None,
        "cv.pdf",
        j.BACKEND_JAVA,
    ),
    Case(
        "senior_pdf_sidebar_left",
        b.pdf_sidebar(r.SENIOR_SPRING, "left"),
        None,
        "cv.pdf",
        j.BACKEND_JAVA,
    ),
    _txt("blocked_unstructured", r.UNSTRUCTURED, j.BACKEND_JAVA, "no_experience_section"),
    _txt("blocked_spanish", r.SPANISH, j.BACKEND_JAVA, "unsupported_language"),
]
