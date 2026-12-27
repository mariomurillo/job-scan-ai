import time

import check_helpers as h

from app.checks import run_checks


def test_text_resume_14_checks():
    res = run_checks(h.doc("hello world"), h.job())
    assert len(res) == 14
    assert not any(r.group == "formatting" for r in res)
    assert next(r for r in res if r.id == "searchability.file_type").status == "info"
    assert [r.id for r in res if r.affects_score] == [
        "searchability.job_title_match",
        "searchability.education_match",
    ]


def test_file_resume_21_unique():
    d = h.doc("x " * 500, layout=h.LayoutInfo(), source="pdf", page_count=1, filename="cv.pdf")
    res = run_checks(d, h.job())
    assert len(res) == 21 and len({r.id for r in res}) == 21
    assert all(r.recommendation is None for r in res if r.status == "pass")


def test_empty_robust():
    assert len(run_checks(h.doc(""), h.job(job_title="Data Analyst"))) == 14


def test_exception_becomes_info(monkeypatch):
    import app.checks.searchability as s

    def boom(*a):
        raise RuntimeError

    monkeypatch.setattr(s, "contact_email", boom)
    monkeypatch.setattr(s, "SEARCHABILITY", [boom] + s.SEARCHABILITY[1:])
    import app.checks as c

    monkeypatch.setitem(c._GROUP, "searchability", s.SEARCHABILITY)
    monkeypatch.setitem(c._TITLES, "boom", "Boom")
    res = c.run_checks(h.doc("x"), h.job())
    assert res[0].status == "info" and res[0].message == "Check could not be evaluated."
    assert len(res) == 14


def test_speed():
    import os

    d = h.doc("Led a team of 8 engineers, saved $20k. Jan 2020 - Mar 2022 " * 90)
    t = time.perf_counter()
    run_checks(d, h.job(job_title="Data Analyst", edu="master"))
    budget = 0.25 if os.environ.get("CI") else 0.05
    assert time.perf_counter() - t < budget
