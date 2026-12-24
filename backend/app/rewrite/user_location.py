"""User-confirmed location (plan 17a): validation and conversion to a draft item.

A city plus a two-letter state or a country of the parser's closed list. ASCII only, so the
exported file (PDF is latin-1) is re-detected by the parser as an address. Never sent to an
LLM, never logged, never part of an error message.
"""

import re
import unicodedata

from app.errors import AppError
from app.parsing.contact import COUNTRIES
from app.rewrite.normalize import hidden_chars
from app.schemas import Change, DraftItem, ParsedDocument, ResumeDraft, UserLocation, UserLocationIn

REASON_LOCATION = "You confirmed this location; it is not in your original resume."
CITY_MIN, CITY_MAX = 2, 40
_CITY = re.compile(r"^[A-Z][A-Za-z .'-]*$")
_STATE = re.compile(r"^[A-Z]{2}$")
_FORBIDDEN = re.compile(r"[\d@/:]|www\.|http", re.IGNORECASE)
_NOT_ALLOWED = "Only a city and a state or country are allowed."
_BY_LOWER = {c.lower(): c for c in COUNTRIES}


def _err(code: str, msg: str, status: int = 422, field: str | None = None) -> AppError:
    return AppError(code, msg, status, field, None)


def _control(value: str) -> bool:
    return bool(hidden_chars(value)) or any(unicodedata.category(c) in ("Cc", "Cf") for c in value)


def location_text(loc: UserLocation) -> str:
    return f"{loc.city}, {loc.region}"


def country_options() -> list[str]:
    return sorted(COUNTRIES)


def validate_location(inp: UserLocationIn, doc: ParsedDocument, now: str) -> UserLocation:
    """Raises AppError (never 500). Messages and details never include the submitted values."""
    if inp.attested is not True:
        raise _err("location_not_attested", "Confirm that this is your location.", field="attested")
    if doc.contact.has_address:
        raise _err("location_not_needed", "Your resume already shows a location.", 409)
    if _control(inp.city) or _control(inp.region):
        raise _err("location_not_allowed", _NOT_ALLOWED)
    city = " ".join(inp.city.split())
    region = " ".join(inp.region.split())
    if re.fullmatch(r"[A-Za-z]{2}", region):
        region = region.upper()
    if not CITY_MIN <= len(city) <= CITY_MAX or not _CITY.match(city):
        raise _err("location_format", "Use a city name with letters only (2 to 40).", field="city")
    country = _BY_LOWER.get(region.lower())
    if not (_STATE.match(region) or country):
        raise _err("location_format", "Use a 2-letter state code or a listed country.",
                   field="region")  # fmt: skip
    if _FORBIDDEN.search(city) or _FORBIDDEN.search(region):
        raise _err("location_not_allowed", _NOT_ALLOWED)
    return UserLocation(city=city, region=region if _STATE.match(region) else country or region,
                        attested=True, created_at=now)  # fmt: skip


def add_user_location(draft: ResumeDraft, loc: UserLocation | None) -> ResumeDraft:
    """Insert the location after the last contact item (else headline/name, else first)."""
    if loc is None:
        return draft
    items = list(draft.items)
    at = 0
    for roles in (("contact",), ("headline", "name")):
        pos = [n for n, i in enumerate(items) if i.role in roles]
        if pos:
            at = pos[-1] + 1
            break
    n = 1 + max((int(i.id[1:]) for i in items if i.id[1:].isdigit()), default=0)
    iid, text = f"d{n}", location_text(loc)
    section = items[at - 1].section if at else (items[0].section if items else "other")
    items.insert(at, DraftItem(
        id=iid, section=section, role="contact", text=text, op="user_contact", origin="user",
        decision="accepted", reason=REASON_LOCATION,
    ))  # fmt: skip
    change = Change(id="c_location", op="user_contact", item_ids=[iid], after=text,
                    reason=REASON_LOCATION, decision="accepted")  # fmt: skip
    return draft.model_copy(update={"items": items, "changes": [*draft.changes, change]})
