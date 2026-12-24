import check_helpers as h
import pytest

from app.checks.search_match import date_formatting, education_match, job_title_match


@pytest.mark.parametrize(
    "cv,status,match",
    [
        ("Senior Data Analyst at Acme", "pass", "exact"),
        ("Data Analyst at Acme", "warn", "normalized"),
        ("Analyst of data pipelines", "warn", "partial"),
        ("Cook and baker", "fail", "none"),
        ("Analyst II\nSkills: data", "warn", "partial"),
    ],
)
def test_title(cv, status, match):
    r = job_title_match(h.doc(cv), h.job(job_title="Senior Data Analyst"))
    assert (r.status, r.details["match"], r.affects_score) == (status, match, True)


def test_title_none():
    assert job_title_match(h.doc("x"), h.job()).status == "info"


@pytest.mark.parametrize(
    "txt,status",
    [
        ("Jan 2020 - Mar 2022", "pass"),
        ("2020 - 2022", "warn"),
        ("01/2020 - Mar 2022", "warn"),
        ("Sept. 2020 - 03/2022", "warn"),
        ("no dates", "fail"),
        ("Phone +1 555 010 2030", "fail"),
    ],
)
def test_dates(txt, status):
    assert date_formatting(h.doc(txt), h.job()).status == status


@pytest.mark.parametrize(
    "txt,req,status",
    [
        ("B.S. in Physics", "master", "warn"),
        ("Worked hard", "master", "fail"),
        ("PhD in Physics", "master", "pass"),
        ("anything", "none", "info"),
    ],
)
def test_education(txt, req, status):
    assert education_match(h.doc(txt), h.job(edu=req)).status == status


def test_file_type_and_headings():
    from app.checks.searchability import file_type, section_headings

    lay = h.LayoutInfo()
    ok = h.doc("x", layout=lay, source="pdf", filename="cv.pdf")
    bad = h.doc("x", layout=lay, source="pdf", filename="cv é.pdf")
    assert file_type(ok, h.job()).status == "pass"
    assert file_type(bad, h.job()).status == "warn"
    assert section_headings(h.doc("x"), h.job()).status == "fail"


@pytest.mark.parametrize(
    "cv,status,match",
    [
        ("Jane Doe\nBackend Developer at Acme", "warn", "normalized"),
        ("Jane Doe\nBack-end Software Engineer", "warn", "normalized"),
        ("Jane Doe\nBackend Java Developer", "warn", "normalized"),
        ("Jane Doe\nSoftware Engineer\nBuilt Backend services in Go.", "warn", "partial"),
        ("Jane Doe\nPastry chef", "fail", "none"),
    ],
)
def test_title_normalised(cv, status, match):
    title = "Senior / Lead Backend Java Engineer"
    r = job_title_match(h.doc(cv), h.job(job_title=title))
    assert (r.status, r.details["match"]) == (status, match)
    assert r.details["searched"] == ["backend engineer"]
