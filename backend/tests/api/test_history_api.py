from pathlib import Path

from api_data import JOB_TEXT
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Settings

BASE = "/api/v1"


def _scan(client: TestClient, resume_id: str, **extra: object) -> dict[str, object]:
    r = client.post(f"{BASE}/scans", json={"resume_id": resume_id, "job_text": JOB_TEXT, **extra})
    assert r.status_code == 201, r.text
    body: dict[str, object] = r.json()
    return body


def _set_rate(client: TestClient, scan_id: str, rate: int, band: str) -> None:
    factory = client.app.state.session_factory  # type: ignore[attr-defined]
    with factory() as db:
        db.execute(
            text("UPDATE scans SET match_rate=:r, band=:b WHERE id=:i"),
            {"r": rate, "b": band, "i": scan_id},
        )
        db.commit()


def test_stats_empty(client: TestClient) -> None:
    body = client.get(f"{BASE}/scans/stats").json()
    assert body["total"] == 0 and body["average_match_rate"] == 0 and body["best_match_rate"] == 0
    assert set(body["by_status"]) == {"saved", "applied", "interviewing", "offer", "rejected"}
    assert body["by_band"] == {"low": 0, "medium": 0, "high": 0}


def test_stats_counts(client: TestClient, resume_id: str) -> None:
    for rate, band in [(40, "low"), (60, "medium"), (80, "high")]:
        _set_rate(client, str(_scan(client, resume_id)["id"]), rate, band)
    sid = client.get(f"{BASE}/scans").json()["items"][0]["id"]
    client.patch(f"{BASE}/scans/{sid}", json={"status": "applied"})
    body = client.get(f"{BASE}/scans/stats").json()
    assert body["total"] == 3 and body["average_match_rate"] == 60 and body["best_match_rate"] == 80
    assert body["by_band"] == {"low": 1, "medium": 1, "high": 1}
    assert body["by_status"]["applied"] == 1 and body["by_status"]["saved"] == 2


def test_stats_route_not_captured_by_id(client: TestClient) -> None:
    assert client.get(f"{BASE}/scans/stats").status_code == 200


def test_lineage_chain(client: TestClient, resume_id: str) -> None:
    a = str(_scan(client, resume_id)["id"])
    b = str(_scan(client, resume_id, parent_scan_id=a)["id"])
    c = str(_scan(client, resume_id, parent_scan_id=b)["id"])
    factory = client.app.state.session_factory  # type: ignore[attr-defined]
    with factory() as db:
        for sid, ts in ((a, "10:00"), (b, "10:20"), (c, "11:00")):
            db.execute(
                text("UPDATE scans SET created_at=:t WHERE id=:i"),
                {"t": f"2026-01-30T{ts}:00Z", "i": sid},
            )
        db.commit()
    ids = [i["id"] for i in client.get(f"{BASE}/scans/{b}/lineage").json()["items"]]
    assert ids == [a, b, c]


def test_lineage_single_and_404(client: TestClient, resume_id: str) -> None:
    a = str(_scan(client, resume_id)["id"])
    assert len(client.get(f"{BASE}/scans/{a}/lineage").json()["items"]) == 1
    assert client.get(f"{BASE}/scans/nope/lineage").status_code == 404


def test_delete_parent_keeps_children(client: TestClient, resume_id: str) -> None:
    a = str(_scan(client, resume_id)["id"])
    b = str(_scan(client, resume_id, parent_scan_id=a)["id"])
    assert client.delete(f"{BASE}/scans/{a}").status_code == 204
    assert client.get(f"{BASE}/scans/{b}").json()["parent_scan_id"] is None


def test_patch_status_updates_updated_at(client: TestClient, resume_id: str) -> None:
    a = str(_scan(client, resume_id)["id"])
    factory = client.app.state.session_factory  # type: ignore[attr-defined]
    with factory() as db:
        db.execute(text("UPDATE scans SET updated_at='2000-01-01T00:00:00Z'"))
        db.commit()
    client.patch(f"{BASE}/scans/{a}", json={"status": "offer"})
    with factory() as db:
        assert db.execute(text("SELECT updated_at FROM scans")).scalar() != "2000-01-01T00:00:00Z"


def test_purge_orphans(client: TestClient, settings: Settings, resume_id: str) -> None:
    # resume_id has a scan; create an orphan with a fake file on disk.
    _scan(client, resume_id)
    uploads = settings.data_dir / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    orphan_file = uploads / "orphan.pdf"
    orphan_file.write_bytes(b"x" * 100)
    factory = client.app.state.session_factory  # type: ignore[attr-defined]
    with factory() as db:
        db.execute(
            text(
                "INSERT INTO resumes (id, created_at, name, source_type, sha256, file_path,"
                " parsed_json, word_count) VALUES ('orph','2026-01-01T00:00:00Z','o','pdf','h',"
                ":p,'{}',0)"
            ),
            {"p": str(orphan_file)},
        )
        db.commit()
    body = client.post(f"{BASE}/maintenance/purge", json={"orphan_resumes": True}).json()
    assert body["deleted_resumes"] == 1 and body["freed_bytes"] >= 100
    assert not orphan_file.exists()
    assert client.get(f"{BASE}/resumes/{resume_id}").status_code == 200


def test_purge_stray_files(client: TestClient, settings: Settings) -> None:
    uploads = settings.data_dir / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    stray = Path(uploads / "stray.bin")
    stray.write_bytes(b"y" * 50)
    body = client.post(
        f"{BASE}/maintenance/purge", json={"orphan_resumes": False, "scans_older_than_days": None}
    ).json()
    assert not stray.exists() and body["freed_bytes"] == 50


def test_purge_old_scans(client: TestClient, resume_id: str) -> None:
    a = str(_scan(client, resume_id)["id"])
    factory = client.app.state.session_factory  # type: ignore[attr-defined]
    with factory() as db:
        db.execute(text("UPDATE scans SET created_at='2000-01-01T00:00:00Z'"))
        db.commit()
    body = client.post(f"{BASE}/maintenance/purge", json={"scans_older_than_days": 30}).json()
    assert body["deleted_scans"] == 1
    assert client.get(f"{BASE}/scans/{a}").status_code == 404
    assert (
        client.post(f"{BASE}/maintenance/purge", json={"scans_older_than_days": 0}).status_code
        == 422
    )
