import pytest

from app.nlp.education import detect_education


@pytest.mark.parametrize(
    "jd",
    [
        "Proficient in MS Office",
        "Business Analyst (BA) experience",
        "Scrum Master wanted",
        "Experience with master data management",
        "Work on the master branch",
        "Sales Associate role",
        "High school diploma",
        "Great team, no studies listed",
    ],
)
def test_no_false_positive_levels(jd):
    assert detect_education(jd).required_level == "none"


@pytest.mark.parametrize(
    "jd,level",
    [
        ("Bachelor's degree in Computer Science required", "bachelor"),
        ("B.Sc. in Engineering", "bachelor"),
        ("Associate degree required", "associate"),
        ("Master of Science required", "master"),
        ("PhD required", "doctorate"),
        ("Engineer's degree in systems", "bachelor"),
        ("Licentiate in Informatics", "bachelor"),
        ("Diploma in Information Technology", "associate"),
    ],
)
def test_levels_detected_as_required(jd, level):
    r = detect_education(jd)
    assert (r.required_level, r.strength) == (level, "required")


@pytest.mark.parametrize(
    "jd,strength",
    [
        ("Bachelor's degree or equivalent experience", "unclear"),
        ("Bachelor's degree or equivalent practical experience", "unclear"),
        ("A master's degree is preferred", "preferred"),
        ("Bachelor's degree is a plus", "preferred"),
        ("Nice to have:\n- Master's degree in CS", "preferred"),
        ("Requirements:\n- Bachelor's degree", "required"),
    ],
)
def test_strength(jd, strength):
    assert detect_education(jd).strength == strength


def test_strength_defaults_to_required_for_saved_reports():
    from app.schemas.job import EducationReq

    assert EducationReq.model_validate({"required_level": "master"}).strength == "required"
