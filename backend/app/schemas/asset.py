import ipaddress
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.models.enums import AssetStatus

_REQUIRED = {"name", "inventory_code", "asset_type"}


class _AssetFields(BaseModel):
    """Validaciones comunes a la creación y a la edición."""

    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, v, info: ValidationInfo):
        if isinstance(v, str):
            v = v.strip()
            if v == "" and info.field_name not in _REQUIRED:
                return None  # los opcionales vacíos se guardan como NULL
        return v

    @field_validator("ip_address", check_fields=False)
    @classmethod
    def _valid_ip(cls, v: str | None) -> str | None:
        if v is None:
            return v
        try:
            return str(ipaddress.ip_address(v))
        except ValueError:
            raise ValueError("Dirección IP inválida") from None

    @field_validator("inventory_code", check_fields=False)
    @classmethod
    def _upper_code(cls, v: str | None) -> str | None:
        # Los códigos se guardan en mayúsculas: así la unicidad no depende de mayúsculas/minúsculas.
        return v.upper() if v else v


class AssetCreate(_AssetFields):
    name: str = Field(min_length=2, max_length=150)
    inventory_code: str = Field(min_length=1, max_length=60)
    asset_type: str = Field(min_length=1, max_length=60)
    manufacturer: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    serial_number: str | None = Field(default=None, max_length=100)
    ip_address: str | None = None
    operating_system: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=150)
    responsible: str | None = Field(default=None, max_length=150)
    status: AssetStatus = AssetStatus.ACTIVE
    acquisition_date: date | None = None
    warranty_until: date | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def _dates(self):
        if self.acquisition_date and self.warranty_until and self.warranty_until < self.acquisition_date:
            raise ValueError("La garantía no puede terminar antes de la fecha de adquisición")
        return self


class AssetUpdate(_AssetFields):
    """Edición parcial: solo se modifican los campos enviados."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    inventory_code: str | None = Field(default=None, min_length=1, max_length=60)
    asset_type: str | None = Field(default=None, min_length=1, max_length=60)
    manufacturer: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    serial_number: str | None = Field(default=None, max_length=100)
    ip_address: str | None = None
    operating_system: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=150)
    responsible: str | None = Field(default=None, max_length=150)
    status: AssetStatus | None = None
    acquisition_date: date | None = None
    warranty_until: date | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def _required_not_null(self):
        for f in _REQUIRED | {"status"}:
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"El campo {f} no puede ser nulo")
        return self


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    inventory_code: str
    asset_type: str
    manufacturer: str | None
    model: str | None
    serial_number: str | None
    ip_address: str | None
    operating_system: str | None
    location: str | None
    responsible: str | None
    status: str
    acquisition_date: date | None
    warranty_until: date | None
    notes: str | None
    is_archived: bool
    created_by: int | None
    created_at: datetime
    updated_at: datetime


class AssetPage(BaseModel):
    items: list[AssetOut]
    total: int
    page: int
    page_size: int
    pages: int


class AssetHistoryEntry(BaseModel):
    id: int
    action: str
    user_id: int | None
    user_name: str | None
    details: dict | None
    created_at: datetime
