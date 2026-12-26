"""Plan 19d adversarial pass: blocks that look like jobs but are not (synthetic text only)."""
# ruff: noqa: E501

import pytest
from corpus.resumes_promoted_neg import BASE
from promote_corpus_helpers import JOB, draft_of, model_of

from app.rewrite.checker import verify_draft
from app.rewrite.trust import assess_trust

H = "ADDITIONAL INFORMATION\n"
NOT_JOBS = {
    "degree_with_title_word": H
    + "Bachelor of Engineering, Software Engineer track | 2005 - 2009\n- Capstone on distributed systems\n",
    "award_with_range": H
    + "Engineer of the Year Award, Globex Inc | 2019 - 2020\n- Selected from three hundred peers\n",
    "publication": H
    + "Author, Journal of Computing | 2018 - 2019\n- Published two papers on caching\n",
    "training_program": H
    + "Leadership Training Program, Dale Institute | 2019 - 2020\n- Completed twelve weekly workshops\n",
    "interests_fake_heading_in_paragraph": "Interests\nI enjoyed working at Globex Inc | 2020 - 2021 on weekends\n- reading and cycling\n",
    "range_inside_prose": "Additional Information\nBetween 2019 - 2021 I coordinated the volunteer program at the library and wrote docs\n- Weekend work\n",
    "reference_line": H + "Reference: Jane Doe, Manager | 2019 - 2021\n- Available on request\n",
    "student_internship": H
    + "Student Intern, Riverside University | 2008 - 2009\n- Helped the registrar office\n",
    "birth_and_residence": H + "Born 1985 - lived in Austin 1990 - 2005\n- Likes chess\n",
    "volunteer_heading": "VOLUNTEER WORK\nSenior Coordinator, Food Bank | 2019 - 2021\n- Organized weekly distribution drives\n",
    "projects_heading_with_lead": "PROJECTS\nProject Lead, Open Source Tools | 2020 - 2021\n- Coordinated contributors and releases\n",
    "ambiguous_no_bullets": H
    + "Senior Engineer, Globex Inc | 2020 - 2022\nHelped the team ship the billing service on time\n",
}
KNOWN_MISSES = {
    "project_lead_under_other": H
    + "Project Lead, Open Source Tools | 2020 - 2021\n- Coordinated contributors and releases\n",
    "certification_with_range": H
    + "AWS Solutions Architect Associate | 2020 - 2022\n- Passed the exam with a high score\n",
}


@pytest.mark.parametrize("name", NOT_JOBS)
def test_not_promoted(name: str) -> None:
    _, m = model_of("txt", BASE + NOT_JOBS[name])
    assert not any(e.promoted for e in m.experience), name


@pytest.mark.xfail(
    strict=True, reason="a dated 'Project Lead' with bullets looks exactly like a job"
)
@pytest.mark.parametrize("name", ["project_lead_under_other"])
def test_known_miss_project_lead(name: str) -> None:
    _, m = model_of("txt", BASE + KNOWN_MISSES[name])
    assert not any(e.promoted for e in m.experience)


@pytest.mark.xfail(
    strict=True, reason="a certification line with a range and bullets looks like a job"
)
def test_known_miss_certification_with_range() -> None:
    _, m = model_of("txt", BASE + KNOWN_MISSES["certification_with_range"])
    assert not any(e.promoted for e in m.experience)


def test_planted_fake_job_is_user_text_flagged_and_never_invents() -> None:
    """A job the user (or an attacker editing the file) planted is only ever the resume's own text."""
    text = (
        BASE
        + H
        + "Senior Terraform Engineer, Fake Corp | 2020 - 2021\n- Used Terraform, Kubernetes and AWS daily\n"
    )
    doc, m = model_of("txt", text)
    assert [e.id for e in m.experience if e.promoted] == ["p1"]
    trust = assess_trust(doc, m)
    assert "experience_promoted" in {w.code for w in trust.warnings}  # the user is told
    draft = draft_of(doc, m)
    assert not verify_draft(draft, m, JOB, complete=True)
    assert all(set(it.sources) <= set(m.spans) for it in draft.items), (
        "every item traces to a source span"
    )
