"""Synthetic long resumes for the length and page tests (no real data)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from engine_helpers import JD_JAVA, run  # noqa: E402

from app.rewrite.types import RewriteOptions  # noqa: E402

FILLER = (
    "Coordinated routine office logistics with the facilities group and kept the shared "
    "calendar tidy for every visiting team member during busy periods {w}."
)
SKILLFUL = "Built Java services with Docker for {n} internal teams, cutting release time by 30%."
TITLES = ["Engineer", "Analyst", "Lead", "Consultant", "Developer", "Planner"]


def _word(n: int) -> str:
    return "".join(chr(97 + int(c)) for c in str(n * 7919))


def long_resume(entries: int = 5, per: int = 8, filler: bool = True, extra: str = "") -> str:
    out = ["Sky Tester", "sky.tester@example.com | Austin, TX", "", "SUMMARY",
           "Engineer focused on reliable delivery.", "", "EXPERIENCE"]  # fmt: skip
    year = 2024
    n = 0
    for e in range(entries):
        out.append(f"{TITLES[e % 6]}, Company {e + 1} Systems, {year - 2} - {year}")
        for k in range(per):
            n += 1
            tpl = FILLER if filler and k >= 2 else SKILLFUL
            out.append("- " + tpl.format(n=n * 7919, w=_word(n)))
        year -= 3
    out += ["", "EDUCATION", "B.S. Computer Science, Riverside University, 2001", "",
            "SKILLS", "Languages: Java, SQL, Docker"]  # fmt: skip
    return "\n".join(out) + extra + "\n"


def gen(text: str, **kw):  # type: ignore[no-untyped-def]
    return run(text, JD_JAVA, RewriteOptions(**kw))
