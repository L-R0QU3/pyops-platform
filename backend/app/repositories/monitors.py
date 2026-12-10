from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import CheckResult, Monitor

SORT_FIELDS = {
    "name": Monitor.name,
    "check_type": Monitor.check_type,
    "current_status": Monitor.current_status,
    "last_checked_at": Monitor.last_checked_at,
    "created_at": Monitor.created_at,
}


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_by_id(db: Session, monitor_id: int) -> Monitor | None:
    return db.scalar(select(Monitor).options(joinedload(Monitor.asset)).where(Monitor.id == monitor_id))


def list_monitors(
    db: Session, *, q: str | None, check_type: str | None, status: str | None, enabled: bool | None,
    archived: bool, asset_id: int | None, sort: str, order: str, page: int, page_size: int,
) -> tuple[list[Monitor], int]:
    cond = [Monitor.is_archived.is_(archived)]
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        cond.append(or_(Monitor.name.ilike(pattern, escape="\\"), Monitor.target.ilike(pattern, escape="\\")))
    if check_type:
        cond.append(Monitor.check_type == check_type)
    if status:
        cond.append(Monitor.current_status == status)
    if enabled is not None:
        cond.append(Monitor.is_enabled.is_(enabled))
    if asset_id is not None:
        cond.append(Monitor.asset_id == asset_id)
    total = db.scalar(select(func.count()).select_from(Monitor).where(*cond)) or 0
    col = SORT_FIELDS[sort]
    ordering = col.desc().nulls_last() if order == "desc" else col.asc().nulls_last()
    rows = db.scalars(
        select(Monitor).options(joinedload(Monitor.asset)).where(*cond)
        .order_by(ordering, Monitor.id.asc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(rows), total


def history(db: Session, monitor_id: int, status: str | None, page: int, page_size: int) -> tuple[list[CheckResult], int]:
    cond = [CheckResult.monitor_id == monitor_id]
    if status:
        cond.append(CheckResult.status == status)
    total = db.scalar(select(func.count()).select_from(CheckResult).where(*cond)) or 0
    rows = db.scalars(
        select(CheckResult).where(*cond).order_by(CheckResult.checked_at.desc(), CheckResult.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(rows), total


def stats(db: Session, monitor_id: int, since: datetime) -> tuple[int, int, int, float | None]:
    """(comprobaciones, conocidas (no UNKNOWN), disponibles (ONLINE/WARNING), media de respuesta ms)."""
    row = db.execute(
        select(
            func.count(),
            func.count().filter(CheckResult.status != "UNKNOWN"),
            func.count().filter(CheckResult.status.in_(("ONLINE", "WARNING"))),
            func.avg(CheckResult.response_time_ms),
        ).where(CheckResult.monitor_id == monitor_id, CheckResult.checked_at >= since)
    ).one()
    return row[0], row[1], row[2], float(row[3]) if row[3] is not None else None
