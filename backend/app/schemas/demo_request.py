import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean(v: str) -> str:
    """Quita caracteres de control (conserva saltos de línea) y espacios de los extremos."""
    return _CONTROL.sub("", v).strip()


class DemoRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=120)
    email: EmailStr
    company: str | None = Field(default=None, max_length=150)
    message: str = Field(max_length=2000)
    # Trampa para bots: campo oculto en el formulario. Una persona nunca lo rellena.
    website: str | None = Field(default=None, max_length=200)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = _clean(v)
        if len(v) < 2:
            raise ValueError("Ingresa tu nombre (mínimo 2 caracteres)")
        return v

    @field_validator("company")
    @classmethod
    def _company(cls, v: str | None) -> str | None:
        v = _clean(v) if v else None
        return v or None

    @field_validator("message")
    @classmethod
    def _message(cls, v: str) -> str:
        v = _clean(v)
        if len(v) < 10:
            raise ValueError("Cuéntanos un poco más (mínimo 10 caracteres)")
        return v

    @field_validator("email")
    @classmethod
    def _email_lower(cls, v: str) -> str:
        return v.lower()


class DemoRequestAccepted(BaseModel):
    message: str


class DemoRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    company: str | None
    message: str
    ip_address: str | None
    is_handled: bool
    handled_at: datetime | None
    created_at: datetime


class DemoRequestPage(BaseModel):
    items: list[DemoRequestOut]
    total: int
    pending: int
    page: int
    page_size: int
    pages: int


class DemoRequestUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_handled: bool
