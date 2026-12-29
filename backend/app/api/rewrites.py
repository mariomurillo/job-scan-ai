"""Rewrite draft endpoints (plan 16e). State-changing routes get the local-only protections."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.rewrite.export import Format
from app.rewrite_api_schemas import (
    ApplyOut,
    EligibilityOut,
    EmptyBody,
    FactContextPreviewIn,
    FactContextPreviewOut,
    FactNoteSuggestionIn,
    FactNoteSuggestionOut,
    FactsLimitIn,
    FactsOut,
    FactSuggestionIn,
    FactSuggestionOut,
    RewriteCreate,
    RewriteList,
    RewriteOut,
    RewritePatch,
)
from app.schemas import UserFactIn, UserLocationIn
from app.security import RateLimiter, require_local_client, require_local_origin
from app.services import (
    rewrite_apply,
    rewrite_export,
    rewrite_fact_suggestions,
    rewrite_facts,
    rewrite_location,
    rewrite_service,
)

_LIMITER_ATTR = "rewrite_limiter"


def _guard(request: Request) -> None:
    require_local_origin(request)
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        require_local_client(request)
        origin = request.headers.get("origin")
        if origin and request.method != "POST":
            host = request.headers.get("host", "").strip().lower()
            allowed = set(request.app.state.settings.cors_origins)
            if origin not in allowed and origin.split("://", 1)[-1].lower() != host:
                raise AppError("forbidden_origin", "Origin not allowed.", 403)


def _db(request: Request) -> Any:
    with request.app.state.session_factory() as db:
        yield db


DbDep = Annotated[Session, Depends(_db)]
router = APIRouter(tags=["rewrites"], dependencies=[Depends(_guard)])


def _limit(request: Request) -> None:
    st = request.app.state
    if not hasattr(st, _LIMITER_ATTR):
        setattr(st, _LIMITER_ATTR, RateLimiter(max(1, st.settings.rewrite_rate_limit)))
    getattr(st, _LIMITER_ATTR).check()


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


@router.get("/scans/{scan_id}/rewrite/eligibility", response_model=EligibilityOut)
def eligibility(scan_id: str, request: Request, db: DbDep) -> EligibilityOut:
    return rewrite_service.eligibility(db, _settings(request), request.app.state.llm_keys, scan_id)


@router.post("/scans/{scan_id}/rewrite", response_model=RewriteOut, status_code=201)
def create_rewrite(
    scan_id: str, request: Request, db: DbDep, body: RewriteCreate | None = None
) -> RewriteOut:
    _limit(request)
    return rewrite_service.create(
        db,
        _settings(request),
        scan_id,
        body or RewriteCreate(),
        request.app.state.llm_keys,
    )


@router.get("/scans/{scan_id}/rewrites", response_model=RewriteList)
def list_rewrites(scan_id: str, db: DbDep) -> RewriteList:
    return rewrite_service.list_for_scan(db, scan_id)


@router.get("/rewrites/{rid}", response_model=RewriteOut)
def get_rewrite(rid: str, db: DbDep) -> RewriteOut:
    return rewrite_service.get(db, rid)


@router.patch("/rewrites/{rid}", response_model=RewriteOut)
def patch_rewrite(rid: str, body: RewritePatch, request: Request, db: DbDep) -> RewriteOut:
    return rewrite_service.decide(db, _settings(request), rid, body)


@router.post("/rewrites/{rid}/regenerate", response_model=RewriteOut)
def regenerate(rid: str, request: Request, db: DbDep, body: EmptyBody | None = None) -> RewriteOut:
    _limit(request)
    return rewrite_service.regenerate(db, _settings(request), rid)


@router.post("/rewrites/{rid}/apply", response_model=ApplyOut, status_code=201)
def apply_rewrite(rid: str, request: Request, db: DbDep, body: EmptyBody | None = None) -> ApplyOut:
    return rewrite_apply.apply(db, _settings(request), rid)


@router.post("/rewrites/{rid}/export")
def export_rewrite(
    rid: str,
    request: Request,
    db: DbDep,
    format: Format = "docx",
    body: EmptyBody | None = None,
) -> Response:
    _limit(request)
    out = rewrite_export.export(db, _settings(request), rid, format)
    headers = {
        "Content-Disposition": f'attachment; filename="{out.filename}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if out.long_document:
        headers["X-ResuMatch-Warning"] = "long_document"
    return Response(content=out.data, media_type=out.media_type, headers=headers)


@router.delete("/rewrites/{rid}", status_code=204)
def delete_rewrite(rid: str, db: DbDep) -> Response:
    rewrite_service.delete(db, rid)
    return Response(status_code=204)


@router.get("/rewrites/{rid}/facts", response_model=FactsOut)
def list_facts(rid: str, db: DbDep) -> FactsOut:
    return rewrite_facts.list_facts(db, rid)


@router.post("/rewrites/{rid}/facts", response_model=RewriteOut, status_code=201)
def add_fact(rid: str, body: UserFactIn, request: Request, db: DbDep) -> RewriteOut:
    _limit(request)
    return rewrite_facts.add_fact(db, _settings(request), rid, body)


@router.post(
    "/rewrites/{rid}/facts/suggest/context-preview",
    response_model=FactContextPreviewOut,
)
def preview_fact_context(
    rid: str, body: FactContextPreviewIn, request: Request, db: DbDep
) -> FactContextPreviewOut:
    _limit(request)
    return rewrite_fact_suggestions.preview_context(
        db, _settings(request), request.app.state.llm_keys, rid, body
    )


@router.post(
    "/rewrites/{rid}/facts/suggest",
    response_model=FactSuggestionOut,
    response_model_exclude_defaults=True,
)
def suggest_fact(
    rid: str, body: FactSuggestionIn, request: Request, db: DbDep
) -> FactSuggestionOut:
    _limit(request)
    return rewrite_fact_suggestions.suggest(
        db, _settings(request), request.app.state.llm_keys, rid, body
    )


@router.post(
    "/rewrites/{rid}/facts/suggest-note",
    response_model=FactNoteSuggestionOut,
)
def suggest_fact_note(
    rid: str, body: FactNoteSuggestionIn, request: Request, db: DbDep
) -> FactNoteSuggestionOut:
    _limit(request)
    return rewrite_fact_suggestions.suggest_note(
        db, _settings(request), request.app.state.llm_keys, rid, body
    )


@router.delete("/rewrites/{rid}/facts/{fid}", response_model=RewriteOut)
def delete_fact(rid: str, fid: str, request: Request, db: DbDep) -> RewriteOut:
    return rewrite_facts.delete_fact(db, _settings(request), rid, fid)


@router.patch("/rewrites/{rid}/facts/limit", response_model=RewriteOut)
def set_facts_limit(rid: str, body: FactsLimitIn, request: Request, db: DbDep) -> RewriteOut:
    _limit(request)
    return rewrite_facts.set_limit(db, rid, body)


@router.put("/rewrites/{rid}/location", response_model=RewriteOut)
def put_location(rid: str, body: UserLocationIn, request: Request, db: DbDep) -> RewriteOut:
    _limit(request)
    return rewrite_location.set_location(db, _settings(request), rid, body)


@router.delete("/rewrites/{rid}/location", response_model=RewriteOut)
def delete_location(rid: str, request: Request, db: DbDep) -> RewriteOut:
    return rewrite_location.delete_location(db, _settings(request), rid)
