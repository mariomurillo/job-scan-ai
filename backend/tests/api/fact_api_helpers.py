"""Helpers for the user-fact API tests (synthetic data only)."""

from fastapi.testclient import TestClient
from rewrite_api_helpers import JOB, P, make_rewrite, make_scan

JOB_GAPS = JOB + " Terraform and AWS experience is required."
STMT = "Provisioned cloud infrastructure with Terraform for the platform team."


def setup(c: TestClient) -> tuple[str, dict]:  # type: ignore[type-arg]
    _, sid = make_scan(c, job=JOB_GAPS)
    return sid, make_rewrite(c, sid)


def bullet(entry: str = "e1", **kw: object) -> dict:  # type: ignore[type-arg]
    d = {"canonical": "terraform", "target": "bullet", "entry_ids": [entry], "statement": STMT,
         "attested": True}  # fmt: skip
    d.update(kw)
    return d


def skills(canonical: str = "aws") -> dict:  # type: ignore[type-arg]
    return {"canonical": canonical, "target": "skills", "entry_ids": ["e1"], "attested": True}


def add(c: TestClient, rid: str, body: dict):  # type: ignore[no-untyped-def,type-arg]
    return c.post(f"{P}/rewrites/{rid}/facts", json=body)
