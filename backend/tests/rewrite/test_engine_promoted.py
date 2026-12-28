"""Plan 19c: engine with a promoted current job (synthetic data only)."""

from length_helpers import FILLER, _word, gen

from app.rewrite.enforce import enforce_draft
from app.schemas import ResumeDraft


def cv(per: int = 8, mixed: bool = True) -> str:
    out = ["Sky Tester", "sky.tester@example.com | Austin, TX", "", "SUMMARY",
           "Engineer focused on reliable delivery.", "", "EXPERIENCE"]  # fmt: skip
    n = 0
    for k, (a, b) in enumerate([(2016, 2018), (2013, 2015), (2010, 2012)]):
        out.append(f"Engineer, Company {k + 1} Systems, {a} - {b}")
        for _ in range(per):
            n += 1
            out.append("- " + FILLER.format(w=_word(n)))
    out += ["", "EDUCATION", "B.S. Computer Science, Riverside University, 2001", "",
            "SKILLS", "Languages: Java, SQL, Docker", "", "Additional Information"]  # fmt: skip
    if mixed:
        out.append("Languages: English")
    out.append("Senior Engineer, Globex Inc | Jan 2022 - Present")
    for _ in range(per):
        n += 1
        out.append("- " + FILLER.format(w=_word(n)))
    return "\n".join(out) + "\n"


def drops(d: ResumeDraft) -> list[str | None]:
    return [i.entry_id for i in d.items if i.op == "drop" and i.reason and i.role == "bullet"]


def test_length_drops_start_at_oldest_and_keep_promoted() -> None:
    _, model, _, res = gen(cv(per=14))
    assert res.draft is not None
    assert [e.id for e in model.experience] == ["e1", "e2", "e3", "p1"]
    gone = drops(res.draft)
    assert gone.count("e3") > 0 and gone.count("e3") >= gone.count("e2")
    assert "p1" not in gone  # recent: protected like the first entries


def test_promoted_bullets_stay_in_entry_and_verified() -> None:
    _, model, job, res = gen(cv())
    assert res.draft is not None and not res.draft.failed
    p1 = {s for s in model.experience[-1].bullets}
    for it in res.draft.items:
        if it.role == "bullet" and it.sources and it.sources[0] in p1:
            assert it.entry_id == "p1"
    out = enforce_draft(res.draft, model, job, complete=True)
    assert not out.failed


def test_pure_job_zone_heading_becomes_experience() -> None:
    _, _, _, res = gen(cv(mixed=False))
    assert res.draft is not None
    exp_heads = [i for i in res.draft.items if i.role == "heading" and i.section == "experience"]
    assert len(exp_heads) == 1
    assert exp_heads[0].text == "Professional Experience"
    assert exp_heads[0].op == "normalize_heading"
    assert "Additional Information" not in [i.text for i in res.draft.items if i.role == "heading"]
    ents = [i.entry_id for i in res.draft.items if i.entry_id]
    assert ents.index("p1") < ents.index("e1")


def test_mixed_zone_heading_untouched() -> None:
    _, _, _, res = gen(cv(mixed=True))
    assert res.draft is not None
    texts = [i.text for i in res.draft.items if i.role == "heading"]
    assert "Additional Information" in texts and texts.count("Professional Experience") == 1
