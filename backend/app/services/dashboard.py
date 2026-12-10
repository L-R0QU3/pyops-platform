"""Cálculo de los indicadores del dashboard. Todo proviene de la base de datos; nada es estático.

Definiciones (documentadas también en docs/API.md):
- Ventana: las últimas 24 horas en cubos por hora (incluye la hora actual, parcial).
- Disponibilidad: comprobaciones ONLINE o WARNING (el servicio respondió) sobre las que no son UNKNOWN.
  None cuando no hay comprobaciones: no se inventa un 100 %.
- Estados de monitores: solo monitores habilitados y no archivados.
- Incidentes: eventos WENT_OFFLINE, WARNING_DETECTED o EXECUTION_ERROR en la ventana.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Alert, Asset, CheckResult, Event, Monitor
from app.models.enums import EventType, MonitorStatus
from app.schemas.dashboard import (
    AvailabilityPoint,
    DashboardCheck,
    DashboardEvent,
    DashboardMonitor,
    DashboardSummary,
    DashboardTotals,
)

WINDOW_HOURS = 24
INCIDENT_TYPES = (EventType.WENT_OFFLINE.value, EventType.WARNING_DETECTED.value, EventType.EXECUTION_ERROR.value)
UP_STATUSES = (MonitorStatus.ONLINE.value, MonitorStatus.WARNING.value)
RECENT_LIMIT = 10
MONITOR_LIST_LIMIT = 50


def _pct(up: int, total: int) -> float | None:
    return round(up * 100 / total, 2) if total else None


def build_summary(db: Session, now: datetime | None = None) -> DashboardSummary:
    now = now or datetime.now(timezone.utc)
    current_hour = now.replace(minute=0, second=0, microsecond=0)
    window_start = current_hour - timedelta(hours=WINDOW_HOURS - 1)

    not_archived_monitors = Monitor.is_archived.is_(False)

    total_assets = db.scalar(select(func.count()).select_from(Asset).where(Asset.is_archived.is_(False))) or 0
    total_monitors = db.scalar(select(func.count()).select_from(Monitor).where(not_archived_monitors)) or 0
    disabled = (
        db.scalar(select(func.count()).select_from(Monitor).where(not_archived_monitors, Monitor.is_enabled.is_(False)))
        or 0
    )
    by_status = dict(
        db.execute(
            select(Monitor.current_status, func.count())
            .where(not_archived_monitors, Monitor.is_enabled.is_(True))
            .group_by(Monitor.current_status)
        ).all()
    )

    checks_total = db.scalar(select(func.count()).select_from(CheckResult)) or 0
    checks_24h = db.scalar(select(func.count()).select_from(CheckResult).where(CheckResult.checked_at >= window_start)) or 0
    incidents_24h = (
        db.scalar(
            select(func.count())
            .select_from(Event)
            .where(Event.created_at >= window_start, Event.event_type.in_(INCIDENT_TYPES))
        )
        or 0
    )
    alerts_unread = db.scalar(select(func.count()).select_from(Alert).where(Alert.is_read.is_(False))) or 0

    # Disponibilidad por hora (hora truncada en UTC, independiente de la zona horaria de la sesión).
    hour_col = func.date_trunc("hour", func.timezone("UTC", CheckResult.checked_at)).label("hour")
    known = CheckResult.status != MonitorStatus.UNKNOWN.value
    rows = db.execute(
        select(
            hour_col,
            func.count().filter(known).label("total"),
            func.count().filter(CheckResult.status.in_(UP_STATUSES)).label("up"),
        )
        .where(CheckResult.checked_at >= window_start)
        .group_by(hour_col)
    ).all()
    buckets = {r.hour.replace(tzinfo=timezone.utc): (r.total, r.up) for r in rows}
    series = []
    for i in range(WINDOW_HOURS):
        h = window_start + timedelta(hours=i)
        total, up = buckets.get(h, (0, 0))
        series.append(AvailabilityPoint(hour=h, checks=total, availability_percent=_pct(up, total)))
    overall_total = sum(t for t, _ in buckets.values())
    overall_up = sum(u for _, u in buckets.values())

    events = db.execute(
        select(Event, Monitor.name).outerjoin(Monitor, Event.monitor_id == Monitor.id).order_by(Event.created_at.desc(), Event.id.desc()).limit(RECENT_LIMIT)
    ).all()
    checks = db.execute(
        select(CheckResult, Monitor.name)
        .join(Monitor, CheckResult.monitor_id == Monitor.id)
        .order_by(CheckResult.checked_at.desc(), CheckResult.id.desc())
        .limit(RECENT_LIMIT)
    ).all()
    monitors = db.scalars(select(Monitor).where(not_archived_monitors).order_by(Monitor.name).limit(MONITOR_LIST_LIMIT)).all()

    return DashboardSummary(
        generated_at=now,
        window_hours=WINDOW_HOURS,
        totals=DashboardTotals(
            assets=total_assets,
            monitors=total_monitors,
            monitors_disabled=disabled,
            monitors_online=by_status.get(MonitorStatus.ONLINE.value, 0),
            monitors_offline=by_status.get(MonitorStatus.OFFLINE.value, 0),
            monitors_warning=by_status.get(MonitorStatus.WARNING.value, 0),
            monitors_unknown=by_status.get(MonitorStatus.UNKNOWN.value, 0),
            checks_total=checks_total,
            checks_24h=checks_24h,
            incidents_24h=incidents_24h,
            alerts_unread=alerts_unread,
        ),
        availability_percent=_pct(overall_up, overall_total),
        availability_series=series,
        recent_events=[
            DashboardEvent(
                id=e.id, monitor_id=e.monitor_id, monitor_name=name, event_type=e.event_type,
                previous_status=e.previous_status, new_status=e.new_status, message=e.message, created_at=e.created_at,
            )
            for e, name in events
        ],
        latest_checks=[
            DashboardCheck(
                id=c.id, monitor_id=c.monitor_id, monitor_name=name, status=c.status, http_status=c.http_status,
                response_time_ms=c.response_time_ms, error_message=c.error_message, checked_at=c.checked_at,
            )
            for c, name in checks
        ],
        monitors=[
            DashboardMonitor(
                id=m.id, name=m.name, check_type=m.check_type, current_status=m.current_status,
                is_enabled=m.is_enabled, last_checked_at=m.last_checked_at,
            )
            for m in monitors
        ],
    )
