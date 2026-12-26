"""Plan 19b: builder, determinism, never-raises (synthetic data only)."""
# ruff: noqa: E501

from hypothesis import given, settings
from hypothesis import strategies as st
from promote_helpers import EXP, HEAD, JOB1, doc, raw_doc
from test_structure_promoted import CV_Z2

from app.rewrite import build_resume_model
from app.rewrite.builder import Builder


def test_builder_items_of_promoted_entry() -> None:
    d = doc(CV_Z2)
    m = build_resume_model(d)
    b = Builder(d, m)
    b.build_base()
    items = b.items
    mine = [i for i in items if i.entry_id == "p1"]
    assert mine and all(i.section == "experience" for i in mine)
    starts = [m.spans[i.sources[0]].start for i in items if i.sources]
    assert starts == sorted(starts)


def test_build_is_deterministic() -> None:
    a = build_resume_model(doc(CV_Z2)).model_dump_json()
    assert a == build_resume_model(doc(CV_Z2)).model_dump_json()


def test_no_promotion_without_unknown_heading() -> None:
    m = build_resume_model(doc(HEAD + EXP))
    assert [e.id for e in m.experience] == ["e1"] and m.section_overrides == {}


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.sampled_from(["Notes", "", JOB1, "- a", "Skills", "2020 - 2021", "x y z"]), max_size=14
    )
)
def test_random_docs_never_raise(lines: list[str]) -> None:
    m = build_resume_model(raw_doc("\n".join(lines)))
    assert len({e.id for e in m.experience}) == len(m.experience)
