"""Property: user text only ever lives in origin == 'user' items (plan 16c2, criterion 4)."""

from hypothesis import given, settings
from hypothesis import strategies as st
from uf_helpers import BASE, JOB, MODEL, NOW, fin, gen

from app.rewrite.user_facts import validate_fact

_OPTIONS = [
    dict(target="skills", statement=None, canonical="aws"),
    dict(target="skills", statement=None, canonical="terraform"),
    dict(canonical="terraform"),
    dict(canonical="aws", statement="Deployed the platform services on AWS for every release."),
]


@settings(max_examples=25, deadline=None)
@given(st.sets(st.integers(0, len(_OPTIONS) - 1)))
def test_user_text_only_in_user_items(picks: set[int]) -> None:
    facts: list = []  # type: ignore[type-arg]
    for n in sorted(picks):
        inp = fin(**_OPTIONS[n])
        if inp.canonical in {f.canonical for f in facts}:  # one fact per skill (plan 18b2)
            continue
        facts.append(validate_fact(inp, BASE.draft, MODEL, JOB, facts, NOW))
    res = gen(facts)
    assert res.ok and res.draft is not None
    texts = {f.statement or "" for f in facts if f.statement}
    for it in res.draft.items:
        assert (it.op == "user_fact") == (it.origin == "user") == bool(it.user_fact_id)
        if it.origin != "user":
            assert it.text not in texts
    assert len([i for i in res.draft.items if i.op == "user_fact"]) == len(facts)
