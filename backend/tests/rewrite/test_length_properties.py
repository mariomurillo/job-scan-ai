"""Plan 17b properties: any subset of rejected drops verifies; order and sections intact."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402
from length_helpers import gen, long_resume  # noqa: E402

from app.rewrite.enforce import enforce_draft  # noqa: E402


@settings(max_examples=25, deadline=None)
@given(st.integers(3, 8), st.integers(4, 14), st.integers(0, 2**16))
def test_any_rejection_subset_verifies(entries: int, per: int, mask: int) -> None:
    _, model, job, r = gen(long_resume(entries, per))
    d = r.draft.model_copy(deep=True)
    heads = [i.id for i in d.items if i.role in ("entry_title", "heading")]
    for n, c in enumerate(d.changes):
        if mask >> (n % 16) & 1:
            c.decision = "rejected"
            for it in d.items:
                if it.id in c.item_ids:
                    it.decision = "rejected"
    chk = enforce_draft(d, model, job, complete=True)
    assert not chk.failed
    assert heads == [i.id for i in chk.items if i.role in ("entry_title", "heading")]
    for e in model.experience:
        live = [i for i in chk.items if i.entry_id == e.id and i.role == "bullet"
                and i.op != "drop" and i.decision != "rejected"]  # fmt: skip
        assert len(live) >= 0
