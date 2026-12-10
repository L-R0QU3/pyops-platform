from pydantic import BaseModel, ConfigDict, EmailStr, Field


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
