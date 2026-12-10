import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_token_claims
from app.core.config import get_settings
from app.core.net import client_ip
from app.core.ratelimit import RateLimiter
from app.core.security import (
    DUMMY_HASH,
    TokenClaims,
    create_access_token,
    hash_password,
    sessions_cutoff,
    verify_password,
)
from app.db.session import get_db
from app.models import RevokedToken, User
from app.schemas.auth import LoginRequest, PasswordChange, ProfileUpdate, TokenResponse, UserPublic
from app.services.audit import log_action

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("pyops.auth")

_settings = get_settings()
# Fuerza bruta contra una cuenta: N fallos por correo dentro de la ventana bloquean ese correo hasta que caduquen.
login_failures = RateLimiter(_settings.login_max_failures, window_seconds=_settings.login_lockout_seconds)
# Ráfagas desde un mismo origen (contra muchas cuentas): tope de intentos totales por IP y minuto.
login_ip_attempts = RateLimiter(_settings.login_ip_rate_per_minute, window_seconds=60)
# Con una sesión robada, adivinar la contraseña actual en «cambiar contraseña» no debe ser ilimitado.
password_change_failures = RateLimiter(
    _settings.password_change_max_failures, window_seconds=_settings.login_lockout_seconds
)


def reset_login_limits() -> None:
    login_failures.reset()
    login_ip_attempts.reset()
    password_change_failures.reset()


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
    ip = client_ip(request)
    ip_key = ip or "desconocida"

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
        log_action(db, "login_failed", user_id=user.id if user else None, details={"email": email, "ip": ip})
        if failures == login_failures.max_events:  # se audita una sola vez, al activarse el bloqueo
            log_action(
                db, "login_locked", user_id=user.id if user else None,
                details={"email": email, "ip": ip, "seconds": _settings.login_lockout_seconds},
            )
        db.commit()
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    login_failures.clear(email)
    # Un login justo después de cambiar la contraseña (mismo segundo) no debe nacer ya invalidado por el corte.
    now = datetime.now(timezone.utc)
    cutoff = user.tokens_valid_after
    token, expires_in = create_access_token(user.id, issued_at=max(now, cutoff) if cutoff else now)
    log_action(db, "login_success", user_id=user.id, entity_type="user", entity_id=user.id, details={"ip": ip})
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
    ip = client_ip(request)
    log_action(db, "logout", user_id=user.id, entity_type="user", entity_id=user.id, details={"ip": ip})
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _forbid_demo_account(user: User) -> None:
    if user.email.lower() in get_settings().demo_accounts_set:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Esta es una cuenta de demostración: no se puede modificar")


@router.get("/me", response_model=UserPublic)
def me(user: User = Depends(get_current_user)) -> UserPublic:
    return to_public(user)


@router.patch("/me", response_model=UserPublic)
def update_me(payload: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserPublic:
    """Perfil propio: solo el nombre. Correo, rol y estado los gestiona un administrador."""
    _forbid_demo_account(user)
    if payload.full_name != user.full_name:
        old = user.full_name
        user.full_name = payload.full_name
        log_action(db, "profile_updated", user.id, "user", user.id, {"full_name": {"old": old, "new": user.full_name}})
        db.commit()
        db.refresh(user)
    return to_public(user)


@router.post("/me/password", response_model=TokenResponse)
def change_password(
    payload: PasswordChange,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Cambia la contraseña propia. Exige la actual, cierra TODAS las sesiones (también las de otros dispositivos)
    y devuelve un token nuevo para que quien la cambió siga dentro."""
    _forbid_demo_account(user)
    if password_change_failures.is_limited(user.id):
        seconds = password_change_failures.retry_after(user.id)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Demasiados intentos fallidos. Inténtalo de nuevo en {max(1, -(-seconds // 60))} minuto(s).",
            headers={"Retry-After": str(seconds)},
        )
    ip = client_ip(request)
    if not verify_password(payload.current_password, user.hashed_password):
        password_change_failures.hit(user.id)
        log_action(db, "password_change_failed", user.id, "user", user.id, {"ip": ip})
        db.commit()
        # 400 y no 401: un 401 haría que el frontend cerrara la sesión.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="La contraseña actual no es correcta")
    if verify_password(payload.new_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="La nueva contraseña debe ser distinta de la actual")

    password_change_failures.clear(user.id)
    cutoff = sessions_cutoff()
    user.hashed_password = hash_password(payload.new_password)
    user.tokens_valid_after = cutoff
    log_action(db, "password_changed", user.id, "user", user.id, {"ip": ip, "sessions_closed": True})
    db.commit()
    db.refresh(user)
    token, expires_in = create_access_token(user.id, issued_at=cutoff)
    return TokenResponse(access_token=token, expires_in=expires_in, user=to_public(user))
