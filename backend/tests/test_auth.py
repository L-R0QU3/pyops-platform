from sqlalchemy import select

from app.core.security import create_access_token
from app.db.session import SessionLocal
from app.models import AuditLog, User

from tests.conftest import PASSWORD


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_login_success_returns_token_and_user_without_hash(client, make_user):
    make_user("tec@example.com", "technician")
    r = login(client, "TEC@Example.com")  # el correo no distingue mayúsculas
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["access_token"]
    assert body["user"]["role"] == "technician"
    assert "password" not in r.text and "hashed" not in r.text and "argon2" not in r.text


def test_login_wrong_password_and_unknown_user_give_same_error(client, make_user):
    make_user("a@example.com")
    bad_pw = login(client, "a@example.com", "incorrecta")
    unknown = login(client, "nadie@example.com")
    assert bad_pw.status_code == unknown.status_code == 401
    assert bad_pw.json() == unknown.json()


def test_login_inactive_user_rejected(client, make_user):
    make_user("off@example.com", is_active=False)
    assert login(client, "off@example.com").status_code == 401


def test_login_validation(client):
    assert client.post("/api/v1/auth/login", json={"email": "no-es-correo", "password": "x"}).status_code == 422
    assert client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "x" * 500}).status_code == 422


def test_login_is_audited_without_secrets(client, make_user):
    make_user("a@example.com")
    login(client, "a@example.com")
    login(client, "a@example.com", "incorrecta")
    with SessionLocal() as db:
        logs = list(db.scalars(select(AuditLog).order_by(AuditLog.id)))
    assert [l.action for l in logs] == ["login_success", "login_failed"]
    assert "incorrecta" not in str([l.details for l in logs])


def test_me_requires_valid_token(client, auth_headers):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer basura"}).status_code == 401
    r = client.get("/api/v1/auth/me", headers=auth_headers("viewer"))
    assert r.status_code == 200 and r.json()["email"] == "viewer@example.com"


def test_expired_token_rejected(client, make_user):
    user = make_user("a@example.com")
    token, _ = create_access_token(user.id, expires_minutes=-1)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_stops_working_when_user_deactivated_or_deleted(client, make_user, auth_headers):
    headers = auth_headers("viewer", "v@example.com")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "v@example.com"))
        u.is_active = False
        db.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
