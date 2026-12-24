import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.nlp.matcher import Matcher
from app.nlp.stem import light_stem
from app.nlp.taxonomy import load_taxonomy


@pytest.mark.parametrize(
    "a,b",
    [
        ("integrity", "integration"),
        ("excel", "excellent"),
        ("driving", "driven"),
        ("driving", "driver"),
        ("distribution", "distributed"),
        ("object", "objective"),
        ("general", "generate"),
    ],
)
def test_no_false_positive_stems(a, b):
    assert light_stem(a) != light_stem(b)


@pytest.mark.parametrize(
    "a,b",
    [("managing", "management"), ("analyzed", "analysis"), ("secure", "security")],
)
def test_positive_stems_kept(a, b):
    assert light_stem(a) == light_stem(b)


def test_product_aliases_do_not_stem_match():
    tax = load_taxonomy()
    assert "excel" in tax.exact_only
    assert not [
        m for m in tax.matcher.find("excellent excellence excelled") if m.canonical == "excel"
    ]
    assert [m.canonical for m in tax.matcher.find("Advanced Excel")] == ["excel"]
    # short brand tokens such as Go never stem-match
    assert not [m for m in tax.matcher.find("going goes gone") if m.canonical == "go"]
    m = Matcher([("brand", ["acme tool"], [])], exact_only=["brand"])
    assert m.find("acme tools") == []


def _aliases() -> list[str]:
    path = Path(__file__).parents[2] / "app/nlp/data/hard_skills.json"
    out = []
    for e in json.loads(path.read_text()):
        out += [
            a for a in e["aliases"] if len(a) >= 3 and a.isascii() and a.replace(" ", "").isalnum()
        ]
    return sorted(set(out))


@settings(max_examples=60, deadline=None)
@given(st.sampled_from(_aliases()), st.sampled_from(["", "We use ", "Expert in "]))
def test_exact_match_never_lost_to_stem_guards(alias, lead):
    """A verbatim alias always yields a match covering it, whatever the guards do."""
    text = f"{lead}{alias} daily."
    start = len(lead)
    hits = load_taxonomy().matcher.find(text)
    assert any(h.start <= start and h.end >= start + len(alias) for h in hits)
