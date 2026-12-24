"""User-confirmed location: validation, engine placement, parser round-trip (plan 17a)."""

import pytest
from draft_helpers import RESUME
from loc_helpers import BASE, DOC, JOB, MODEL, NOW, gen, lin, loc

from app.errors import AppError
from app.parsing import parse_resume
from app.parsing.contact import COUNTRIES
from app.rewrite.enforce import enforce_draft
from app.rewrite.render import render_text
from app.rewrite.user_location import location_text, validate_location


def code(inp, doc=DOC) -> tuple[str, int]:  # type: ignore[no-untyped-def]
    with pytest.raises(AppError) as e:
        validate_location(inp, doc, NOW)
    return e.value.code, e.value.status


@pytest.mark.parametrize(
    ("city", "region", "text"),
    [("Bogota", "Colombia", "Bogota, Colombia"), ("Austin", "TX", "Austin, TX"),
     ("St. John's", "Canada", "St. John's, Canada"),
     ("  Salt   Lake City ", "ut", "Salt Lake City, UT"),
     ("Lima", "peru", "Lima, Peru")],
)  # fmt: skip
def test_valid(city: str, region: str, text: str) -> None:
    assert location_text(validate_location(lin(city, region), DOC, NOW)) == text


@pytest.mark.parametrize(
    ("city", "region", "expected"),
    [("Calle 5", "TX", "location_format"), ("A", "TX", "location_format"),
     ("A" * 41, "TX", "location_format"), ("austin", "TX", "location_format"),
     ("Austin", "Narnia", "location_format"), ("Austin", "T", "location_format"),
     ("Austin", "TXX", "location_format"), ("Mx@a.com", "TX", "location_format"),
     ("Http", "TX", "location_not_allowed"), ("Austin\u200b", "TX", "location_not_allowed"),
     ("Austin", "T\u202eX", "location_not_allowed"), ("Aus\ntin", "TX", "location_not_allowed"),
     ("Mu\u00f1oz", "TX", "location_format"), ("Austin", "Col\u00f3mbia", "location_format")],
)  # fmt: skip
def test_invalid(city: str, region: str, expected: str) -> None:
    assert code(lin(city, region)) == (expected, 422)


def test_not_attested_and_already_has_address() -> None:
    assert code(lin(attested=False)) == ("location_not_attested", 422)
    has = parse_resume(None, None, RESUME)
    assert code(lin(), has) == ("location_not_needed", 409)


def test_errors_never_echo_the_value() -> None:
    with pytest.raises(AppError) as e:
        validate_location(lin("Secretville 99", "TX"), DOC, NOW)
    assert "Secretville" not in e.value.message and not e.value.details


def test_zero_location_is_byte_identical() -> None:
    assert gen(None).model_dump_json() == BASE.model_dump_json()


def test_one_accepted_item_after_contact_and_enforce_passes() -> None:
    res = gen(loc())
    assert res.ok and res.draft is not None
    its = res.draft.items
    mine = [i for i in its if i.op == "user_contact"]
    assert len(mine) == 1 and mine[0].origin == "user" and mine[0].decision == "accepted"
    last_contact = [i for i in its if i.role == "contact" and i.op != "user_contact"][-1]
    assert its.index(mine[0]) == its.index(last_contact) + 1
    ch = next(c for c in res.draft.changes if c.id == "c_location")
    assert ch.decision == "accepted" and ch.after == "Austin, TX"
    out = enforce_draft(res.draft, MODEL, JOB, complete=True, user_location=loc())
    assert not out.failed and not out.violations


def test_rejecting_the_change_removes_it_from_the_output() -> None:
    res = gen(loc())
    assert res.draft is not None
    d = res.draft.model_copy(deep=True)
    for i in d.items:
        if i.op == "user_contact":
            i.decision = "rejected"
    text = render_text(d, MODEL, JOB, user_location=loc())
    assert "Austin" not in text


@pytest.mark.parametrize("region", ["TX", "ZZ", *COUNTRIES])
def test_property_parser_detects_address(region: str) -> None:
    lc = loc("St. John's", region)
    res = gen(lc)
    assert res.draft is not None
    text = render_text(res.draft, MODEL, JOB, user_location=lc)
    assert parse_resume(None, None, text).contact.has_address is True
    assert (
        parse_resume(None, None, render_text(BASE.draft, MODEL, JOB)).contact.has_address is False
    )
