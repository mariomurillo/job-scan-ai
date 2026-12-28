"""Structural violations: merged/moved/reordered entries discard the whole draft."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draft_helpers import faithful, item, job, make_model, span  # noqa: E402

from app.rewrite.checker import verify_draft  # noqa: E402
from app.rewrite.enforce import FAILED, enforce_draft  # noqa: E402

M = make_model()


def codes(d, **kw) -> set[str]:  # type: ignore[no-untyped-def]
    return {v.code for v in verify_draft(d, M, job("java"), **kw)}


def test_reordered_entries() -> None:
    d = faithful(M)
    e1 = [i for i in d.items if i.entry_id == "e1"]
    e2 = [i for i in d.items if i.entry_id == "e2"]
    rest = [i for i in d.items if i.entry_id not in ("e1", "e2")]
    first = [i for i in rest if i.role in ("name", "contact", "summary", "heading")][:6]
    d.items = [*first, *e2, *e1, *[i for i in rest if i not in first]]
    assert "reordered_entries" in codes(d)
    out = enforce_draft(d, M, job("java"))
    assert out.failed and out.items == [] and FAILED in {v.code for v in out.violations}


def test_bullets_reordered_within_entry_is_fine() -> None:
    d = faithful(M)
    a, b = item(d, M, "Led a team"), item(d, M, "Built services")
    ia, ib = d.items.index(a), d.items.index(b)
    d.items[ia], d.items[ib] = b, a
    for it in (a, b):
        it.op = "reorder"
    assert codes(d) == set()


def test_moved_bullet() -> None:
    d = faithful(M)
    it = item(d, M, "Migrated a monolith")
    it.entry_id = "e1"
    assert "moved_bullet" in codes(d)
    assert enforce_draft(d, M, job("java")).failed


def test_merged_entries_company_of_other_entry() -> None:
    d = faithful(M)
    it = item(d, M, "Orbit Systems")
    it.sources = [span(M, "Lumen Works")]
    it.text = "Lumen Works"
    assert "merged_entries" in codes(d)


def test_duplicated_and_missing_entry() -> None:
    d = faithful(M)
    d.items = [i for i in d.items if i.entry_id != "e2"]
    assert "missing_entry" in codes(d)
    d = faithful(M)
    d.items += [i.model_copy(update={"id": i.id + "x"}) for i in d.items if i.entry_id == "e1"]
    assert "duplicated_entry" in codes(d)


def test_forbidden_drops() -> None:
    d = faithful(M)
    for needle in ("Orbit Systems", "Jan 2020", "B.S. Computer"):
        d.dropped = [span(M, needle)]
        assert "forbidden_drop" in codes(d)


def test_bullet_drop_is_allowed_when_listed() -> None:
    d = faithful(M)
    it = item(d, M, "Wrote automated")
    it.op, it.text = "drop", ""
    d.dropped = [span(M, "Wrote automated")]
    assert codes(d, complete=True) == set()
    d.dropped = []
    assert "unaccounted_span" not in codes(d)  # still covered by the item sources


def test_contact_and_name_only_keep() -> None:
    d = faithful(M)
    it = item(d, M, "alex.sample")
    it.op, it.text = "rephrase", "alex.sample@example.com"
    assert "contact_modified" in codes(d)


def test_user_fact_reserved_and_unknown_source() -> None:
    d = faithful(M)
    it = item(d, M, "Wrote automated")
    it.op = "user_fact"
    assert "user_fact_unsupported" in codes(d)
    d = faithful(M)
    item(d, M, "Wrote automated").sources = ["s999"]
    assert "unknown_source" in codes(d)
    d = faithful(M)
    item(d, M, "Wrote automated").sources = []
    assert "missing_source" in codes(d)


def test_missing_bullet_is_an_unaccounted_span_in_complete_mode() -> None:
    d = faithful(M)
    gone = item(d, M, "Wrote automated tests")
    d.items.remove(gone)
    assert "unaccounted_span" not in codes(d)
    assert "unaccounted_span" in codes(d, complete=True)


def test_entry_tech_stack_and_skill_group_label_protected() -> None:
    cv = (
        "Alex Sample\nalex@example.com\n\n"
        "EXPERIENCE\n"
        "Senior Engineer, Orbit Systems, Jan 2022 - Present\n"
        "Technologies: Java, Spring Boot, PostgreSQL\n"
        "- Built distributed payment services.\n"
        "Backend Developer, Lumen Works, 2019 - 2021\n"
        "- Wrote automated tests with pytest.\n\n"
        "SKILLS\n"
        "Languages: Java, Python\n"
    )
    m = make_model(cv)
    base = faithful(m)
    assert verify_draft(base, m, job("java"), complete=True) == []

    # 1. entry_tech_stack cannot be dropped
    d1 = faithful(m)
    ts = item(d1, m, "Java, Spring Boot")
    ts.op, ts.text = "drop", ""
    d1.dropped = list(ts.sources)
    assert "forbidden_drop" in {v.code for v in verify_draft(d1, m, job("java"), complete=True)}

    # 2. entry_tech_stack cannot move across entries
    d2 = faithful(m)
    item(d2, m, "Java, Spring Boot").entry_id = "e2"
    assert {v.code for v in verify_draft(d2, m, job("java"), complete=True)} & {
        "merged_entries",
        "reordered_entries",
    }

    # 3. skill_group_label cannot be dropped
    d3 = faithful(m)
    lbl = item(d3, m, "Languages")
    lbl.op, lbl.text = "drop", ""
    d3.dropped = list(lbl.sources)
    assert "forbidden_drop" in {v.code for v in verify_draft(d3, m, job("java"), complete=True)}
