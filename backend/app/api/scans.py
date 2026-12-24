from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.api_schemas import ScanCreate, ScanList, ScanPatch
from app.config import Settings
from app.db.session import get_db
from app.errors import AppError
from app.schemas import AppStatus, ScanReport
from app.services import scan_service

router = APIRouter(prefix="/scans", tags=["scans"])


@router.post("", response_model=ScanReport, status_code=201)
def create_scan(body: ScanCreate, request: Request, db: Session = Depends(get_db)) -> ScanReport:  # noqa: B008
    settings: Settings = request.app.state.settings
    if len(body.job_text) > settings.max_text_chars:
        raise AppError("text_too_long", "The job text is too long.", 422, "job_text")
    if len(body.job_text.strip()) < settings.min_job_text_chars:
        raise AppError(
            "job_text_too_short",
            f"The job description must have at least {settings.min_job_text_chars} characters.",
            422,
            "job_text",
        )
    return scan_service.create_scan(
        db,
        resume_id=body.resume_id,
        job_text=body.job_text,
        job_title=body.job_title,
        company=body.company,
        parent_scan_id=body.parent_scan_id,
        settings=settings,
        keys=request.app.state.llm_keys,
    )


@router.get("", response_model=ScanList)
def list_scans(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: AppStatus | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),  # noqa: B008
) -> ScanList:
    items, total = scan_service.list_scans(db, limit=limit, offset=offset, status=status, q=q)
    return ScanList(items=items, total=total)


@router.get("/{scan_id}", response_model=ScanReport)
def get_scan(scan_id: str, db: Session = Depends(get_db)) -> ScanReport:  # noqa: B008
    return scan_service.get_scan_report(db, scan_id)


@router.patch("/{scan_id}", response_model=ScanReport)
def patch_scan(
    scan_id: str,
    body: ScanPatch,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
) -> ScanReport:
    return scan_service.update_scan(
        db, scan_id, body, settings=request.app.state.settings, keys=request.app.state.llm_keys
    )


@router.delete("/{scan_id}", status_code=204)
def delete_scan(scan_id: str, db: Session = Depends(get_db)) -> Response:  # noqa: B008
    scan_service.delete_scan(db, scan_id)
    return Response(status_code=204)
