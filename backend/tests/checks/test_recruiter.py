import datetime

import check_helpers as h
import pytest

from app.checks import dates
from app.checks.recruiter import (
    job_level_match,
    measurable_results,
    resume_tone,
    web_presence,
    word_count,
)  # fmt: skip


@pytest.mark.parametrize(
    "line,ok",
    [
        ("Reduced costs by 15%", True),
        ("Managed a team of 8 engineers", True),
        ("Saved $20k", True),
        ("Graduated in 2019", False),
        ("+1 555 010 2030", False),
        ("Jan 2020 - Mar 2022", False),
    ],
)
def test_measurable(line, ok):
    assert measurable_results(h.doc(line), h.job()).details["count"] == int(ok)


def test_measurable_status():
    lines = "\n".join(f"Cut costs by {n}%" for n in range(10, 15))
    assert measurable_results(h.doc(lines), h.job()).status == "pass"


@pytest.mark.parametrize(
    "n,status", [(399, "warn"), (400, "pass"), (1000, "pass"), (1301, "fail"), (100, "fail")]
)
def test_word_count(n, status):
    assert word_count(h.doc("", word_count=n), h.job()).status == status


def test_tone():
    r = resume_tone(h.doc("team player, team player and hard worker"), h.job())
    assert r.status == "warn"
    assert {"phrase": "team player", "count": 2} in r.details["found"]


def test_web():
    assert web_presence(h.doc("x"), h.job()).status == "fail"
    c = h.ContactInfo(urls=["https://a.com"])
    assert web_presence(h.doc("x", contact=c), h.job()).status == "warn"
    c = h.ContactInfo(urls=["https://l.com/in/x"], linkedin_url="https://l.com/in/x")
    assert web_presence(h.doc("x", contact=c), h.job()).status == "pass"


def test_years(monkeypatch):
    monkeypatch.setattr(dates, "today", lambda: datetime.date(2020, 6, 1))
    d = h.doc("Jan 2015 - Dec 2018\nJun 2018 - Present")
    r = job_level_match(d, h.job(years=5))
    assert r.details["resume_years"] == 5 and r.status == "pass"
    assert job_level_match(d, h.job(years=8)).status == "warn"
    assert job_level_match(d, h.job()).status == "info"
    assert job_level_match(h.doc("none"), h.job(years=2)).status == "warn"


def test_job_level_overqualified(monkeypatch):
    monkeypatch.setattr(dates, "today", lambda: datetime.date(2020, 6, 1))
    d = h.doc("Jan 2008 - Dec 2019")
    over = job_level_match(d, h.job(years=3))
    assert over.status == "warn" and over.details["overqualified"] is True
    assert "more years of experience" in over.message
    assert job_level_match(d, h.job(years=6)).status == "warn"  # 12 >= 2*6 and >= 6+6
    assert job_level_match(d, h.job(years=7)).status == "pass"  # 12 < 2*7
    five = h.doc("Jan 2015 - Dec 2019")
    assert job_level_match(five, h.job(years=1)).status == "pass"  # 5 < 1+6
