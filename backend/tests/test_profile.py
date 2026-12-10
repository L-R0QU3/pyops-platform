"""FASE 7 — perfil propio y cambio de contraseña (cierra todas las sesiones)."""

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import verify_password
from app.db.session import SessionLocal
from app.models import AuditLog, User

from tests.conftest import PASSWORD

NEW = "NuevaClave456"


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def change(client, token, current=PASSWORD, new=NEW):
    return client.post("/api/v1/auth/me/password", headers=bearer(token), json={"current_password": current, "new_password": new})


def actions() -> list[str]:
    with SessionLocal() as db:
        return [a.action for a in db.scalars(select(AuditLog).order_by(AuditLog.id))]


# ----------------------------------------------------------------------------------------------------------- perfil
def test_update_own_name(client, make_user):
    make_user("v@example.com", "viewer")
    token = login(client, "v@example.com").json()["access_token"]
    r = client.patch("/api/v1/auth/me", headers=bearer(token), json={"full_name": "  Vic Nuevo  "})
    assert r.status_code == 200 and r.json()["full_name"] == "Vic Nuevo"
    assert client.get("/api/v1/auth/me", headers=bearer(token)).json()["full_name"] == "Vic Nuevo"
    assert "profile_updated" in actions()


def test_profile_cannot_change_role_email_or_status(client, make_user):
    make_user("v@example.com", "viewer")
    token = login(client, "v@example.com").json()["access_token"]
    for extra in ({"role": "admin"}, {"email": "x@example.com"}, {"is_active": False}):
        r = client.patch("/api/v1/auth/me", headers=bearer(token), json={"full_name": "Vic", **extra})
        assert r.status_code == 422
    me = client.get("/api/v1/auth/me", headers=bearer(token)).json()
    assert me["role"] == "viewer" and me["email"] == "v@example.com"


def test_profile_validation_and_auth(client, auth_headers):
    h = auth_headers("viewer")
    assert client.patch("/api/v1/auth/me", headers=h, json={"full_name": " a "}).status_code == 422
    assert client.patch("/api/v1/auth/me", headers=h, json={"full_name": "x" * 151}).status_code == 422
    assert client.patch("/api/v1/auth/me", json={"full_name": "Válido"}).status_code == 401


def test_unchanged_name_is_not_audited(client, make_user):
    make_user("v@example.com", "viewer")
    token = login(client, "v@example.com").json()["access_token"]
    client.patch("/api/v1/auth/me", headers=bearer(token), json={"full_name": "Usuario viewer"})
    assert "profile_updated" not in actions()


# ------------------------------------------------------------------------------------------------ cambio de contraseña
def test_change_password_success(client, make_user):
    make_user("v@example.com", "viewer")
    old_token = login(client, "v@example.com").json()["access_token"]
    r = change(client, old_token)
    assert r.status_code == 200
    body = r.json()
    new_token = body["access_token"]
    assert new_token != old_token and body["user"]["email"] == "v@example.com"
    assert "hashed" not in r.text and NEW not in r.text
    assert client.get("/api/v1/auth/me", headers=bearer(new_token)).status_code == 200  # quien la cambió sigue dentro
    assert login(client, "v@example.com").status_code == 401  # la contraseña vieja ya no sirve
    assert login(client, "v@example.com", NEW).status_code == 200


def test_change_password_closes_all_other_sessions(client, make_user):
    make_user("v@example.com", "viewer")
    other_device = login(client, "v@example.com").json()["access_token"]
    this_device = login(client, "v@example.com").json()["access_token"]
    new_token = change(client, this_device).json()["access_token"]
    assert client.get("/api/v1/auth/me", headers=bearer(other_device)).status_code == 401
    assert client.get("/api/v1/auth/me", headers=bearer(this_device)).status_code == 401
    assert client.get("/api/v1/auth/me", headers=bearer(new_token)).status_code == 200


def test_login_right_after_change_is_valid(client, make_user):
    make_user("v@example.com", "viewer")
    token = login(client, "v@example.com").json()["access_token"]
    change(client, token)
    fresh = login(client, "v@example.com", NEW).json()["access_token"]  # mismo segundo que el corte
    assert client.get("/api/v1/auth/me", headers=bearer(fresh)).status_code == 200


def test_wrong_current_password_is_400_not_401(client, make_user):
    make_user("v@example.com", "viewer")
    token = login(client, "v@example.com").json()["access_token"]
    r = change(client, token, current="incorrecta")
    assert r.status_code == 400 and r.json()["detail"] == "La contraseña actual no es correcta"
    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 200  # la sesión sigue
    assert login(client, "v@example.com").status_code == 200  # la contraseña no cambió
    assert "password_change_failed" in actions()


def test_new_password_must_be_strong_and_different(client, make_user):
    make_user("v@example.com", "viewer")
    token = login(client, "v@example.com").json()["access_token"]
    for weak in ("corta1A", "sinmayusculas123", "SINMINUSCULAS123", "SinNumerosAqui"):
        assert change(client, token, new=weak).status_code == 422
    r = change(client, token, new=PASSWORD)
    assert r.status_code == 400 and "distinta" in r.json()["detail"]
    assert client.post("/api/v1/auth/me/password", headers=bearer(token), json={"current_password": PASSWORD, "new_password": NEW, "role": "admin"}).status_code == 422


def test_change_password_brute_force_limited(client, make_user):
    make_user("v@example.com", "viewer")
    token = login(client, "v@example.com").json()["access_token"]
    for _ in range(get_settings().password_change_max_failures):
        assert change(client, token, current="incorrecta").status_code == 400
    r = change(client, token)  # contraseña actual correcta, pero bloqueado
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert login(client, "v@example.com").status_code == 200  # no cambió


def test_change_password_requires_auth(client):
    r = client.post("/api/v1/auth/me/password", json={"current_password": PASSWORD, "new_password": NEW})
    assert r.status_code == 401


def test_change_password_audit_has_no_secrets(client, make_user):
    make_user("v@example.com", "viewer")
    token = login(client, "v@example.com").json()["access_token"]
    change(client, token, current="otra-incorrecta")
    change(client, token)
    with SessionLocal() as db:
        details = str([a.details for a in db.scalars(select(AuditLog))])
    assert "password_changed" in actions()
    for secret in (PASSWORD, NEW, "otra-incorrecta"):
        assert secret not in details


def test_admin_password_reset_also_closes_sessions(client, make_user, auth_headers):
    make_user("v@example.com", "viewer")
    victim = login(client, "v@example.com").json()["access_token"]
    admin = auth_headers("admin")
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email == "v@example.com"))
    assert client.patch(f"/api/v1/users/{uid}", headers=admin, json={"password": NEW}).status_code == 200
    assert client.get("/api/v1/auth/me", headers=bearer(victim)).status_code == 401
    assert login(client, "v@example.com", NEW).status_code == 200
    # cambiar solo el nombre NO cierra sesiones
    fresh = login(client, "v@example.com", NEW).json()["access_token"]
    client.patch(f"/api/v1/users/{uid}", headers=admin, json={"full_name": "Otro nombre"})
    assert client.get("/api/v1/auth/me", headers=bearer(fresh)).status_code == 200
    with SessionLocal() as db:
        assert verify_password(NEW, db.get(User, uid).hashed_password)


def test_demo_accounts_cannot_change_profile_or_password(client, make_user, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_accounts", "Demo@Example.com, otra@example.com")
    make_user("demo@example.com", "viewer")
    token = login(client, "demo@example.com").json()["access_token"]
    r = client.patch("/api/v1/auth/me", headers=bearer(token), json={"full_name": "Hackeado"})
    assert r.status_code == 403 and "demostración" in r.json()["detail"]
    assert change(client, token).status_code == 403
    assert login(client, "demo@example.com").status_code == 200  # la contraseña sigue igual
    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 200  # y puede seguir usando la app
