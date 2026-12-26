# ruff: noqa: E501
"""Plan 19d: shuffled headings, date ranges and bullets never crash the generator layer."""

import random

import pytest
from corpus.resumes_promoted_neg import BASE
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from promote_corpus_helpers import JOB, NEGATIVES, POSITIVES

from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.checker import verify_draft
from app.rewrite.engine import generate_draft
from app.rewrite.entry_fp import entry_fingerprint

LINES = [ln for p in [*POSITIVES, *NEGATIVES] for ln in p.text.splitlines()]
HEADS = ["ADDITIONAL INFORMATION", "Other", "PROFESSIONAL ACTIVITIES", "Experience", "Skills",
         "Education", "VOLUNTEER", "Projects", "RECENT ROLES", "Additional Information"]  # fmt: skip  # noqa: E501
RANGES = ["Jan 2022 - Present", "2015 - 2018", "01/2020 \u2013 Current", "2010", "3/2011 - 4/2012"]


def _text(seed: int) -> str:
    r = random.Random(seed)
    out: list[str] = []
    for _ in range(r.randint(20, 60)):
        k = r.random()
        if k < 0.15:
            out.append(r.choice(HEADS))
        elif k < 0.3:
            out.append(
                f"{r.choice(['Engineer', 'Globex Inc', 'Analyst, Acme'])} | {r.choice(RANGES)}"
            )
        elif k < 0.4:
            out.append("")
        else:
            out.append(r.choice(LINES))
    return "\n".join(out)


@pytest.mark.parametrize("seed", range(300))
def test_never_raises_and_drafts_verify(seed: int) -> None:
    try:
        doc = parse_resume(None, None, _text(seed) + "\n" + "word " * 70)
    except Exception as exc:  # parse errors are AppError (422), never anything else
        assert type(exc).__name__ == "AppError"
        return
    m = build_resume_model(doc)
    ids = [e.id for e in m.experience]
    assert len(ids) == len(set(ids))
    res = generate_draft(doc, m, JOB)
    if res.ok and res.draft is not None:
        assert not verify_draft(res.draft, m, JOB, complete=True)


def _promoted_block(text: str) -> tuple[str, str]:
    """(text without the Globex block, the block) for the P_ADDL_TITLE resume."""
    a = text.index("Senior Software Engineer, Globex Inc")
    return text[:a], text[a:]


@settings(max_examples=25, deadline=None, suppress_health_check=list(HealthCheck))
@given(k=st.integers(0, len(NEGATIVES) - 1))
def test_property_adding_a_negative_keeps_experience(k: int) -> None:
    base = POSITIVES[0].text.split("ADDITIONAL INFORMATION")[0]
    neg = NEGATIVES[k].text[len(BASE) :]
    a = build_resume_model(parse_resume(None, None, base)).experience
    b = build_resume_model(parse_resume(None, None, base + neg)).experience
    assert [e.id for e in a] == [e.id for e in b] == ["e1", "e2"]


def test_property_removing_promoted_block_keeps_other_fingerprints() -> None:
    full = POSITIVES[1].text
    head, _ = _promoted_block(full)
    m_full = build_resume_model(parse_resume(None, None, full))
    m_cut = build_resume_model(parse_resume(None, None, head))
    fps = {e: entry_fingerprint(m_full, e) for e in ("e1", "e2")}
    assert fps == {e: entry_fingerprint(m_cut, e) for e in ("e1", "e2")}
    assert [e.id for e in m_cut.experience] == ["e1", "e2"]
