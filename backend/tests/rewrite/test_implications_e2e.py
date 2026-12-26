"""Implications end to end over the API: shown with their chain, reversible, never doubled."""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "integration"))
from corpus import CASES  # noqa: E402
from flow_helpers import P, create, decide, export, make_client, scan_case  # noqa: E402

BY_ID = {c.id: c for c in CASES}
PAIRS = [("senior_spring_text", "java", "Java"), ("data_postgres_text", "sql", "SQL")]


def _word(text: str, w: str) -> int:
    return len(re.findall(rf"(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])", text))


def _imp(rw: dict, canonical: str) -> dict:  # type: ignore[type-arg]
    return next(i for i in rw["implied"] if i["canonical"] == canonical)


@pytest.mark.parametrize(("cid", "canon", "disp"), PAIRS)
def test_card_chain_reject_and_accept(cid: str, canon: str, disp: str, tmp_path: Path) -> None:
    c = make_client(tmp_path)
    sid = scan_case(c, BY_ID[cid])
    rw = create(c, sid)
    imp = _imp(rw, canon)
    assert imp["evidence"]["kind"] == "implied" and 1 <= len(imp["evidence"]["chain"]) <= 2
    assert imp["status"] == "proposed" and imp["change_id"]
    base = _word(BY_ID[cid].text or "", disp)  # the resume never writes the implied skill
    assert base == 0
    # reject the implication, accept the rest: the skill moves to the gaps and is absent
    rej = decide(c, rw["id"], decisions=[{"change_id": imp["change_id"], "decision": "rejected"}])
    rej = decide(c, rw["id"], accept_all=True)
    assert canon in [g["canonical"] for g in rej["gaps"]]
    txt = export(c, rw["id"], "txt").text
    assert _word(txt, disp) == base
    # accept it (regenerate gives back a pending card): the skill is written, once
    rg = c.post(f"{P}/rewrites/{rw['id']}/regenerate").json()
    ch = _imp(rg, canon)["change_id"]
    decide(c, rw["id"], decisions=[{"change_id": ch, "decision": "accepted"}], accept_all=True)
    assert _word(export(c, rw["id"], "txt").text, disp) > base


def test_user_fact_for_an_implied_skill_is_not_doubled(tmp_path: Path) -> None:
    """Regression: the fact and the surfaced implication used to trip duplicate_skill."""
    c = make_client(tmp_path)
    sid = scan_case(c, BY_ID["senior_spring_text"])
    rw = create(c, sid)
    r = c.post(f"{P}/rewrites/{rw['id']}/facts",
               json={"canonical": "java", "target": "skills", "entry_ids": ["e1"],
                     "attested": True})  # fmt: skip
    assert r.status_code == 201, r.text
    out = decide(c, rw["id"], accept_all=True)
    assert [f["canonical"] for f in out["user_facts"]] == ["java"]
    txt = export(c, rw["id"], "txt").text
    assert _word(txt, "Java") == 1
    assert "java" not in [i["canonical"] for i in out["implied"]]


def test_likely_tier_is_off_by_default(tmp_path: Path) -> None:
    c = make_client(tmp_path)
    rw = create(c, scan_case(c, BY_ID["senior_spring_text"]))
    assert rw["trust"]["ok"]
    assert all(i["evidence"]["chain"] and all(h["tier"] == "strong" for h in
               i["evidence"]["chain"]) for i in rw["implied"])  # fmt: skip
