from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.user import validate_password_strength


class LoginRequest(BaseModel):
    email: EmailStr
    # max_length evita enviar contraseñas gigantes para forzar trabajo de hashing.
    password: str = Field(min_length=1, max_length=128)


class UserPublic(BaseModel):
    """Datos de usuario expuestos por la API (nunca incluye el hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: str
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic


class ProfileUpdate(BaseModel):
    """Lo único que un usuario puede cambiar de sí mismo (rol, correo y estado los gestiona el administrador)."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=150)

    @field_validator("full_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("El nombre debe tener al menos 2 caracteres")
        return v


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(max_length=128)

    _check_new = field_validator("new_password")(validate_password_strength)
