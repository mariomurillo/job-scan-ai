"""Formatting checks (only for pdf/docx files)."""

import re
from typing import Any

from app.checks.base import CheckFn, load_list, make
from app.schemas import CheckResult, JobAnalysis, LayoutInfo, ParsedDocument

_DROP = {
    "bold",
    "italic",
    "oblique",
    "regular",
    "mt",
    "ps",
    "psmt",
    "bolditalic",
    "light",
    "medium",
}


def normalize_font(name: str) -> str:
    name = name.split("+", 1)[-1]
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    parts = [p for p in re.split(r"[\s,_-]+", name.lower()) if p and p not in _DROP]
    return " ".join(parts)


def _layout(doc: ParsedDocument) -> LayoutInfo:
    assert doc.layout is not None
    return doc.layout


def fonts(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Fonts", "formatting.fonts"
    safe = set(load_list("safe_fonts"))
    used = [f for f in _layout(doc).fonts if f.char_share >= 0.05]
    families = sorted({normalize_font(f.name) for f in used})
    unsafe = [f for f in families if f not in safe]
    d: dict[str, Any] = {
        "fonts": [{"name": f.name, "size": f.size, "char_share": f.char_share} for f in used]
    }
    if not used:
        return make(i, t, "info", "Font information could not be determined.", **d)
    if not unsafe and len(families) <= 2:
        return make(i, t, "pass", "Standard, ATS-friendly fonts are used.", **d)
    return make(
        i,
        t,
        "warn",
        "The resume uses many or nonstandard fonts.",
        "Use one or two standard fonts such as Arial, Calibri or Times New Roman.",
        **d,
    )


def font_size(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Font size", "formatting.font_size"
    fl = _layout(doc).fonts
    if not fl:
        return make(i, t, "info", "Font size could not be determined.", dominant_size=None)
    size = max(fl, key=lambda f: f.char_share).size
    rec = "Use a body font size between 10 and 12 pt."
    if 10 <= size <= 12:
        return make(i, t, "pass", "The main font size is readable.", dominant_size=size)
    if 9 <= size < 10 or 12 < size <= 14:
        return make(
            i,
            t,
            "warn",
            "The main font size is slightly outside the ideal range.",
            rec,
            dominant_size=size,
        )
    return make(
        i, t, "fail", "The main font size is far outside the ideal range.", rec, dominant_size=size
    )


def tables(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i, n = "Tables", "formatting.tables", _layout(doc).table_count
    if n == 0:
        return make(i, t, "pass", "No tables were found.", table_count=n)
    return make(
        i,
        t,
        "warn",
        "Tables were found and may not be parsed correctly.",
        "Replace tables with plain text sections.",
        table_count=n,
    )


def columns(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i, n = "Columns", "formatting.columns", _layout(doc).column_count
    if n <= 1:
        return make(i, t, "pass", "The resume uses a single column.", column_count=n)
    return make(
        i,
        t,
        "warn",
        "Multiple columns were found and may be read out of order.",
        "Use a single-column layout.",
        column_count=n,
    )


def images(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i, n = "Images", "formatting.images", _layout(doc).image_count
    if n == 0:
        return make(i, t, "pass", "No images were found.", image_count=n)
    return make(
        i,
        t,
        "warn",
        "Images were found and are ignored by most ATS.",
        "Remove images, logos and icons.",
        image_count=n,
    )


def header_footer(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i, lay = "Header and footer", "formatting.header_footer", _layout(doc)
    d: dict[str, Any] = {
        "has_header_footer_text": lay.has_header_footer_text,
        "contact_in_header_footer": lay.contact_in_header_footer,
        "has_text_boxes": lay.has_text_boxes,
    }
    if lay.contact_in_header_footer:
        return make(
            i,
            t,
            "fail",
            "Contact details are in the header or footer.",
            "Move your contact details into the main body of the resume.",
            **d,
        )
    if lay.has_header_footer_text or lay.has_text_boxes:
        return make(
            i,
            t,
            "warn",
            "Text was found in a header, footer or text box.",
            "Keep important content in the main body of the resume.",
            **d,
        )
    return make(i, t, "pass", "No content is hidden in headers, footers or text boxes.", **d)


def page_count(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i, n = "Page count", "formatting.page_count", doc.page_count
    if n is None:
        return make(i, t, "info", "The page count could not be determined.", page_count=None)
    if n <= 2:
        return make(i, t, "pass", "The resume length in pages is appropriate.", page_count=n)
    rec = "Keep your resume to one or two pages."
    if n == 3:
        return make(i, t, "warn", "The resume is three pages long.", rec, page_count=n)
    return make(i, t, "fail", "The resume is too long.", rec, page_count=n)


FORMATTING: list[CheckFn] = [fonts, font_size, tables, columns, images, header_footer, page_count]
