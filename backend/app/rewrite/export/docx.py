"""ATS-friendly DOCX: one column, no tables/images/text boxes/header/footer (plan 16e2)."""

import io
import zipfile
from typing import Any

import docx
from docx.document import Document as DocumentT
from docx.enum.text import WD_LINE_SPACING
from docx.shared import Mm, Pt, RGBColor

from app.rewrite.export.density import density_of
from app.rewrite.export.layout import Block, build_layout
from app.rewrite.export.metrics import PAGES_MM, LayoutSpec, get_spec
from app.rewrite.types import RewriteOptions
from app.schemas import JobAnalysis, ResumeDraft, ResumeModel

FONT = "Calibri"
_BLACK = RGBColor(0, 0, 0)


def _style(doc: DocumentT, name: str, size: float, bold: bool | None, after: float) -> None:
    st: Any = doc.styles[name]
    st.font.name = FONT
    st.font.size = Pt(size)
    st.font.bold = bold
    st.font.italic = False
    st.font.color.rgb = _BLACK
    rpr = st.element.get_or_add_rPr()
    for el in rpr.findall("{*}color"):
        for att in [a for a in el.attrib if "theme" in a]:
            del el.attrib[att]
    for el in rpr.findall("{*}rFonts"):
        for att in [a for a in el.attrib if "theme" in a.lower()]:
            del el.attrib[att]
        for att in ("ascii", "hAnsi", "cs", "eastAsia"):
            el.set(f"{{{el.nsmap['w']}}}{att}", FONT)
    ppr = st.element.find("{*}pPr")
    if ppr is not None:
        for border in ppr.findall("{*}pBdr"):
            ppr.remove(border)
    pf = st.paragraph_format
    pf.space_before, pf.space_after = Pt(0), Pt(after)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE


def _setup(doc: DocumentT, page_size: str, spec: LayoutSpec) -> None:
    sec = doc.sections[0]
    w, h = PAGES_MM.get(page_size, PAGES_MM["A4"])
    sec.page_width, sec.page_height = Mm(w), Mm(h)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Mm(spec.margin_mm))
    after = spec.space_after_pt
    _style(doc, "Normal", spec.body_pt, None, after)
    _style(doc, "Title", spec.name_pt, True, after)
    _style(doc, "Heading 1", spec.heading_pt, True, after)
    _style(doc, "List Bullet", spec.body_pt, None, after)
    doc.styles["Heading 1"].paragraph_format.space_before = Pt(spec.heading_before_pt)
    doc.styles["Title"].paragraph_format.space_after = Pt(after)
    cp = doc.core_properties
    for attr in ("author", "title", "subject", "keywords", "comments", "last_modified_by"):
        setattr(cp, attr, "")
    cp.category = ""


def _write(doc: DocumentT, b: Block) -> None:
    if b.kind == "name":
        doc.add_paragraph(b.text, style="Title")
    elif b.kind == "heading":
        doc.add_paragraph(b.text, style="Heading 1")
    elif b.kind == "bullet":
        doc.add_paragraph(b.text, style="List Bullet")
    elif b.kind == "title":
        doc.add_paragraph().add_run(b.text).bold = True
    else:
        doc.add_paragraph(b.text)


def build_docx_bytes(
    draft: ResumeDraft, model: ResumeModel, page_size: str = "A4", density: str = "normal"
) -> bytes:
    """`draft` must already be verified (accepted items only)."""
    doc = docx.Document()
    _setup(doc, page_size, get_spec("docx", density))
    for b in build_layout(draft, model):
        _write(doc, b)
    buf = io.BytesIO()
    doc.save(buf)
    return _reproducible(buf.getvalue())


def _reproducible(data: bytes) -> bytes:
    """Same draft, same bytes: zip entries carry a fixed timestamp, not the clock.

    Apply de-duplicates the exported file by its hash, so a clock-dependent archive made a
    retry that crossed a second boundary create a second resume (a rare flaky test).
    """
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=(2000, 1, 1, 0, 0, 0))
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.external_attr = info.external_attr
            dst.writestr(fixed, src.read(info.filename))
    return out.getvalue()


class DocxResumeExporter:
    """The `DocxExporter` registered at startup (see app.main.create_app)."""

    def build_docx(
        self,
        draft: ResumeDraft,
        model: ResumeModel,
        job: JobAnalysis | None,
        options: RewriteOptions,
    ) -> bytes:
        return build_docx_bytes(draft, model, options.page_size, density_of(draft))
