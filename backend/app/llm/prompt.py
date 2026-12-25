"""Shared prompt, output schema and strict parsing of provider answers."""

import json
from typing import Any

from pydantic import ValidationError

from app.llm.base import ExtractedSkill
from app.llm.errors import ProviderError

MAX_JD_CHARS = 12_000
MAX_OUTPUT_TOKENS = 8192
MAX_SKILLS = 100

PROMPT = (
    "Extract professional skills from this job description. "
    'Respond ONLY with JSON: {"skills":[{"name":"exact skill name","category":"hard or soft"}]}. '
    "Each skill name must be exactly as written in the text. "
    "Hard skills = technical/tools (Java, SQL, etc.). Soft skills = interpersonal (leadership, communication).\n\n"
    "Job description:\n"
)

SKILLS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "skills": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "category": {"type": "string", "enum": ["hard", "soft"]},
                },
                "required": ["name", "category"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["skills"],
    "additionalProperties": False,
}


def build_prompt(job_text: str) -> str:
    return PROMPT + job_text[:MAX_JD_CHARS]


def parse_skills(text: str | None) -> list[ExtractedSkill]:
    import logging
    logger = logging.getLogger("resumatch.llm.debug")
    logger.debug(f"[LLM DEBUG] parse_skills called with text type: {type(text)}, length: {len(text) if text else 0}")
    if text is not None and len(text) < 200:
        logger.debug(f"[LLM DEBUG] parse_skills short text: {text}")
    if not isinstance(text, str) or not text.strip():
        logger.warning("[LLM DEBUG] parse_skills received invalid text")
        raise ProviderError("invalid_response")
    try:
        data = json.loads(text)
        logger.debug(f"[LLM DEBUG] JSON parsed, data keys: {list(data.keys()) if isinstance(data, dict) else 'Not a dict'}")
        items = data["skills"]
        if not isinstance(items, list) or len(items) > MAX_SKILLS:
            logger.warning(f"[LLM DEBUG] Invalid skills list: {type(items)}, length: {len(items) if isinstance(items, list) else 'Not a list'}")
            raise ValueError("bad skills list")
        out: list[ExtractedSkill] = []
        for item in items:
            if not isinstance(item, dict):
                logger.warning(f"[LLM DEBUG] Invalid item in skills list: {type(item)}")
                raise ValueError("bad item")
            cat = item.get("category")
            if isinstance(cat, str):
                item = {**item, "category": cat.strip().lower()}
            out.append(ExtractedSkill.model_validate(item))
        logger.info(f"[LLM DEBUG] parse_skills succeeded, returning {len(out)} skills")
        return out
    except (ValueError, KeyError, TypeError, ValidationError) as exc:
        logger.error(f"[LLM DEBUG] parse_skills failed: {type(exc).__name__}: {exc}. Text preview: {text[:200] if text else 'None'}")
        raise ProviderError("invalid_response") from exc
