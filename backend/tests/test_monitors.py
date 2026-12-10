import threading
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.ratelimit import RateLimiter
from app.db.session import SessionLocal
from app.models import Asset, AuditLog, CheckResult, Monitor
from app.monitoring.engine import CheckOutcome
from app.monitoring.registry import running
from app.services import monitors as service
from tests.conftest import _Handler

BASE = {"name": "Sitio principal", "check_type": "https", "target": "https://example.com/health"}


@pytest.fixture(autouse=True)
def _monitor_env(monkeypatch, fake_dns):
    settings = get_settings()
    monkeypatch.setattr(settings, "manual_check_cooldown_seconds", 0)
    monkeypatch.setattr(service, "manual_check_limiter", RateLimiter(1000, 60))
    running.clear()
    for host, ip in {"example.com": "93.184.216.34", "api.example.org": "93.184.216.35", "other.example": "93.184.216.36"}.items():
        fake_dns.set(host, [ip])
    return fake_dns


def make(client, headers, **kw):
    return client.post("/api/v1/monitors", json={**BASE, **kw}, headers=headers)


def ok_outcome(**kw):
    data = dict(status="ONLINE", http_status=200, response_time_ms=42.0, duration_ms=50.0, details={"resolved_ip": "93.184.216.34"})
    data.update(kw)
    return CheckOutcome(**data)


def patch_check(monkeypatch, outcome):
    async def fake(spec, *a, **k):
        return outcome

    monkeypatch.setattr("app.api.v1.monitors.perform_check", fake)


# ------------------------------------------------------------------------------------------------ permisos
def test_permissions(client, auth_headers):
    admin, tech, view = auth_headers("admin"), auth_headers("technician"), auth_headers("viewer")
    assert client.get("/api/v1/monitors").status_code == 401
    assert client.post("/api/v1/monitors", json=BASE).status_code == 401
    mid = make(client, tech).json()["id"]
    assert make(client, admin, name="Otro").status_code == 201
    for path in ("", f"/{mid}", f"/{mid}/history", f"/{mid}/stats"):
        assert client.get(f"/api/v1/monitors{path}", headers=view).status_code == 200
    assert make(client, view).status_code == 403
    assert client.patch(f"/api/v1/monitors/{mid}", json={"name": "Nuevo"}, headers=view).status_code == 403
    assert client.delete(f"/api/v1/monitors/{mid}", headers=view).status_code == 403
    assert client.post(f"/api/v1/monitors/{mid}/restore", headers=view).status_code == 403
    assert client.post(f"/api/v1/monitors/{mid}/check", headers=view).status_code == 403
    assert client.get("/api/v1/monitors/999", headers=view).status_code == 404


# ------------------------------------------------------------------------------------------- creación y validación
def test_create_normalizes_schedules_and_audits_without_leaking_query(client, auth_headers):
    h = auth_headers("technician")
    r = make(client, h, target="HTTPS://Example.COM/Health?token=SECRETO#x", warning_threshold_ms=2000, interval_seconds=120)
    assert r.status_code == 201
    body = r.json()
    assert body["target"] == "https://example.com/Health?token=SECRETO"
    assert (body["current_status"], body["is_enabled"], body["is_archived"], body["interval_seconds"]) == ("UNKNOWN", True, False, 120)
    assert body["next_check_at"] is not None and body["last_checked_at"] is None and body["port"] is None
    with SessionLocal() as db:
        log = db.scalars(select(AuditLog).where(AuditLog.action == "monitor_created")).one()
    assert "SECRETO" not in str(log.details) and log.details["target"].endswith("?…")


def test_create_disabled_is_not_scheduled(client, auth_headers):
    assert make(client, auth_headers("admin"), is_enabled=False).json()["next_check_at"] is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"check_type": "ping", "target": "8.8.8.8"}, {"check_type": "udp"}, {"name": "x"}, {"interval_seconds": 10},
        {"timeout_seconds": 100}, {"timeout_seconds": 0}, {"interval_seconds": 30, "timeout_seconds": 31},
        {"warning_threshold_ms": 0}, {"warning_threshold_ms": 10_000, "timeout_seconds": 10},
        {"check_type": "tcp", "target": "example.com"}, {"check_type": "tcp", "target": "example.com", "port": 70000},
        {"port": 443}, {"target": ""}, {"target": "x" * 501}, {"asset_id": "abc"},
    ],
)
def test_create_validation_422(client, auth_headers, overrides):
    assert make(client, auth_headers("technician"), **overrides).status_code == 422


@pytest.mark.parametrize(
    "check_type,target,port",
    [
        ("http", "http://127.0.0.1/", None), ("http", "http://localhost:8000/", None), ("http", "http://[::1]/", None),
        ("http", "http://10.0.0.5/admin", None), ("http", "http://192.168.1.1/", None),
        ("http", "http://169.254.169.254/latest/meta-data/", None), ("http", "http://metadata.google.internal/", None),
        ("http", "http://2130706433/", None), ("http", "http://0x7f.0.0.1/", None), ("http", "http://0.0.0.0/", None),
        ("http", "http://user:pass@example.com/", None), ("http", "http://evil.com@127.0.0.1/", None),
        ("http", "ftp://example.com/", None), ("http", "file:///etc/passwd", None), ("https", "http://example.com/", None),
        ("http", "http://nas.local/", None), ("http", "http://intranet/", None),
        ("tcp", "127.0.0.1", 22), ("tcp", "169.254.169.254", 80), ("tcp", "10.0.0.5", 3306), ("tcp", "localhost", 5432),
        ("tcp", "example.com:22", 22), ("tcp", "http://example.com", 80),
    ],
)
def test_ssrf_targets_rejected_with_clear_message_and_not_saved(client, auth_headers, check_type, target, port):
    h = auth_headers("technician")
    r = make(client, h, check_type=check_type, target=target, port=port)
    assert r.status_code == 422 and isinstance(r.json()["detail"], str) and r.json()["detail"]
    assert client.get("/api/v1/monitors", headers=h).json()["total"] == 0


def test_hostname_resolving_to_private_or_metadata_is_rejected(client, auth_headers, fake_dns):
    h = auth_headers("technician")
    fake_dns.set("internal.example", ["10.1.2.3"])
    fake_dns.set("meta.example", ["169.254.169.254"])
    fake_dns.set("mixed.example", ["93.184.216.34", "10.1.2.3"])
    for host in ("internal.example", "meta.example", "mixed.example"):
        r = make(client, h, target=f"https://{host}/")
        assert r.status_code == 422 and "no permitida" in r.json()["detail"]
    assert make(client, h, check_type="tcp", target="internal.example", port=5432).status_code == 422


def test_unresolvable_name_is_accepted_so_a_down_service_can_be_monitored(client, auth_headers):
    assert make(client, auth_headers("technician"), target="https://caido.example/").status_code == 201


def test_private_authorization_allows_internal_but_never_metadata(client, auth_headers, monkeypatch):
    h = auth_headers("admin")
    monkeypatch.setattr(get_settings(), "allow_private_targets", True)
    assert make(client, h, check_type="http", target="http://10.0.0.5:8080/").status_code == 201
    assert make(client, h, check_type="tcp", target="192.168.1.10", port=22).status_code == 201
    assert make(client, h, check_type="http", target="http://localhost/").status_code == 201
    for target in ("http://169.254.169.254/", "http://metadata.google.internal/", "http://[fe80::1]/", "http://0.0.0.0/"):
        assert make(client, h, check_type="http", target=target).status_code == 422


def test_allowed_hosts_list_restricts_destinations(client, auth_headers, monkeypatch):
    h = auth_headers("technician")
    monkeypatch.setattr(get_settings(), "monitor_allowed_hosts", "example.com, *.example.org")
    assert make(client, h).status_code == 201
    assert make(client, h, target="https://api.example.org/").status_code == 201
    r = make(client, h, target="https://other.example/")
    assert r.status_code == 422 and "autorizados" in r.json()["detail"]


def test_asset_link_validation(client, auth_headers):
    h = auth_headers("technician")
    assert make(client, h, asset_id=999).status_code == 422
    asset = client.post("/api/v1/assets", json={"name": "Servidor Web", "inventory_code": "SRV-1", "asset_type": "Servidor"}, headers=h).json()
    ok = make(client, h, asset_id=asset["id"])
    assert ok.status_code == 201 and ok.json()["asset_name"] == "Servidor Web"
    client.delete(f"/api/v1/assets/{asset['id']}", headers=h)
    assert make(client, h, name="Otro", asset_id=asset["id"]).status_code == 422  # activo archivado


def test_monitor_cap(client, auth_headers, monkeypatch):
    h = auth_headers("technician")
    monkeypatch.setattr(get_settings(), "max_monitors", 2)
    assert make(client, h, name="Uno").status_code == 201 and make(client, h, name="Dos").status_code == 201
    r = make(client, h, name="Tres")
    assert r.status_code == 400 and "máximo" in r.json()["detail"]


# ------------------------------------------------------------------------------------------------------- listado
def test_list_pagination_filters_search_and_sort(client, auth_headers):
    h = auth_headers("technician")
    make(client, h, name="Alfa web", target="https://example.com/a")
    make(client, h, name="Beta api", target="https://api.example.org/v1/%_x")
    make(client, h, name="Gamma db", check_type="tcp", target="example.com", port=5432, is_enabled=False)
    names = lambda **p: [m["name"] for m in client.get("/api/v1/monitors", params=p, headers=h).json()["items"]]
    assert names() == ["Alfa web", "Beta api", "Gamma db"]
    assert names(order="desc") == ["Gamma db", "Beta api", "Alfa web"]
    assert names(q="api") == ["Beta api"] and names(q="example.org") == ["Beta api"]
    assert names(q="%") == ["Beta api"] and names(q="_") == ["Beta api"] and names(q="\\") == []  # comodines literales
    assert names(check_type="tcp") == ["Gamma db"] and names(enabled="false") == ["Gamma db"]
    assert names(status="UNKNOWN") == ["Alfa web", "Beta api", "Gamma db"] and names(status="ONLINE") == []
    page = client.get("/api/v1/monitors?page_size=2", headers=h).json()
    assert (page["total"], page["pages"], len(page["items"])) == (3, 2, 2)
    assert client.get("/api/v1/monitors?sort=hashed_password", headers=h).status_code == 422
    assert client.get("/api/v1/monitors?page_size=101", headers=h).status_code == 422
    assert client.get("/api/v1/monitors?status=raro", headers=h).status_code == 422


def test_viewer_does_not_see_query_strings(client, auth_headers):
    tech = auth_headers("technician")
    mid = make(client, tech, target="https://example.com/h?token=SECRETO").json()["id"]
    view = auth_headers("viewer")
    assert "SECRETO" not in client.get(f"/api/v1/monitors/{mid}", headers=view).text
    assert "SECRETO" not in client.get("/api/v1/monitors", headers=view).text
    assert "SECRETO" in client.get(f"/api/v1/monitors/{mid}", headers=tech).text


# ------------------------------------------------------------------------------------------------------- edición
def test_update_partial_reschedule_and_audit(client, auth_headers):
    h = auth_headers("technician")
    m = make(client, h, target="https://example.com/h?token=SECRETO").json()
    r = client.patch(f"/api/v1/monitors/{m['id']}", json={"name": "Renombrado", "warning_threshold_ms": 500}, headers=h)
    assert r.status_code == 200 and r.json()["name"] == "Renombrado" and r.json()["target"] == m["target"]
    off = client.patch(f"/api/v1/monitors/{m['id']}", json={"is_enabled": False}, headers=h).json()
    assert off["is_enabled"] is False and off["next_check_at"] is None
    on = client.patch(f"/api/v1/monitors/{m['id']}", json={"is_enabled": True}, headers=h).json()
    assert on["next_check_at"] is not None
    client.patch(f"/api/v1/monitors/{m['id']}", json={"target": "https://api.example.org/x?token=NUEVO"}, headers=h)
    with SessionLocal() as db:
        dump = str([l.details for l in db.scalars(select(AuditLog).where(AuditLog.action == "monitor_updated"))])
    assert "SECRETO" not in dump and "NUEVO" not in dump and "example.org" in dump


def test_update_target_is_revalidated_and_resets_state(client, auth_headers):
    h = auth_headers("technician")
    mid = make(client, h).json()["id"]
    with SessionLocal() as db:
        m = db.get(Monitor, mid)
        m.current_status, m.last_checked_at = "ONLINE", datetime.now(timezone.utc)
        db.commit()
    for bad in ("https://127.0.0.1/", "https://169.254.169.254/", "https://user:p@example.com/"):
        assert client.patch(f"/api/v1/monitors/{mid}", json={"target": bad}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/monitors/{mid}", json={"name": "Solo nombre"}, headers=h).json()["current_status"] == "ONLINE"
    changed = client.patch(f"/api/v1/monitors/{mid}", json={"target": "https://api.example.org/"}, headers=h).json()
    assert changed["current_status"] == "UNKNOWN" and changed["last_checked_at"] is None  # el estado viejo ya no aplica
    assert client.patch(f"/api/v1/monitors/{mid}", json={"check_type": "tcp"}, headers=h).status_code == 422  # tcp sin puerto


def test_update_cross_field_rules_apply_to_merged_values(client, auth_headers):
    h = auth_headers("technician")
    mid = make(client, h, interval_seconds=60, timeout_seconds=10).json()["id"]
    assert client.patch(f"/api/v1/monitors/{mid}", json={"interval_seconds": 30, "timeout_seconds": 31}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/monitors/{mid}", json={"timeout_seconds": 5, "interval_seconds": 30}, headers=h).status_code == 200
    assert client.patch(f"/api/v1/monitors/{mid}", json={"warning_threshold_ms": 5000}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/monitors/{mid}", json={"name": None}, headers=h).status_code == 422
    assert client.patch("/api/v1/monitors/999", json={"name": "Zz"}, headers=h).status_code == 404


# ----------------------------------------------------------------------------------------- archivado / restauración
def test_archive_keeps_history_and_restore_leaves_it_paused(client, auth_headers, monkeypatch):
    h = auth_headers("technician")
    mid = make(client, h).json()["id"]
    patch_check(monkeypatch, ok_outcome())
    assert client.post(f"/api/v1/monitors/{mid}/check", headers=h).status_code == 200
    r = client.delete(f"/api/v1/monitors/{mid}", headers=h)
    assert r.status_code == 200 and (r.json()["is_archived"], r.json()["is_enabled"], r.json()["next_check_at"]) == (True, False, None)
    assert client.get("/api/v1/monitors", headers=h).json()["total"] == 0
    assert client.get("/api/v1/monitors?archived=true", headers=h).json()["total"] == 1
    assert client.get(f"/api/v1/monitors/{mid}/history", headers=h).json()["total"] == 1  # historial intacto
    assert client.patch(f"/api/v1/monitors/{mid}", json={"name": "Nuevo"}, headers=h).status_code == 409
    assert client.post(f"/api/v1/monitors/{mid}/check", headers=h).status_code == 409
    back = client.post(f"/api/v1/monitors/{mid}/restore", headers=h).json()
    assert back["is_archived"] is False and back["is_enabled"] is False and back["next_check_at"] is None  # sigue pausado
    assert client.patch(f"/api/v1/monitors/{mid}", json={"is_enabled": True}, headers=h).json()["next_check_at"] is not None


# ------------------------------------------------- activo archivado => monitores pausados (decisión del usuario)
def test_archiving_asset_pauses_its_monitors_and_restoring_does_not_resume(client, auth_headers):
    h = auth_headers("technician")
    asset = client.post("/api/v1/assets", json={"name": "Servidor Web", "inventory_code": "SRV-1", "asset_type": "Servidor"}, headers=h).json()
    other = client.post("/api/v1/assets", json={"name": "Otro", "inventory_code": "OTR-1", "asset_type": "PC"}, headers=h).json()
    m1 = make(client, h, name="M1", asset_id=asset["id"]).json()["id"]
    m2 = make(client, h, name="M2", asset_id=asset["id"], is_enabled=False).json()["id"]
    m3 = make(client, h, name="M3", asset_id=other["id"]).json()["id"]
    m4 = make(client, h, name="M4").json()["id"]

    assert client.delete(f"/api/v1/assets/{asset['id']}", headers=h).status_code == 200
    get = lambda i: client.get(f"/api/v1/monitors/{i}", headers=h).json()
    assert (get(m1)["is_enabled"], get(m1)["next_check_at"]) == (False, None)
    assert get(m2)["is_enabled"] is False
    assert get(m3)["is_enabled"] is True and get(m4)["is_enabled"] is True  # los demás no se tocan
    with SessionLocal() as db:
        paused = db.scalars(select(AuditLog).where(AuditLog.action == "monitor_paused")).all()
        archived = db.scalars(select(AuditLog).where(AuditLog.action == "asset_archived")).one()
    assert [(p.entity_id, p.details["reason"]) for p in paused] == [(str(m1), "asset_archived")]
    assert archived.details["monitors_paused"] == 1

    assert client.patch(f"/api/v1/monitors/{m1}", json={"is_enabled": True}, headers=h).status_code == 409  # activo archivado
    assert client.post(f"/api/v1/assets/{asset['id']}/restore", headers=h).status_code == 200
    assert get(m1)["is_enabled"] is False  # restaurar el activo NO reactiva sus monitores
    assert client.patch(f"/api/v1/monitors/{m1}", json={"is_enabled": True}, headers=h).json()["is_enabled"] is True


# ------------------------------------------------------------------------------------------------ comprobación manual
def test_manual_check_records_result_and_updates_state(client, auth_headers, monkeypatch):
    h = auth_headers("technician")
    mid = make(client, h, interval_seconds=120).json()["id"]
    patch_check(monkeypatch, ok_outcome())
    r = client.post(f"/api/v1/monitors/{mid}/check", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["monitor"]["current_status"] == "ONLINE" and body["monitor"]["last_checked_at"] is not None
    assert (body["result"]["status"], body["result"]["http_status"], body["result"]["response_time_ms"]) == ("ONLINE", 200, 42.0)
    nxt = datetime.fromisoformat(body["monitor"]["next_check_at"])
    assert timedelta(seconds=100) < nxt - datetime.now(timezone.utc) <= timedelta(seconds=121)  # reprogramado = intervalo
    assert not running.is_running(mid)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(CheckResult).where(CheckResult.monitor_id == mid)) == 1


def test_manual_check_works_on_paused_monitor_without_rescheduling(client, auth_headers, monkeypatch):
    h = auth_headers("technician")
    mid = make(client, h, is_enabled=False).json()["id"]
    patch_check(monkeypatch, ok_outcome(status="OFFLINE", http_status=500, error_message="HTTP 500"))
    body = client.post(f"/api/v1/monitors/{mid}/check", headers=h).json()
    assert body["monitor"]["current_status"] == "OFFLINE" and body["monitor"]["next_check_at"] is None


def test_manual_check_guards(client, auth_headers, monkeypatch):
    h = auth_headers("technician")
    mid = make(client, h).json()["id"]
    patch_check(monkeypatch, ok_outcome())
    assert client.post("/api/v1/monitors/999/check", headers=h).status_code == 404

    running.begin(mid)  # ya hay una comprobación en curso
    r = client.post(f"/api/v1/monitors/{mid}/check", headers=h)
    assert r.status_code == 409 and "en curso" in r.json()["detail"]
    running.end(mid)

    monkeypatch.setattr(get_settings(), "manual_check_cooldown_seconds", 60)
    assert client.post(f"/api/v1/monitors/{mid}/check", headers=h).status_code == 200
    assert client.post(f"/api/v1/monitors/{mid}/check", headers=h).status_code == 429  # enfriamiento por monitor

    monkeypatch.setattr(get_settings(), "manual_check_cooldown_seconds", 0)
    monkeypatch.setattr(service, "manual_check_limiter", RateLimiter(2, 60))  # límite por usuario
    other = make(client, h, name="Otro").json()["id"]
    assert [client.post(f"/api/v1/monitors/{i}/check", headers=h).status_code for i in (mid, other, mid)] == [200, 200, 429]


def test_registry_is_released_even_if_the_check_crashes(client, auth_headers, monkeypatch):
    h = auth_headers("technician")
    mid = make(client, h).json()["id"]

    async def boom(spec, *a, **k):
        raise RuntimeError("fallo")

    monkeypatch.setattr("app.api.v1.monitors.perform_check", boom)
    with pytest.raises(RuntimeError):
        client.post(f"/api/v1/monitors/{mid}/check", headers=h)
    assert not running.is_running(mid)


@pytest.fixture
def local_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads, server.hits = True, []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_real_check_end_to_end_and_stored_target_is_revalidated(client, auth_headers, monkeypatch, local_server):
    h = auth_headers("technician")
    port = local_server.server_address[1]
    monkeypatch.setattr(get_settings(), "allow_private_targets", True)
    mid = make(client, h, check_type="http", target=f"http://127.0.0.1:{port}/ok").json()["id"]
    first = client.post(f"/api/v1/monitors/{mid}/check", headers=h).json()
    assert first["result"]["status"] == "ONLINE" and first["result"]["details"]["resolved_ip"] == "127.0.0.1"
    assert len(local_server.hits) == 1

    monkeypatch.setattr(get_settings(), "allow_private_targets", False)  # la política se endurece después
    second = client.post(f"/api/v1/monitors/{mid}/check", headers=h).json()
    assert second["result"]["status"] == "UNKNOWN" and "bloqueado" in second["result"]["error_message"].lower()
    assert len(local_server.hits) == 1  # no se contactó al destino


# ------------------------------------------------------------------------------------- historial y estadísticas
def test_history_and_stats(client, auth_headers):
    h, tech = auth_headers("viewer"), auth_headers("technician")
    mid = make(client, tech).json()["id"]
    now = datetime.now(timezone.utc)
    rows = [("ONLINE", 100.0, 1), ("ONLINE", 200.0, 2), ("WARNING", 300.0, 3), ("OFFLINE", None, 4), ("UNKNOWN", None, 5)]
    with SessionLocal() as db:
        for status, rt, mins in rows:
            db.add(CheckResult(monitor_id=mid, status=status, response_time_ms=rt, checked_at=now - timedelta(minutes=mins)))
        db.add(CheckResult(monitor_id=mid, status="OFFLINE", checked_at=now - timedelta(days=2)))  # fuera de las 24 h
        db.commit()
    page = client.get(f"/api/v1/monitors/{mid}/history?page_size=4", headers=h).json()
    assert (page["total"], page["pages"], len(page["items"])) == (6, 2, 4)
    assert [i["status"] for i in page["items"]] == ["ONLINE", "ONLINE", "WARNING", "OFFLINE"]  # más reciente primero
    assert client.get(f"/api/v1/monitors/{mid}/history?status=OFFLINE", headers=h).json()["total"] == 2
    assert client.get(f"/api/v1/monitors/{mid}/history?status=raro", headers=h).status_code == 422
    assert client.get("/api/v1/monitors/999/history", headers=h).status_code == 404
    stats = client.get(f"/api/v1/monitors/{mid}/stats", headers=h).json()
    assert stats == {"window_hours": 24, "checks": 5, "availability_percent": 75.0, "avg_response_ms": 200.0}  # 3/4 conocidas
    empty = client.get(f"/api/v1/monitors/{make(client, tech, name='Vacío').json()['id']}/stats", headers=h).json()
    assert empty["availability_percent"] is None and empty["avg_response_ms"] is None and empty["checks"] == 0
