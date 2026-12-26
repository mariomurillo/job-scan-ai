"""Plan 18c2: revalidate_facts (R3), synthetic models built from text."""

from draft_helpers import RESUME
from fact18_helpers import E1, E2, JOB, JPA, MODEL, mk

from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.fact_revalidate import revalidate_facts

ORBIT = "Senior Backend Engineer, Orbit Systems, Jan 2020 - Present"
EXTRA = "Staff Engineer, Zenith Labs, 2021 - 2022\n- Did things for customers.\n"


def mdl(text: str):  # type: ignore[no-untyped-def]
    return build_resume_model(parse_resume(None, None, text))


def _co(model, eid):  # type: ignore[no-untyped-def]
    e = next(x for x in model.experience if x.id == eid)
    return model.spans[e.company].text


def _bullet():  # type: ignore[no-untyped-def]
    return mk(canonical="jpa/hibernate", statement=JPA)


def _skills(ids):  # type: ignore[no-untyped-def]
    return mk(canonical="terraform", target="skills", statement=None, entry_ids=ids)


def test_unchanged_keeps_all_and_fills_legacy_fps() -> None:
    f = _bullet()
    legacy = f.model_copy(update={"entry_fps": [], "display": ""})
    kept, gone = revalidate_facts([legacy], MODEL, MODEL, JOB)
    assert not gone and kept[0].entry_fps == f.entry_fps and kept[0].display == "JPA/Hibernate"
    assert legacy.entry_fps == []  # no mutation


def test_entry_inserted_in_front_remaps_to_same_company() -> None:
    new = mdl(RESUME.replace(ORBIT, EXTRA + ORBIT))
    f = _bullet()
    kept, gone = revalidate_facts([f], MODEL, new, JOB)
    assert not gone and kept[0].entry_ids != [E1]
    assert "Orbit" in _co(new, kept[0].entry_ids[0])


def test_changed_company_or_removed_entry_is_dropped() -> None:
    f = _bullet()
    renamed = mdl(RESUME.replace("Orbit Systems", "Other Corp"))
    assert revalidate_facts([f], MODEL, renamed, JOB) == ([], [f.id])
    removed = mdl(RESUME.replace(ORBIT + "\n", "").replace("- Built services", "- Built services"))
    assert revalidate_facts([f], MODEL, removed, JOB)[1] == [f.id]


def test_ambiguous_fingerprint_is_dropped() -> None:
    f = _bullet()
    shifted = mdl(RESUME.replace(ORBIT, EXTRA + ORBIT + "\n- x\n" + ORBIT))
    fps = [entry_fingerprint(shifted, e.id) for e in shifted.experience]
    assert fps.count(f.entry_fps[0]) == 2  # same header twice: ambiguous
    assert revalidate_facts([f], MODEL, shifted, JOB)[1] == [f.id]


def test_three_experiences_one_changed_drops_whole_fact() -> None:
    f = _skills([E1, E2])
    assert revalidate_facts([f], MODEL, MODEL, JOB)[0]
    changed = mdl(RESUME.replace("Lumen Works", "Other Corp"))
    assert revalidate_facts([f], MODEL, changed, JOB) == ([], [f.id])


def test_skill_removed_or_dangerous_display_is_dropped() -> None:
    f = _bullet()
    j = JOB.model_copy(deep=True)
    sk = next(s for s in j.skills if s.canonical == "jpa/hibernate")
    sk.display = "10 years experience"
    assert revalidate_facts([f], MODEL, MODEL, j)[1] == [f.id]
    j.skills = [s for s in j.skills if s.canonical != "jpa/hibernate"]
    assert revalidate_facts([f], MODEL, MODEL, j)[1] == [f.id]


def test_needs_entry_is_kept_and_tampered_shapes_never_raise() -> None:
    f = _skills([E1])
    legacy = f.model_copy(update={"entry_ids": [], "entry_fps": [], "needs_entry": True})
    assert revalidate_facts([legacy], MODEL, MODEL, JOB)[0]
    bad = [
        f.model_copy(update={"entry_ids": ["e99"], "entry_fps": []}),
        f.model_copy(update={"entry_ids": [E1, E1], "entry_fps": [f.entry_fps[0]] * 2}),
        f.model_copy(update={"entry_fps": ["zz", "yy"]}),
        f.model_copy(update={"entry_ids": [], "entry_fps": []}),
        f.model_copy(update={"entry_ids": [E1, E2, "e3", "e4"], "entry_fps": ["a"] * 4}),
    ]
    kept, gone = revalidate_facts(bad, MODEL, MODEL, JOB)
    assert not kept and len(gone) == 5
