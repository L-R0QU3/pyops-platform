"""FASE 7 — límite de intentos de login y revocación de tokens (logout en servidor)."""

import time
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import func, select

from app.api.v1 import auth as auth_module
from app.core.config import get_settings
from app.core.ratelimit import RateLimiter
from app.core.security import ALGORITHM, create_access_token, decode_token_claims
from app.db.session import SessionLocal
from app.models import AuditLog, RevokedToken

from tests.conftest import PASSWORD

MAX = get_settings().login_max_failures


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def audit_actions() -> list[str]:
    with SessionLocal() as db:
        return [a.action for a in db.scalars(select(AuditLog).order_by(AuditLog.id))]


# ------------------------------------------------------------------------------------------------- límite de intentos
def test_account_locked_after_max_failures_even_with_correct_password(client, make_user):
    make_user("a@example.com")
    for _ in range(MAX):
        assert login(client, "a@example.com", "incorrecta").status_code == 401
    r = login(client, "a@example.com")  # contraseña correcta, pero el correo está bloqueado
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert "Demasiados intentos" in r.json()["detail"]
    assert "access_token" not in r.text


def test_lock_is_per_email_and_does_not_affect_other_accounts(client, make_user):
    make_user("a@example.com")
    make_user("b@example.com")
    for _ in range(MAX):
        login(client, "a@example.com", "incorrecta")
    assert login(client, "a@example.com").status_code == 429
    assert login(client, "b@example.com").status_code == 200


def test_lock_ignores_email_case(client, make_user):
    make_user("a@example.com")
    for i in range(MAX):
        login(client, "A@Example.com" if i % 2 else "a@example.com", "incorrecta")
    assert login(client, "A@EXAMPLE.COM").status_code == 429


def test_unknown_and_existing_emails_are_locked_the_same_way(client, make_user):
    """El bloqueo no revela si una cuenta existe: mismo código, mismo cuerpo."""
    make_user("a@example.com")
    for email in ("a@example.com", "nadie@example.com"):
        for _ in range(MAX):
            login(client, email, "incorrecta")
    existing, unknown = login(client, "a@example.com"), login(client, "nadie@example.com")
    assert existing.status_code == unknown.status_code == 429
    assert existing.json() == unknown.json()


def test_successful_login_resets_failure_counter(client, make_user):
    make_user("a@example.com")
    for _ in range(MAX - 1):
        login(client, "a@example.com", "incorrecta")
    assert login(client, "a@example.com").status_code == 200
    for _ in range(MAX - 1):  # el contador volvió a cero: otros MAX-1 fallos no bloquean
        login(client, "a@example.com", "incorrecta")
    assert login(client, "a@example.com").status_code == 200


def test_lock_is_audited_once_without_secrets(client, make_user):
    make_user("a@example.com")
    for _ in range(MAX):
        login(client, "a@example.com", "secreto-incorrecto")
    login(client, "a@example.com")  # bloqueado: no genera más filas
    login(client, "a@example.com")
    actions = audit_actions()
    assert actions.count("login_failed") == MAX
    assert actions.count("login_locked") == 1
    assert "login_success" not in actions
    with SessionLocal() as db:
        details = str([a.details for a in db.scalars(select(AuditLog))])
    assert "secreto-incorrecto" not in details and PASSWORD not in details


def test_lock_expires_after_window(client, make_user, monkeypatch):
    clock = [1000.0]
    limiter = RateLimiter(MAX, window_seconds=900, clock=lambda: clock[0])
    monkeypatch.setattr(auth_module, "login_failures", limiter)
    make_user("a@example.com")
    for _ in range(MAX):
        login(client, "a@example.com", "incorrecta")
    assert login(client, "a@example.com").status_code == 429
    clock[0] += 901
    assert login(client, "a@example.com").status_code == 200


def test_ip_burst_limit(client, make_user, monkeypatch):
    monkeypatch.setattr(auth_module, "login_ip_attempts", RateLimiter(3, window_seconds=60))
    make_user("a@example.com")
    for i in range(3):  # correos distintos: no salta el bloqueo por correo
        assert login(client, f"x{i}@example.com", "incorrecta").status_code == 401
    r = login(client, "a@example.com")
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert audit_actions().count("login_failed") == 3  # el rechazo por IP no escribe en la auditoría


def test_validation_errors_do_not_count_as_failures(client, make_user):
    make_user("a@example.com")
    for _ in range(MAX + 2):
        assert client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": ""}).status_code == 422
    assert login(client, "a@example.com").status_code == 200


# ------------------------------------------------------------------------------------------------ revocación (logout)
def test_logout_revokes_current_token(client, auth_headers):
    headers = auth_headers("viewer")
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    r = client.post("/api/v1/auth/logout", headers=headers)
    assert r.status_code == 204 and r.content == b""
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.get("/api/v1/dashboard/summary", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 401  # ya no sirve ni para eso


def test_logout_only_revokes_that_session(client, make_user):
    make_user("a@example.com")
    t1 = login(client, "a@example.com").json()["access_token"]
    t2 = login(client, "a@example.com").json()["access_token"]
    assert t1 != t2  # cada login emite un jti distinto
    assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {t1}"}).status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t1}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t2}"}).status_code == 200


def test_logout_requires_valid_token(client):
    assert client.post("/api/v1/auth/logout").status_code == 401
    assert client.post("/api/v1/auth/logout", headers={"Authorization": "Bearer basura"}).status_code == 401


def test_logout_stores_only_jti_and_is_audited(client, make_user):
    user = make_user("a@example.com")
    token = login(client, "a@example.com").json()["access_token"]
    client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    claims = decode_token_claims(token)
    with SessionLocal() as db:
        rows = list(db.scalars(select(RevokedToken)))
        logs = list(db.scalars(select(AuditLog).where(AuditLog.action == "logout")))
    assert [(r.jti, r.user_id) for r in rows] == [(claims.jti, user.id)]
    assert abs((rows[0].expires_at - claims.expires_at).total_seconds()) < 1
    assert len(logs) == 1 and token not in str(logs[0].details)


def test_logout_purges_expired_revocations(client, make_user, auth_headers):
    user = make_user("old@example.com")
    with SessionLocal() as db:
        db.add(RevokedToken(jti="viejo", user_id=user.id, expires_at=datetime.now(timezone.utc) - timedelta(hours=1)))
        db.add(RevokedToken(jti="vigente", user_id=user.id, expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        db.commit()
    client.post("/api/v1/auth/logout", headers=auth_headers("viewer"))
    with SessionLocal() as db:
        jtis = set(db.scalars(select(RevokedToken.jti)))
    assert "viejo" not in jtis and "vigente" in jtis and len(jtis) == 2


def test_token_without_jti_is_rejected(client, make_user):
    """Tokens emitidos antes de esta versión (sin jti) no pueden revocarse: se rechazan y hay que volver a entrar."""
    user = make_user("a@example.com")
    legacy = jwt.encode(
        {"sub": str(user.id), "exp": int(time.time()) + 600}, get_settings().secret_key, algorithm=ALGORITHM
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {legacy}"}).status_code == 401


def test_new_tokens_carry_unique_jti():
    a, _ = create_access_token(1)
    b, _ = create_access_token(1)
    ca, cb = decode_token_claims(a), decode_token_claims(b)
    assert ca.user_id == cb.user_id == 1 and ca.jti and ca.jti != cb.jti
    assert ca.expires_at > datetime.now(timezone.utc)


def test_revoked_tokens_removed_with_user(client, make_user):
    user = make_user("a@example.com")
    token = login(client, "a@example.com").json()["access_token"]
    client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    with SessionLocal() as db:
        db.delete(db.get(type(user), user.id))
        db.commit()
        assert db.scalar(select(func.count()).select_from(RevokedToken)) == 0


# --------------------------------------------------------------------------------------------- limitador (unitario)
def test_rate_limiter_helpers():
    clock = [0.0]
    rl = RateLimiter(2, window_seconds=10, clock=lambda: clock[0])
    assert not rl.is_limited("k")
    assert rl.hit("k") == 1 and not rl.is_limited("k")
    clock[0] = 4
    assert rl.hit("k") == 2 and rl.is_limited("k")
    assert rl.retry_after("k") == 6
    clock[0] = 10  # el primer evento sale de la ventana
    assert not rl.is_limited("k")
    rl.hit("k")
    rl.clear("k")
    assert not rl.is_limited("k") and rl.retry_after("k") == 1
