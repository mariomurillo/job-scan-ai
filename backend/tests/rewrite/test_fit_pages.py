"""Plan 17c2: compact density change, page target and honest statuses."""

import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import docx  # noqa: E402
from length_helpers import gen, long_resume  # noqa: E402

from app.parsing import parse_resume  # noqa: E402
from app.rewrite.enforce import enforce_draft  # noqa: E402
from app.rewrite.export import export_draft  # noqa: E402
from app.rewrite.export.density import density_of  # noqa: E402
from app.rewrite.fit_pages import pages_for  # noqa: E402
from app.rewrite.render import render_text  # noqa: E402
from app.rewrite.rescore import rescore_text  # noqa: E402


def decide(draft, cid, value):  # type: ignore[no-untyped-def]
    d = draft.model_copy(deep=True)
    for c in d.changes:
        if c.id == cid:
            c.decision = value
            for it in d.items:
                if it.id in c.item_ids:
                    it.decision = value
    return d


def test_fits_already_has_no_density() -> None:
    _, _, _, r = gen(long_resume(3, 5))
    assert r.pages.status == "in_range" and r.pages.density_change_id is None
    assert not any(c.id == "c_density" for c in r.draft.changes)


def test_density_only_then_accept_and_reject() -> None:
    _, model, job, r = gen(long_resume(9, 10, filler=False))
    assert r.pages.estimated_before == 3 and r.pages.status == "fixed"
    assert r.pages.drop_change_ids == [] and r.pages.density_change_id == "c_density"
    ch = next(c for c in r.draft.changes if c.id == "c_density")
    assert ch.decision == "pending" and ch.op == "normalize_format" and not ch.item_ids
    acc = enforce_draft(decide(r.draft, "c_density", "accepted"), model, job, complete=True)
    assert not acc.failed and density_of(acc) == "compact"
    assert pages_for(acc, model, "A4", "compact") <= 2
    rej = enforce_draft(decide(r.draft, "c_density", "rejected"), model, job, complete=True)
    assert density_of(rej) == "normal" and pages_for(rej, model, "A4", "normal") == 3


def test_density_does_not_change_score_estimate() -> None:
    _, model, job, r = gen(long_resume(9, 10, filler=False))
    a = render_text(decide(r.draft, "c_density", "accepted"), model, job, accepted_only=False)
    b = render_text(decide(r.draft, "c_density", "rejected"), model, job, accepted_only=False)
    assert a == b and rescore_text(a, job, set())[0] == rescore_text(b, job, set())[0]


def test_density_plus_drops_when_still_too_long() -> None:
    text = re.sub(
        r"Coordinated routine office logistics .*? busy periods (\w+)\.",
        r"Maintained visitor records \1.",
        long_resume(9, 12),
    )
    _, _, _, r = gen(text)
    assert r.pages.estimated_after_all == 2 and r.pages.density_change_id == "c_density"
    assert r.pages.drop_change_ids and r.length.drop_change_ids == []
    assert r.pages.status == "fixed"


def test_unfixable_keeps_every_entry() -> None:
    _, model, _, r = gen(long_resume(10, 12, filler=False))
    assert r.pages.status in ("too_long_unfixable", "partly_fixed")
    assert r.pages.estimated_after_all > 2
    for e in model.experience:
        assert any(i.entry_id == e.id and i.role == "entry_title" and i.op != "drop"
                   for i in r.draft.items)  # fmt: skip


def test_forged_density_is_rejected_and_exports_normal() -> None:
    _, model, job, r = gen(long_resume(9, 10, filler=False))
    d = decide(r.draft, "c_density", "accepted")
    next(c for c in d.changes if c.id == "c_density").after = "Tiny spacing (6 pt, 2 mm margins)"
    assert density_of(d) == "normal"
    chk = enforce_draft(d, model, job, complete=True)
    ch = next(c for c in chk.changes if c.id == "c_density")
    assert not chk.failed and ch.decision == "rejected"
    assert any(v.code == "bad_format_change" for v in chk.violations)
    assert density_of(chk) == "normal"


def test_export_normal_is_byte_identical_and_compact_differs() -> None:
    _, model, job, r = gen(long_resume(9, 10, filler=False))
    base = enforce_draft(decide(r.draft, "c_density", "rejected"), model, job, complete=True)
    a = export_draft(base, model, "docx", "x").data
    b = export_draft(base, model, "docx", "x", "A4", density_of(base)).data
    assert a == b
    acc = enforce_draft(decide(r.draft, "c_density", "accepted"), model, job, complete=True)
    c = export_draft(acc, model, "docx", "x", "A4", density_of(acc)).data
    assert c != a
    d = docx.Document(io.BytesIO(c))
    assert d.styles["Normal"].font.size.pt == 10.0
    assert d.sections[0].left_margin.mm == 12.7
    scan = parse_resume(c, "t.docx", None)
    assert scan.layout is not None


def test_letter_and_pasted_text_source_pages() -> None:
    _, _, _, r = gen(long_resume(5, 8), page_size="LETTER")
    assert r.pages.source_pages is None and r.pages.is_estimate


def test_ids_deterministic() -> None:
    a = gen(long_resume(6, 10))[3].pages
    b = gen(long_resume(6, 10))[3].pages
    assert a == b
