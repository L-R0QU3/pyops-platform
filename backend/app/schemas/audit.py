from datetime import datetime

from pydantic import BaseModel


class AuditEntryOut(BaseModel):
    id: int
    created_at: datetime
    user_id: int | None
    user_name: str | None  # None = acción del sistema (o usuario eliminado)
    user_email: str | None
    action: str
    action_label: str
    entity_type: str | None
    entity_id: str | None
    details: dict | None


class AuditPage(BaseModel):
    items: list[AuditEntryOut]
    total: int
    page: int
    page_size: int
    pages: int


class FilterOption(BaseModel):
    value: str
    label: str


class AuditFilters(BaseModel):
    actions: list[FilterOption]
    entity_types: list[str]
