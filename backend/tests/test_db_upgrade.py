from pathlib import Path

from sqlalchemy import text

from app.config import Settings
from app.db.session import init_db, make_engine

OLD_SCANS = """CREATE TABLE scans (
 id VARCHAR PRIMARY KEY, created_at VARCHAR NOT NULL, updated_at VARCHAR NOT NULL,
 resume_id VARCHAR NOT NULL, parent_scan_id VARCHAR, job_title VARCHAR, company VARCHAR,
 job_text TEXT NOT NULL, status VARCHAR NOT NULL, match_rate INTEGER NOT NULL,
 band VARCHAR NOT NULL, excluded_json TEXT NOT NULL, report_json TEXT NOT NULL, notes TEXT)"""


def test_db_upgrade_adds_llm_json(tmp_path: Path) -> None:
    engine = make_engine(Settings(data_dir=tmp_path / "data"))
    with engine.begin() as conn:
        conn.exec_driver_sql(OLD_SCANS)
        conn.exec_driver_sql(
            "INSERT INTO scans VALUES "
            "('a','t','t','r',NULL,NULL,NULL,'j','saved',5,'low','[]','{}',NULL)"
        )
    init_db(engine)
    init_db(engine)
    with engine.connect() as conn:
        cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(scans)")}
        assert "llm_json" in cols
        row = conn.execute(text("SELECT id, llm_json FROM scans")).all()
    assert [tuple(r) for r in row] == [("a", None)]
