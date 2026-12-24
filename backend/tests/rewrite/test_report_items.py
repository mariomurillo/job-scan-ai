"""Plan 17d/17d2: report items per check id and status (synthetic data only)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from loc_helpers import JOB, MODEL, NO_ADDR, gen, loc  # noqa: E402

from app.checks.base import make  # noqa: E402
from app.rewrite.config import DENSITY_CHANGE_ID  # noqa: E402
from app.rewrite.render import render_text  # noqa: E402
from app.rewrite.report_items import RULES, build_report_items, check_ids  # noqa: E402
from app.rewrite.report_messages import MESSAGES  # noqa: E402
from app.rewrite.types import LengthInfo, PagesInfo  # noqa: E402
from app.schemas import Change  # noqa: E402

GOOD = "x"  # text on which no check is evaluated unless a rule asks for it


def chk(cid: str, status: str = "warn", **details):  # type: ignore[no-untyped-def]
    return make(cid, cid.split(".")[1].title(), status, "Report text.", "Do it.", **details)


def build(checks, draft=None, length=None, pages=None, location=None, accepted="", all_=""):  # type: ignore[no-untyped-def]
    draft = draft or gen().draft
    return build_report_items(checks, draft, length, pages, location, accepted, lambda: all_, JOB)


def one(cid: str, **kw):  # type: ignore[no-untyped-def]
    details = kw.pop("details", {})
    items = build([chk(cid, **details)], **kw)
    assert len(items) == 1 and items[0].check_id == cid
    return items[0]


def test_every_registry_check_has_a_rule() -> None:
    ids = check_ids()
    assert len(ids) == 21 and set(ids) == set(RULES)
    for cid in ids:
        assert one(cid).message  # no KeyError, every key has a text


def test_messages_are_english_and_free_of_cv_text() -> None:
    for key, text in MESSAGES.items():
        assert text.isascii() or "→" in text, key
        assert "@" not in text


def test_unknown_check_is_cannot_fix() -> None:
    it = build([chk("recruiter.future_check")])[0]
    assert it.status == "cannot_fix" and it.message == MESSAGES["unknown"]


def test_pass_and_info_are_not_listed() -> None:
    assert (
        build([chk("recruiter.word_count", "pass"), chk("searchability.file_type", "info")]) == []
    )


@pytest.mark.parametrize(
    ("cid", "key"),
    [
        ("searchability.contact_email", "contact_email"),
        ("searchability.contact_phone", "contact_phone"),
        ("searchability.date_formatting", "date_formatting"),
        ("searchability.education_match", "education_match"),
        ("recruiter.web_presence", "web_presence"),
        ("recruiter.job_level_match", "job_level_match"),
    ],
)
def test_always_cannot_fix(cid: str, key: str) -> None:
    it = one(cid)
    assert it.status == "cannot_fix" and it.message == MESSAGES[key] and it.action is None


@pytest.mark.parametrize(
    ("cid", "key"),
    [
        ("searchability.file_type", "file_type"),
        ("formatting.fonts", "fonts"),
        ("formatting.font_size", "font_size"),
        ("formatting.header_footer", "header_footer"),
        ("formatting.tables", "tables"),
        ("formatting.columns", "columns"),
        ("formatting.images", "images"),
    ],
)
def test_template_fixed(cid: str, key: str) -> None:
    it = one(cid)
    assert it.status == "fixed" and it.message == MESSAGES[key]


def test_format_links_builder_change() -> None:
    d = gen().draft.model_copy(deep=True)
    d.changes.append(Change(id="c_fmt", op="normalize_format", decision="accepted"))
    assert one("formatting.tables", draft=d).change_ids == ["c_fmt"]


def test_measurable_results_facts_form() -> None:
    it = one("recruiter.measurable_results")
    assert it.status == "cannot_fix" and it.action == "facts_form"


def test_resume_tone_quotes_at_most_five_phrases() -> None:
    found = [{"phrase": f"buzz{i}", "count": 1} for i in range(8)]
    it = one("recruiter.resume_tone", details={"found": found})
    assert "buzz4" in it.message and "buzz5" not in it.message


def test_address_needs_input_then_fixed() -> None:
    it = one("searchability.contact_address")
    assert it.status == "needs_input" and it.action == "location_form"
    res = gen(loc())
    text = render_text(res.draft, MODEL, JOB, user_location=loc())
    d = res.draft
    it = one("searchability.contact_address", draft=d, location=loc(), accepted=text, all_=text)
    assert it.status == "fixed" and it.change_ids == ["c_location"]
    bad = one("searchability.contact_address", draft=d, location=loc(), accepted=NO_ADDR)
    assert bad.status == "cannot_fix"


def test_address_rejected_goes_back_to_needs_input() -> None:
    d = gen(loc()).draft.model_copy(deep=True)
    next(c for c in d.changes if c.id == "c_location").decision = "rejected"
    it = one("searchability.contact_address", draft=d, location=loc())
    assert it.status == "needs_input"


def test_headings_missing_section() -> None:
    it = one("searchability.section_headings", details={"missing": ["education"]})
    assert it.status == "cannot_fix" and "education" in it.message


def test_summary_without_change_cannot_fix() -> None:
    d = gen().draft.model_copy(update={"changes": []})
    it = one("searchability.summary", draft=d)
    assert it.status == "cannot_fix" and it.message == MESSAGES["summary_cannot"]


def length(status: str, ids=(), **kw) -> LengthInfo:  # type: ignore[no-untyped-def]
    base = {"words_before": 1500, "words_after_all": 900, "words_after_accepted": 1500}
    return LengthInfo(**{**base, **kw}, status=status, drop_change_ids=list(ids))  # type: ignore[arg-type]


def drops(decision: str):  # type: ignore[no-untyped-def]
    d = gen().draft.model_copy(deep=True)
    d.changes += [Change(id="c_drop_a", op="drop", decision=decision)]  # type: ignore[arg-type]
    return d


def test_word_count_statuses() -> None:
    ln = length("fixed", ["c_drop_a"])
    it = one("recruiter.word_count", draft=drops("pending"), length=ln, all_="word " * 500)
    assert (it.status, it.action, it.change_ids) == ("proposed", "review_changes", ["c_drop_a"])
    assert it.message.startswith("Words: 1500 → 900.")
    it = one("recruiter.word_count", draft=drops("accepted"), length=ln, accepted="word " * 500)
    assert it.status == "fixed"
    it = one("recruiter.word_count", draft=drops("rejected"), length=ln)
    assert it.status == "cannot_fix" and it.message == MESSAGES["declined"]
    part = length("partly_fixed", ["c_drop_a"])
    assert one("recruiter.word_count", draft=drops("pending"), length=part).status == "proposed"
    unf = length("too_long_unfixable")
    assert one("recruiter.word_count", length=unf).message.startswith("Your resume has 1500")
    short = length("too_short_info", words_before=200)
    it = one("recruiter.word_count", length=short)
    assert (it.status, it.action) == ("cannot_fix", "facts_form")
    assert one("recruiter.word_count").message == MESSAGES["unavailable"]  # old draft


def pg(status: str, **kw) -> PagesInfo:  # type: ignore[no-untyped-def]
    base = {"estimated_before": 3, "estimated_after_all": 2, "estimated_after_accepted": 3}
    return PagesInfo(**{**base, **kw}, status=status)  # type: ignore[arg-type]


def test_page_count_statuses() -> None:
    p = pg("fixed", drop_change_ids=["c_drop_a"], density_change_id=DENSITY_CHANGE_ID)
    it = one("formatting.page_count", draft=drops("pending"), pages=p)
    assert (it.status, it.action) == ("proposed", "review_changes")
    assert it.message.startswith("Estimated pages: 3 → 2")
    done = p.model_copy(update={"estimated_after_accepted": 2})
    assert one("formatting.page_count", draft=drops("accepted"), pages=done).status == "fixed"
    assert (
        one("formatting.page_count", draft=drops("rejected"), pages=p).message
        == MESSAGES["declined"]
    )
    inr = pg("in_range", source_pages=3, estimated_before=2, estimated_after_accepted=2)
    assert one("formatting.page_count", pages=inr).message.startswith("Estimated pages of the")
    part = pg("partly_fixed", drop_change_ids=["c_drop_a"])
    assert one("formatting.page_count", draft=drops("pending"), pages=part).status == "proposed"
    assert one("formatting.page_count", pages=pg("too_long_unfixable")).status == "cannot_fix"
    assert one("formatting.page_count").message == MESSAGES["unavailable"]


def test_items_follow_registry_order_and_are_unique() -> None:
    cs = [chk("recruiter.word_count"), chk("searchability.contact_email"), chk("formatting.fonts")]
    ids = [i.check_id for i in build(cs)]
    assert ids == ["searchability.contact_email", "recruiter.word_count", "formatting.fonts"]


def test_items_carry_only_check_metadata() -> None:
    it = one("searchability.contact_email")
    assert it.title and it.report_message == "Report text." and it.recommendation == "Do it."
    assert MODEL.spans and "sky.tester" not in it.model_dump_json()
