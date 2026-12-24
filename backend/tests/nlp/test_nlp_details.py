from app.nlp.education import detect_education
from app.nlp.job import analyze_job
from app.nlp.seniority import detect_seniority
from app.nlp.taxonomy import load_taxonomy
from app.nlp.tokenize import tokenize


def test_education() -> None:
    e = detect_education("Bachelor's or Master's degree in Computer Science")
    assert e.required_level == "bachelor"
    assert e.fields == ["computer science"]
    assert detect_education("PhD preferred").required_level == "doctorate"
    assert detect_education("Proficient in MS Office").required_level == "none"
    assert detect_education("MS in Statistics").required_level == "master"
    assert detect_education("Scrum Master wanted").required_level == "none"


def test_seniority() -> None:
    assert detect_seniority("5+ years", None).min_years == 5
    assert detect_seniority("x", "Sr. Data Analyst").level == "senior"
    assert detect_seniority("3-5 years of experience", None).min_years == 3
    assert detect_seniority("3-5 years", None).level == "mid"
    assert detect_seniority("nothing", None).level == "unknown"


def test_tokenize() -> None:
    toks = [t.lower for t in tokenize("C++ C# node.js ci/cd r&d .NET 3.5")]
    assert toks == ["c++", "c#", "node.js", "ci/cd", "r&d", ".net", "3.5"]


def test_title_detection_and_user() -> None:
    body = "We are hiring. " * 10
    r = analyze_job("Data Engineer - Remote\n" + body)
    assert (r.job_title, r.job_title_source) == ("Data Engineer", "detected")
    r = analyze_job("Data Engineer\n" + body, job_title="Chef")
    assert r.job_title_source == "user"


def test_no_skills_warning() -> None:
    r = analyze_job("We are hiring a person to do things in our office. " * 4)
    assert "no_skills_detected" in r.warnings


def test_taxonomy_integrity() -> None:
    tax = load_taxonomy()
    hard = [s for s in tax.skills.values() if s.category == "hard"]
    soft = [s for s in tax.skills.values() if s.category == "soft"]
    assert len(hard) >= 600 and len(soft) >= 80
    seen: dict[str, str] = {}
    for s in tax.skills.values():
        assert s.canonical == s.canonical.lower()
        for a in s.aliases:
            key = a if a != a.lower() else a.lower()
            assert key not in seen or seen[key] == s.canonical, (a, s.canonical, seen.get(key))
            seen[key] = s.canonical
            assert a.lower() not in tax.stopwords or a != a.lower() or " " in a, a
