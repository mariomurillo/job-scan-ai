"""GapOut.allowed_targets / required / fact_eligible and the facts payload (plan 18d)."""

from fact_api_helpers import STMT, add, bullet, setup
from fastapi.testclient import TestClient
from rewrite_api_helpers import P


def test_gaps_carry_targets_and_required(rw: TestClient) -> None:
    _, out = setup(rw)
    assert out["gaps"]
    for g in out["gaps"]:
        assert g["fact_eligible"] == bool(g["allowed_targets"])
        assert set(g["allowed_targets"]) <= {"skills", "bullet"}
        assert isinstance(g["required"], bool)
    by = {g["canonical"]: g for g in out["gaps"]}
    assert "bullet" in by["terraform"]["allowed_targets"]


def test_confirmed_gap_moves_to_user_facts(rw: TestClient) -> None:
    _, out = setup(rw)
    r = add(rw, out["id"], bullet())
    assert r.status_code == 201, r.text
    body = r.json()
    assert "terraform" not in {g["canonical"] for g in body["gaps"]}
    f = body["user_facts"][0]
    assert f["display"] and "entry_fps" not in f and f["statement"] == STMT


def test_get_facts_shape_and_no_fps(rw: TestClient) -> None:
    _, out = setup(rw)
    add(rw, out["id"], bullet())
    items = rw.get(f"{P}/rewrites/{out['id']}/facts").json()["items"]
    assert len(items) == 1
    assert set(items[0]) == {
        "id", "canonical", "display", "target", "entry_ids", "statement",
        "attested", "has_number", "needs_entry", "created_at",
    }  # fmt: skip
