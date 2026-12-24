from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.session import get_db
from app.schemas import ScoreBand
from app.services import history_service

router = APIRouter(tags=["history"])


class StatsOut(BaseModel):
    total: int
    average_match_rate: int
    best_match_rate: int
    by_status: dict[str, int]
    by_band: dict[str, int]


class LineageItem(BaseModel):
    id: str
    created_at: str
    match_rate: int
    band: ScoreBand


class LineageOut(BaseModel):
    items: list[LineageItem]


class PurgeIn(BaseModel):
    orphan_resumes: bool = True
    scans_older_than_days: int | None = Field(default=None, ge=1)


class PurgeOut(BaseModel):
    deleted_resumes: int
    deleted_scans: int
    freed_bytes: int


@router.get("/scans/stats", response_model=StatsOut)
def stats(db: Session = Depends(get_db)) -> StatsOut:  # noqa: B008
    return StatsOut(**history_service.get_stats(db))


@router.get("/scans/{scan_id}/lineage", response_model=LineageOut)
def lineage(scan_id: str, db: Session = Depends(get_db)) -> LineageOut:  # noqa: B008
    rows = history_service.get_lineage(db, scan_id)
    return LineageOut(
        items=[
            LineageItem(id=r.id, created_at=r.created_at, match_rate=r.match_rate, band=r.band)
            for r in rows
        ]
    )


@router.post("/maintenance/purge", response_model=PurgeOut)
def purge(body: PurgeIn, request: Request, db: Session = Depends(get_db)) -> PurgeOut:  # noqa: B008
    settings: Settings = request.app.state.settings
    return PurgeOut(
        **history_service.purge(
            db,
            settings,
            orphan_resumes=body.orphan_resumes,
            scans_older_than_days=body.scans_older_than_days,
        )
    )
