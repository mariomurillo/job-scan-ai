"""Honesty messages and parity of the re-score with a real scan (plan 16c)."""

import uuid
from datetime import UTC, datetime

import pytest
from engine_helpers import JD_JAVA, RESUME, run

from app.rewrite.explain import DISCLAIMER, code_for, message_for
from app.rewrite.rescore import score_document
from app.services.scan_service import _build_report


@pytest.mark.parametrize(
    ("before", "after", "code"),
    [(80, 90, "already_high"), (60, 65, "improved"), (60, 63, "small_gain"),
     (60, 60, "no_gain"), (60, 58, "no_gain"), (40, 45, "improved"), (40, 44, "small_gain")],
)  # fmt: skip
def test_message_codes(before: int, after: int, code: str) -> None:
    assert code_for(before, after) == code
    assert DISCLAIMER in message_for(code, before, after, ["Terraform"])


def test_before_equals_a_real_scan_and_after_uses_same_functions() -> None:
    doc, model, job, res = run(RESUME, JD_JAVA)
    rate, _, _ = score_document(doc, job, set())
    report = _build_report(
        scan_id=str(uuid.uuid4()), created_at=datetime.now(UTC), resume_id="r", resume=doc,
        job=job, excluded=set(), status="saved", parent_scan_id=None, job_title=None,
        company=None,
    )  # fmt: skip
    assert res.scores is not None
    assert res.scores.before == rate == report.match_rate
    assert res.scores.after_accepted <= res.scores.after_all
    assert "java" in res.scores.gained_implied
