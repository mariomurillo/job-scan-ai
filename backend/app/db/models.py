from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    source_type: Mapped[str] = mapped_column(String, nullable=False)
    sha256: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    file_path: Mapped[str | None] = mapped_column(String, nullable=True)
    parsed_json: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)


class Scan(Base):
    __tablename__ = "scans"
    __table_args__ = (Index("ix_scans_created_at", "created_at"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
    resume_id: Mapped[str] = mapped_column(
        String, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    parent_scan_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("scans.id", ondelete="SET NULL"), nullable=True
    )
    job_title: Mapped[str | None] = mapped_column(String, nullable=True)
    company: Mapped[str | None] = mapped_column(String, nullable=True)
    job_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="saved")
    match_rate: Mapped[int] = mapped_column(Integer, nullable=False)
    band: Mapped[str] = mapped_column(String, nullable=False)
    excluded_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    report_json: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    llm_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class LlmSetting(Base):
    """Single-row table (id = 1): active provider. Never stores secrets."""

    __tablename__ = "llm_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_llm_settings_single_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    provider: Mapped[str] = mapped_column(String, nullable=False, default="none")
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class LlmProviderSetting(Base):
    """Non-secret per-provider settings. API keys live only in the environment."""

    __tablename__ = "llm_provider_settings"

    provider: Mapped[str] = mapped_column(String, primary_key=True)
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    base_url: Mapped[str | None] = mapped_column(String, nullable=True)
    extra_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    consent_at: Mapped[str | None] = mapped_column(String, nullable=True)
    consent_target: Mapped[str | None] = mapped_column(String, nullable=True)
    resume_consent_at: Mapped[str | None] = mapped_column(String, nullable=True)  # plan 16d
    resume_consent_target: Mapped[str | None] = mapped_column(String, nullable=True)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class Rewrite(Base):
    """A generated resume draft with provenance (plan 16e). Holds user data, never keys."""

    __tablename__ = "rewrites"
    __table_args__ = (Index("ix_rewrites_scan_id", "scan_id"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    scan_id: Mapped[str] = mapped_column(
        String, ForeignKey("scans.id", ondelete="CASCADE"), nullable=False
    )
    resume_id: Mapped[str] = mapped_column(
        String, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="draft")
    engine: Mapped[str] = mapped_column(String, nullable=False, default="deterministic")
    engine_version: Mapped[str] = mapped_column(String, nullable=False, default="")
    taxonomy_version: Mapped[str] = mapped_column(String, nullable=False, default="")
    implications_version: Mapped[str] = mapped_column(String, nullable=False, default="")
    source_sha256: Mapped[str] = mapped_column(String, nullable=False, default="")
    model_sha256: Mapped[str] = mapped_column(String, nullable=False, default="")
    model_json: Mapped[str] = mapped_column(Text, nullable=False)
    draft_json: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    estimate_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    user_facts_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    max_facts: Mapped[int] = mapped_column(Integer, nullable=False, default=10, server_default="10")
    # user-confirmed location (plan 17a2); "" = none. Lives only in the draft.
    user_location_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    applied_scan_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("scans.id", ondelete="SET NULL"), nullable=True
    )
    applied_resume_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )


class LlmJdCache(Base):
    """Bounded deterministic cache of JD skill extractions (no resume data or secrets)."""

    __tablename__ = "llm_jd_cache"
    __table_args__ = (Index("ix_llm_jd_cache_created_at", "created_at"),)

    cache_key: Mapped[str] = mapped_column(String, primary_key=True)
    provider: Mapped[str] = mapped_column(String, nullable=False)
    model: Mapped[str] = mapped_column(String, nullable=False)
    prompt_version: Mapped[str] = mapped_column(String, nullable=False)
    skills_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
