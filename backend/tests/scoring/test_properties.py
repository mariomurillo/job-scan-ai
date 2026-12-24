from hypothesis import given, settings
from hypothesis import strategies as st

from app.scoring import compute_match_rate

from .helpers import job, sm

cats = st.sampled_from(["hard", "soft", "other"])
imp = st.floats(0.5, 1.0)
cred = st.sampled_from([0.0, 0.85, 0.8333, 1.0])
spec = st.lists(st.tuples(cats, imp, cred), min_size=1, max_size=12)


def build(items, excl=frozenset()):  # type: ignore[no-untyped-def]
    return [sm(f"s{i}", c, w, cr, excluded=i in excl) for i, (c, w, cr) in enumerate(items)]


@settings(max_examples=100, deadline=None)
@given(spec, st.data())
def test_monotonic(items, data):  # type: ignore[no-untyped-def]
    i = data.draw(st.integers(0, len(items) - 1))
    better = list(items)
    better[i] = (items[i][0], items[i][1], 1.0)
    lo = compute_match_rate(build(items), [], job())[0]
    hi = compute_match_rate(build(better), [], job())[0]
    assert hi >= lo


@settings(max_examples=100, deadline=None)
@given(spec, st.data())
def test_exclusion(items, data):  # type: ignore[no-untyped-def]
    i = data.draw(st.integers(0, len(items) - 1))
    base = compute_match_rate(build(items), [], job())[0]
    after = compute_match_rate(build(items, {i}), [], job())[0]
    if items[i][2] == 0.0:
        assert after >= base
    if items[i][2] == 1.0:
        assert after <= base
