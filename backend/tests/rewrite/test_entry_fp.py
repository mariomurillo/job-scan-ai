"""Entry fingerprint stability and sensitivity. Synthetic data."""

from app.rewrite.entry_fp import entry_fingerprint, entry_label
from app.schemas import ExperienceEntry, ResumeModel, SourceSpan


def mk(eid: str = "e1", title: str = "Engineer", company: str = "Acme",
       dates: str = "2020 - 2022", bullet: str = "Built things") -> ResumeModel:  # fmt: skip
    texts = {"s1": title, "s2": company, "s3": dates, "s4": bullet}
    spans = {k: SourceSpan(id=k, start=0, end=1, kind="bullet", section_index=0, text=t)
             for k, t in texts.items()}  # fmt: skip
    e = ExperienceEntry(id=eid, title="s1", company="s2", dates="s3", bullets=["s4"])
    return ResumeModel(source_sha256="x", spans=spans, experience=[e])


def fp(m: ResumeModel) -> str | None:
    return entry_fingerprint(m, m.experience[0].id)


def test_stable_under_id_bullet_whitespace_case() -> None:
    base = fp(mk())
    assert base and len(base) == 16
    assert fp(mk(eid="e3")) == base
    assert fp(mk(bullet="Other bullet")) == base
    assert fp(mk(title="  ENGINEER ")) == base


def test_sensitive_to_header() -> None:
    base = fp(mk())
    assert fp(mk(company="Globex")) != base
    assert fp(mk(title="Manager")) != base
    assert fp(mk(dates="2019 - 2022")) != base


def test_missing_entry_and_headerless() -> None:
    assert entry_fingerprint(mk(), "e9") is None
    m = mk()
    m.experience[0] = ExperienceEntry(id="e1", bullets=["s4"])
    first = fp(m)
    assert first is not None
    m.spans["s4"].text = "Changed"
    assert fp(m) != first
    m.experience[0] = ExperienceEntry(id="e1")
    assert fp(m) is None


def test_label() -> None:
    assert entry_label(mk(), "e1") == "2020 - 2022 \u00b7 Engineer, Acme"
    assert entry_label(mk(), "zz") is None
