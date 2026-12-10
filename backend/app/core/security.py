"""Hashing de contraseñas (Argon2id) y tokens JWT de acceso."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

ALGORITHM = "HS256"
_hasher = PasswordHasher()

# Hash válido de una contraseña aleatoria: se verifica cuando el usuario no existe,
# para que el tiempo de respuesta no revele si el correo está registrado.
DUMMY_HASH = _hasher.hash("pyops-dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except (VerificationError, InvalidHashError):
        return False


@dataclass(frozen=True)
class TokenClaims:
    user_id: int
    jti: str  # identificador único del token: permite revocarlo (logout) sin guardar el token
    expires_at: datetime
    issued_at: datetime


def create_access_token(
    user_id: int, expires_minutes: int | None = None, issued_at: datetime | None = None
) -> tuple[str, int]:
    """Devuelve (token, segundos_de_validez)."""
    settings = get_settings()
    minutes = expires_minutes if expires_minutes is not None else settings.access_token_expire_minutes
    now = issued_at or datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "jti": uuid.uuid4().hex, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM), minutes * 60


def decode_token_claims(token: str) -> TokenClaims | None:
    """Devuelve los datos del token si la firma es válida, está vigente y trae `sub`, `exp` y `jti`; si no, None.

    No consulta la lista de revocados: eso lo hace la dependencia de la API (necesita la BD)."""
    try:
        payload = jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub", "jti"]},
            leeway=2,  # tolera el redondeo de `sessions_cutoff` (iat hasta 1 s en el futuro) y desfases mínimos de reloj
        )
        jti = payload["jti"]
        if not isinstance(jti, str) or not 0 < len(jti) <= 64:
            return None
        return TokenClaims(
            user_id=int(payload["sub"]),
            jti=jti,
            expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
            issued_at=datetime.fromtimestamp(payload["iat"], tz=timezone.utc),
        )
    except (jwt.PyJWTError, ValueError, KeyError, TypeError, OverflowError):
        return None


def sessions_cutoff() -> datetime:
    """Instante para `User.tokens_valid_after` al invalidar las sesiones de un usuario.

    `iat` va en segundos enteros: se redondea hacia arriba para que ningún token emitido en este mismo segundo
    (antes del cambio) sobreviva. El token nuevo que se entregue en la misma operación se emite con `iat` = este valor.
    """
    now = datetime.now(timezone.utc)
    return now.replace(microsecond=0) + timedelta(seconds=1)


def decode_access_token(token: str) -> int | None:
    """Devuelve el id de usuario si el token es válido y vigente; None en cualquier otro caso."""
    claims = decode_token_claims(token)
    return claims.user_id if claims else None
