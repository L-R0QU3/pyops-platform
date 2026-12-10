from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CheckTypeLiteral = Literal["http", "https", "tcp"]  # "ping" no se ofrece: requeriría ICMP/privilegios o comandos del sistema


class _Strip(BaseModel):
    @field_validator("name", "target", check_fields=False, mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


class MonitorCreate(_Strip):
    name: str = Field(min_length=2, max_length=150)
    check_type: CheckTypeLiteral
    target: str = Field(min_length=1, max_length=500)
    port: int | None = Field(default=None, ge=1, le=65535)
    interval_seconds: int = Field(default=60, ge=30, le=86400)
    timeout_seconds: int = Field(default=10, ge=1, le=60)
    warning_threshold_ms: int | None = Field(default=None, gt=0)
    is_enabled: bool = True
    asset_id: int | None = None

    @model_validator(mode="after")
    def _cross(self):
        if self.timeout_seconds > self.interval_seconds:
            raise ValueError("El tiempo de espera no puede ser mayor que el intervalo")
        if self.warning_threshold_ms is not None and self.warning_threshold_ms >= self.timeout_seconds * 1000:
            raise ValueError("El umbral de advertencia debe ser menor que el tiempo de espera")
        return self


class MonitorUpdate(_Strip):
    """Edición parcial. Las reglas cruzadas se validan en el servicio sobre los valores resultantes."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    check_type: CheckTypeLiteral | None = None
    target: str | None = Field(default=None, min_length=1, max_length=500)
    port: int | None = Field(default=None, ge=1, le=65535)
    interval_seconds: int | None = Field(default=None, ge=30, le=86400)
    timeout_seconds: int | None = Field(default=None, ge=1, le=60)
    warning_threshold_ms: int | None = Field(default=None, gt=0)
    is_enabled: bool | None = None
    asset_id: int | None = None

    @model_validator(mode="after")
    def _required_not_null(self):
        for f in ("name", "check_type", "target", "interval_seconds", "timeout_seconds", "is_enabled"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"El campo {f} no puede ser nulo")
        return self


class MonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    check_type: str
    target: str
    port: int | None
    interval_seconds: int
    timeout_seconds: int
    warning_threshold_ms: int | None
    current_status: str
    last_checked_at: datetime | None
    next_check_at: datetime | None
    is_enabled: bool
    is_archived: bool
    asset_id: int | None
    asset_name: str | None = None
    created_by: int | None
    created_at: datetime
    updated_at: datetime


class MonitorPage(BaseModel):
    items: list[MonitorOut]
    total: int
    page: int
    page_size: int
    pages: int


class CheckResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    monitor_id: int
    status: str
    http_status: int | None
    response_time_ms: float | None
    duration_ms: float | None
    error_message: str | None
    details: dict | None
    checked_at: datetime


class CheckResultPage(BaseModel):
    items: list[CheckResultOut]
    total: int
    page: int
    page_size: int
    pages: int


class MonitorStats(BaseModel):
    window_hours: int
    checks: int
    availability_percent: float | None
    avg_response_ms: float | None


class CheckNowResponse(BaseModel):
    monitor: MonitorOut
    result: CheckResultOut
