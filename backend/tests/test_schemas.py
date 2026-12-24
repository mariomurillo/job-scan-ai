import json
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from app.schemas import CheckResult, JobAnalysis, ParsedDocument, ScanReport, SkillMatch

FIX = Path(__file__).parent / "fixtures" / "contracts"
CASES: list[tuple[str, type[BaseModel]]] = [
    ("parsed_document", ParsedDocument),
    ("job_analysis", JobAnalysis),
    ("skill_match", SkillMatch),
    ("check_result", CheckResult),
    ("scan_report", ScanReport),
]


@pytest.mark.parametrize(("name", "model"), CASES)
def test_contract_examples_validate(name: str, model: type[BaseModel]) -> None:
    data = json.loads((FIX / f"{name}.json").read_text())
    obj = model.model_validate(data)
    assert obj.model_dump(mode="json", exclude_none=False) is not None


def test_invalid_status_fails() -> None:
    data = json.loads((FIX / "check_result.json").read_text())
    data["status"] = "bogus"
    with pytest.raises(ValidationError):
        CheckResult.model_validate(data)
