"""What the generator did about each warn/fail check of the scan report (plan 17d, 17d2).

Pure and computed on every view (never persisted). 'fixed' and 'proposed' for text checks are
verified by re-running the REAL check on the rendered draft text, like a real scan would.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.checks import REGISTRY
from app.checks.base import CheckFn
from app.checks.formatting import FORMATTING
from app.checks.recruiter import RECRUITER
from app.checks.searchability import SEARCHABILITY
from app.parsing import parse_resume
from app.rewrite.config import DENSITY_CHANGE_ID
from app.rewrite.explain import ORDER_BEFORE
from app.rewrite.report_messages import MESSAGES
from app.rewrite.types import LengthInfo, PagesInfo, ReportItem
from app.schemas import CheckResult, JobAnalysis, ResumeDraft, UserLocation

DENSITY_ID = DENSITY_CHANGE_ID
_Outcome = tuple[str, str, list[str], str | None, dict[str, Any]]


def check_ids() -> list[str]:
    """Ids of every check in REGISTRY order (used by the exhaustiveness test)."""
    return list(_fns())


def _fns() -> dict[str, CheckFn]:
    out: dict[str, CheckFn] = {}
    for group, fns in (
        ("searchability", SEARCHABILITY), ("recruiter", RECRUITER), ("formatting", FORMATTING)
    ):  # fmt: skip
        for fn in fns:
            out[f"{group}.{fn.__name__}"] = fn
    assert len(out) == len(REGISTRY)
    return out


@dataclass
class Ctx:
    draft: ResumeDraft
    length: LengthInfo | None
    pages: PagesInfo | None
    location: UserLocation | None
    accepted_text: str
    all_text: Callable[[], str]
    job: JobAnalysis
    _cache: dict[tuple[str, bool], bool] = field(default_factory=dict)

    def passes(self, check_id: str, everything: bool) -> bool:
        key = (check_id, everything)
        if key not in self._cache:
            try:
                text = self.all_text() if everything else self.accepted_text
                res = _fns()[check_id](parse_resume(None, None, text), self.job)
                self._cache[key] = res.status not in ("warn", "fail")
            except Exception:  # unparsable text or a failing check: never claim "fixed"
                self._cache[key] = False
        return self._cache[key]

    def decisions(self, ids: list[str]) -> list[tuple[str, str]]:
        by = {c.id: c.decision for c in self.draft.changes}
        return [(i, by[i]) for i in ids if i in by]


def _verified(c: Ctx, cid: str, ids: list[str], ok: str, none_key: str | None) -> _Outcome:
    """Status of a text check fixed by changes `ids`, verified by re-running the check."""
    ds = c.decisions(ids)
    found = [i for i, _ in ds]
    if not ds:
        return "cannot_fix", none_key or "partial", [], None, {}
    states = {d for _, d in ds}
    if states == {"rejected"}:
        return "cannot_fix", "declined", found, None, {}
    if "pending" in states:
        good = c.passes(cid, True)
        return (
            ("proposed" if good else "cannot_fix"),
            (ok if good else "partial"),
            found,
            ("review_changes" if good else None),
            {},
        )
    good = c.passes(cid, False)
    return ("fixed" if good else "cannot_fix"), (ok if good else "partial"), found, None, {}


def _ops(c: Ctx, op: str) -> list[str]:
    return [x.id for x in c.draft.changes if x.op == op]


def _fixed(key: str) -> Callable[[Ctx, CheckResult], _Outcome]:
    return lambda c, r: ("fixed", key, [], None, {})


def _cannot(key: str, action: str | None = None) -> Callable[[Ctx, CheckResult], _Outcome]:
    return lambda c, r: ("cannot_fix", key, [], action, {})


def _format(key: str) -> Callable[[Ctx, CheckResult], _Outcome]:
    def rule(c: Ctx, r: CheckResult) -> _Outcome:
        ids = [
            x.id
            for x in c.draft.changes
            if x.op == "normalize_format" and x.id != DENSITY_ID and x.before != ORDER_BEFORE
        ]
        return "fixed", key, ids, None, {}

    return rule


def _address(c: Ctx, r: CheckResult) -> _Outcome:
    ids = ["c_location"]
    if c.location is None or not c.decisions(ids):
        return "needs_input", "address_needs_input", [], "location_form", {}
    st, key, found, act, fmt = _verified(c, r.id, ids, "address_fixed", None)
    if st == "cannot_fix" and key == "declined":
        return "needs_input", "address_needs_input", found, "location_form", {}
    return st, key, found, act, fmt


def _summary(c: Ctx, r: CheckResult) -> _Outcome:
    out = _verified(c, r.id, _ops(c, "compose_summary"), "summary", "summary_cannot")
    return (out[0], "summary_cannot", *out[2:]) if out[1] == "partial" else out


def _headings(c: Ctx, r: CheckResult) -> _Outcome:
    missing = r.details.get("missing") or []
    if missing:
        return "cannot_fix", "headings_missing", [], None, {"section": str(missing[0])}
    return _verified(c, r.id, _ops(c, "normalize_heading"), "headings", "partial")


def _title(c: Ctx, r: CheckResult) -> _Outcome:
    ids = [
        x.id for x in c.draft.changes
        if any(i.id in x.item_ids and i.role == "headline" for i in c.draft.items)
    ]  # fmt: skip
    out = _verified(c, r.id, ids, "title", "title_cannot")
    return (out[0], "title_cannot", *out[2:]) if out[1] == "partial" else out


def _tone(c: Ctx, r: CheckResult) -> _Outcome:
    found = r.details.get("found") or []
    names = [str(f.get("phrase", "")) for f in found if isinstance(f, dict)][:5]
    return "cannot_fix", "resume_tone", [], None, {"phrases": ", ".join(names)}


def _drops(c: Ctx, ids: list[str]) -> tuple[list[str], bool, bool]:
    """(found ids, any pending, all rejected) for the reviewable drops."""
    ds = c.decisions(ids)
    states = {d for _, d in ds}
    return [i for i, _ in ds], "pending" in states, bool(ds) and states == {"rejected"}


def _words(c: Ctx, r: CheckResult) -> _Outcome:
    ln = c.length
    if ln is None:
        return "cannot_fix", "unavailable", [], None, {}
    n, acc = ln.words_before, ln.words_after_accepted
    fmt: dict[str, Any] = {"n": n, "m": acc}
    st = ln.status
    if st in ("ok", "too_short_info"):
        if c.passes(r.id, False):
            return "fixed", "words_short_fixed", [], None, fmt
        if st == "ok":
            return "cannot_fix", "partial", [], None, fmt
        return "cannot_fix", "words_short", [], "facts_form", fmt
    found, pending, rejected = _drops(c, ln.drop_change_ids)
    if st == "too_long_unfixable" or not found:
        return "cannot_fix", "words_unfixable", [], None, fmt
    if rejected:
        return "cannot_fix", "declined", found, None, fmt
    if pending:
        fmt["m"] = ln.words_after_all
        if st == "partly_fixed":
            return "proposed", "words_partly", found, "review_changes", fmt
        ok = c.passes(r.id, True)
        return (
            ("proposed", "words_fixed", found, "review_changes", fmt)
            if ok else ("cannot_fix", "partial", found, None, fmt)
        )  # fmt: skip
    if st == "fixed" and c.passes(r.id, False):
        return "fixed", "words_fixed", found, "review_changes", fmt
    return "cannot_fix", "words_partly" if st == "partly_fixed" else "partial", found, None, fmt


def _pages(c: Ctx, r: CheckResult) -> _Outcome:
    pg = c.pages
    if pg is None:
        return "cannot_fix", "unavailable", [], None, {}
    n, acc = pg.estimated_before, pg.estimated_after_accepted
    if pg.status == "in_range":
        fmt = {"n": pg.source_pages or n, "m": acc}
        return "fixed", "pages_in_range", [], None, fmt
    if pg.status == "too_long_unfixable":
        return "cannot_fix", "pages_unfixable", [], None, {"n": n}
    ids = [*pg.drop_change_ids, *([pg.density_change_id] if pg.density_change_id else [])]
    if not ids and c.length is not None:
        ids = list(c.length.drop_change_ids)
    found, pending, rejected = _drops(c, ids)
    if rejected:
        return "cannot_fix", "declined", found, None, {"n": n, "m": acc}
    if pending:
        fmt = {"n": n, "m": pg.estimated_after_all}
        key = "pages_fixed" if pg.status == "fixed" else "pages_partly"
        return "proposed", key, found, "review_changes", fmt
    fmt = {"n": n, "m": acc}
    if pg.status == "fixed" and acc <= pg.target:
        return "fixed", "pages_fixed", found, "review_changes", fmt
    return "cannot_fix", "pages_partly", found, None, fmt


RULES: dict[str, Callable[[Ctx, CheckResult], _Outcome]] = {
    "searchability.contact_email": _cannot("contact_email"),
    "searchability.contact_phone": _cannot("contact_phone"),
    "searchability.contact_address": _address,
    "searchability.summary": _summary,
    "searchability.section_headings": _headings,
    "searchability.job_title_match": _title,
    "searchability.date_formatting": _cannot("date_formatting"),
    "searchability.education_match": _cannot("education_match"),
    "searchability.file_type": _fixed("file_type"),
    "recruiter.measurable_results": _cannot("measurable_results", "facts_form"),
    "recruiter.word_count": _words,
    "recruiter.resume_tone": _tone,
    "recruiter.web_presence": _cannot("web_presence"),
    "recruiter.job_level_match": _cannot("job_level_match"),
    "formatting.fonts": _fixed("fonts"),
    "formatting.font_size": _fixed("font_size"),
    "formatting.tables": _format("tables"),
    "formatting.columns": _format("columns"),
    "formatting.images": _format("images"),
    "formatting.header_footer": _fixed("header_footer"),
    "formatting.page_count": _pages,
}


def build_report_items(
    checks: list[CheckResult], draft: ResumeDraft, length: LengthInfo | None,
    pages: PagesInfo | None, location: UserLocation | None, accepted_text: str,
    all_text: Callable[[], str], job: JobAnalysis,
) -> list[ReportItem]:  # fmt: skip
    """One item per warn/fail check, in report order (REGISTRY order)."""
    ctx = Ctx(draft, length, pages, location, accepted_text, all_text, job)
    order = {cid: n for n, cid in enumerate(_fns())}
    issues = [c for c in checks if c.status in ("warn", "fail")]
    issues.sort(key=lambda c: order.get(c.id, len(order)))
    out: list[ReportItem] = []
    for r in issues:
        rule = RULES.get(r.id)
        unknown: _Outcome = ("cannot_fix", "unknown", [], None, {})
        status, key, ids, action, fmt = unknown if rule is None else rule(ctx, r)
        out.append(ReportItem(
            check_id=r.id, title=r.title, check_status=r.status,
            report_message=r.message, recommendation=r.recommendation,
            status=status, message=MESSAGES[key].format(**fmt),
            change_ids=ids, action=action,
        ))  # fmt: skip
    return out
