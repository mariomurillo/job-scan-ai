"""Fail-closed branches of the verifier that attacks reach (plan 16g, independent verifier)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draft_helpers import faithful, item, job, make_model  # noqa: E402

from app.rewrite.checker import verify_draft  # noqa: E402
from app.schemas import AppliedImplication  # noqa: E402

M = make_model()


def codes(d, **kw) -> set[str]:  # type: ignore[no-untyped-def]
    return {v.code for v in verify_draft(d, M, job("java"), **kw)}


def test_condense_that_drops_a_negation_is_rejected() -> None:
    from draft_helpers import RESUME

    neg = "Did not break production while shipping weekly releases."
    m = make_model(RESUME.replace("Wrote automated tests with pytest.", neg))
    d = faithful(m)
    it = item(d, m, "Did not break")
    it.op, it.text = "condense", "Did break production while shipping releases."
    assert "condense_invalid" in {v.code for v in verify_draft(d, m, job("java"))}
    it.text = "Did not break production while shipping releases."
    assert "condense_invalid" not in {v.code for v in verify_draft(d, m, job("java"))}


def test_heading_rename_to_a_non_standard_heading_is_rejected() -> None:
    d = faithful(M)
    h = next(i for i in d.items if i.role == "heading")
    h.op, h.text = "normalize_heading", "My Amazing Journey"
    assert "bad_heading" in codes(d)


def test_llm_item_cannot_use_a_non_rephrase_op() -> None:
    d = faithful(M)
    it = item(d, M, "Wrote automated tests")
    it.origin, it.op = "llm", "reorder"
    assert "llm_op_not_allowed" in codes(d)


def test_implication_on_a_plain_item_is_rejected() -> None:
    d = faithful(M)
    it = item(d, M, "Wrote automated tests")
    it.implication = AppliedImplication(
        id="i1", target="java", chain=[], anchor="spring boot", anchor_spans=[],
        form="inline_paren", data_version="x",
    )  # fmt: skip
    assert "implication_wording" in codes(d)


def test_model_and_implication_version_mismatch() -> None:
    d = faithful(M)
    d.model_sha256 = "0" * 64
    d.implications_version = "1900.01-0"
    c = codes(d)
    assert {"model_mismatch", "implication_version_mismatch"} <= c
