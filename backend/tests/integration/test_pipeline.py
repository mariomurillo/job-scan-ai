import golden_support as g
import pytest

from app.schemas import ScanReport

IDS = g.case_ids()


@pytest.mark.parametrize("case_id", IDS)
def test_report_schema_and_spans(case_id: str) -> None:
    r = g.run_case(case_id)
    again = ScanReport.model_validate(r.model_dump(mode="json"))
    assert again == r
    for s in r.skills:
        for a, b in s.resume_spans:
            assert 0 <= a < b <= len(r.resume_text)
        for a, b in s.jd_spans:
            assert 0 <= a < b <= len(r.job_text)


@pytest.mark.parametrize("case_id", IDS)
def test_group_summary_matches_counts(case_id: str) -> None:
    r = g.run_case(case_id)
    by = {x.group: x for x in r.group_summary}
    for group in ("searchability", "recruiter", "formatting"):
        items = [c for c in r.checks if c.group == group]
        assert by[group].total == len(items)
        assert by[group].issues == sum(c.status in ("warn", "fail") for c in items)
    for group, cat in (("hard_skills", "hard"), ("soft_skills", "soft")):
        items = [s for s in r.skills if s.category == cat and not s.excluded]
        assert by[group].total == len(items)
        assert by[group].issues == sum(not s.matched for s in items)


@pytest.mark.parametrize("case_id", IDS)
def test_deterministic(case_id: str) -> None:
    a = g.run_case(case_id).model_dump(exclude={"id", "created_at"})
    b = g.run_case(case_id).model_dump(exclude={"id", "created_at"})
    assert a == b


@pytest.mark.parametrize("case_id", IDS)
def test_excluding_missing_skills_never_lowers_rate(case_id: str) -> None:
    base = g.run_case(case_id)
    missing = {s.canonical for s in base.skills if not s.matched}
    after = g.run_case(case_id, excluded=missing)
    assert after.match_rate >= base.match_rate
