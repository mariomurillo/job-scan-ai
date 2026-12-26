"""Plan 19d: synthetic resumes whose current job sits under a non-standard heading.

Invented people and companies only (Jane Roe, Globex Inc, example.com). Never real data.
"""
# ruff: noqa: E501

from dataclasses import dataclass

HEAD = (
    "Jane Roe\njane.roe@example.com | Austin, TX\n\nSUMMARY\n"
    "Backend engineer with ten years of experience building reliable services, mentoring "
    "teammates and improving release processes across several product teams and domains. "
    "Comfortable owning projects from the first design discussion through production support, "
    "writing clear documentation, reviewing code carefully, and working with product managers, "
    "designers and support engineers to solve customer problems quickly and without drama. "
    "Enjoys teaching, pairing with newer colleagues and turning messy processes into simple, "
    "repeatable checklists that teams actually follow every week of the year, in plain language.\n\n"
)
EXP2 = (
    "EXPERIENCE\nSoftware Engineer, Acme Corp | 2018 - 2021\n"
    "- Built Java APIs used by many internal teams and customers\n"
    "- Ran the on-call rotation and wrote the incident runbooks for the team\n"
    "- Reduced nightly batch time by 30% with SQL tuning and better indexes\n\n"
    "Junior Developer, Initech LLC | 2015 - 2018\n"
    "- Wrote unit tests and fixed defects in the billing module of the product\n"
    "- Automated releases with Docker and shell scripts for the whole department\n"
    "- Documented the deployment steps for new hires joining the department\n\n"
)
EDU = "EDUCATION\nB.S. Computer Science, Riverside University, 2009\n\n"
SK = "SKILLS\nPython, Java, SQL, Docker, Git\n\n"
CUR = "Senior Software Engineer, Globex Inc | Jan 2022 - Present\n- Led the platform team through a cloud migration\n- Shipped the billing service used by every customer\n"
CUR3 = "Senior Software Engineer\nGlobex Inc\nJan 2022 - Present\n- Led the platform team through a cloud migration\n- Shipped the billing service used by every customer\n"


@dataclass(frozen=True)
class Positive:
    id: str
    text: str
    promoted: list[str]  # expected promoted entry ids
    company: str = "Globex Inc"
    bullets: int = 2
    position: str = "last"  # where the promoted entry sits among the entries


def _p(i: str, text: str, promoted: list[str], **kw) -> Positive:  # type: ignore[no-untyped-def]
    return Positive(i, text, promoted, **kw)


POSITIVES: list[Positive] = [
    _p(
        "P_ADDL_UPPER",
        HEAD + EXP2 + EDU + SK + "ADDITIONAL INFORMATION\nLanguages: English, Spanish\n" + CUR,
        ["p1"],
    ),
    _p(
        "P_ADDL_TITLE",
        HEAD + EXP2 + EDU + SK + "Additional Information\nLanguages: English, Spanish\n" + CUR,
        ["p1"],
    ),
    _p("P_OTHER_AFTER_EDU", HEAD + EXP2 + SK + EDU + "Other\n" + CUR3, ["p1"]),
    _p(
        "P_PROF_ACTIVITIES",
        HEAD + "PROFESSIONAL ACTIVITIES\n" + CUR + "\n" + EXP2 + EDU + SK,
        ["p1"],
        position="first",
    ),
    _p(
        "P_TWO_JOBS",
        HEAD
        + EXP2
        + EDU
        + SK
        + "CAREER HIGHLIGHTS\n"
        + CUR
        + "\nResearch Assistant, State University | 2012 - 2014\n- Ran experiments for the physics group every semester\n- Presented the results at two regional student conferences\n",
        ["p1", "p2"],
    ),
    _p(
        "P_ONLY_PROMOTED",
        HEAD
        + "RECENT ROLES\n"
        + CUR
        + "- Coached four junior engineers and ran the weekly architecture review for the group\n- Wrote the migration plan and the rollback checklist for every database change\n\nSoftware Engineer, Acme Corp | 2018 - 2021\n- Built Java APIs used by many internal teams and customers\n- Ran the on-call rotation and wrote incident runbooks\n\nJunior Developer, Initech LLC | 2015 - 2018\n- Wrote unit tests and fixed defects in the billing module\n- Automated releases with Docker and shell scripts\n\n"
        + EDU
        + SK,
        ["p1", "p2", "p3"],
        bullets=4,
        position="first",
    ),
    _p(
        "P_NO_TITLE_WORD",
        HEAD
        + EXP2
        + EDU
        + SK
        + "ADDITIONAL INFORMATION\nGlobex Inc | 2020 - 2022\n- Led the platform team through a cloud migration\n- Shipped the billing service used by every customer\n",
        ["p1"],
    ),
    _p(
        "P_MMYYYY",
        HEAD
        + EXP2
        + EDU
        + SK
        + "ADDITIONAL INFORMATION\nSenior Software Engineer, Globex Inc | 01/2022 \u2013 Current\n\u2022 Led the platform team through a cloud migration\n\u2022 Shipped the billing service used by every customer\n",
        ["p1"],
    ),
]
