"""Searchability checks (contact, summary, headings, file type) plus matching checks."""

import re
from typing import Any

from app.checks.base import CheckFn, make, section_text, words
from app.checks.search_match import date_formatting, education_match, job_title_match
from app.schemas import CheckResult, JobAnalysis, ParsedDocument

_BAD_NAME = re.compile(r"[^A-Za-z0-9 ._-]")


def contact_email(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    emails = doc.contact.emails
    t = "Email address"
    if emails:
        return make(
            "searchability.contact_email", t, "pass", "An email address was found.", emails=emails
        )
    return make(
        "searchability.contact_email",
        t,
        "fail",
        "No email address was found.",
        "Add a professional email address to your contact section.",
        emails=emails,
    )


def contact_phone(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    phones = doc.contact.phones
    t = "Phone number"
    if phones:
        return make(
            "searchability.contact_phone", t, "pass", "A phone number was found.", phones=phones
        )
    return make(
        "searchability.contact_phone",
        t,
        "fail",
        "No phone number was found.",
        "Add a phone number to your contact section.",
        phones=phones,
    )


def contact_address(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t = "Address"
    if doc.contact.has_address:
        return make(
            "searchability.contact_address",
            t,
            "pass",
            "An address or location was found.",
            address_text=doc.contact.address_text,
        )
    return make(
        "searchability.contact_address",
        t,
        "warn",
        "No address or location was found.",
        "Add your city and state or country, since recruiters often filter by location.",
        address_text=None,
    )


def summary(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t = "Professional summary"
    text = section_text(doc, "summary")
    if text is None:
        return make(
            "searchability.summary",
            t,
            "fail",
            "No summary section was found.",
            "Add a short professional summary at the top of your resume.",
            word_count=0,
        )
    heading = next((s.heading for s in doc.sections if s.kind == "summary"), None) or ""
    n = len(words(text.replace(heading, "", 1) if heading else text))
    if n >= 20:
        msg = "A summary section was found." if heading else "A summary paragraph was found."
        return make("searchability.summary", t, "pass", msg, word_count=n)
    return make(
        "searchability.summary",
        t,
        "warn",
        "The summary section is very short.",
        "Expand your summary to at least 20 words.",
        word_count=n,
    )


def section_headings(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t = "Section headings"
    kinds = {s.kind for s in doc.sections}
    found = [k for k in ("experience", "education") if k in kinds]
    missing = [k for k in ("experience", "education") if k not in kinds]
    nonstandard = [s.heading or "" for s in doc.sections if s.kind == "other"]
    if not found:
        return make(
            "searchability.section_headings",
            t,
            "fail",
            "Experience and education sections were not found.",
            "Use standard headings such as Experience and Education.",
            found=found,
            missing=missing,
            nonstandard=nonstandard,
        )
    if missing or len(nonstandard) >= 2:
        return make(
            "searchability.section_headings",
            t,
            "warn",
            "Some section headings are missing or nonstandard.",
            "Use standard headings such as Experience and Education.",
            found=found,
            missing=missing,
            nonstandard=nonstandard,
        )
    return make(
        "searchability.section_headings",
        t,
        "pass",
        "Standard section headings were found.",
        found=found,
        missing=missing,
        nonstandard=nonstandard,
    )


def file_type(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t = "File type"
    d: dict[str, Any] = {"source_type": doc.source_type, "filename": doc.filename}
    if doc.layout is None:
        return make("searchability.file_type", t, "info", "The resume was pasted as text.", **d)
    bad_name = bool(doc.filename and _BAD_NAME.search(doc.filename))
    if bad_name or doc.layout.extractable_ratio < 1:
        return make(
            "searchability.file_type",
            t,
            "warn",
            "The file name or contents may cause parsing problems.",
            "Use a simple file name and make sure all pages contain selectable text.",
            **d,
        )
    return make("searchability.file_type", t, "pass", "The file type is ATS friendly.", **d)


SEARCHABILITY: list[CheckFn] = [
    contact_email,
    contact_phone,
    contact_address,
    summary,
    section_headings,
    job_title_match,
    date_formatting,
    education_match,
    file_type,
]
