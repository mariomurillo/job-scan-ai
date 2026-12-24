"""Programmatic synthetic resumes for property tests (no real data)."""

import random

TITLES = ["Software Engineer", "Data Analyst", "Project Manager", "Support Lead"]
COMPANIES = ["Orbit Systems", "Lumen Works", "Cobalt Labs", "Fernway Retail", "Granite Group"]
SKILLS = ["Python", "Docker", "SQL", "Git", "Kubernetes", "Tableau"]
VERBS = ["Built", "Improved", "Automated", "Maintained", "Designed"]


def synth_resume(seed: int) -> str:
    r = random.Random(seed)
    lines = ["Sky Tester", "sky.tester@example.com | Austin, TX", "", "SUMMARY"]
    lines.append("Engineer focused on reliable delivery. Enjoys clear documentation.")
    lines += ["", "EXPERIENCE"]
    year = 2012
    for n in range(r.randint(2, 4)):
        end = year + r.randint(1, 3)
        lines.append(f"{TITLES[n % 4]}, {COMPANIES[n]}, {year} - {end}")
        for _ in range(r.randint(2, 4)):
            lines.append(
                f"- {r.choice(VERBS)} {r.choice(SKILLS)} workflows that cut effort by "
                f"{r.randint(10, 60)}% for {r.randint(2, 9)} teams."
            )
        year = end + 1
    lines += ["", "EDUCATION", "B.S. Computer Science, Riverside University, 2011", "", "SKILLS"]
    lines.append("Languages: " + ", ".join(r.sample(SKILLS, 4)))
    return "\n".join(lines) + "\n"
