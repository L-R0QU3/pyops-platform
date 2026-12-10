from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import RoleName

MIN_PASSWORD_LENGTH = 10


def validate_password_strength(value: str) -> str:
    if len(value) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres")
    if value.lower() == value or value.upper() == value or not any(c.isdigit() for c in value):
        raise ValueError("La contraseña debe combinar mayúsculas, minúsculas y números")
    return value


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(max_length=128)
    role: RoleName = RoleName.VIEWER

    _check_password = field_validator("password")(validate_password_strength)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role: RoleName | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, max_length=128)

    @field_validator("password")
    @classmethod
    def _check_password(cls, v: str | None) -> str | None:
        return validate_password_strength(v) if v is not None else v
