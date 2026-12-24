"""Plan 17f verifier: report items never claim 'fixed' when the real check still fails."""

import random

import pytest
from p17_helpers import generate, long_no_address

from app.checks import REGISTRY, run_checks
from app.errors import AppError
from app.parsing import parse_resume
from app.rewrite.fit_pages import refresh
from app.rewrite.render import render_text
from app.rewrite.report_items import RULES, build_report_items, check_ids
from app.rewrite_api_schemas import RewritePatch
from app.services.rewrite_decisions import apply_patch

SHAPES = [(6, 9), (5, 8), (7, 10), (4, 12)]


def test_rules_cover_exactly_the_registry() -> None:
    assert set(check_ids()) == set(RULES) and len(RULES) == len(REGISTRY)


@pytest.mark.parametrize("shape", SHAPES)
def test_random_decisions_items_are_honest(shape: tuple[int, int]) -> None:
    doc, model, job, loc, res = generate(long_no_address(*shape))
    ids = [c.id for c in res.draft.changes if c.decision == "pending"]
    r = random.Random(sum(shape))
    checks = run_checks(doc, job)
    bad = {c.id for c in checks if c.status in ("warn", "fail")}
    for _ in range(12):
        rej = r.sample(ids, r.randint(0, len(ids)))
        acc = [c for c in ids if c not in rej]
        patch = RewritePatch.model_validate({"decisions": [
            *({"change_id": c, "decision": "rejected"} for c in rej),
            *({"change_id": c, "decision": "accepted"} for c in acc)]})  # fmt: skip
        try:
            d = apply_patch(res.draft, patch, model, job, allow_likely=False, user_location=loc)
        except AppError:
            continue
        prev = render_text(d, model, job, accepted_only=True, user_location=loc)
        length, pages = refresh(res.length, res.pages, d, model, prev, "A4")
        items = build_report_items(
            checks, d, length, pages, loc, prev,
            lambda d=d: render_text(d, model, job, accepted_only=False, user_location=loc), job,
        )  # fmt: skip
        assert {i.check_id for i in items} == bad  # never hides a warn or fail
        real = {c.id: c for c in run_checks(parse_resume(None, None, prev), job)}
        for it in items:
            if (
                it.status == "fixed"
                and it.check_id in real
                and not it.check_id.startswith(("formatting.", "searchability.file_type"))
            ):
                assert real[it.check_id].status not in ("warn", "fail"), it.check_id
            if it.status in ("proposed", "fixed"):
                assert it.change_ids or it.check_id.startswith(("formatting.", "searchability."))
