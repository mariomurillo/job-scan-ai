"""Plan 19b: promoted jobs in the ResumeModel (synthetic data only)."""
# ruff: noqa: E501

import json

from promote_helpers import EXP, HEAD, JOB1, JOB2, doc

from app.rewrite import build_resume_model
from app.rewrite.entry_fp import entry_fingerprint
from app.schemas import ResumeModel

SKILLS = "Skills\nPython, Java\n\n"
AI = "Additional Information\nLanguages: English\n" + JOB1 + "- Shipped the billing service\n"
CV_Z2 = HEAD + EXP + SKILLS + AI


def model(text: str, columns: int = 1) -> ResumeModel:
    return build_resume_model(doc(text, columns))


def texts(m: ResumeModel, ids: list[str]) -> list[str]:
    return [m.spans[i].text for i in ids]


def test_z2_case() -> None:
    m = model(CV_Z2)
    assert [e.id for e in m.experience] == ["e1", "p1"]
    p1 = m.experience[1]
    assert p1.promoted and p1.title and p1.company and p1.dates and len(p1.bullets) == 2
    assert texts(m, m.skills) == ["Python", "Java"]
    assert [(h, texts(m, ids)) for h, ids in m.other] == [
        ("Additional Information", ["Languages: English"])
    ]
    assert m.model_version == 2 and m.promotion_skipped == []


def test_z1_case() -> None:
    m = model(HEAD + EXP + "CAREER HIGHLIGHTS\n" + JOB1 + JOB2)
    assert [e.id for e in m.experience] == ["e1", "p1", "p2"]
    assert all(m.section_overrides[s] == "experience" for s in m.experience[1].bullets)


def test_two_promoted_ids() -> None:
    m = model(
        HEAD + EXP + SKILLS + "Additional Information\nLanguages: English\n\n" + JOB1 + "\n" + JOB2
    )
    assert [e.id for e in m.experience] == ["e1", "p1", "p2"]


def test_promoted_before_experience_keeps_position() -> None:
    m = model(
        HEAD
        + "CAREER HIGHLIGHTS\n"
        + JOB1
        + "\n"
        + EXP.replace("Senior Engineer", "Engineer")
        + "Worked on stuff for the team here.\n"
    )
    pos = [m.spans[e.dates].start for e in m.experience if e.dates]
    assert pos == sorted(pos)
    assert m.experience[0].promoted


def test_two_experience_sections_unique_ids() -> None:
    t = HEAD + EXP + "Experience\nStaff Engineer, Zenith Labs | 2010 - 2011\n- Planned releases\n"
    ids = [e.id for e in model(t).experience]
    assert ids == ["e1", "e2"] and len(set(ids)) == len(ids)


def test_fingerprint_unchanged_by_promoted_block() -> None:
    a, b = model(HEAD + EXP + SKILLS), model(CV_Z2)
    fa = [entry_fingerprint(a, e) for e in a.experience]
    fb = [entry_fingerprint(b, e) for e in b.experience if not e.promoted]
    assert fa == fb


def test_old_model_json_loads_as_version_1() -> None:
    d = json.loads(model(CV_Z2).model_dump_json())
    for k in ("model_version", "section_overrides", "promotion_skipped"):
        d.pop(k)
    for e in d["experience"]:
        e.pop("promoted")
    old = ResumeModel.model_validate(d)
    assert old.model_version == 1 and old.section_overrides == {}
    assert not any(e.promoted for e in old.experience)


def test_spans_disjoint_and_ids_unique() -> None:
    m = model(CV_Z2)
    sp = sorted(m.spans.values(), key=lambda s: s.start)
    assert all(a.end <= b.start for a, b in zip(sp, sp[1:], strict=False))
