import pytest

from app.checks.search_match import education_match
from app.schemas import JobAnalysis, ParsedDocument
from app.schemas.document import Section
from app.schemas.job import EducationReq
from app.scoring import compute_match_rate

from .helpers import sm


def edu_component(req: EducationReq, cv: str):
    j = JobAnalysis(text="x", education=req)
    doc = ParsedDocument(
        source_type="text",
        text=cv,
        word_count=len(cv.split()),
        sections=[Section(kind="education", heading=None, start=0, end=len(cv))],
    )
    chk = education_match(doc, j)
    _, _, bd = compute_match_rate([sm("a", "hard", 1.0, 1.0)], [chk], j)
    return chk, next(c for c in bd.components if c.key == "education")


@pytest.mark.parametrize("strength", ["preferred", "unclear"])
def test_ambiguous_not_applicable(strength):
    chk, comp = edu_component(
        EducationReq(required_level="bachelor", strength=strength), "B.Sc. in Physics"
    )
    assert chk.status == "info" and not comp.applicable and comp.score == 0.0


def test_no_requirement_not_applicable():
    chk, comp = edu_component(EducationReq(), "Education\nB.Sc. in Physics")
    assert chk.status == "info" and not comp.applicable


@pytest.mark.parametrize(
    "level,cv,score",
    [
        ("associate", "Diploma in IT", 1.0),
        ("associate", "None listed", 0.0),
        ("bachelor", "Bachelor of Engineering", 1.0),
        ("bachelor", "Master of Science in CS", 1.0),
        ("bachelor", "Associate degree in IT", 0.5),
        ("bachelor", "Certificate course", 0.0),
        ("master", "B.Sc. in Physics", 0.5),
        ("master", "Associate degree", 0.0),
        ("doctorate", "Master's degree", 0.5),
        ("doctorate", "Bachelor's degree", 0.0),
        ("bachelor", "Systems Engineer, Universidad Nacional", 1.0),
    ],
)
def test_scored_by_level(level, cv, score):
    chk, comp = edu_component(EducationReq(required_level=level), cv)
    assert comp.applicable and comp.score == score, chk.message
