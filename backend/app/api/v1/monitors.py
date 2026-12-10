import asyncio
from math import ceil
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import User
from app.models.enums import MonitorStatus, RoleName
from app.monitoring.engine import perform_check
from app.monitoring.registry import running
from app.repositories import monitors as repo
from app.schemas.monitor import (
    CheckNowResponse, CheckResultOut, CheckResultPage, MonitorCreate, MonitorOut, MonitorPage, MonitorStats, MonitorUpdate,
)
from app.services import monitors as service

router = APIRouter(prefix="/monitors", tags=["monitors"])
can_write = require_roles(RoleName.TECHNICIAN)  # técnico y administrador


@router.get("", response_model=MonitorPage)
def list_monitors(
    q: str | None = Query(None, max_length=100),
    check_type: Literal["http", "https", "tcp"] | None = None,
    status_filter: MonitorStatus | None = Query(None, alias="status"),
    enabled: bool | None = None,
    archived: bool = False,
    asset_id: int | None = None,
    sort: Literal["name", "check_type", "current_status", "last_checked_at", "created_at"] = "name",
    order: Literal["asc", "desc"] = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MonitorPage:
    items, total = repo.list_monitors(
        db, q=q, check_type=check_type, status=status_filter.value if status_filter else None, enabled=enabled,
        archived=archived, asset_id=asset_id, sort=sort, order=order, page=page, page_size=page_size,
    )
    return MonitorPage(
        items=[service.to_out(m, user) for m in items], total=total, page=page, page_size=page_size,
        pages=ceil(total / page_size) if total else 0,
    )


@router.post("", response_model=MonitorOut, status_code=201)
def create_monitor(payload: MonitorCreate, db: Session = Depends(get_db), actor: User = Depends(can_write)) -> MonitorOut:
    return service.to_out(service.create_monitor(db, payload, actor), actor)


@router.get("/{monitor_id}", response_model=MonitorOut)
def get_monitor(monitor_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MonitorOut:
    return service.to_out(service.get_or_404(db, monitor_id), user)


@router.patch("/{monitor_id}", response_model=MonitorOut)
def update_monitor(monitor_id: int, payload: MonitorUpdate, db: Session = Depends(get_db), actor: User = Depends(can_write)) -> MonitorOut:
    monitor = service.get_or_404(db, monitor_id)
    return service.to_out(service.update_monitor(db, monitor, payload, actor), actor)


@router.delete("/{monitor_id}", response_model=MonitorOut)
def archive_monitor(monitor_id: int, db: Session = Depends(get_db), actor: User = Depends(can_write)) -> MonitorOut:
    """Archiva (eliminación lógica): conserva el historial de comprobaciones."""
    return service.to_out(service.archive_monitor(db, service.get_or_404(db, monitor_id), actor), actor)


@router.post("/{monitor_id}/restore", response_model=MonitorOut)
def restore_monitor(monitor_id: int, db: Session = Depends(get_db), actor: User = Depends(can_write)) -> MonitorOut:
    """Restaura el monitor PAUSADO; hay que reactivarlo explícitamente."""
    return service.to_out(service.restore_monitor(db, service.get_or_404(db, monitor_id), actor), actor)


@router.post("/{monitor_id}/check", response_model=CheckNowResponse)
async def check_now(monitor_id: int, actor: User = Depends(can_write)) -> CheckNowResponse:
    """Ejecuta una comprobación inmediata. No bloquea la API: la red es asíncrona y la BD va en hilos."""
    spec = await asyncio.to_thread(service.prepare_manual_check, monitor_id, actor.id)
    try:
        outcome = await perform_check(spec)
        recorded = await asyncio.to_thread(service.record_result, monitor_id, outcome)
    finally:
        running.end(monitor_id)
    if recorded is None:  # el monitor se eliminó durante la comprobación
        from app.core.errors import NotFoundError

        raise NotFoundError("Monitor no encontrado")
    return await asyncio.to_thread(service.load_check_response, monitor_id, recorded.result_id, actor)


@router.get("/{monitor_id}/history", response_model=CheckResultPage)
def monitor_history(
    monitor_id: int,
    status_filter: MonitorStatus | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> CheckResultPage:
    service.get_or_404(db, monitor_id)
    items, total = repo.history(db, monitor_id, status_filter.value if status_filter else None, page, page_size)
    return CheckResultPage(
        items=[CheckResultOut.model_validate(r) for r in items], total=total, page=page, page_size=page_size,
        pages=ceil(total / page_size) if total else 0,
    )


@router.get("/{monitor_id}/stats", response_model=MonitorStats)
def monitor_stats(monitor_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> MonitorStats:
    service.get_or_404(db, monitor_id)
    return MonitorStats(**service.get_stats(db, monitor_id))
