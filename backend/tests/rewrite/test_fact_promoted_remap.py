"""Plan 19d: facts bound to promoted entries, remapped ids and old duplicate ids (synthetic)."""
# ruff: noqa: E501

from draft_helpers import RESUME
from engine_helpers import JD_JAVA, run
from uf_helpers import NOW, fin

from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.fact_revalidate import revalidate_facts
from app.rewrite.user_facts import validate_fact

GLOBEX = (
    "Senior Engineer, Globex Inc | Jan 2022 - Present\n- Led the platform team\n- Shipped billing\n"
)
PROMO = RESUME + "\nAdditional Information\nLanguages: English\n" + GLOBEX
TWO_NEW = (
    "EXPERIENCE\nStaff Engineer, Zenith Labs, 2023 - 2024\n- Planned weekly releases\n"
    "Platform Engineer, Quark Inc, 2021 - 2022\n- Ran the build farm\n"
)


def _fact(text: str, entry: str, **kw):  # type: ignore[no-untyped-def]
    _, m, job, res = run(text, JD_JAVA)
    f = validate_fact(fin(entry_ids=[entry], **kw), res.draft, m, job, [], NOW)
    return f, m, job


def test_fact_on_promoted_entry_survives_regeneration() -> None:
    f, old, job = _fact(PROMO, "p1")
    assert f.entry_ids == ["p1"] and f.entry_fps
    _, new, _, _ = run(PROMO, JD_JAVA)
    kept, dropped = revalidate_facts([f], old, new, job)
    assert dropped == [] and kept[0].entry_ids == ["p1"]


def test_fact_on_promoted_entry_dropped_when_the_job_is_removed() -> None:
    f, old, job = _fact(PROMO, "p1")
    _, new, _, _ = run(RESUME, JD_JAVA)
    kept, dropped = revalidate_facts([f], old, new, job)
    assert kept == [] and dropped == [f.id]


def test_old_e1_fact_is_remapped_to_e3_by_fingerprint() -> None:
    f, old, job = _fact(RESUME, "e1")
    new_text = RESUME.replace("EXPERIENCE\n", TWO_NEW.replace("EXPERIENCE\n", "EXPERIENCE\n", 1), 1)
    _, new, _, _ = run(new_text, JD_JAVA)
    assert [e.id for e in new.experience][:3] == ["e1", "e2", "e3"]
    assert entry_fingerprint(new, "e3") == entry_fingerprint(old, "e1")
    kept, dropped = revalidate_facts([f], old, new, job)
    assert dropped == [] and kept[0].entry_ids == ["e3"]


def test_legacy_fact_with_duplicate_e1_ids_is_not_misattributed() -> None:
    f, old, job = _fact(RESUME, "e1")
    legacy = f.model_copy(update={"entry_fps": []})  # pre-18 fact: no fingerprints stored
    _, other, _, _ = run(RESUME.replace("EXPERIENCE\n", TWO_NEW, 1), JD_JAVA)
    zen = other.experience[0]  # Zenith Labs: a different job
    dup = old.model_copy(deep=True)  # an old build numbered a 2nd section's first entry "e1" again
    fields = ("title", "company", "dates", "location")
    ren = {sid: f"z{sid}" for sid in [*(getattr(zen, k) for k in fields), *zen.bullets] if sid}
    dup.spans.update(
        {new: other.spans[sid].model_copy(update={"id": new}) for sid, new in ren.items()}
    )
    dup.experience.append(
        zen.model_copy(
            update={
                "id": "e1",
                **{k: ren.get(getattr(zen, k)) for k in fields},
                "bullets": [ren[b] for b in zen.bullets],
            }
        )
    )
    _, new, _, _ = run(RESUME, JD_JAVA)
    kept, dropped = revalidate_facts([legacy], dup, new, job)
    # adopted from the FIRST e1 (Orbit): same job, same id in the new model; never Zenith's
    assert dropped == [] and kept[0].entry_ids == ["e1"]
    assert entry_fingerprint(new, "e1") == entry_fingerprint(old, "e1")
