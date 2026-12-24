from app.schemas import CheckResult, JobAnalysis, ParsedDocument
from app.schemas.document import ContactInfo, LayoutInfo, Section


def doc(text="", sections=None, layout=None, source="text", **kw) -> ParsedDocument:
    kw.setdefault("word_count", len(text.split()))
    return ParsedDocument(
        source_type=source, text=text, sections=sections or [], layout=layout, **kw
    )


def sec(text: str, kind: str, heading: str | None = None) -> tuple[str, list[Section]]:
    return text, [Section(kind=kind, heading=heading, start=0, end=len(text))]


def sdoc(text: str, kind: str, **kw) -> ParsedDocument:
    t, s = sec(text, kind)
    return doc(t, s, **kw)


def job(**kw) -> JobAnalysis:
    from app.schemas.job import EducationReq, SeniorityReq

    edu = kw.pop("edu", "none")
    years = kw.pop("years", None)
    return JobAnalysis(
        text="x",
        education=EducationReq(required_level=edu),
        seniority=SeniorityReq(min_years=years),
        **kw,
    )


def by_id(results: list[CheckResult], id: str) -> CheckResult:
    return next(r for r in results if r.id == id)


__all__ = ["ContactInfo", "LayoutInfo", "by_id", "doc", "job", "sdoc"]
