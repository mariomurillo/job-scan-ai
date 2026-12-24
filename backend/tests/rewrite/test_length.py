"""Plan 17b: deterministic word-count condensation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from length_helpers import FILLER, gen, long_resume  # noqa: E402

from app.parsing import parse_resume  # noqa: E402
from app.rewrite.config import MAX_LENGTH_DROPS  # noqa: E402
from app.rewrite.enforce import enforce_draft  # noqa: E402
from app.rewrite.render import render_text  # noqa: E402


def drops(res):  # type: ignore[no-untyped-def]
    return [c for c in res.draft.changes if c.op == "drop" and c.id.startswith("c_drop_")]


def test_in_range_resume_gets_no_drops() -> None:
    _, _, _, r = gen(long_resume(5, 8))
    assert r.ok and r.length.status == "ok" and not drops(r) and not r.draft.dropped


def test_filler_is_dropped_pending_and_fixed() -> None:
    doc, _, _, r = gen(long_resume(6, 10))
    assert doc.word_count > 1000
    assert r.length.status == "fixed" and r.length.words_after_all <= 1000
    assert drops(r) and all(c.decision == "pending" for c in drops(r))
    assert r.length.drop_change_ids == [c.id for c in drops(r) if c.id in r.length.drop_change_ids]


def test_relevant_bullets_are_never_dropped() -> None:
    text = long_resume(8, 10, filler=False)
    doc, _, _, r = gen(text)
    assert doc.word_count > 1000
    assert r.length.status == "too_long_unfixable" and not drops(r)


def test_minimum_two_bullets_cap_and_entries_kept() -> None:
    _, model, _, r = gen(long_resume(8, 14))
    assert len(drops(r)) <= MAX_LENGTH_DROPS and r.length.status == "partly_fixed"
    for e in model.experience:
        live = [i for i in r.draft.items if i.entry_id == e.id and i.role == "bullet"
                and i.op != "drop"]  # fmt: skip
        assert len(live) >= 2
        assert any(i.role == "entry_title" and i.op != "drop" for i in r.draft.items
                   if i.entry_id == e.id)  # fmt: skip


def test_order_oldest_first_recent_entries_last() -> None:
    _, model, _, r = gen(long_resume(6, 10))
    by_item = {i.id: i for i in r.draft.items}
    ents = [e.id for e in model.experience]
    order = [ents.index(by_item[c.item_ids[0]].entry_id) for c in drops(r)]
    assert order == sorted(order, reverse=True)
    assert all(o >= 2 for o in order)  # the two most recent entries stay untouched here
    first_of_entry = [c for c in drops(r) if by_item[c.item_ids[0]].entry_id == ents[-1]]
    ids = [int(c.item_ids[0][1:]) for c in first_of_entry]
    assert ids == sorted(ids, reverse=True)  # last bullet first


def test_exact_duplicates_dropped_first() -> None:
    text = long_resume(6, 10)
    lines = text.split("\n")
    i = next(n for n, ln in enumerate(lines) if ln.startswith("- ") and "Built Java" in ln)
    lines.insert(i + 1, lines[i])
    _, _, _, r = gen("\n".join(lines))
    first = drops(r)[0]
    assert first.reason.startswith("This bullet repeats")


def test_reject_restores_bullet_and_raises_words() -> None:
    doc, model, job, r = gen(long_resume(6, 10))
    d = r.draft.model_copy(deep=True)
    victim = drops(r)[0]
    for c in d.changes:
        if c.id == victim.id:
            c.decision = "rejected"
            for it in d.items:
                if it.id in c.item_ids:
                    it.decision = "rejected"
    chk = enforce_draft(d, model, job, complete=True)
    assert not chk.failed
    txt = render_text(chk, model, job, accepted_only=False)
    assert victim.before in txt


def test_rejecting_every_drop_never_fails() -> None:
    _, model, job, r = gen(long_resume(8, 14))
    d = r.draft.model_copy(deep=True)
    for c in d.changes:
        c.decision = "rejected"
    for it in d.items:
        it.decision = "rejected"
    assert not enforce_draft(d, model, job, complete=True).failed


def test_shown_words_equal_rescan_count() -> None:
    doc, model, job, r = gen(long_resume(6, 10))
    txt = render_text(r.draft, model, job, accepted_only=False)
    assert parse_resume(None, None, txt).word_count == r.length.words_after_all
    acc = render_text(r.draft, model, job, accepted_only=True)
    assert parse_resume(None, None, acc).word_count == r.length.words_after_accepted
    assert r.length.words_before == doc.word_count


def test_too_short_only_informs() -> None:
    _, _, _, r = gen(long_resume(2, 4))
    assert r.length.status == "too_short_info" and not drops(r)


def test_deterministic_and_fit_length_off() -> None:
    a = gen(long_resume(6, 10))[3]
    b = gen(long_resume(6, 10))[3]
    assert a.draft.model_dump() == b.draft.model_dump()
    off = gen(long_resume(6, 10), fit_length=False)[3]
    assert off.length is None and off.pages is None and not drops(off)
    assert FILLER  # keep the import used
