"""Executive ATS DOCX: single column, closed high-contrast palette, zero tables/boxes (Phase 5)."""

import io
import zipfile
from typing import Any

import docx
from docx.document import Document as DocumentT
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from app.rewrite.export.density import density_of
from app.rewrite.export.layout import Block, build_layout
from app.rewrite.export.metrics import PAGES_MM, LayoutSpec, get_spec
from app.rewrite.types import RewriteOptions
from app.schemas import JobAnalysis, ResumeDraft, ResumeModel

FONT = "Calibri"
NAVY = RGBColor(0x1B, 0x36, 0x5D)
SLATE = RGBColor(0x2C, 0x52, 0x82)
CHARCOAL = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x4B, 0x55, 0x63)
BORDER_HEX = "CBD5E1"
_FIXED_ZIP_DT = (2000, 1, 1, 0, 0, 0)
_PALETTE = {"000000", "AUTO", *(str(color) for color in (NAVY, SLATE, CHARCOAL, MUTED))}
_THEME_COLOR_ATTRS = tuple(qn(f"w:{name}") for name in ("themeColor", "themeTint", "themeShade"))


def _style(
    doc: DocumentT,
    name: str,
    size: float,
    bold: bool | None,
    after: float,
    color: RGBColor,
    leading: float,
) -> None:
    st: Any = doc.styles[name]
    st.font.name = FONT
    st.font.size = Pt(size)
    st.font.bold = bold
    st.font.italic = False
    st.font.color.rgb = color
    rpr = st.element.get_or_add_rPr()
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
    pf.line_spacing = leading


def _add_bottom_border(para: Any, color_hex: str = BORDER_HEX) -> None:
    ppr = para._p.get_or_add_pPr()
    for existing in ppr.findall("{*}pBdr"):
        ppr.remove(existing)
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color_hex)
    p_bdr.append(bottom)
    ppr.append(p_bdr)


def _setup(doc: DocumentT, page_size: str, spec: LayoutSpec) -> float:
    sec = doc.sections[0]
    w, h = PAGES_MM.get(page_size, PAGES_MM["A4"])
    sec.page_width, sec.page_height = Mm(w), Mm(h)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Mm(spec.margin_mm))
    _style(doc, "Normal", spec.body_pt, None, spec.para_after_pt, CHARCOAL, spec.leading)
    _style(doc, "Title", spec.name_pt, True, spec.space_after_pt, NAVY, spec.leading)
    _style(doc, "Heading 1", spec.heading_pt, True, spec.space_after_pt, NAVY, spec.leading)
    _style(doc, "List Bullet", spec.body_pt, None, spec.bullet_after_pt, CHARCOAL, spec.leading)
    h1_pf = doc.styles["Heading 1"].paragraph_format
    h1_pf.space_before = Pt(spec.heading_before_pt)
    h1_pf.keep_with_next = True
    # The bundled Word template also defines unused styles with theme colors.
    for element in doc.styles.element.iter():
        for attribute in _THEME_COLOR_ATTRS:
            element.attrib.pop(attribute, None)
        if element.tag == qn("w:color") and element.get(qn("w:val"), "").upper() not in _PALETTE:
            element.set(qn("w:val"), str(CHARCOAL))
    cp = doc.core_properties
    for attr in ("author", "title", "subject", "keywords", "comments", "last_modified_by"):
        setattr(cp, attr, "")
    cp.category = ""
    return w - 2.0 * spec.margin_mm


def _run(
    para: Any,
    text: str,
    *,
    size: float,
    color: RGBColor,
    bold: bool = False,
    italic: bool = False,
) -> None:
    r = para.add_run(text)
    r.font.name = FONT
    r.font.size = Pt(size)
    r.font.color.rgb = color
    if bold:
        r.bold = True
    if italic:
        r.italic = True


def _write(doc: DocumentT, b: Block, spec: LayoutSpec, usable_width_mm: float) -> None:
    if b.kind == "name":
        doc.add_paragraph(b.text, style="Title")
    elif b.kind == "headline":
        p = doc.add_paragraph(style="Normal")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(spec.para_after_pt)
        _run(p, b.text, size=spec.body_pt, color=SLATE, bold=True)
    elif b.kind == "contact":
        p = doc.add_paragraph(style="Normal")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(spec.space_after_pt)
        _run(p, b.text, size=spec.meta_pt, color=MUTED)
    elif b.kind == "heading":
        p = doc.add_paragraph(b.text, style="Heading 1")
        p.paragraph_format.keep_with_next = True
        _add_bottom_border(p, BORDER_HEX)
    elif b.kind == "entry_header":
        p = doc.add_paragraph(style="Normal")
        pf = p.paragraph_format
        pf.keep_with_next = True
        pf.space_before = Pt(spec.entry_before_pt)
        pf.space_after = Pt(spec.entry_after_pt)
        if b.right:
            pf.tab_stops.add_tab_stop(Mm(usable_width_mm), WD_TAB_ALIGNMENT.RIGHT)
        if b.text:
            _run(p, b.text, size=spec.body_pt, color=CHARCOAL, bold=True)
        if b.secondary:
            if b.text:
                _run(p, " \u2014 ", size=spec.body_pt, color=MUTED)
            _run(p, b.secondary, size=spec.body_pt, color=SLATE, bold=True)
        if b.right:
            _run(p, "\t" + b.right, size=spec.meta_pt, color=MUTED)
    elif b.kind == "bullet":
        doc.add_paragraph(b.text, style="List Bullet")
    elif b.kind == "tech_stack":
        p = doc.add_paragraph(style="Normal")
        pf = p.paragraph_format
        pf.space_before = Pt(spec.tech_before_pt)
        pf.space_after = Pt(spec.tech_after_pt)
        if b.secondary:
            _run(p, f"{b.text}: ", size=spec.meta_pt, color=MUTED, bold=True, italic=True)
            _run(p, b.secondary, size=spec.meta_pt, color=MUTED, italic=True)
        else:
            _run(p, b.text, size=spec.meta_pt, color=MUTED, italic=True)
    elif b.kind == "skill_group":
        p = doc.add_paragraph(style="Normal")
        p.paragraph_format.space_after = Pt(spec.para_after_pt)
        if b.secondary:
            _run(p, f"{b.text}: ", size=spec.body_pt, color=CHARCOAL, bold=True)
            _run(p, b.secondary, size=spec.body_pt, color=CHARCOAL)
        else:
            _run(p, b.text, size=spec.body_pt, color=CHARCOAL, bold=True)
    elif b.kind == "title":
        p = doc.add_paragraph(style="Normal")
        p.paragraph_format.keep_with_next = True
        _run(p, b.text, size=spec.body_pt, color=CHARCOAL, bold=True)
    else:
        doc.add_paragraph(b.text, style="Normal")


def build_docx_bytes(
    draft: ResumeDraft, model: ResumeModel, page_size: str = "A4", density: str = "normal"
) -> bytes:
    """`draft` must already be verified (accepted items only)."""
    doc = docx.Document()
    spec = get_spec("docx", density)
    usable_width_mm = _setup(doc, page_size, spec)
    for b in build_layout(draft, model):
        _write(doc, b, spec, usable_width_mm)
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
            fixed = zipfile.ZipInfo(info.filename, date_time=_FIXED_ZIP_DT)
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.external_attr = info.external_attr
            # Export uses ordinary Word styles without visual effects. Keep the
            # compatibility part synchronized with the styles written above.
            path = info.filename
            if path == "word/stylesWithEffects.xml":
                path = "word/styles.xml"
            dst.writestr(fixed, src.read(path))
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
