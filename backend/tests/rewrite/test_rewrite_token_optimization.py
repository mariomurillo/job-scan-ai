"""Unit tests for rewrite path token optimization (Spec 1 Part 2)."""

import json
from types import SimpleNamespace

from app.rewrite.llm_prompt import (
    MAX_EDITABLE_ITEMS,
    build_jd_target,
    build_rewrite_prompt,
    select_bullets_for_polish,
)
from app.rewrite.llm_step import apply_llm_edits
from app.rewrite.redact import LlmItem, LlmPayload, redact_for_llm
from app.rewrite.types import RewriteOptions, RewriteResult
from app.schemas import (
    ContactInfo,
    DraftItem,
    ExperienceEntry,
    JobAnalysis,
    JobSkill,
    ParsedDocument,
    ResumeDraft,
    ResumeModel,
    SourceSpan,
)


def _extract_data(prompt: str) -> dict:
    _, body = prompt.split("\n\nDATA:\n", 1)
    return json.loads(body)


def _skill(canonical: str, display: str, category: str = "hard", importance: float = 1.0):
    return JobSkill(
        canonical=canonical,
        display=display,
        category=category,
        jd_count=1,
        importance=min(1.0, importance),
    )


def test_build_rewrite_prompt_omits_locked_and_uses_compact_jd_target():
    payload = LlmPayload(
        items=[
            LlmItem(
                id="d1",
                text="Built APIs with Python.",
                sources=["s1"],
                original="Built APIs with Python.",
                locked=False,
            ),
            LlmItem(
                id="d2",
                text="Secret [EMAIL] item.",
                sources=["s2"],
                original="Secret a@b.com item.",
                locked=True,
            ),
        ]
    )
    job = SimpleNamespace(
        job_title="Senior Backend Engineer",
        skills=[
            _skill("python", "Python", "hard", 2.0),
            _skill("fastapi", "FastAPI", "hard", 1.8),
            _skill("docker", "Docker", "hard", 1.0),
            _skill("fintech", "Fintech", "other", 1.2),
        ],
    )
    jd_target = build_jd_target(job)
    assert len(json.dumps(jd_target)) < 1500
    raw_jd = "x" * 12_000
    prompt = build_rewrite_prompt(payload, raw_jd, ["Python"], jd_target=jd_target)
    data = _extract_data(prompt)

    assert "job_description" not in data
    assert data["jd_target"] == jd_target
    assert [i["id"] for i in data["items"]] == ["d1"]
    assert all(not i["locked"] for i in data["items"])
    assert "Secret" not in prompt


def test_compose_summary_omits_summary_from_call_a_and_uses_jd_target_in_call_b():
    spans = {
        "name1": SourceSpan(
            id="name1", text="Jane Doe", kind="name", section_index=0, start=0, end=8
        ),
        "co1": SourceSpan(
            id="co1",
            text="Acme Corp",
            kind="entry_company",
            section_index=1,
            entry_id="e1",
            start=9,
            end=18,
        ),
        "t1": SourceSpan(
            id="t1",
            text="Software Engineer",
            kind="entry_title",
            section_index=1,
            entry_id="e1",
            start=19,
            end=36,
        ),
        "sum1": SourceSpan(
            id="sum1",
            text="Experienced backend engineer building Python services.",
            kind="summary_sentence",
            section_index=0,
            start=37,
            end=91,
        ),
        "b1": SourceSpan(
            id="b1",
            text="I built backend APIs using Python.",
            kind="bullet",
            section_index=1,
            entry_id="e1",
            start=92,
            end=126,
        ),
    }
    doc = ParsedDocument(
        text="",
        source_type="pdf",
        word_count=0,
        contact=ContactInfo(emails=["jane@example.com"]),
    )
    model = ResumeModel(
        source_sha256="abc123",
        spans=spans,
        summary=["sum1"],
        experience=[ExperienceEntry(id="e1", company="co1", title="t1", bullets=["b1"])],
    )
    draft = ResumeDraft(
        source_sha256="abc123",
        model_sha256="abc123",
        items=[
            DraftItem(
                id="d_sum",
                section="summary",
                role="summary",
                text=spans["sum1"].text,
                sources=["sum1"],
                op="keep",
                origin="engine",
            ),
            DraftItem(
                id="d_b1",
                section="experience",
                role="bullet",
                entry_id="e1",
                text=spans["b1"].text,
                sources=["b1"],
                op="keep",
                origin="engine",
            ),
        ],
    )
    job = JobAnalysis(
        text="Full JD " * 500,
        job_title="Backend Engineer",
        skills=[_skill("python", "Python", "hard", 2.0)],
    )

    pay_without = redact_for_llm(model, draft, doc, include_summary=False)
    assert [i.id for i in pay_without.items] == ["d_b1"]

    pay_with = redact_for_llm(model, draft, doc, include_summary=True)
    assert {i.id for i in pay_with.items} == {"d_sum", "d_b1"}

    calls: list[str] = []

    class RecordingCompleter:
        def complete(self, prompt, system=None, schema=None):
            calls.append(prompt)
            if schema and schema.get("title") == "rewrite_edits":
                return json.dumps({"edits": []})
            if schema and schema.get("title") == "summary_synthesis":
                return json.dumps(
                    {
                        "summary": (
                            "Backend Software Engineer experienced in Python services "
                            "and scalable systems. Focused on reliable API design, "
                            "maintainable architecture, and production engineering. "
                            "Brings hands-on backend development experience delivering "
                            "clear technical outcomes aligned with modern platform "
                            "engineering goals and distributed services."
                        )
                    }
                )
            return None

    result = RewriteResult(ok=True, draft=draft, options=RewriteOptions(compose_summary=True))
    apply_llm_edits(result, doc, model, job, RecordingCompleter(), compose_summary=True)

    assert len(calls) >= 2
    call_a_data = _extract_data(calls[0])
    call_b_data = _extract_data(calls[1])
    assert "jd_target" in call_a_data and "job_description" not in call_a_data
    assert [i["id"] for i in call_a_data["items"]] == ["d_b1"]
    assert "jd_target" in call_b_data and "job_description" not in call_b_data


def test_select_bullets_for_polish_skips_clean_old_keeps_recent_and_caps():
    # 6 chronological entries: e1..e4 are recent (top 4), e5..e6 are older.
    spans = {
        f"dt{i}": SourceSpan(
            id=f"dt{i}",
            text=f"Jan {2025 - i} - Dec {2025 - i}",
            kind="entry_dates",
            section_index=1,
            entry_id=f"e{i}",
            start=i * 20,
            end=i * 20 + 19,
        )
        for i in range(1, 7)
    }
    entries = [ExperienceEntry(id=f"e{i}", dates=f"dt{i}") for i in range(1, 7)]
    model = ResumeModel(source_sha256="abc123", spans=spans, experience=entries)

    items = [
        # Clean short bullet from older entry -> should be skipped
        LlmItem(
            id="old_clean",
            text="Optimized SQL queries reducing latency by 30%.",
            sources=["s1"],
            original="Optimized SQL queries reducing latency by 30%.",
            entry_id="e6",
        ),
        # Weak lead bullet from older entry -> should be kept
        LlmItem(
            id="old_weak",
            text="Responsible for maintaining build pipelines.",
            sources=["s2"],
            original="Responsible for maintaining build pipelines.",
            entry_id="e5",
        ),
        # First-person bullet from older entry -> should be kept
        LlmItem(
            id="old_fp",
            text="I deployed microservices across clusters.",
            sources=["s3"],
            original="I deployed microservices across clusters.",
            entry_id="e6",
        ),
        # User fact from older entry -> should be kept
        LlmItem(
            id="old_fact",
            text="Maintained CI checks for legacy repo.",
            sources=[],
            original="Maintained CI checks for legacy repo.",
            entry_id="e6",
            is_user_fact=True,
        ),
        # Recent entry clean bullet -> should be kept
        LlmItem(
            id="recent_clean",
            text="Designed distributed cache service.",
            sources=["s4"],
            original="Designed distributed cache service.",
            entry_id="e1",
        ),
    ]
    selected = select_bullets_for_polish(LlmPayload(items=items), model, ["Python"])
    selected_ids = {i.id for i in selected}
    assert "old_clean" not in selected_ids
    assert {"old_weak", "old_fp", "old_fact", "recent_clean"} <= selected_ids

    # Enforce MAX_EDITABLE_ITEMS = 25
    many = [
        LlmItem(
            id=f"m{i}",
            text=f"I built service {i}.",
            sources=[f"s{i}"],
            original=f"I built service {i}.",
            entry_id="e1",
        )
        for i in range(40)
    ]
    capped = select_bullets_for_polish(LlmPayload(items=many), model, [])
    assert MAX_EDITABLE_ITEMS == 25
    assert len(capped) == MAX_EDITABLE_ITEMS


def test_build_jd_target_redacts_candidate_pii_and_company_names():
    job = SimpleNamespace(
        job_title="Engineer at Acme Corp for Jane Doe",
        skills=[
            SimpleNamespace(canonical="python", display="Python", category="hard", importance=2.0),
            SimpleNamespace(
                canonical="secret", display="jane@example.com", category="hard", importance=2.0
            ),
            SimpleNamespace(
                canonical="acme", display="Acme Corp", category="other", importance=1.5
            ),
            SimpleNamespace(
                canonical="fastapi", display="FastAPI", category="hard", importance=1.2
            ),
        ],
    )
    terms = [("Jane Doe", "[NAME]"), ("jane@example.com", "[EMAIL]")]
    companies = {"[COMPANY_1]": "Acme Corp"}
    target = build_jd_target(job, terms, companies)

    dumped = json.dumps(target)
    assert "Jane Doe" not in dumped
    assert "jane@example.com" not in dumped
    assert "Acme Corp" not in dumped
    assert target["title"] == ""
    assert "Python" in target["required_skills"]
    assert "FastAPI" in target["preferred_skills"]
