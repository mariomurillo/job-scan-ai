from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Resume, Scan
from app.errors import AppError

STATUSES = ("saved", "applied", "interviewing", "offer", "rejected")
BANDS = ("low", "medium", "high")
MAX_HOPS = 50


def get_stats(db: Session) -> dict[str, object]:
    total = db.scalar(select(func.count()).select_from(Scan)) or 0
    rates = list(db.scalars(select(Scan.match_rate)).all())
    average = (sum(rates) * 2 + len(rates)) // (2 * len(rates)) if rates else 0
    by_status = dict.fromkeys(STATUSES, 0)
    for status, n in db.execute(select(Scan.status, func.count()).group_by(Scan.status)).all():
        by_status[status] = n
    by_band = dict.fromkeys(BANDS, 0)
    for band, n in db.execute(select(Scan.band, func.count()).group_by(Scan.band)).all():
        by_band[band] = n
    return {
        "total": total,
        "average_match_rate": average,
        "best_match_rate": max(rates) if rates else 0,
        "by_status": by_status,
        "by_band": by_band,
    }


def get_lineage(db: Session, scan_id: str) -> list[Scan]:
    row = db.get(Scan, scan_id)
    if row is None:
        raise AppError("not_found", "Scan not found.", 404)
    root = row
    for _ in range(MAX_HOPS):
        if root.parent_scan_id is None:
            break
        parent = db.get(Scan, root.parent_scan_id)
        if parent is None:
            break
        root = parent
    found: dict[str, Scan] = {root.id: root}
    frontier = [root.id]
    while frontier and len(found) <= 1000:
        children = db.scalars(select(Scan).where(Scan.parent_scan_id.in_(frontier))).all()
        frontier = []
        for child in children:
            if child.id not in found:
                found[child.id] = child
                frontier.append(child.id)
    return sorted(found.values(), key=lambda s: (s.created_at, s.id))


def purge(
    db: Session,
    settings: Settings,
    *,
    orphan_resumes: bool,
    scans_older_than_days: int | None,
) -> dict[str, int]:
    deleted_scans = 0
    deleted_resumes = 0
    freed = 0
    if scans_older_than_days is not None:
        from datetime import UTC, datetime, timedelta

        cutoff = (datetime.now(UTC) - timedelta(days=scans_older_than_days)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        old = db.scalars(select(Scan).where(Scan.created_at < cutoff)).all()
        for scan in old:
            db.delete(scan)
        deleted_scans = len(old)
        db.commit()
    paths: list[Path] = []
    if orphan_resumes:
        used = select(Scan.resume_id)
        orphans = db.scalars(select(Resume).where(Resume.id.not_in(used))).all()
        for res in orphans:
            if res.file_path:
                paths.append(Path(res.file_path))
            db.delete(res)
        deleted_resumes = len(orphans)
        db.commit()
    for p in paths:
        freed += _unlink(p)
    freed += _purge_strays(db, settings)
    return {
        "deleted_resumes": deleted_resumes,
        "deleted_scans": deleted_scans,
        "freed_bytes": freed,
    }


def _unlink(path: Path) -> int:
    try:
        size = path.stat().st_size
        path.unlink()
    except OSError:
        return 0
    return size


def _purge_strays(db: Session, settings: Settings) -> int:
    uploads = settings.data_dir / "uploads"
    if not uploads.is_dir():
        return 0
    referenced = {
        Path(p).resolve() for p in db.scalars(select(Resume.file_path)).all() if p is not None
    }
    freed = 0
    for f in uploads.iterdir():
        if f.is_file() and f.resolve() not in referenced:
            freed += _unlink(f)
    return freed
