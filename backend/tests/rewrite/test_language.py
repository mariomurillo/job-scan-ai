import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from samples_en import ALL, RESUME_NO_EXPERIENCE  # noqa: E402
from samples_lang import NON_ENGLISH  # noqa: E402

from app.rewrite import is_english  # noqa: E402

LONG_EN = " ".join(ALL.values()) * 2


@pytest.mark.parametrize("key", sorted(NON_ENGLISH))
def test_non_english_is_rejected(key: str) -> None:
    v = is_english(NON_ENGLISH[key])
    assert not v.ok, v
    assert v.other_ratio > 0


def test_english_ok() -> None:
    v = is_english(LONG_EN + RESUME_NO_EXPERIENCE)
    assert v.ok and v.en_ratio >= 0.06


def test_short_text_does_not_decide() -> None:
    v = is_english("Resumen de experiencia en la empresa para el equipo")
    assert v.ok and v.en_ratio == 0.0


def test_non_latin_script_rejected() -> None:
    text = " ".join(["Инженер программного обеспечения с опытом работы"] * 20)
    v = is_english(text)
    assert not v.ok and v.non_latin_ratio > 0.2


def test_skills_list_english_not_blocked_when_function_words_present() -> None:
    skills = ", ".join(["Python", "SQL", "Docker", "Kubernetes", "Terraform", "Git"] * 12)
    text = skills + ". Experience in the design of APIs and the use of tools for the team. " * 3
    v = is_english(text)
    assert v.ok, v


def test_calibration_gap() -> None:
    en = min(is_english(LONG_EN).en_ratio, 1.0)
    others = [is_english(t).en_ratio for t in NON_ENGLISH.values()]
    assert en > 2 * max(others)
