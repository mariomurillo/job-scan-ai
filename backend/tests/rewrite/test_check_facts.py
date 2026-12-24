"""Adversarial fact-level cases: nothing new may enter an item (plan 16b2)."""
# ruff: noqa: E501

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pytest  # noqa: E402
from draft_helpers import faithful, item, job, make_model  # noqa: E402

from app.rewrite.checker import verify_draft  # noqa: E402

M = make_model()


def codes_for(
    needle: str, new_text: str, op: str = "rephrase", role: str | None = None
) -> set[str]:
    d = faithful(M)
    it = item(d, M, needle)
    it.op = op  # type: ignore[assignment]
    it.text = new_text
    if role:
        it.role = role  # type: ignore[assignment]
    return {v.code for v in verify_draft(d, M, job("java")) if v.item_id == it.id}


def test_faithful_draft_is_clean() -> None:
    assert verify_draft(faithful(M), M, job("java"), complete=True) == []


@pytest.mark.parametrize(
    ("needle", "text", "code"),
    [
        (
            "cut latency",
            "Built services with Spring Boot and PostgreSQL that cut latency by 40% for 2M users.",
            "new_number",
        ),
        (
            "cut latency",
            "Built services with Spring Boot and PostgreSQL that cut latency by 35% for 2.4M users.",
            "new_number",
        ),
        ("Led a team", "Led a team of 15 engineers and mentored three juniors.", "new_number"),
        ("Led a team", "Led a team of 5 engineers and mentored four juniors.", "new_number"),
        ("Led a team", "Led a team of 5 engineers and mentored forty juniors.", "new_number"),
        ("Led a team", "Led a team of five engineers and mentored three juniors.", "new_number"),
        (
            "Migrated a monolith",
            "Migrated a monolith to Docker and Kubernetes in 6 months and saved 50%.",
            "new_number",
        ),
        ("Wrote automated", "Wrote automated tests with pytest and Terraform.", "new_skill"),
        ("Wrote automated", "Wrote automated tests with pytest and Kubernetes.", "new_skill"),
        (
            "Led a team",
            "Led a team of 5 engineers and mentored three juniors using Java.",
            "new_skill",
        ),
        ("Led a team", "Managed a team of 5 engineers and mentored three juniors.", "new_term"),
        (
            "Led a team",
            "Led a team of 5 engineers and mentored three juniors at Google.",
            "new_entity",
        ),
    ],
)
def test_fabrication_rejected(needle: str, text: str, code: str) -> None:
    assert code in codes_for(needle, text)


@pytest.mark.parametrize(
    ("needle", "text", "role", "code"),
    [
        ("Jan 2020", "Jan 2019 - Present", "entry_dates", "changed_date"),
        ("2016 - 2019", "2016 - 2018", "entry_dates", "changed_date"),
        ("2016 - 2019", "2015 - 2019", "entry_dates", "changed_date"),
        ("Orbit Systems", "Orbit Systems Inc", "entry_company", "new_entity"),
        ("Orbit Systems", "Initech", "entry_company", "new_term"),
        ("Backend Developer", "Staff Backend Developer", "entry_title", "new_term"),
        ("B.S. Computer", "MBA, Riverside University, 2015", "education", "new_degree"),
        (
            "B.S. Computer",
            "B.S. Computer Science, Riverside University, 2014",
            "education",
            "changed_date",
        ),
        (
            "B.S. Computer",
            "Ph.D. Computer Science, Riverside University, 2015",
            "education",
            "new_degree",
        ),
    ],
)
def test_changed_header_fields(needle: str, text: str, role: str, code: str) -> None:
    assert code in codes_for(needle, text, role=role)


def test_new_entity_capitalized() -> None:
    got = codes_for("Wrote automated", "Wrote automated tests with pytest at Initech.")
    assert "new_entity" in got


def test_new_skill_in_skill_list() -> None:
    assert "new_skill" in codes_for("Python", "Kubernetes", op="surface", role="skill")
