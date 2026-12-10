from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Alert, CheckResult, Event, Monitor


def as_utc(value: datetime | None) -> datetime | None:
    """Los filtros de fecha sin zona horaria se interpretan como UTC."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def list_events(db: Session, *, monitor_id, event_type, since, until, page, page_size):
    cond = []
    if monitor_id is not None:
        cond.append(Event.monitor_id == monitor_id)
    if event_type:
        cond.append(Event.event_type == event_type)
    if since:
        cond.append(Event.created_at >= as_utc(since))
    if until:
        cond.append(Event.created_at <= as_utc(until))
    total = db.scalar(select(func.count()).select_from(Event).where(*cond)) or 0
    rows = db.execute(
        select(Event, Monitor.name).outerjoin(Monitor, Event.monitor_id == Monitor.id).where(*cond)
        .order_by(Event.created_at.desc(), Event.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return rows, total


def list_alerts(db: Session, *, unread, severity, monitor_id, page, page_size):
    cond = []
    if unread is True:
        cond.append(Alert.is_read.is_(False))
    elif unread is False:
        cond.append(Alert.is_read.is_(True))
    if severity:
        cond.append(Alert.severity == severity)
    if monitor_id is not None:
        cond.append(Alert.monitor_id == monitor_id)
    total = db.scalar(select(func.count()).select_from(Alert).where(*cond)) or 0
    rows = db.execute(
        select(Alert, Monitor.name).outerjoin(Monitor, Alert.monitor_id == Monitor.id).where(*cond)
        .order_by(Alert.created_at.desc(), Alert.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return rows, total


def get_alert(db: Session, alert_id: int):
    return db.execute(
        select(Alert, Monitor.name).outerjoin(Monitor, Alert.monitor_id == Monitor.id).where(Alert.id == alert_id)
    ).first()


def unread_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Alert).where(Alert.is_read.is_(False))) or 0


def mark_all_read(db: Session, *, severity, monitor_id) -> int:
    stmt = update(Alert).where(Alert.is_read.is_(False))
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if monitor_id is not None:
        stmt = stmt.where(Alert.monitor_id == monitor_id)
    return db.execute(stmt.values(is_read=True)).rowcount or 0


def history(db: Session, *, monitor_id, status, since, until, page, page_size):
    cond = []
    if monitor_id is not None:
        cond.append(CheckResult.monitor_id == monitor_id)
    if status:
        cond.append(CheckResult.status == status)
    if since:
        cond.append(CheckResult.checked_at >= as_utc(since))
    if until:
        cond.append(CheckResult.checked_at <= as_utc(until))
    total = db.scalar(select(func.count()).select_from(CheckResult).where(*cond)) or 0
    rows = db.execute(
        select(CheckResult, Monitor.name).join(Monitor, CheckResult.monitor_id == Monitor.id).where(*cond)
        .order_by(CheckResult.checked_at.desc(), CheckResult.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return rows, total
