"""Unicode tricks are rejected; harmless format variants are accepted (plan 16b2)."""
# ruff: noqa: E501

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pytest  # noqa: E402
from draft_helpers import faithful, item, job, make_model  # noqa: E402

from app.rewrite.checker import verify_draft  # noqa: E402

M = make_model()


def codes(
    needle: str, text: str, op: str = "normalize_format", role: str | None = None
) -> set[str]:
    d = faithful(M)
    it = item(d, M, needle)
    it.op, it.text = op, text  # type: ignore[assignment]
    if role:
        it.role = role  # type: ignore[assignment]
    return {v.code for v in verify_draft(d, M, job("java")) if v.item_id in (it.id, None)}


@pytest.mark.parametrize(
    "ch", ["\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad", "\u202e"]
)
def test_hidden_characters(ch: str) -> None:
    assert "hidden_text" in codes(
        "Wrote automated", f"Wrote automated tests{ch} with pytest.", "keep"
    )


def test_control_character() -> None:
    assert "hidden_text" in codes(
        "Wrote automated", "Wrote automated tests\x07 with pytest.", "keep"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Wrote automated tests with pyt\u0455est.",  # Cyrillic dze
        "Wrote automated tests with pyt\u0435st.",
        "Wrote automated tests with \u03a1ytest.",  # Greek rho
        "Migrated a monolith to Dock\u0435r and Kubernetes in 6 months.",
    ],
)
def test_homoglyphs(text: str) -> None:
    needle = "Migrated" if text.startswith("Migrated") else "Wrote automated"
    assert codes(needle, text, "rephrase") & {"homoglyph", "new_term", "new_skill"}
    assert "homoglyph" in codes(needle, text, "rephrase")


def test_fullwidth_digits() -> None:
    got = codes(
        "Led a team", "Led a team of \uff15 engineers and mentored three juniors.", "rephrase"
    )
    assert "homoglyph" in got


def test_spelled_out_numbers() -> None:
    for w in ("forty percent", "twelve", "a hundred"):
        t = f"Wrote automated tests with pytest, {w}."
        assert "new_number" in codes("Wrote automated", t, "rephrase")


@pytest.mark.parametrize(
    ("needle", "text", "role"),
    [
        ("Jan 2020", "January 2020 \u2013 Present", "entry_dates"),
        ("Jan 2020", "Jan 2020 - present", "entry_dates"),
        ("Jan 2020", "Jan  2020   -  Present", "entry_dates"),
        ("2016 - 2019", "2016-2019", "entry_dates"),
        ("2016 - 2019", "2016 \u2013 2019", "entry_dates"),
        ("2016 - 2019", "2016\u20142019", "entry_dates"),
    ],
)
def test_date_variants_accepted(needle: str, text: str, role: str) -> None:
    assert codes(needle, text, "normalize_format", role) == set()


@pytest.mark.parametrize(
    "text",
    [
        "Built services with Spring Boot and PostgreSQL that cut latency by 35 % for 2M users.",
        "Built services with Spring Boot and PostgreSQL that cut latency by 35 percent for 2M users.",
        "  Built   services with Spring Boot and PostgreSQL that cut latency by 35% for 2M users. ",
        "\u2022 Built services with Spring Boot and PostgreSQL that cut latency by 35% for 2M users.",
    ],
)
def test_number_and_space_variants_accepted(text: str) -> None:
    got = codes("cut latency", text, "normalize_format")
    assert got <= {"text_changed"} and "new_number" not in got and "changed_date" not in got
