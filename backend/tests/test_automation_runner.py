import asyncio
import itertools
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.automation import runner
from app.automation.registry import TASK_TYPES, TaskResult
from app.automation.runtime import running_tasks
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.main import app
from app.models import AuditLog, AutomationRun, AutomationTask
from app.monitoring.scheduler import create_scheduler
from app.services import automations as service

_names = itertools.count(1)
PAST = lambda: datetime.now(timezone.utc) - timedelta(seconds=5)  # noqa: E731
FUTURE = lambda: datetime.now(timezone.utc) + timedelta(hours=1)  # noqa: E731


@pytest.fixture(autouse=True)
def _own_the_tasks():
    """Estas pruebas controlan qué tareas existen: se parte sin ninguna."""
    with SessionLocal() as db:
        db.execute(delete(AutomationTask))
        db.commit()
    running_tasks.clear()
    yield
    running_tasks.clear()


def add_task(**kw) -> int:
    data = dict(name=f"Tarea {next(_names)}", task_type="availability_summary", frequency_seconds=3600, is_enabled=True,
                next_run_at=PAST(), config={"window_hours": 24, "create_alert": False})
    data.update(kw)
    with SessionLocal() as db:
        t = AutomationTask(**data)
        db.add(t)
        db.commit()
        return t.id


def task(tid):
    with SessionLocal() as db:
        return db.get(AutomationTask, tid)


def runs(tid=None):
    with SessionLocal() as db:
        q = select(AutomationRun).order_by(AutomationRun.id)
        return list(db.scalars(q.where(AutomationRun.task_id == tid) if tid else q))


def patch_handler(monkeypatch, task_type, handler, **changes):
    monkeypatch.setitem(TASK_TYPES, task_type, replace(TASK_TYPES[task_type], handler=handler, **changes))


async def until(predicate, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        await asyncio.sleep(0.05)
    return False


# ------------------------------------------------------------------------------------------------------------ reclamo
def test_claim_selects_only_due_enabled_tasks_and_leases_them():
    due, never = add_task(), add_task(next_run_at=None)
    add_task(next_run_at=FUTURE()), add_task(is_enabled=False)
    claimed = service.claim_due_tasks(10)
    assert claimed == [never, due]  # primero las que nunca se programaron
    lease = (task(due).next_run_at - datetime.now(timezone.utc)).total_seconds()
    assert 170 < lease <= 181  # timeout del tipo (120 s) + margen (60 s)
    assert service.claim_due_tasks(10) == []  # arrendadas: nadie más las toma
    with SessionLocal() as db:  # si el proceso muere, el arrendamiento vence y se reintenta
        db.get(AutomationTask, due).next_run_at = PAST()
        db.commit()
    assert service.claim_due_tasks(10) == [due]


def test_concurrent_workers_never_claim_the_same_task():
    ids = {add_task() for _ in range(12)}
    with ThreadPoolExecutor(4) as pool:
        batches = list(pool.map(lambda _: service.claim_due_tasks(3), range(4)))
    claimed = [i for b in batches for i in b]
    assert len(claimed) == len(set(claimed))
    while rest := service.claim_due_tasks(3):
        claimed += rest
    assert set(claimed) == ids and len(claimed) == 12


# ------------------------------------------------------------------------------------------------- ejecución programada
async def test_scheduled_run_is_recorded_rescheduled_and_audited_as_system():
    tid = add_task(name="Resumen")
    assert await runner.run_due_automations(wait=True) == 1
    (run,) = runs(tid)
    assert (run.trigger, run.triggered_by, run.status, run.task_name) == ("schedule", None, "OK", "Resumen")
    t = task(tid)
    assert (t.last_result, t.last_message) == ("OK", "No hay monitores para resumir")
    assert 3500 < (t.next_run_at - datetime.now(timezone.utc)).total_seconds() <= 3601
    with SessionLocal() as db:
        log = db.scalars(select(AuditLog).where(AuditLog.action == "automation_run")).one()
    assert log.user_id is None and log.details["trigger"] == "schedule"  # acción del sistema
    assert await runner.run_due_automations(wait=True) == 0  # ya no está vencida


async def test_monitoring_task_is_a_heartbeat_that_does_not_flood_the_history(monkeypatch):
    tid = add_task(name="Monitoreo", task_type="run_due_checks", frequency_seconds=10, config={})
    calls = []

    async def fake():
        calls.append(1)
        return len(calls) - 1  # 1.ª vez: 0 pendientes; 2.ª: 1

    monkeypatch.setattr("app.monitoring.runner.run_due_checks", fake)
    await runner.run_due_automations(wait=True)
    t = task(tid)
    assert t.last_run_at is not None and (t.last_result, t.last_message) == (None, None)  # latido: no pisa resultados
    assert 5 < (t.next_run_at - datetime.now(timezone.utc)).total_seconds() <= 11
    with SessionLocal() as db:
        db.get(AutomationTask, tid).next_run_at = PAST()
        db.commit()
    await runner.run_due_automations(wait=True)
    assert task(tid).last_message == "Ejecutó 1 comprobación(es) de monitores" and task(tid).last_result == "OK"
    assert runs() == []  # su historial son los resultados de cada monitor, no una fila por ciclo
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "automation_run")) == 0


# ------------------------------------------------------------------------------------------------------- no bloquea
async def test_a_slow_task_does_not_block_the_tick_nor_other_tasks(monkeypatch):
    release = asyncio.Event()

    async def slow(cfg):
        await release.wait()
        return TaskResult("OK", "terminó")

    patch_handler(monkeypatch, "cleanup_old_results", slow)
    slow_id = add_task(task_type="cleanup_old_results", config={"check_results_days": 90, "events_days": 365, "runs_days": 90})
    fast_id = add_task()
    started = time.monotonic()
    assert await asyncio.wait_for(runner.run_due_automations(), 2) == 2  # el tick vuelve de inmediato
    assert time.monotonic() - started < 1
    assert await until(lambda: len(runs(fast_id)) == 1)  # la rápida termina mientras la lenta sigue
    assert runs(slow_id) == [] and running_tasks.is_running(slow_id)
    release.set()
    assert await until(lambda: len(runs(slow_id)) == 1 and not running_tasks.is_running(slow_id))
    assert runs(slow_id)[0].message == "terminó"


async def test_shutdown_cancels_tasks_in_flight(monkeypatch):
    async def forever(cfg):
        await asyncio.sleep(60)

    patch_handler(monkeypatch, "cleanup_old_results", forever)
    tid = add_task(task_type="cleanup_old_results", config={"check_results_days": 90, "events_days": 365, "runs_days": 90})
    await runner.run_due_automations()
    assert running_tasks.is_running(tid)
    await asyncio.wait_for(runner.shutdown(), 3)
    assert not runner._inflight and not running_tasks.is_running(tid) and runs(tid) == []


# ------------------------------------------------------------------------------------------------------------- fallos
async def test_failing_task_is_isolated_reported_generically_and_rescheduled(monkeypatch):
    async def boom(cfg):
        raise RuntimeError("detalle interno /etc/shadow")

    patch_handler(monkeypatch, "availability_summary", boom)
    bad, good = add_task(name="Mala"), add_task(name="Buena", task_type="cleanup_old_results", config={"check_results_days": 90, "events_days": 365, "runs_days": 90})
    await runner.run_due_automations(wait=True)
    (r_bad,) = runs(bad)
    assert (r_bad.status, r_bad.message) == ("ERROR", "Error interno al ejecutar la tarea") and "shadow" not in r_bad.message
    assert runs(good)[0].status == "OK"  # la otra tarea no se ve afectada
    t = task(bad)
    assert t.last_result == "ERROR" and (t.next_run_at - datetime.now(timezone.utc)).total_seconds() > 3000  # no queda atascada
    assert not running_tasks.is_running(bad)


async def test_task_timeout_is_enforced(monkeypatch):
    async def slow(cfg):
        await asyncio.sleep(5)

    patch_handler(monkeypatch, "availability_summary", slow, timeout_seconds=1)
    tid = add_task()
    started = time.monotonic()
    await runner.run_due_automations(wait=True)
    assert time.monotonic() - started < 3
    assert runs(tid)[0].status == "ERROR" and "tiempo máximo (1 s)" in runs(tid)[0].message


async def test_stale_or_tampered_stored_config_is_revalidated_at_run_time():
    tid = add_task(task_type="cleanup_old_results", config={"events_days": "x", "comando": "rm -rf /"})
    await runner.run_due_automations(wait=True)
    run = runs(tid)[0]
    assert run.status == "ERROR" and run.message.startswith("Configuración inválida")


async def test_task_disabled_or_deleted_while_running(monkeypatch):
    holder = {}

    async def disable(cfg):
        with SessionLocal() as db:
            db.get(AutomationTask, holder["id"]).is_enabled = False
            db.commit()
        return TaskResult("OK", "hecho")

    patch_handler(monkeypatch, "availability_summary", disable)
    holder["id"] = add_task()
    await runner.run_due_automations(wait=True)
    assert task(holder["id"]).next_run_at is None and runs(holder["id"])[0].status == "OK"  # no se reprograma

    async def delete(cfg):
        with SessionLocal() as db:
            db.delete(db.get(AutomationTask, holder["id"]))
            db.commit()
        return TaskResult("OK", "borrada")

    patch_handler(monkeypatch, "availability_summary", delete)
    holder["id"] = add_task(name="Efímera")
    await runner.run_due_automations(wait=True)
    assert task(holder["id"]) is None
    last = runs()[-1]
    assert (last.task_id, last.task_name, last.message) == (None, "Efímera", "borrada")  # el historial no se pierde


async def test_task_already_running_in_this_process_is_not_started_twice():
    tid = add_task()
    running_tasks.begin(tid)  # p. ej. una ejecución manual en curso
    assert await runner.run_due_automations(wait=True) == 1  # reclamada...
    assert runs(tid) == []  # ...pero no se ejecuta por segunda vez


# --------------------------------------------------------------------------------------------- arranque y planificador
def test_startup_recreates_missing_default_tasks_idempotently():
    def names():
        with SessionLocal() as db:  # siempre cerrar la sesión: una transacción abierta bloquearía el TRUNCATE de la siguiente prueba
            return sorted(t.task_type for t in service.list_tasks(db))

    assert names() == []
    with TestClient(app):
        assert names() == ["availability_summary", "cleanup_old_results", "run_due_checks"]
    with TestClient(app):
        assert len(names()) == 3  # idempotente
    with SessionLocal() as db:
        t = db.scalar(select(AutomationTask).where(AutomationTask.task_type == "run_due_checks"))
        t.name = "Renombrada por el administrador"
        db.commit()
    assert service.ensure_default_tasks_standalone() == 0  # el singleton se reconoce por tipo, no por nombre
    with SessionLocal() as db:
        cleanup = next(t for t in service.list_tasks(db) if t.task_type == "cleanup_old_results")
        assert cleanup.is_enabled is False  # la limpieza destructiva nace apagada


async def test_real_scheduler_runs_due_automation_tasks_in_background(monkeypatch):
    monkeypatch.setattr(get_settings(), "automation_tick_seconds", 1)
    tid = add_task(name="Resumen en segundo plano")
    scheduler = create_scheduler(get_settings())
    scheduler.start()
    try:
        assert await until(lambda: len(runs(tid)) >= 1, seconds=10)
    finally:
        scheduler.shutdown(wait=False)
        await runner.shutdown()
    assert runs(tid)[0].trigger == "schedule" and task(tid).last_result == "OK"
