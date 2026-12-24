"""Synthetic resumes of controlled length for the page-estimate tests (no real data)."""

import random
import re

from corpus import resumes_a
from export_helpers import verified
from synth_resumes import COMPANIES, SKILLS, TITLES, VERBS, synth_resume

from app.rewrite.export.layout import Block, build_layout
from app.rewrite.export.pdf import pdf_available

NOUNS = ["dashboards", "pipelines", "release notes", "onboarding guides", "test suites", "reports"]
EXTRA = [
    "across several regional offices",
    "while mentoring two junior colleagues",
    "in a regulated setting",
]


def sized_resume(seed: int, entries: int, bullets: int, long_lines: bool = False) -> str:
    r = random.Random(seed)
    lines = ["Sky Tester", "sky.tester@example.com | Austin, TX", "", "SUMMARY"]
    lines.append("Engineer focused on reliable delivery. Enjoys clear documentation.")
    lines += ["", "EXPERIENCE"]
    year = 1990
    for n in range(entries):
        lines.append(f"{TITLES[n % 4]}, {COMPANIES[n % 5]}, {year} - {year + 1}")
        year += 2
        for _ in range(bullets):
            tail = " ".join(r.sample(EXTRA, 3 if long_lines else r.randint(0, 1)))
            lines.append(
                f"- {r.choice(VERBS)} {r.choice(SKILLS)} {r.choice(NOUNS)} that cut effort by "
                f"{r.randint(10, 60)}% for {r.randint(2, 9)} teams {tail}.".replace(" .", ".")
            )
    lines += ["", "EDUCATION", "B.S. Computer Science, Riverside University, 2011", "", "SKILLS"]
    lines.append("Languages: " + ", ".join(r.sample(SKILLS, 4)))
    return "\n".join(lines) + "\n"


def corpus_texts() -> list[str]:
    texts = [resumes_a.SENIOR_SPRING, resumes_a.JUNIOR_NO_SUMMARY, resumes_a.DATA_POSTGRES]
    texts += [synth_resume(s) for s in range(6)]
    for seed, (entries, bullets) in enumerate(
        [(1, 2), (2, 3), (3, 4), (4, 5), (5, 5), (5, 6), (6, 6), (6, 7), (7, 8), (8, 9), (10, 9)]
    ):
        texts.append(sized_resume(seed, entries, bullets, long_lines=seed % 3 == 0))
    return texts


def layout_of(text: str) -> list[Block]:
    draft, model = verified(text)
    return build_layout(draft, model)


def pdf_pages(data: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", data))


__all__ = ["corpus_texts", "layout_of", "pdf_available", "pdf_pages", "sized_resume"]
