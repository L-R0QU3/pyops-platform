import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.automation.registry import TASK_TYPES
from app.automation.runtime import running_tasks
from app.core.config import get_settings
from app.core.ratelimit import RateLimiter
from app.db.session import SessionLocal
from app.models import Alert, AuditLog, AutomationRun
from app.services import automations as service

URL = "/api/v1/automations"
NEW = {"name": "Limpieza semanal", "task_type": "cleanup_old_results", "frequency_seconds": 7200, "config": {"check_results_days": 30}}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    running_tasks.clear()
    monkeypatch.setattr(service, "manual_run_limiter", RateLimiter(1000, 60))


def by_type(client, h):
    return {t["task_type"]: t for t in client.get(URL, headers=h).json()}


def secs_from_now(iso):
    return (datetime.fromisoformat(iso) - datetime.now(timezone.utc)).total_seconds()


def audit(action):
    with SessionLocal() as db:
        return list(db.scalars(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id)))


# ------------------------------------------------------------------------------------------------------------ permisos
def test_authentication_and_role_matrix(client, auth_headers):
    for method, path in [("get", ""), ("get", "/types"), ("get", "/runs"), ("get", "/1"), ("post", ""), ("patch", "/1"), ("delete", "/1"), ("post", "/1/run")]:
        assert getattr(client, method)(URL + path).status_code == 401
    admin, tech, view = auth_headers("admin"), auth_headers("technician"), auth_headers("viewer")
    tid = by_type(client, view)["availability_summary"]["id"]
    for path in ("", "/types", "/runs", f"/{tid}"):
        assert client.get(URL + path, headers=view).status_code == 200  # consulta lee
    assert client.post(URL, json=NEW, headers=view).status_code == 403
    assert client.patch(f"{URL}/{tid}", json={"is_enabled": False}, headers=view).status_code == 403
    assert client.delete(f"{URL}/{tid}", headers=view).status_code == 403
    assert client.post(f"{URL}/{tid}/run", headers=view).status_code == 403
    # técnico: operar (habilitar/ejecutar) sí; configurar, crear y eliminar no
    assert client.post(URL, json=NEW, headers=tech).status_code == 403
    assert client.delete(f"{URL}/{tid}", headers=tech).status_code == 403
    for body in ({"name": "Otro"}, {"frequency_seconds": 7200}, {"config": {"window_hours": 12}}, {"description": "x"}, {"is_enabled": False, "name": "Mixto"}):
        assert client.patch(f"{URL}/{tid}", json=body, headers=tech).status_code == 403
    assert client.patch(f"{URL}/{tid}", json={"is_enabled": False}, headers=tech).status_code == 200
    assert client.post(f"{URL}/{tid}/run", headers=tech).status_code == 200
    assert client.post(URL, json=NEW, headers=admin).status_code == 201


# ----------------------------------------------------------------------------------------------------- lectura y catálogo
def test_list_exposes_everything_the_screen_needs(client, auth_headers):
    tasks = by_type(client, auth_headers("viewer"))
    assert set(tasks) == {"run_due_checks", "cleanup_old_results", "availability_summary"}
    c, s, r = tasks["cleanup_old_results"], tasks["availability_summary"], tasks["run_due_checks"]
    assert c["is_enabled"] is False and s["is_enabled"] is True and r["is_enabled"] is True  # la limpieza destructiva nace apagada
    assert (r["can_delete"], c["can_delete"]) == (False, True)
    assert c["config"] == {"check_results_days": 90, "events_days": 365, "runs_days": 90}
    assert (c["frequency_min"], c["frequency_max"], c["frequency_seconds"]) == (3600, 2_592_000, 86400)
    assert c["task_type_label"] == "Limpieza de registros antiguos" and c["last_run_at"] is None and c["last_result"] is None
    assert secs_from_now(r["next_run_at"]) < 5 and 86000 < secs_from_now(c["next_run_at"]) < 86500
    assert c["is_running"] is False


def test_types_catalog_drives_the_form(client, auth_headers):
    types = {t["task_type"]: t for t in client.get(f"{URL}/types", headers=auth_headers("viewer")).json()}
    assert types["run_due_checks"]["singleton"] is True and types["cleanup_old_results"]["singleton"] is False
    fields = {f["key"]: f for f in types["cleanup_old_results"]["fields"]}
    assert (fields["check_results_days"]["min"], fields["check_results_days"]["max"], fields["check_results_days"]["kind"]) == (7, 3650, "int")
    assert types["availability_summary"]["default_config"] == {"window_hours": 24, "create_alert": True}
    assert {f["kind"] for t in types.values() for f in t["fields"]} <= {"int", "bool"}


def test_get_one_and_404(client, auth_headers):
    h = auth_headers("viewer")
    tid = by_type(client, h)["cleanup_old_results"]["id"]
    assert client.get(f"{URL}/{tid}", headers=h).json()["name"] == "Limpieza de registros antiguos"
    assert client.get(f"{URL}/99999", headers=h).status_code == 404


# ------------------------------------------------------------------------------------------------------------- crear
def test_admin_creates_a_task_of_an_allowed_type(client, auth_headers):
    h = auth_headers("admin")
    r = client.post(URL, json=NEW, headers=h)
    assert r.status_code == 201
    t = r.json()
    assert (t["name"], t["frequency_seconds"], t["is_enabled"]) == ("Limpieza semanal", 7200, True)
    assert t["config"] == {"check_results_days": 30, "events_days": 365, "runs_days": 90}  # lo no indicado toma el valor por defecto
    assert 7100 < secs_from_now(t["next_run_at"]) < 7300  # primera ejecución tras un período, no inmediata
    log = audit("automation_created")[0]
    assert log.user_id is not None and log.details["config"]["check_results_days"] == 30
    off = client.post(URL, json={**NEW, "name": "Apagada", "is_enabled": False}, headers=h).json()
    assert off["is_enabled"] is False and off["next_run_at"] is None


@pytest.mark.parametrize(
    "override",
    [
        {"task_type": "run_due_checks"},  # tarea del sistema: no se duplica
        {"task_type": "shell"}, {"task_type": "python"}, {"task_type": "bash -c 'rm -rf /'"}, {"task_type": ""},
        {"command": "rm -rf /"}, {"script": "import os"}, {"cmd": "whoami"},  # campos no existentes en el contrato
        {"config": {"command": "rm -rf /"}}, {"config": {"check_results_days": "90; DROP TABLE users"}},
        {"config": {"check_results_days": 6}}, {"config": {"check_results_days": 3651}}, {"config": {"events_days": True}},
        {"config": "texto"}, {"config": ["a"]},
        {"frequency_seconds": 3599}, {"frequency_seconds": 2_592_001}, {"frequency_seconds": 4}, {"frequency_seconds": -1},
        {"name": "x"}, {"name": ""}, {"name": "n" * 101}, {"description": "d" * 1001},
    ],
)
def test_create_rejects_anything_outside_the_closed_catalog(client, auth_headers, override):
    h = auth_headers("admin")
    r = client.post(URL, json={**NEW, **override}, headers=h)
    assert r.status_code == 422, r.text
    assert len(client.get(URL, headers=h).json()) == 3  # no se guardó nada


def test_create_name_conflict_and_task_cap(client, auth_headers, monkeypatch):
    h = auth_headers("admin")
    assert client.post(URL, json=NEW, headers=h).status_code == 201
    assert client.post(URL, json={**NEW, "name": "LIMPIEZA SEMANAL"}, headers=h).status_code == 409  # sin distinguir mayúsculas
    monkeypatch.setattr(get_settings(), "max_automation_tasks", 4)
    r = client.post(URL, json={**NEW, "name": "Una más"}, headers=h)
    assert r.status_code == 400 and "máximo" in r.json()["detail"]


# ---------------------------------------------------------------------------------------------------------- modificar
def test_admin_updates_config_frequency_and_audit_records_the_diff(client, auth_headers):
    h = auth_headers("admin")
    c = by_type(client, h)["cleanup_old_results"]
    r = client.patch(f"{URL}/{c['id']}", json={"name": "Retención corta", "frequency_seconds": 7200, "config": {"events_days": 60}, "description": "Más corta"}, headers=h)
    assert r.status_code == 200
    body = r.json()
    assert (body["name"], body["frequency_seconds"], body["description"]) == ("Retención corta", 7200, "Más corta")
    assert body["config"] == {"check_results_days": 90, "events_days": 60, "runs_days": 90}  # fusión parcial
    log = audit("automation_updated")[0]
    assert log.details["changes"]["config"]["from"]["events_days"] == 365 and log.details["changes"]["config"]["to"]["events_days"] == 60
    assert set(log.details["changes"]) == {"name", "frequency_seconds", "config", "description"}


@pytest.mark.parametrize(
    "body,status",
    [
        ({"frequency_seconds": 10}, 422), ({"frequency_seconds": 2_592_001}, 422), ({"config": {"events_days": 29}}, 422),
        ({"config": {"command": "id"}}, 422), ({"config": {"check_results_days": "90"}}, 422), ({"config": None}, 422),
        ({"name": None}, 422), ({"is_enabled": None}, 422), ({"frequency_seconds": None}, 422), ({"name": "x"}, 422),
        ({"task_type": "run_due_checks"}, 422), ({"id": 5}, 422), ({"last_result": "OK"}, 422), ({"next_run_at": "2030-01-01T00:00:00Z"}, 422),
    ],
)
def test_update_validation(client, auth_headers, body, status):
    h = auth_headers("admin")
    c = by_type(client, h)["cleanup_old_results"]
    assert client.patch(f"{URL}/{c['id']}", json=body, headers=h).status_code == status
    assert by_type(client, h)["cleanup_old_results"]["config"] == c["config"]


def test_update_conflicts_and_404(client, auth_headers):
    h = auth_headers("admin")
    tasks = by_type(client, h)
    assert client.patch(f"{URL}/{tasks['cleanup_old_results']['id']}", json={"name": "resumen DIARIO de disponibilidad"}, headers=h).status_code == 409
    assert client.patch(f"{URL}/99999", json={"name": "Zz"}, headers=h).status_code == 404
    same = client.patch(f"{URL}/{tasks['cleanup_old_results']['id']}", json={"name": "Limpieza de registros antiguos"}, headers=h)
    assert same.status_code == 200 and audit("automation_updated") == []  # sin cambios reales no hay auditoría


def test_enabling_disabling_and_rescheduling(client, auth_headers):
    h = auth_headers("technician")
    tasks = by_type(client, h)
    checks, cleanup = tasks["run_due_checks"], tasks["cleanup_old_results"]
    off = client.patch(f"{URL}/{checks['id']}", json={"is_enabled": False}, headers=h).json()
    assert off["is_enabled"] is False and off["next_run_at"] is None
    on = client.patch(f"{URL}/{checks['id']}", json={"is_enabled": True}, headers=h).json()
    assert secs_from_now(on["next_run_at"]) < 5  # el monitoreo se reanuda de inmediato
    en = client.patch(f"{URL}/{cleanup['id']}", json={"is_enabled": True}, headers=h).json()
    assert 86000 < secs_from_now(en["next_run_at"]) < 86500  # la limpieza espera un período completo antes de borrar nada
    admin = auth_headers("admin", "adm@example.com")
    fast = client.patch(f"{URL}/{cleanup['id']}", json={"frequency_seconds": 3600}, headers=admin).json()
    assert 3500 < secs_from_now(fast["next_run_at"]) < 3700
    toggles = [l.details["changes"]["is_enabled"]["to"] for l in audit("automation_updated") if "is_enabled" in l.details["changes"]]
    assert toggles == [False, True, True]  # las tres operaciones del técnico quedaron auditadas


# ----------------------------------------------------------------------------------------------------------- eliminar
def test_system_task_cannot_be_deleted_custom_one_can_and_history_survives(client, auth_headers):
    h = auth_headers("admin")
    checks = by_type(client, h)["run_due_checks"]
    r = client.delete(f"{URL}/{checks['id']}", headers=h)
    assert r.status_code == 409 and "no se puede eliminar" in r.json()["detail"]
    custom = client.post(URL, json={**NEW, "name": "Temporal", "config": {}}, headers=h).json()
    assert client.post(f"{URL}/{custom['id']}/run", headers=h).status_code == 200
    assert client.delete(f"{URL}/{custom['id']}", headers=h).status_code == 204
    assert client.get(f"{URL}/{custom['id']}", headers=h).status_code == 404
    runs = client.get(f"{URL}/runs", headers=h).json()["items"]
    assert [(r["task_id"], r["task_name"], r["task_type"]) for r in runs] == [(None, "Temporal", "cleanup_old_results")]  # historial conservado
    assert audit("automation_deleted")[0].details["name"] == "Temporal"
    assert client.delete(f"{URL}/99999", headers=h).status_code == 404


# ------------------------------------------------------------------------------------------------- ejecutar ahora
def test_run_now_records_run_updates_task_and_audits(client, auth_headers, add_monitor):
    h = auth_headers("technician")
    tid = by_type(client, h)["availability_summary"]["id"]
    r = client.post(f"{URL}/{tid}/run", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["run"]["trigger"] == "manual" and body["run"]["status"] == "OK" and body["run"]["triggered_by_name"] == "Usuario technician"
    assert body["run"]["message"] == "No hay monitores para resumir" and body["run"]["duration_ms"] >= 0
    assert body["task"]["last_result"] == "OK" and body["task"]["last_run_at"] is not None and body["task"]["is_running"] is False
    assert 86000 < secs_from_now(body["task"]["next_run_at"]) < 86500  # reprograma desde ahora
    assert audit("automation_run")[0].details["trigger"] == "manual" and audit("automation_run")[0].user_id is not None
    assert not running_tasks.is_running(tid)


def test_manual_cleanup_works_through_the_api(client, auth_headers):
    h = auth_headers("technician")
    cid = by_type(client, h)["cleanup_old_results"]["id"]
    body = client.post(f"{URL}/{cid}/run", headers=h).json()
    assert body["run"]["status"] == "OK" and "Eliminados: 0" in body["run"]["message"]  # funciona aunque esté deshabilitada


def test_manual_run_of_the_monitoring_task(client, auth_headers, monkeypatch):
    async def two():
        return 2

    monkeypatch.setattr("app.monitoring.runner.run_due_checks", two)
    h = auth_headers("admin")
    rid = by_type(client, h)["run_due_checks"]["id"]
    body = client.post(f"{URL}/{rid}/run", headers=h).json()
    assert body["run"]["message"] == "Ejecutó 2 comprobación(es) de monitores" and body["task"]["last_message"] == body["run"]["message"]


def test_run_now_guards(client, auth_headers, monkeypatch):
    h = auth_headers("technician")
    tid = by_type(client, h)["availability_summary"]["id"]
    assert client.post(f"{URL}/99999/run", headers=h).status_code == 404
    running_tasks.begin(tid)
    r = client.post(f"{URL}/{tid}/run", headers=h)
    assert r.status_code == 409 and "ya se está ejecutando" in r.json()["detail"]
    running_tasks.end(tid)
    monkeypatch.setattr(service, "manual_run_limiter", RateLimiter(2, 60))
    assert [client.post(f"{URL}/{tid}/run", headers=h).status_code for _ in range(3)] == [200, 200, 429]


def test_failing_handler_is_reported_without_leaking_internals_and_does_not_get_stuck(client, auth_headers, monkeypatch):
    async def boom(cfg):
        raise RuntimeError("contraseña=SECRETA ruta=/etc/passwd")

    monkeypatch.setitem(TASK_TYPES, "availability_summary", replace(TASK_TYPES["availability_summary"], handler=boom))
    h = auth_headers("technician")
    tid = by_type(client, h)["availability_summary"]["id"]
    r = client.post(f"{URL}/{tid}/run", headers=h)
    assert r.status_code == 200
    run = r.json()["run"]
    assert run["status"] == "ERROR" and run["message"] == "Error interno al ejecutar la tarea"
    assert "SECRETA" not in r.text and "passwd" not in r.text
    assert r.json()["task"]["last_result"] == "ERROR" and r.json()["task"]["next_run_at"] is not None  # sigue programada
    assert not running_tasks.is_running(tid)
    assert client.post(f"{URL}/{tid}/run", headers=h).status_code == 200  # se puede volver a ejecutar


def test_handler_timeout_is_enforced(client, auth_headers, monkeypatch):
    async def slow(cfg):
        await asyncio.sleep(5)

    monkeypatch.setitem(TASK_TYPES, "availability_summary", replace(TASK_TYPES["availability_summary"], handler=slow, timeout_seconds=1))
    h = auth_headers("technician")
    tid = by_type(client, h)["availability_summary"]["id"]
    run = client.post(f"{URL}/{tid}/run", headers=h).json()["run"]
    assert run["status"] == "ERROR" and "tiempo máximo (1 s)" in run["message"] and run["duration_ms"] < 2500


def test_manual_summary_creates_the_info_alert_visible_in_alerts(client, auth_headers, add_monitor):
    from app.models import CheckResult

    mid = add_monitor(name="Web")
    with SessionLocal() as db:
        db.add_all([CheckResult(monitor_id=mid, status="ONLINE", checked_at=datetime.now(timezone.utc) - timedelta(minutes=i + 1)) for i in range(3)])
        db.add(CheckResult(monitor_id=mid, status="OFFLINE", checked_at=datetime.now(timezone.utc) - timedelta(minutes=10)))
        db.commit()
    h = auth_headers("admin")
    tid = by_type(client, h)["availability_summary"]["id"]
    assert client.post(f"{URL}/{tid}/run", headers=h).json()["run"]["details"]["overall_percent"] == 75.0
    alerts = client.get("/api/v1/alerts", headers=h).json()["items"]
    assert [(a["severity"], a["title"], a["monitor_id"]) for a in alerts] == [("INFO", "Resumen de disponibilidad (24 h)", None)]
    with SessionLocal() as db:
        assert db.scalars(select(Alert)).one().is_read is False


# --------------------------------------------------------------------------------------------------- historial de ejecuciones
def test_runs_history_filters_order_and_pagination(client, auth_headers):
    h = auth_headers("admin")
    tasks = by_type(client, h)
    s, c = tasks["availability_summary"]["id"], tasks["cleanup_old_results"]["id"]
    for tid in (s, c, s):
        client.post(f"{URL}/{tid}/run", headers=h)
    runs = client.get(f"{URL}/runs", headers=h).json()
    assert runs["total"] == 3 and [r["task_id"] for r in runs["items"]] == [s, c, s]  # recientes primero
    get = lambda **p: client.get(f"{URL}/runs", params=p, headers=h).json()  # noqa: E731
    assert get(task_id=c)["total"] == 1 and get(status="OK")["total"] == 3 and get(status="ERROR")["total"] == 0
    assert get(trigger="manual")["total"] == 3 and get(trigger="schedule")["total"] == 0
    page = get(page_size=2)
    assert (page["pages"], len(page["items"])) == (2, 2) and len(get(page_size=2, page=2)["items"]) == 1
    for bad in ({"status": "RARO"}, {"trigger": "x"}, {"page_size": 101}, {"page": 0}):
        assert client.get(f"{URL}/runs", params=bad, headers=h).status_code == 422
