"""Plan 19d: synthetic resumes where NOTHING must be promoted (invented data only)."""
# ruff: noqa: E501

from dataclasses import dataclass

from .resumes_promoted import EDU, EXP2, HEAD, SK

BASE = HEAD + EXP2 + EDU + SK


@dataclass(frozen=True)
class Negative:
    id: str
    text: str
    skipped: str | None = None  # expected promotion_skipped code, when one is reported


def _n(i: str, tail: str, skipped: str | None = None) -> Negative:
    return Negative(i, BASE + tail, skipped)


NEGATIVES: list[Negative] = [
    _n(
        "N_LANG_NO_BULLETS",
        "ADDITIONAL INFORMATION\nLanguages: English, Spanish\nTravel: 2019 - 2021 across Europe\n",
        "promote_skip_no_bullets",
    ),
    _n(
        "N_EDU_LIKE",
        "ADDITIONAL INFORMATION\nMaster of Science, Riverside University | 2012 - 2014\n- Graduated with distinction in computer science\n",
        "promote_skip_education_like",
    ),
    _n(
        "N_VOLUNTEER_HEADING",
        "VOLUNTEER EXPERIENCE\nCoordinator, Food Bank | 2019 - 2021\n- Organized weekly distribution drives for families\n",
    ),
    _n(
        "N_CERTIFIED",
        "ADDITIONAL INFORMATION\nCertified Scrum Trainer, Agile Institute | 2020 - 2021\n- Taught certification courses for teams\n",
        "promote_skip_education_like",
    ),
    _n(
        "N_DATES_ONLY",
        "ADDITIONAL INFORMATION\n2020 - 2022\n- Did several things during that period\n",
        "promote_skip_dates_only",
    ),
    _n(
        "N_SINGLE_DATE_LINE",
        "ADDITIONAL INFORMATION\nMoved to Austin in 2019\n- Joined the local running club\n",
    ),
    _n(
        "N_MASTER_SCIENCE",
        "OTHER\nMaster of Science in Physics | 2010 - 2012\n- Thesis on thermal transport in thin films\n",
        "promote_skip_education_like",
    ),
    _n(
        "N_PROJECTS_HEADING",
        "PROJECTS\nOpen Source Maintainer, Example Tools | 2019 - 2021\n- Maintained the release pipeline and reviewed patches\n",
    ),
    _n(
        "N_EDU_BULLETS",
        "ADDITIONAL INFORMATION\nB.S. Computer Science, Riverside University | 2005 - 2009\n- Dean's list for six semesters\n",
        "promote_skip_education_like",
    ),
    _n(
        "N_PROJECTS_DATED",
        "Projects\nPersonal Website Rebuild | 2021 - 2022\n- Rebuilt the site with a static generator\n",
    ),
    _n("N_YEAR_LINE", "Additional Information\nDriving licence since 2015\n- Clean record\n"),
]
