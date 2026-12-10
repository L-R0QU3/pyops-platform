from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _Strip(BaseModel):
    @field_validator("name", "description", check_fields=False, mode="before")
    @classmethod
    def _strip(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None if v == "" else v
        return v


class AutomationCreate(_Strip):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    task_type: str = Field(max_length=40)  # debe ser uno de GET /automations/types (catálogo cerrado)
    frequency_seconds: int | None = Field(default=None, ge=5)
    is_enabled: bool = True
    config: dict | None = None


class AutomationUpdate(_Strip):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    frequency_seconds: int | None = Field(default=None, ge=5)
    is_enabled: bool | None = None
    config: dict | None = None  # se combina con la actual y se valida contra el catálogo

    @model_validator(mode="after")
    def _required_not_null(self):
        for f in ("name", "frequency_seconds", "is_enabled", "config"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"El campo {f} no puede ser nulo")
        return self


class FieldOut(BaseModel):
    key: str
    label: str
    kind: str
    default: int | bool
    min: int | None
    max: int | None
    help: str


class AutomationTypeOut(BaseModel):
    task_type: str
    label: str
    description: str
    singleton: bool
    default_frequency: int
    min_frequency: int
    max_frequency: int
    fields: list[FieldOut]
    default_config: dict


class AutomationOut(BaseModel):
    id: int
    name: str
    description: str | None
    task_type: str
    task_type_label: str
    frequency_seconds: int
    frequency_min: int
    frequency_max: int
    is_enabled: bool
    is_running: bool  # en ESTE proceso; orientativo
    last_run_at: datetime | None
    next_run_at: datetime | None
    last_result: str | None
    last_message: str | None
    config: dict
    can_delete: bool
    created_at: datetime
    updated_at: datetime


class AutomationRunOut(BaseModel):
    id: int
    task_id: int | None
    task_name: str
    task_type: str
    trigger: str
    triggered_by: int | None
    triggered_by_name: str | None
    status: str
    message: str | None
    details: dict | None
    started_at: datetime
    finished_at: datetime
    duration_ms: float | None


class AutomationRunPage(BaseModel):
    items: list[AutomationRunOut]
    total: int
    page: int
    page_size: int
    pages: int


class RunNowResponse(BaseModel):
    task: AutomationOut
    run: AutomationRunOut
