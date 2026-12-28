"""Plan 19a2/19d: positive and negative promotion cases (synthetic text only)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from promote_helpers import JOB1, JOB2, z1, z2  # noqa: E402

J = "- Did the work\n"
HEADINGS = [
    "ADDITIONAL INFORMATION",
    "OTHER",
    "PROFESSIONAL ACTIVITIES",
    "CAREER HIGHLIGHTS",
    "RECENT ROLE",
]


@pytest.mark.parametrize("h", [*HEADINGS, "Additional Information"])
def test_positive_z1(h: str) -> None:
    p = z1(h, JOB1)
    assert len(p.zones) == 1 and p.zones[0].heading is None and p.skipped == ()


@pytest.mark.parametrize(
    "h", [x.title() for x in HEADINGS if x not in ("OTHER", "ADDITIONAL INFORMATION")]
)
@pytest.mark.parametrize(
    "after", ["Skills\nPython, Java\n", "Education\nB.S. Physics, Some College\n"]
)
def test_positive_z2(h: str, after: str) -> None:
    p = z2(h, JOB1, after)
    assert len(p.zones) == 1 and p.zones[0].heading is not None


@pytest.mark.parametrize(
    "block, header_lines",
    [
        ("Senior Software Engineer, Globex Inc | Jan 2022 - Present\n" + J, 1),
        ("Senior Software Engineer, Globex Inc\nJan 2022 - Present\n" + J, 2),
        ("Senior Software Engineer\nGlobex Inc\nJan 2022 - Present\n" + J, 3),
        (JOB2, 1),
        ("Data Engineer, Initech | 01/2022 – 03/2024\n• Built ETL\n", 1),
        ("Data Engineer, Initech | March 2020 — Current\n* Built ETL\n", 1),
        ("Data Engineer, Initech | 2021 - Now\n- Built ETL\n", 1),
    ],
)
def test_header_shapes(block: str, header_lines: int) -> None:
    p = z1("ADDITIONAL INFORMATION", block)
    assert len(p.zones) == 1
    assert len(p.zones[0].blocks[0].header) == header_lines


def test_scrum_master_promoted() -> None:
    p = z1("ADDITIONAL INFORMATION", "Scrum Master, Initech | 2019 - 2021\n" + J)
    assert len(p.zones) == 1


def test_no_title_word_single_column_promoted() -> None:
    p = z1("ADDITIONAL INFORMATION", "Globex Incorporated | 2020 - 2022\n" + J)
    assert len(p.zones) == 1


def test_neg_languages_no_bullets() -> None:
    p = z1("ADDITIONAL INFORMATION", "Languages: English (2015 - 2020 abroad)\n")
    assert p.zones == () and p.skipped == ("promote_skip_no_bullets",)


def test_neg_education_like() -> None:
    body = "B.S. Computer Science, State University\n2012 - 2016\n- Thesis on caching\n"
    p = z1("ACADEMIC FORMATION", body)
    assert p.zones == () and p.skipped == ("promote_skip_education_like",)


@pytest.mark.parametrize(
    "h",
    ["SIDE PROJECTS", "OPEN SOURCE PROJECTS", "COURSES AND TRAINING", "COMMUNITY WORK",
     "VOLUNTEER ACTIVITIES"],
)  # fmt: skip
def test_neg_denied_headings(h: str) -> None:
    p = z1(h, JOB1)
    assert p.zones == () and p.skipped == ()


def test_neg_certified_in_header() -> None:
    p = z1("ADDITIONAL INFORMATION", "Certified Kubernetes Administrator | 2021 - 2024\n" + J)
    assert p.zones == () and p.skipped == ("promote_skip_education_like",)


def test_neg_dates_only() -> None:
    p = z1("OTHER", "2019 - 2021\n- Did one thing\n- Did another\n")
    assert p.zones == () and p.skipped == ("promote_skip_dates_only",)


def test_neg_single_date_line() -> None:
    p = z1("ADDITIONAL INFORMATION", "Available from 2025\n" + J)
    assert p.zones == () and p.skipped == ()


def test_neg_sidebar_columns() -> None:
    p = z1("ADDITIONAL INFORMATION", "Globex Inc | 2020 - 2022\n" + J, columns=2)
    assert p.zones == () and p.skipped == ("promote_skip_columns",)


def test_columns_with_title_promoted() -> None:
    assert len(z1("ADDITIONAL INFORMATION", JOB1, columns=2).zones) == 1


def test_neg_master_of_science() -> None:
    p = z1("ADDITIONAL INFORMATION", "Master of Science in Data, 2014 - 2016\n" + J)
    assert p.zones == () and p.skipped == ("promote_skip_education_like",)


def test_too_many_blocks() -> None:
    jobs = "\n".join(f"Engineer, Co{n} | {2000 + n} - {2001 + n}\n{J}" for n in range(9))
    p = z1("ADDITIONAL INFORMATION", jobs)
    assert p.zones == () and p.skipped == ("promote_skip_too_many",)


def test_eight_blocks_ok() -> None:
    jobs = "\n".join(f"Engineer, Co{n} | {2000 + n} - {2001 + n}\n{J}" for n in range(8))
    assert len(z1("ADDITIONAL INFORMATION", jobs).zones[0].blocks) == 8
