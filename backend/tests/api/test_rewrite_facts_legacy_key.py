"""Old `entry_id` key on POST /facts is rejected; new contract fields are returned."""

from fact_api_helpers import add, bullet, setup
from fastapi.testclient import TestClient


def test_old_entry_id_key_gets_422(rw: TestClient) -> None:
    _, out = setup(rw)
    body = bullet()
    body.pop("entry_ids")
    body["entry_id"] = "e1"
    r = add(rw, out["id"], body)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_new_fields_in_response(rw: TestClient) -> None:
    _, out = setup(rw)
    r = add(rw, out["id"], bullet())
    assert r.status_code == 201, r.text
    f = r.json()["user_facts"][0]
    assert f["entry_ids"] == ["e1"] and f["display"] == "Terraform"
    assert "entry_fps" not in f and f["needs_entry"] is False
