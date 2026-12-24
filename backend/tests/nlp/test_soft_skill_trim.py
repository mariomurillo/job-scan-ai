from app.nlp import analyze_job

PAD = " We build reliable software for our customers every day with great care and focus."


def test_soft_skills_trimmed_and_unique():
    text = (
        "Strong leadership skills and excellent communication skills are required. "
        "Leadership matters. Communication skills, teamwork and team player. " + PAD * 3
    )
    job = analyze_job(text, "Analyst")
    soft = [s for s in job.skills if s.category == "soft"]
    names = [s.canonical for s in soft]
    assert len(names) == len(set(names))
    assert {"leadership", "communication", "teamwork"} <= set(names)
    for s in soft:
        for start, end in s.jd_spans:
            assert len(text[start:end].split()) <= 2  # no neighbouring words dragged in
