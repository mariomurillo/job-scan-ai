import pytest

from app.errors import AppError
from app.nlp import analyze_job, count_term, normalize_text

PAD = " We value people who enjoy building useful products with a friendly team every day."


def job(text: str, **kw: str) -> dict[str, "object"]:
    r = analyze_job(text + PAD * 2, **kw)
    return {s.canonical: s for s in r.skills}


def test_basic_aliases() -> None:
    s = job("Experience with JS, Node.js and CI/CD")
    assert {"javascript", "node.js", "ci/cd"} <= set(s)


def test_case_sensitive_go() -> None:
    assert "go" not in job("We are going to Go big")
    assert "go" not in job("We like to go home")
    assert "go" in job("Go and Rust")
    assert "rust" in job("Go and Rust")


def test_hyphen_variants_same_canonical() -> None:
    s = job("Strong problem-solving and problem solving")
    assert s["problem solving"].jd_count == 2  # type: ignore[attr-defined]


def test_longest_alias_wins() -> None:
    s = job("machine learning engineer wanted")
    assert "machine learning" in s


def test_stem_requires_all_tokens() -> None:
    s = job("Managed a team of people")
    assert "project management" not in s


def test_stem_match() -> None:
    s = job("Building data pipelines every day")
    assert "data pipelines" in s


def test_benefits_ignored() -> None:
    text = "Requirements:\n- Excel\n\nBenefits:\n- health insurance, Python classes\n"
    s = job(text)
    assert "python" not in s
    assert "excel" in s


def test_importance_values() -> None:
    body = "Requirements:\n- SQL SQL SQL SQL\n\nResponsibilities:\n- Tableau and Tableau\n"
    s = job(body)
    assert s["sql"].importance == 1.0  # type: ignore[attr-defined]
    assert s["tableau"].importance == 0.65  # type: ignore[attr-defined]
    s2 = job("We use Tableau and Tableau for dashboards.")
    assert s2["tableau"].importance == 0.75  # type: ignore[attr-defined]


def test_spans_valid_and_deterministic() -> None:
    text = "Requirements:\n- SQL, Python, C++ and c# plus .NET and R&D\n" * 5
    r1 = analyze_job(text)
    r2 = analyze_job(text)
    assert r1.model_dump_json() == r2.model_dump_json()
    for sk in r1.skills:
        for a, b in sk.jd_spans:
            seg = r1.text[a:b]
            assert seg and seg == seg.strip()


def test_count_term() -> None:
    r = analyze_job("Requirements:\n- SQL and Structured Query Language daily" + PAD * 2)
    sk = next(s for s in r.skills if s.canonical == "sql")
    assert len(count_term("sql, SQL and more", sk)) == 2


def test_too_short() -> None:
    with pytest.raises(AppError) as e:
        analyze_job("short")
    assert e.value.code == "job_text_too_short"


def test_spanish_warns() -> None:
    txt = (
        "Buscamos una persona con experiencia en ventas y atencion al cliente para "
        "unirse a nuestro equipo de trabajo en la ciudad de Madrid. " * 3
    )
    assert "language_not_supported" in analyze_job(txt).warnings


def test_other_keywords() -> None:
    txt = (
        "We need stakeholder alignment. Meet stakeholder goals; stakeholder reviews. "
        "Also one unusualword here." + PAD
    )
    r = analyze_job(txt)
    others = {s.display for s in r.skills if s.category == "other"}
    assert "stakeholder" in others
    assert "unusualword" not in others


def test_normalize() -> None:
    assert normalize_text("\u2022 It\u2019s  \u201cok\u201d\n\n\n\nx ") == '- It\'s "ok"\n\nx'


def test_timing() -> None:
    import os
    import time

    text = (
        "Requirements:\n- Python, SQL and AWS; strong communication skills.\n"
        "We build dashboards for customers and manage projects.\n"
    ) * 50
    analyze_job(text)
    t = time.perf_counter()
    analyze_job(text[:6000])
    budget = 0.5 if os.environ.get("CI") else 0.15
    assert time.perf_counter() - t < budget
