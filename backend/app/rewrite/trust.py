"""Trust gate (plan 16b): decides whether a resume structure is reliable enough to rewrite."""

import logging

from app.checks.dates import date_ranges
from app.rewrite import config
from app.rewrite.language import is_english
from app.schemas import ParsedDocument, ResumeModel, Section, TrustIssue, TrustReport

log = logging.getLogger(__name__)

MSG = {
    "no_experience_section": "No experience section was found.",
    "no_dated_entries": "No experience entry has a date range.",
    "experience_in_wrong_section": "Dated job history appears inside another section.",
    "column_order_uncertain": "The reading order of a multi-column layout is uncertain.",
    "low_coverage": "Too much of the text could not be assigned to a structure.",
    "scanned_or_low_text": "The file has too little extractable text (scanned or truncated).",
    "resume_too_short": "The resume has too little text.",
    "unsupported_language": "Tailored resumes are only available for resumes written in English.",
    "entry_fields_unclear": "Many experience entries have no clear title or company.",
    "experience_promoted": (
        "A job listed under a non-standard heading was treated as work experience."
    ),
    "experience_not_promoted": (
        "A block that looks like a job was left out of work experience "
        "because it could not be read reliably."
    ),
    "training_reclassified": (
        "A short overlapping training engagement was grouped under "
        "Certifications, Training & Awards."
    ),
    "no_skills_section": "No skills section was found.",
    "no_summary": "No summary was found.",
    "no_education": "No education section was found.",
}


def _without_promoted(doc: ParsedDocument, model: ResumeModel, sec: Section, si: int) -> str:
    """Section body with the spans promoted to experience cut out."""
    cuts = sorted(
        (sp.start, sp.end)
        for sid, sp in model.spans.items()
        if model.section_overrides.get(sid) == "experience" and sp.section_index == si
    )
    out, pos = [], sec.start
    for a, e in cuts:
        if a >= pos:
            out.append(doc.text[pos:a])
            pos = e
    out.append(doc.text[pos : sec.end])
    return "".join(out)


def _wrong_section(doc: ParsedDocument, model: ResumeModel) -> bool:
    total = max(len(doc.text), 1)
    for si, sec in enumerate(doc.sections):
        if sec.kind == "experience":
            continue
        body = _without_promoted(doc, model, sec, si)
        if (
            len(date_ranges(body)) >= config.WRONG_SECTION_MIN_RANGES
            and len(body) / total > config.WRONG_SECTION_MIN_SHARE
        ):
            return True
    return False


def assess_trust(resume: ParsedDocument, model: ResumeModel) -> TrustReport:
    blockers: list[str] = []
    warnings: list[str] = []
    entries = model.experience
    if not entries:
        blockers.append("no_experience_section")
    elif not any(e.dates for e in entries):
        blockers.append("no_dated_entries")
    if _wrong_section(resume, model):
        blockers.append("experience_in_wrong_section")
    if "column_order_uncertain" in resume.warnings:
        blockers.append("column_order_uncertain")
    if model.coverage < config.MIN_COVERAGE:
        blockers.append("low_coverage")
    if {"low_text_density", "truncated_pages"} & set(resume.warnings):
        blockers.append("scanned_or_low_text")
    if resume.word_count < config.MIN_WORDS:
        blockers.append("resume_too_short")
    if not is_english(resume.text).ok:
        blockers.append("unsupported_language")
    if entries:
        unclear = sum(1 for e in entries if e.title is None or e.company is None)
        if unclear / len(entries) > config.ENTRY_UNCLEAR_SHARE:
            warnings.append("entry_fields_unclear")
    if any(e.promoted for e in entries):
        warnings.append("experience_promoted")
    if model.promotion_skipped:
        warnings.append("experience_not_promoted")
        log.debug("event=promotion_skipped operation=rewrite outcome=skipped")
    if any(
        model.section_overrides.get(sid) == "certifications"
        and sp.section_index < len(resume.sections)
        and resume.sections[sp.section_index].kind != "education"
        for sid, sp in model.spans.items()
    ):
        warnings.append("training_reclassified")
    kinds = {s.kind for s in resume.sections}
    if "skills" not in kinds or not model.skills:
        warnings.append("no_skills_section")
    if "summary" not in kinds or not model.summary:
        warnings.append("no_summary")
    if "education" not in kinds or not model.education:
        warnings.append("no_education")
    return TrustReport(
        ok=not blockers,
        blockers=[TrustIssue(code=c, message=MSG[c]) for c in blockers],
        warnings=[TrustIssue(code=c, message=MSG[c]) for c in warnings],
        coverage=model.coverage,
    )
