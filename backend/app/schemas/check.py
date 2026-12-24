from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import CheckGroup, CheckStatus


class CheckResult(BaseModel):
    id: str
    group: CheckGroup
    title: str
    status: CheckStatus
    message: str
    recommendation: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    affects_score: bool = False
