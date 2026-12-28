"""Phase 1 & 2.3.2 rewrite structure tests: dates, headers, tech_stack, skills, certs, v2->v3."""

from app.checks.dates import date_ranges
from app.nlp import analyze_job
from app.parsing import parse_resume
from app.rewrite import config
from app.rewrite.check_structure import check_structure
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.fact_revalidate import revalidate_facts
from app.rewrite.facts import extract_facts
from app.rewrite.normalize import MONTH_WORDS, squash
from app.rewrite.structure import build_resume_model
from app.rewrite.trust import assess_trust
from app.rewrite.types import RewriteOptions
from app.rewrite_api_schemas import RewriteOptionsIn
from app.schemas import DraftItem, ExperienceEntry, ResumeDraft, UserFact


def _model_of(text: str):
    doc = parse_resume(None, None, text)
    return doc, build_resume_model(doc)


def test_v3_schema_and_config_defaults() -> None:
    assert config.MODEL_VERSION == 3
    assert config.SURFACE_MAX == 4
    assert RewriteOptions().polish_user_facts is True
    assert RewriteOptionsIn().polish_user_facts is True
    # Legacy v2 ExperienceEntry JSON without tech_stack deserializes cleanly.
    legacy = ExperienceEntry.model_validate({"id": "e1", "title": "s1", "bullets": ["s2"]})
    assert legacy.tech_stack == []


def test_currently_ongoing_to_date_parsed_as_present_entry() -> None:
    for phrase in ("May 2023 - Currently", "Jan 2024 - Ongoing", "Mar 2022 - To date"):
        assert len(date_ranges(phrase)) == 1
        assert "present" in extract_facts(phrase).dates
    assert {"currently", "ongoing"} <= MONTH_WORDS

    resume = (
        "Alex Sample\n"
        "alex@example.com | (555) 010-2030\n\n"
        "EXPERIENCE\n"
        "Appgate, Colombia (Hybrid) — Senior Software Engineer\n"
        "May 2023 - Currently\n"
        "- Migrated core microservices from Java 8 to Java 17 and Spring 6.\n"
        "- Reduced batch PostgreSQL reporting latency from 27 minutes to under 1 second.\n\n"
        "Acme Corp, Remote — Backend Engineer\n"
        "Jan 2021 - Ongoing\n"
        "- Built event-driven Kafka consumers and REST APIs for billing services.\n\n"
        "Beta Inc, Remote — Software Engineer\n"
        "Mar 2019 - To date\n"
        "- Maintained Docker and Kubernetes deployment pipelines on AWS.\n\n"
        "EDUCATION\n"
        "State University — B.S. Computer Science\n"
        "2014 - 2018\n"
    )
    _, model = _model_of(resume)
    assert model.model_version == 3
    assert len(model.experience) == 3
    assert model.unassigned == []
    assert [model.spans[e.company].text for e in model.experience if e.company] == [
        "Appgate",
        "Acme Corp",
        "Beta Inc",
    ]
    assert [model.spans[e.dates].text for e in model.experience if e.dates] == [
        "May 2023 - Currently",
        "Jan 2021 - Ongoing",
        "Mar 2019 - To date",
    ]


def test_company_header_claimed_across_single_pdf_blank_gap() -> None:
    resume = (
        "Alex Sample\n"
        "alex@example.com | (555) 010-2030\n\n"
        "EXPERIENCE\n\n"
        "Mercadolibre, Remote — Senior Software Engineer\n\n"
        "May 2023 - PRESENT\n\n"
        "- Built a Control Plane service in Go for policy evaluation.\n"
        "- Implemented security backend services across cloud clusters.\n\n"
        "TravelX, Remote — Blockchain Software Engineer\n\n"
        "JULY 2022 - April 2023\n\n"
        "- Developed a back-office tool in React for Algorand transactions.\n"
        "- Built Kotlin backend services improving developer productivity.\n\n"
        "EDUCATION\n"
        "State University — B.S. Computer Science (2014 - 2018)\n"
    )
    _, model = _model_of(resume)
    assert len(model.experience) == 2
    assert model.unassigned == []
    e1, e2 = model.experience
    assert e1.company and model.spans[e1.company].text == "Mercadolibre"
    assert e1.title and model.spans[e1.title].text == "Senior Software Engineer"
    assert e2.company and model.spans[e2.company].text == "TravelX"
    assert e2.title and model.spans[e2.title].text == "Blockchain Software Engineer"
    # Prior entry's bullets must never absorb the next entry's company header.
    e1_bullets = " ".join(model.spans[b].text for b in e1.bullets)
    assert "TravelX" not in e1_bullets


def test_country_and_hybrid_typo_parsed_as_location_not_company() -> None:
    resume = (
        "Alex Sample\n"
        "alex@example.com | (555) 010-2030\n\n"
        "EXPERIENCE\n"
        "Merlin, Colombia/Hibryd — Senior Backend Engineer\n"
        "MAY 2019 - AUGUST 2020\n"
        "- Built backend services with Java, Go, and Python on GCP.\n\n"
        "Almundo, Colombia — Senior Backend Developer\n"
        "JULY 2018 - MAY 2019\n"
        "- Integrated platform with regional payment banks.\n\n"
        "PayU, Colombia — Software Engineer\n"
        "MARCH 2015 - JULY 2018\n"
        "- Migrated monolith to microservices on AWS.\n\n"
        "Global Hitss (Client: CLARO), Colombia — Senior Software Java Developer\n"
        "NOVEMBER 2013 - FEBRUARY 2015\n"
        "- Built Java telecom blacklist platform blocking 300k devices.\n\n"
        "Acme Corp | Bogota, Colombia (Hybrid) | Senior Engineer | Jan 2012 - Oct 2013\n"
        "- Engineered enterprise Java web applications and Oracle integrations.\n\n"
        "EDUCATION\n"
        "State University — B.S. Computer Science (2008 - 2012)\n"
    )
    _, model = _model_of(resume)
    assert len(model.experience) == 5
    got = [
        (
            model.spans[e.company].text if e.company else None,
            model.spans[e.location].text if e.location else None,
            model.spans[e.title].text if e.title else None,
        )
        for e in model.experience
    ]
    assert got == [
        ("Merlin", "Colombia/Hibryd", "Senior Backend Engineer"),
        ("Almundo", "Colombia", "Senior Backend Developer"),
        ("PayU", "Colombia", "Software Engineer"),
        ("Global Hitss (Client: CLARO)", "Colombia", "Senior Software Java Developer"),
        ("Acme Corp", "Bogota, Colombia (Hybrid)", "Senior Engineer"),
    ]


def test_technologies_line_extracted_as_entry_tech_stack_not_bullet() -> None:
    resume = (
        "Alex Sample\n"
        "alex@example.com | (555) 010-2030\n\n"
        "EXPERIENCE\n"
        "Commure, Remote — Senior Engineer\n"
        "AUGUST 2020 - APRIL 2022\n"
        "Technologies: CircleCI · Terraform · Rust · Java · PostgreSQL · Microsoft\n"
        "Azure · Git\n\n"
        "- Migrated database from CockroachDB to PostgreSQL.\n"
        "- Maintained Rust backend services for healthcare platform.\n\n"
        "Stefanini, Colombia — Java Software Developer\n"
        "APRIL 2013 - NOVEMBER 2013\n"
        "Technologies: Java · SQL · Oracle ·\n"
        "WebLogic\n\n"
        "- Developed mobile financial services platform in Java.\n\n"
        "Roundtrip Corp, Remote — Backend Engineer\n"
        "JAN 2011 - MAR 2013\n"
        "Delivered enterprise billing APIs in Java and SQL.\n"
        "Tech Stack: Java, Spring Boot, PostgreSQL\n\n"
        "EDUCATION\n"
        "State University — B.S. Computer Science (2006 - 2010)\n"
    )
    _, model = _model_of(resume)
    assert len(model.experience) == 3
    e1, e2, e3 = model.experience

    assert len(e1.tech_stack) == 1
    assert "Microsoft Azure" in squash(model.spans[e1.tech_stack[0]].text)
    assert len(e1.bullets) == 2
    assert all("Technologies:" not in model.spans[b].text for b in e1.bullets)

    assert len(e2.tech_stack) == 1
    assert "WebLogic" in squash(model.spans[e2.tech_stack[0]].text)
    assert len(e2.bullets) == 1

    # Unmarked prose paragraph before Tech Stack: must flush cleanly without fusing.
    assert len(e3.bullets) == 1
    assert "Tech Stack" not in model.spans[e3.bullets[0]].text
    assert len(e3.tech_stack) == 1
    assert model.spans[e3.tech_stack[0]].text == "Tech Stack: Java, Spring Boot, PostgreSQL"

    # check_structure protects entry_tech_stack from being dropped or moved across entries.
    ts_sid = e1.tech_stack[0]
    bad_drop = ResumeDraft(
        model_sha256=model.source_sha256,
        items=[
            DraftItem(
                id="d1",
                section="experience",
                entry_id=e1.id,
                role="entry_tech_stack",
                text="",
                sources=[ts_sid],
                op="drop",
            )
        ],
        dropped=[ts_sid],
    )
    codes = {v.code for v in check_structure(bad_drop, model)}
    assert "forbidden_drop" in codes


def test_inline_certifications_and_overlapping_short_training_grouped_into_certs() -> None:
    resume = (
        "Alex Sample\n"
        "alex@example.com | (555) 010-2030\n\n"
        "SUMMARY\n"
        "Backend software engineer with twelve years of experience in Java and "
        "distributed systems.\n\n"
        "EXPERIENCE\n"
        "Almundo, Colombia — Senior Backend Developer\n"
        "JULY 2018 - MAY 2019\n"
        "- Designed and launched a Promocodes solution increasing bookings by 15 percent.\n"
        "- Integrated payment gateways with Santander Rio and Davivienda banks.\n\n"
        "SEONTI, Colombia — Scrum Instructor\n"
        "SEPTEMBER 2018 - OCTOBER 2018\n"
        "- Designed, developed and delivered the scrum course to enterprise organizations.\n"
        "- Delivered a 5-days Scrum Developer training course to 50+ students.\n\n"
        "Standalone Academy, Colombia — Scrum Instructor\n"
        "JANUARY 2017 - JUNE 2017\n"
        "- Delivered agile training courses and workshops to engineering students.\n\n"
        "EDUCATION\n"
        "University of Quindío — Bachelor of Engineering (B.E.)\n"
        "July 2005 - April 2013\n"
        "Computer Science.\n\n"
        "Oracle — Certification\n"
        "December 2011\n\n"
        "Oracle Certified Professional, Java SE 6 Programmer\n\n"
        "Scrum Agile Institute — Certification\n"
        "February 2018\n\n"
        "Scrum Master Instructor\n\n"
        "SKILLS\n"
        "Java, Spring Boot, PostgreSQL, Docker, Kubernetes, AWS\n"
    )
    doc, model = _model_of(resume)
    trust = assess_trust(doc, model)

    # SEONTI (2 months, inside Almundo) moves to certifications;
    # Standalone Academy (6 months, non-overlapping) stays in experience.
    companies = [model.spans[e.company].text for e in model.experience if e.company]
    assert companies == ["Almundo", "Standalone Academy"]
    assert "training_reclassified" in {w.code for w in trust.warnings}

    # Education retains only the university degree; inline certs moved to certifications.
    edu_texts = [model.spans[s].text for s in model.education]
    assert any("University of Quindío" in t for t in edu_texts)
    assert not any("Oracle" in t or "Scrum Master" in t for t in edu_texts)

    cert_texts = [squash(model.spans[s].text) for s in model.certifications]
    assert any("Oracle Certified Professional" in t for t in cert_texts)
    assert any("Scrum Master Instructor" in t for t in cert_texts)
    assert any("SEONTI" in t for t in cert_texts)
    for sid in model.certifications:
        assert model.spans[sid].kind == "cert_line"
        assert model.spans[sid].entry_id is None
        assert model.section_overrides.get(sid) == "certifications"


def test_skill_group_label_and_multiword_wrapped_skills() -> None:
    resume = (
        "Alex Sample\n"
        "alex@example.com | (555) 010-2030\n\n"
        "EXPERIENCE\n"
        "Acme Corp, Remote — Senior Software Engineer\n"
        "Jan 2021 - Present\n"
        "- Built Java microservices and PostgreSQL databases on AWS.\n\n"
        "SKILLS\n"
        "Programming Languages:\n"
        "Rust, Go, Java\n"
        "Docker, Kubernetes\n\n"
        "Cloud, DevOps & Tools: SQL, Relational\n"
        "Database, Spring\n"
        "Boot, Google Cloud\n"
        "Platform (GCP)\n\n"
        "Spoken Languages:\n"
        "English\n"
        "Spanish\n"
    )
    _, model = _model_of(resume)
    labels = [
        model.spans[s].text for s in model.skills if model.spans[s].kind == "skill_group_label"
    ]
    skills = [
        squash(model.spans[s].text) for s in model.skills if model.spans[s].kind == "skill_item"
    ]
    assert labels == ["Programming Languages", "Cloud, DevOps & Tools", "Spoken Languages"]
    # Vertical list lines must NOT merge across newlines.
    assert "Java" in skills and "Docker" in skills
    assert "Java Docker" not in skills
    assert "English" in skills and "Spanish" in skills
    assert "English Spanish" not in skills
    # Wrapped multi-word skills MUST unwrap cleanly.
    assert "Relational Database" in skills
    assert "Spring Boot" in skills
    assert "Google Cloud Platform (GCP)" in skills


def test_v2_to_v3_regenerate_remaps_user_facts_while_rejecting_tampered_fps() -> None:
    resume = (
        "Alex Sample\n"
        "alex@example.com | (555) 010-2030\n\n"
        "EXPERIENCE\n"
        "PayU, Colombia — Software Engineer\n"
        "MARCH 2015 - JULY 2018\n"
        "- Built Java payment integrations and microservices on AWS.\n\n"
        "EDUCATION\n"
        "State University — B.S. Computer Science (2010 - 2014)\n"
    )
    _, new_v3 = _model_of(resume)
    job = analyze_job(
        "Senior Backend Java Engineer. Required skills: Java, Spring Boot, Terraform, PostgreSQL, "
        "Docker, Kubernetes, and AWS microservices architecture experience."
    )

    # Simulate a stored v2 model where 'Colombia' beat 'PayU' as entry_company.
    old_v2 = new_v3.model_copy(deep=True)
    old_v2.model_version = 2
    e_old = old_v2.experience[0]
    assert e_old.company and e_old.location
    payu_sid, col_sid = e_old.company, e_old.location
    old_v2.spans[col_sid] = old_v2.spans[col_sid].model_copy(update={"kind": "entry_company"})
    old_v2.spans[payu_sid] = old_v2.spans[payu_sid].model_copy(update={"kind": "other_line"})
    e_old.company = col_sid
    e_old.location = None
    e_old.other = [payu_sid]

    fp_v2 = entry_fingerprint(old_v2, e_old.id)
    fp_v3 = entry_fingerprint(new_v3, new_v3.experience[0].id)
    assert fp_v2 is not None and fp_v3 is not None and fp_v2 != fp_v3

    valid_fact = UserFact(
        id="uf1",
        canonical="terraform",
        target="skills",
        entry_ids=[e_old.id],
        entry_fps=[fp_v2],
        statement=None,
        attested=True,
        created_at="2026-01-01T00:00:00Z",
        display="Terraform",
    )
    tampered_fact = valid_fact.model_copy(update={"id": "uf2", "entry_fps": ["deadbeefdeadbeef"]})

    kept, dropped = revalidate_facts([valid_fact, tampered_fact], old_v2, new_v3, job)
    assert [f.id for f in kept] == ["uf1"]
    assert kept[0].entry_ids == [new_v3.experience[0].id]
    assert kept[0].entry_fps == [fp_v3]
    assert dropped == ["uf2"]

    # Same-version (v3 -> v3) must NOT use header-bag fallback if fp shifted.
    same_ver = old_v2.model_copy(update={"model_version": 3})
    kept_same, dropped_same = revalidate_facts([valid_fact], same_ver, new_v3, job)
    assert kept_same == [] and dropped_same == ["uf1"]


def test_migration_matches_open_date_synonyms_only_on_unique_headers() -> None:
    from app.rewrite.fact_revalidate import _remap

    _, new = _model_of(
        "Alex Sample\nalex@example.com\n\nEXPERIENCE\n"
        "Software Engineer, Alpine Systems, Jan 2021 - Present\n"
        "- Built Java services for online payment processing.\n"
        "- Designed distributed applications and maintained infrastructure for customers.\n"
        "\nEDUCATION\nState University, Computer Science, 2018\n"
    )
    old = new.model_copy(deep=True, update={"model_version": 2})
    entry = old.experience[0]
    assert entry.dates
    old.spans[entry.dates].text = "Jan 2021 - Currently"
    fp = entry_fingerprint(old, entry.id)
    new_fp = entry_fingerprint(new, entry.id)
    assert fp and new_fp and fp != new_fp
    assert _remap(entry.id, fp, old, new) == (entry.id, new_fp)
    new.experience.append(new.experience[0].model_copy(update={"id": "e2"}))
    assert _remap(entry.id, fp, old, new) is None
