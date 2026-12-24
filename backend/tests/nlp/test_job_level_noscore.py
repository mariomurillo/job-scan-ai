import check_helpers as h

from app.checks.recruiter import job_level_match


def test_overqualified_never_affects_score():
    r = job_level_match(h.doc("Jan 2000 - Dec 2019"), h.job(years=2))
    assert r.details.get("overqualified") is True
    assert r.status == "warn" and not r.affects_score
