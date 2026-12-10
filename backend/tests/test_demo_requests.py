"""Solicitudes de demo desde la landing pública."""

from sqlalchemy import func, select

from app.api.v1 import demo_requests as module
from app.core.ratelimit import RateLimiter
from app.db.session import SessionLocal
from app.models import AuditLog, DemoRequest

URL = "/api/v1/demo-requests"
OK = {"name": "Paula Díaz", "email": "Paula.Diaz@Empresa.cl", "company": "Logística Sur", "message": "Somos 4 en TI y queremos monitorear 30 servicios."}


def rows() -> list[DemoRequest]:
    with SessionLocal() as db:
        return list(db.scalars(select(DemoRequest).order_by(DemoRequest.id)))


def test_public_create_without_session(client):
    r = client.post(URL, json=OK)
    assert r.status_code == 201 and "Gracias" in r.json()["message"]
    [row] = rows()
    assert row.email == "paula.diaz@empresa.cl" and row.company == "Logística Sur" and not row.is_handled
    assert row.ip_address  # se guarda el origen para detectar abusos


def test_company_optional_and_fields_trimmed(client):
    r = client.post(URL, json={"name": "  Ana  ", "email": "ana@x.cl", "message": "  Hola, quiero una demo\x00 por favor  "})
    assert r.status_code == 201
    [row] = rows()
    assert row.name == "Ana" and row.company is None and row.message == "Hola, quiero una demo por favor"


def test_validation(client):
    for bad in (
        {**OK, "name": "A"},
        {**OK, "email": "no-es-correo"},
        {**OK, "message": "corto"},
        {**OK, "message": "x" * 2001},
        {**OK, "role": "admin"},  # campos desconocidos
        {k: v for k, v in OK.items() if k != "message"},
    ):
        assert client.post(URL, json=bad).status_code == 422, bad
    assert rows() == []


def test_honeypot_pretends_success_but_saves_nothing(client):
    r = client.post(URL, json={**OK, "website": "http://spam.example"})
    assert r.status_code == 201 and "Gracias" in r.json()["message"]
    assert rows() == []


def test_rate_limited_per_ip(client):
    for _ in range(5):
        assert client.post(URL, json=OK).status_code == 201
    r = client.post(URL, json=OK)
    assert r.status_code == 429 and r.headers["Retry-After"] == "3600"
    assert len(rows()) == 5


def test_global_cap(client, monkeypatch):
    monkeypatch.setattr(module, "global_cap", RateLimiter(2, window_seconds=3600))
    monkeypatch.setattr(module, "per_ip", RateLimiter(100, window_seconds=3600))
    assert client.post(URL, json=OK).status_code == 201
    assert client.post(URL, json=OK).status_code == 201
    assert client.post(URL, json=OK).status_code == 429


def test_list_is_admin_only(client, auth_headers):
    client.post(URL, json=OK)
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=auth_headers("technician")).status_code == 403
    assert client.get(URL, headers=auth_headers("viewer")).status_code == 403
    body = client.get(URL, headers=auth_headers("admin")).json()
    assert body["total"] == 1 and body["pending"] == 1 and body["items"][0]["name"] == "Paula Díaz"


def test_mark_handled_and_filter(client, auth_headers):
    client.post(URL, json=OK)
    client.post(URL, json={**OK, "name": "Otro cliente"})
    admin = auth_headers("admin")
    first = rows()[0].id
    r = client.patch(f"{URL}/{first}", headers=admin, json={"is_handled": True})
    assert r.status_code == 200 and r.json()["is_handled"] and r.json()["handled_at"]
    pending = client.get(URL, headers=admin, params={"handled": "false"}).json()
    assert pending["total"] == 1 and pending["pending"] == 1 and pending["items"][0]["name"] == "Otro cliente"
    done = client.get(URL, headers=admin, params={"handled": "true"}).json()
    assert done["total"] == 1
    r = client.patch(f"{URL}/{first}", headers=admin, json={"is_handled": False})
    assert r.json()["is_handled"] is False and r.json()["handled_at"] is None
    with SessionLocal() as db:
        actions = list(db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "demo_request")))
    assert actions == ["demo_request_handled", "demo_request_reopened"]


def test_patch_permissions_and_not_found(client, auth_headers):
    client.post(URL, json=OK)
    rid = rows()[0].id
    assert client.patch(f"{URL}/{rid}", headers=auth_headers("technician"), json={"is_handled": True}).status_code == 403
    admin = auth_headers("admin")
    assert client.patch(f"{URL}/999999", headers=admin, json={"is_handled": True}).status_code == 404
    assert client.patch(f"{URL}/{rid}", headers=admin, json={"is_handled": True, "x": 1}).status_code == 422


def test_newest_first_and_pagination(client, auth_headers):
    for i in range(3):
        client.post(URL, json={**OK, "name": f"Cliente {i}"})
    body = client.get(URL, headers=auth_headers("admin"), params={"page_size": 2}).json()
    assert [i["name"] for i in body["items"]] == ["Cliente 2", "Cliente 1"] and body["pages"] == 2
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(DemoRequest)) == 3
