"""Eventos, alertas e historial global de comprobaciones."""

from datetime import datetime
from math import ceil
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models import Alert, Event, User
from app.models.enums import EventType, MonitorStatus, RoleName, Severity
from app.repositories import incidents as repo
from app.schemas.incident import (
    AlertOut, AlertPage, AlertReadUpdate, EventOut, EventPage, HistoryEntry, HistoryPage, MarkAllResult, UnreadCount,
)

events_router = APIRouter(prefix="/events", tags=["events"])
alerts_router = APIRouter(prefix="/alerts", tags=["alerts"])
history_router = APIRouter(prefix="/history", tags=["history"])
can_write = require_roles(RoleName.TECHNICIAN)  # técnico y administrador; consulta solo lee


def _pages(total: int, page_size: int) -> int:
    return ceil(total / page_size) if total else 0


def _event_out(e: Event, name: str | None) -> EventOut:
    return EventOut(
        id=e.id, monitor_id=e.monitor_id, monitor_name=name, event_type=e.event_type, previous_status=e.previous_status,
        new_status=e.new_status, message=e.message, created_at=e.created_at,
    )


def _alert_out(a: Alert, name: str | None) -> AlertOut:
    return AlertOut(
        id=a.id, monitor_id=a.monitor_id, monitor_name=name, event_id=a.event_id, severity=a.severity, title=a.title,
        description=a.description, is_read=a.is_read, created_at=a.created_at,
    )


@events_router.get("", response_model=EventPage)
def list_events(
    monitor_id: int | None = None,
    event_type: EventType | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> EventPage:
    rows, total = repo.list_events(
        db, monitor_id=monitor_id, event_type=event_type.value if event_type else None,
        since=since, until=until, page=page, page_size=page_size,
    )
    return EventPage(items=[_event_out(e, n) for e, n in rows], total=total, page=page, page_size=page_size, pages=_pages(total, page_size))


@alerts_router.get("", response_model=AlertPage)
def list_alerts(
    unread: bool | None = Query(None, description="true = solo no leídas, false = solo leídas, omitido = todas"),
    severity: Severity | None = None,
    monitor_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> AlertPage:
    rows, total = repo.list_alerts(
        db, unread=unread, severity=severity.value if severity else None, monitor_id=monitor_id, page=page, page_size=page_size
    )
    return AlertPage(items=[_alert_out(a, n) for a, n in rows], total=total, page=page, page_size=page_size, pages=_pages(total, page_size))


@alerts_router.get("/unread-count", response_model=UnreadCount)
def unread_count(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> UnreadCount:
    """Para el indicador de notificaciones internas. Declarado antes de /{alert_id}."""
    return UnreadCount(unread=repo.unread_count(db))


@alerts_router.post("/mark-all-read", response_model=MarkAllResult)
def mark_all_read(
    severity: Severity | None = None, monitor_id: int | None = None,
    db: Session = Depends(get_db), _: User = Depends(can_write),
) -> MarkAllResult:
    updated = repo.mark_all_read(db, severity=severity.value if severity else None, monitor_id=monitor_id)
    db.commit()
    return MarkAllResult(updated=updated)


@alerts_router.patch("/{alert_id}", response_model=AlertOut)
def set_alert_read(alert_id: int, payload: AlertReadUpdate, db: Session = Depends(get_db), _: User = Depends(can_write)) -> AlertOut:
    row = repo.get_alert(db, alert_id)
    if row is None:
        raise NotFoundError("Alerta no encontrada")
    alert, name = row
    alert.is_read = payload.is_read
    db.commit()
    db.refresh(alert)
    return _alert_out(alert, name)


@history_router.get("", response_model=HistoryPage)
def global_history(
    monitor_id: int | None = None,
    status_filter: MonitorStatus | None = Query(None, alias="status"),
    since: datetime | None = None,
    until: datetime | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> HistoryPage:
    rows, total = repo.history(
        db, monitor_id=monitor_id, status=status_filter.value if status_filter else None,
        since=since, until=until, page=page, page_size=page_size,
    )
    items = [
        HistoryEntry(
            id=r.id, monitor_id=r.monitor_id, monitor_name=name, status=r.status, http_status=r.http_status,
            response_time_ms=r.response_time_ms, duration_ms=r.duration_ms, error_message=r.error_message, checked_at=r.checked_at,
        )
        for r, name in rows
    ]
    return HistoryPage(items=items, total=total, page=page, page_size=page_size, pages=_pages(total, page_size))
