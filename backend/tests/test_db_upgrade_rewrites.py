from pathlib import Path

from sqlalchemy import text
from test_db_upgrade import OLD_SCANS

from app.config import Settings
from app.db.session import init_db, make_engine

OLD_REWRITES = """CREATE TABLE rewrites (
 id VARCHAR PRIMARY KEY, scan_id VARCHAR NOT NULL, resume_id VARCHAR NOT NULL,
 created_at VARCHAR NOT NULL, updated_at VARCHAR NOT NULL, status VARCHAR NOT NULL,
 engine VARCHAR NOT NULL, engine_version VARCHAR NOT NULL, taxonomy_version VARCHAR NOT NULL,
 source_sha256 VARCHAR NOT NULL, model_json TEXT NOT NULL, draft_json TEXT NOT NULL,
 options_json TEXT NOT NULL, estimate_json TEXT NOT NULL, applied_scan_id VARCHAR,
 applied_resume_id VARCHAR)"""


def test_old_schema_gets_rewrites_table(tmp_path: Path) -> None:
    engine = make_engine(Settings(data_dir=tmp_path / "data"))
    with engine.begin() as conn:
        conn.exec_driver_sql(OLD_SCANS)
    init_db(engine)
    init_db(engine)
    with engine.connect() as conn:
        cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(rewrites)")}
        idx = {r[1] for r in conn.exec_driver_sql("PRAGMA index_list(rewrites)")}
    assert {"model_sha256", "implications_version", "applied_scan_id", "draft_json"} <= cols
    assert "ix_rewrites_scan_id" in idx


def test_early_rewrites_table_gets_new_columns(tmp_path: Path) -> None:
    engine = make_engine(Settings(data_dir=tmp_path / "data"))
    with engine.begin() as conn:
        conn.exec_driver_sql(OLD_REWRITES)
        conn.exec_driver_sql(
            "INSERT INTO rewrites VALUES "
            "('r','s','x','t','t','draft','deterministic','1','1','h','{}','{}','{}','{}',NULL,NULL)"
        )
    init_db(engine)
    init_db(engine)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT id, model_sha256, implications_version FROM rewrites"))
        assert [tuple(r) for r in row] == [("r", "", "")]


def test_user_location_column_added_idempotently(tmp_path: Path) -> None:
    """Plan 17a2: an old rewrites table gains user_location_json ('' = none); drafts survive."""
    engine = make_engine(Settings(data_dir=tmp_path / "data"))
    with engine.begin() as conn:
        conn.exec_driver_sql(OLD_REWRITES)
        conn.exec_driver_sql(
            "INSERT INTO rewrites VALUES "
            "('r','s','x','t','t','draft','deterministic','1','1','h','{}','{}','{}','{}',NULL,NULL)"
        )
    init_db(engine)
    init_db(engine)
    with engine.connect() as conn:
        cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(rewrites)")}
        row = conn.execute(text("SELECT id, user_location_json FROM rewrites")).all()
    assert "user_location_json" in cols and [tuple(r) for r in row] == [("r", "")]
