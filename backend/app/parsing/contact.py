import re

from app.schemas import ContactInfo

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(
    r"(?<![\w/])(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?![\w/])"
)
_URL = re.compile(r"https?://[^\s<>\"')\],]+")
_BARE = re.compile(
    r"(?<![\w/.@])(?:www\.)?(?:linkedin\.com|github\.com|gitlab\.com)/[^\s<>\"')\],|]+"
)
_CITY_ST = re.compile(r"[A-Z][a-zA-Z .'-]+,\s*[A-Z]{2}\b")
_ZIP = re.compile(r"\b\d{5}(?:-\d{4})?\b")
_YEAR_RANGE = re.compile(r"^\s*(?:19|20)\d{2}\s*[-\u2013/]\s*(?:(?:19|20)\d{2}|present)\s*$", re.I)

_COUNTRIES = [
    "United States",
    "USA",
    "Canada",
    "Mexico",
    "Brazil",
    "Argentina",
    "Chile",
    "Colombia",
    "Peru",
    "Uruguay",
    "Venezuela",
    "Ecuador",
    "Costa Rica",
    "Panama",
    "Spain",
    "Portugal",
    "France",
    "Germany",
    "Italy",
    "Netherlands",
    "Belgium",
    "Switzerland",
    "Austria",
    "Sweden",
    "Norway",
    "Denmark",
    "Finland",
    "Ireland",
    "United Kingdom",
    "UK",
    "England",
    "Scotland",
    "Poland",
    "Czech Republic",
    "Romania",
    "Greece",
    "Turkey",
    "Ukraine",
    "Russia",
    "India",
    "China",
    "Japan",
    "South Korea",
    "Singapore",
    "Malaysia",
    "Indonesia",
    "Philippines",
    "Vietnam",
    "Thailand",
    "Pakistan",
    "Bangladesh",
    "Australia",
    "New Zealand",
    "South Africa",
    "Nigeria",
    "Kenya",
    "Egypt",
    "Morocco",
    "Israel",
    "United Arab Emirates",
    "UAE",
    "Saudi Arabia",
]
COUNTRIES = _COUNTRIES  # public alias (plan 17a)
_COUNTRY_RE = re.compile(
    r"[A-ZÀ-ÖØ-Þ](?:[^\W\d_]|[ .'’-])+,\s*(?:" + "|".join(re.escape(c) for c in _COUNTRIES) + r")\b"
)


def _phones(text: str) -> list[str]:
    out: list[str] = []
    for m in _PHONE.finditer(text):
        cand = m.group(0).strip()
        digits = re.sub(r"\D", "", cand)
        if not 9 <= len(digits) <= 15 or _YEAR_RANGE.match(cand):
            continue
        if cand not in out:
            out.append(cand)
    return out


def _urls(text: str) -> list[str]:
    found: list[tuple[int, str]] = []
    covered: list[tuple[int, int]] = []
    for m in _URL.finditer(text):
        found.append((m.start(), m.group(0).rstrip(".;:")))
        covered.append((m.start(), m.end()))
    for m in _BARE.finditer(text):
        if any(s <= m.start() < e for s, e in covered):
            continue
        found.append((m.start(), m.group(0).rstrip(".;:")))
    out: list[str] = []
    for _, u in sorted(found):
        if u not in out:
            out.append(u)
    return out


def _address(text: str) -> str | None:
    for line in text.split("\n")[:12]:
        for part in re.split(r"\s*[|•·]\s*", line):
            for rx in (_CITY_ST, _COUNTRY_RE):
                m = rx.search(part)
                if m:
                    return m.group(0).strip()
            m = _ZIP.search(part)
            if m and not _phones(part):
                return part.strip()
    return None


def extract_contact(text: str, header_footer_text: str = "") -> tuple[ContactInfo, bool]:
    """Return (ContactInfo, contact_in_header_footer)."""
    body_emails = list(dict.fromkeys(_EMAIL.findall(text)))
    body_phones = _phones(text)
    hf_found = dict.fromkeys(_EMAIL.findall(header_footer_text))
    hf_emails = [e for e in hf_found if e not in body_emails]
    hf_phones = [p for p in _phones(header_footer_text) if p not in body_phones]
    urls = _urls(text)
    for u in _urls(header_footer_text):
        if u not in urls:
            urls.append(u)
    linkedin = next((u for u in urls if "linkedin.com/in/" in u), None)
    address = _address(text) or _address(header_footer_text)
    info = ContactInfo(
        emails=body_emails + hf_emails,
        phones=body_phones + hf_phones,
        urls=urls,
        linkedin_url=linkedin,
        has_address=address is not None,
        address_text=address,
    )
    return info, bool(hf_emails or hf_phones)
