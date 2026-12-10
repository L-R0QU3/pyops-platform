import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_token_claims
from app.core.config import get_settings
from app.core.ratelimit import RateLimiter
from app.core.security import DUMMY_HASH, TokenClaims, create_access_token, verify_password
from app.db.session import get_db
from app.models import RevokedToken, User
from app.schemas.auth import LoginRequest, TokenResponse, UserPublic
from app.services.audit import log_action

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("pyops.auth")

_settings = get_settings()
# Fuerza bruta contra una cuenta: N fallos por correo dentro de la ventana bloquean ese correo hasta que caduquen.
login_failures = RateLimiter(_settings.login_max_failures, window_seconds=_settings.login_lockout_seconds)
# Ráfagas desde un mismo origen (contra muchas cuentas): tope de intentos totales por IP y minuto.
login_ip_attempts = RateLimiter(_settings.login_ip_rate_per_minute, window_seconds=60)


def reset_login_limits() -> None:
    login_failures.reset()
    login_ip_attempts.reset()


def to_public(user: User) -> UserPublic:
    return UserPublic(
        id=user.id, email=user.email, full_name=user.full_name, role=user.role.name, is_active=user.is_active
    )


def _too_many(seconds: int) -> HTTPException:
    minutes = max(1, -(-seconds // 60))
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Demasiados intentos de inicio de sesión. Inténtalo de nuevo en {minutes} minuto(s).",
        headers={"Retry-After": str(seconds)},
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    email = payload.email.lower()
    client_ip = request.client.host if request.client else None
    ip_key = client_ip or "desconocida"

    # 1) Límite por IP: se rechaza sin consultar la BD ni verificar hashes (no se audita cada rechazo para que
    #    una ráfaga no llene la auditoría; queda en el log del servidor).
    if not login_ip_attempts.allow(ip_key):
        logger.warning("Login bloqueado por límite de IP (%s)", ip_key)
        raise _too_many(login_ip_attempts.retry_after(ip_key))

    # 2) Correo bloqueado temporalmente: igual para correos existentes e inexistentes (no revela si la cuenta existe).
    if login_failures.is_limited(email):
        raise _too_many(login_failures.retry_after(email))

    user = db.scalar(select(User).where(User.email == email))
    # Siempre se verifica un hash (real o ficticio) para no filtrar por tiempo si el correo existe.
    valid = verify_password(payload.password, user.hashed_password if user else DUMMY_HASH)

    if user is None or not valid or not user.is_active:
        failures = login_failures.hit(email)
        log_action(db, "login_failed", user_id=user.id if user else None, details={"email": email, "ip": client_ip})
        if failures == login_failures.max_events:  # se audita una sola vez, al activarse el bloqueo
            log_action(
                db, "login_locked", user_id=user.id if user else None,
                details={"email": email, "ip": client_ip, "seconds": _settings.login_lockout_seconds},
            )
        db.commit()
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    login_failures.clear(email)
    token, expires_in = create_access_token(user.id)
    log_action(db, "login_success", user_id=user.id, entity_type="user", entity_id=user.id, details={"ip": client_ip})
    db.commit()
    return TokenResponse(access_token=token, expires_in=expires_in, user=to_public(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    claims: TokenClaims = Depends(get_token_claims),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Revoca el token actual: deja de servir aunque no haya expirado. Solo se guarda su `jti`."""
    now = datetime.now(timezone.utc)
    # Limpieza oportunista: los tokens ya expirados no necesitan seguir en la lista.
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
    if db.get(RevokedToken, claims.jti) is None:
        db.add(RevokedToken(jti=claims.jti, user_id=user.id, expires_at=claims.expires_at))
    client_ip = request.client.host if request.client else None
    log_action(db, "logout", user_id=user.id, entity_type="user", entity_id=user.id, details={"ip": client_ip})
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserPublic)
def me(user: User = Depends(get_current_user)) -> UserPublic:
    return to_public(user)
