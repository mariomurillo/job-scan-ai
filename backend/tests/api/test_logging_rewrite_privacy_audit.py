"""Privacy checks for real rewrite fact and location operations."""

import logging

import pytest
from fact_api_helpers import STMT, add, bullet
from fact_api_helpers import setup as setup_facts
from fastapi.testclient import TestClient
from rewrite_api_helpers import P
from test_rewrite_location_api import setup as setup_location


@pytest.mark.parametrize("level", [logging.INFO, logging.DEBUG])
def test_fact_and_location_events_exclude_user_data(
    rw: TestClient, caplog: pytest.LogCaptureFixture, level: int
) -> None:
    with caplog.at_level(level):
        _, fact_rewrite = setup_facts(rw)
        fact_rid = fact_rewrite["id"]
        created = add(rw, fact_rid, bullet())
        assert created.status_code == 200, created.text
        fact_id = created.json()["user_facts"][0]["id"]
        assert add(rw, fact_rid, bullet(entry_ids=["PRIVATE_ENTRY_MARKER"])).status_code == 404
        assert rw.delete(f"{P}/rewrites/{fact_rid}/facts/{fact_id}").status_code == 200

        location_rewrite = setup_location(rw)
        location_rid = location_rewrite["id"]
        saved = rw.put(
            f"{P}/rewrites/{location_rid}/location",
            json={"city": "Austin", "region": "TX", "attested": True},
        )
        assert saved.status_code == 200, saved.text
        assert rw.delete(f"{P}/rewrites/{location_rid}/location").status_code == 200

    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "event=fact_added" in messages and "event=location_set" in messages
    for value in (STMT, "Austin", "PRIVATE_ENTRY_MARKER", fact_rid, location_rid):
        assert value not in messages
