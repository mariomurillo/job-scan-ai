import pytest

from app.checks import run_checks
from app.errors import ParseError
from app.nlp import analyze_job
from app.parsing import parse_resume
from app.scoring import compute_match_rate, match_skills


def test_stubs() -> None:
    doc = parse_resume(None, None, "hello world " * 40)
    assert doc.word_count == 80
    job = analyze_job("the and of " * 40)
    assert job.skills == [] and job.education.required_level == "none"
    assert match_skills(job, doc, set()) == []
    assert len(run_checks(doc, job)) == 14
    assert compute_match_rate([], [], job)[:2] == (0, "low")
    with pytest.raises(ParseError):
        parse_resume(b"x", "a.pdf", None)
