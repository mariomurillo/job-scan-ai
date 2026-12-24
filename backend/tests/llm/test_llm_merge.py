from app.llm.base import ExtractedSkill
from app.llm.merge import merge_llm_skills
from app.nlp import analyze_job

JD = (
    "Senior Data Engineer\n\nRequirements:\n- Strong Python and SQL experience\n"
    "- Hands-on dbt modeling; we use dbt daily with Snowflake\n"
    "- Good communication with stakeholders\n\nNice to have: kubernetes\n"
)


def _job():
    return analyze_job(JD, None, None)


def test_name_not_in_jd_is_discarded():
    job = merge_llm_skills(_job(), [ExtractedSkill(name="Haskell", category="hard")])
    assert all(s.canonical != "haskell" for s in job.skills)


def test_new_skill_added_with_spans():
    job = merge_llm_skills(_job(), [ExtractedSkill(name="dbt", category="hard")])
    sk = next(s for s in job.skills if s.canonical == "dbt")
    assert sk.category == "hard"
    assert sk.jd_count == 2
    assert sk.aliases == ["dbt"]
    assert 0.5 <= sk.importance <= 1.0


def test_known_taxonomy_skill_ignored():
    job = _job()
    before = len(job.skills)
    merge_llm_skills(job, [ExtractedSkill(name="Python", category="hard")])
    assert len(job.skills) == before


def test_existing_other_is_promoted_not_duplicated():
    job = _job()
    other = next(s for s in job.skills if s.category == "other")
    n, count, spans = len(job.skills), other.jd_count, other.jd_spans
    merge_llm_skills(job, [ExtractedSkill(name=other.display, category="soft")])
    again = [s for s in job.skills if s.canonical == other.canonical]
    assert len(job.skills) == n
    assert len(again) == 1
    assert again[0].category == "soft"
    assert (again[0].jd_count, again[0].jd_spans) == (count, spans)


def test_cap_of_30_added():
    words = [f"zzterm{chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(50)]
    job = analyze_job(JD + " ".join(words), None, None)
    job.skills = [s for s in job.skills if s.category != "other"]
    before = len(job.skills)
    merge_llm_skills(job, [ExtractedSkill(name=w, category="hard") for w in words])
    added = [s for s in job.skills if s.category == "hard" and s.canonical.startswith("zzterm")]
    assert len(added) == 30
    assert len(job.skills) - before == 30


def test_length_limits():
    job = merge_llm_skills(_job(), [ExtractedSkill(name="x", category="hard")])
    assert all(s.canonical != "x" for s in job.skills)
