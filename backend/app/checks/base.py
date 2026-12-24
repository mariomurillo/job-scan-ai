"""Shared helpers for ATS checks."""

import json
import re
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

from app.schemas import CheckResult, JobAnalysis, ParsedDocument
from app.schemas.common import CheckGroup, CheckStatus

DATA_DIR = Path(__file__).parent / "data"
CheckFn = Callable[[ParsedDocument, JobAnalysis], CheckResult]


@cache
def load_list(name: str) -> tuple[str, ...]:
    return tuple(json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8")))


def make(
    id: str,
    title: str,
    status: CheckStatus,
    message: str,
    recommendation: str | None = None,
    affects_score: bool = False,
    **details: Any,
) -> CheckResult:
    group: CheckGroup = id.split(".", 1)[0]  # type: ignore[assignment]
    return CheckResult(
        id=id,
        group=group,
        title=title,
        status=status,
        message=message,
        recommendation=None if status == "pass" else recommendation,
        details=details,
        affects_score=affects_score,
    )


def section_text(doc: ParsedDocument, *kinds: str) -> str | None:
    """Text of the sections of the given kinds, or None if none exist."""
    parts = [doc.text[s.start : s.end] for s in doc.sections if s.kind in kinds]
    return "\n".join(parts) if parts else None


def section_or_all(doc: ParsedDocument, *kinds: str) -> str:
    found = section_text(doc, *kinds)
    return doc.text if found is None else found


_WORD = re.compile(r"[a-z0-9][a-z0-9+#.'/&-]*")


def words(text: str) -> list[str]:
    return [w.rstrip(".-'/&") for w in _WORD.findall(text.lower())]
