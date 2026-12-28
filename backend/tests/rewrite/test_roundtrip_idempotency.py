"""Phase 6.3.1: 3-hop DOCX round-trip convergence & idempotency tests across diverse resumes."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.nlp import analyze_job
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.check_structure import SECTION_RANK
from app.rewrite.enforce import enforce_draft
from app.rewrite.engine import generate_draft
from app.rewrite.export import export_draft
from app.rewrite.export.density import density_of
from app.rewrite.normalize import squash
from app.rewrite_api_schemas import RewritePatch
from app.schemas import JobAnalysis, ParsedDocument, ResumeDraft, ResumeModel
from app.services.rewrite_decisions import apply_patch

_TEMPLATE_SUMMARY_RE = re.compile(
    r"^(?:Experienced with|Core strengths in|Proficient in)\s+.+\.$", re.IGNORECASE
)

SENIOR_JAVA_JD = (
    "Senior Backend Java Engineer\n"
    "We are hiring a Senior Backend Java Engineer to build distributed payment and security "
    "microservices. Requirements: Java, Spring Boot, PostgreSQL, Kafka, RabbitMQ, Docker, "
    "Kubernetes, AWS, Go, REST APIs, and SQL. Experience with observability, high-volume "
    "transaction systems, and cloud-native CI/CD pipelines is strongly valued."
)


@dataclass
class HopSnapshot:
    doc: ParsedDocument
    model: ResumeModel
    draft: ResumeDraft
    docx_bytes: bytes


def _sidebar_2col_pdf_bytes() -> bytes:
    """Case (a): 2-column sidebar PDF with headless contact, Currently date, Tech & certs."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)

    # Left main column
    c.setFont("Helvetica-Bold", 16)
    c.drawString(46, 745, "Alex Rivera")
    c.setFont("Helvetica", 9.5)
    left_lines: list[tuple[str, float, str]] = [
        ("Helvetica", 9.5, "Backend software engineer with ten years of experience designing"),
        ("Helvetica", 9.5, "distributed microservices, event-driven architectures, and APIs."),
        ("Helvetica", 9.5, ""),
        ("Helvetica-Bold", 11, "EXPERIENCE"),
        ("Helvetica-Bold", 10, "Appgate, Colombia (Hybrid) — Senior Software Engineer"),
        ("Helvetica", 8.5, "May 2023 - Currently"),
        ("Helvetica", 9.5, "Technologies: Java · Spring Boot · PostgreSQL · Kafka · Docker"),
        ("Helvetica", 9.5, "• Migrated core security microservices to Java 17 and Spring Boot."),
        ("Helvetica", 9.5, "• Reduced PostgreSQL batch reporting time from 27 min to <1s."),
        ("Helvetica", 9.5, ""),
        ("Helvetica-Bold", 10, "Commure, Remote — Senior Software Engineer"),
        ("Helvetica", 8.5, "August 2020 - April 2023"),
        ("Helvetica", 9.5, "Technologies: Go · Java · PostgreSQL · Kubernetes · AWS"),
        ("Helvetica", 9.5, "• Migrated clinical data services to PostgreSQL on AWS clusters."),
        ("Helvetica", 9.5, "• Built Go and Java REST APIs serving enterprise hospital networks."),
        ("Helvetica", 9.5, ""),
        ("Helvetica-Bold", 10, "PayU, Colombia — Software Engineer"),
        ("Helvetica", 8.5, "March 2016 - July 2020"),
        ("Helvetica", 9.5, "Technologies: Java · RabbitMQ · PostgreSQL · Docker"),
        ("Helvetica", 9.5, "• Engineered high-throughput payment settlement APIs in Java."),
        ("Helvetica", 9.5, "• Automated integration testing across regional payment gateways."),
        ("Helvetica", 9.5, ""),
        ("Helvetica-Bold", 11, "EDUCATION"),
        ("Helvetica", 9.5, "University of Quindio — B.E. Systems and Computer Engineering"),
        ("Helvetica", 8.5, "2010 - 2015"),
        ("Helvetica", 9.5, ""),
        ("Helvetica-Bold", 10.5, "Oracle — Certification"),
        ("Helvetica", 8.5, "December 2015"),
        ("Helvetica", 9.5, "Oracle Certified Professional, Java SE Programmer"),
    ]
    y = 720.0
    for font_name, font_pt, txt in left_lines:
        if txt:
            c.setFont(font_name, font_pt)
            c.drawString(46, y, txt)
            y -= 15.0
        else:
            y -= 8.0

    # Narrow right sidebar: headless contact at top, then SKILLS + inline Languages:
    side_lines: list[tuple[str, float, str]] = [
        ("Helvetica", 9.0, "• alex.rivera@example.com"),
        ("Helvetica", 9.0, "• (+57) 310 555 0144"),
        ("Helvetica", 9.0, "• Armenia, Colombia"),
        ("Helvetica", 9.0, "• linkedin.com/in/alex-rivera-"),
        ("Helvetica", 9.0, "dev"),
        ("Helvetica", 9.0, "• github.com/alexrivera"),
        ("Helvetica", 9.0, ""),
        ("Helvetica-Bold", 11.0, "SKILLS"),
        ("Helvetica-Bold", 9.5, "Programming Languages:"),
        ("Helvetica", 9.0, "Java, Go, Python, SQL"),
        ("Helvetica", 9.0, ""),
        ("Helvetica-Bold", 9.5, "Cloud & Data:"),
        ("Helvetica", 9.0, "Spring Boot, PostgreSQL,"),
        ("Helvetica", 9.0, "Kafka, RabbitMQ, Docker,"),
        ("Helvetica", 9.0, "Kubernetes, AWS"),
        ("Helvetica", 9.0, ""),
        ("Helvetica", 9.0, "Languages: English, Spanish"),
    ]
    sy = 745.0
    for font_name, font_pt, txt in side_lines:
        if txt:
            c.setFont(font_name, font_pt)
            c.drawString(430, sy, txt)
            sy -= 14.5
        else:
            sy -= 8.0

    c.save()
    return buf.getvalue()


def _promoted_current_job_resume() -> str:
    """Case (b): Misplaced current job under Additional Information alongside non-job lines."""
    return (
        "Jordan Taylor\n"
        "jordan.taylor@example.com | (555) 014-2233 | Denver, CO\n\n"
        "SUMMARY\n"
        "Backend engineer experienced in distributed Java microservices and cloud APIs.\n\n"
        "EXPERIENCE\n"
        "Merlin Cloud, Remote — Backend Engineer\n"
        "Jun 2019 - Dec 2021\n"
        "Technologies: Java · PostgreSQL · RabbitMQ · Docker\n"
        "- Built event-driven order processing services with Java and RabbitMQ.\n"
        "- Cut PostgreSQL read replica lag by 40% across regional clusters.\n\n"
        "Lumen Systems, Denver, CO — Software Developer\n"
        "May 2016 - May 2019\n"
        "Technologies: Java · SQL · Docker\n"
        "- Developed REST APIs and automated integration suites for billing modules.\n"
        "- Improved deployment reliability with containerized Docker builds.\n\n"
        "EDUCATION\n"
        "B.S. Computer Science, Colorado State University, 2016\n\n"
        "SKILLS\n"
        "Programming Languages: Java, Python, SQL\n"
        "Cloud & Data: Spring Boot, PostgreSQL, RabbitMQ, Docker, Kubernetes, AWS\n"
        "Languages: English, Spanish\n\n"
        "Additional Information\n"
        "Open-source contributor to distributed tracing libraries.\n"
        "Senior Software Engineer, Globex FinTech | Remote | Jan 2022 - Currently\n"
        "- Architected and built Java and Spring Boot settlement microservices on Kubernetes.\n"
        "- Scaled Kafka event consumers processing 50k financial transactions per minute.\n"
    )


def _out_of_order_multigroup_resume() -> str:
    """Case (c): Out-of-order sections (Education before Skills) & non-chronological entries."""
    return (
        "Morgan Reyes\n"
        "morgan.reyes@example.com | (555) 019-7788 | Austin, TX | github.com/morganreyes\n\n"
        "SUMMARY\n"
        "Software engineer building scalable cloud-native backend systems and data pipelines.\n\n"
        "EDUCATION\n"
        "B.S. Software Engineering, University of Texas, 2014\n\n"
        "EXPERIENCE\n"
        "Legacy Telco, Austin, TX — Java Developer\n"
        "Jan 2015 - Feb 2018\n"
        "Technologies: Java · SQL · PostgreSQL\n"
        "- Developed billing batch processors in Java and PostgreSQL for telecom accounts.\n"
        "- Reduced invoice generation runtime by 30% through SQL index tuning.\n\n"
        "Apex Platform, Remote — Senior Backend Engineer\n"
        "Apr 2022 - Currently\n"
        "Technologies: Java · Spring Boot · Kafka · Kubernetes · AWS\n"
        "- Designed distributed Spring Boot and Kafka services handling 10M daily events.\n"
        "- Automated multi-region Kubernetes deployments across AWS infrastructure.\n\n"
        "Midway Commerce, Austin, TX — Software Engineer\n"
        "Mar 2018 - Mar 2022\n"
        "Technologies: Go · Java · RabbitMQ · Docker · PostgreSQL\n"
        "- Built Go and Java checkout microservices backed by PostgreSQL and RabbitMQ.\n"
        "- Improved checkout API p99 latency by 35% during peak retail traffic.\n\n"
        "CERTIFICATIONS\n"
        "AWS Certified Solutions Architect - Associate (2021)\n\n"
        "SKILLS\n"
        "Programming Languages:\n"
        "SQL, Go, Java, Python\n"
        "Databases & Messaging:\n"
        "RabbitMQ, PostgreSQL, Kafka\n"
        "Cloud & DevOps:\n"
        "Docker, AWS, Kubernetes\n"
        "Languages: English, Spanish\n\n"
        "PROJECTS\n"
        "OpenTrace Collector — High-throughput OpenTelemetry span router in Go and Kafka.\n"
    )


def _run_3_hop_roundtrip(doc1: ParsedDocument, job: JobAnalysis) -> list[HopSnapshot]:
    hops: list[HopSnapshot] = []
    cur_doc = doc1
    for idx in range(1, 4):
        model = build_resume_model(cur_doc)
        res = generate_draft(cur_doc, model, job)
        assert res.ok and res.draft is not None, f"Hop {idx} refused: {res.refusal_detail}"
        accepted = apply_patch(
            res.draft, RewritePatch(accept_all=True), model, job, allow_likely=False
        )
        verified = enforce_draft(accepted, model, job, complete=True)
        assert not verified.failed, f"Hop {idx} failed verification: {verified.violations}"
        live_violations = [
            v
            for v in verified.violations
            if v.item_id is None
            or any(i.id == v.item_id and i.decision != "rejected" for i in verified.items)
        ]
        assert live_violations == []

        docx_bytes = export_draft(
            verified, model, "docx", f"roundtrip-hop-{idx}", density=density_of(verified)
        ).data
        hops.append(HopSnapshot(doc=cur_doc, model=model, draft=verified, docx_bytes=docx_bytes))
        cur_doc = parse_resume(docx_bytes, f"roundtrip-hop-{idx}.docx", None)

    # Also parse the exported Hop 3 DOCX (`doc4` / `model4`) to confirm post-Hop-3 parity.
    model4 = build_resume_model(cur_doc)
    assert model4.unassigned == []
    assert [s.kind for s in hops[1].doc.sections] == [s.kind for s in cur_doc.sections]
    assert len(hops[1].model.experience) == len(model4.experience)
    assert [len(e.bullets) for e in hops[1].model.experience] == [
        len(e.bullets) for e in model4.experience
    ]
    assert [len(e.tech_stack) for e in hops[1].model.experience] == [
        len(e.tech_stack) for e in model4.experience
    ]
    return hops


def _assert_hop_convergence(hops: list[HopSnapshot]) -> None:
    hop2, hop3 = hops[1], hops[2]
    doc2, model2, draft2 = hop2.doc, hop2.model, hop2.draft
    doc3, model3, draft3 = hop3.doc, hop3.model, hop3.draft

    # 1. Canonical section order & exact Hop 2 == Hop 3 section stability
    kinds2 = [s.kind for s in doc2.sections]
    kinds3 = [s.kind for s in doc3.sections]
    assert kinds2 == kinds3
    ranks2 = [SECTION_RANK[k] for k in kinds2]
    assert ranks2 == sorted(ranks2), f"Sections not in canonical ATS order: {kinds2}"

    # 2. Experience count & zero unassigned text
    assert len(model2.experience) == len(model3.experience)
    assert model2.unassigned == []
    assert model3.unassigned == []

    # 3. Bullet counts & Tech Stack counts per entry
    assert [len(e.bullets) for e in model2.experience] == [
        len(e.bullets) for e in model3.experience
    ]
    assert [len(e.tech_stack) for e in model2.experience] == [
        len(e.tech_stack) for e in model3.experience
    ]

    # 4. Summary item count & skill count stabilize at Hop 2 (count(Hop 2) == count(Hop 3))
    assert len(model2.summary) == len(model3.summary)
    assert len(model2.skills) == len(model3.skills)

    sum2 = [
        i.text
        for i in draft2.items
        if i.section == "summary" and i.role == "summary" and i.op != "drop"
    ]
    sum3 = [
        i.text
        for i in draft3.items
        if i.section == "summary" and i.role == "summary" and i.op != "drop"
    ]
    assert len(sum2) == len(sum3)
    assert sum(1 for t in sum3 if _TEMPLATE_SUMMARY_RE.match(t.strip())) <= 1
    assert not any(t.lower().startswith("experienced with ") for t in sum3)

    skills2 = [i.text for i in draft2.items if i.role == "skill" and i.op != "drop"]
    skills3 = [i.text for i in draft3.items if i.role == "skill" and i.op != "drop"]
    assert len(skills2) == len(skills3)
    assert skills2 == skills3

    # 5. Zero company headers are ever glued into any entry's bullets
    for snap in (hop2, hop3):
        m = snap.model
        companies = [squash(m.spans[e.company].text) for e in m.experience if e.company]
        assert len(companies) == len(m.experience)
        for idx, entry in enumerate(m.experience):
            bullet_blob = " ".join(squash(m.spans[b].text) for b in entry.bullets)
            assert "Tech Stack:" not in bullet_blob
            assert "Technologies:" not in bullet_blob
            for other_idx, comp in enumerate(companies):
                if other_idx != idx:
                    assert comp not in bullet_blob, (
                        f"Company '{comp}' glued into bullets of entry {entry.id}: {bullet_blob}"
                    )


def test_roundtrip_3hop_two_column_sidebar_pdf() -> None:
    job = analyze_job(SENIOR_JAVA_JD, "Senior Backend Java Engineer")
    doc1 = parse_resume(_sidebar_2col_pdf_bytes(), "sidebar_2col.pdf", None)
    assert doc1.layout is not None and doc1.layout.column_count == 2
    assert doc1.contact.linkedin_url == "linkedin.com/in/alex-rivera-dev"

    hops = _run_3_hop_roundtrip(doc1, job)
    _assert_hop_convergence(hops)

    # Verify specific sidebar PDF features survived all 3 hops cleanly.
    m3 = hops[2].model
    assert [squash(m3.spans[e.company].text) for e in m3.experience if e.company] == [
        "Appgate",
        "Commure",
        "PayU",
    ]
    assert [len(e.tech_stack) for e in m3.experience] == [1, 1, 1]
    assert len(m3.certifications) >= 1
    assert any("Oracle Certified Professional" in m3.spans[s].text for s in m3.certifications)
    assert hops[2].doc.contact.linkedin_url == "linkedin.com/in/alex-rivera-dev"


def test_roundtrip_3hop_promoted_current_job_under_additional_info() -> None:
    job = analyze_job(SENIOR_JAVA_JD, "Senior Backend Java Engineer")
    doc1 = parse_resume(None, None, _promoted_current_job_resume())

    hops = _run_3_hop_roundtrip(doc1, job)
    _assert_hop_convergence(hops)

    # Hop 1 promoted `p1` (Globex FinTech, Jan 2022 - Currently); Hops 2 & 3 place it #1 under
    # a single Professional Experience heading and keep the non-job line in Additional Information.
    assert any(e.promoted for e in hops[0].model.experience)
    m3 = hops[2].model
    assert [squash(m3.spans[e.company].text) for e in m3.experience if e.company] == [
        "Globex FinTech",
        "Merlin Cloud",
        "Lumen Systems",
    ]
    exp_headings = [
        it for it in hops[2].draft.items if it.role == "heading" and it.section == "experience"
    ]
    assert len(exp_headings) == 1


def test_roundtrip_3hop_multigroup_skills_and_out_of_order_sections() -> None:
    job = analyze_job(SENIOR_JAVA_JD, "Senior Backend Java Engineer")
    doc1 = parse_resume(None, None, _out_of_order_multigroup_resume())
    raw_kinds = [s.kind for s in doc1.sections]
    assert raw_kinds.index("education") < raw_kinds.index("skills")

    hops = _run_3_hop_roundtrip(doc1, job)
    _assert_hop_convergence(hops)

    # Canonical section order & reverse-chronological entries enforced from Hop 1 onward.
    assert [s.kind for s in hops[1].doc.sections] == [
        "contact",
        "summary",
        "skills",
        "experience",
        "projects",
        "education",
        "certifications",
    ]
    m3 = hops[2].model
    assert [squash(m3.spans[e.company].text) for e in m3.experience if e.company] == [
        "Apex Platform",
        "Midway Commerce",
        "Legacy Telco",
    ]
    labels3 = [m3.spans[s].text for s in m3.skills if m3.spans[s].kind == "skill_group_label"]
    assert labels3 == [
        "Programming Languages",
        "Databases & Messaging",
        "Cloud & DevOps",
        "Languages",
    ]
