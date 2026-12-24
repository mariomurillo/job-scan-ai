"""Shared helpers for the rewrite API tests (synthetic data only)."""

import io
import random

import docx
from fastapi.testclient import TestClient

from app.rewrite.render import render_text

P = "/api/v1"
JOB = (
    "Senior Software Engineer. We need Python, Docker, Kubernetes, SQL and Git experience. "
    "Strong communication skills required. "
) * 3
TITLES = ["Software Engineer", "Data Analyst", "Project Manager", "Support Lead"]
COMPANIES = ["Orbit Systems", "Lumen Works", "Cobalt Labs", "Fernway Retail"]
SKILLS = ["Python", "Docker", "SQL", "Git", "Kubernetes", "Tableau"]


def resume_text(seed: int = 3) -> str:
    r = random.Random(seed)
    lines = ["Sky Tester", "sky.tester@example.com | Austin, TX", "", "SUMMARY"]
    lines.append("Engineer focused on reliable delivery. Enjoys clear documentation.")
    lines += ["", "EXPERIENCE"]
    year = 2012
    for n in range(3):
        end = year + 2
        lines.append(f"{TITLES[n]}, {COMPANIES[n]}, {year} - {end}")
        lines.append(f"- Organized weekly planning meetings for {r.randint(2, 9)} teams.")
        lines.append("- Wrote clear status notes for the whole department every week.")
        lines.append(
            f"- Built Python, Docker and Kubernetes tooling, cutting effort {r.randint(10, 60)}%."
        )
        year = end + 1
    lines += ["", "EDUCATION", "B.S. Computer Science, Riverside University, 2011", "", "SKILLS"]
    lines.append("Languages: SQL, Git, Tableau, Excel")
    return "\n".join(lines) + "\n" + "Worked on many deliveries with the team every week. " * 8


class FakeDocx:
    """Stands in for the 16e2 exporter: a DOCX holding the accepted preview text."""

    def build_docx(self, draft, model, job, options) -> bytes:  # type: ignore[no-untyped-def]
        d = docx.Document()
        for line in render_text(draft, model, job, accepted_only=True).splitlines():
            d.add_paragraph(line)
        buf = io.BytesIO()
        d.save(buf)
        return buf.getvalue()


def make_scan(c: TestClient, text: str | None = None, job: str = JOB) -> tuple[str, str]:
    r = c.post(f"{P}/resumes", data={"text": text or resume_text()})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    s = c.post(f"{P}/scans", json={"resume_id": rid, "job_text": job})
    assert s.status_code == 201, s.text
    return rid, s.json()["id"]


def make_rewrite(c: TestClient, scan_id: str) -> dict:  # type: ignore[type-arg]
    r = c.post(f"{P}/scans/{scan_id}/rewrite", json={})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]
