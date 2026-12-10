"""Auditoría: quién hizo qué y cuándo (usuarios y sistema). Solo administradores: contiene correos e IPs de acceso."""

from datetime import datetime
from math import ceil

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models import User
from app.repositories import audit as repo
from app.schemas.audit import AuditEntryOut, AuditFilters, AuditPage, FilterOption
from app.services.audit_labels import action_label

router = APIRouter(prefix="/audit", tags=["audit"])
admin_only = require_roles()  # solo administrador


@router.get("", response_model=AuditPage)
def list_audit(
    user_id: int | None = None,
    system: bool = Query(False, description="true = solo acciones del sistema (sin usuario)"),
    action: str | None = Query(None, max_length=60),
    entity_type: str | None = Query(None, max_length=60),
    entity_id: str | None = Query(None, max_length=60),
    since: datetime | None = None,
    until: datetime | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
) -> AuditPage:
    rows, total = repo.list_audit(
        db, user_id=user_id, system=system, action=action, entity_type=entity_type, entity_id=entity_id,
        since=since, until=until, page=page, page_size=page_size,
    )
    items = [
        AuditEntryOut(
            id=log.id, created_at=log.created_at, user_id=log.user_id, user_name=name, user_email=email, action=log.action,
            action_label=action_label(log.action), entity_type=log.entity_type, entity_id=log.entity_id, details=log.details,
        )
        for log, name, email in rows
    ]
    return AuditPage(items=items, total=total, page=page, page_size=page_size, pages=ceil(total / page_size) if total else 0)


@router.get("/filters", response_model=AuditFilters)
def audit_filters(db: Session = Depends(get_db), _: User = Depends(admin_only)) -> AuditFilters:
    """Valores realmente presentes en la auditoría, para los desplegables de filtro."""
    return AuditFilters(
        actions=[FilterOption(value=a, label=action_label(a)) for a in repo.distinct_actions(db)],
        entity_types=repo.distinct_entity_types(db),
    )
