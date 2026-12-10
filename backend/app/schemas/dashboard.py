from datetime import datetime

from pydantic import BaseModel


class DashboardTotals(BaseModel):
    assets: int
    monitors: int
    monitors_disabled: int
    monitors_online: int
    monitors_offline: int
    monitors_warning: int
    monitors_unknown: int
    checks_total: int
    checks_24h: int
    incidents_24h: int
    alerts_unread: int


class AvailabilityPoint(BaseModel):
    hour: datetime  # inicio de la hora, en UTC
    checks: int
    availability_percent: float | None  # None si no hubo comprobaciones en esa hora


class DashboardEvent(BaseModel):
    id: int
    monitor_id: int | None
    monitor_name: str | None
    event_type: str
    previous_status: str | None
    new_status: str | None
    message: str
    created_at: datetime


class DashboardCheck(BaseModel):
    id: int
    monitor_id: int
    monitor_name: str
    status: str
    http_status: int | None
    response_time_ms: float | None
    error_message: str | None
    checked_at: datetime


class DashboardMonitor(BaseModel):
    id: int
    name: str
    check_type: str
    current_status: str
    is_enabled: bool
    last_checked_at: datetime | None


class DashboardSummary(BaseModel):
    generated_at: datetime
    window_hours: int
    totals: DashboardTotals
    availability_percent: float | None
    availability_series: list[AvailabilityPoint]
    recent_events: list[DashboardEvent]
    latest_checks: list[DashboardCheck]
    monitors: list[DashboardMonitor]
