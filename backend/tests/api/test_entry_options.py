"""entry_options and entry_label rules (plan 18d). Synthetic resumes only."""

from fact_api_helpers import setup
from fastapi.testclient import TestClient

from app.rewrite.entry_fp import entry_label, entry_options
from app.schemas import ExperienceEntry, ResumeModel, SourceSpan


def _model(*entries: dict) -> ResumeModel:  # type: ignore[type-arg]
    """Each entry: optional title/company/dates/bullet text."""
    spans: dict[str, SourceSpan] = {}
    exps = []
    for n, d in enumerate(entries, 1):
        ids: dict[str, str] = {}
        for key, text in d.items():
            sid = f"s{n}{key}"
            spans[sid] = SourceSpan(
                id=sid, start=0, end=1, kind="bullet", section_index=0, text=text
            )
            ids[key] = sid
        exps.append(ExperienceEntry(
            id=f"e{n}", title=ids.get("title"), company=ids.get("company"),
            dates=ids.get("dates"), bullets=[ids["bullet"]] if "bullet" in ids else [],
        ))  # fmt: skip
    return ResumeModel(source_sha256="x", spans=spans, experience=exps)


def test_api_options_match_experience(rw: TestClient) -> None:
    _, out = setup(rw)
    opts = out["entry_options"]
    assert len(opts) == 3 and all(o["label"] for o in opts)
    assert [o["id"] for o in opts] == ["e1", "e2", "e3"]


def test_no_experience_is_empty() -> None:
    assert entry_options(_model()) == []


def test_full_and_no_company_and_no_dates() -> None:
    m = _model({"title": "Engineer", "company": "Acme", "dates": "2019 - 2021"},
               {"title": "Analyst", "dates": "2018"},
               {"title": "Lead", "company": "Zed"})  # fmt: skip
    assert [lb for _, lb in entry_options(m)] == [
        "2019 - 2021 \u00b7 Engineer, Acme",
        "2018 \u00b7 Analyst",
        "Lead, Zed",
    ]


def test_excerpt_cut_at_word_with_ellipsis() -> None:
    text = "alpha " * 20
    lb = entry_label(_model({"dates": "2019", "bullet": text}), "e1") or ""
    assert lb.startswith('2019 \u00b7 "alpha') and lb.endswith('\u2026"')
    assert len(lb) < 80


def test_bullet_without_spaces_and_combining_mark() -> None:
    lb = entry_label(_model({"bullet": "x" * 300}), "e1") or ""
    assert lb == '"' + "x" * 60 + '\u2026"'
    text = "a" * 59 + "e\u0301" + "b" * 10
    lb = entry_label(_model({"bullet": text}), "e1") or ""
    assert "\u0301" not in lb or lb.count("e\u0301") == 1


def test_nothing_usable_and_duplicates() -> None:
    assert entry_label(_model({}), "e1") == "Entry 1"
    m = _model({"title": "Engineer", "company": "Acme"}, {"title": "Engineer", "company": "Acme"},
               {"title": "Engineer", "company": "Acme"})  # fmt: skip
    assert [lb for _, lb in entry_options(m)] == [
        "Engineer, Acme",
        "Engineer, Acme (2)",
        "Engineer, Acme (3)",
    ]
