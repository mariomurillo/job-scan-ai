"""Phase 2 & 3 tests: skills hygiene, summary anti-stuffing, typos, metrics & relevance."""

from __future__ import annotations

import re

from draft_helpers import RESUME
from engine_helpers import JD_JAVA

from app.nlp import analyze_job
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.enforce import enforce_draft
from app.rewrite.engine import generate_draft
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.explain import REASON_HYGIENE, REASON_INVERTED_METRIC
from app.rewrite.export import export_draft
from app.rewrite.export.density import density_of
from app.rewrite.export.layout import Block, build_layout
from app.rewrite.fit_pages import accepted_view
from app.rewrite.hygiene import skill_groups
from app.rewrite.relevance import JobRelevanceScorer, bullet_relevance
from app.rewrite.render import render_text
from app.rewrite.types import RewriteOptions
from app.rewrite_api_schemas import RewritePatch
from app.schemas import JobAnalysis, UserFact
from app.schemas.job import JobSkill
from app.services.rewrite_decisions import apply_patch

_TEMPLATE_LINE_RE = re.compile(
    r"^(?:Experienced with|Core strengths in|Proficient in)\s+.+\.$", re.IGNORECASE
)


def _parse_and_model(text: str):
    doc = parse_resume(None, None, text)
    return doc, build_resume_model(doc)


def test_full_skill_name_and_alias_in_one_entry_survive_generation() -> None:
    skills = ("Object-Oriented Programming / OOP", "Spring Framework (Spring 6)")
    doc, model = _parse_and_model(RESUME + "\nConcepts: " + ", ".join(skills))
    job = analyze_job(JD_JAVA)
    result = generate_draft(doc, model, job)
    assert result.ok, result.refusal_detail
    assert result.draft is not None
    live_skills = {i.text for i in result.draft.items if i.role == "skill" and i.op != "drop"}
    assert set(skills) <= live_skills


def _hard_skill(canonical: str, display: str, importance: float, count: int = 3) -> JobSkill:
    return JobSkill(
        canonical=canonical,
        display=display,
        category="hard",
        aliases=[canonical],
        jd_count=count,
        importance=importance,
        in_required_section=True,
    )


def test_standalone_wrapped_skill_group_label_stays_before_skills() -> None:
    resume = (
        "Alex Rivera\n"
        "alex.rivera@example.com | (555) 010-9988 | Austin, TX\n\n"
        "SUMMARY\n"
        "Backend software engineer building distributed APIs and data services.\n\n"
        "EXPERIENCE\n"
        "Orbit Systems, Remote — Senior Software Engineer\n"
        "Jan 2021 - Present\n"
        "- Built distributed microservices in Java and Go backed by PostgreSQL.\n"
        "- Improved API throughput by 35% across payment settlement pipelines.\n\n"
        "EDUCATION\n"
        "B.S. Computer Science, State University, 2018\n\n"
        "SKILLS\n"
        "Programming Languages:\n"
        "Rust, Go, Java\n"
    )
    doc, model = _parse_and_model(resume)
    job = JobAnalysis(
        text="Senior Backend Java Engineer requiring deep Java expertise.",
        job_title="Senior Backend Java Engineer",
        skills=[_hard_skill("java", "Java", 1.0, count=4)],
    )

    res = generate_draft(doc, model, job)
    assert res.ok and res.draft is not None

    skill_sec_items = [
        it for it in res.draft.items if it.section == "skills" and it.role != "heading"
    ]
    assert [it.role for it in skill_sec_items] == [
        "skill_group_label",
        "skill",
        "skill",
        "skill",
    ]
    assert skill_sec_items[0].text == "Programming Languages"
    # Java is weighted highest and reorders to the front of the group, AFTER the label.
    assert [it.text for it in skill_sec_items[1:]] == ["Java", "Rust", "Go"]

    accepted = apply_patch(res.draft, RewritePatch(accept_all=True), model, job, allow_likely=False)
    blocks = build_layout(accepted, model)
    sg_blocks = [b for b in blocks if b.kind == "skill_group"]
    assert sg_blocks == [Block("skill_group", "Programming Languages", "Java, Rust, Go")]


def test_wrapped_multiword_skills_unwrapped_without_merging_vertical_lists() -> None:
    # 1. Verify structure.py unwraps `Relational\nDatabase` and `Google Cloud\nPlatform (GCP)`
    # while keeping `Rust, Go, Java\nDocker, Kubernetes` and `English\nSpanish` distinct.
    resume_gcp_acr = (
        "Alex Rivera\n"
        "alex.rivera@example.com | (555) 010-9988 | Austin, TX\n\n"
        "EXPERIENCE\n"
        "Orbit Systems, Remote — Senior Software Engineer\n"
        "Jan 2021 - Present\n"
        "- Engineered backend microservices in Java and Go on Google Cloud Platform.\n"
        "- Tuned PostgreSQL schemas and relational database queries for low latency.\n\n"
        "EDUCATION\n"
        "B.S. Computer Science, State University, 2018\n\n"
        "SKILLS\n"
        "Programming Languages:\n"
        "Rust, Go, Java\n"
        "Docker, Kubernetes\n\n"
        "Cloud & Data:\n"
        "Relational\n"
        "Database, Google Cloud\n"
        "Platform (GCP)\n\n"
        "Spoken Languages:\n"
        "English\n"
        "Spanish\n"
    )
    _, model_acr = _parse_and_model(resume_gcp_acr)
    skill_texts = [
        " ".join(model_acr.spans[s].text.split())
        for s in model_acr.skills
        if model_acr.spans[s].kind == "skill_item"
    ]
    label_texts = [
        model_acr.spans[s].text
        for s in model_acr.skills
        if model_acr.spans[s].kind == "skill_group_label"
    ]

    assert label_texts == ["Programming Languages", "Cloud & Data", "Spoken Languages"]
    assert "Relational Database" in skill_texts
    assert "Google Cloud Platform (GCP)" in skill_texts
    assert "Relational" not in skill_texts and "Database" not in skill_texts

    # Vertical lists without trailing commas must stay distinct items.
    assert "Java" in skill_texts and "Docker" in skill_texts
    assert "Java Docker" not in skill_texts
    assert "English" in skill_texts and "Spanish" in skill_texts
    assert "English Spanish" not in skill_texts

    # 2. Verify full draft generation & layout rendering preserves unwrapped skills cleanly.
    resume_e2e = resume_gcp_acr.replace("Platform (GCP)", "Platform")
    doc_e2e, model_e2e = _parse_and_model(resume_e2e)
    job = analyze_job(
        "Senior Backend Engineer. Requirements: Java, Go, Docker, Kubernetes, GCP, SQL, "
        "relational databases, microservices, and distributed backend systems."
    )
    res = generate_draft(doc_e2e, model_e2e, job)
    assert res.ok and res.draft is not None
    live_skills = [it.text for it in res.draft.items if it.role == "skill" and it.op != "drop"]
    assert "Relational Database" in live_skills
    assert "Google Cloud Platform" in live_skills
    assert "Java Docker" not in live_skills
    assert "English" in live_skills and "Spanish" in live_skills
    assert "English Spanish" not in live_skills


def test_oversized_single_technical_group_is_partitioned_deterministically() -> None:
    resume = (
        "Alex Rivera\n"
        "alex.rivera@example.com | alex@example.com\n\n"
        "SUMMARY\n"
        "Backend engineer building distributed platforms and scalable production services.\n\n"
        "EXPERIENCE\n"
        "Orbit Systems, Remote — Backend Engineer\n"
        "Jan 2021 - Present\n"
        "- Built backend services with Java and PostgreSQL.\n"
        "- Improved production reliability through automated deployment workflows.\n"
        "- Designed distributed services supporting enterprise payment systems.\n\n"
        "EDUCATION\n"
        "B.S. Computer Science, State University, 2018\n\n"
        "SKILLS\n"
        "Technical Skills: Python, Java, Go, Rust, Spring Boot, Flask, PostgreSQL, MySQL, "
        "Redis, Kafka, AWS, GCP, Docker, Kubernetes\n"
    )
    doc, model = _parse_and_model(resume)
    job = analyze_job(
        "Senior backend engineer requiring Java, AWS, and distributed systems experience "
        "across scalable production services."
    )
    res = generate_draft(doc, model, job)
    assert res.ok and res.draft is not None

    groups = skill_groups(res.draft.items)
    assert len(groups) >= 3
    assert all(group.label_text != "Languages" for group in groups)
    actual = [res.draft.items[i].text for group in groups for i in group.skill_indices]
    expected = [
        it.text
        for it in res.draft.items
        if it.section == "skills" and it.role == "skill" and it.op != "drop"
    ]
    assert sorted(actual) == sorted(expected)
    assert all(group.label_idx is not None for group in groups)


def test_user_facts_and_implied_skills_never_pollute_spoken_languages_group() -> None:
    resume = (
        "Alex Rivera\n"
        "alex.rivera@example.com | (555) 010-9988 | Austin, TX\n\n"
        "SUMMARY\n"
        "Backend engineer experienced in high-throughput distributed payment platforms, "
        "cloud-native microservices, and low-latency relational data pipelines.\n\n"
        "EXPERIENCE\n"
        "Orbit Systems, Remote — Senior Software Engineer\n"
        "Jan 2021 - Present\n"
        "- Built distributed payment services with Spring Boot and REST APIs.\n"
        "- Reduced settlement batch duration by 45% across core pipelines.\n"
        "- Collaborated with platform teams on automated deployment workflows.\n"
        "- Maintained service health checks, structured logging, and SLA dashboards.\n\n"
        "EDUCATION\n"
        "B.S. Computer Science, State University, 2018\n\n"
        "SKILLS\n"
        "Programming Languages: Python, Go\n"
        "Framework: Spring Boot\n"
        "Languages: English, Spanish\n"
    )
    doc, model = _parse_and_model(resume)
    e1 = model.experience[0]
    fp = entry_fingerprint(model, e1.id)
    assert fp is not None

    job = analyze_job(
        "Senior Backend Java Engineer. Required skills: Java, Spring, Spring Boot, PostgreSQL, "
        "RabbitMQ, Kafka, Docker, Kubernetes, AWS, Terraform, Redis, and Microservices. "
        "You will design scalable backend APIs and distributed event-driven services."
    )

    confirmed_canonicals = [
        ("postgresql", "PostgreSQL"),
        ("rabbitmq", "RabbitMQ"),
        ("kafka", "Kafka"),
        ("docker", "Docker"),
        ("kubernetes", "Kubernetes"),
        ("aws", "AWS"),
        ("terraform", "Terraform"),
        ("redis", "Redis"),
    ]
    facts = [
        UserFact(
            id=f"uf_{idx}",
            canonical=canon,
            target="skills",
            entry_ids=[e1.id],
            entry_fps=[fp],
            statement=None,
            attested=True,
            created_at="2026-01-01T00:00:00Z",
            display=disp,
        )
        for idx, (canon, disp) in enumerate(confirmed_canonicals, start=1)
    ]

    res = generate_draft(
        doc,
        model,
        job,
        options=RewriteOptions(surface_implied=True),
        user_facts=facts,
    )
    assert res.ok and res.draft is not None
    # Implied skills (e.g. Java / Spring from Spring Boot) surfaced into skills, NOT Languages.
    implied_skill_items = [
        it for it in res.draft.items if it.section == "skills" and it.op == "imply"
    ]
    assert len(implied_skill_items) >= 1

    groups = skill_groups(res.draft.items)
    spoken_groups = [g for g in groups if g.is_spoken]
    assert len(spoken_groups) == 1
    spoken_members = [res.draft.items[i].text for i in spoken_groups[0].skill_indices]
    assert spoken_members == ["English", "Spanish"]

    accepted = apply_patch(
        res.draft,
        RewritePatch(accept_all=True),
        model,
        job,
        allow_likely=False,
        user_facts=facts,
    )
    blocks = build_layout(accepted, model)
    lang_blocks = [b for b in blocks if b.kind == "skill_group" and b.text == "Languages"]
    assert lang_blocks == [Block("skill_group", "Languages", "English, Spanish")]

    # Even when a resume ONLY has `Languages: English, Spanish`, tech UserFacts create a
    # separate `Technical Skills` group before `Languages:` and never enter `Languages:`.
    only_spoken_resume = resume.replace(
        "Programming Languages: Python, Go\nFramework: Spring Boot\n", ""
    )
    doc2, model2 = _parse_and_model(only_spoken_resume)
    e2_id = model2.experience[0].id
    fp2 = entry_fingerprint(model2, e2_id)
    assert fp2 is not None
    facts2 = [f.model_copy(update={"entry_ids": [e2_id], "entry_fps": [fp2]}) for f in facts[:4]]
    res2 = generate_draft(doc2, model2, job, user_facts=facts2)
    assert res2.ok and res2.draft is not None
    acc2 = apply_patch(
        res2.draft,
        RewritePatch(accept_all=True),
        model2,
        job,
        allow_likely=False,
        user_facts=facts2,
    )
    sg2 = [b for b in build_layout(acc2, model2) if b.kind == "skill_group"]
    assert sg2[-1] == Block("skill_group", "Languages", "English, Spanish")
    assert any(b.text == "Technical Skills" and "PostgreSQL" in b.secondary for b in sg2)


def test_compose_summary_idempotent_across_roundtrips_and_filters_adjectives() -> None:
    resume = (
        "Alex Rivera\n"
        "alex.rivera@example.com | (555) 010-9988 | Austin, TX\n\n"
        "SUMMARY\n"
        "Backend software engineer with eight years of experience building distributed "
        "platforms that stay reliable and scalable through continuous refactoring.\n\n"
        "EXPERIENCE\n"
        "Orbit Systems, Remote — Senior Software Engineer\n"
        "Jan 2021 - Present\n"
        "- Built distributed microservices with Java, Spring Boot, and PostgreSQL.\n"
        "- Deployed containerized workloads on Docker, Kubernetes, and AWS.\n"
        "- Maintained reliable and scalable APIs through continuous code refactoring.\n\n"
        "Lumen Tech, Austin, TX — Software Engineer\n"
        "Jun 2017 - Dec 2020\n"
        "- Developed event-driven Kafka pipelines and Redis caching layers.\n"
        "- Improved database query throughput by 40% across billing services.\n\n"
        "EDUCATION\n"
        "B.S. Computer Science, State University, 2017\n\n"
        "SKILLS\n"
        "Technical Skills: Java, Spring Boot, PostgreSQL, Docker, Kubernetes, Kafka, Redis, AWS\n"
    )
    # Include SUMMARY_ADJECTIVE_DENY terms ("reliable", "refactoring", "scalable") at maximum
    # importance alongside real hard skills to verify they are strictly filtered out.
    job = JobAnalysis(
        text=(
            "Senior Backend Java Engineer. Must build reliable, scalable microservices through "
            "refactoring using Java, Spring Boot, PostgreSQL, Docker, Kubernetes, and Kafka."
        ),
        job_title="Senior Backend Java Engineer",
        skills=[
            _hard_skill("reliable", "Reliable", 1.0, count=4),
            _hard_skill("refactoring", "Refactoring", 1.0, count=4),
            _hard_skill("scalable", "Scalable", 1.0, count=4),
            _hard_skill("java", "Java", 0.95, count=4),
            _hard_skill("spring boot", "Spring Boot", 0.92),
            _hard_skill("postgresql", "PostgreSQL", 0.90),
            _hard_skill("kubernetes", "Kubernetes", 0.88),
            _hard_skill("docker", "Docker", 0.85, count=2),
        ],
    )

    cur_doc = parse_resume(None, None, resume)
    summary_counts: list[int] = []
    template_texts: list[str] = []

    for hop in range(1, 6):
        cur_model = build_resume_model(cur_doc)
        res = generate_draft(cur_doc, cur_model, job)
        assert res.ok and res.draft is not None, f"Hop {hop} failed: {res.refusal_detail}"
        accepted = apply_patch(
            res.draft, RewritePatch(accept_all=True), cur_model, job, allow_likely=False
        )
        sum_items = [
            it.text.strip()
            for it in accepted.items
            if it.section == "summary" and it.role == "summary" and it.op != "drop"
        ]
        tpl_items = [t for t in sum_items if _TEMPLATE_LINE_RE.match(t)]
        assert len(tpl_items) <= 1, f"Hop {hop} stacked summary lines: {sum_items}"
        assert len(tpl_items) == 1
        assert not any(t.lower().startswith("experienced with ") for t in sum_items)

        composed_line = tpl_items[0].lower()
        for banned in ("reliable", "refactoring", "scalable"):
            assert banned not in composed_line, f"Adjective '{banned}' leaked into {tpl_items[0]}"
        for expected in ("java", "spring boot", "postgresql", "kubernetes"):
            assert expected in composed_line

        summary_counts.append(len(sum_items))
        template_texts.append(tpl_items[0])

        docx_bytes = export_draft(
            accepted, cur_model, "docx", f"summary-hop-{hop}", density=density_of(accepted)
        ).data
        cur_doc = parse_resume(docx_bytes, f"summary-hop-{hop}.docx", None)

    # Summary sentence count and composed line are completely stable across all 5 hops.
    assert summary_counts == [2, 2, 2, 2, 2]
    assert len(set(template_texts)) == 1


def test_tech_typos_and_spanish_phrases_normalized_with_reviewable_changes() -> None:
    resume = (
        "Alex Rivera\n"
        "alex.rivera@example.com | (555) 010-9988 | Austin, TX\n\n"
        "SUMMARY\n"
        "Backend engineer building high-volume Java and distributed services.\n\n"
        "EXPERIENCE\n"
        "TravelX, Colombia/Hibryd — Blockchain Software Engineer\n"
        "Jul 2022 - Apr 2023\n"
        "Technologies: NTF · gRP · Springboot · RabitMQ · Kasandra · Web Logic · "
        "Servicios web de RESTful\n"
        "- Development a back-office settlement service for Algorand blockchain NTF tickets.\n"
        "- I did feedback to backend engineers and supported the engineering manager rol.\n\n"
        "AeroFlow Labs, Remote — Software Engineer\n"
        "Jan 2019 - Jun 2022\n"
        "Technologies: Python · PostgreSQL · NTF\n"
        "- Calibrated supersonic wind-tunnel NTF telemetry pipelines in Python and PostgreSQL.\n"
        "- Built Springboot and RabitMQ adapters connecting Web Logic and Kasandra clusters.\n\n"
        "EDUCATION\n"
        "B.S. Computer Science, State University, 2018\n\n"
        "SKILLS\n"
        "Technical Skills: Java, Springboot, RabitMQ, Kasandra, gRP, Web Logic, "
        "Servicios web de RESTful, NTF\n"
    )
    doc, model = _parse_and_model(resume)
    job = analyze_job(
        "Senior Backend Java Engineer. Requirements: Java, Spring Boot, RabbitMQ, Cassandra, "
        "gRPC, WebLogic, PostgreSQL, RESTful Web Services, microservices, and backend APIs."
    )

    res = generate_draft(doc, model, job)
    assert res.ok and res.draft is not None

    hygiene_changes = [
        ch for ch in res.draft.changes if ch.op == "rephrase" and ch.reason == REASON_HYGIENE
    ]
    assert len(hygiene_changes) >= 6
    assert all(ch.decision == "pending" for ch in hygiene_changes)

    after_blob = "\n".join(ch.after or "" for ch in hygiene_changes)
    expected_repairs = (
        "Spring Boot",
        "RabbitMQ",
        "Cassandra",
        "gRPC",
        "WebLogic",
        "Colombia/Hybrid",
        "RESTful Web Services",
        "manager role",
        "Provided feedback to backend engineers and supported the engineering manager role.",
        "Developed a back-office settlement service for Algorand blockchain NFT tickets.",
    )
    for phrase in expected_repairs:
        assert phrase in after_blob

    # Contextual guard for NTF -> NFT: converted ONLY in blockchain context (TravelX e1),
    # and left untouched as NTF in non-blockchain AeroFlow Labs (e2) and non-blockchain Skills.
    e1_id, e2_id = model.experience[0].id, model.experience[1].id
    e1_items = [it.text for it in res.draft.items if it.entry_id == e1_id]
    e2_items = [it.text for it in res.draft.items if it.entry_id == e2_id]
    skills_items = [it.text for it in res.draft.items if it.section == "skills" and it.op != "drop"]

    assert any("NFT" in t and "NTF" not in t for t in e1_items if "Tech Stack:" in t)
    assert any("Algorand blockchain NFT tickets" in t for t in e1_items)
    assert any("wind-tunnel NTF telemetry" in t for t in e2_items)
    assert any(t == "Tech Stack: Python, PostgreSQL, NTF" for t in e2_items)
    assert "NTF" in skills_items and "NFT" not in skills_items

    # Both accept_all and reject_all pass fail-closed verification cleanly.
    accepted = apply_patch(res.draft, RewritePatch(accept_all=True), model, job, allow_likely=False)
    assert not enforce_draft(accepted, model, job, complete=True).failed
    rendered_acc = render_text(accepted, model, job, accepted_only=True)
    for raw_typo in (
        "Springboot",
        "RabitMQ",
        "Kasandra",
        "Web Logic",
        "Hibryd",
        "Servicios web de RESTful",
        "manager rol\n",
        "I did feedback",
        "Development a back-office",
    ):
        assert raw_typo not in rendered_acc
    assert "wind-tunnel NTF telemetry" in rendered_acc

    rejected = apply_patch(res.draft, RewritePatch(reject_all=True), model, job, allow_likely=False)
    assert not enforce_draft(rejected, model, job, complete=True).failed
    rendered_rej = render_text(rejected, model, job, accepted_only=True)
    assert "RabitMQ" in rendered_rej and "Servicios web de RESTful" in rendered_rej


def test_inverted_response_time_metric_surfaced_as_pending_change_never_auto_accepted() -> None:
    inverted_bullet = (
        "Increased server query response time by 15% by analyzing and improving "
        "queries against the database."
    )
    expected_fix = (
        "Reduced server query response time by 15% by analyzing and improving "
        "queries against the database."
    )
    bookings_bullet = "Increased annual gross bookings by 15% by launching a promocodes service."
    throughput_bullet = "Increased event processing throughput by 40% across Kafka partitions."

    resume = (
        "Alex Rivera\n"
        "alex.rivera@example.com | (555) 010-9988 | Austin, TX\n\n"
        "SUMMARY\n"
        "Senior backend software engineer specializing in Java and PostgreSQL.\n\n"
        "EXPERIENCE\n"
        "Commure, Remote — Senior Software Engineer\n"
        "Aug 2020 - Apr 2022\n"
        f"- {inverted_bullet}\n"
        f"- {throughput_bullet}\n\n"
        "Almundo, Colombia — Senior Backend Developer\n"
        "Jul 2018 - May 2019\n"
        f"- {bookings_bullet}\n"
        "- Built REST APIs with Java and Spring Boot for travel checkout workflows.\n\n"
        "EDUCATION\n"
        "B.S. Computer Science, State University, 2016\n\n"
        "SKILLS\n"
        "Technical Skills: Java, Spring Boot, PostgreSQL, Kafka, Docker\n"
    )
    doc, model = _parse_and_model(resume)
    job = analyze_job(
        "Senior Backend Java Engineer. Requirements: Java, Spring Boot, PostgreSQL, Kafka, "
        "Docker, SQL query optimization, and high-throughput REST APIs."
    )

    res = generate_draft(doc, model, job)
    assert res.ok and res.draft is not None

    metric_changes = [ch for ch in res.draft.changes if ch.id.startswith("c_metric_")]
    assert len(metric_changes) == 1
    mc = metric_changes[0]
    assert mc.op == "rephrase"
    assert mc.decision == "pending"
    assert mc.reason == REASON_INVERTED_METRIC
    assert mc.before == inverted_bullet
    assert mc.after == expected_fix

    # Positive business/throughput metrics must NEVER be flagged as inverted.
    assert not any(
        ch.before in (bookings_bullet, throughput_bullet)
        for ch in res.draft.changes
        if ch.op == "rephrase"
    )

    # Prior to explicit user acceptance, accepted-only preview keeps original verbatim text.
    preview_before_accept = render_text(accepted_view(res.draft), model, job, accepted_only=True)
    assert inverted_bullet in preview_before_accept
    assert expected_fix not in preview_before_accept
    assert bookings_bullet in preview_before_accept

    # Accepting the pending change applies the fix and passes strict verification.
    accepted = apply_patch(res.draft, RewritePatch(accept_all=True), model, job, allow_likely=False)
    rendered_after = render_text(accepted, model, job, accepted_only=True)
    assert expected_fix in rendered_after
    assert bookings_bullet in rendered_after
    assert throughput_bullet in rendered_after


def test_full_jd_relevance_protects_observability_rewrite_and_bank_integration_bullets() -> None:
    jd_text = (
        "Senior / Lead Backend Java Engineer\n"
        "We are hiring a Senior Backend Java Engineer to modernize core financial platforms.\n"
        "Requirements:\n"
        "- Expert proficiency in Java, Spring Boot, PostgreSQL, Kafka, Docker, and Kubernetes.\n"
        "- Production observability experience building Datadog dashboards, service observability "
        "telemetry, and latency alerting with Datadog.\n"
        "- Track record leading legacy service rewrites, matching engine optimization, and "
        "eliminating concurrency bottlenecks in legacy architectures.\n"
        "- Experience building banking integrations and third-party financial payment "
        "integrations with external banking partners.\n"
    )
    job = analyze_job(jd_text, "Senior / Lead Backend Java Engineer")
    scorer = JobRelevanceScorer.from_job(job)

    obs_bullet = (
        "Implemented distributed observability dashboards, service telemetry, and latency "
        "monitors in Datadog across backend services."
    )
    rewrite_bullet = (
        "Rewrote the legacy matching engine module to eliminate thread contention across "
        "high-volume order workflows."
    )
    bank_bullet = (
        "Integrated payment settlement workflows with Santander Rio and Davivienda banking "
        "gateways."
    )

    def _letters(k: int) -> str:  # digit-free tag: a digit would count as a metric
        return "".join(chr(ord("a") + int(c)) for c in str(k))

    filler_tpl = (
        "Coordinated routine office supply schedules with the facilities desk and kept the "
        "shared team calendar updated during regular weekly check-ins {tag}."
    )

    for protected in (obs_bullet, rewrite_bullet, bank_bullet):
        assert bullet_relevance(protected, scorer) > 0.0, protected
        detail = scorer.score_bullet(protected)
        assert detail.has_jd_match is True, protected
        assert detail.droppable is False, protected

    # Build a >1,250-word resume where older entries e3 & e4 carry the 3 target bullets
    # alongside zero-skill/zero-number filler bullets so fit_length=True drops filler bullets.
    lines = [
        "Alex Rivera",
        "alex.rivera@example.com | (555) 010-9988 | Austin, TX",
        "",
        "SUMMARY",
        "Senior backend engineer building distributed Java and PostgreSQL platforms.",
        "",
        "EXPERIENCE",
        "Appgate, Remote — Senior Software Engineer",
        "May 2023 - Currently",
        "- Migrated core microservices to Java 17, Spring Boot, and PostgreSQL on Kubernetes.",
        "- Reduced policy query latency by 45% across distributed Kafka pipelines.",
    ]
    for k in range(10):
        lines.append(f"- {filler_tpl.format(tag=f'alpha{_letters(k)}')}")

    lines += [
        "",
        "Commure, Remote — Senior Software Engineer",
        "Aug 2020 - Apr 2023",
        "- Engineered Java and PostgreSQL clinical services deployed with Docker and Kubernetes.",
        "- Improved API throughput by 30% across distributed backend clusters.",
    ]
    for k in range(10):
        lines.append(f"- {filler_tpl.format(tag=f'beta{_letters(k)}')}")

    lines += [
        "",
        "Merlin, Colombia — Senior Backend Engineer",
        "May 2019 - Aug 2020",
        f"- {obs_bullet}",
        f"- {rewrite_bullet}",
    ]
    for k in range(16):
        lines.append(f"- {filler_tpl.format(tag=f'gamma{_letters(k)}')}")

    lines += [
        "",
        "Almundo, Colombia — Senior Backend Developer",
        "Jul 2017 - May 2019",
        f"- {bank_bullet}",
        "- Built Java and Spring Boot checkout APIs for regional travel reservations.",
    ]
    for k in range(16):
        lines.append(f"- {filler_tpl.format(tag=f'delta{_letters(k)}')}")

    lines += [
        "",
        "EDUCATION",
        "B.S. Computer Science, State University, 2016",
        "",
        "SKILLS",
        "Technical Skills: Java, Spring Boot, PostgreSQL, Kafka, Docker, Kubernetes",
    ]
    resume_text = "\n".join(lines) + "\n"
    doc, model = _parse_and_model(resume_text)
    assert doc.word_count > 1200

    res = generate_draft(doc, model, job, options=RewriteOptions(fit_length=True))
    assert res.ok and res.draft is not None

    drop_changes = [ch for ch in res.draft.changes if ch.op == "drop"]
    assert len(drop_changes) >= 10, "Expected fit_length=True to drop generic filler bullets"
    dropped_befores = {ch.before for ch in drop_changes}

    assert obs_bullet not in dropped_befores
    assert rewrite_bullet not in dropped_befores
    assert bank_bullet not in dropped_befores

    accepted = apply_patch(res.draft, RewritePatch(accept_all=True), model, job, allow_likely=False)
    final_text = render_text(accepted, model, job, accepted_only=True)
    assert obs_bullet in final_text
    assert rewrite_bullet in final_text
    assert bank_bullet in final_text
