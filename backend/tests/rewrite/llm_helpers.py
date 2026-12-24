"""Fake provider and setup for the LLM rewrite tests (synthetic data, no network)."""

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from engine_helpers import JD_JAVA, RESUME, run  # noqa: E402

from app.rewrite.llm_step import LlmOutcome, apply_llm_edits  # noqa: E402


class FakeCompleter:
    """Records prompts; answers with `answer(prompt)` (str) or raises it if an exception."""

    name = "fake"
    is_local = False

    def __init__(self, answer: Any = None) -> None:
        self.answer = answer
        self.prompts: list[str] = []

    def complete(self, prompt: str, timeout_s: float | None = None, *, schema: Any = None) -> Any:
        self.prompts.append(prompt)
        out = self.answer(prompt) if callable(self.answer) else self.answer
        if isinstance(out, BaseException):
            raise out
        return out


def data_of(prompt: str) -> dict[str, Any]:
    return json.loads(prompt.split("\n\nDATA:\n", 1)[1])  # type: ignore[no-any-return]


def setup(text: str = RESUME, jd: str = JD_JAVA):  # type: ignore[no-untyped-def]
    doc, model, job, res = run(text, jd)
    assert res.ok and res.draft is not None
    return doc, model, job, res


def edits(*pairs: tuple[str, str]) -> str:
    return json.dumps({"edits": [{"item_id": i, "text": t} for i, t in pairs]})


def keep_bullet(res):  # type: ignore[no-untyped-def]
    """First editable bullet of the deterministic draft."""
    return next(i for i in res.draft.items if i.role == "bullet" and i.op == "keep")


def go(doc, model, job, res, comp) -> LlmOutcome:  # type: ignore[no-untyped-def]
    return apply_llm_edits(res, doc, model, job, comp)
