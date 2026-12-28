import hashlib
import json
import logging
import os
import time
import uuid
from datetime import datetime
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api_schemas import ScanPatch, ScanSummary
from app.checks import run_checks
from app.config import Settings
from app.db.models import LlmJdCache, Resume, Scan
from app.errors import AppError
from app.llm import get_extractor
from app.llm.base import ExtractedSkill, SkillExtractor
from app.llm.errors import MESSAGES, ProviderError, budget_for
from app.llm.keys import KeyStore
from app.llm.merge import merge_llm_skills
from app.llm.prompt import PROMPT_VERSION
from app.llm.settings_store import resolve
from app.nlp import analyze_job, normalize_text
from app.schemas import (
    AppStatus,
    CheckResult,
    GroupSummary,
    JobAnalysis,
    ParsedDocument,
    ScanReport,
    SkillMatch,
)
from app.scoring import compute_match_rate, match_skills
from app.services.resume_service import now_iso

logger = logging.getLogger("resumatch.scan")


def _group_summary(skills: list[SkillMatch], checks: list[CheckResult]) -> list[GroupSummary]:
    def check_group(group: str) -> GroupSummary:
        items = [c for c in checks if c.group == group]
        return GroupSummary(
            group=group,
            total=len(items),
            issues=sum(1 for c in items if c.status in ("warn", "fail")),
        )

    def skill_group(group: str, category: str) -> GroupSummary:
        items = [s for s in skills if s.category == category and not s.excluded]
        return GroupSummary(
            group=group,
            total=len(items),
            issues=sum(1 for s in items if not s.matched),
        )

    return [
        check_group("searchability"),
        skill_group("hard_skills", "hard"),
        skill_group("soft_skills", "soft"),
        check_group("recruiter"),
        check_group("formatting"),
    ]


def _build_report(
    *,
    scan_id: str,
    created_at: datetime,
    resume_id: str,
    resume: ParsedDocument,
    job: JobAnalysis,
    excluded: set[str],
    status: AppStatus,
    parent_scan_id: str | None,
    job_title: str | None,
    company: str | None,
    timings: dict[str, float] | None = None,
) -> ScanReport:
    t0 = time.perf_counter()
    skills = match_skills(job, resume, excluded)
    t1 = time.perf_counter()
    checks = run_checks(resume, job)
    t2 = time.perf_counter()
    rate, band, breakdown = compute_match_rate(skills, checks, job)
    if timings is not None:
        timings["match"] = (t1 - t0) * 1000
        timings["checks"] = (t2 - t1) * 1000
    return ScanReport(
        id=scan_id,
        created_at=created_at,
        parent_scan_id=parent_scan_id,
        resume_id=resume_id,
        job_title=job_title,
        company=company,
        status=status,
        match_rate=rate,
        band=band,
        score_breakdown=breakdown,
        skills=skills,
        checks=checks,
        group_summary=_group_summary(skills, checks),
        resume_text=resume.text,
        job_text=job.text,
        resume_source_type=resume.source_type,
        excluded_skills=sorted(excluded),
        warnings=[*resume.warnings, *job.warnings],
    )


def _extract_llm(
    db: Session, settings: Settings | None, keys: KeyStore | None, job_text: str
) -> tuple[dict[str, Any] | None, list[str]]:
    """Call the active provider once. Returns (record, warnings). Never raises."""
    try:
        resolved = resolve(db, settings or Settings(), keys or KeyStore(os.environ))
        if resolved.provider != "none" and not resolved.usable:
            logger.debug(
                "event=scan_llm operation=scan stage=resolve outcome=skipped reason=not_configured"
            )
            return None, ["llm_not_configured"]
        extractor = get_extractor(resolved)
        if extractor.name == "none":
            # usable config but the adapter rejected it (get_extractor fell back)
            logger.debug(
                "event=scan_llm operation=scan stage=resolve "
                "outcome=skipped reason=adapter_unavailable"
            )
            return None, ["llm_not_configured"] if resolved.provider != "none" else []
    except Exception:
        logger.warning(
            "event=scan_llm operation=scan stage=resolve "
            "outcome=failed error=config fallback=deterministic"
        )
        return None, ["llm_unavailable"]

    cache_key = hashlib.sha256(
        f"{PROMPT_VERSION}|{resolved.provider}|{resolved.model}|{job_text}".encode()
    ).hexdigest()
    try:
        cached = db.get(LlmJdCache, cache_key)
        if cached is not None:
            skills = json.loads(cached.skills_json)
            logger.info("event=scan_llm operation=scan stage=cache outcome=hit cache_hit=1")
            return (
                {"provider": resolved.provider, "model": resolved.model, "skills": skills},
                [f"llm:{resolved.provider}"],
            )
    except Exception:
        logger.warning("event=scan_llm operation=scan stage=cache_read outcome=failed error=cache")
    else:
        logger.debug("event=scan_llm operation=scan stage=cache outcome=miss cache_hit=0")

    record, warnings = _call_extractor(extractor, resolved.model, resolved.is_remote, job_text)
    if record is not None:
        try:
            existing = db.get(LlmJdCache, cache_key)
            now = now_iso()
            skills_json = json.dumps(record["skills"])
            if existing is not None:
                existing.skills_json = skills_json
                existing.created_at = now
            else:
                db.add(
                    LlmJdCache(
                        cache_key=cache_key,
                        provider=resolved.provider,
                        model=resolved.model,
                        prompt_version=PROMPT_VERSION,
                        skills_json=skills_json,
                        created_at=now,
                    )
                )
            db.flush()
            total = db.scalar(select(func.count()).select_from(LlmJdCache)) or 0
            if total > 200:
                oldest = db.scalars(
                    select(LlmJdCache)
                    .order_by(LlmJdCache.created_at.asc(), LlmJdCache.cache_key.asc())
                    .limit(total - 200)
                ).all()
                for row in oldest:
                    db.delete(row)
                db.flush()
        except Exception:
            logger.warning(
                "event=scan_llm operation=scan stage=cache_write outcome=failed error=cache"
            )
    return record, warnings


def _call_extractor(
    extractor: SkillExtractor, model: str, is_remote: bool, job_text: str
) -> tuple[dict[str, Any] | None, list[str]]:
    started = time.perf_counter()
    provider = (
        extractor.name
        if extractor.name
        in {"openai", "azure_openai", "anthropic", "gemini", "ollama", "openai_compat", "none"}
        else "unknown"
    )
    locality = "remote" if is_remote else "local"
    logger.debug(
        "event=scan_llm operation=scan stage=extract outcome=started provider=%s locality=%s",
        provider,
        locality,
    )
    try:
        skills = extractor.extract(job_text, budget_for(not is_remote))
        record = {
            "provider": extractor.name,
            "model": model,
            "skills": [s.model_dump() for s in skills],
        }
        logger.info(
            "event=scan_llm operation=scan stage=extract outcome=success provider=%s locality=%s "
            "duration_ms=%d accepted=%d fallback=none",
            provider,
            locality,
            int((time.perf_counter() - started) * 1000),
            len(skills),
        )
        return record, [f"llm:{extractor.name}"]
    except ProviderError as exc:
        code = exc.code if exc.code in MESSAGES else "provider_error"
        http_status = getattr(exc, "http_status", None)
        provider_code = getattr(exc, "provider_code", None)
        logger.warning(
            "event=scan_llm operation=scan stage=extract outcome=failed provider=%s locality=%s "
            "duration_ms=%d error=%s http_status=%s provider_code=%s fallback=deterministic",
            provider,
            locality,
            int((time.perf_counter() - started) * 1000),
            code,
            http_status if http_status is not None else "none",
            provider_code or "none",
        )
        return None, ["llm_unavailable"]
    except Exception:
        logger.warning(
            "event=scan_llm operation=scan stage=extract outcome=failed provider=%s locality=%s "
            "duration_ms=%d error=internal fallback=deterministic",
            provider,
            locality,
            int((time.perf_counter() - started) * 1000),
        )
        return None, ["llm_unavailable"]


def _apply_llm(job: JobAnalysis, record: dict[str, Any] | None, warnings: list[str]) -> JobAnalysis:
    if record is not None:
        try:
            skills = [ExtractedSkill.model_validate(x) for x in record.get("skills", [])]
            job = merge_llm_skills(job, skills)
        except Exception:
            logger.warning(
                "event=scan_llm operation=scan stage=apply outcome=failed error=invalid_response"
            )
    job.warnings.extend(warnings)
    return job


def _stored_llm(row: Scan) -> tuple[dict[str, Any] | None, list[str]]:
    """Rebuild (record, warnings) for a recompute from what the scan stored. No network."""
    warnings: list[str] = []
    try:
        prev = json.loads(row.report_json).get("warnings", [])
    except ValueError:
        prev = []
    warnings.extend(w for w in prev if w in ("llm_unavailable", "llm_not_configured"))
    record: dict[str, Any] | None = None
    if row.llm_json:
        record = json.loads(row.llm_json)
        warnings.append(f"llm:{record['provider']}")
    return record, warnings


def _get_scan(db: Session, scan_id: str) -> Scan:
    row = db.get(Scan, scan_id)
    if row is None:
        raise AppError("not_found", "Scan not found.", 404)
    return row


def _report_from_row(row: Scan) -> ScanReport:
    report = ScanReport.model_validate_json(row.report_json)
    report.status = cast(AppStatus, row.status)
    report.job_title = row.job_title
    report.company = row.company
    report.parent_scan_id = row.parent_scan_id
    return report


def create_scan(
    db: Session,
    *,
    resume_id: str,
    job_text: str,
    job_title: str | None,
    company: str | None,
    parent_scan_id: str | None,
    settings: Settings | None = None,
    keys: KeyStore | None = None,
    llm_reuse: tuple[dict[str, Any] | None, list[str]] | None = None,
) -> ScanReport:
    """`llm_reuse=(record, warnings)` reuses a stored extraction and skips the provider."""
    resume_row = db.get(Resume, resume_id)
    if resume_row is None:
        raise AppError("not_found", "Resume not found.", 404, "resume_id")
    if parent_scan_id is not None and db.get(Scan, parent_scan_id) is None:
        raise AppError("not_found", "Parent scan not found.", 404, "parent_scan_id")
    try:
        resume = ParsedDocument.model_validate_json(resume_row.parsed_json)
        timings: dict[str, float] = {}
        t0 = time.perf_counter()
        text = normalize_text(job_text)
        t1 = time.perf_counter()
        job = analyze_job(text, job_title, company)
        timings["parse"] = (t1 - t0) * 1000
        timings["analyze"] = (time.perf_counter() - t1) * 1000
        t_llm = time.perf_counter()
        if llm_reuse is not None:
            record, llm_warnings = llm_reuse
        else:
            record, llm_warnings = _extract_llm(db, settings, keys, job.text)
        timings["llm"] = (time.perf_counter() - t_llm) * 1000
        job = _apply_llm(job, record, llm_warnings)
        scan_id = str(uuid.uuid4())
        created = now_iso()
        final_title = job_title or job.job_title or None
        report = _build_report(
            scan_id=scan_id,
            created_at=datetime.fromisoformat(created),
            resume_id=resume_id,
            resume=resume,
            job=job,
            excluded=set(),
            status="saved",
            parent_scan_id=parent_scan_id,
            job_title=final_title,
            company=company,
            timings=timings,
        )
        db.add(
            Scan(
                id=scan_id,
                created_at=created,
                updated_at=created,
                resume_id=resume_id,
                parent_scan_id=parent_scan_id,
                job_title=final_title,
                company=company,
                job_text=text,
                status="saved",
                match_rate=report.match_rate,
                band=report.band,
                excluded_json="[]",
                report_json=report.model_dump_json(),
                llm_json=json.dumps(record) if record is not None else None,
                notes=None,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    logger.info(
        "event=scan_completed operation=scan stage=complete outcome=success duration_ms=%.1f",
        sum(timings.values()),
    )
    return report


def get_scan_report(db: Session, scan_id: str) -> ScanReport:
    return _report_from_row(_get_scan(db, scan_id))


def update_scan(
    db: Session,
    scan_id: str,
    patch: ScanPatch,
    settings: Settings | None = None,
    keys: KeyStore | None = None,
) -> ScanReport:
    row = _get_scan(db, scan_id)
    fields = patch.model_fields_set
    if not fields:
        raise AppError("validation_error", "Provide at least one field to update.", 422)
    try:
        recompute = False
        excluded = set(json.loads(row.excluded_json))
        if "status" in fields and patch.status is not None:
            row.status = patch.status
        if "notes" in fields:
            row.notes = patch.notes
        if "company" in fields:
            row.company = patch.company
        if "job_title" in fields and patch.job_title != row.job_title:
            row.job_title = patch.job_title
            recompute = True
        if "excluded_skills" in fields and patch.excluded_skills is not None:
            new_excluded = set(patch.excluded_skills)
            if new_excluded != excluded:
                excluded = new_excluded
                recompute = True
        if recompute:
            resume_row = db.get(Resume, row.resume_id)
            assert resume_row is not None
            resume = ParsedDocument.model_validate_json(resume_row.parsed_json)
            job = analyze_job(row.job_text, row.job_title, row.company)
            record, llm_warnings = _stored_llm(row)
            job = _apply_llm(job, record, llm_warnings)
            known = {s.canonical for s in job.skills}
            unknown = sorted(excluded - known)
            if unknown:
                raise AppError(
                    "unknown_skill",
                    f"Unknown skill(s): {', '.join(unknown)}.",
                    422,
                    "excluded_skills",
                )
            report = _build_report(
                scan_id=row.id,
                created_at=datetime.fromisoformat(row.created_at),
                resume_id=row.resume_id,
                resume=resume,
                job=job,
                excluded=excluded,
                status=cast(AppStatus, row.status),
                parent_scan_id=row.parent_scan_id,
                job_title=row.job_title,
                company=row.company,
            )
            row.match_rate = report.match_rate
            row.band = report.band
            row.excluded_json = json.dumps(sorted(excluded))
            row.report_json = report.model_dump_json()
        row.updated_at = now_iso()
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _report_from_row(row)


def delete_scan(db: Session, scan_id: str) -> None:
    row = _get_scan(db, scan_id)
    db.delete(row)
    db.commit()


def list_scans(
    db: Session, *, limit: int, offset: int, status: str | None, q: str | None
) -> tuple[list[ScanSummary], int]:
    cond = []
    if status:
        cond.append(Scan.status == status)
    if q:
        like = f"%{q.lower()}%"
        cond.append(
            func.lower(func.coalesce(Scan.job_title, "")).like(like)
            | func.lower(func.coalesce(Scan.company, "")).like(like)
        )
    total = db.scalar(select(func.count()).select_from(Scan).where(*cond)) or 0
    rows = db.execute(
        select(Scan, Resume.name)
        .join(Resume, Resume.id == Scan.resume_id)
        .where(*cond)
        .order_by(Scan.created_at.desc(), Scan.id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        ScanSummary(
            id=s.id,
            created_at=datetime.fromisoformat(s.created_at),
            job_title=s.job_title,
            company=s.company,
            match_rate=s.match_rate,
            band=s.band,
            status=s.status,
            resume_id=s.resume_id,
            resume_name=name,
            parent_scan_id=s.parent_scan_id,
        )
        for s, name in rows
    ]
    return items, total
