"""Contracts for pluggable skill extractors."""

from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel


class LlmUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0


class ExtractedSkill(BaseModel):
    name: str  # as it appears in the job description
    category: Literal["hard", "soft"]


class SkillExtractor(Protocol):
    name: str

    def extract(self, job_text: str, timeout_s: float = 8.0) -> list[ExtractedSkill]: ...


@runtime_checkable
class TextCompleter(Protocol):
    """Adapters that can answer a free-form prompt (plan 16d)."""

    name: str
    is_local: bool

    def complete(
        self, prompt: str, timeout_s: float | None = None, *, schema: dict[str, Any] | None = None
    ) -> str | None: ...
