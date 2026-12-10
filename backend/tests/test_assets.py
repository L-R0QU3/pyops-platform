import pytest
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import Asset, AuditLog

BASE = {"name": "Laptop Ventas 01", "inventory_code": "inv-0001", "asset_type": "Laptop"}


def create(client, headers, **overrides):
    return client.post("/api/v1/assets", json={**BASE, **overrides}, headers=headers)


def seed_many(client, headers, n, **extra):
    for i in range(n):
        r = create(client, headers, name=f"Equipo {i:02d}", inventory_code=f"EQ-{i:03d}", **extra)
        assert r.status_code == 201, r.text


# ---------- permisos ----------
def test_permissions(client, auth_headers):
    admin_h, tech_h, view_h = auth_headers("admin"), auth_headers("technician"), auth_headers("viewer")
    assert client.get("/api/v1/assets").status_code == 401
    assert client.post("/api/v1/assets", json=BASE).status_code == 401

    asset_id = create(client, tech_h).json()["id"]
    assert create(client, admin_h, inventory_code="ADM-1").status_code == 201

    assert client.get("/api/v1/assets", headers=view_h).status_code == 200
    assert client.get(f"/api/v1/assets/{asset_id}", headers=view_h).status_code == 200
    assert client.get(f"/api/v1/assets/{asset_id}/history", headers=view_h).status_code == 200
    assert client.get("/api/v1/assets/types", headers=view_h).status_code == 200
    assert create(client, view_h, inventory_code="V-1").status_code == 403
    assert client.patch(f"/api/v1/assets/{asset_id}", json={"name": "Otro"}, headers=view_h).status_code == 403
    assert client.delete(f"/api/v1/assets/{asset_id}", headers=view_h).status_code == 403
    assert client.post(f"/api/v1/assets/{asset_id}/restore", headers=view_h).status_code == 403


# ---------- creación y validación ----------
def test_create_normalizes_and_records_author(client, auth_headers):
    h = auth_headers("technician")
    r = create(client, h, name="  Laptop X  ", inventory_code=" inv-77 ", manufacturer="  ", ip_address="192.168.1.10", notes="")
    assert r.status_code == 201
    body = r.json()
    assert body["inventory_code"] == "INV-77" and body["name"] == "Laptop X"
    assert body["manufacturer"] is None and body["notes"] is None
    assert body["status"] == "active" and body["is_archived"] is False and body["created_by"] is not None


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""}, {"name": "x"}, {"name": "n" * 151}, {"inventory_code": "  "}, {"asset_type": ""},
        {"ip_address": "999.1.1.1"}, {"ip_address": "no-es-ip"}, {"status": "roto"},
        {"acquisition_date": "2025-01-10", "warranty_until": "2024-01-10"}, {"acquisition_date": "ayer"},
    ],
)
def test_create_validation(client, auth_headers, overrides):
    assert create(client, auth_headers("technician"), **overrides).status_code == 422


def test_missing_required_fields(client, auth_headers):
    assert client.post("/api/v1/assets", json={"name": "Solo nombre"}, headers=auth_headers("admin")).status_code == 422


def test_ipv6_accepted_and_duplicate_code_conflict_is_case_insensitive(client, auth_headers):
    h = auth_headers("technician")
    assert create(client, h, ip_address="2001:db8::1").json()["ip_address"] == "2001:db8::1"
    r = create(client, h, name="Otro equipo", inventory_code="INV-0001")
    assert r.status_code == 409 and "código de inventario" in r.json()["detail"]
    assert create(client, h, name="Otro", inventory_code="Inv-0001").status_code == 409


def test_get_unknown_asset_404(client, auth_headers):
    assert client.get("/api/v1/assets/999", headers=auth_headers("viewer")).status_code == 404


# ---------- listado: paginación, búsqueda, filtros, orden ----------
def test_pagination(client, auth_headers):
    h = auth_headers("technician")
    seed_many(client, h, 25)
    p1 = client.get("/api/v1/assets?page_size=10", headers=h).json()
    assert (p1["total"], p1["pages"], p1["page"], len(p1["items"])) == (25, 3, 1, 10)
    assert len(client.get("/api/v1/assets?page=3&page_size=10", headers=h).json()["items"]) == 5
    assert client.get("/api/v1/assets?page=9&page_size=10", headers=h).json()["items"] == []
    assert client.get("/api/v1/assets?page=0", headers=h).status_code == 422
    assert client.get("/api/v1/assets?page_size=101", headers=h).status_code == 422


def test_empty_list_shape(client, auth_headers):
    assert client.get("/api/v1/assets", headers=auth_headers("viewer")).json() == {
        "items": [], "total": 0, "page": 1, "page_size": 20, "pages": 0,
    }


def test_search_across_fields_case_insensitive(client, auth_headers):
    h = auth_headers("technician")
    create(client, h, name="Servidor Archivos", inventory_code="SRV-1", asset_type="Servidor", serial_number="SN-ABC123", ip_address="10.0.0.5", responsible="María Pérez", location="Sala técnica")
    create(client, h, name="Impresora Piso 2", inventory_code="IMP-1", asset_type="Impresora")
    def found(q):
        return [a["inventory_code"] for a in client.get("/api/v1/assets", params={"q": q}, headers=h).json()["items"]]
    assert found("servidor") == ["SRV-1"]
    assert found("srv-1") == ["SRV-1"]
    assert found("sn-abc") == ["SRV-1"]
    assert found("10.0.0.5") == ["SRV-1"]
    assert found("maría") == ["SRV-1"]
    assert found("sala") == ["SRV-1"]
    assert found("piso") == ["IMP-1"]
    assert found("inexistente") == []


def test_search_treats_wildcards_literally(client, auth_headers):
    h = auth_headers("technician")
    create(client, h, name="Equipo 100% nuevo", inventory_code="A-1")
    create(client, h, name="Equipo normal", inventory_code="A-2")
    names = lambda q: [a["name"] for a in client.get("/api/v1/assets", params={"q": q}, headers=h).json()["items"]]
    assert names("%") == ["Equipo 100% nuevo"]
    assert names("_") == []
    assert names("\\") == []


def test_filters_by_status_type_and_archived(client, auth_headers):
    h = auth_headers("technician")
    create(client, h, inventory_code="A-1", asset_type="Laptop", status="active")
    create(client, h, inventory_code="A-2", asset_type="Laptop", status="in_repair")
    create(client, h, inventory_code="A-3", asset_type="Servidor", status="active")
    codes = lambda **p: sorted(a["inventory_code"] for a in client.get("/api/v1/assets", params=p, headers=h).json()["items"])
    assert codes(status="in_repair") == ["A-2"]
    assert codes(asset_type="laptop") == ["A-1", "A-2"]
    assert codes(asset_type="Laptop", status="active") == ["A-1"]
    assert client.get("/api/v1/assets?status=roto", headers=h).status_code == 422
    asset_id = client.get("/api/v1/assets?q=A-3", headers=h).json()["items"][0]["id"]
    client.delete(f"/api/v1/assets/{asset_id}", headers=h)
    assert codes() == ["A-1", "A-2"]
    assert codes(archived="true") == ["A-3"]


def test_sorting(client, auth_headers):
    h = auth_headers("technician")
    for name, code in [("Bravo", "C-1"), ("Alfa", "B-1"), ("Charlie", "A-1")]:
        create(client, h, name=name, inventory_code=code)
    names = lambda **p: [a["name"] for a in client.get("/api/v1/assets", params=p, headers=h).json()["items"]]
    assert names() == ["Alfa", "Bravo", "Charlie"]
    assert names(order="desc") == ["Charlie", "Bravo", "Alfa"]
    assert names(sort="inventory_code") == ["Charlie", "Alfa", "Bravo"]
    assert client.get("/api/v1/assets?sort=hashed_password", headers=h).status_code == 422


def test_types_endpoint_lists_distinct_types_without_archived(client, auth_headers):
    h = auth_headers("technician")
    create(client, h, inventory_code="A-1", asset_type="Servidor")
    create(client, h, inventory_code="A-2", asset_type="Laptop")
    create(client, h, inventory_code="A-3", asset_type="Laptop")
    old = create(client, h, inventory_code="A-4", asset_type="Fax").json()["id"]
    client.delete(f"/api/v1/assets/{old}", headers=h)
    assert client.get("/api/v1/assets/types", headers=h).json() == ["Laptop", "Servidor"]


# ---------- edición ----------
def test_partial_update_and_audit_diff(client, auth_headers):
    h = auth_headers("technician")
    a = create(client, h, location="Oficina 1").json()
    r = client.patch(f"/api/v1/assets/{a['id']}", json={"location": "Bodega", "status": "in_repair", "ip_address": "10.1.1.1"}, headers=h)
    assert r.status_code == 200
    body = r.json()
    assert (body["location"], body["status"], body["name"]) == ("Bodega", "in_repair", a["name"])
    with SessionLocal() as db:
        log = db.scalars(select(AuditLog).where(AuditLog.action == "asset_updated")).one()
    assert log.details["changes"]["location"] == {"from": "Oficina 1", "to": "Bodega"}
    assert set(log.details["changes"]) == {"location", "status", "ip_address"}


def test_update_without_real_changes_writes_no_audit(client, auth_headers):
    h = auth_headers("technician")
    a = create(client, h).json()
    assert client.patch(f"/api/v1/assets/{a['id']}", json={"name": a["name"]}, headers=h).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "asset_updated")) == 0


def test_update_clears_optional_field_but_not_required(client, auth_headers):
    h = auth_headers("technician")
    a = create(client, h, location="Oficina").json()
    assert client.patch(f"/api/v1/assets/{a['id']}", json={"location": ""}, headers=h).json()["location"] is None
    assert client.patch(f"/api/v1/assets/{a['id']}", json={"name": None}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/assets/{a['id']}", json={"name": ""}, headers=h).status_code == 422


def test_update_conflicts_and_validation(client, auth_headers):
    h = auth_headers("technician")
    a = create(client, h, inventory_code="A-1").json()
    b = create(client, h, inventory_code="B-1", acquisition_date="2025-01-01").json()
    assert client.patch(f"/api/v1/assets/{b['id']}", json={"inventory_code": "a-1"}, headers=h).status_code == 409
    assert client.patch(f"/api/v1/assets/{a['id']}", json={"inventory_code": "a-1"}, headers=h).status_code == 200  # el mismo código
    assert client.patch(f"/api/v1/assets/{b['id']}", json={"warranty_until": "2024-12-31"}, headers=h).status_code == 400  # vs fecha ya guardada
    assert client.patch("/api/v1/assets/999", json={"name": "Zz"}, headers=h).status_code == 404


# ---------- archivado ----------
def test_archive_is_logical_and_reversible(client, auth_headers):
    h = auth_headers("technician")
    a = create(client, h).json()
    r = client.delete(f"/api/v1/assets/{a['id']}", headers=h)
    assert r.status_code == 200 and r.json()["is_archived"] is True
    assert client.get("/api/v1/assets", headers=h).json()["total"] == 0
    assert client.get(f"/api/v1/assets/{a['id']}", headers=h).json()["is_archived"] is True
    with SessionLocal() as db:
        assert db.get(Asset, a["id"]) is not None  # sigue en la base de datos
    assert client.delete(f"/api/v1/assets/{a['id']}", headers=h).status_code == 200  # idempotente
    assert client.patch(f"/api/v1/assets/{a['id']}", json={"name": "Nuevo nombre"}, headers=h).status_code == 409
    assert client.post(f"/api/v1/assets/{a['id']}/restore", headers=h).json()["is_archived"] is False
    assert client.get("/api/v1/assets", headers=h).json()["total"] == 1
    assert client.patch(f"/api/v1/assets/{a['id']}", json={"name": "Nuevo nombre"}, headers=h).status_code == 200


def test_archived_code_remains_reserved(client, auth_headers):
    h = auth_headers("technician")
    a = create(client, h, inventory_code="RES-1").json()
    client.delete(f"/api/v1/assets/{a['id']}", headers=h)
    assert create(client, h, name="Nuevo", inventory_code="res-1").status_code == 409


# ---------- historial ----------
def test_history_records_each_operation_with_author(client, auth_headers):
    tech = auth_headers("technician", "tec@example.com")
    admin = auth_headers("admin", "adm@example.com")
    a = create(client, tech).json()
    other = create(client, tech, inventory_code="OTRO-1").json()
    client.patch(f"/api/v1/assets/{a['id']}", json={"location": "Bodega"}, headers=admin)
    client.delete(f"/api/v1/assets/{a['id']}", headers=tech)
    client.post(f"/api/v1/assets/{a['id']}/restore", headers=admin)
    h = client.get(f"/api/v1/assets/{a['id']}/history", headers=auth_headers("viewer")).json()
    assert [e["action"] for e in h] == ["asset_restored", "asset_archived", "asset_updated", "asset_created"]
    assert [e["user_name"] for e in h] == ["Usuario admin", "Usuario technician", "Usuario admin", "Usuario technician"]
    assert all("password" not in str(e) for e in h)
    assert len(client.get(f"/api/v1/assets/{other['id']}/history", headers=tech).json()) == 1  # no mezcla otros activos
    assert client.get("/api/v1/assets/999/history", headers=tech).status_code == 404
