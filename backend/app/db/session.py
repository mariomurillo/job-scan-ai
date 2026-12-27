from collections.abc import Iterator
from typing import Any

from fastapi import Request
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db.models import Base


def make_engine(settings: Settings) -> Engine:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(settings.effective_db_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn: Any, _record: Any) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute(f"PRAGMA journal_mode={settings.sqlite_journal_mode}")
        cur.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _ensure_columns(engine: Engine) -> None:
    """Add columns introduced after a database was created (idempotent, no Alembic)."""
    with engine.begin() as conn:
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(scans)")}
        if cols and "llm_json" not in cols:
            conn.exec_driver_sql("ALTER TABLE scans ADD COLUMN llm_json TEXT")
        # rewrites: columns added after the first 16e schema (idempotent)
        rcols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(rewrites)")}
        for name in ("model_sha256", "implications_version"):
            if rcols and name not in rcols:
                conn.exec_driver_sql(
                    f"ALTER TABLE rewrites ADD COLUMN {name} TEXT NOT NULL DEFAULT ''"
                )
        pcols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(llm_provider_settings)")}
        for name in ("resume_consent_at", "resume_consent_target"):  # plan 16d
            if pcols and name not in pcols:
                conn.exec_driver_sql(f"ALTER TABLE llm_provider_settings ADD COLUMN {name} TEXT")
        if rcols and "user_facts_json" not in rcols:  # plan 16c2
            conn.exec_driver_sql(
                "ALTER TABLE rewrites ADD COLUMN user_facts_json TEXT NOT NULL DEFAULT '[]'"
            )
        if rcols and "max_facts" not in rcols:  # per-draft facts limit
            conn.exec_driver_sql(
                "ALTER TABLE rewrites ADD COLUMN max_facts INTEGER NOT NULL DEFAULT 10"
            )
        if rcols and "user_location_json" not in rcols:  # plan 17a2
            conn.exec_driver_sql(
                "ALTER TABLE rewrites ADD COLUMN user_location_json TEXT NOT NULL DEFAULT ''"
            )


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    _ensure_columns(engine)


def get_db(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    db = factory()
    try:
        yield db
    finally:
        db.close()
