"""Regression tests for false positives and missing aliases found against a real Jobscan report."""

from app.nlp import analyze_job, count_term
from app.nlp.taxonomy import load_taxonomy
from app.nlp.titles import title_cores

PAD = " We build reliable software for our customers every day with great care and focus."


def found(text: str) -> dict[str, object]:
    tax = load_taxonomy()
    return {m.canonical: m for m in tax.matcher.find(text)}


def test_integrity_not_integration():
    assert "integrity" not in found("We run system integrations and integrate APIs.")
    assert "integrity" in found("Integrity matters to us.")


def test_excel_not_excellence():
    assert "excel" not in found("We value excellence and excellent work. You will excel.")
    assert "excel" in found("Advanced Excel and Microsoft Excel are required. Excel macros.")


def test_ordinary_words_not_hard_skills():
    skills = found("Driving results and distribution of work across distributed teams.")
    assert "driving" not in skills and "distribution" not in skills
    assert "distribution" not in load_taxonomy().skills


def test_no_derivational_soft_skill_matches():
    text = "Make decisions, drive integrations, proactively use resources, independently."
    soft = {c for c in found(text) if load_taxonomy().skills[c].category == "soft"}
    assert soft.isdisjoint({"decisiveness", "integrity", "resourcefulness", "independence"})


def test_ordinary_soft_aliases_removed():
    text = "Professional passionate creative people with influence and tact."
    soft = {c for c in found(text) if load_taxonomy().skills[c].category == "soft"}
    assert not soft


def test_inflection_stem_still_works():
    assert "troubleshooting" in found("You will troubleshoot incidents.")
    assert "data modeling" in found("Design data models for services.")


def test_phrase_does_not_span_sentences():
    assert "system design" not in found("We build systems.\nDesign is key.")


def test_springboot_vs_spring():
    sk = found("We use Spring and Spring Framework.")
    assert "spring" in sk and "spring boot" not in sk
    job = analyze_job("Spring Boot required. " + PAD * 3, "Java Dev")
    boot = next(s for s in job.skills if s.canonical == "spring boot")
    assert count_term("Experienced with Spring only.", boot) == []
    assert len(count_term("Built Springboot services", boot)) == 1


def test_github_credits_git_on_resume_only():
    job = analyze_job("Experience with Git is required. " + PAD * 3, "Dev")
    git = next(s for s in job.skills if s.canonical == "git")
    assert len(count_term("Code on GitHub and GitLab.", git)) == 2
    jd = analyze_job("We use GitHub daily. " + PAD * 3, "Dev")
    assert "git" not in {s.canonical for s in jd.skills}


def test_new_skills_and_phrases():
    text = (
        "Hibernate, JPA, RESTful services, debugging, root-cause analysis, refactoring, "
        "scalability, relational databases, database design, performance analysis, "
        "technical design, Core Java and Advanced Java."
    )
    got = set(found(text))
    expected = {
        "hibernate", "jpa", "rest api", "debugging", "root cause analysis", "refactoring",
        "scalability", "relational database", "database design", "performance analysis",
        "technical design", "core java", "advanced java",
    }  # fmt: skip
    assert expected <= got
    assert "java" in found("Java developer")


def test_title_cores():
    assert title_cores("Senior / Lead Backend Java Engineer") == [["backend", "engineer"]]
    assert title_cores("Sr. Back-end Developer") == [["backend", "engineer"]]
    assert title_cores("Java Developer") == [["java", "engineer"]]
    assert title_cores("Senior Data Analyst") == [["data", "analyst"]]
