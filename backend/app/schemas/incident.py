from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EventOut(BaseModel):
    id: int
    monitor_id: int | None
    monitor_name: str | None
    event_type: str
    previous_status: str | None
    new_status: str | None
    message: str
    created_at: datetime


class EventPage(BaseModel):
    items: list[EventOut]
    total: int
    page: int
    page_size: int
    pages: int


class AlertOut(BaseModel):
    id: int
    monitor_id: int | None
    monitor_name: str | None
    event_id: int | None
    severity: str
    title: str
    description: str | None
    is_read: bool
    created_at: datetime


class AlertPage(BaseModel):
    items: list[AlertOut]
    total: int
    page: int
    page_size: int
    pages: int


class AlertReadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_read: bool


class UnreadCount(BaseModel):
    unread: int


class MarkAllResult(BaseModel):
    updated: int


class HistoryEntry(BaseModel):
    id: int
    monitor_id: int
    monitor_name: str
    status: str
    http_status: int | None
    response_time_ms: float | None
    duration_ms: float | None
    error_message: str | None
    checked_at: datetime


class HistoryPage(BaseModel):
    items: list[HistoryEntry]
    total: int
    page: int
    page_size: int
    pages: int
