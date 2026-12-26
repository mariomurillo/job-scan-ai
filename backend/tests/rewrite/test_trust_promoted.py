"""Plan 19b2: trust gate with promoted jobs (synthetic data only)."""
# ruff: noqa: E501

from corpus import CASES
from promote_helpers import EXP, HEAD, JOB1, JOB2, doc

from app.parsing import parse_resume
from app.rewrite import assess_trust, build_resume_model

CAREER = (
    HEAD
    + "CAREER HIGHLIGHTS\n"
    + JOB1
    + "\n"
    + JOB2
    + "\n"
    + "Plain filler sentence about teamwork and delivery. " * 12
    + "\n"
)


def trust(text: str):  # type: ignore[no-untyped-def]
    d = doc(text)
    return assess_trust(d, build_resume_model(d))


def codes(items) -> list[str]:  # type: ignore[no-untyped-def]
    return [i.code for i in items]


def test_all_history_under_unknown_heading_is_ok() -> None:
    t = trust(CAREER)
    assert "no_experience_section" not in codes(t.blockers)
    assert "experience_in_wrong_section" not in codes(t.blockers)
    assert "experience_promoted" in codes(t.warnings)


def test_vetoed_blocks_still_block_and_warn() -> None:
    vetoed = "".join(
        f"Volunteer Lead {n}, Food Bank | {2000 + n} - {2001 + n}\n- Packed boxes for families\n- Trained new helpers\n\n"
        for n in range(4)
    )
    t = trust(HEAD + "CAREER HIGHLIGHTS\n" + vetoed)
    assert "experience_promoted" not in codes(t.warnings)
    assert "experience_not_promoted" in codes(t.warnings)
    assert {"experience_in_wrong_section", "no_experience_section"} & set(codes(t.blockers))


def test_promoted_without_company_counts_unclear() -> None:
    d = doc(HEAD + EXP + "Additional Information\nLanguages: English\n\n" + JOB1)
    m = build_resume_model(d)
    for e in m.experience:
        e.company = None
        e.title = None
    assert "entry_fields_unclear" in codes(assess_trust(d, m).warnings)


def test_corpus_trust_has_no_new_warnings() -> None:
    for c in CASES:
        d = parse_resume(c.data, c.filename, c.text)
        t = assess_trust(d, build_resume_model(d))
        assert not {"experience_promoted"} & set(codes(t.warnings)), c.id
