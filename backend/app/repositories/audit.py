from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.repositories.incidents import as_utc


def list_audit(db: Session, *, user_id, system, action, entity_type, entity_id, since, until, page, page_size):
    cond = []
    if user_id is not None:
        cond.append(AuditLog.user_id == user_id)
    if system:
        cond.append(AuditLog.user_id.is_(None))
    if action:
        cond.append(AuditLog.action == action)
    if entity_type:
        cond.append(AuditLog.entity_type == entity_type)
    if entity_id:
        cond.append(AuditLog.entity_id == entity_id)
    if since:
        cond.append(AuditLog.created_at >= as_utc(since))
    if until:
        cond.append(AuditLog.created_at <= as_utc(until))
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*cond)) or 0
    rows = db.execute(
        select(AuditLog, User.full_name, User.email).outerjoin(User, AuditLog.user_id == User.id).where(*cond)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return rows, total


def distinct_actions(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)))


def distinct_entity_types(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.entity_type).where(AuditLog.entity_type.is_not(None)).distinct().order_by(AuditLog.entity_type)))
