"""Phase 1 parsing tests: PDF word separation, null-byte ligatures, URL wraps, sidebar & DOCX."""

import io

import docx
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.parsing import parse_resume
from app.parsing.clean import clean_text
from app.parsing.docx import extract_docx
from app.parsing.pdf import extract_pdf
from app.parsing.sections import split_sections


def _build_pdf(draw) -> bytes:  # type: ignore[no-untyped-def]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    draw(c)
    c.save()
    return buf.getvalue()


def test_x_tolerance_ratio_separates_tight_serif_words() -> None:
    """9pt Times-Roman words (~2.25pt space < default 3pt) must not glue together."""

    def draw(c: canvas.Canvas) -> None:
        c.setFont("Times-Roman", 9)
        y = 740
        lines = [
            "Alex Sample",
            "alex@example.com | (555) 010-2030 | Austin, TX",
            "",
            "EXPERIENCE",
            "Mercadolibre, Remote — Senior Software Engineer",
            "May 2023 - PRESENT",
            "• Developed scalable distributed backend services using Java, Go, and PostgreSQL.",
            "- Reduced query latency by 40 percent across core payment pipelines for users.",
            "EDUCATION",
            "B.S. Computer Science, State University, 2018",
            "SKILLS",
            "Java, Go, Python, PostgreSQL, Docker, Kubernetes, AWS, Microservices",
        ]
        for ln in lines:
            if ln:
                c.drawString(54, y, ln)
            y -= 13

    raw = extract_pdf(_build_pdf(draw))
    assert "May 2023 - PRESENT" in raw.text
    assert "May2023" not in raw.text
    assert "Senior Software Engineer" in raw.text
    assert "SeniorSoftwareEngineer" not in raw.text
    assert "\n• Developed scalable" in raw.text
    assert "(cid:127)" not in raw.text


def test_null_byte_ligatures_restored_ffi_ff_fl_fi() -> None:
    sample = (
        "Built back-o\x00ce tools for di\x00erent e\x00cient work\x00ows. "
        "Updated pro\x00le con\x00guration for \x00nancial sta\x00 under high tra\x00c "
        "with positive in\x00uence and o\x00line support."
    )
    cleaned = clean_text(sample)
    assert "back-office" in cleaned
    assert "different" in cleaned
    assert "efficient" in cleaned
    assert "workflows" in cleaned
    assert "profile" in cleaned
    assert "configuration" in cleaned
    assert "financial" in cleaned
    assert "staff" in cleaned
    assert "traffic" in cleaned
    assert "influence" in cleaned
    assert "offline" in cleaned
    assert "\x00" not in cleaned
    # Clean strings without NUL remain untouched.
    assert clean_text("Standard backend engineering text.") == "Standard backend engineering text."


def test_wrapped_url_preserves_hyphen_while_prose_dehyphenates() -> None:
    raw = (
        "- linkedin.com/in/alex-sample-\ndev\n"
        "- https://github.com/my-org/my-cool-\nrepo\n"
        "Led software develop-\nment across backend services."
    )
    cleaned = clean_text(raw)
    assert "linkedin.com/in/alex-sample-dev" in cleaned
    assert "https://github.com/my-org/my-cool-repo" in cleaned
    assert "development" in cleaned
    assert "develop-ment" not in cleaned


def test_page1_sidebar_headless_contact_hoisted_above_experience() -> None:
    """Headless contact lines at top of Page-1 right sidebar hoist to Section[0] (contact)."""

    def draw(c: canvas.Canvas) -> None:
        # Left column (main flow)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(48, 740, "Alex Sample")
        c.setFont("Helvetica", 10)
        main_lines = [
            "Backend software engineer with twelve years of experience designing scalable",
            "distributed services, APIs, and event-driven architectures in Java and Go.",
            "Extensive background building high-throughput payment and security systems.",
            "",
            "EXPERIENCE",
            "Acme Corp, Remote — Senior Software Engineer",
            "May 2023 - Currently",
            "- Built distributed Java and Spring Boot services serving millions of requests.",
            "- Improved PostgreSQL query performance across payment workflows by 45 percent.",
            "- Collaborated with product and platform teams on CI/CD and Kubernetes rollouts.",
            "",
            "Beta Systems, Colombia — Software Engineer",
            "Jan 2020 - Apr 2023",
            "- Designed REST APIs and microservices in Java and Python for enterprise clients.",
            "- Maintained automated testing pipelines and observability dashboards in Datadog.",
            "",
            "EDUCATION",
            "State University — B.S. Computer Science",
            "2012 - 2016",
        ]
        y = 708
        for ln in main_lines:
            if ln:
                c.drawString(48, y, ln)
            y -= 16

        # Narrow right sidebar starting with headless contact lines (before SKILLS)
        side_lines = [
            "• alex@example.com",
            "• (+57) 312 555 0199",
            "• Quindío, Colombia",
            "• linkedin.com/in/alex-sample-",
            "dev",
            "• github.com/alexsample",
            "",
            "SKILLS",
            "Java, Go, Python,",
            "Spring Boot, SQL,",
            "PostgreSQL, Docker,",
            "Kubernetes, AWS",
            "",
            "AWARDS",
            "Hackathon Winner 2022",
        ]
        y = 740
        for ln in side_lines:
            if ln:
                c.drawString(430, y, ln)
            y -= 16

    doc = parse_resume(_build_pdf(draw), "sidebar_contact.pdf", None)
    assert doc.layout is not None and doc.layout.column_count == 2
    assert "column_order_uncertain" not in doc.warnings
    assert doc.sections[0].kind == "contact"
    sec0 = doc.text[doc.sections[0].start : doc.sections[0].end]
    assert "Alex Sample" in sec0
    assert "alex@example.com" in sec0
    assert "Quindío, Colombia" in sec0
    assert "linkedin.com/in/alex-sample-dev" in sec0
    assert "github.com/alexsample" in sec0
    assert doc.contact.linkedin_url == "linkedin.com/in/alex-sample-dev"
    assert doc.sections[1].kind == "summary"
    assert doc.sections[2].kind == "experience"
    assert any(s.kind == "skills" for s in doc.sections)


def test_sidebar_starting_with_heading_is_not_hoisted() -> None:
    """When Page-1 sidebar starts with a heading (SKILLS), nothing is hoisted."""

    def draw(c: canvas.Canvas) -> None:
        c.setFont("Helvetica-Bold", 15)
        c.drawString(48, 740, "Jane Doe")
        c.setFont("Helvetica", 10)
        c.drawString(48, 722, "jane@example.com | (555) 010-2030")
        y = 690
        for ln in [
            "EXPERIENCE",
            "Acme Corp, Remote — Software Engineer",
            "Jan 2021 - Present",
            "- Built reliable Python and SQL data pipelines across enterprise teams.",
            "- Deployed containerized microservices on AWS and Kubernetes clusters.",
            "- Maintained automated integration test suites and monitoring alerts.",
            "EDUCATION",
            "State University — B.S. Computer Science (2016 - 2020)",
        ]:
            c.drawString(48, y, ln)
            y -= 18

        y = 740
        for ln in [
            "SKILLS",
            "Python, SQL,",
            "Docker, AWS,",
            "Kubernetes,",
            "PostgreSQL,",
            "Kafka, Redis",
            "LANGUAGES",
            "English, Spanish",
        ]:
            c.drawString(430, y, ln)
            y -= 18

    doc = parse_resume(_build_pdf(draw), "sidebar_skills.pdf", None)
    assert doc.sections[0].kind == "contact"
    sec0 = doc.text[doc.sections[0].start : doc.sections[0].end]
    assert "SKILLS" not in sec0
    assert "Python" not in sec0


def test_em_dash_cert_header_not_misclassified_as_other_section() -> None:
    text = (
        "Alex Sample\n"
        "alex@example.com\n\n"
        "— EDUCATION —\n\n"
        "State University — B.S. Computer Science\n"
        "2010 - 2014\n\n"
        "Oracle — Certification\n"
        "December 2015\n\n"
        "Oracle Certified Professional, Java SE Programmer\n\n"
        "Scrum Agile Institute — Certification\n"
        "February 2018\n\n"
        "Scrum Master Instructor\n\n"
        "Custom Highlights\n"
        "Some notable achievement here."
    )
    big = frozenset(
        {
            "Oracle — Certification",
            "Scrum Agile Institute — Certification",
            "Custom Highlights",
        }
    )
    sections = split_sections(text, big)
    headings = [(s.kind, s.heading) for s in sections]
    assert ("education", "— EDUCATION —") in headings
    assert ("other", "Custom Highlights") in headings
    assert not any(h and "Oracle" in h for _, h in headings)
    assert not any(h and "Scrum Agile Institute" in h for _, h in headings)


def test_docx_preserves_tabs_list_bullets_and_headings() -> None:
    d = docx.Document()
    d.add_paragraph("Alex Sample")
    d.add_paragraph("alex@example.com | (555) 010-2030 | Austin, TX")

    d.add_heading("Experience", level=1)
    p_hdr = d.add_paragraph()
    r1 = p_hdr.add_run("Senior Engineer — Acme Corp")
    r1.add_tab()
    p_hdr.add_run("Remote | May 2023 - Currently")

    d.add_paragraph(
        "Built distributed Java and Spring Boot services for enterprise customers.",
        style="List Bullet",
    )
    # Also test raw <w:numPr> paragraph without List Bullet style name
    p_num = d.add_paragraph("Reduced query response time by 40 percent on PostgreSQL.")
    p_num._p.get_or_add_pPr().append(
        parse_xml(f"<w:numPr {nsdecls('w')}><w:ilvl w:val='0'/><w:numId w:val='1'/></w:numPr>")
    )

    # Bordered short heading paragraph (<w:pBdr>)
    p_bdr = d.add_paragraph("Technical Skills")
    p_bdr._p.get_or_add_pPr().append(
        parse_xml(
            f"<w:pBdr {nsdecls('w')}><w:bottom w:val='single' w:sz='6' w:color='1B365D'/></w:pBdr>"
        )
    )
    d.add_paragraph("Java, Spring Boot, PostgreSQL, Docker, Kubernetes, AWS")

    buf = io.BytesIO()
    d.save(buf)
    raw = extract_docx(buf.getvalue())

    assert "Senior Engineer — Acme Corp | Remote | May 2023 - Currently" in raw.text
    assert "- Built distributed Java and Spring Boot services" in raw.text
    assert "- Reduced query response time by 40 percent" in raw.text
    assert "\n\nExperience\n" in raw.text
    assert "\n\nTechnical Skills\n" in raw.text
    assert "Experience" in raw.big_lines
    assert "Technical Skills" in raw.big_lines
