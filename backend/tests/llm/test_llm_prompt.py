import json

import pytest

from app.llm.errors import ProviderError
from app.llm.prompt import MAX_JD_CHARS, PROMPT, build_prompt, parse_skills


def _body(n: int) -> str:
    return json.dumps({"skills": [{"name": f"s{i}", "category": "hard"} for i in range(n)]})


def test_valid_and_category_normalized() -> None:
    out = parse_skills('{"skills":[{"name":"dbt","category":"Hard"}]}')
    assert out[0].category == "hard"


def test_limit_100() -> None:
    assert len(parse_skills(_body(100))) == 100
    with pytest.raises(ProviderError) as e:
        parse_skills(_body(150))
    assert e.value.code == "invalid_response"


@pytest.mark.parametrize(
    "text",
    [
        '```json\n{"skills":[]}\n```',
        "   ",
        "",
        None,
        "[]",
        '{"skills":"x"}',
        '{"skills":[1]}',
        '{"skills":[{"name":"a","category":"other"}]}',
    ],
)
def test_invalid(text: str | None) -> None:
    with pytest.raises(ProviderError) as e:
        parse_skills(text)
    assert e.value.code == "invalid_response"


def test_prompt_truncates_and_mentions_json() -> None:
    p = build_prompt("x" * 50_000)
    assert len(p) == len(PROMPT) + MAX_JD_CHARS
    assert "JSON" in PROMPT
