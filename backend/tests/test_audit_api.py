from datetime import datetime, timedelta, timezone

import pytest

from app.db.session import SessionLocal
from app.models import AuditLog
from app.services.audit import log_action

URL = "/api/v1/audit"


def system_entry(action="monitor_status_changed", **kw):
    with SessionLocal() as db:
        log_action(db, action, None, kw.pop("entity_type", "monitor"), kw.pop("entity_id", 7), kw or {"from": "ONLINE", "to": "OFFLINE"})
        db.commit()


def old_entry(days, action="login_success", user_id=None):
    with SessionLocal() as db:
        db.add(AuditLog(action=action, user_id=user_id, created_at=datetime.now(timezone.utc) - timedelta(days=days)))
        db.commit()


# ------------------------------------------------------------------------------------------------------------- permisos
def test_only_admin_can_read_the_audit_log(client, auth_headers):
    assert client.get(URL).status_code == 401 and client.get(f"{URL}/filters").status_code == 401
    for role in ("technician", "viewer"):
        h = auth_headers(role)
        assert client.get(URL, headers=h).status_code == 403
        assert client.get(f"{URL}/filters", headers=h).status_code == 403
    assert client.get(URL, headers=auth_headers("admin")).status_code == 200


# ------------------------------------------------------------------------------------------------ contenido y filtros
def test_entries_show_user_action_label_and_details_newest_first(client, auth_headers):
    admin = auth_headers("admin")  # genera un login_success
    client.post("/api/v1/assets", json={"name": "PC-1", "inventory_code": "pc-1", "asset_type": "PC"}, headers=admin)
    page = client.get(URL, headers=admin).json()
    assert [e["action"] for e in page["items"]] == ["asset_created", "login_success"]
    first = page["items"][0]
    assert (first["user_name"], first["user_email"], first["action_label"], first["entity_type"]) == ("Usuario admin", "admin@example.com", "Activo creado", "asset")
    assert first["details"]["inventory_code"] == "PC-1" and first["entity_id"] and first["created_at"]
    assert page["items"][1]["action_label"] == "Inicio de sesión" and page["items"][1]["details"]["ip"]


def test_system_actions_are_shown_without_a_user(client, auth_headers):
    admin = auth_headers("admin")
    system_entry()
    system_entry("automation_run", entity_type="automation", entity_id=3, task="Resumen", trigger="schedule", status="OK")
    sys_only = client.get(URL, params={"system": "true"}, headers=admin).json()
    assert sys_only["total"] == 2 and all(e["user_id"] is None and e["user_name"] is None and e["user_email"] is None for e in sys_only["items"])
    assert {e["action_label"] for e in sys_only["items"]} == {"Cambio de estado de un monitor", "Ejecución de tarea automatizada"}
    assert client.get(URL, headers=admin).json()["total"] == 3  # sin el filtro aparecen mezcladas


def test_filters_combine(client, auth_headers):
    admin = auth_headers("admin")
    me = client.get("/api/v1/auth/me", headers=admin).json()["id"]
    client.post("/api/v1/assets", json={"name": "PC-1", "inventory_code": "pc-1", "asset_type": "PC"}, headers=admin)
    system_entry(entity_id=5)
    system_entry(entity_id=6)
    old_entry(10, "login_success", user_id=me)
    get = lambda **p: client.get(URL, params=p, headers=admin).json()  # noqa: E731
    assert get(user_id=me)["total"] == 3 and get(action="monitor_status_changed")["total"] == 2
    assert get(entity_type="asset")["total"] == 1 and get(entity_type="monitor", entity_id="5")["total"] == 1
    assert get(action="login_success", user_id=me)["total"] == 2
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    until = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    assert get(since=since)["total"] == 4 and get(until=until)["total"] == 1
    assert get(since=(datetime.now(timezone.utc) - timedelta(days=20)).isoformat(), until=until)["total"] == 1
    naive = (datetime.now(timezone.utc) + timedelta(days=1)).replace(tzinfo=None).isoformat()
    assert get(since=naive)["total"] == 0  # sin zona horaria = UTC
    assert get(action="no_existe")["total"] == 0


def test_pagination_and_limits(client, auth_headers):
    admin = auth_headers("admin")
    for i in range(25):
        system_entry(entity_id=i)
    page = client.get(URL, params={"page_size": 10, "page": 3, "system": "true"}, headers=admin).json()
    assert (page["total"], page["pages"], len(page["items"])) == (25, 3, 5)
    assert client.get(URL, params={"page_size": 101}, headers=admin).status_code == 422
    assert client.get(URL, params={"page": 0}, headers=admin).status_code == 422
    assert client.get(URL, params={"action": "x" * 61}, headers=admin).status_code == 422
    assert client.get(URL, params={"since": "ayer"}, headers=admin).status_code == 422


def test_filters_endpoint_lists_values_present_with_labels(client, auth_headers):
    admin = auth_headers("admin")
    system_entry()
    system_entry("accion_futura", entity_type="widget", entity_id=1)
    data = client.get(f"{URL}/filters", headers=admin).json()
    labels = {a["value"]: a["label"] for a in data["actions"]}
    assert labels["login_success"] == "Inicio de sesión" and labels["monitor_status_changed"] == "Cambio de estado de un monitor"
    assert labels["accion_futura"] == "accion_futura"  # una acción sin etiqueta conocida se muestra tal cual
    assert data["entity_types"] == ["monitor", "user", "widget"] and [a["value"] for a in data["actions"]] == sorted(labels)


# ------------------------------------------------------------------------------------------------------------ secretos
def test_audit_never_exposes_passwords_or_tokens(client, auth_headers):
    admin = auth_headers("admin")
    client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "ContraseñaIncorrecta99"})
    created = client.post("/api/v1/users", json={"email": "n@example.com", "full_name": "Nuevo", "password": "SecretaNueva123", "role": "viewer"}, headers=admin).json()
    client.patch(f"/api/v1/users/{created['id']}", json={"password": "OtraSecreta456"}, headers=admin)
    body = client.get(URL, params={"page_size": 100}, headers=admin).text
    for secret in ("ContraseñaIncorrecta99", "SecretaNueva123", "OtraSecreta456", "argon2", "Bearer ", "access_token"):
        assert secret not in body
    failed = client.get(URL, params={"action": "login_failed"}, headers=admin).json()["items"][0]
    assert failed["details"]["email"] == "admin@example.com" and failed["details"]["ip"] and "password" not in failed["details"]
    upd = client.get(URL, params={"action": "user_updated"}, headers=admin).json()["items"][0]
    assert upd["details"] == {"password_changed": True}


def test_automation_actions_appear_in_the_audit_trail(client, auth_headers):
    admin = auth_headers("admin")
    task = client.post("/api/v1/automations", json={"name": "Limpieza semanal", "task_type": "cleanup_old_results"}, headers=admin).json()
    client.patch(f"/api/v1/automations/{task['id']}", json={"frequency_seconds": 7200}, headers=admin)
    client.post(f"/api/v1/automations/{task['id']}/run", headers=admin)
    client.delete(f"/api/v1/automations/{task['id']}", headers=admin)
    actions = [e["action"] for e in client.get(URL, params={"entity_type": "automation"}, headers=admin).json()["items"]]
    assert actions == ["automation_deleted", "automation_run", "automation_updated", "automation_created"]
