import json

import golden_support as g
import pytest

IDS = g.case_ids()


def _snapshot(report) -> dict:  # type: ignore[no-untyped-def]
    return {
        "match_rate": report.match_rate,
        "band": report.band,
        "components": {
            c.key: [round(c.score, 4), c.applicable] for c in report.score_breakdown.components
        },
        "matched": sorted(s.canonical for s in report.skills if s.matched),
        "missing": sorted(s.canonical for s in report.skills if not s.matched),
        "checks": {c.id: c.status for c in report.checks},
    }


def test_six_cases_exist() -> None:
    assert len(IDS) == 6


@pytest.mark.parametrize("case_id", IDS)
def test_golden_expectations(case_id: str) -> None:
    exp = json.loads((g.CASES_DIR / case_id / "expected.json").read_text())
    r = g.run_case(case_id)
    lo, hi = exp["match_rate_range"]
    assert lo <= r.match_rate <= hi, f"{case_id}: {r.match_rate} not in [{lo},{hi}]"
    assert r.band == exp["band"]
    matched = {s.canonical for s in r.skills if s.matched}
    missing = {s.canonical for s in r.skills if not s.matched}
    assert set(exp["must_match"]) <= matched
    assert set(exp["must_miss"]) <= missing
    statuses = {c.id: c.status for c in r.checks}
    for cid, status in exp["checks"].items():
        assert statuses.get(cid) == status, f"{case_id}: {cid}"
    applicable = {c.key for c in r.score_breakdown.components if c.applicable}
    assert applicable == set(exp["applicable_components"])


@pytest.mark.parametrize("case_id", IDS)
def test_golden_snapshot(case_id: str, request: pytest.FixtureRequest) -> None:
    path = g.CASES_DIR / case_id / "expected.snapshot.json"
    snap = _snapshot(g.run_case(case_id))
    if request.config.getoption("--update-golden"):
        path.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n")
    assert path.exists(), "run pytest --update-golden to create snapshots"
    assert json.loads(path.read_text()) == snap


def test_contact_in_docx_header_detected() -> None:
    doc = g.load_resume("docx_header_contact")
    assert "tomas.reyes@example.com" in doc.contact.emails
