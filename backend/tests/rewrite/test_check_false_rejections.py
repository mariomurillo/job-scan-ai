"""The checker must not reject legitimate reorderings and rephrasings."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import samples_en as en  # noqa: E402
from draft_helpers import faithful, item, job, make_model  # noqa: E402

from app.nlp.taxonomy import load_taxonomy  # noqa: E402
from app.rewrite.checker import verify_draft  # noqa: E402
from app.schemas import DraftItem  # noqa: E402

M = make_model()


def codes(d) -> set[str]:  # type: ignore[no-untyped-def]
    return {v.code for v in verify_draft(d, M, job("java"), complete=True)}


def test_all_sample_resumes_faithful_drafts_are_clean() -> None:
    for text in (en.RESUME_BULLETS, en.RESUME_TITLE_BELOW, en.RESUME_PARAGRAPHS):
        m = make_model(text)
        assert verify_draft(faithful(m), m, job("java"), complete=True) == []


def test_alias_swap_same_canonical() -> None:
    tx = load_taxonomy().skills["postgresql"]
    alias = next(a for a in tx.aliases if a.lower() not in ("postgresql",) and a.isalpha())
    d = faithful(M)
    it = item(d, M, "Built services")
    it.op, it.text = "rephrase", it.text.replace("PostgreSQL", alias)
    assert codes(d) == set()


def test_verb_form_change_same_stem() -> None:
    d = faithful(M)
    it = item(d, M, "Migrated a monolith")
    it.op, it.text = "rephrase", "Migrating a monolith to Docker and Kubernetes in 6 months."
    assert codes(d) == set()


def test_skill_reorder_within_group_and_headings() -> None:
    d = faithful(M)
    a = next(i for i in d.items if i.text == "SQL")
    b = next(i for i in d.items if i.text == "Python")
    ia, ib = d.items.index(a), d.items.index(b)
    d.items[ia], d.items[ib] = b, a
    a.op = b.op = "reorder"
    h = next(i for i in d.items if i.text == "EXPERIENCE")
    h.op, h.text = "normalize_heading", "Experience"
    assert codes(d) == set()


def test_condense_keeps_numbers_and_negations() -> None:
    d = faithful(M)
    it = item(d, M, "Built services")
    it.op, it.text = (
        "condense",
        "Built services with Spring Boot that cut latency by 35% for 2M users.",
    )
    assert codes(d) == set()
    it.text = "Built services with Spring Boot that cut latency for 2M users."  # drops 35%
    assert "condense_invalid" in codes(d)
    it.text = "Built Python services that cut latency by 35% for 2M users."  # not a subsequence
    assert "condense_invalid" in codes(d)


def test_summary_template_from_real_skills_and_headline_surface() -> None:
    d = faithful(M)
    sk = [s.id for s in M.spans.values() if s.kind == "skill_item" and s.text in ("Go", "Git")]
    d.items.append(
        DraftItem(
            id="s1", section="summary", role="summary", op="compose_summary",
            text="Experienced with Go and Git.", sources=sk, decision="accepted",
        )
    )  # fmt: skip
    title = next(s.id for s in M.spans.values() if s.kind == "entry_title" and "Senior" in s.text)
    d.items.append(
        DraftItem(
            id="h1", section="header", role="headline", op="surface",
            text="Senior Backend Engineer", sources=[title], decision="accepted",
        )
    )  # fmt: skip
    assert codes(d) == set()
