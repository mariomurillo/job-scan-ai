"""Independent no-invention comparison (does NOT import rewrite/checker.py)."""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from corpus import CASES, Case  # noqa: E402

from app.nlp import analyze_job, normalize_text  # noqa: E402
from app.nlp.stem import stem  # noqa: E402
from app.nlp.taxonomy import load_taxonomy  # noqa: E402
from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402
from app.rewrite.engine import generate_draft  # noqa: E402
from app.rewrite.export import export_draft  # noqa: E402
from app.rewrite.hygiene import typo_grounding_extras  # noqa: E402

IMPL = Path(__file__).parents[2] / "app" / "nlp" / "data" / "implications.json"
TEMPLATE = {
    "summary", "professional", "experience", "education", "skills", "technical",
    "additional", "information", "experienced", "with", "and", "core", "strengths", "in",
    "certifications", "training", "awards", "projects", "tech", "stack",
    "programming", "languages", "frameworks", "databases", "messaging", "cloud",
    "infrastructure", "tools",
}  # fmt: skip
OK_CASES = [c for c in CASES if not c.blocked]
NUM = re.compile(r"\d+(?:[.,]\d+)*")
MONTH = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.I)
_MONTH_ABBR = (
    "",
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
)
_NUM_MONTH_RE = re.compile(
    r"\b(?:(0?[1-9]|1[0-2])/(?:19|20)\d{2}|(?:19|20)\d{2}-(0?[1-9]|1[0-2]))\b"
)
_PRESENT_SYN_RE = re.compile(r"\b(?:present|current(?:ly)?|now|ongoing|to\s+date)\b", re.I)
WORD = re.compile(r"[A-Za-z][A-Za-z+#.']*")


def load(case: Case):  # type: ignore[no-untyped-def]
    doc = parse_resume(case.data, case.filename, case.text)
    model = build_resume_model(doc)
    job = analyze_job(normalize_text(case.jd), None, None)
    res = generate_draft(doc, model, job)
    assert res.ok and res.draft is not None, case.id
    return doc, model, job, res.draft


def txt_of(draft, model) -> str:  # type: ignore[no-untyped-def]
    return export_draft(draft, model, "txt", "x").data.decode("utf-8")


def canon(text: str) -> set[str]:
    return {m.canonical for m in load_taxonomy().matcher.find(text) if m.match_type == "exact"}


def reachable(src: set[str]) -> set[str]:
    """Own re-derivation: strong `implies` edges only, at most 2 hops, from literal skills."""
    rel = [r for r in json.loads(IMPL.read_text())["relations"]
           if r["kind"] == "implies" and r["tier"] == "strong"]  # fmt: skip
    out, front = set(), set(src)
    for _ in range(2):
        nxt = {r["to"] for r in rel if r["from"] in front}
        out |= nxt
        front = nxt
    return out - src


def sstems(text: str) -> set[str]:
    return {stem(w.lower().strip(".'")) for w in WORD.findall(text)}


def grounded_months(text: str) -> set[str]:
    out = {m.group(1).lower() for m in MONTH.finditer(text)}
    for m in _NUM_MONTH_RE.finditer(text):
        mm = int(m.group(1) or m.group(2))
        out.add(_MONTH_ABBR[mm])
    return out


def invented(out: str, src: str, extra: str = "") -> dict[str, set[str]]:
    """Everything in `out` that is neither in `src` nor allowed template/implied/user text."""
    combined = f"{src}\n{extra}" if extra else src
    s_can = canon(src)
    typo_skills, typo_stems, _ = typo_grounding_extras(combined)
    allowed_can = s_can | reachable(s_can) | canon(extra) | typo_skills
    tmpl = {stem(w) for w in TEMPLATE} | typo_stems
    src_months = grounded_months(combined)
    tmpl |= {stem(mo) for mo in src_months}
    if _PRESENT_SYN_RE.search(combined):
        tmpl.add(stem("present"))
    impl_words = {
        w.lower() for c in reachable(s_can) for w in load_taxonomy().skills[c].display.split()
    }
    out_months = {m.group(1).lower() for m in MONTH.finditer(out)}
    return {
        "numbers": set(NUM.findall(out)) - set(NUM.findall(src)) - set(NUM.findall(extra)),
        "months": out_months - src_months,
        "skills": canon(out) - allowed_can,
        "stems": sstems(out) - sstems(src) - sstems(extra) - tmpl - {stem(w) for w in impl_words},
    }
