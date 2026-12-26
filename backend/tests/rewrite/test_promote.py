"""Plan 19a: zones and blocks of the promotion detector (synthetic text only)."""
# ruff: noqa: E501

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from promote_helpers import EXP, HEAD, JOB1, JOB2, doc, promo, raw_doc, texts  # noqa: F401  # noqa: E402

from app.rewrite.promote import find_promotions  # noqa: E402


def test_z1_exact_offsets() -> None:
    d = doc(f"{HEAD}{EXP}ADDITIONAL INFORMATION\n{JOB1}")
    p = find_promotions(d)
    assert len(p.zones) == 1 and len(p.zones[0].blocks) == 1
    blk = p.zones[0].blocks[0]
    assert p.zones[0].heading is None
    assert [d.text[a:b] for a, b in blk.header] == [JOB1.split("\n")[0]]
    assert [d.text[a:b] for a, b in blk.body] == ["- Led the platform team"]
    assert p.skipped == ()


def test_z2_languages_line_excluded() -> None:
    d = doc(
        f"{HEAD}{EXP}Skills\nPython, Java\n\nAdditional Information\n{JOB1}Languages: English, Spanish\n"
    )
    p = find_promotions(d)
    assert len(p.zones) == 1 and p.zones[0].heading is not None
    body = [d.text[a:b] for a, b in p.zones[0].blocks[0].body]
    assert body == ["- Led the platform team"]


def test_two_jobs_and_loose_lines() -> None:
    body = f"Some note before\n\n{JOB1}\n{JOB2}\nTrailing note\n"
    d = doc(f"{HEAD}{EXP}ADDITIONAL INFORMATION\n{body}")
    p = find_promotions(d)
    assert len(texts(d, p)) == 2
    starts = [b.header[0][0] for b in p.zones[0].blocks]
    assert starts == sorted(starts)


def test_no_virtual_heading_in_education() -> None:
    p = promo(f"{HEAD}{EXP}EDUCATION\n{JOB1}")
    assert p.zones == ()


def test_column_order_uncertain() -> None:
    d = doc(f"{HEAD}{EXP}ADDITIONAL INFORMATION\n{JOB1}")
    d.warnings.append("column_order_uncertain")
    assert find_promotions(d).zones == ()


@pytest.mark.parametrize("text", ["", "\n\n", "ADDITIONAL INFORMATION\n", "Name\n\nOTHER\n\n\n"])
def test_empty_cases(text: str) -> None:
    assert find_promotions(raw_doc(text)).zones == ()


def test_denied_heading_bounds_previous_zone() -> None:
    body = f"{JOB1}\nOpen Source Projects\n{JOB2}"
    d = doc(f"{HEAD}{EXP}Skills\nPython\n\nAdditional Information\n{body}")
    p = find_promotions(d)
    assert len(texts(d, p)) == 1
