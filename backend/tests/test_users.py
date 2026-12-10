from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import AuditLog

from tests.conftest import PASSWORD

NEW = {"email": "nuevo@example.com", "full_name": "Nuevo Usuario", "password": "OtraClave1234", "role": "technician"}


def test_only_admin_can_manage_users(client, auth_headers):
    for role in ("technician", "viewer"):
        h = auth_headers(role)
        assert client.get("/api/v1/users", headers=h).status_code == 403
        assert client.post("/api/v1/users", json=NEW, headers=h).status_code == 403
        assert client.patch("/api/v1/users/1", json={"is_active": False}, headers=h).status_code == 403
    assert client.get("/api/v1/users").status_code == 401


def test_admin_creates_user_who_can_log_in(client, auth_headers):
    h = auth_headers("admin")
    r = client.post("/api/v1/users", json=NEW, headers=h)
    assert r.status_code == 201
    assert r.json()["role"] == "technician" and "password" not in r.text and "hashed" not in r.text
    login = client.post("/api/v1/auth/login", json={"email": NEW["email"], "password": NEW["password"]})
    assert login.status_code == 200


def test_create_user_validation_and_conflict(client, auth_headers):
    h = auth_headers("admin")
    assert client.post("/api/v1/users", json={**NEW, "password": "corta"}, headers=h).status_code == 422
    assert client.post("/api/v1/users", json={**NEW, "password": "todominusculas123"}, headers=h).status_code == 422
    assert client.post("/api/v1/users", json={**NEW, "role": "superuser"}, headers=h).status_code == 422
    assert client.post("/api/v1/users", json=NEW, headers=h).status_code == 201
    assert client.post("/api/v1/users", json={**NEW, "email": "NUEVO@example.com"}, headers=h).status_code == 409


def test_admin_cannot_lock_themselves_out(client, auth_headers):
    h = auth_headers("admin")
    me = client.get("/api/v1/auth/me", headers=h).json()["id"]
    assert client.patch(f"/api/v1/users/{me}", json={"is_active": False}, headers=h).status_code == 400
    assert client.patch(f"/api/v1/users/{me}", json={"role": "viewer"}, headers=h).status_code == 400


def test_admin_updates_role_deactivates_and_resets_password(client, auth_headers, make_user):
    h = auth_headers("admin")
    other = make_user("o@example.com", "viewer")
    r = client.patch(f"/api/v1/users/{other.id}", json={"role": "technician", "password": "NuevaClave12345"}, headers=h)
    assert r.status_code == 200 and r.json()["role"] == "technician"
    assert client.post("/api/v1/auth/login", json={"email": "o@example.com", "password": PASSWORD}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "o@example.com", "password": "NuevaClave12345"}).status_code == 200
    client.patch(f"/api/v1/users/{other.id}", json={"is_active": False}, headers=h)
    assert client.post("/api/v1/auth/login", json={"email": "o@example.com", "password": "NuevaClave12345"}).status_code == 401
    assert client.patch("/api/v1/users/99999", json={"is_active": True}, headers=h).status_code == 404


def test_user_changes_are_audited_without_passwords(client, auth_headers, make_user):
    h = auth_headers("admin")
    other = make_user("o@example.com")
    client.post("/api/v1/users", json=NEW, headers=h)
    client.patch(f"/api/v1/users/{other.id}", json={"password": "NuevaClave12345"}, headers=h)
    with SessionLocal() as db:
        logs = list(db.scalars(select(AuditLog).where(AuditLog.action.in_(["user_created", "user_updated"]))))
    assert {l.action for l in logs} == {"user_created", "user_updated"}
    dump = str([l.details for l in logs])
    assert "OtraClave1234" not in dump and "NuevaClave12345" not in dump
