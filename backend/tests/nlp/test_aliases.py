from app.nlp.taxonomy import load_taxonomy


def found(text: str) -> set[str]:
    return {m.canonical for m in load_taxonomy().matcher.find(text)}


def test_github_is_not_git_in_the_job_description():
    assert "git" not in found("Experience with GitHub and GitLab.")
    assert "git" in found("Experience with Git.")


def test_github_credits_git_on_resume_side_only():
    tax = load_taxonomy()
    assert "github" in tax.credit_aliases["git"] or any(
        "github" in a.lower() for a in tax.credit_aliases["git"]
    )


def test_canonicals_exist():
    tax = load_taxonomy()
    for c in ("hibernate", "jpa", "rest api", "debugging"):
        assert c in tax.skills
    assert found("RESTful services and REST APIs") == {"rest api"}
