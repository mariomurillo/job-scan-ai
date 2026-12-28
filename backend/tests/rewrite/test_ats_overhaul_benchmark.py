"""End-to-End Benchmark Acceptance Matrix (Spec Section 5.4 — All 14 Quality Dimensions).

Uses 100% synthetic PII in git-tracked code while reproducing every structural, lexical,
typographic, and JD feature of the 4-page multi-column Senior / Lead Backend Java Engineer case.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

import docx
import pytest
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.checks import run_checks
from app.nlp import analyze_job
from app.parsing import parse_resume
from app.parsing.clean import clean_text
from app.rewrite import assess_trust, build_resume_model
from app.rewrite.check_structure import SECTION_RANK
from app.rewrite.enforce import enforce_draft
from app.rewrite.engine import generate_draft
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.explain import REASON_INVERTED_METRIC
from app.rewrite.export import export_draft
from app.rewrite.export.density import density_of
from app.rewrite.export.layout import Block, build_layout
from app.rewrite.export.pdf import pdf_available
from app.rewrite.hygiene import skill_groups
from app.rewrite.llm_step import apply_llm_edits
from app.rewrite.normalize import squash
from app.rewrite.relevance import JobRelevanceScorer, bullet_relevance
from app.rewrite.render import render_text
from app.rewrite.types import RewriteOptions
from app.rewrite_api_schemas import RewritePatch
from app.schemas import UserFact
from app.services.rewrite_decisions import apply_patch

LOCAL_BENCH_PDF = Path("/Users/mario.murillo/Documents/Resume Mario Murillo.pdf")
ALLOWED_DOCX_COLORS = {
    "000000",
    "AUTO",
    "1B365D",
    "2C5282",
    "1F2937",
    "4B5563",
    "CBD5E1",
}

BENCHMARK_JD = (
    "Senior / Lead Backend Java Engineer\n"
    "We are seeking a Senior / Lead Backend Java Engineer to architect, modernize, and scale "
    "mission-critical distributed backend platforms.\n\n"
    "Required Qualifications:\n"
    "- 8+ years of backend software engineering experience with deep expertise in Java (Java 17), "
    "Spring Boot, Spring, REST APIs, and Microservices architecture.\n"
    "- Strong relational and distributed database expertise with PostgreSQL, SQL query tuning, "
    "Cassandra, and Redis, plus event-driven messaging with Kafka and RabbitMQ.\n"
    "- Cloud-native infrastructure experience across AWS, GCP, Docker, Kubernetes, Terraform, "
    "and CI/CD pipelines.\n"
    "- Production observability ownership: building Datadog dashboards, distributed tracing, "
    "service observability metrics, and latency alerting in Datadog.\n"
    "- Proven experience leading legacy system rewrites, high-volume matching engine "
    "modernization, and eliminating concurrency bottlenecks in legacy services.\n"
    "- Experience delivering secure banking integrations and third-party financial payment "
    "integrations with regional banking institutions.\n"
    "- Bonus (nice to have): GraphQL, DynamoDB, and Elixir.\n"
)

OBS_BULLET_TEXT = (
    "Implemented distributed observability dashboards, latency monitors, and service "
    "telemetry in Datadog across core backend microservices."
)
REWRITE_BULLET_TEXT = (
    "Rewrote the legacy matching engine service in Java to eliminate concurrency "
    "bottlenecks across high-volume order workflows."
)
BANK_BULLET_TEXT = (
    "Integrated payment settlement workflows with Santander R\u00edo and Davivienda "
    "banking gateways across regional markets."
)
INVERTED_METRIC_RAW = (
    "Increased server query response time by 15% by analyzing and improving queries "
    "against the database."
)
INVERTED_METRIC_FIXED = (
    "Reduced server query response time by 15% by analyzing and improving queries "
    "against the database."
)


def _relative_luminance(hex_rgb: str) -> float:
    def _lin(ch: int) -> float:
        c = ch / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r = _lin(int(hex_rgb[0:2], 16))
    g = _lin(int(hex_rgb[2:4], 16))
    b = _lin(int(hex_rgb[4:6], 16))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _build_synthetic_benchmark_pdf() -> bytes:
    """Build a 2-page 2-column ReportLab PDF reproducing all 12 forensic failure triggers.

    Uses 9pt Times-Roman (inter-word gap ~2.25pt < pdfplumber default x_tolerance=3),
    Page-1 narrow right sidebar with headless contact & wrapped LinkedIn URL with hyphen,
    vertical blank gaps between 10pt headers and 8.5pt date lines, 9 engineering roles +
    1 overlapping 2-month Scrum Instructor role, inline certifications under EDUCATION,
    wrapped multi-word skills & standalone labels, and spoken Languages at the end.
    """
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)

    def draw_lines(x: float, start_y: float, specs: list[tuple[str, float, str, float]]) -> float:
        y = start_y
        for font_name, size, text, step in specs:
            if text:
                c.setFont(font_name, size)
                c.drawString(x, y, text)
            y -= step
        return y

    # ---------------- PAGE 1: Main left column + Narrow right sidebar ----------------
    c.setFont("Times-Bold", 16)
    c.drawString(44, 750, "Alex Andr\u00e9s Rivera")

    p1_left: list[tuple[str, float, str, float]] = [
        (
            "Times-Roman",
            9.0,
            "Software Engineer with 13+ years of experience in computer science and software",
            12.0,
        ),
        (
            "Times-Roman",
            9.0,
            "development across different programming languages, architecting scalable and",
            12.0,
        ),
        (
            "Times-Roman",
            9.0,
            "reliable distributed backend platforms, payment gateways, and cloud systems.",
            18.0,
        ),
        ("Times-Bold", 11.5, "EXPERIENCE", 16.0),
        # Role 1: Current role with "Currently" + vertical gap (> 0.6 * line_h) before date
        (
            "Times-Bold",
            10.0,
            "Appgate, Colombia (Hybrid) \u2014 Senior Software Engineer",
            16.5,
        ),
        ("Times-Roman", 8.5, "May 2023 - Currently", 14.0),
        (
            "Times-Roman",
            9.0,
            "Technologies: Java 17 \u00b7 Spring 6 \u00b7 Springboot \u00b7 PostgreSQL "
            "\u00b7 Kafka \u00b7 Docker",
            13.0,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Migrated core zero-trust microservices from Java 8 to Java 17 and Spring 6.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Optimized PostgreSQL policy queries, cutting runtime from 27 min to <1s.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Development a Control Plane service to streamline policy evaluations.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 I did feedback to backend developers and supported the manager rol.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Designed event-driven Kafka consumers and REST APIs for cloud clusters.",
            18.0,
        ),
        # Role 2: TravelX (blockchain context for NTF -> NFT)
        ("Times-Bold", 10.0, "TravelX, Remote \u2014 Blockchain Software Engineer", 16.5),
        ("Times-Roman", 8.5, "JULY 2022 - April 2023", 14.0),
        (
            "Times-Roman",
            9.0,
            "Technologies: Kotlin \u00b7 NTF \u00b7 Algorand \u00b7 PostgreSQL \u00b7 Docker",
            13.0,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Built a back-office settlement portal for Algorand blockchain NTF tickets.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Engineered Kotlin and PostgreSQL backend APIs for airline partners.",
            18.0,
        ),
        # Role 3: Commure (gRP typo + inverted response time metric)
        ("Times-Bold", 10.0, "Commure, Remote \u2014 Senior Software Engineer", 16.5),
        ("Times-Roman", 8.5, "AUGUST 2020 - APRIL 2022", 14.0),
        (
            "Times-Roman",
            9.0,
            "Technologies: Rust \u00b7 Java \u00b7 gRP \u00b7 PostgreSQL \u00b7 Terraform "
            "\u00b7 CircleCI",
            13.0,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Migrated clinical data persistence from CockroachDB to PostgreSQL clusters.",
            12.5,
        ),
        ("Times-Roman", 9.0, f"\u2022 {INVERTED_METRIC_RAW}", 12.5),
        (
            "Times-Roman",
            9.0,
            "\u2022 Built Rust and Java gRP microservices for healthcare interoperability.",
            18.0,
        ),
        # Role 4: Merlin (Colombia/Hibryd + Datadog observability + matching-engine rewrite)
        ("Times-Bold", 10.0, "Merlin, Colombia/Hibryd \u2014 Senior Backend Engineer", 16.5),
        ("Times-Roman", 8.5, "MAY 2019 - AUGUST 2020", 14.0),
        (
            "Times-Roman",
            9.0,
            "Technologies: Java \u00b7 Go \u00b7 Python \u00b7 GCLoud \u00b7 RabitMQ "
            "\u00b7 Datadog",
            13.0,
        ),
        ("Times-Roman", 9.0, f"\u2022 {OBS_BULLET_TEXT}", 12.5),
        ("Times-Roman", 9.0, f"\u2022 {REWRITE_BULLET_TEXT}", 12.5),
    ]
    draw_lines(44, 726, p1_left)

    # Page 1 narrow right sidebar (x=432..575): headless contact + SKILLS + spoken Languages
    p1_sidebar: list[tuple[str, float, str, float]] = [
        ("Times-Roman", 9.0, "\u2022 alex.rivera@example.com", 13.0),
        ("Times-Roman", 9.0, "\u2022 (+57) 315 555 0182", 13.0),
        ("Times-Roman", 9.0, "\u2022 Quind\u00edo, Colombia", 13.0),
        ("Times-Roman", 9.0, "\u2022 linkedin.com/in/alex-andres-", 12.0),
        ("Times-Roman", 9.0, "dev", 13.0),
        ("Times-Roman", 9.0, "\u2022 github.com/alexandresdev", 18.0),
        ("Times-Bold", 11.0, "SKILLS", 15.0),
        ("Times-Bold", 9.5, "Programming Languages:", 12.5),
        ("Times-Roman", 9.0, "Rust, Go, Java", 12.0),
        ("Times-Roman", 9.0, "Python, SQL", 16.0),
        ("Times-Bold", 9.5, "Backend & Cloud:", 12.5),
        ("Times-Roman", 9.0, "Springboot, Spring Boot,", 12.0),
        ("Times-Roman", 9.0, "Microservices, REST APIs,", 12.0),
        ("Times-Roman", 9.0, "Servicios web de RESTful,", 12.0),
        ("Times-Roman", 9.0, "Relational", 12.0),
        ("Times-Roman", 9.0, "Database, Google Cloud", 12.0),
        ("Times-Roman", 9.0, "Platform, AWS,", 12.0),
        ("Times-Roman", 9.0, "Docker, Kubernetes", 16.0),
        ("Times-Bold", 9.5, "Data & Messaging:", 12.5),
        ("Times-Roman", 9.0, "PostgreSQL, RabitMQ,", 12.0),
        ("Times-Roman", 9.0, "Kasandra, Kafka", 16.0),
        ("Times-Roman", 9.0, "Languages: English, Spanish", 12.0),
    ]
    draw_lines(432, 750, p1_sidebar)
    c.showPage()

    # ---------------- PAGE 2: Remaining engineering roles + SEONTI training ----------------
    p2_lines: list[tuple[str, float, str, float]] = [
        # Role 5: Almundo (Colombia > Almundo length + bank integration + positive bookings metric)
        ("Times-Bold", 10.0, "Almundo, Colombia \u2014 Senior Backend Developer", 16.5),
        ("Times-Roman", 8.5, "JULY 2018 - MAY 2019", 14.0),
        (
            "Times-Roman",
            9.0,
            "Technologies: Java \u00b7 Spring Boot \u00b7 Kasandra \u00b7 RabitMQ "
            "\u00b7 Servicios web de RESTful",
            13.0,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Launched a promocodes service that increased annual gross bookings by 15%.",
            12.5,
        ),
        ("Times-Roman", 9.0, f"\u2022 {BANK_BULLET_TEXT}", 18.0),
        # Overlapping 2-month Scrum Instructor training engagement inside Almundo's dates
        ("Times-Bold", 10.0, "SEONTI, Colombia \u2014 Scrum Instructor", 16.5),
        ("Times-Roman", 8.5, "SEPTEMBER 2018 - OCTOBER 2018", 14.0),
        (
            "Times-Roman",
            9.0,
            "\u2022 Delivered practical Scrum Developer training courses to 50+ students.",
            18.0,
        ),
        # Role 6: PayU (Colombia > PayU length)
        ("Times-Bold", 10.0, "PayU, Colombia \u2014 Software Engineer", 16.5),
        ("Times-Roman", 8.5, "MARCH 2015 - JULY 2018", 14.0),
        (
            "Times-Roman",
            9.0,
            "Technologies: Java \u00b7 Spring \u00b7 PostgreSQL \u00b7 AWS \u00b7 Docker",
            13.0,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Migrated monolithic payment core to distributed Java microservices on AWS.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Processed regional card transactions with 99.95% service availability.",
            18.0,
        ),
        # Role 7: Global Hitss (Client: CLARO) + Web Logic + Servicios web de RESTful
        (
            "Times-Bold",
            10.0,
            "Global Hitss (Client: CLARO), Colombia \u2014 Senior Software Java Developer",
            16.5,
        ),
        ("Times-Roman", 8.5, "NOVEMBER 2013 - FEBRUARY 2015", 14.0),
        (
            "Times-Roman",
            9.0,
            "Technologies: Java \u00b7 Oracle \u00b7 Web Logic \u00b7 Servicios web de RESTful",
            13.0,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Built telecom blacklist platform processing 300k IMEI records daily.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Deployed enterprise integrations on Oracle Web Logic application servers.",
            18.0,
        ),
        # Role 8: Stefanini
        ("Times-Bold", 10.0, "Stefanini, Colombia \u2014 Java Software Developer", 16.5),
        ("Times-Roman", 8.5, "APRIL 2013 - NOVEMBER 2013", 14.0),
        ("Times-Roman", 9.0, "Technologies: Java \u00b7 SQL \u00b7 Oracle \u00b7 Web Logic", 13.0),
        (
            "Times-Roman",
            9.0,
            "\u2022 Developed mobile financial modules and relational database procedures.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Automated regression test suites for core banking wallet services in Java.",
            18.0,
        ),
        # Role 9: Heinsohn Software
        ("Times-Bold", 10.0, "Heinsohn Software, Colombia \u2014 Software Developer", 16.5),
        ("Times-Roman", 8.5, "JANUARY 2011 - MARCH 2013", 14.0),
        ("Times-Roman", 9.0, "Technologies: Java \u00b7 PostgreSQL \u00b7 Maven \u00b7 Git", 13.0),
        (
            "Times-Roman",
            9.0,
            "\u2022 Built enterprise billing and pension modules in Java and PostgreSQL.",
            12.5,
        ),
        (
            "Times-Roman",
            9.0,
            "\u2022 Maintained continuous build pipelines and unit test coverage across releases.",
            20.0,
        ),
        # EDUCATION + inline 11pt bold Issuer — Certification sub-blocks
        ("Times-Bold", 11.5, "EDUCATION", 16.0),
        (
            "Times-Roman",
            9.5,
            "University of Quind\u00edo \u2014 Bachelor of Engineering (B.E.) in Computer Science",
            13.0,
        ),
        ("Times-Roman", 8.5, "July 2005 - December 2010", 18.0),
        ("Times-Bold", 11.0, "Oracle \u2014 Certification", 13.5),
        ("Times-Roman", 8.5, "December 2011", 13.0),
        ("Times-Roman", 9.5, "Oracle Certified Professional, Java SE 6 Programmer", 18.0),
        ("Times-Bold", 11.0, "Scrum Agile Institute \u2014 Certification", 13.5),
        ("Times-Roman", 8.5, "February 2018", 13.0),
        ("Times-Roman", 9.5, "Scrum Master Instructor", 14.0),
    ]
    draw_lines(44, 745, p2_lines)
    c.save()
    return buf.getvalue()


class _MockExecutiveCompleter:
    """Deterministic local mock Completer exercising Stage 4 AI bullet & summary synthesis."""

    name = "benchmark-mock"
    is_local = True

    def complete(
        self, prompt: str, timeout_s: float | None = None, *, schema: dict[str, Any] | None = None
    ) -> str:
        title = (schema or {}).get("title")
        if title == "summary_synthesis":
            return json.dumps(
                {
                    "summary": (
                        "Software Engineer with 13+ years of experience in computer science and "
                        "software development across different programming languages. "
                        "Developed scalable and reliable distributed backend platforms, payment "
                        "gateways, and cloud systems with Spring Boot and Kubernetes. "
                        "Implemented Datadog dashboards and latency monitors for service "
                        "observability and developed REST APIs for payment services."
                    )
                }
            )
        if title == "rewrite_edits":
            return json.dumps({"edits": []})
        return json.dumps({"groups": []})


def test_benchmark_all_14_quality_dimensions_end_to_end() -> None:
    # --- Dimension 1a: Null-byte ligature recovery in clean_text ---
    corrupt_ligature_sample = (
        "Built a back-o\x00ce settlement tool across di\x00erent programming languages "
        "with e\x00cient work\x00ows."
    )
    cleaned_lig = clean_text(corrupt_ligature_sample)
    assert "back-office" in cleaned_lig
    assert "different" in cleaned_lig
    assert "efficient" in cleaned_lig
    assert "workflows" in cleaned_lig

    # --- Parse the 2-column tight-9pt ReportLab benchmark PDF ---
    pdf_bytes = _build_synthetic_benchmark_pdf()
    doc = parse_resume(pdf_bytes, "benchmark_resume.pdf", None)
    model = build_resume_model(doc)
    trust = assess_trust(doc, model)
    job = analyze_job(BENCHMARK_JD, "Senior / Lead Backend Java Engineer")

    # --- Dimension 1b: PDF Multi-Column Word Integrity & Coverage ---
    assert doc.layout is not None and doc.layout.column_count == 2
    assert "May2023" not in doc.text and "May 2023 - Currently" in doc.text
    assert "SeniorSoftwareEngineer" not in doc.text
    assert trust.ok, trust.blockers
    assert model.model_version == 3
    assert model.coverage >= 0.92, f"Expected coverage >= 0.92, got {model.coverage}"
    assert model.unassigned == []

    # --- Dimension 5: Contact Block Hoisting & Wrapped URL Hyphen Integrity ---
    assert doc.sections[0].kind == "contact"
    contact_sec_text = doc.text[doc.sections[0].start : doc.sections[0].end]
    assert "alex.rivera@example.com" in contact_sec_text
    assert "linkedin.com/in/alex-andres-dev" in contact_sec_text
    assert "alex-andresdev" not in doc.text
    assert doc.contact.linkedin_url == "linkedin.com/in/alex-andres-dev"

    # --- Dimension 2, 3, 4: Current Role, Header Attachment & Country vs Company ---
    expected_companies = [
        "Appgate",
        "TravelX",
        "Commure",
        "Merlin",
        "Almundo",
        "PayU",
        "Global Hitss (Client: CLARO)",
        "Stefanini",
        "Heinsohn Software",
    ]
    actual_companies = [
        squash(model.spans[e.company].text) if e.company else "" for e in model.experience
    ]
    assert actual_companies == expected_companies

    # Dimension 2: Appgate is Entry #1 with all 5 bullets + 1 tech_stack + "Currently" date
    appgate = model.experience[0]
    assert len(appgate.bullets) == 5
    assert len(appgate.tech_stack) == 1
    assert appgate.dates and "Currently" in model.spans[appgate.dates].text
    appgate_bullets_blob = " ".join(squash(model.spans[b].text) for b in appgate.bullets)
    assert "27 min to <1s" in appgate_bullets_blob
    assert "Java 17" in appgate_bullets_blob

    # Dimension 3: Zero company names glued into any prior entry's bullets
    for idx, entry in enumerate(model.experience):
        b_blob = " ".join(squash(model.spans[b].text) for b in entry.bullets)
        for jdx, comp in enumerate(actual_companies):
            if idx != jdx:
                assert comp not in b_blob, f"Company '{comp}' leaked into {entry.id} bullets"

    # Dimension 4: Country / Hibryd parsed as entry_location, NEVER entry_company
    locs_by_company = {
        squash(model.spans[e.company].text): squash(model.spans[e.location].text)
        for e in model.experience
        if e.company and e.location
    }
    assert locs_by_company["Appgate"] == "Colombia (Hybrid)"
    assert locs_by_company["Merlin"] == "Colombia/Hibryd"
    assert locs_by_company["Almundo"] == "Colombia"
    assert locs_by_company["PayU"] == "Colombia"
    assert locs_by_company["Global Hitss (Client: CLARO)"] == "Colombia"

    # --- Dimension 6: Certifications & Overlapping Short-Term Training Reclassified ---
    assert "training_reclassified" in {w.code for w in trust.warnings}
    edu_blob = " ".join(squash(model.spans[s].text) for s in model.education)
    cert_blob = " ".join(squash(model.spans[s].text) for s in model.certifications)
    assert "University of Quind\u00edo" in edu_blob
    assert "Oracle" not in edu_blob and "Scrum Master" not in edu_blob
    assert "Oracle Certified Professional" in cert_blob
    assert "Scrum Master Instructor" in cert_blob
    assert "SEONTI" in cert_blob and "Scrum Instructor" in cert_blob

    # --- Add confirmed UserFacts (Terraform, Redis) to verify Dimension 8 spoken isolation ---
    fp_appgate = entry_fingerprint(model, appgate.id)
    assert fp_appgate is not None
    user_facts = [
        UserFact(
            id="uf_tf",
            canonical="terraform",
            target="skills",
            entry_ids=[appgate.id],
            entry_fps=[fp_appgate],
            statement=None,
            attested=True,
            created_at="2026-01-01T00:00:00Z",
            display="Terraform",
        ),
        UserFact(
            id="uf_redis",
            canonical="redis",
            target="skills",
            entry_ids=[appgate.id],
            entry_fps=[fp_appgate],
            statement=None,
            attested=True,
            created_at="2026-01-01T00:00:00Z",
            display="Redis",
        ),
    ]

    # --- Run Deterministic Tailoring Engine ---
    res = generate_draft(
        doc,
        model,
        job,
        options=RewriteOptions(fit_length=True, surface_implied=True),
        user_facts=user_facts,
    )
    assert res.ok and res.draft is not None, res.refusal_detail
    draft = res.draft

    # --- Dimension 12: Inverted Metric Surfaced as Explicit Pending Change ---
    metric_changes = [ch for ch in draft.changes if ch.id.startswith("c_metric_")]
    assert len(metric_changes) == 1
    assert metric_changes[0].decision == "pending"
    assert metric_changes[0].reason == REASON_INVERTED_METRIC
    assert metric_changes[0].before == INVERTED_METRIC_RAW
    assert metric_changes[0].after == INVERTED_METRIC_FIXED
    # Positive Almundo bookings metric ("increased annual gross bookings by 15%") is untouched.
    assert not any("gross bookings" in (ch.before or "") for ch in metric_changes)

    # --- Dimension 11: Tech Typos, Spanish & Broken Lead-Verb Grammar Repaired as Changes ---
    rephrase_changes = [ch for ch in draft.changes if ch.op == "rephrase"]
    assert all(ch.decision == "pending" for ch in rephrase_changes)
    after_texts = "\n".join(ch.after or "" for ch in rephrase_changes)
    for repaired in (
        "NFT",
        "gRPC",
        "RabbitMQ",
        "Cassandra",
        "Spring Boot",
        "WebLogic",
        "Colombia/Hybrid",
        "RESTful Web Services",
        "Developed a Control Plane service",
        "Provided feedback to backend developers and supported the manager role.",
    ):
        assert repaired in after_texts, f"Expected deterministic repair '{repaired}' in changes"

    # --- Dimension 10: JD-Relevant Bullet Retention (Datadog, Matching Rewrite, Banks) ---
    scorer = JobRelevanceScorer.from_job(job)
    for key_bullet in (OBS_BULLET_TEXT, REWRITE_BULLET_TEXT, BANK_BULLET_TEXT):
        assert bullet_relevance(key_bullet, scorer) > 0.0
    dropped_befores = {ch.before for ch in draft.changes if ch.op == "drop"}
    assert OBS_BULLET_TEXT not in dropped_befores
    assert REWRITE_BULLET_TEXT not in dropped_befores
    assert BANK_BULLET_TEXT not in dropped_befores

    # --- Review & Accept All Changes (Simulating User Approval in Review UI) ---
    accepted = apply_patch(
        draft,
        RewritePatch(accept_all=True),
        model,
        job,
        allow_likely=False,
        user_facts=user_facts,
    )

    # --- Dimension 14: Fail-Closed Factual Fidelity ---
    enforced = enforce_draft(accepted, model, job, complete=True, user_facts=user_facts)
    assert not enforced.failed, enforced.violations
    live_violations = [
        v
        for v in enforced.violations
        if v.item_id is None
        or any(i.id == v.item_id and i.decision != "rejected" for i in enforced.items)
    ]
    assert live_violations == []
    final_txt = render_text(enforced, model, job, accepted_only=True, user_facts=user_facts)
    # Unverified JD bonus skills ("GraphQL", "DynamoDB", "Elixir") must NEVER be hallucinated.
    for unverified in ("graphql", "dynamodb", "elixir"):
        assert unverified not in final_txt.lower()
    assert OBS_BULLET_TEXT in final_txt
    assert REWRITE_BULLET_TEXT in final_txt
    assert BANK_BULLET_TEXT in final_txt
    assert INVERTED_METRIC_FIXED in final_txt

    # --- Inspect Layout Blocks for Dimensions 2, 5, 6, 8, 9 ---
    blocks = build_layout(enforced, model)
    assert blocks[0].kind == "name" and "Alex Andr\u00e9s Rivera" in blocks[0].text
    contact_idx = next(i for i, b in enumerate(blocks) if b.kind == "contact")
    first_heading_idx = next(i for i, b in enumerate(blocks) if b.kind == "heading")
    assert contact_idx < first_heading_idx
    assert "linkedin.com/in/alex-andres-dev" in blocks[contact_idx].text

    headings_order = [b.text for b in blocks if b.kind == "heading"]
    assert headings_order == [
        "Professional Summary",
        "Technical Skills",
        "Professional Experience",
        "Education",
        "Certifications, Training & Awards",
    ]

    # Dimension 2: Appgate entry_header sits #1 under Professional Experience
    entry_headers = [b for b in blocks if b.kind == "entry_header"]
    assert len(entry_headers) == 9
    assert (
        sum(
            b.kind == "bullet"
            for b in blocks[blocks.index(entry_headers[0]) : blocks.index(entry_headers[1])]
        )
        == 5
    )
    assert entry_headers[0] == Block(
        "entry_header",
        "Senior Software Engineer",
        "Appgate",
        "Colombia (Hybrid) | May 2023 \u2013 Present",
    )

    # Dimension 8: Categorized Technical Skills, pure Languages, unwrapped skills, 0 duplicates
    sg_blocks = [b for b in blocks if b.kind == "skill_group"]
    assert len(sg_blocks) >= 4
    lang_group = next(b for b in sg_blocks if b.text == "Languages")
    assert lang_group.secondary == "English, Spanish"
    all_skills_flat = [
        s.strip()
        for b in sg_blocks
        if b.text != "Languages"
        for s in b.secondary.split(",")
        if s.strip()
    ]
    assert "Relational Database" in all_skills_flat
    assert "Google Cloud Platform" in all_skills_flat
    assert all_skills_flat.count("Spring Boot") == 1
    assert "Springboot" not in all_skills_flat

    # Dimension 9: Every tech_stack block renders AFTER its entry's bullets, never as a bullet
    for idx, b in enumerate(blocks):
        if b.kind == "tech_stack":
            assert b.text == "Tech Stack"
            assert idx > 0 and blocks[idx - 1].kind == "bullet"
        if b.kind == "bullet":
            assert not b.text.startswith(("Technologies:", "Tech Stack:"))

    # --- Dimension 13: Executive ATS OpenXML & Built-In Formatting/Searchability Checks ---
    density = density_of(enforced)
    docx_bytes = export_draft(enforced, model, "docx", "benchmark-ats", density=density).data
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        all_xml = "".join(zf.read(n).decode() for n in zf.namelist() if n.endswith(".xml"))

    for forbidden in (
        "<w:tbl>",
        "w:txbxContent",
        "w:drawing",
        "w:pict",
        "w:vanish",
        "w:headerReference",
        "w:footerReference",
        "w:themeColor",
    ):
        assert forbidden not in all_xml

    d_obj = docx.Document(io.BytesIO(docx_bytes))
    for xml_part in (all_xml,):
        colors = {c.upper() for c in re.findall(r'w:color w:val="([0-9A-Fa-f]{6}|auto)"', xml_part)}
        assert colors <= ALLOWED_DOCX_COLORS
        for c_hex in colors - {"AUTO"}:
            assert _relative_luminance(c_hex) < 0.65
        assert "themeColor" not in xml_part

    # Verify bold skill labels, italic Tech Stack lines, bordered Heading 1s, right-tab headers
    h1_paras = [p for p in d_obj.paragraphs if p.style and p.style.name == "Heading 1"]
    assert len(h1_paras) == 5
    assert all("w:pBdr" in p._p.xml and p.paragraph_format.keep_with_next for p in h1_paras)

    tab_paras = [p for p in d_obj.paragraphs if "w:tab/" in p._p.xml]
    assert len(tab_paras) == 9
    assert all(p.style and p.style.name == "Normal" for p in tab_paras)

    ts_paras = [p for p in d_obj.paragraphs if p.text.startswith("Tech Stack:")]
    assert len(ts_paras) == 9
    assert all(p.style and p.style.name == "Normal" and p.runs[0].italic is True for p in ts_paras)

    sg_paras = [p for p in d_obj.paragraphs if p.text.startswith("Programming Languages:")]
    assert len(sg_paras) == 1 and sg_paras[0].runs[0].bold is True

    reparsed_docx = parse_resume(docx_bytes, "benchmark-ats.docx", None)
    docx_checks = {r.id: r for r in run_checks(reparsed_docx, job)}
    for cid, chk in docx_checks.items():
        if cid.startswith("formatting.") and cid != "formatting.page_count":
            assert chk.status == "pass", (cid, chk.message)
        if cid.startswith(("searchability.contact_", "searchability.section_headings")):
            assert chk.status == "pass", (cid, chk.message)

    if pdf_available():
        # PDF export handles Quindío, Santander Río, Andrés, and —/– dashes cleanly.
        pdf_out = export_draft(enforced, model, "pdf", "benchmark-ats", density=density).data
        assert pdf_out.startswith(b"%PDF")
        reparsed_pdf = parse_resume(pdf_out, "benchmark-ats.pdf", None)
        assert "Quind\u00edo" in reparsed_pdf.text
        assert "Santander R\u00edo" in reparsed_pdf.text
        pdf_checks = {r.id: r for r in run_checks(reparsed_pdf, job)}
        for cid, chk in pdf_checks.items():
            if cid.startswith(
                ("formatting.", "searchability.contact_", "searchability.section_headings")
            ):
                assert chk.status == "pass", (cid, chk.message)
        assert reparsed_pdf.page_count is not None and reparsed_pdf.page_count <= 2

    # --- Dimension 7 (AI Executive Summary Synthesis + 3-Hop DOCX Round-Trip Stability) ---
    llm_out = apply_llm_edits(
        res,
        doc,
        model,
        job,
        _MockExecutiveCompleter(),
        user_facts=user_facts,
        compose_summary=True,
    )
    assert llm_out.warnings == []
    assert llm_out.accepted == 1, llm_out.codes
    assert llm_out.result.draft is not None
    llm_acc = apply_patch(
        llm_out.result.draft,
        RewritePatch(accept_all=True),
        model,
        job,
        allow_likely=False,
        user_facts=user_facts,
    )
    llm_sum_items = [
        i.text
        for i in llm_acc.items
        if i.section == "summary" and i.role == "summary" and i.op != "drop"
    ]
    assert len(llm_sum_items) == 1
    word_cnt = len(llm_sum_items[0].split())
    assert 45 <= word_cnt <= 85
    assert "experienced with" not in llm_sum_items[0].lower()

    # 3-hop deterministic round-trip stability on the exported benchmark DOCX
    hop_doc = reparsed_docx
    hop_summary_counts: list[int] = []
    for hop in (2, 3):
        hop_model = build_resume_model(hop_doc)
        assert hop_model.unassigned == []
        assert len(hop_model.experience) == 9
        assert [SECTION_RANK[s.kind] for s in hop_doc.sections] == sorted(
            SECTION_RANK[s.kind] for s in hop_doc.sections
        )
        hop_res = generate_draft(hop_doc, hop_model, job)
        assert hop_res.ok and hop_res.draft is not None
        hop_acc = apply_patch(
            hop_res.draft, RewritePatch(accept_all=True), hop_model, job, allow_likely=False
        )
        hop_sums = [
            i.text
            for i in hop_acc.items
            if i.section == "summary" and i.role == "summary" and i.op != "drop"
        ]
        assert not any(t.lower().startswith("experienced with ") for t in hop_sums)
        hop_summary_counts.append(len(hop_sums))
        hop_groups = [g for g in skill_groups(hop_acc.items) if g.is_spoken]
        assert len(hop_groups) == 1
        assert [hop_acc.items[i].text for i in hop_groups[0].skill_indices] == [
            "English",
            "Spanish",
        ]
        hop_bytes = export_draft(
            hop_acc, hop_model, "docx", f"bench-hop-{hop}", density=density_of(hop_acc)
        ).data
        hop_doc = parse_resume(hop_bytes, f"bench-hop-{hop}.docx", None)

    assert hop_summary_counts[0] == hop_summary_counts[1]


@pytest.mark.skipif(not LOCAL_BENCH_PDF.exists(), reason="local benchmark PDF not present")
def test_optional_local_benchmark_pdf_smoke() -> None:
    """Optional local-only smoke check; never logs, prints, or exposes personal text."""
    raw_pdf = LOCAL_BENCH_PDF.read_bytes()
    doc = parse_resume(raw_pdf, "local_bench.pdf", None)
    model = build_resume_model(doc)
    job = analyze_job(BENCHMARK_JD, "Senior / Lead Backend Java Engineer")

    assert model.model_version == 3
    assert model.coverage >= 0.90
    assert model.unassigned == []
    assert len(model.experience) >= 8

    res = generate_draft(doc, model, job)
    assert res.ok and res.draft is not None
    accepted = apply_patch(res.draft, RewritePatch(accept_all=True), model, job, allow_likely=False)
    verified = enforce_draft(accepted, model, job, complete=True)
    assert not verified.failed

    docx_bytes = export_draft(
        verified, model, "docx", "local-bench-smoke", density=density_of(verified)
    ).data
    reparsed = parse_resume(docx_bytes, "local-bench-smoke.docx", None)
    checks = {r.id: r.status for r in run_checks(reparsed, job)}
    for cid, status in checks.items():
        if cid.startswith("formatting.") and cid != "formatting.page_count":
            assert status == "pass"
