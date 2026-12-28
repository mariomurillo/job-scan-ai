"""Export unit tests (plan 16e2 / Phase 5): Executive ATS DOCX/PDF/TXT/MD, palette & metrics."""

import io
import re
import sys
import zipfile

import docx
import pytest
from draft_helpers import RESUME, job, make_model
from export_helpers import reparse, tokens

from app.checks import run_checks
from app.errors import AppError
from app.nlp.implications import get_implications
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.check_structure import SECTION_RANK
from app.rewrite.enforce import enforce_draft
from app.rewrite.export import export_draft, safe_name
from app.rewrite.export.layout import Block, build_layout
from app.rewrite.export.metrics import SPECS, estimate_pages
from app.rewrite.export.pdf import pdf_available, to_pdf
from app.rewrite.export.text import to_markdown, to_txt
from app.rewrite.recency import chronological_entry_ids
from app.rewrite.render import render_text
from app.schemas import DraftItem, ResumeDraft, ResumeModel, SourceSpan

ALLOWED_COLORS = {"000000", "AUTO", "1B365D", "2C5282", "1F2937", "4B5563", "CBD5E1"}

_ROLE = {
    "name": "name",
    "headline": "headline",
    "contact": "contact",
    "summary_sentence": "summary",
    "entry_title": "entry_title",
    "entry_company": "entry_company",
    "entry_dates": "entry_dates",
    "entry_location": "entry_location",
    "entry_tech_stack": "entry_tech_stack",
    "bullet": "bullet",
    "skill_group_label": "skill_group_label",
    "skill_item": "skill",
    "education_line": "education",
    "cert_line": "cert",
    "project_line": "project",
    "other_line": "other",
    "heading": "heading",
}


def _verified(text: str = RESUME) -> tuple[ResumeDraft, ResumeModel]:
    doc = parse_resume(None, None, text)
    model = build_resume_model(doc)
    entry_rank = {eid: idx for idx, eid in enumerate(chronological_entry_ids(model))}

    def _sec(sp: SourceSpan) -> str:
        over = model.section_overrides.get(sp.id)
        if over is not None:
            return over
        if sp.section_index < len(doc.sections):
            return doc.sections[sp.section_index].kind
        return "other"

    def _sort_key(sp: SourceSpan) -> tuple[int, int, int, int]:
        sec = _sec(sp)
        s_rank = SECTION_RANK.get(sec, len(SECTION_RANK))
        if sec == "experience":
            if sp.kind == "heading":
                return (s_rank, -1, 0, sp.start)
            e_rank = entry_rank.get(sp.entry_id or "", len(entry_rank))
            return (s_rank, e_rank, 1, sp.start)
        return (s_rank, sp.section_index, 0 if sp.kind == "heading" else 1, sp.start)

    spans = sorted(model.spans.values(), key=_sort_key)
    items = [
        DraftItem(
            id=f"d{n}",
            section=_sec(sp),
            entry_id=sp.entry_id,
            role=_ROLE[sp.kind],  # type: ignore[arg-type]
            text=sp.text,
            sources=[sp.id],
            op="keep",
            decision="accepted",
            reason="Copied from your resume.",
        )
        for n, sp in enumerate(spans)
    ]
    g = get_implications()
    raw = ResumeDraft(
        model_sha256=model.source_sha256,
        items=items,
        implications_version=g.version if g else "",
    )
    draft = enforce_draft(raw, model, None, complete=True)
    assert not draft.failed, draft.violations
    return draft, model


def _item(
    item_id: str,
    section: str,
    role: str,
    text: str,
    entry_id: str | None = None,
) -> DraftItem:
    return DraftItem(
        id=item_id,
        section=section,
        entry_id=entry_id,
        role=role,  # type: ignore[arg-type]
        text=text,
        op="keep",
        decision="accepted",
    )


def _export_bytes(
    fmt: str, page_size: str = "A4", text: str = RESUME, density: str = "normal"
) -> bytes:
    draft, model = _verified(text)
    return export_draft(
        draft,
        model,
        fmt,
        "resume-tailored-test",
        page_size,
        density,  # type: ignore[arg-type]
    ).data


def _xml(data: bytes) -> str:
    z = zipfile.ZipFile(io.BytesIO(data))
    return "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xml"))


def _relative_luminance(hex_rgb: str) -> float:
    def _lin(ch: int) -> float:
        c = ch / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r = _lin(int(hex_rgb[0:2], 16))
    g = _lin(int(hex_rgb[2:4], 16))
    b = _lin(int(hex_rgb[4:6], 16))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_docx_has_no_forbidden_elements() -> None:
    raw = _export_bytes("docx")
    xml = _xml(raw)
    for tag in ("<w:tbl>", "w:txbxContent", "w:drawing", "w:vanish", "w:pict", "w:ins ", "w:del "):
        assert tag not in xml
    doc_xml = zipfile.ZipFile(io.BytesIO(raw)).read("word/document.xml").decode()
    d = docx.Document(io.BytesIO(raw))
    used = "".join(d.styles[n].element.xml for n in ("Normal", "Title", "Heading 1", "List Bullet"))
    for part in (doc_xml, used):
        colors = {c.upper() for c in re.findall(r'w:color w:val="([0-9A-Fa-f]{6}|auto)"', part)}
        assert colors <= ALLOWED_COLORS
        for c in colors - {"AUTO"}:
            assert _relative_luminance(c) < 0.65, f"Low-contrast run color #{c}"
        assert "themeColor" not in part
    assert "w:headerReference" not in doc_xml and "w:footerReference" not in doc_xml

    tab_paras = [p for p in d.paragraphs if "w:tab/" in p._p.xml]
    assert len(tab_paras) == 2
    for p in tab_paras:
        assert p.style.name == "Normal"  # type: ignore[union-attr]
        assert "\u2014" in p.text and "\t" in p.text
        assert p.paragraph_format.keep_with_next is True

    h1_paras = [p for p in d.paragraphs if p.style.name == "Heading 1"]  # type: ignore[union-attr]
    assert len(h1_paras) >= 4
    for p in h1_paras:
        assert "w:pBdr" in p._p.xml and 'w:color="CBD5E1"' in p._p.xml
        assert p.paragraph_format.keep_with_next is True
    non_h1_bdr = [
        p
        for p in d.paragraphs
        if p.style.name != "Heading 1" and "w:pBdr" in p._p.xml  # type: ignore[union-attr]
    ]
    assert non_h1_bdr == []


@pytest.mark.parametrize("density", ["normal", "compact"])
def test_docx_styles_and_properties(density: str) -> None:
    raw = _export_bytes("docx", density=density)
    d = docx.Document(io.BytesIO(raw))
    styles = {p.style.name for p in d.paragraphs}  # type: ignore[union-attr]
    assert {"Title", "Heading 1", "List Bullet"} <= styles
    assert len(d.tables) == 0 and not d.inline_shapes
    assert d.core_properties.author == "" and d.core_properties.title == ""
    assert d.styles["Normal"].font.name == "Calibri"

    parsed = reparse("docx", raw)
    checks = {r.id: r for r in run_checks(parsed, job("python", "docker"))}
    assert checks["formatting.font_size"].status == "pass"
    assert checks["formatting.fonts"].status == "pass"
    assert checks["formatting.tables"].status == "pass"
    assert checks["formatting.columns"].status == "pass"
    assert checks["formatting.images"].status == "pass"
    assert checks["formatting.header_footer"].status == "pass"


@pytest.mark.parametrize(("size", "w", "h"), [("A4", 210, 297), ("LETTER", 215.9, 279.4)])
def test_docx_page_size(size: str, w: float, h: float) -> None:
    sec = docx.Document(io.BytesIO(_export_bytes("docx", size))).sections[0]
    assert sec.page_width.mm == pytest.approx(w, abs=0.2)  # type: ignore[union-attr]
    assert sec.page_height.mm == pytest.approx(h, abs=0.2)  # type: ignore[union-attr]


@pytest.mark.skipif(not pdf_available(), reason="reportlab not installed")
@pytest.mark.parametrize(("size", "w"), [("A4", 595), ("LETTER", 612)])
def test_pdf_page_size(size: str, w: int) -> None:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(_export_bytes("pdf", size))) as pdf:
        assert round(float(pdf.pages[0].width)) == pytest.approx(w, abs=1)


def test_txt_and_markdown_content() -> None:
    txt = _export_bytes("txt").decode()
    md = _export_bytes("md").decode()
    assert txt.startswith("Alex Sample\n") and "- Wrote automated tests with pytest." in txt
    assert "Senior Backend Engineer \u2014 Orbit Systems | Jan 2020 - Present" in txt
    assert "Languages: Python, SQL, Go" in txt
    assert md.startswith("# Alex Sample") and "## EXPERIENCE" in md
    assert "**Senior Backend Engineer** \u2014 **Orbit Systems** | *Jan 2020 - Present*" in md
    assert "**Languages:** Python, SQL, Go" in md
    assert txt.index("Orbit Systems") < txt.index("Lumen Works")
    for forbidden in ("AI wording", "Implied", "Added by you"):
        assert forbidden not in txt and forbidden not in md


def test_tech_stack_renders_after_bullets_and_matches_tokens() -> None:
    text = (
        "Alex Sample\nalex@example.com\n\n"
        "EXPERIENCE\n"
        "Senior Engineer, Orbit Systems, Remote, Jan 2022 - Present\n"
        "Technologies: Java \u00b7 Spring Boot \u00b7 PostgreSQL\n"
        "- Designed distributed payment APIs.\n"
        "- Cut query time from 10s to 1s.\n"
    )
    draft, model = _verified(text)
    blocks = build_layout(draft, model)
    kinds = [b.kind for b in blocks]
    assert "entry_header" in kinds and "tech_stack" in kinds
    last_bullet_idx = max(i for i, b in enumerate(blocks) if b.kind == "bullet")
    ts_idx = kinds.index("tech_stack")
    assert ts_idx > last_bullet_idx
    assert blocks[ts_idx] == Block("tech_stack", "Tech Stack", "Java, Spring Boot, PostgreSQL")

    docx_bytes = export_draft(draft, model, "docx", "ts").data
    d = docx.Document(io.BytesIO(docx_bytes))
    paras = [p.text for p in d.paragraphs]
    assert paras.index("Tech Stack: Java, Spring Boot, PostgreSQL") > paras.index(
        "Cut query time from 10s to 1s."
    )
    ts_para = next(p for p in d.paragraphs if p.text.startswith("Tech Stack:"))
    assert ts_para.runs[0].bold is True and ts_para.runs[0].italic is True
    assert ts_para.runs[1].italic is True

    txt = to_txt(blocks)
    md = to_markdown(blocks)
    assert "Tech Stack: Java, Spring Boot, PostgreSQL" in txt
    assert "*Tech Stack: Java, Spring Boot, PostgreSQL*" in md

    rendered = render_text(draft, model)
    assert "Tech Stack: Java, Spring Boot, PostgreSQL" in rendered
    assert tokens(reparse("docx", docx_bytes).text) == tokens(rendered)
    assert tokens(txt) == tokens(rendered)
    if pdf_available():
        pdf_bytes = export_draft(draft, model, "pdf", "ts").data
        assert tokens(reparse("pdf", pdf_bytes).text) == tokens(rendered)


def test_skill_group_bolds_label_no_double_colon_and_legacy_flat_skills() -> None:
    model = make_model(RESUME)
    draft_grouped = ResumeDraft(
        model_sha256=model.source_sha256,
        items=[
            _item("1", "contact", "name", "Alex Sample"),
            _item("2", "skills", "heading", "Technical Skills"),
            _item("3", "skills", "skill_group_label", "Programming Languages:"),
            _item("4", "skills", "skill", "Java"),
            _item("5", "skills", "skill", "Python"),
            _item("6", "skills", "skill_group_label", "Databases"),
            _item("7", "skills", "skill", "PostgreSQL"),
        ],
    )
    blocks = build_layout(draft_grouped, model)
    groups = [b for b in blocks if b.kind == "skill_group"]
    assert groups == [
        Block("skill_group", "Programming Languages", "Java, Python"),
        Block("skill_group", "Databases", "PostgreSQL"),
    ]
    assert "::" not in to_txt(blocks)
    assert "::" not in to_markdown(blocks)

    raw = export_draft(draft_grouped, model, "docx", "sk").data
    d = docx.Document(io.BytesIO(raw))
    sg_para = next(p for p in d.paragraphs if p.text.startswith("Programming Languages:"))
    assert "::" not in sg_para.text
    assert sg_para.runs[0].text == "Programming Languages: " and sg_para.runs[0].bold is True
    assert sg_para.runs[1].text == "Java, Python" and not sg_para.runs[1].bold

    draft_flat = ResumeDraft(
        model_sha256=model.source_sha256,
        items=[
            _item("1", "skills", "skill", "Python"),
            _item("2", "skills", "skill", "Docker"),
        ],
    )
    assert build_layout(draft_flat, model) == [Block("para", "Python, Docker")]


def test_entry_header_missing_fields_have_no_dangling_separators() -> None:
    model = make_model(RESUME)
    draft = ResumeDraft(
        model_sha256=model.source_sha256,
        items=[
            _item("a1", "experience", "entry_title", "Staff Engineer", "e1"),
            _item("a2", "experience", "bullet", "Built core platform.", "e1"),
            _item("b1", "experience", "entry_company", "Acme Corp", "e2"),
            _item("b2", "experience", "entry_dates", "2020 - 2022", "e2"),
            _item("b3", "experience", "bullet", "Shipped APIs.", "e2"),
            _item("c1", "experience", "entry_title", "Lead Engineer", "e3"),
            _item("c2", "experience", "entry_company", "Globex", "e3"),
            _item("c3", "experience", "other", "Client: BankX", "e3"),
            _item("c4", "experience", "entry_location", "Remote", "e3"),
        ],
    )
    blocks = build_layout(draft, model)
    headers = [b for b in blocks if b.kind == "entry_header"]
    assert headers == [
        Block("entry_header", "Staff Engineer", "", ""),
        Block("entry_header", "Acme Corp", "", "2020 - 2022"),
        Block("entry_header", "Lead Engineer", "Globex, Client: BankX", "Remote"),
    ]
    txt = to_txt(blocks)
    assert "Staff Engineer\n" in txt
    assert "Acme Corp | 2020 - 2022\n" in txt
    assert "Lead Engineer \u2014 Globex, Client: BankX | Remote\n" in txt
    assert " \u2014 |" not in txt and "| \n" not in txt

    d = docx.Document(io.BytesIO(export_draft(draft, model, "docx", "eh").data))
    staff_p = next(p for p in d.paragraphs if p.text == "Staff Engineer")
    assert "w:tab/" not in staff_p._p.xml and "\u2014" not in staff_p.text


def test_missing_summary_and_unknown_entry_still_export() -> None:
    text = "Pat Example\npat@example.com\n\nEXPERIENCE\nDeveloper\n- Wrote Python scripts.\n"
    text += "- Fixed many bugs in the billing code and wrote tests for each fix. " * 6
    out = _export_bytes("txt", text=text).decode()
    assert "Developer" in out and "- Wrote Python scripts." in out


@pytest.mark.skipif(not pdf_available(), reason="reportlab not installed")
def test_pdf_exports_latin1_accents_and_typographic_dashes() -> None:
    blocks = [
        Block("name", "Mario Andr\u00e9s Murillo"),
        Block("headline", "Senior Backend Engineer \u2014 Java & Distributed Systems"),
        Block("contact", "Quind\u00edo, Colombia | mario@example.com"),
        Block("heading", "Professional Experience"),
        Block(
            "entry_header",
            "Senior Backend Developer",
            "Santander R\u00edo & Protecci\u00f3n",
            "Quind\u00edo | May 2023 \u2013 Present",
        ),
        Block(
            "bullet",
            "Integrated \u201cSantander R\u00edo\u201d and Protecci\u00f3n \u2014 cut latency.",
        ),
        Block("tech_stack", "Tech Stack", "Java \u00b7 Spring Boot \u2022 PostgreSQL"),
        Block("skill_group", "Languages", "Espa\u00f1ol, English"),
    ]
    pdf_bytes = to_pdf(blocks, "A4", "normal")
    assert pdf_bytes.startswith(b"%PDF")
    parsed = reparse("pdf", pdf_bytes)
    assert "Quind\u00edo" in parsed.text
    assert "Santander R\u00edo" in parsed.text
    assert "Protecci\u00f3n" in parsed.text
    assert "Java, Spring Boot" in parsed.text
    checks = {r.id: r for r in run_checks(parsed, job("java", "postgresql"))}
    assert checks["formatting.font_size"].status == "pass"
    assert checks["formatting.fonts"].status == "pass"


def test_pdf_rejects_non_latin_text() -> None:
    draft, model = _verified(RESUME.replace("Alex Sample", "Alex Sample \u4e2d"))
    if not pdf_available():
        pytest.skip("reportlab not installed")
    with pytest.raises(AppError) as exc:
        export_draft(draft, model, "pdf", "x")
    assert exc.value.code == "pdf_charset_unsupported"
    with pytest.raises(AppError) as exc2:
        to_pdf([Block("entry_header", "Engineer", "Company \u4e2d", "2023")])
    assert exc2.value.code == "pdf_charset_unsupported"


def test_pdf_without_reportlab_is_501(monkeypatch: pytest.MonkeyPatch) -> None:
    for mod in [m for m in sys.modules if m.startswith("reportlab")]:
        monkeypatch.delitem(sys.modules, mod)
    monkeypatch.setitem(sys.modules, "reportlab", None)
    draft, model = _verified()
    with pytest.raises(AppError) as exc:
        export_draft(draft, model, "pdf", "x")
    assert exc.value.status == 501 and exc.value.code == "pdf_unavailable"
    assert export_draft(draft, model, "txt", "x").data


def test_deterministic_byte_output() -> None:
    draft, model = _verified()
    fmts = ["docx", "txt", "md", *(["pdf"] if pdf_available() else [])]
    for fmt in fmts:
        a = export_draft(draft, model, fmt, "det").data  # type: ignore[arg-type]
        b = export_draft(draft, model, fmt, "det").data  # type: ignore[arg-type]
        assert a == b
    z = zipfile.ZipFile(io.BytesIO(export_draft(draft, model, "docx", "det").data))
    assert all(info.date_time == (2000, 1, 1, 0, 0, 0) for info in z.infolist())


def test_specs_geometry_and_entry_header_metrics() -> None:
    dn, dc = SPECS[("docx", "normal")], SPECS[("docx", "compact")]
    pn, pc = SPECS[("pdf", "normal")], SPECS[("pdf", "compact")]
    assert (dn.margin_mm, dn.body_pt, dn.meta_pt, dn.name_pt) == (15.0, 10.5, 10.0, 16.0)
    assert (dc.margin_mm, dc.body_pt, dc.meta_pt, dc.name_pt) == (12.7, 10.0, 9.5, 15.0)
    assert (pn.margin_mm, pn.body_pt, pn.meta_pt, pn.name_pt) == (15.0, 10.5, 10.0, 15.5)
    assert (pc.margin_mm, pc.body_pt, pc.meta_pt, pc.name_pt) == (12.7, 10.0, 9.5, 14.5)

    spec = SPECS[("docx", "normal")]
    short_eh = Block("entry_header", "Senior Engineer", "Orbit", "Remote | 2020 - Present")
    assert estimate_pages([short_eh], spec).lines == 1
    long_eh = Block(
        "entry_header",
        "Principal Distributed Systems Architecture Lead",
        "International Cloud Infrastructure Holdings",
        "San Francisco, CA (Hybrid) | Jan 2020 - Present",
    )
    assert estimate_pages([long_eh], spec).lines >= 2
    assert estimate_pages([Block("tech_stack", "Tech Stack", "Java, Spring Boot")], spec).lines == 1
    assert estimate_pages([Block("skill_group", "Languages", "Java, Python")], spec).lines == 1


def test_safe_name_has_no_traversal_or_spaces() -> None:
    assert safe_name("../../etc/my resume", "docx") == "etc-my-resume.docx"
    assert safe_name("///", "pdf") == "resume-tailored.pdf"
    assert len(safe_name("a" * 200, "md")) <= 83
