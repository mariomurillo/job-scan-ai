from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RESUMATCH_")

    data_dir: Path = Path("../data")
    db_url: str | None = None  # default: sqlite:///{data_dir}/jobscan.db
    sqlite_journal_mode: Literal["WAL", "DELETE"] = "WAL"
    max_upload_bytes: int = 5 * 1024 * 1024
    max_text_chars: int = 50_000
    min_job_text_chars: int = 100
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Non-secret LLM overrides (plan 13b). None/empty = not set: DB, then registry defaults.
    # API keys are NOT fields here: they are read by app.llm.keys.KeyStore only.
    llm_provider: str | None = None
    llm_url: str | None = None
    llm_model: str | None = None
    llm_remote_consent: bool = False  # 1 = consent for an env-provided remote provider
    rewrite_rate_limit: int = 10  # draft/export/fact calls per minute (e2e raises it)
    llm_resume_consent: bool = False  # 1 = resume-content consent for an env remote provider
    llm_allow_remote: bool = False  # alias of llm_remote_consent (plan 11 compatibility)
    log_level: str = "INFO"

    @field_validator("llm_provider", "llm_url", "llm_model", mode="before")
    @classmethod
    def _empty_is_unset(cls, v: object) -> object:
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @property
    def effective_db_url(self) -> str:
        return self.db_url or f"sqlite:///{self.data_dir}/jobscan.db"
