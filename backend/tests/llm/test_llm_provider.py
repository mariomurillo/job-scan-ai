from typing import Any

import golden_support as g

from app.llm.base import ExtractedSkill
from app.services import scan_service


class _Fake:
    name = "fake"

    def extract(self, job_text: str, timeout_s: float = 8.0) -> list[ExtractedSkill]:
        return [ExtractedSkill(name="Kubernetes", category="hard")]


class _Boom:
    name = "boom"

    def extract(self, job_text: str, timeout_s: float = 8.0) -> list[ExtractedSkill]:
        raise TimeoutError("slow")


def _run(extractor: Any, case: str = "pdf_two_columns_table") -> Any:
    import uuid
    from datetime import UTC, datetime

    from app.nlp import analyze_job, normalize_text

    job = analyze_job(normalize_text(g.job_text(case)), None, None)
    record, warns = scan_service._call_extractor(extractor, "m", True, job.text)
    job = scan_service._apply_llm(job, record, warns)
    return scan_service._build_report(
        scan_id=str(uuid.uuid4()),
        created_at=datetime.now(UTC),
        resume_id="r",
        resume=g.load_resume(case),
        job=job,
        excluded=set(),
        status="saved",
        parent_scan_id=None,
        job_title=None,
        company=None,
    )


def test_extractor_failure_never_breaks_scan() -> None:
    base = g.run_case("pdf_two_columns_table")
    rep = _run(_Boom())
    assert "llm_unavailable" in rep.warnings
    assert rep.match_rate == base.match_rate


def test_fake_extractor_adds_warning_and_skills() -> None:
    assert "llm:fake" in _run(_Fake()).warnings
