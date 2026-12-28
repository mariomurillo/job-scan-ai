"""Property tests: allowed operations are never rejected; foreign tokens always are."""

import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draft_helpers import faithful, job, make_model  # noqa: E402
from hypothesis import assume, given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402
from synth_resumes import synth_resume  # noqa: E402

from app.rewrite.check_facts import ALLOWED_TEMPLATE_STEMS  # noqa: E402
from app.rewrite.checker import verify_draft  # noqa: E402
from app.rewrite.normalize import vocab_stems  # noqa: E402
from app.rewrite.render import render_text  # noqa: E402
from app.schemas import DraftItem  # noqa: E402

FOREIGN = ["zebra", "Initech", "42%", "2031", "MBA", "Terraform", "forty", "Cobol", "Zurich", "9k"]


def mutate_allowed(text: str, seed: int):  # type: ignore[no-untyped-def]
    m = make_model(text)
    d = faithful(m)
    r = random.Random(seed)
    for e in m.experience:
        idx = [n for n, i in enumerate(d.items) if i.entry_id == e.id and i.role == "bullet"]
        items = [d.items[n] for n in idx]
        r.shuffle(items)
        for n, it in zip(idx, items, strict=True):
            d.items[n] = it
            it.op = "reorder"
        for it in items:
            if r.random() < 0.3:
                it.op, it.text = "normalize_format", "\u2022  " + it.text.replace(" ", "  ", 1)
    skills = [s for s in m.spans.values() if s.kind == "skill_item"]
    pick = [s for s in skills if len(m.facts.skills.get(s.text.lower(), [])) <= 2][:2]
    if pick:
        d.items.append(
            DraftItem(
                id="sum1", section="summary", role="summary", op="compose_summary",
                text="Experienced with " + " and ".join(s.text for s in pick) + ".",
                sources=[s.id for s in pick], decision="accepted",
            )
        )  # fmt: skip
    return m, d


@given(st.integers(0, 10_000), st.integers(0, 10_000))
@settings(max_examples=60, deadline=None)
def test_allowed_ops_never_rejected_and_stems_subset(rs: int, ms: int) -> None:
    text = synth_resume(rs)
    m, d = mutate_allowed(text, ms)
    assert verify_draft(d, m, job("java")) == []
    out = render_text(d, m, accepted_only=False)
    assert vocab_stems(out) <= vocab_stems(text) | ALLOWED_TEMPLATE_STEMS


@given(st.integers(0, 10_000), st.integers(0, 10_000), st.sampled_from(FOREIGN))
@settings(max_examples=80, deadline=None)
def test_foreign_token_always_rejected(rs: int, ms: int, token: str) -> None:
    text = synth_resume(rs)
    assume(token.lower() not in text.lower())  # the token must really be foreign
    m = make_model(text)
    d = faithful(m)
    r = random.Random(ms)
    cands = [i for i in d.items if i.role in ("bullet", "summary", "skill", "education")]
    it = r.choice(cands)
    it.op, it.text = "rephrase", f"{it.text} {token}"
    assert verify_draft(d, m, job("java")), (token, it.text)


def test_performance_200_items() -> None:
    import os

    m = make_model(synth_resume(7))
    d = faithful(m)
    d.items = (d.items * 8)[:200]
    for n, it in enumerate(d.items):
        it.id = f"p{n}"
    t0 = time.perf_counter()
    verify_draft(d, m, job("java"))
    budget = 0.75 if os.environ.get("CI") else 0.15
    assert (time.perf_counter() - t0) < budget
