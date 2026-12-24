"""Helpers for the user-location tests (synthetic data only)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draft_helpers import RESUME  # noqa: E402
from engine_helpers import JD_JAVA, run  # noqa: E402

from app.rewrite.engine import generate_draft  # noqa: E402
from app.rewrite.user_location import validate_location  # noqa: E402
from app.schemas import UserLocationIn  # noqa: E402

NOW = "2026-01-01T00:00:00Z"
NO_ADDR = RESUME.replace(" | Denver, CO", "")
DOC, MODEL, JOB, BASE = run(NO_ADDR, JD_JAVA)


def lin(city: str = "Austin", region: str = "TX", attested: bool = True) -> UserLocationIn:
    return UserLocationIn(city=city, region=region, attested=attested)


def loc(city: str = "Austin", region: str = "TX"):  # type: ignore[no-untyped-def]
    return validate_location(lin(city, region), DOC, NOW)


def gen(location=None):  # type: ignore[no-untyped-def]
    return generate_draft(DOC, MODEL, JOB, user_location=location)
