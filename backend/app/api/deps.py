from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import TokenClaims, decode_token_claims
from app.db.session import get_db
from app.models import RevokedToken, User
from app.models.enums import RoleName

_bearer = HTTPBearer(auto_error=False)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Credenciales inválidas o sesión expirada",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_token_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> TokenClaims:
    """Token firmado, vigente y no revocado (logout). FastAPI la resuelve una sola vez por petición."""
    if credentials is None:
        raise _UNAUTHORIZED
    claims = decode_token_claims(credentials.credentials)
    if claims is None or db.get(RevokedToken, claims.jti) is not None:
        raise _UNAUTHORIZED
    return claims


def get_current_user(claims: TokenClaims = Depends(get_token_claims), db: Session = Depends(get_db)) -> User:
    user = db.get(User, claims.user_id)
    # Sesiones anteriores a un cambio de contraseña: inválidas.
    if user is not None and user.tokens_valid_after is not None and claims.issued_at < user.tokens_valid_after:
        raise _UNAUTHORIZED
    # Se revalida contra la BD en cada petición: un usuario desactivado pierde acceso al instante.
    if user is None or not user.is_active:
        raise _UNAUTHORIZED
    return user


def require_roles(*allowed: RoleName) -> Callable[[User], User]:
    """Dependencia que exige que el usuario tenga uno de los roles indicados (el admin siempre pasa)."""
    allowed_names = {r.value for r in allowed} | {RoleName.ADMIN.value}

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role.name not in allowed_names:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="No tienes permisos para esta acción")
        return user

    return checker
